#!/usr/bin/env python3
"""Build a public repository catalog compatible with Catalog API v1."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

API_ROOT = "https://api.github.com"
API_SPEC = "https://kreier.github.io/catalog/api/v1/openapi.yaml"
API_VERSION = "2022-11-28"
USER_AGENT = "aisvn-data-catalog/1.0"


def utc_timestamp(value: str | None = None) -> str | None:
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None


def request_json(url: str, token: str | None) -> tuple[Any, dict[str, str]]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": API_VERSION,
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    for attempt in range(3):
        request = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body = json.loads(response.read().decode("utf-8"))
                return body, {key.lower(): value for key, value in response.headers.items()}
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            if error.code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(2**attempt)
                continue
            raise RuntimeError(f"GitHub API returned HTTP {error.code} for {url}: {detail[:300]}") from error
        except (urllib.error.URLError, TimeoutError) as error:
            if attempt < 2:
                time.sleep(2**attempt)
                continue
            raise RuntimeError(f"GitHub API request failed for {url}: {error}") from error

    raise RuntimeError(f"GitHub API request failed for {url}")


def next_page(link_header: str) -> str | None:
    for entry in link_header.split(","):
        match = re.search(r'<([^>]+)>;\s*rel="([^"]+)"', entry.strip())
        if match and match.group(2) == "next":
            return match.group(1)
    return None


def fetch_repositories(owner: str, token: str | None) -> list[dict[str, Any]]:
    url: str | None = (
        f"{API_ROOT}/users/{urllib.parse.quote(owner)}/repos"
        "?type=owner&sort=created&direction=desc&per_page=100"
    )
    repositories: list[dict[str, Any]] = []
    while url:
        page, headers = request_json(url, token)
        repositories.extend(repo for repo in page if repo.get("private") is not True)
        url = next_page(headers.get("link", ""))
    return repositories


def fetch_commit_count(owner: str, repo: dict[str, Any], token: str | None) -> int:
    query = urllib.parse.urlencode(
        {"sha": repo.get("default_branch") or "main", "per_page": 1}
    )
    url = (
        f"{API_ROOT}/repos/{urllib.parse.quote(owner)}/"
        f"{urllib.parse.quote(repo['name'])}/commits?{query}"
    )
    try:
        commits, headers = request_json(url, token)
    except RuntimeError as error:
        if "HTTP 409" in str(error) and "empty" in str(error).lower():
            return 0
        if "HTTP 404" in str(error):
            return 0
        raise

    last_page = re.search(r'<[^>]+[?&]page=(\d+)[^>]*>;\s*rel="last"', headers.get("link", ""))
    if last_page:
        return int(last_page.group(1))
    return len(commits) if isinstance(commits, list) else 0


def build_catalog(owner: str, token: str | None, schedule_cron: str) -> dict[str, Any]:
    user, _ = request_json(f"{API_ROOT}/users/{urllib.parse.quote(owner)}", token)
    repositories = fetch_repositories(owner, token)

    with ThreadPoolExecutor(max_workers=8) as pool:
        commit_counts = list(pool.map(lambda repo: fetch_commit_count(owner, repo, token), repositories))

    entries: list[dict[str, Any]] = []
    language_counts: dict[str, int] = {}
    for repo, commit_count in zip(repositories, commit_counts):
        language = repo.get("language")
        if language:
            language_counts[language] = language_counts.get(language, 0) + 1
        pages_enabled = bool(repo.get("has_pages"))
        entries.append(
            {
                "name": repo["name"],
                "full_name": repo.get("full_name") or f"{owner}/{repo['name']}",
                "html_url": repo["html_url"],
                "description": repo.get("description"),
                "default_branch": repo.get("default_branch") or "main",
                "created_at": utc_timestamp(repo.get("created_at")) or "1970-01-01T00:00:00Z",
                "updated_at": utc_timestamp(repo.get("updated_at")),
                "pushed_at": utc_timestamp(repo.get("pushed_at")),
                "last_commit_at": utc_timestamp(repo.get("pushed_at")),
                "size_kb": int(repo.get("size") or 0),
                "commit_count": commit_count,
                "stars": int(repo.get("stargazers_count") or 0),
                "forks": int(repo.get("forks_count") or 0),
                "open_issues": int(repo.get("open_issues_count") or 0),
                "primary_language": language,
                "languages": [],
                "license": (repo.get("license") or {}).get("spdx_id"),
                "version": None,
                "archived": bool(repo.get("archived")),
                "fork": bool(repo.get("fork")),
                "has_pages": pages_enabled,
                "site_url": (
                    f"https://{owner}.github.io/{repo['name']}/" if pages_enabled else None
                ),
                "status_url": None,
                "pages_stats": None,
                "topics": sorted(repo.get("topics") or []),
                "data_source": "github_api",
            }
        )

    languages = [
        {"name": name, "repository_count": count}
        for name, count in sorted(language_counts.items(), key=lambda item: (-item[1], item[0]))
    ]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "schema_version": 1,
        "api_spec": API_SPEC,
        "generated_at": now,
        "account": {
            "login": user["login"],
            "id": user.get("id"),
            "name": user.get("name"),
            "html_url": user.get("html_url") or f"https://github.com/{user['login']}",
            "catalog_url": f"https://{user['login']}.github.io/catalog/",
            "created_at": utc_timestamp(user.get("created_at")),
        },
        "schedule": {"cadence": "monthly", "cron": schedule_cron},
        "links": {
            "self": "api/v1/catalog.json",
            "status": None,
            "contributions": None,
            "accounts": None,
            "openapi": "api/v1/openapi.yaml",
        },
        "summary": {
            "public_repositories": len(entries),
            "archived_repositories": sum(entry["archived"] for entry in entries),
            "fork_repositories": sum(entry["fork"] for entry in entries),
            "pages_enabled_repositories": sum(entry["has_pages"] for entry in entries),
            "total_commits_default_branch": sum(entry["commit_count"] for entry in entries),
            "total_size_kb": sum(entry["size_kb"] for entry in entries),
            "total_stars": sum(entry["stars"] for entry in entries),
            "total_forks": sum(entry["forks"] for entry in entries),
            "total_pages_size_bytes": None,
            "contributions_all_years": None,
            "top_languages": languages[:10],
        },
        "repositories": entries,
        "sources": [
            {
                "name": "github_rest_api",
                "url": API_ROOT,
                "generated_at": now,
                "status": "ok",
                "note": f"Fetched {len(entries)} public owned repositories.",
            }
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner", required=True, help="GitHub account login.")
    parser.add_argument("--output-dir", type=Path, default=Path("_site"))
    parser.add_argument("--schedule-cron", default="0 5 1 * *")
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    payload = build_catalog(args.owner, token, args.schedule_cron)
    output = args.output_dir / "api" / "v1" / "catalog.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {output} ({len(payload['repositories'])} public repositories)")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        print(f"Error: {error}", file=sys.stderr)
        raise SystemExit(1) from error
