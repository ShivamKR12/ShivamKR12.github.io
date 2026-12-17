#!/usr/bin/env python3
"""achievements_manager.py - fetch, merge and export ShivamKR12's public credentials.

Sources
-------
* Google Skills public profile (server-rendered HTML):
    https://www.skills.google/public_profiles/606835d0-6378-4cc4-a6c4-ad308a131d4f
* Credly public badge wallet JSON (16 verified Google Cloud badges + skills):
    https://www.credly.com/users/shivam-kumar.717423cd/badges.json
* Google Developer Program (g.dev/ShivamKR12): curated manual snapshot in
    data/manual/google-developer-program.json (the g.dev profile is JS-rendered).

Outputs (default: data/)
------------------------
* achievements.json                canonical merged dataset
* achievements.js             same data as window.PORTFOLIO_ACHIEVEMENTS
* ShivamKR12-google-skills.txt     human-readable Google Skills export
* ShivamKR12-credly-badges.txt     human-readable Credly export
* hall-of-fame-preview.html        standalone Hall of Fame preview (template in tools/templates/)

Usage
-----
    python tools/achievements_manager.py sync
    python tools/achievements_manager.py check
    python tools/achievements_manager.py sync --out-dir data

Requires: Python 3.10+ and beautifulsoup4 (pip install beautifulsoup4).
Only public profile pages are fetched; no credentials or API keys are used.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin

try:
    from bs4 import BeautifulSoup
except ImportError:  # pragma: no cover
    sys.stderr.write("Missing dependency: beautifulsoup4. Install it with: pip install beautifulsoup4\n")
    raise

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = Path(__file__).resolve().parent / "templates" / "hall_of_fame_preview.html"

SCHEMA = "portfolio-achievements/v1"
SKILLS_PROFILE_URL = "https://www.skills.google/public_profiles/606835d0-6378-4cc4-a6c4-ad308a131d4f"
CREDLY_PROFILE_URL = "https://www.credly.com/users/shivam-kumar.717423cd/badges/credly"
CREDLY_JSON_URL = "https://www.credly.com/users/shivam-kumar.717423cd/badges.json"
GDEV_PROFILE_URL = "https://g.dev/ShivamKR12"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)

# Google Skills uses shorter track names than Credly for three badges from the
# same earning batches (same dates, one-for-one replacement). Keep these aliases
# explicit so a genuine mismatch is never silently merged.
CREDLY_TITLE_ALIASES_RAW = {
    "Orchestrate Multi-agent Workflows with Gemini": "Orchestrate Multi-agent Workflows with Gemini Enterprise",
    "Create Your First Gemini Application": "Create Your First Gemini Enterprise Application",
    "Explore Generative AI in Agent Platform": "Explore Generative AI with the Vertex AI Gemini API",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def text_of(node) -> str:
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)) if node else ""


def normalize_title(title: str) -> str:
    t = title.lower()
    t = re.sub(r"^\s*\[deprecated\]\s*", "", t)
    t = t.replace("\u2013", "-").replace("\u2014", "-")
    t = re.sub(r"\bskill badge\b", " ", t)
    t = re.sub(r"\bbadge\b", " ", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return t.strip()


CREDLY_TITLE_ALIASES = {normalize_title(k): normalize_title(v) for k, v in CREDLY_TITLE_ALIASES_RAW.items()}


def iso_date_or_raise(value: str, context: str) -> str:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date().isoformat()
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid ISO date {value!r} for {context}") from exc


def parse_skills_earned(label: str, context: str = "Google Skills badge") -> str:
    """'Earned Nov 23, 2026 EST' / 'Earned Nov  7, 2026 EST' -> '2026-11-23'."""
    match = re.search(r"([A-Z][a-z]{2})\s+(\d{1,2}),\s*(\d{4})", label or "")
    if not match:
        raise ValueError(f"Could not parse earned date {label!r} for {context}")
    month, day, year = match.groups()
    try:
        return datetime.strptime(f"{month} {int(day):02d} {year}", "%b %d %Y").date().isoformat()
    except ValueError as exc:
        raise ValueError(f"Invalid earned date {label!r} for {context}") from exc


def fetch(url: str, *, accept: str = "*/*", attempts: int = 3, timeout: int = 30) -> bytes:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": accept,
        "Accept-Language": "en-US,en;q=0.9",
    }
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as response:
                return response.read()
        except Exception as exc:  # noqa: BLE001 - retry network/HTTP errors
            last_error = exc
            if attempt < attempts:
                time.sleep(attempt)
    raise RuntimeError(f"Failed to fetch {url}: {last_error}") from last_error


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)


def write_json(path: Path, payload) -> None:
    write_text(path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------------------
# Parsers
# ---------------------------------------------------------------------------

def parse_google_skills(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    page_text = soup.get_text("\n", strip=True)

    name = text_of(soup.select_one("h1")) or "Unknown"
    member_match = re.search(r"Member since\s+(\d{4})", page_text)
    member_since = member_match.group(1) if member_match else None

    league = text_of(soup.select_one(".profile-league h2")) or None
    points_text = text_of(soup.select_one(".profile-league strong"))
    points_match = re.search(r"([\d,]+)", points_text)
    points = int(points_match.group(1).replace(",", "")) if points_match else None

    badges: list[dict] = []
    for el in soup.select(".profile-badge"):
        title_raw = text_of(el.select_one(".ql-title-medium"))
        earned_label = text_of(el.select_one(".ql-body-medium"))
        link = el.select_one("a.badge-image")
        image = el.select_one("img")
        if not (title_raw and link and link.get("href")):
            continue

        url = urljoin(SKILLS_PROFILE_URL, link.get("href"))
        badge_id = url.split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1]
        deprecated = bool(re.match(r"^\s*\[DEPRECATED\]", title_raw, re.IGNORECASE))
        title = re.sub(r"^\s*\[DEPRECATED\]\s*", "", title_raw, flags=re.IGNORECASE).strip()
        is_ai_boost = title.lower().startswith("ai boost bites")
        category = "ai-boost-bites" if is_ai_boost else "google-cloud"
        track = "AI Boost Bites" if is_ai_boost else "Google Cloud Skill Badge"

        # Each badge has a ql-dialog modal with a description and course link.
        description = ""
        course_url = None
        modal_button = el.select_one("ql-button[modal]")
        if modal_button and modal_button.get("modal"):
            dialog = soup.find(id=modal_button.get("modal"))
            if dialog:
                description = text_of(dialog.find("p"))
                action = dialog.select_one("ql-button[href]")
                if action and action.get("href"):
                    course_url = urljoin("https://www.skills.google/", action.get("href"))

        badges.append(
            {
                "id": badge_id,
                "title": title,
                "raw_title": title_raw,
                "track": track,
                "category": category,
                "deprecated": deprecated,
                "earned": parse_skills_earned(earned_label, title_raw),
                "earned_label": earned_label.removeprefix("Earned ").strip(),
                "url": url,
                "image": urljoin(SKILLS_PROFILE_URL, image.get("src")) if image and image.get("src") else None,
                "description": description,
                "course_url": course_url,
                "credly_id": None,
                "credly_match": None,
            }
        )

    if not badges:
        raise ValueError("No Google Skills badges were parsed; the profile markup may have changed.")

    cloud = [b for b in badges if b["category"] == "google-cloud"]
    ai_boost = [b for b in badges if b["category"] == "ai-boost-bites"]
    archived = [b for b in badges if b["deprecated"]]
    dates = [b["earned"] for b in badges]

    return {
        "profile": {
            "name": name,
            "member_since": member_since,
            "league": league,
            "points": points,
            "profile_url": SKILLS_PROFILE_URL,
        },
        "totals": {
            "earned": len(badges),
            "google_cloud_skill_badges": len(cloud),
            "ai_boost_bites": len(ai_boost),
            "archived_deprecated": len(archived),
            "active": len(badges) - len(archived),
            "verified_on_credly": 0,  # filled after matching
            "first_earned": min(dates),
            "last_earned": max(dates),
        },
        "badges": badges,
    }


def parse_credly(payload: dict) -> list[dict]:
    records = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(records, list):
        raise ValueError("Unexpected Credly JSON shape (missing 'data' list).")

    badges: list[dict] = []
    for record in records:
        template = record.get("badge_template") or {}
        entities = ((record.get("issuer") or {}).get("entities") or [])
        issuer = "Unknown"
        for entity in entities:
            if entity.get("primary") and (entity.get("entity") or {}).get("name"):
                issuer = entity["entity"]["name"]
                break
        if issuer == "Unknown" and entities and (entities[0].get("entity") or {}).get("name"):
            issuer = entities[0]["entity"]["name"]

        title = (template.get("name") or "").strip()
        if not title:
            continue
        display_title = re.sub(r"\s+Skill Badge\s*$", "", title, flags=re.IGNORECASE).strip()
        issued = record.get("issued_at_date") or (record.get("issued_at") or "")[:10]
        issued = iso_date_or_raise(issued, title)

        skills: list[str] = []
        seen: set[str] = set()
        for skill in template.get("skills") or []:
            skill_name = (skill or {}).get("name")
            if skill_name and skill_name not in seen:
                skills.append(skill_name)
                seen.add(skill_name)

        badge_id = record.get("id")
        if not badge_id:
            continue
        badges.append(
            {
                "id": badge_id,
                "title": title,
                "display_title": display_title,
                "issuer": issuer,
                "issued": issued,
                "image": record.get("image_url") or template.get("image_url"),
                "verify_url": f"https://www.credly.com/badges/{badge_id}",
                "badge_url": template.get("url"),
                "skills": skills,
                "description": template.get("description") or "",
                "google_skills_id": None,
            }
        )

    badges.sort(key=lambda b: (b["issued"], b["display_title"].lower()), reverse=True)
    return badges


def link_skills_and_credly(skills_badges: list[dict], credly_badges: list[dict]) -> dict:
    by_norm: dict[str, dict] = {}
    for credly_badge in credly_badges:
        by_norm[normalize_title(credly_badge["title"])] = credly_badge

    used_credly_ids: set[str] = set()
    matched = 0
    for skills_badge in skills_badges:
        skills_badge["credly_id"] = None
        skills_badge["credly_match"] = None
        if skills_badge["category"] != "google-cloud":
            continue
        key = normalize_title(skills_badge["title"])
        match_kind = "exact"
        credly_badge = by_norm.get(key)
        if credly_badge is None and key in CREDLY_TITLE_ALIASES:
            credly_badge = by_norm.get(CREDLY_TITLE_ALIASES[key])
            match_kind = "alias"
        if credly_badge is not None and credly_badge["id"] not in used_credly_ids:
            skills_badge["credly_id"] = credly_badge["id"]
            skills_badge["credly_match"] = match_kind
            credly_badge["google_skills_id"] = skills_badge["id"]
            used_credly_ids.add(credly_badge["id"])
            matched += 1

    return {
        "cloud_skills_badges": sum(1 for b in skills_badges if b["category"] == "google-cloud"),
        "matched": matched,
        "unmatched_skills": [
            b["title"] for b in skills_badges
            if b["category"] == "google-cloud" and not b["credly_id"]
        ],
        "unmatched_credly": [b["display_title"] for b in credly_badges if b["id"] not in used_credly_ids],
    }


def load_gdev_manual(path: Path) -> dict | None:
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as handle:
        manual = json.load(handle)
    badges = manual.get("badges") or []
    if not isinstance(badges, list):
        raise ValueError(f"{path}: 'badges' must be a list")
    for badge in badges:
        if not badge.get("name"):
            raise ValueError(f"{path}: badge without a name")
        badge["issued"] = iso_date_or_raise(badge.get("issued"), badge["name"])
    badges.sort(key=lambda b: (b["issued"], b["name"].lower()), reverse=True)
    manual["badges"] = badges
    manual["source_url"] = manual.get("source_url") or GDEV_PROFILE_URL
    return manual


# ---------------------------------------------------------------------------
# Merge -> Hall of Fame
# ---------------------------------------------------------------------------

def build_hall_of_fame(skills_badges: list[dict], credly_badges: list[dict], gdev: dict | None) -> dict:
    credly_by_id = {b["id"]: b for b in credly_badges}
    items: list[dict] = []
    used_credly: set[str] = set()

    for sb in skills_badges:
        cb = credly_by_id.get(sb["credly_id"]) if sb.get("credly_id") else None
        if sb["category"] == "google-cloud" and cb is not None:
            used_credly.add(cb["id"])
            items.append(
                {
                    "id": f"credly:{cb['id']}",
                    "group": "cloud",
                    "group_label": "Google Cloud Skill Badge",
                    "title": cb["display_title"],
                    "issuer": cb["issuer"],
                    "issued": cb["issued"],
                    "image": cb["image"],
                    "image_alt": f"{cb['display_title']} badge",
                    "primary_url": cb["verify_url"],
                    "primary_label": "Verify on Credly",
                    "secondary_url": sb["url"],
                    "secondary_label": "Google Skills",
                    "verified": True,
                    "archived": False,
                    "skills": cb["skills"],
                    "description": cb["description"],
                    "source_titles": {"credly": cb["title"], "google_skills": sb["title"]},
                }
            )
        elif sb["category"] == "google-cloud":
            items.append(
                {
                    "id": f"skills:{sb['id']}",
                    "group": "cloud",
                    "group_label": "Google Cloud Skill Badge",
                    "title": sb["title"],
                    "issuer": "Google Skills",
                    "issued": sb["earned"],
                    "image": sb["image"],
                    "image_alt": f"{sb['title']} badge",
                    "primary_url": sb["url"],
                    "primary_label": "Open Google Skills badge",
                    "secondary_url": sb.get("course_url"),
                    "secondary_label": "Course page" if sb.get("course_url") else None,
                    "verified": False,
                    "archived": sb["deprecated"],
                    "skills": [],
                    "description": sb.get("description") or "",
                    "source_titles": {"google_skills": sb["raw_title"]},
                }
            )
        else:
            items.append(
                {
                    "id": f"skills:{sb['id']}",
                    "group": "ai-boost-bites",
                    "group_label": "AI Boost Bites",
                    "title": sb["title"],
                    "issuer": "Google Skills",
                    "issued": sb["earned"],
                    "image": sb["image"],
                    "image_alt": f"{sb['title']} badge",
                    "primary_url": sb["url"],
                    "primary_label": "Open Google Skills badge",
                    "secondary_url": sb.get("course_url"),
                    "secondary_label": "Course page" if sb.get("course_url") else None,
                    "verified": False,
                    "archived": sb["deprecated"],
                    "skills": [],
                    "description": sb.get("description") or "",
                    "source_titles": {"google_skills": sb["raw_title"]},
                }
            )

    # Any Credly badge without a Google Skills counterpart still gets a card.
    for cb in credly_badges:
        if cb["id"] in used_credly:
            continue
        items.append(
            {
                "id": f"credly:{cb['id']}",
                "group": "cloud",
                "group_label": "Google Cloud Skill Badge",
                "title": cb["display_title"],
                "issuer": cb["issuer"],
                "issued": cb["issued"],
                "image": cb["image"],
                "image_alt": f"{cb['display_title']} badge",
                "primary_url": cb["verify_url"],
                "primary_label": "Verify on Credly",
                "secondary_url": None,
                "secondary_label": None,
                "verified": True,
                "archived": False,
                "skills": cb["skills"],
                "description": cb["description"],
                "source_titles": {"credly": cb["title"]},
            }
        )

    if gdev:
        for index, badge in enumerate(gdev.get("badges") or []):
            slug = re.sub(r"[^a-z0-9]+", "-", badge["name"].lower()).strip("-") or str(index)
            items.append(
                {
                    "id": f"gdev:{index}:{slug}",
                    "group": "gdev",
                    "group_label": "Google Developer Program",
                    "title": badge["name"],
                    "issuer": "Google Developer Program",
                    "issued": badge["issued"],
                    "image": badge.get("image") or None,
                    "image_alt": f"{badge['name']} badge" if badge.get("image") else None,
                    "primary_url": gdev.get("source_url") or GDEV_PROFILE_URL,
                    "primary_label": "View on g.dev",
                    "secondary_url": None,
                    "secondary_label": None,
                    "verified": False,
                    "archived": False,
                    "skills": [badge["category"]] if badge.get("category") else [],
                    "description": "",
                    "category": badge.get("category"),
                }
            )

    # Newest first; alphabetical within the same date.
    items.sort(key=lambda item: item["title"].lower())
    items.sort(key=lambda item: item["issued"], reverse=True)

    skill_counter = collections.Counter()
    for cb in credly_badges:
        skill_counter.update(cb["skills"])
    skill_highlights = [
        {"name": name, "count": count}
        for name, count in sorted(skill_counter.items(), key=lambda kv: (-kv[1], kv[0].lower()))
    ]

    group_order = ["cloud", "ai-boost-bites", "gdev"]
    groups = {
        "cloud": {
            "label": "Google Cloud Skill Badges",
            "count": sum(1 for i in items if i["group"] == "cloud"),
            "verified_on_credly": sum(1 for i in items if i["group"] == "cloud" and i["verified"]),
        },
        "ai-boost-bites": {
            "label": "AI Boost Bites",
            "count": sum(1 for i in items if i["group"] == "ai-boost-bites"),
            "archived": sum(1 for i in items if i["group"] == "ai-boost-bites" and i["archived"]),
        },
        "gdev": {
            "label": "Google Developer Program badges (manual snapshot)",
            "count": sum(1 for i in items if i["group"] == "gdev"),
        },
    }

    totals = {
        "distinct_achievements": len(items),
        "active": sum(1 for i in items if not i["archived"]),
        "archived": sum(1 for i in items if i["archived"]),
        "google_cloud_badges": groups["cloud"]["count"],
        "google_cloud_verified_on_credly": groups["cloud"]["verified_on_credly"],
        "ai_boost_bites": groups["ai-boost-bites"]["count"],
        "developer_program_badges": groups["gdev"]["count"],
    }

    return {
        "totals": totals,
        "groups": {key: groups[key] for key in group_order if groups[key]["count"] or key == "cloud"},
        "skill_highlights": skill_highlights,
        "items": items,
    }


# ---------------------------------------------------------------------------
# Human-readable exports
# ---------------------------------------------------------------------------

def render_google_skills_txt(data: dict) -> str:
    skills = data["google_skills"]
    totals = skills["totals"]
    credly_by_id = {b["id"]: b for b in data["credly"]["badges"]}
    lines: list[str] = []
    add = lines.append

    add("=" * 80)
    add("GOOGLE SKILLS ACHIEVEMENTS EXPORT - Shivam Kumar (ShivamKR12)")
    add("=" * 80)
    add(f"Generated: {data['generated_at']}")
    add(f"Profile: {skills['profile']['profile_url']}")
    add("Data source: public Google Skills profile (server-rendered HTML)")
    add(f"Member since: {skills['profile']['member_since']} | League: {skills['profile']['league']} | Points: {skills['profile']['points']}")
    add("")
    add("SUMMARY")
    add("-" * 80)
    add(f"Total earned badges: {totals['earned']}")
    add(f"Google Cloud skill badges: {totals['google_cloud_skill_badges']} (matched to Credly: {totals['verified_on_credly']})")
    add(f"AI Boost Bites: {totals['ai_boost_bites']} ({totals['archived_deprecated']} archived/deprecated)")
    add(f"Active (not deprecated): {totals['active']}")
    add(f"First earned: {totals['first_earned']} | Latest earned: {totals['last_earned']}")
    add("")

    tracks = [
        ("GOOGLE CLOUD SKILL BADGES", "google-cloud"),
        ("AI BOOST BITES", "ai-boost-bites"),
    ]
    for heading, category in tracks:
        group = [b for b in skills["badges"] if b["category"] == category]
        archived_count = sum(1 for b in group if b["deprecated"])
        suffix = f" ({archived_count} archived)" if archived_count else ""
        add(f"{heading} ({len(group)}{suffix})")
        add("-" * 80)
        for index, badge in enumerate(group, 1):
            flags = []
            if badge["deprecated"]:
                flags.append("ARCHIVED/DEPRECATED")
            if badge["credly_id"] and badge["credly_id"] in credly_by_id:
                credly = credly_by_id[badge["credly_id"]]
                flags.append(f"Credly verified ({badge['credly_match']} match)")
            flag_text = f"  [{' | '.join(flags)}]" if flags else ""
            add(f"{index:2}. {badge['earned']}  {badge['title']}{flag_text}")
            add(f"    Skills: {badge['url']}")
            if badge["credly_id"] and badge["credly_id"] in credly_by_id:
                add(f"    Credly: {credly_by_id[badge['credly_id']]['verify_url']}")
            if badge["description"]:
                add(f"    About: {badge['description']}")
            add("")
    return "\n".join(lines).rstrip() + "\n"


def render_credly_txt(data: dict) -> str:
    credly = data["credly"]
    lines: list[str] = []
    add = lines.append

    add("=" * 80)
    add("CREDLY VERIFIED BADGES EXPORT - Shivam Kumar (ShivamKR12)")
    add("=" * 80)
    add(f"Generated: {data['generated_at']}")
    add(f"Wallet: {credly['profile_url']}")
    add(f"Data source: public Credly badge wallet JSON ({CREDLY_JSON_URL})")
    add(f"Issuers: {', '.join(credly['totals']['issuers'])}")
    add("")
    add("SUMMARY")
    add("-" * 80)
    add(f"Verified badges: {credly['totals']['badges']}")
    add(f"Distinct skills listed by Credly: {credly['totals']['unique_skills']}")
    add(f"First issued: {credly['totals']['first_issued']} | Latest issued: {credly['totals']['last_issued']}")
    add("")
    add(f"BADGES ({credly['totals']['badges']})")
    add("-" * 80)
    for index, badge in enumerate(credly["badges"], 1):
        add(f"{index:2}. {badge['issued']}  {badge['display_title']}")
        add(f"    Issuer: {badge['issuer']}")
        add(f"    Verify: {badge['verify_url']}")
        if badge["skills"]:
            add(f"    Skills: {', '.join(badge['skills'])}")
        if badge["description"]:
            add(f"    About: {badge['description']}")
        add("")
    add("TOP SKILLS ACROSS VERIFIED BADGES")
    add("-" * 80)
    for item in data["hall_of_fame"]["skill_highlights"]:
        add(f"{item['count']:2}x  {item['name']}")
    return "\n".join(lines).rstrip() + "\n"


# ---------------------------------------------------------------------------
# Sync / check commands
# ---------------------------------------------------------------------------

def build_payload(skills: dict, credly_badges: list[dict], gdev: dict | None, fetched_at: str) -> dict:
    link_stats = link_skills_and_credly(skills["badges"], credly_badges)
    skills["totals"]["verified_on_credly"] = link_stats["matched"]
    skills_dates = [b["earned"] for b in skills["badges"]]
    credly_dates = [b["issued"] for b in credly_badges]

    skill_counter = collections.Counter()
    for cb in credly_badges:
        skill_counter.update(cb["skills"])

    credly_block = {
        "profile_url": CREDLY_PROFILE_URL,
        "json_url": CREDLY_JSON_URL,
        "totals": {
            "badges": len(credly_badges),
            "issuers": sorted({b["issuer"] for b in credly_badges}),
            "unique_skills": len(skill_counter),
            "first_issued": min(credly_dates),
            "last_issued": max(credly_dates),
        },
        "badges": credly_badges,
    }

    hall_of_fame = build_hall_of_fame(skills["badges"], credly_badges, gdev)

    gdev_block = None
    if gdev is not None:
        gdev_block = dict(gdev)
        gdev_block["totals"] = {"badges": len(gdev.get("badges") or [])}

    return {
        "schema": SCHEMA,
        "generated_at": fetched_at,
        "sources": {
            "google_skills": {
                "url": SKILLS_PROFILE_URL,
                "fetched_at": fetched_at,
                "format": "server-rendered public profile HTML",
            },
            "credly": {
                "url": CREDLY_PROFILE_URL,
                "json_url": CREDLY_JSON_URL,
                "fetched_at": fetched_at,
                "format": "public badge wallet JSON",
            },
            "gdev": {
                "url": (gdev or {}).get("source_url", GDEV_PROFILE_URL),
                "manual_snapshot": "data/manual/google-developer-program.json",
                "captured": (gdev or {}).get("captured"),
                "format": "manual snapshot (client-rendered profile)",
            },
        },
        "google_skills": skills,
        "credly": credly_block,
        "gdev": gdev_block,
        "matching": link_stats,
        "hall_of_fame": hall_of_fame,
    }


def render_preview(data: dict) -> str:
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Preview template not found: {TEMPLATE_PATH}")
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    payload = {
        "generated_at": data["generated_at"],
        "profile": {
            "name": data["google_skills"]["profile"]["name"],
            "skills_profile_url": SKILLS_PROFILE_URL,
            "credly_profile_url": CREDLY_PROFILE_URL,
            "gdev_url": (data.get("gdev") or {}).get("source_url", GDEV_PROFILE_URL),
        },
        "google_skills": {
            "profile": data["google_skills"]["profile"],
            "totals": data["google_skills"]["totals"],
        },
        "credly": {"totals": data["credly"]["totals"]},
        "hall_of_fame": data["hall_of_fame"],
    }
    blob = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return template.replace("__HOF_DATA_JSON__", blob).replace("__GENERATED_AT__", data["generated_at"])


def cmd_sync(args: argparse.Namespace) -> int:
    out_dir = Path(args.out_dir).resolve() if args.out_dir else ROOT / "data"
    out_dir.mkdir(parents=True, exist_ok=True)
    fetched_at = now_iso()

    print("Fetching Google Skills public profile ...")
    skills_html = fetch(SKILLS_PROFILE_URL, accept="text/html,application/xhtml+xml").decode("utf-8", "replace")
    skills = parse_google_skills(skills_html)
    print(f"  {skills['totals']['earned']} badges | {skills['profile']['points']} points | {skills['profile']['league']}")

    print("Fetching Credly public badge wallet ...")
    credly_raw = fetch(CREDLY_JSON_URL, accept="application/json").decode("utf-8", "replace")
    credly_badges = parse_credly(json.loads(credly_raw))
    print(f"  {len(credly_badges)} verified badges")

    gdev_path = out_dir / "manual" / "google-developer-program.json"
    gdev = load_gdev_manual(gdev_path)
    if gdev is not None:
        print(f"Loaded g.dev manual snapshot: {len(gdev.get('badges') or [])} badges (captured {gdev.get('captured')})")
    else:
        print(f"WARNING: no g.dev manual snapshot at {gdev_path}; continuing without Developer Program badges.")

    data = build_payload(skills, credly_badges, gdev, fetched_at)

    write_json(out_dir / "achievements.json", data)
    write_text(
        out_dir / "achievements.js",
        "/* AUTO-GENERATED by tools/achievements_manager.py - do not edit directly.\n"
        "   Regenerate with: python tools/achievements_manager.py sync */\n"
        "window.PORTFOLIO_ACHIEVEMENTS = "
        + json.dumps(data, indent=2, ensure_ascii=False)
        + ";\n",
    )
    write_text(out_dir / "ShivamKR12-google-skills.txt", render_google_skills_txt(data))
    write_text(out_dir / "ShivamKR12-credly-badges.txt", render_credly_txt(data))
    write_text(out_dir / "hall-of-fame-preview.html", render_preview(data))

    hof = data["hall_of_fame"]["totals"]
    print("")
    print("Wrote:")
    for name in (
        "achievements.json",
        "achievements.js",
        "ShivamKR12-google-skills.txt",
        "ShivamKR12-credly-badges.txt",
        "hall-of-fame-preview.html",
    ):
        print(f"  {out_dir / name}")
    print("")
    print(
        f"Hall of Fame: {hof['distinct_achievements']} distinct achievements "
        f"({hof['active']} active, {hof['archived']} archived) | "
        f"{hof['google_cloud_badges']} Google Cloud ({hof['google_cloud_verified_on_credly']} Credly-verified) | "
        f"{hof['ai_boost_bites']} AI Boost Bites | {hof['developer_program_badges']} Developer Program"
    )
    matching = data["matching"]
    if matching["unmatched_skills"] or matching["unmatched_credly"]:
        print("Unmatched Google Cloud <-> Credly badges (check manually):")
        for title in matching["unmatched_skills"]:
            print(f"  - Google Skills only: {title}")
        for title in matching["unmatched_credly"]:
            print(f"  - Credly only: {title}")
    return 0


def validate_data(data: dict, out_dir: Path) -> list[str]:
    issues: list[str] = []
    required_top = ["schema", "generated_at", "sources", "google_skills", "credly", "hall_of_fame"]
    for key in required_top:
        if key not in data:
            issues.append(f"missing top-level key: {key}")
    if issues:
        return issues
    if data["schema"] != SCHEMA:
        issues.append(f"unexpected schema: {data['schema']!r}")

    skills = data["google_skills"]
    credly = data["credly"]
    hof = data["hall_of_fame"]
    badges = skills.get("badges") or []
    credly_badges = credly.get("badges") or []

    def check_badges(collection: list[dict], label: str, id_field: str = "id") -> None:
        seen: set[str] = set()
        for index, badge in enumerate(collection):
            if badge.get(id_field) in (None, ""):
                issues.append(f"{label}[{index}] missing {id_field}")
            elif badge[id_field] in seen:
                issues.append(f"{label}[{index}] duplicate {id_field}: {badge[id_field]}")
            seen.add(badge.get(id_field))
            issued = badge.get("earned") or badge.get("issued")
            try:
                iso_date_or_raise(issued, f"{label}[{index}]")
            except ValueError as exc:
                issues.append(str(exc))
            if label == "google_skills.badges":
                if not badge.get("title") or not badge.get("url") or not badge.get("image"):
                    issues.append(f"{label}[{index}] missing title/url/image")
            else:
                if not badge.get("display_title") or not badge.get("verify_url") or not badge.get("image"):
                    issues.append(f"{label}[{index}] missing display_title/verify_url/image")

    check_badges(badges, "google_skills.badges")
    check_badges(credly_badges, "credly.badges")

    totals = skills.get("totals") or {}
    if totals.get("earned") != len(badges):
        issues.append(f"google_skills.totals.earned ({totals.get('earned')}) != badges ({len(badges)})")
    cloud = [b for b in badges if b.get("category") == "google-cloud"]
    ai_boost = [b for b in badges if b.get("category") == "ai-boost-bites"]
    deprecated = [b for b in badges if b.get("deprecated")]
    if totals.get("google_cloud_skill_badges") != len(cloud):
        issues.append("google_skills.totals.google_cloud_skill_badges mismatch")
    if totals.get("ai_boost_bites") != len(ai_boost):
        issues.append("google_skills.totals.ai_boost_bites mismatch")
    if totals.get("archived_deprecated") != len(deprecated):
        issues.append("google_skills.totals.archived_deprecated mismatch")
    if totals.get("active") != len(badges) - len(deprecated):
        issues.append("google_skills.totals.active mismatch")

    credly_ids = {b.get("id") for b in credly_badges}
    skills_ids = {b.get("id") for b in badges}
    for badge in badges:
        cid = badge.get("credly_id")
        if cid and cid not in credly_ids:
            issues.append(f"google_skills badge {badge.get('id')} references missing credly id {cid}")
    for badge in credly_badges:
        sid = badge.get("google_skills_id")
        if sid and sid not in skills_ids:
            issues.append(f"credly badge {badge.get('id')} references missing google skills id {sid}")
    if totals.get("verified_on_credly") != sum(1 for b in cloud if b.get("credly_id")):
        issues.append("google_skills.totals.verified_on_credly mismatch")

    items = hof.get("items") or []
    hof_totals = hof.get("totals") or {}
    if hof_totals.get("distinct_achievements") != len(items):
        issues.append("hall_of_fame.totals.distinct_achievements mismatch")
    if hof_totals.get("archived") != sum(1 for i in items if i.get("archived")):
        issues.append("hall_of_fame.totals.archived mismatch")
    if hof_totals.get("active") != sum(1 for i in items if not i.get("archived")):
        issues.append("hall_of_fame.totals.active mismatch")
    item_ids = [i.get("id") for i in items]
    if len(item_ids) != len(set(item_ids)):
        issues.append("hall_of_fame.items has duplicate ids")
    for index, item in enumerate(items):
        try:
            iso_date_or_raise(item.get("issued"), f"hall_of_fame.items[{index}]")
        except ValueError as exc:
            issues.append(str(exc))
        if not item.get("primary_url") or not item.get("title"):
            issues.append(f"hall_of_fame.items[{index}] missing title/primary_url")
        if item.get("group") == "cloud" and not item.get("verified"):
            issues.append(f"hall_of_fame.items[{index}] is a cloud badge but not marked verified")

    for filename in (
        "achievements.json",
        "achievements.js",
        "ShivamKR12-google-skills.txt",
        "ShivamKR12-credly-badges.txt",
        "hall-of-fame-preview.html",
    ):
        path = out_dir / filename
        if not path.exists() or path.stat().st_size == 0:
            issues.append(f"missing or empty output file: {path}")
    return issues


def cmd_check(args: argparse.Namespace) -> int:
    out_dir = Path(args.out_dir).resolve() if args.out_dir else ROOT / "data"
    path = out_dir / "achievements.json"
    if not path.exists():
        print(f"ERROR: {path} not found. Run: python tools/achievements_manager.py sync")
        return 1
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    issues = validate_data(data, out_dir)
    if issues:
        print(f"FAILED: {len(issues)} issue(s)")
        for issue in issues:
            print(f"  - {issue}")
        return 1
    skills = data["google_skills"]["totals"]
    hof = data["hall_of_fame"]["totals"]
    print(
        "OK: "
        f"{skills['earned']} Google Skills badges ({skills['google_cloud_skill_badges']} cloud, "
        f"{skills['ai_boost_bites']} AI Boost Bites, {skills['archived_deprecated']} archived) | "
        f"{data['credly']['totals']['badges']} Credly badges | "
        f"{hof['developer_program_badges']} g.dev badges | "
        f"{hof['distinct_achievements']} Hall of Fame items"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # pragma: no cover - older streams
        pass

    parser = argparse.ArgumentParser(
        prog="achievements_manager.py",
        description="Fetch and export ShivamKR12's Google Skills, Credly and g.dev credentials.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    sync_parser = subparsers.add_parser("sync", help="fetch live public profiles and regenerate all outputs")
    sync_parser.add_argument("--out-dir", default=None, help="output directory (default: <repo>/data)")
    sync_parser.set_defaults(func=cmd_sync)

    check_parser = subparsers.add_parser("check", help="validate the generated achievements dataset and outputs")
    check_parser.add_argument("--out-dir", default=None, help="output directory (default: <repo>/data)")
    check_parser.set_defaults(func=cmd_check)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:  # noqa: BLE001 - print a concise failure reason
        sys.stderr.write(f"ERROR: {exc}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
