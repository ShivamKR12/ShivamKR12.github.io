#!/usr/bin/env python3
"""Export all ShivamKR12 GitHub repositories (metadata, pages, forks, READMEs) to one text file."""

from __future__ import annotations

import base64
import concurrent.futures
import datetime as dt
import json
import subprocess
import sys
import time
from pathlib import Path

import requests

USERNAME = "ShivamKR12"
OUTPUT_PATH = Path(r"D:\ShivamKR12-github-repos.txt")
API = "https://api.github.com"


def get_token() -> str:
    try:
        token = subprocess.check_output(["gh", "auth", "token"], text=True).strip()
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"Could not get a token from gh: {exc}") from exc
    if not token:
        raise SystemExit("gh auth token returned an empty token.")
    return token


TOKEN = get_token()
HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "ShivamKR12-repo-exporter",
}


def request_json(url: str, *, params: dict | None = None, retries: int = 3) -> requests.Response:
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            resp = requests.get(url, headers=HEADERS, params=params, timeout=45)
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise
        if resp.status_code in (403, 429) and "rate limit" in resp.text.lower():
            reset = resp.headers.get("X-RateLimit-Reset")
            wait = 30
            if reset:
                try:
                    wait = max(5, min(120, int(reset) - int(time.time()) + 2))
                except ValueError:
                    pass
            if attempt < retries:
                print(f"Rate limited; sleeping {wait}s...", file=sys.stderr, flush=True)
                time.sleep(wait)
                continue
        if resp.status_code >= 500 and attempt < retries:
            time.sleep(1.5 * (attempt + 1))
            continue
        return resp
    if last_exc:
        raise last_exc
    raise RuntimeError(f"Request failed: {url}")


def fetch_repos() -> list[dict]:
    repos: list[dict] = []
    page = 1
    while True:
        resp = request_json(
            f"{API}/users/{USERNAME}/repos",
            params={
                "per_page": 100,
                "page": page,
                "type": "owner",
                "sort": "full_name",
                "direction": "asc",
            },
        )
        if resp.status_code != 200:
            raise SystemExit(
                f"Failed to list repos (HTTP {resp.status_code}): {resp.text[:500]}"
            )
        batch = resp.json()
        if not batch:
            break
        repos.extend(batch)
        print(f"Listed {len(repos)} repositories...", flush=True)
        if len(batch) < 100:
            break
        page += 1
    repos.sort(key=lambda r: r["name"].lower())
    return repos


def fetch_readme(full_name: str) -> dict:
    url = f"{API}/repos/{full_name}/readme"
    resp = request_json(url)
    if resp.status_code == 404:
        return {"status": "not_found", "content": None}
    if resp.status_code != 200:
        return {"status": "error", "error": f"HTTP {resp.status_code}", "content": None}
    data = resp.json()
    content_b64 = data.get("content") or ""
    if data.get("encoding") == "base64" and content_b64:
        try:
            raw = base64.b64decode(content_b64)
            text = raw.decode("utf-8", errors="replace")
        except Exception as exc:  # noqa: BLE001
            return {"status": "error", "error": f"decode error: {exc}", "content": None}
        return {
            "status": "ok",
            "name": data.get("name"),
            "path": data.get("path"),
            "html_url": data.get("html_url"),
            "download_url": data.get("download_url"),
            "size": data.get("size"),
            "content": text,
        }
    # Fallback: fetch raw media type (also handles very large files).
    raw_resp = requests.get(
        url,
        headers={**HEADERS, "Accept": "application/vnd.github.raw"},
        timeout=60,
    )
    if raw_resp.status_code == 200:
        return {
            "status": "ok",
            "name": data.get("name") or "README",
            "path": data.get("path") or "README",
            "html_url": data.get("html_url"),
            "download_url": data.get("download_url"),
            "size": len(raw_resp.content),
            "content": raw_resp.content.decode("utf-8", errors="replace"),
        }
    return {
        "status": "error",
        "error": f"HTTP {raw_resp.status_code} (raw fallback)",
        "content": None,
    }


def fetch_pages(full_name: str, has_pages: bool) -> dict:
    if not has_pages:
        return {"enabled": False, "data": None, "error": None}
    resp = request_json(f"{API}/repos/{full_name}/pages")
    if resp.status_code == 200:
        data = resp.json()
        return {
            "enabled": True,
            "data": {
                "html_url": data.get("html_url"),
                "status": data.get("status"),
                "cname": data.get("cname"),
                "custom_404": data.get("custom_404"),
                "https_enforced": data.get("https_enforced"),
                "build_type": data.get("build_type"),
                "source_branch": (data.get("source") or {}).get("branch"),
                "source_path": (data.get("source") or {}).get("path"),
            },
            "error": None,
        }
    if resp.status_code == 404:
        return {"enabled": True, "data": None, "error": "Pages API returned 404"}
    return {
        "enabled": True,
        "data": None,
        "error": f"Pages API HTTP {resp.status_code}",
    }


