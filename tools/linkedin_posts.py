# tools/linkedin_posts.py

import argparse
import csv
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

PROFILE_URL = "https://www.linkedin.com/in/shivam-kumar-45783a430/"
JSON_PATH = Path("data/posts.json")
JS_PATH = Path("data/posts.js")
ACHIEVEMENTS_PATH = Path("data/achievements.json")
ASSETS_DIR = Path("assets/posts")
EXCERPT_LIMIT = 180
TITLE_LIMIT = 85
MAX_IMAGE_WIDTH = 960
HTTP_HEADERS = {"User-Agent": "Mozilla/5.0"}

HASHTAG_RE = re.compile(r"(?<!\w)#([A-Za-z][A-Za-z0-9_]{1,40})")
URN_RE = re.compile(r"urn:li:[a-zA-Z]+:\d+")
RM_DATE_RE = re.compile(r"on ([A-Za-z]+ \d+, \d{4} at \d+:\d+ [AP]M)")


def normalize_url(raw: str | None) -> str | None:
    url = (raw or "").strip()
    if not url:
        return None
    if url.startswith("http://"):
        url = "https://" + url[len("http://"):]
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        return None
    return url


def infer_media_type(url: str | None, hint: str | None = None) -> str | None:
    if not url:
        return None
    low = url.lower()
    path = urlparse(low).path
    if hint == "badge" or "images.credly.com" in low:
        return "badge"
    if path.endswith(".gif") or "format=gif" in low:
        return "gif"
    if (
        hint == "video"
        or "dms.licdn.com/playlist/vid/" in low
        or any(path.endswith(ext) for ext in (".mp4", ".webm", ".mov", ".m4v", ".m3u8"))
    ):
        return "video"
    return "image"


def extract_post_id(url: str) -> str:
    match = URN_RE.search(url)
    if match:
        return match.group(0)
    digits = re.findall(r"\d{12,}", url)
    if digits:
        return digits[-1]
    return url.rstrip("/").lower()


