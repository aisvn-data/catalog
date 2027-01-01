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
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

API_ROOT = "https://api.github.com"
GRAPHQL_ROOT = f"{API_ROOT}/graphql"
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


def request_json(
    url: str,
    token: str | None,
    *,
    method: str = "GET",
    body: dict[str, Any] | None = None,
) -> tuple[Any, dict[str, str]]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": API_VERSION,
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    if data is not None:
        headers["Content-Type"] = "application/json"

    for attempt in range(3):
        request = urllib.request.Request(url, headers=headers, data=data, method=method)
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


def fetch_latest_version(owner: str, repo_name: str, token: str | None) -> str | None:
    repo_path = (
        f"{API_ROOT}/repos/{urllib.parse.quote(owner)}/"
        f"{urllib.parse.quote(repo_name)}"
    )
    try:
        release, _ = request_json(f"{repo_path}/releases/latest", token)
        if release.get("tag_name"):
            return str(release["tag_name"])
    except RuntimeError as error:
        if "HTTP 404" not in str(error):
            raise

    tags, _ = request_json(f"{repo_path}/tags?per_page=1", token)
    if isinstance(tags, list) and tags:
        return str(tags[0]["name"])
    return None


def compute_streaks(days_by_date: dict[str, int], today_iso: str) -> tuple[int, int]:
    longest = 0
    running = 0
    previous: date | None = None
    for day, count in sorted(days_by_date.items()):
        current = date.fromisoformat(day)
        if count > 0:
            running = running + 1 if previous and current - previous == timedelta(days=1) else 1
            longest = max(longest, running)
            previous = current
        else:
            running = 0
            previous = None

    today = date.fromisoformat(today_iso)
    cursor = today if days_by_date.get(today_iso, 0) > 0 else today - timedelta(days=1)
    current_streak = 0
    while days_by_date.get(cursor.isoformat(), 0) > 0:
        current_streak += 1
        cursor -= timedelta(days=1)
    return longest, current_streak


def fetch_contributions(
    owner: str,
    account: dict[str, Any],
    token: str | None,
) -> dict[str, Any]:
    if not token:
        raise RuntimeError("GITHUB_TOKEN is required to fetch contribution history.")

    now = datetime.now(timezone.utc)
    today_iso = now.date().isoformat()
    created_at = account.get("created_at")
    from_year = max(2007, int(created_at[:4])) if created_at else now.year
    to_year = now.year
    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          totalCommitContributions
          totalIssueContributions
          totalPullRequestContributions
          totalPullRequestReviewContributions
          totalRepositoryContributions
          restrictedContributionsCount
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays { date contributionCount }
            }
          }
        }
      }
    }
    """
    totals = {
        "total_contributions": 0,
        "commit_contributions": 0,
        "issue_contributions": 0,
        "pull_request_contributions": 0,
        "pull_request_review_contributions": 0,
        "repository_contributions": 0,
        "restricted_contributions": 0,
    }
    years: list[dict[str, Any]] = []
    days_by_date: dict[str, int] = {}

    for year in range(from_year, to_year + 1):
        variables = {
            "login": owner,
            "from": f"{year}-01-01T00:00:00Z",
            "to": f"{year}-12-31T23:59:59Z",
        }
        response, _ = request_json(
            GRAPHQL_ROOT,
            token,
            method="POST",
            body={"query": query, "variables": variables},
        )
        if response.get("errors"):
            raise RuntimeError(f"GitHub GraphQL error for {owner} ({year}): {response['errors']}")
        user = (response.get("data") or {}).get("user")
        if not user:
            raise RuntimeError(f"GitHub GraphQL returned no user for {owner}.")

        collection = user["contributionsCollection"]
        calendar = collection["contributionCalendar"]
        month_totals: dict[str, dict[str, int]] = {}
        active_days = 0
        for week in calendar.get("weeks") or []:
            for contribution_day in week.get("contributionDays") or []:
                day = contribution_day["date"]
                if day > today_iso or day[:4] != str(year):
                    continue
                count = int(contribution_day["contributionCount"])
                days_by_date[day] = count
                month = month_totals.setdefault(
                    day[:7], {"total_contributions": 0, "active_days": 0}
                )
                month["total_contributions"] += count
                if count:
                    active_days += 1
                    month["active_days"] += 1

        values = {
            "total_contributions": int(calendar.get("totalContributions") or 0),
            "commit_contributions": int(collection.get("totalCommitContributions") or 0),
            "issue_contributions": int(collection.get("totalIssueContributions") or 0),
            "pull_request_contributions": int(collection.get("totalPullRequestContributions") or 0),
            "pull_request_review_contributions": int(
                collection.get("totalPullRequestReviewContributions") or 0
            ),
            "repository_contributions": int(collection.get("totalRepositoryContributions") or 0),
            "restricted_contributions": int(collection.get("restrictedContributionsCount") or 0),
        }
        for key, value in values.items():
            totals[key] += value
        years.append(
            {
                "year": year,
                **values,
                "active_days": active_days,
                "months": [
                    {"month": month, **month_values}
                    for month, month_values in sorted(month_totals.items())
                ],
            }
        )

    longest_streak, current_streak = compute_streaks(days_by_date, today_iso)
    totals.update(
        {
            "active_days": sum(count > 0 for count in days_by_date.values()),
            "longest_streak_days": longest_streak,
            "current_streak_days": current_streak,
        }
    )
    dates = sorted(days_by_date)
    return {
        "schema_version": 1,
        "api_spec": API_SPEC,
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "account": account,
        "auth_mode": "github_token",
        "has_restricted_contributions": totals["restricted_contributions"] > 0,
        "date_range": {
            "from_year": from_year,
            "to_year": to_year,
            "start_date": dates[0] if dates else f"{from_year}-01-01",
            "end_date": dates[-1] if dates else today_iso,
        },
        "totals": totals,
        "years": years,
    }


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

    with ThreadPoolExecutor(max_workers=8) as pool:
        version_futures = {
            pool.submit(fetch_latest_version, owner, repo["name"], token): entry
            for repo, entry in zip(repositories, entries)
        }
        for future in as_completed(version_futures):
            entry = version_futures[future]
            try:
                entry["version"] = future.result()
            except RuntimeError as error:
                print(
                    f"Warning: version lookup failed for {entry['full_name']}: {error}",
                    file=sys.stderr,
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
            "status": "api/v1/status.json",
            "contributions": "api/v1/contributions.json",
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

    contributions = fetch_contributions(args.owner, payload["account"], token)
    contributions_output = output.parent / "contributions.json"
    contributions_output.write_text(json.dumps(contributions, indent=2) + "\n", encoding="utf-8")
    print(
        f"Wrote {contributions_output} "
        f"({contributions['totals']['total_contributions']} contributions across "
        f"{len(contributions['years'])} years)"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        print(f"Error: {error}", file=sys.stderr)
        raise SystemExit(1) from error