def fetch_forks(full_name: str, forks_count: int) -> list[dict]:
    if forks_count <= 0:
        return []
    forks: list[dict] = []
    page = 1
    while len(forks) < forks_count:
        resp = request_json(
            f"{API}/repos/{full_name}/forks",
            params={"per_page": 100, "page": page, "sort": "oldest"},
        )
        if resp.status_code != 200:
            break
        batch = resp.json()
        if not batch:
            break
        for f in batch:
            forks.append(
                {
                    "full_name": f.get("full_name"),
                    "html_url": f.get("html_url"),
                    "owner": (f.get("owner") or {}).get("login"),
                    "stars": f.get("stargazers_count"),
                    "created_at": f.get("created_at"),
                }
            )
        if len(batch) < 100:
            break
        page += 1
    return forks


def enrich(repo: dict) -> dict:
    full_name = repo["full_name"]
    readme = fetch_readme(full_name)
    pages = fetch_pages(full_name, bool(repo.get("has_pages")))
    forks = fetch_forks(full_name, int(repo.get("forks_count") or 0))
    return {"readme": readme, "pages": pages, "forks": forks}


def format_list(items: list[str], none_text: str = "(none)") -> str:
    if not items:
        return none_text
    return "\n".join(f"    - {item}" for item in items)