def clean_date(raw: str | None) -> str:
    text = (raw or "").strip()
    match = re.match(r"(\d{4}-\d{2}-\d{2})", text)
    if match:
        return match.group(1)
    for fmt in ("%Y/%m/%d %H:%M:%S", "%Y/%m/%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(text.split(" UTC")[0].strip(), fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return text[:10] if text else ""


def parse_timestamp(raw: str | None) -> datetime | None:
    text = (raw or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S"):
        try:
            return datetime.strptime(text.split(" UTC")[0].strip(), fmt)
        except ValueError:
            continue
    return None


def clean_commentary(raw: str | None) -> str:
    if not raw:
        return ""
    lines: list[str] = []
    for line in raw.replace("\r\n", "\n").splitlines():
        s = line.strip()
        # Strip stray CSV paragraph-wrapper quotes exported by LinkedIn.
        if s in ('"', '""'):
            lines.append("")
            continue
        if s.startswith('"') and not s.endswith('"') and s.count('"') == 1:
            s = s[1:].lstrip()
        if s.endswith('"') and not s.startswith('"') and s.count('"') == 1:
            s = s[:-1].rstrip()
        if s.startswith('""') and s.endswith('""') and len(s) >= 4:
            s = s[2:-2].strip()
        elif s.startswith('"') and s.endswith('"') and len(s) >= 2:
            s = s[1:-1].strip()
        lines.append(s)
    cleaned = "\n".join(lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned


def extract_tags(commentary: str) -> list[str]:
    seen = set()
    tags = []
    for match in HASHTAG_RE.findall(commentary):
        key = match.lower()
        if key not in seen:
            seen.add(key)
            tags.append(match)
    return tags


def make_title(commentary: str) -> str:
    for line in commentary.splitlines():
        cleaned = re.sub(r"\s+", " ", line).strip()
        if cleaned:
            cleaned = re.sub(r"(?<!\w)#[A-Za-z][A-Za-z0-9_]+", "", cleaned).strip(" -–—:·|\"")
            if not cleaned:
                continue
            if len(cleaned) > TITLE_LIMIT:
                return cleaned[:TITLE_LIMIT].rsplit(" ", 1)[0].rstrip(".,;:") + "…"
            return cleaned
    return "LinkedIn Post"


def make_excerpt(commentary: str) -> str:
    text = re.sub(r"(?<!\w)#[A-Za-z][A-Za-z0-9_]+", "", commentary)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > EXCERPT_LIMIT:
        return text[:EXCERPT_LIMIT].rsplit(" ", 1)[0].rstrip(".,;:") + "…"
    return text


def load_credly_lookup() -> dict[str, dict]:
    if not ACHIEVEMENTS_PATH.exists():
        return {}
    try:
        data = json.loads(ACHIEVEMENTS_PATH.read_text(encoding="utf-8"))
        return {b["id"]: b for b in data.get("credly", {}).get("badges", []) if b.get("id")}
    except Exception:
        return {}


def load_existing_posts() -> dict[str, dict]:
    if not JSON_PATH.exists():
        return {}
    data = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    posts = data.get("posts", [])
    return {p.get("id") or extract_post_id(p["url"]): p for p in posts if p.get("url")}


def save_outputs(posts_by_id: dict[str, dict]) -> None:
    posts = list(posts_by_id.values())
    posts.sort(key=lambda p: (bool(p.get("featured")), p.get("date") or "", p.get("id") or ""), reverse=True)

    payload = {
        "profile_url": PROFILE_URL,
        "totals": {
            "posts": len(posts),
        },
        "posts": posts,
    }
    JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    JSON_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Strip full_text from the browser bundle to keep data/posts.js lean.
    site_posts = []
    for p in posts:
        site_entry = {k: v for k, v in p.items() if k != "full_text"}
        site_posts.append(site_entry)

    site_payload = {
        "profile_url": PROFILE_URL,
        "totals": {"posts": len(site_posts)},
        "posts": site_posts,
    }
    JS_PATH.write_text(
        "/* AUTO-GENERATED by tools/linkedin_posts.py - do not edit directly. */\n"
        f"window.PORTFOLIO_POSTS = {json.dumps(site_payload, indent=2, ensure_ascii=False)};\n",
        encoding="utf-8",
    )
    print(f"Saved {len(posts)} posts -> {JSON_PATH} and {JS_PATH}")


def read_archive_csvs(source_path: Path) -> tuple[list[dict], list[dict]]:
    if not source_path.exists():
        sys.exit(f"Error: file not found: {source_path}")

    rm_rows: list[dict] = []
    if source_path.suffix.lower() == ".zip":
        with zipfile.ZipFile(source_path, "r") as zf:
            matches = [n for n in zf.namelist() if Path(n).name.lower() == "shares.csv"]
            if not matches:
                sys.exit(
                    "Error: Shares.csv not found inside zip. "
                    "Make sure you requested 'Download larger data archive'."
                )
            with zf.open(matches[0], "r") as raw:
                text = raw.read().decode("utf-8-sig", errors="replace")
            rm_matches = [n for n in zf.namelist() if Path(n).name.lower() == "rich_media.csv"]
            if rm_matches:
                with zf.open(rm_matches[0], "r") as raw:
                    rm_text = raw.read().decode("utf-8-sig", errors="replace")
                rm_rows = list(csv.DictReader(io.StringIO(rm_text)))
    else:
        text = source_path.read_text(encoding="utf-8-sig", errors="replace")
        rm_sibling = source_path.with_name("Rich_Media.csv")
        if rm_sibling.exists():
            rm_rows = list(csv.DictReader(io.StringIO(rm_sibling.read_text(encoding="utf-8-sig", errors="replace"))))

    return list(csv.DictReader(io.StringIO(text))), rm_rows


def index_rich_media(rm_rows: list[dict], share_rows: list[dict]) -> dict[str, list[dict]]:
    """Correlate Rich_Media.csv uploads (feed photos/videos/docs) to ShareLink IDs."""
    parsed_shares: list[tuple[str, datetime, str]] = []
    for row in share_rows:
        link = normalize_url(row.get("ShareLink"))
        dt = parse_timestamp(row.get("Date"))
        if link and dt:
            parsed_shares.append((extract_post_id(link), dt, clean_commentary(row.get("ShareCommentary"))))

    by_post: dict[str, list[dict]] = {}
    for row in rm_rows:
        dt_str = row.get("Date/Time") or ""
        link = normalize_url(row.get("Media Link"))
        if not link:
            continue
        low = link.lower()
        # Skip profile avatar uploads and 20px blur placeholders.
        if "profile-displayphoto" in low or "profile-originalphoto" in low or "shrink_20" in low:
            continue

        m = RM_DATE_RE.search(dt_str)
        if not m:
            continue
        rm_dt = datetime.strptime(m.group(1), "%B %d, %Y at %I:%M %p")

        best_id = None
        best_diff = 121.0
        for pid, sdt, _comm in parsed_shares:
            diff = abs((sdt - rm_dt).total_seconds())
            if diff <= best_diff:
                best_diff = diff
                best_id = pid

        if not best_id:
            continue

        hint = "video" if "video" in dt_str.lower() else "image"
        mtype = infer_media_type(link, hint=hint)
        bucket = by_post.setdefault(best_id, [])
        if not any(item["url"] == link for item in bucket):
            bucket.append({"url": link, "type": mtype})

    # Prefer high-res/video first within a post's media list.
    for items in by_post.values():
        items.sort(key=lambda item: (
            0 if item["type"] == "video" else 1,
            0 if "high-res" in item["url"] or "shrink_1280" in item["url"] else 1,
        ))
    return by_post


def enrich_attachment(shared_url: str | None, credly_map: dict[str, dict]) -> tuple[str | None, str | None]:
    if not shared_url:
        return None, None
    match = re.search(r"credly\.com/badges/([0-9a-f-]+)", shared_url, re.IGNORECASE)
    if match and match.group(1) in credly_map:
        badge = credly_map[match.group(1)]
        return badge.get("display_title"), normalize_url(badge.get("image"))
    parsed = urlparse(shared_url)
    host = parsed.netloc.removeprefix("www.")
    return host or shared_url, None


def mirror_media(post_id: str, media_url: str | None, media_type: str | None) -> tuple[str | None, str | None]:
    """Mirror volatile/ad-blocked LinkedIn CDN media into local assets/posts/."""
    if not media_url or media_type == "badge":
        return media_url, media_type

    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", post_id).strip("_") or "media"
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for ext, mtype in ((".mp4", "video"), (".gif", "gif"), (".webp", "image"), (".jpg", "image"), (".png", "image")):
        existing = ASSETS_DIR / f"{slug}{ext}"
        if existing.exists() and existing.stat().st_size > 0:
            return f"assets/posts/{existing.name}", mtype

    is_licdn = "licdn.com" in urlparse(media_url).netloc.lower()
    if not is_licdn:
        return media_url, media_type

    try:
        import requests
    except ImportError:
        return (None, "video_fallback" if media_type == "video" else None)

    if media_type == "video":
        ffmpeg_bin = shutil.which("ffmpeg")
        if not ffmpeg_bin:
            return None, "video_fallback"
        try:
            master_resp = requests.get(media_url, headers=HTTP_HEADERS, timeout=20)
            master_resp.raise_for_status()
            stream_urls = [l.strip() for l in master_resp.text.splitlines() if l.strip().startswith("http")]
            if not stream_urls:
                return None, "video_fallback"
            sub_url = next((u for u in stream_urls if "hls-480p" in u), stream_urls[-1])
            pl_resp = requests.get(sub_url, headers=HTTP_HEADERS, timeout=20)
            pl_resp.raise_for_status()
            parts: list[str] = []
            m_init = re.search(r'#EXT-X-MAP:URI="([^"]+)"', pl_resp.text)
            if m_init:
                parts.append(m_init.group(1))
            parts.extend([l.strip() for l in pl_resp.text.splitlines() if l.strip().startswith("http")])
            if not parts:
                return None, "video_fallback"
            out_mp4 = ASSETS_DIR / f"{slug}.mp4"
            with tempfile.TemporaryDirectory() as td:
                raw_mp4 = Path(td) / "raw.mp4"
                with raw_mp4.open("wb") as handle:
                    for part_url in parts:
                        seg = requests.get(part_url, headers=HTTP_HEADERS, timeout=20)
                        seg.raise_for_status()
                        handle.write(seg.content)
                subprocess.run(
                    [ffmpeg_bin, "-y", "-i", str(raw_mp4), "-c", "copy", "-movflags", "+faststart", str(out_mp4)],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            return f"assets/posts/{out_mp4.name}", "video"
        except Exception as exc:
            print(f"Warning: failed to mirror video {post_id}: {exc}")
            return None, "video_fallback"

    try:
        resp = requests.get(media_url, headers=HTTP_HEADERS, timeout=20)
        resp.raise_for_status()
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if media_type == "gif" or "image/gif" in ctype:
            out_gif = ASSETS_DIR / f"{slug}.gif"
            out_gif.write_bytes(resp.content)
            return f"assets/posts/{out_gif.name}", "gif"
        try:
            from PIL import Image, ImageOps
            with Image.open(io.BytesIO(resp.content)) as img:
                img = ImageOps.exif_transpose(img)
                if img.width > MAX_IMAGE_WIDTH:
                    new_h = max(1, round(img.height * (MAX_IMAGE_WIDTH / img.width)))
                    img = img.resize((MAX_IMAGE_WIDTH, new_h), Image.Resampling.LANCZOS)
                if img.mode not in ("RGB", "RGBA"):
                    img = img.convert("RGB")
                out_webp = ASSETS_DIR / f"{slug}.webp"
                img.save(out_webp, format="WEBP", quality=82, method=6)
                return f"assets/posts/{out_webp.name}", "image"
        except ImportError:
            ext = ".png" if "png" in ctype else ".jpg"
            out_raw = ASSETS_DIR / f"{slug}{ext}"
            out_raw.write_bytes(resp.content)
            return f"assets/posts/{out_raw.name}", "image"
    except Exception as exc:
        print(f"Warning: failed to mirror image {post_id}: {exc}")
        return None, None


def cmd_import(args: argparse.Namespace) -> None:
    rows, rm_rows = read_archive_csvs(Path(args.source))
    rich_media_map = index_rich_media(rm_rows, rows)
    credly_map = load_credly_lookup()
    posts = load_existing_posts()
    added = 0
    updated = 0
    skipped_no_link = 0
    vis_counts: dict[str, int] = {}

    for row in rows:
        link = normalize_url(row.get("ShareLink"))
        if not link:
            skipped_no_link += 1
            continue

        vis = (row.get("Visibility") or "UNSPECIFIED").strip() or "UNSPECIFIED"
        vis_counts[vis] = vis_counts.get(vis, 0) + 1
        if args.only_visibility and vis.upper() not in {v.upper() for v in args.only_visibility}:
            continue

        commentary = clean_commentary(row.get("ShareCommentary"))
        shared_url = normalize_url(row.get("SharedUrl") or row.get("SharedURL"))
        csv_media_url = normalize_url(row.get("MediaUrl"))
        date = clean_date(row.get("Date"))
        tags = extract_tags(commentary)
        post_id = extract_post_id(link)

        media_list = list(rich_media_map.get(post_id, []))
        if csv_media_url and not any(m["url"] == csv_media_url for m in media_list):
            media_list.insert(0, {"url": csv_media_url, "type": infer_media_type(csv_media_url)})

        att_title, badge_img = enrich_attachment(shared_url, credly_map)
        if not media_list and badge_img:
            media_list.append({"url": badge_img, "type": "badge"})

        media_url = media_list[0]["url"] if media_list else None
        media_type = media_list[0]["type"] if media_list else None
        media_url, media_type = mirror_media(post_id, media_url, media_type)
        media_count = len(media_list)
        has_media = bool(media_url or media_type == "video_fallback")

        existing = posts.get(post_id)
        if existing and existing.get("source") == "manual":
            # Keep manually curated entries intact unless URL/date needs refresh.
            existing["url"] = link
            existing["date"] = date or existing.get("date", "")
            updated += 1
        else:
            posts[post_id] = {
                "id": post_id,
                "title": make_title(commentary),
                "date": date,
                "excerpt": make_excerpt(commentary),
                "full_text": commentary,
                "tags": tags,
                "url": link,
                "shared_url": shared_url,
                "attachment_title": att_title,
                "media_url": media_url,
                "media_type": media_type,
                "media_count": media_count,
                "has_media": has_media,
                "visibility": vis,
                "featured": bool(existing.get("featured")) if existing else False,
                "source": "export",
            }
            if existing:
                updated += 1
            else:
                added += 1

    print(f"Processed {len(rows)} rows | added: {added}, updated: {updated}, skipped (no link): {skipped_no_link}")
    if vis_counts:
        print("Visibility values seen:", ", ".join(f"{k}={v}" for k, v in sorted(vis_counts.items())))
    save_outputs(posts)


def cmd_add(_args: argparse.Namespace) -> None:
    raw_url = input("LinkedIn post URL (from '...' -> Copy link to post): ").strip()
    url = normalize_url(raw_url)
    if not url:
        sys.exit("Error: please enter a valid https:// URL.")

    default_date = datetime.now().strftime("%Y-%m-%d")
    date = clean_date(input(f"Date [default {default_date}]: ").strip() or default_date)
    title = input("Short title: ").strip()
    excerpt = input("Excerpt (1-2 sentences): ").strip()
    raw_tags = input("Tags (comma-separated, optional): ").strip()
    tags = [t.strip().lstrip("#") for t in raw_tags.split(",") if t.strip()]
    shared_url = normalize_url(input("Attached external link (GitHub/itch.io, optional): ").strip())
    media_url = normalize_url(input("Media URL (image, GIF, or video, optional): ").strip())
    media_type = infer_media_type(media_url) if media_url else None
    featured = input("Pin to top? (y/N): ").strip().lower() == "y"

    att_title, _ = enrich_attachment(shared_url, load_credly_lookup())
    post_id = extract_post_id(url)
    posts = load_existing_posts()
    posts[post_id] = {
        "id": post_id,
        "title": title or "LinkedIn Post",
        "date": date,
        "excerpt": excerpt,
        "full_text": excerpt,
        "tags": tags,
        "url": url,
        "shared_url": shared_url,
        "attachment_title": att_title,
        "media_url": media_url,
        "media_type": media_type,
        "media_count": 1 if media_url else 0,
        "has_media": bool(media_url),
        "visibility": "MANUAL",
        "featured": featured,
        "source": "manual",
    }
    save_outputs(posts)


def cmd_build(_args: argparse.Namespace) -> None:
    posts = load_existing_posts()
    if not posts:
        sys.exit(f"Error: no posts found in {JSON_PATH}.")
    save_outputs(posts)


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert LinkedIn Shares.csv / archive into portfolio JSON & JS.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_import = sub.add_parser("import", help="Import posts from LinkedIn export .zip or Shares.csv")
    p_import.add_argument("source", help="Path to LinkedIn archive .zip or Shares.csv")
    p_import.add_argument(
        "--only-visibility",
        nargs="+",
        default=None,
        help="Optional filter keeping only matching Visibility values shown in the import summary",
    )
    p_import.set_defaults(func=cmd_import)

    p_add = sub.add_parser("add", help="Interactively add a single LinkedIn post (great for weekly updates or PDFs)")
    p_add.set_defaults(func=cmd_add)

    p_build = sub.add_parser("build", help="Rebuild data/posts.js from edited data/posts.json")
    p_build.set_defaults(func=cmd_build)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
