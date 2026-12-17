#!/usr/bin/env python3
"""Export itch.io profile data for shivamkr12 to one UTF-8 text file.

Combines cached itch.io API v1 responses (me, my-games, game details, uploads)
with cached public profile/game HTML pages parsed with BeautifulSoup.
The API key is not stored in this script or written into the export.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

SRC = Path(r"C:\Users\Shivam\AppData\Local\Temp\opencode\itch-pages")
TMP = Path(r"C:\Users\Shivam\AppData\Local\Temp\opencode")
API_ME = TMP / "itch-me.json"
API_MY_GAMES = TMP / "itch-my-games.json"
API_GAMES = TMP / "itch-api-games.json"
API_UPLOADS = TMP / "itch-api-uploads.json"
OUT = Path(r"D:\ShivamKR12-itch-games.txt")
PROFILE_URL = "https://shivamkr12.itch.io/"
BASE_URL = "https://shivamkr12.itch.io"

SEP = "=" * 80
SUB = "-" * 80

PLATFORM_FIELDS = (
    ("Windows", "p_windows"),
    ("macOS", "p_osx"),
    ("Linux", "p_linux"),
    ("Android", "p_android"),
)


# ---------------------------------------------------------------------------
# HTML -> readable Markdown-style text helpers
# ---------------------------------------------------------------------------

def norm_ws(value: str) -> str:
    return re.sub(r"\s+", " ", value)


def inline_md(node) -> str:
    if isinstance(node, Comment):
        return ""
    if isinstance(node, NavigableString):
        return norm_ws(str(node))
    if not isinstance(node, Tag):
        return ""

    name = node.name
    if name == "br":
        return "\n"

    inner = "".join(inline_md(child) for child in node.children)
    if name in ("strong", "b", "em", "i", "code"):
        text = inner.strip()
        if not text:
            return inner
        mark = {"strong": "**", "b": "**", "em": "*", "i": "*", "code": "`"}[name]
        lead = " " if inner[:1].isspace() else ""
        trail = " " if inner[-1:].isspace() else ""
        return f"{lead}{mark}{text}{mark}{trail}"
    if name == "a":
        href = (node.get("href") or "").strip()
        text = inner.strip()
        if not text:
            return ""
        if not href or href.startswith("javascript:"):
            return inner
        if text.rstrip("/") == href.rstrip("/"):
            return href
        return f"[{text}]({href})"
    return inner


def plain_inline(node) -> str:
    if isinstance(node, Comment):
        return ""
    if isinstance(node, NavigableString):
        return norm_ws(str(node))
    if not isinstance(node, Tag):
        return ""
    if node.name == "br":
        return " "
    return "".join(plain_inline(child) for child in node.children)


BLOCK_TAGS = {
    "h1", "h2", "h3", "h4", "h5", "h6", "p", "ul", "ol", "table",
    "blockquote", "pre", "div", "section", "hr",
}


def render_list(el: Tag) -> str:
    lines = []
    ordered = el.name == "ol"
    index = 1
    for li in el.find_all("li", recursive=False):
        nested_lists = li.find_all(["ul", "ol"], recursive=False)
        parts = []
        for child in li.children:
            if isinstance(child, Tag) and child.name in ("ul", "ol"):
                continue
            if isinstance(child, Tag):
                parts.append(inline_md(child))
            elif isinstance(child, NavigableString) and not isinstance(child, Comment):
                parts.append(norm_ws(str(child)))
        text = re.sub(r"\s+", " ", "".join(parts)).strip()
        prefix = f"{index}. " if ordered else "- "
        if text:
            lines.append(prefix + text)
        for nested in nested_lists:
            lines.extend("  " + line for line in render_list(nested).splitlines())
        index += 1
    return "\n".join(lines)


def render_table(el: Tag) -> str:
    rows = []
    for tr in el.find_all("tr"):
        in_thead = tr.find_parent("thead") is not None
        cells = []
        for cell in tr.find_all(["td", "th"], recursive=False):
            text = inline_md(cell).strip().replace("\n", " ")
            text = re.sub(r"\s+", " ", text).replace("|", "\\|")
            cells.append(text)
        if cells:
            rows.append((in_thead, cells))
    if not rows:
        return ""
    out = []
    for i, (is_head, cells) in enumerate(rows):
        out.append("| " + " | ".join(cells) + " |")
        if i == 0 and (is_head or any(head for head, _ in rows[1:])):
            out.append("| " + " | ".join(["---"] * len(cells)) + " |")
    return "\n".join(out)


def render_blocks(root: Tag) -> list[str]:
    blocks: list[str] = []
    buf: list[str] = []

    def flush() -> None:
        text = re.sub(r"[ \t]+", " ", "".join(buf)).strip()
        if text:
            blocks.append(text)
        buf.clear()

    for child in root.children:
        if isinstance(child, Comment):
            continue
        if isinstance(child, NavigableString):
            buf.append(norm_ws(str(child)))
            continue
        if not isinstance(child, Tag):
            continue

        name = child.name
        if name not in BLOCK_TAGS:
            buf.append(inline_md(child))
            continue

        flush()
        if name in ("h1", "h2", "h3", "h4", "h5", "h6"):
            text = re.sub(r"\s+", " ", plain_inline(child)).strip()
            if text:
                blocks.append("#" * int(name[1]) + " " + text)
        elif name == "p":
            text = inline_md(child).strip()
            if text:
                blocks.append(text)
        elif name in ("ul", "ol"):
            text = render_list(child)
            if text:
                blocks.append(text)
        elif name == "table":
            text = render_table(child)
            if text:
                blocks.append(text)
        elif name == "blockquote":
            text = "\n".join("> " + line for line in render_blocks(child))
            if text:
                blocks.append(text)
        elif name == "pre":
            blocks.append("```\n" + child.get_text() + "\n```")
        elif name == "hr":
            blocks.append("---")
        else:
            blocks.extend(render_blocks(child))
    flush()
    return blocks


def html_to_md(el: Tag | None) -> str:
    if el is None:
        return ""
    return "\n\n".join(render_blocks(el)).strip()


# ---------------------------------------------------------------------------
# Page parsing helpers
# ---------------------------------------------------------------------------

def clean_text(el: Tag | None, sep: str = " ") -> str:
    if el is None:
        return ""
    return re.sub(r"\s+", " ", el.get_text(sep, strip=True)).strip()


def extract_call_json(html_text: str, function_name: str):
    idx = html_text.find(function_name + "(")
    if idx == -1:
        return None
    brace = html_text.find("{", idx)
    if brace == -1:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(html_text[brace:])
        return obj
    except json.JSONDecodeError:
        return None


def format_abbr_date(abbr: Tag | None) -> str | None:
    if abbr is None:
        return None
    title = (abbr.get("title") or "").strip()
    relative = clean_text(abbr)
    if title and relative and relative != title:
        return f"{title} ({relative})"
    return title or relative or None


def meta_content(soup: BeautifulSoup, *, name: str | None = None, prop: str | None = None) -> str | None:
    if name is not None:
        tag = soup.find("meta", attrs={"name": name})
    else:
        tag = soup.find("meta", attrs={"property": prop})
    if tag is None:
        return None
    value = (tag.get("content") or "").strip()
    return value or None


def platform_list(obj: dict) -> list[str]:
    return [label for label, key in PLATFORM_FIELDS if obj.get(key)]


def format_bytes(size) -> str:
    if size is None:
        return "(not listed)"
    try:
        n = int(size)
    except (TypeError, ValueError):
        return str(size)
    if n < 1024:
        return f"{n:,} bytes"
    value = float(n)
    for unit in ("KiB", "MiB", "GiB", "TiB"):
        value /= 1024.0
        if value < 1024.0 or unit == "TiB":
            return f"{value:.2f} {unit} ({n:,} bytes)"
    return f"{n:,} bytes"


def yes_no(value) -> str:
    return "yes" if value else "no"


def format_utc(value) -> str:
    if not value:
        return "(not listed)"
    return f"{value} UTC"


def parse_uploads(container: Tag | None) -> list[dict]:
    if container is None:
        return []
    uploads = []
    for upload in container.select(".upload"):
        dl_btn = upload.select_one(".download_btn")
        upload_id = dl_btn.get("data-upload_id") if dl_btn else None
        name_el = upload.select_one(".upload_name strong.name")
        file_name = clean_text(name_el) if name_el else ""
        if not file_name and name_el is not None:
            file_name = (name_el.get("title") or "").strip()

        file_size = clean_text(upload.select_one(".file_size")) or None

        platforms = []
        for icon in upload.select(".download_platforms .icon"):
            title = (icon.get("title") or "").strip()
            if not title:
                continue
            if title.startswith("Download for "):
                title = title[len("Download for "):]
            if title not in platforms:
                platforms.append(title)
        if not platforms:
            ptext = clean_text(upload.select_one(".download_platforms"))
            if ptext:
                platforms = [ptext]

        version = clean_text(upload.select_one(".version_name"))
        if version.startswith("Version "):
            version = version[len("Version "):]
        version = version or None

        date_el = upload.select_one(".version_date abbr") or upload.select_one(".upload_date abbr")
        date = format_abbr_date(date_el)

        uploads.append({
            "upload_id": upload_id,
            "name": file_name,
            "size": file_size,
            "platforms": platforms,
            "version": version,
            "date": date,
        })
    return uploads


def merge_uploads(public_uploads: list[dict], api_uploads: list[dict]) -> list[dict]:
    """Merge API upload records with the upload details shown on the public page."""
    public_by_id = {str(u["upload_id"]): u for u in public_uploads if u.get("upload_id")}
    merged = []
    seen = set()
    ordered = sorted(api_uploads or [], key=lambda u: (u.get("position") or 0, u.get("id") or 0))
    for au in ordered:
        uid = str(au.get("id"))
        seen.add(uid)
        pu = public_by_id.get(uid)
        build = au.get("build") or {}
        merged.append({
            "upload_id": uid,
            "name": au.get("filename") or (pu or {}).get("name") or "",
            "display_name": au.get("display_name") or None,
            "size_bytes": au.get("size"),
            "type": au.get("type") or None,
            "channel": au.get("channel_name") or None,
            "storage": au.get("storage") or None,
            "platforms": platform_list(au),
            "build_user_version": build.get("user_version") or None,
            "build_version": build.get("version"),
            "build_state": build.get("state"),
            "build_id": au.get("build_id") or build.get("id"),
            "created_at": au.get("created_at"),
            "updated_at": au.get("updated_at"),
            "md5": au.get("md5_hash") or None,
            "demo": bool(au.get("demo")),
            "preorder": bool(au.get("preorder")),
            "position": au.get("position"),
            "public_listed": pu is not None,
            "public_platforms": (pu or {}).get("platforms") or [],
            "public_size": (pu or {}).get("size"),
            "public_version": (pu or {}).get("version"),
            "public_date": (pu or {}).get("date"),
        })
    for pu in public_uploads:
        uid = str(pu.get("upload_id"))
        if uid in seen:
            continue
        merged.append({
            "upload_id": uid,
            "name": pu.get("name") or "",
            "display_name": None,
            "size_bytes": None,
            "type": None,
            "channel": None,
            "storage": None,
            "platforms": [],
            "build_user_version": None,
            "build_version": None,
            "build_state": None,
            "build_id": None,
            "created_at": None,
            "updated_at": None,
            "md5": None,
            "demo": False,
            "preorder": False,
            "position": None,
            "public_listed": True,
            "public_platforms": pu.get("platforms") or [],
            "public_size": pu.get("size"),
            "public_version": pu.get("version"),
            "public_date": pu.get("date"),
        })
    return merged


def parse_devlog_page(path: Path, url: str, list_title: str, list_date: str | None) -> dict:
    raw = path.read_bytes().decode("utf-8", errors="strict")
    soup = BeautifulSoup(raw, "html.parser")

    title = clean_text(soup.select_one("h1")) or list_title
    published_iso = None
    for script in soup.find_all("script", type="application/ld+json"):
        text = script.string or ""
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("@type") == "BlogPosting":
            published_iso = data.get("datePublished")
            break

    displayed = None
    meta_span = soup.select_one(".post_meta span[title]")
    if meta_span is not None:
        displayed = clean_text(meta_span)
    body = html_to_md(soup.select_one(".post_body")) or None
    files = parse_uploads(soup.select_one(".post_files"))

    return {
        "title": title,
        "url": url,
        "published_iso": published_iso,
        "published_display": displayed or list_date,
        "body": body,
        "files": files,
    }


def parse_game(slug: str, card: dict, api_game: dict, api_upload_list: list[dict]) -> dict:
    path = SRC / f"{slug}.html"
    raw = path.read_bytes().decode("utf-8", errors="strict")
    soup = BeautifulSoup(raw, "html.parser")

    title_el = soup.select_one("h1.game_title")
    name = clean_text(title_el) if title_el else card["title"]
    page_title = clean_text(soup.title) if soup.title else None
    url = f"{BASE_URL}/{slug}"

    itch_path = meta_content(soup, name="itch:path")
    game_id = None
    if itch_path:
        m = re.search(r"(\d+)$", itch_path)
        if m:
            game_id = m.group(1)

    view_cfg = extract_call_json(raw, "init_ViewHtmlGame") or extract_call_json(raw, "init_ViewGame") or {}
    game_cfg = view_cfg.get("game") or {}
    if game_cfg.get("id") is not None:
        game_id = str(game_cfg["id"])

    api_id = str(api_game["id"]) if api_game.get("id") is not None else None
    if game_id and api_id and game_id != api_id:
        raise SystemExit(f"{slug}: page game ID {game_id} != API game ID {api_id}")
    if not game_id:
        game_id = api_id

    info_rows = []
    author_url = PROFILE_URL
    for tr in soup.select(".game_info_panel_widget table tr"):
        tds = tr.find_all("td")
        if len(tds) < 2:
            continue
        key = clean_text(tds[0])
        cell = tds[1]
        if key == "Updated":
            value = format_abbr_date(cell.find("abbr")) or clean_text(cell)
        elif key in ("Platforms", "Tags", "Genre"):
            anchors = cell.find_all("a")
            if anchors:
                value = ", ".join(clean_text(a) for a in anchors if clean_text(a))
            else:
                value = re.sub(r"\s+,\s*", ", ", clean_text(cell))
        else:
            value = clean_text(cell)
        info_rows.append((key, value))
        if key == "Author":
            a = cell.find("a", href=True)
            if a and a["href"].startswith("https://shivamkr12.itch.io"):
                author_url = PROFILE_URL if a["href"].rstrip("/") == BASE_URL else a["href"]
    info_map = dict(info_rows)

    author = info_map.get("Author") or "Shivam"
    short_description = meta_content(soup, name="description") or card["desc"] or None

    header_el = soup.select_one(".header_buy_row p")
    header_text = clean_text(header_el) if header_el else None

    type_name = game_cfg.get("type_name")
    type_id = game_cfg.get("type")
    min_price = game_cfg.get("min_price")
    actual_price = game_cfg.get("actual_price")
    is_free = min_price == 0 and actual_price == 0
    price = "Free" if is_free else f"not marked free (min_price={min_price}, actual_price={actual_price})"
    listing_meta = (
        f"type_name={type_name}; type={type_id}; "
        f"min_price={min_price}; actual_price={actual_price}"
    )

    # Descriptions / install instructions
    main_parts: list[str] = []
    instruction_parts: list[str] = []
    saw_empty_description = False
    for desc in soup.select(".formatted_description"):
        target = instruction_parts if desc.find_parent(class_="download_instructions") is not None else main_parts
        if desc.select_one(".empty_text"):
            saw_empty_description = True
            continue
        text = html_to_md(desc)
        if text:
            target.append(text)
    description = "\n\n".join(main_parts) or None
    instructions = "\n\n".join(instruction_parts) or None
    description_empty_notice = saw_empty_description and not description

    public_uploads = parse_uploads(soup.select_one(".upload_list_widget"))
    browser_upload_listed = any("Play in browser" in p for u in public_uploads for p in u["platforms"])
    uploads = merge_uploads(public_uploads, api_upload_list)
    api_only_upload_count = sum(1 for u in uploads if not u["public_listed"])
    html_upload_present = any(
        u["type"] == "html" or any("Play in browser" in p for p in u["public_platforms"])
        for u in uploads
    )

    # HTML embed
    embed = None
    embed_widget = soup.select_one(".html_embed_widget")
    if embed_widget is not None:
        frame = embed_widget.select_one(".game_frame")
        embed_cfg = extract_call_json(raw, "init_HtmlEmbed") or {}
        width = (frame.get("data-width") if frame is not None else None) or embed_cfg.get("width")
        height = (frame.get("data-height") if frame is not None else None) or embed_cfg.get("height")
        embed_src = None
        placeholder = embed_widget.select_one(".iframe_placeholder[data-iframe]")
        if placeholder is not None:
            iframe_soup = BeautifulSoup(placeholder["data-iframe"], "html.parser")
            iframe = iframe_soup.find("iframe")
            if iframe is not None:
                embed_src = iframe.get("src")
        if not embed_src:
            iframe = embed_widget.find("iframe")
            if iframe is not None:
                embed_src = iframe.get("src")
        embed = {
            "widget_id": embed_widget.get("id"),
            "url": embed_src,
            "width": width,
            "height": height,
        }

    api_embed = api_game.get("embed") or None
    if (embed is not None) != (api_embed is not None):
        raise SystemExit(
            f"{slug}: page embed presence ({embed is not None}) != API embed presence ({api_embed is not None})"
        )

    # Cover and screenshots
    cover = meta_content(soup, prop="og:image")
    screenshots = []
    for anchor in soup.select(".screenshot_list a"):
        href = (anchor.get("href") or "").strip()
        img = anchor.find("img")
        thumb = (img.get("src") or "").strip() if img is not None else None
        sid = (img.get("data-screenshot_id") if img is not None else None) or None
        if href:
            screenshots.append({"url": href, "thumbnail": thumb, "id": sid})
    if not screenshots:
        for img in soup.select(".screenshot_list img.screenshot"):
            src = (img.get("src") or "").strip()
            if src:
                screenshots.append({"url": src, "thumbnail": src, "id": img.get("data-screenshot_id") or None})

    # Public devlogs (only Pong has one)
    devlogs = []
    for li in soup.select(".game_devlog li"):
        anchor = li.find("a", href=True)
        if anchor is None:
            continue
        devlog_url = anchor["href"]
        list_title = clean_text(anchor)
        date_el = li.select_one(".post_date abbr")
        list_date = format_abbr_date(date_el)
        cached_path = SRC / f"{slug}-devlog-1.html"
        if cached_path.exists():
            devlogs.append(parse_devlog_page(cached_path, devlog_url, list_title, list_date))
        else:
            devlogs.append({
                "title": list_title,
                "url": devlog_url,
                "published_iso": None,
                "published_display": list_date,
                "body": None,
                "files": [],
            })

    return {
        "name": name,
        "slug": slug,
        "url": url,
        "itch_path": itch_path,
        "game_id": game_id,
        "page_title": page_title,
        "author": author,
        "author_url": author_url,
        "short_description": short_description,
        "header_text": header_text,
        "price": price,
        "listing_meta": listing_meta,
        "info_rows": info_rows,
        "description": description,
        "description_empty_notice": description_empty_notice,
        "instructions": instructions,
        "uploads": uploads,
        "api": api_game,
        "api_embed": api_embed,
        "api_upload_count": len(api_upload_list),
        "public_upload_count": len(public_uploads),
        "api_only_upload_count": api_only_upload_count,
        "html_upload_present": html_upload_present,
        "embed": embed,
        "browser_upload_listed": browser_upload_listed,
        "cover": cover,
        "screenshots": screenshots,
        "devlogs": devlogs,
    }


# ---------------------------------------------------------------------------
# Load profile, API data, and build export
# ---------------------------------------------------------------------------

def main() -> None:
    profile_html = (SRC / "profile.html").read_bytes().decode("utf-8", errors="strict")
    profile_soup = BeautifulSoup(profile_html, "html.parser")

    profile_name = clean_text(profile_soup.select_one(".user_page .header h1")) or "Shivam"
    bio_md = html_to_md(profile_soup.select_one(".user_profile"))
    github_link = None
    for anchor in profile_soup.select(".user_profile a[href]"):
        href = anchor["href"]
        if "github.com" in href:
            github_link = href
            break

    cards = []
    for cell in profile_soup.select(".game_cell"):
        link = cell.select_one(".game_title a[href]")
        if link is None:
            continue
        m = re.match(r"https://shivamkr12\.itch\.io/([^/?#]+)/?$", link["href"])
        if not m:
            continue
        slug = m.group(1)
        genre_el = cell.select_one(".game_genre")
        desc_el = cell.select_one(".game_text")
        cards.append({
            "slug": slug,
            "id": cell.get("data-game_id"),
            "title": clean_text(link),
            "genre": clean_text(genre_el) if genre_el else "",
            "desc": clean_text(desc_el) if desc_el else "",
        })

    cached_slugs = (SRC / "slugs.txt").read_text(encoding="utf-8").split()
    card_slugs = [c["slug"] for c in cards]
    if card_slugs != cached_slugs:
        if set(card_slugs) != set(cached_slugs):
            raise SystemExit(
                f"Profile cards and cached pages differ: cards={card_slugs} cached={cached_slugs}"
            )
        slugs = card_slugs
    else:
        slugs = cached_slugs
    card_map = {c["slug"]: c for c in cards}

    # Load API data (key is not stored in these cached files)
    me_user = (json.loads(API_ME.read_text(encoding="utf-8")) or {}).get("user") or {}
    my_games = (json.loads(API_MY_GAMES.read_text(encoding="utf-8")) or {}).get("games") or []
    api_details = json.loads(API_GAMES.read_text(encoding="utf-8"))
    api_uploads_raw = json.loads(API_UPLOADS.read_text(encoding="utf-8"))

    stats_by_id = {str(g["id"]): g for g in my_games}
    if len(my_games) != len(slugs):
        raise SystemExit(f"API my-games returned {len(my_games)} games; cached profile has {len(slugs)}")
    if set(api_details) != set(stats_by_id):
        raise SystemExit("API game-detail IDs do not match my-games IDs")
    unknown_upload_games = [gid for gid in api_uploads_raw if gid not in stats_by_id]
    if unknown_upload_games:
        raise SystemExit(f"API uploads reference unknown game IDs: {unknown_upload_games}")

    api_by_id = {}
    for gid, detail in api_details.items():
        if not isinstance(detail, dict):
            raise SystemExit(f"API game detail for {gid} is not an object")
        merged_game = dict(detail)
        merged_game.update(stats_by_id[gid])
        api_by_id[gid] = merged_game

    api_by_slug = {}
    for gid, api_game in api_by_id.items():
        game_url = (api_game.get("url") or "").rstrip("/")
        if not game_url.startswith(BASE_URL + "/"):
            raise SystemExit(f"API game {gid} has unexpected URL: {game_url!r}")
        api_slug = game_url.rsplit("/", 1)[-1]
        if api_slug in api_by_slug:
            raise SystemExit(f"Duplicate API slug: {api_slug}")
        api_by_slug[api_slug] = api_game

    missing_api = [s for s in slugs if s not in api_by_slug]
    extra_api = [s for s in api_by_slug if s not in slugs]
    if missing_api or extra_api:
        raise SystemExit(
            f"API/public slug mismatch: missing_api={missing_api} extra_api={extra_api}"
        )

    for gid, uploads in api_uploads_raw.items():
        for upload in uploads:
            if str(upload.get("game_id")) != str(gid):
                raise SystemExit(f"Upload {upload.get('id')} game_id != {gid}")

    games = [
        parse_game(
            slug,
            card_map[slug],
            api_by_slug[slug],
            api_uploads_raw.get(str(api_by_slug[slug]["id"]), []),
        )
        for slug in slugs
    ]

    total_views = sum(g["api"].get("views_count") or 0 for g in games)
    total_downloads = sum(g["api"].get("downloads_count") or 0 for g in games)
    total_purchases = sum(g["api"].get("purchases_count") or 0 for g in games)
    total_uploads_api = sum(g["api_upload_count"] for g in games)
    total_uploads_public = sum(g["public_upload_count"] for g in games)
    total_uploads_api_only = sum(g["api_only_upload_count"] for g in games)
    total_upload_bytes = sum(u["size_bytes"] or 0 for g in games for u in g["uploads"])
    published_count = sum(1 for g in games if g["api"].get("published"))
    default_type_games = [g for g in games if g["api"].get("type") == "default"]
    html_type_games = [g for g in games if g["api"].get("type") == "html"]
    html_upload_games = [g for g in games if g["html_upload_present"]]
    total_screenshots = sum(len(g["screenshots"]) for g in games)
    total_devlogs = sum(len(g["devlogs"]) for g in games)
    embedded = [g for g in games if g["embed"]]
    upload_only_browser = [g for g in games if not g["embed"] and g["browser_upload_listed"]]
    with_uploads = [g for g in games if g["uploads"]]
    with_desc = [g for g in games if g["description"]]
    with_instructions = [g for g in games if g["instructions"]]
    with_cover = [g for g in games if g["cover"]]
    with_shots = [g for g in games if g["screenshots"]]
    all_free = (
        all(g["price"] == "Free" for g in games)
        and all((g["api"].get("min_price") or 0) == 0 and not g["api"].get("can_be_bought") for g in games)
    )
    all_published = published_count == len(games)
    leaderboard = sorted(
        games,
        key=lambda g: (g["api"].get("views_count") or 0, g["api"].get("downloads_count") or 0),
        reverse=True,
    )

    lines: list[str] = []
    add = lines.append

    add(SEP)
    add(f"ITCH.IO GAME EXPORT - {profile_name} (shivamkr12)")
    add(SEP)
    generated = datetime.now().astimezone().isoformat(timespec="seconds")
    add(f"Generated: {generated}")
    add(f"Profile: {PROFILE_URL}")
    add(f"Profile name: {profile_name}")
    add(
        "itch.io account (API): "
        f"username={me_user.get('username')}; display_name={me_user.get('display_name')}; "
        f"user_id={me_user.get('id')}; developer={yes_no(me_user.get('developer'))}; "
        f"gamer={yes_no(me_user.get('gamer'))}"
    )
    add(f"GitHub link on profile: {github_link or '(none)'}")
    add("Data source: itch.io API v1 (me, my-games, game/{id}, game/{id}/uploads) plus public profile and game HTML pages")
    add("API authentication: user-provided itch.io API key (key is not stored in this export or script)")
    add("Tooling note: butler was not available; data was collected with Python requests + BeautifulSoup. API timestamps are UTC.")
    add("Statistics note: views, downloads, and purchases are as returned by the itch.io API at generation time. Ratings/reviews are not exposed by the API or public pages.")
    add("Relative dates on public-page uploads (for example \"23 days ago\") are as shown when the cached pages were fetched.")
    add("")
    add("PROFILE BIO")
    add(SUB)
    for line in (bio_md.splitlines() if bio_md else ["(none)"]):
        add(line)
    add("")
    add("SUMMARY")
    add(SUB)
    add(f"Games returned by API: {len(my_games)} (public profile cards: {len(games)}; published: {published_count})")
    add(
        f"Price: {'all games listed as Free (API min_price=0, can_be_bought=no)' if all_free else 'mixed (see each game)'}; "
        f"published: {'all' if all_published else f'{published_count}/{len(games)}'}"
    )
    add(f"API type breakdown: default={len(default_type_games)}, html={len(html_type_games)}")
    add(f"Total views: {total_views:,}")
    add(f"Total downloads: {total_downloads:,}")
    add(f"Total purchases: {total_purchases:,}")
    add(f"Browser-embedded games: {len(embedded)}")
    add(f"Games with an HTML upload (API): {len(html_upload_games)}")
    add(
        "Browser-playable upload listed on public page (not embedded on page): "
        f"{len(upload_only_browser)}"
        + (f" ({', '.join(g['name'] for g in upload_only_browser)})" if upload_only_browser else "")
    )
    add(f"Games with uploads (API): {len(with_uploads)}")
    add(
        f"Total uploads (API): {total_uploads_api} "
        f"(public page listings: {total_uploads_public}; API-only HTML builds: {total_uploads_api_only})"
    )
    add(f"Total upload size (API): {format_bytes(total_upload_bytes)}")
    add(f"Games with cover image: {len(with_cover)}")
    add(f"Games with screenshots: {len(with_shots)} (total screenshots: {total_screenshots})")
    add(f"Games with description text: {len(with_desc)}")
    add(f"Games with download/install instructions: {len(with_instructions)}")
    add(f"Devlogs published: {total_devlogs}")
    add("Ratings/reviews: not exposed by the itch.io API v1 or public game pages.")
    add("Where uploads exist, downloads are available through each game page; itch.io generates temporary download links in the browser.")
    add("")
    add("TOP GAMES BY VIEWS (itch.io API)")
    add(SUB)
    for rank, game in enumerate(leaderboard[:5], 1):
        api = game["api"]
        add(
            f"{rank:2d}. {game['name']} ({game['slug']}) - "
            f"views: {api.get('views_count') or 0}, "
            f"downloads: {api.get('downloads_count') or 0}, "
            f"purchases: {api.get('purchases_count') or 0}"
        )
    add("")
    add("INDEX")
    add(SUB)

    for idx, game in enumerate(games, 1):
        if game["embed"]:
            browser_label = "embed"
        elif game["browser_upload_listed"]:
            browser_label = "upload only"
        else:
            browser_label = "no"
        desc_label = "yes" if game["description"] else "no"
        api = game["api"]
        add(
            f"{idx:3d}. {game['name']} ({game['slug']}) - {game['price']} - "
            f"views: {api.get('views_count') or 0} - downloads: {api.get('downloads_count') or 0} - "
            f"browser: {browser_label} - uploads: {len(game['uploads'])} - "
            f"screenshots: {len(game['screenshots'])} - description: {desc_label}"
        )

    for idx, game in enumerate(games, 1):
        api = game["api"]
        add("")
        add(SEP)
        add(f"GAME {idx}/{len(games)}: {game['name']}")
        add(SEP)
        add(f"Name: {game['name']}")
        add(f"Slug: {game['slug']}")
        add(f"URL: {game['url']}")
        add(f"itch.io path: {game['itch_path'] or '(not listed)'}")
        add(f"itch.io game ID: {game['game_id'] or '(not listed)'}")
        add(f"Page title: {game['page_title'] or '(not listed)'}")
        add(f"Author: {game['author']}")
        add(f"Author URL: {game['author_url']}")
        add(f"Short description: {game['short_description'] or '(none)'}")
        add(f"Page header text: {game['header_text'] or '(none)'}")
        add(f"Price: {game['price']}")
        add(f"Listing metadata (page): {game['listing_meta']}")

        add("API statistics (itch.io API v1, UTC timestamps):")
        add(f"    Views: {api.get('views_count') if api.get('views_count') is not None else '(not available)'}")
        add(f"    Downloads: {api.get('downloads_count') if api.get('downloads_count') is not None else '(not available)'}")
        add(f"    Purchases: {api.get('purchases_count') if api.get('purchases_count') is not None else '(not available)'}")
        add(f"    Published: {yes_no(api.get('published'))}")
        add(f"    Classification: {api.get('classification') or '(not listed)'}")
        add(f"    Type: {api.get('type') or '(not listed)'}")
        add(f"    Min price: {api.get('min_price') if api.get('min_price') is not None else '(not listed)'}")
        add(f"    Can be bought: {yes_no(api.get('can_be_bought'))}")
        add(f"    Has demo: {yes_no(api.get('has_demo'))}")
        add(f"    In press system: {yes_no(api.get('in_press_system'))}")
        add(f"    Native platform flags (API): {', '.join(platform_list(api)) or '(none)'}")
        add(f"    Created at (UTC): {format_utc(api.get('created_at'))}")
        add(f"    Published at (UTC): {format_utc(api.get('published_at'))}")

        add(f"Playable in browser (embed): {'yes' if game['embed'] else 'no'}")
        add(f"Browser-playable upload listed: {'yes' if game['browser_upload_listed'] else 'no'}")
        add(f"HTML upload present (API): {'yes' if game['html_upload_present'] else 'no'}")
        add("About:")
        if game["info_rows"]:
            for key, value in game["info_rows"]:
                add(f"    {key}: {value or '(not listed)'}")
        else:
            add("    (none)")

        add("Description:")
        if game["description"]:
            add("----- BEGIN DESCRIPTION -----")
            add(game["description"])
            add("----- END DESCRIPTION -----")
        elif game["description_empty_notice"]:
            add("    (none - game page shows \"There doesn't appear to be anything here.\")")
        else:
            add("    (none - no description provided on page)")

        add("Download & install instructions:")
        if game["instructions"]:
            add("----- BEGIN DOWNLOAD & INSTALL INSTRUCTIONS -----")
            add(game["instructions"])
            add("----- END DOWNLOAD & INSTALL INSTRUCTIONS -----")
        else:
            add("    (none)")

        add(
            f"Uploads (API: {game['api_upload_count']}; public page listings: {game['public_upload_count']}; "
            f"API-only: {game['api_only_upload_count']}):"
        )
        if game["uploads"]:
            for upload in game["uploads"]:
                add(f"    - File: {upload['name'] or '(not listed)'}")
                add(f"      Upload ID: {upload['upload_id'] or '(not listed)'}")
                if upload["display_name"] and upload["display_name"] != upload["name"]:
                    add(f"      Display name: {upload['display_name']}")
                add(f"      Size: {format_bytes(upload['size_bytes'])}")
                if upload["type"]:
                    add(
                        f"      Type: {upload['type']} | Channel: {upload['channel'] or '(none)'} | "
                        f"Storage: {upload['storage'] or '(not listed)'}"
                    )
                else:
                    add("      Type: (not listed)")
                if upload["platforms"]:
                    platforms_text = ", ".join(upload["platforms"])
                elif upload["type"] == "html":
                    platforms_text = "(none - HTML build)"
                else:
                    platforms_text = "(not listed)"
                add(f"      Platforms (API): {platforms_text}")
                version_bits = []
                if upload["build_user_version"]:
                    version_bits.append(f"{upload['build_user_version']} (build user version)")
                if upload["build_version"] is not None:
                    version_bits.append(f"build version {upload['build_version']}")
                if upload["public_version"]:
                    version_bits.append(f"public page version {upload['public_version']}")
                add(f"      Version: {'; '.join(version_bits) if version_bits else '(not listed)'}")
                add(
                    f"      Created at (UTC): {format_utc(upload['created_at'])} | "
                    f"Updated at (UTC): {format_utc(upload['updated_at'])}"
                )
                build_bits = []
                if upload["build_id"] is not None:
                    build_bits.append(f"ID {upload['build_id']}")
                if upload["build_state"]:
                    build_bits.append(f"state {upload['build_state']}")
                if build_bits:
                    add(f"      Build: {'; '.join(build_bits)}")
                if upload["md5"]:
                    add(f"      MD5: {upload['md5']}")
                if upload["public_listed"]:
                    public_platforms = ", ".join(upload["public_platforms"]) or "(not listed)"
                    add(
                        "      Public page listing: yes "
                        f"(platform: {public_platforms}; size: {upload['public_size'] or '(not listed)'}; "
                        f"date: {upload['public_date'] or '(not listed)'})"
                    )
                else:
                    add("      Public page listing: no (API-only; not shown in public download list)")
                add(
                    f"      Demo: {yes_no(upload['demo'])} | Preorder: {yes_no(upload['preorder'])} | "
                    f"Position: {upload['position'] if upload['position'] is not None else '(not listed)'}"
                )
        else:
            add("    (none)")

        add("Browser embed:")
        if game["embed"]:
            embed = game["embed"]
            add(f"    Embed URL: {embed['url'] or '(not found)'}")
            if embed["width"] and embed["height"]:
                add(f"    Frame size: {embed['width']} x {embed['height']}")
            else:
                add("    Frame size: (not listed)")
            add(f"    Widget ID: {embed['widget_id'] or '(not listed)'}")
            if game["api_embed"]:
                ae = game["api_embed"]
                add(
                    f"    API embed config: {ae.get('width')} x {ae.get('height')}, "
                    f"fullscreen: {yes_no(ae.get('fullscreen'))}"
                )
        else:
            add("    (none)")

        add(f"Cover image: {game['cover'] or '(none)'}")
        add(f"API cover URL: {api.get('cover_url') or '(none)'}")
        if api.get("still_cover_url"):
            add(f"API still cover URL: {api.get('still_cover_url')}")

        add("Screenshots:")
        if game["screenshots"]:
            for shot in game["screenshots"]:
                suffix = f" (screenshot ID: {shot['id']})" if shot["id"] else ""
                add(f"    - {shot['url']}{suffix}")
        else:
            add("    (none)")

        add("Devlog:")
        if game["devlogs"]:
            for d_idx, devlog in enumerate(game["devlogs"], 1):
                if d_idx > 1:
                    add("")
                add(f"    - Title: {devlog['title']}")
                add(f"      URL: {devlog['url']}")
                published = devlog["published_display"] or "(not listed)"
                if devlog["published_iso"]:
                    published = f"{devlog['published_iso']} (listed as {devlog['published_display'] or 'date not shown'})"
                add(f"      Published: {published}")
                if devlog["body"]:
                    add("      Body:")
                    add("----- BEGIN DEVLOG BODY -----")
                    add(devlog["body"])
                    add("----- END DEVLOG BODY -----")
                else:
                    add("      Body: (not cached)")
                if devlog["files"]:
                    add("      Files:")
                    for f in devlog["files"]:
                        add(f"        - File: {f['name'] or '(not listed)'}")
                        add(f"          Size: {f['size'] or '(not listed)'}")
                        add(f"          Platform: {', '.join(f['platforms']) if f['platforms'] else '(not listed)'}")
                        add(f"          Date: {f['date'] or '(not listed)'}")
                else:
                    add("      Files: (none)")
        else:
            add("    (none)")

    content = "\n".join(lines) + "\n"
    OUT.write_text(content, encoding="utf-8", newline="\n")

    print(f"Wrote {OUT} ({OUT.stat().st_size} bytes)")
    print(
        f"Games: {len(games)} | views: {total_views:,} | downloads: {total_downloads:,} | "
        f"purchases: {total_purchases:,}"
    )
    print(
        f"Uploads API: {total_uploads_api} (public: {total_uploads_public}, API-only: {total_uploads_api_only}) | "
        f"size: {format_bytes(total_upload_bytes)}"
    )
    print(f"Screenshots: {total_screenshots} | devlogs: {total_devlogs}")
    print(
        f"Embedded: {len(embedded)} | HTML uploads: {len(html_upload_games)} | "
        f"upload-only browser: {len(upload_only_browser)} | with uploads: {len(with_uploads)}"
    )
    print(
        f"Descriptions: {len(with_desc)} | instructions: {len(with_instructions)} | "
        f"no description: {len(games) - len(with_desc)}"
    )
    print("Embedded games:", ", ".join(g["slug"] for g in embedded))
    print("Upload-only browser games:", ", ".join(g["slug"] for g in upload_only_browser))
    print("No description games:", ", ".join(g["slug"] for g in games if not g["description"]))
    print(
        "Top 5 by views:",
        "; ".join(
            f"{g['name']} ({g['api'].get('views_count') or 0} views, {g['api'].get('downloads_count') or 0} downloads)"
            for g in leaderboard[:5]
        ),
    )


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