def main() -> None:
    print(f"Fetching repositories for {USERNAME}...", flush=True)
    repos = fetch_repos()
    print(f"Found {len(repos)} repositories. Enriching (README, Pages, forks)...", flush=True)

    enriched: dict[str, dict] = {}
    done = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        future_map = {pool.submit(enrich, r): r for r in repos}
        for fut in concurrent.futures.as_completed(future_map):
            repo = future_map[fut]
            full_name = repo["full_name"]
            try:
                enriched[full_name] = fut.result()
            except Exception as exc:  # noqa: BLE001
                enriched[full_name] = {
                    "readme": {"status": "error", "error": str(exc), "content": None},
                    "pages": {"enabled": bool(repo.get("has_pages")), "data": None, "error": str(exc)},
                    "forks": [],
                    "error": str(exc),
                }
            done += 1
            if done % 10 == 0 or done == len(repos):
                print(f"  enriched {done}/{len(repos)}", flush=True)

    rate = request_json(f"{API}/rate_limit")
    rate_data = rate.json().get("resources", {}).get("core", {}) if rate.status_code == 200 else {}
    generated = dt.datetime.now(dt.timezone.utc).astimezone()

    total_stars = sum(int(r.get("stargazers_count") or 0) for r in repos)
    total_forks = sum(int(r.get("forks_count") or 0) for r in repos)
    pages_count = sum(1 for r in repos if r.get("has_pages"))
    fork_repos = sum(1 for r in repos if r.get("fork"))
    readme_ok = sum(1 for r in repos if enriched[r["full_name"]]["readme"]["status"] == "ok")
    readme_missing = sum(
        1 for r in repos if enriched[r["full_name"]]["readme"]["status"] == "not_found"
    )
    readme_errors = sum(1 for r in repos if enriched[r["full_name"]]["readme"]["status"] == "error")

    lines: list[str] = []
    add = lines.append

    add("=" * 80)
    add(f"GITHUB REPOSITORY EXPORT — {USERNAME}")
    add("=" * 80)
    add(f"Generated: {generated.isoformat(timespec='seconds')}")
    add(f"Account: https://github.com/{USERNAME}")
    add(f"Repository count: {len(repos)}")
    add(f"Total stars: {total_stars}")
    add(f"Total forks (sum of fork counts): {total_forks}")
    add(f"Repositories with GitHub Pages enabled: {pages_count}")
    add(f"Repositories that are forks: {fork_repos}")
    add(f"READMEs included: {readme_ok} | not found: {readme_missing} | errors: {readme_errors}")
    if rate_data:
        add(
            f"GitHub API rate limit after export: {rate_data.get('remaining')}/{rate_data.get('limit')}"
        )
    add("")
    add("INDEX")
    add("-" * 80)
    for idx, repo in enumerate(repos, 1):
        add(
            f"{idx:>3}. {repo['name']} — ★ {repo.get('stargazers_count', 0)} — "
            f"forks {repo.get('forks_count', 0)} — "
            f"{'fork' if repo.get('fork') else 'source'} — "
            f"{'Pages' if repo.get('has_pages') else 'no Pages'}"
        )
    add("")

    for idx, repo in enumerate(repos, 1):
        full_name = repo["full_name"]
        info = enriched[full_name]
        readme = info["readme"]
        pages = info["pages"]
        forks = info["forks"]

        description = repo.get("description") or "(none)"
        homepage = repo.get("homepage") or "(none)"
        topics = repo.get("topics") or []
        topics_text = ", ".join(topics) if topics else "(none)"
        license_info = repo.get("license") or {}
        license_text = license_info.get("spdx_id") or license_info.get("name") or "(none)"

        add("=" * 80)
        add(f"REPOSITORY {idx}/{len(repos)}: {full_name}")
        add("=" * 80)
        add(f"Name: {repo['name']}")
        add(f"Full name: {full_name}")
        add(f"URL: {repo.get('html_url')}")
        add(f"Description: {description}")
        add("About:")
        add(f"    Description: {description}")
        add(f"    Homepage: {homepage}")
        add(f"    Topics: {topics_text}")
        add(f"Stars: {repo.get('stargazers_count', 0)}")
        add(f"Number of forks: {repo.get('forks_count', 0)}")
        add("Forks:")
        if forks:
            for f in forks:
                add(
                    f"    - {f['full_name']} — {f['html_url']} — ★ {f.get('stars', 0)}"
                )
            if len(forks) < int(repo.get("forks_count") or 0):
                add(
                    f"    (Note: GitHub reported {repo.get('forks_count')} forks; "
                    f"{len(forks)} fork record(s) returned.)"
                )
        else:
            add("    (none)")
        add("GitHub Pages links:")
        if not pages.get("enabled"):
            add("    (none — GitHub Pages is not enabled)")
        elif pages.get("data"):
            p = pages["data"]
            add(f"    - {p.get('html_url')}")
            add(
                f"      status: {p.get('status') or '(unknown)'}; "
                f"source: {p.get('source_branch') or '(unknown)'}:{p.get('source_path') or '/'}; "
                f"cname: {p.get('cname') or '(none)'}; "
                f"https_enforced: {p.get('https_enforced')}"
            )
        else:
            add(f"    (unavailable: {pages.get('error') or 'unknown error'})")
        add(f"Homepage link: {homepage}")
        add(f"Primary language: {repo.get('language') or '(none)'}")
        add(f"Fork: {'yes' if repo.get('fork') else 'no'}")
        add(f"Archived: {'yes' if repo.get('archived') else 'no'}")
        add(f"Default branch: {repo.get('default_branch') or '(none)'}")
        add(f"Created: {repo.get('created_at')}")
        add(f"Updated: {repo.get('updated_at')}")
        add(f"Pushed: {repo.get('pushed_at')}")
        add(f"Open issues: {repo.get('open_issues_count', 0)}")
        add(f"License: {license_text}")
        add(f"Clone URL: {repo.get('clone_url')}")
        add("README file:")
        if readme["status"] == "ok":
            add(f"    Name: {readme.get('name')}")
            add(f"    Path: {readme.get('path')}")
            add(f"    GitHub URL: {readme.get('html_url')}")
            add(f"    Size: {readme.get('size')} bytes")
            add("----- BEGIN README CONTENT -----")
            content = readme["content"] or ""
            add(content.rstrip("\n"))
            add("----- END README CONTENT -----")
        elif readme["status"] == "not_found":
            add("    (No README file found.)")
        else:
            add(f"    (README could not be fetched: {readme.get('error')})")
        add("")

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

    print("")
    print(f"Wrote: {OUTPUT_PATH}")
    print(f"Size: {OUTPUT_PATH.stat().st_size:,} bytes")
    print("Summary:")
    print(f"  Repositories: {len(repos)}")
    print(f"  Stars total: {total_stars}")
    print(f"  Forks total: {total_forks}")
    print(f"  Pages enabled: {pages_count}")
    print(f"  READMEs: {readme_ok} included, {readme_missing} missing, {readme_errors} errors")
    if readme_errors:
        for r in repos:
            rd = enriched[r["full_name"]]["readme"]
            if rd["status"] == "error":
                print(f"    README error: {r['full_name']}: {rd.get('error')}")


if __name__ == "__main__":
    main()
