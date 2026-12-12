#!/usr/bin/env python3
"""Generate a year of public GitHub commit activity as an SVG tree."""

from __future__ import annotations

import calendar
import html
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

USERNAME = "RON-ME"
OUTPUT = Path(__file__).resolve().parents[1] / "assets" / "coding-history-tree.svg"
API_ROOT = "https://api.github.com"


def api_get(path: str, params: dict[str, str]) -> dict:
    query = urllib.parse.urlencode(params)
    request = urllib.request.Request(
        f"{API_ROOT}{path}?{query}",
        headers={
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "RON-ME-coding-history-tree",
            **(
                {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"}
                if os.environ.get("GITHUB_TOKEN")
                else {}
            ),
        },
    )
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            retry_after = error.headers.get("Retry-After")
            rate_limit_reset = error.headers.get("X-RateLimit-Reset")
            rate_limited = error.code == 429 or (
                error.code == 403 and error.headers.get("X-RateLimit-Remaining") == "0"
            )
            if not rate_limited or attempt == 3:
                raise
            delay = int(retry_after) if retry_after else (
                max(1, int(rate_limit_reset) - int(time.time()))
                if rate_limit_reset
                else 60
            )
            time.sleep(delay)
    raise RuntimeError("GitHub API request exhausted its retries")


def get_commits(today: date) -> tuple[list[dict], int]:
    start = today - timedelta(days=364)
    since = datetime.combine(start, datetime.min.time(), timezone.utc).isoformat()
    until = datetime.combine(today + timedelta(days=1), datetime.min.time(), timezone.utc).isoformat()
    repositories = []
    page = 1
    while True:
        page_repositories = api_get(
            f"/users/{USERNAME}/repos",
            {"type": "owner", "per_page": "100", "page": str(page)},
        )
        repositories.extend(repository for repository in page_repositories if not repository["private"])
        if len(page_repositories) < 100:
            break
        page += 1

    commits_by_sha = {}
    for repository in repositories:
        page = 1
        while True:
            page_commits = api_get(
                f"/repos/{repository['full_name']}/commits",
                {
                    "author": USERNAME,
                    "since": since,
                    "until": until,
                    "per_page": "100",
                    "page": str(page),
                },
            )
            for commit in page_commits:
                commit["repository"] = repository
                commits_by_sha[commit["sha"]] = commit
            if len(page_commits) < 100:
                break
            page += 1
    return list(commits_by_sha.values()), (today - start).days + 1


def summarize_days(commits: list[dict]) -> dict[date, list[dict]]:
    days: dict[date, list[dict]] = defaultdict(list)
    for commit in commits:
        details = commit["commit"]
        timestamp = details["committer"]["date"]
        day = datetime.fromisoformat(timestamp.replace("Z", "+00:00")).date()
        days[day].append(
            {
                "project": commit["repository"]["name"],
                "message": details["message"].splitlines()[0].strip(),
            }
        )
    for entries in days.values():
        entries.sort(key=lambda entry: (entry["project"].casefold(), entry["message"].casefold()))
    return days


def leaf_title(day: date, entries: list[dict]) -> str:
    projects = sorted({entry["project"] for entry in entries}, key=str.casefold)
    changes = [f'{entry["project"]}: {entry["message"]}' for entry in entries[:5]]
    if len(entries) > 5:
        changes.append(f"...and {len(entries) - 5} more commits")
    return "\n".join(
        [f"{day.isoformat()} · {len(entries)} commit(s)", f"Projects: {', '.join(projects)}", *changes]
    )


def render_svg(commits: list[dict], year_days: int, today: date) -> str:
    days = summarize_days(commits)
    active_days = len(days)
    project_count = len({entry["project"] for entries in days.values() for entry in entries})
    width, height, trunk_x = 1000, 690, 500
    oldest_month = today - timedelta(days=364)
    first_month = date(oldest_month.year, oldest_month.month, 1)
    months = []
    month_cursor = first_month
    while month_cursor <= today:
        months.append(month_cursor)
        next_month = month_cursor.month % 12 + 1
        next_year = month_cursor.year + (month_cursor.month == 12)
        month_cursor = date(next_year, next_month, 1)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title description">',
        "<title id=\"title\">A tree of public GitHub coding activity</title>",
        f'<desc id="description">{active_days} active coding days, {len(commits)} commits, and {project_count} projects over the past {year_days} days. Hover over a leaf for its project and change summary.</desc>',
        '<defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="#101a30"/><stop offset="1" stop-color="#07111d"/></linearGradient><linearGradient id="trunk" x2="0" y2="1"><stop stop-color="#c8915e"/><stop offset="1" stop-color="#76513d"/></linearGradient></defs>',
        '<rect width="100%" height="100%" rx="24" fill="url(#sky)"/>',
        '<text x="500" y="46" text-anchor="middle" fill="#e6f4ea" font-family="system-ui,sans-serif" font-size="27" font-weight="700">A year of growing, one day at a time</text>',
        f'<text x="500" y="77" text-anchor="middle" fill="#a9c2bd" font-family="system-ui,sans-serif" font-size="15">{active_days} active days  ·  {len(commits)} commits  ·  {project_count} projects</text>',
        '<path d="M500 640 C489 560 512 490 500 414 C492 340 508 264 500 146" fill="none" stroke="url(#trunk)" stroke-width="18" stroke-linecap="round"/>',
    ]

    branch_top, branch_gap = 160, 37
    for month_index, month in enumerate(months):
        y = branch_top + month_index * branch_gap
        month_days = calendar.monthrange(month.year, month.month)[1]
        left_days = (month_days + 1) // 2
        right_days = month_days - left_days
        parts.append(
            f'<path d="M500 {y + 9} C455 {y + 2} 390 {y + 1} 150 {y - 7}" fill="none" stroke="#75553f" stroke-width="3" stroke-linecap="round"/>'
        )
        parts.append(
            f'<path d="M500 {y + 9} C545 {y + 2} 610 {y + 1} 850 {y - 7}" fill="none" stroke="#75553f" stroke-width="3" stroke-linecap="round"/>'
        )
        parts.append(
            f'<text x="116" y="{y - 2}" text-anchor="end" fill="#a9c2bd" font-family="system-ui,sans-serif" font-size="12">{calendar.month_abbr[month.month]} {month.year}</text>'
        )

        for day_number in range(1, month_days + 1):
            current_day = date(month.year, month.month, day_number)
            if current_day < oldest_month or current_day > today:
                continue
            is_left = day_number <= left_days
            side_count = left_days if is_left else right_days
            side_position = day_number - 1 if is_left else day_number - left_days - 1
            direction = -1 if is_left else 1
            distance = 28 + (side_position / max(1, side_count - 1)) * 300
            x = trunk_x + direction * distance
            leaf_y = y - 7 + (side_position % 2) * 2
            entries = days.get(current_day, [])
            if not entries:
                parts.append(f'<circle cx="{x:.1f}" cy="{leaf_y:.1f}" r="1.5" fill="#456052"/>')
                continue
            count = len(entries)
            color = "#b8f28b" if count >= 8 else "#8edb91" if count >= 4 else "#63bb83" if count >= 2 else "#4b9e77"
            title = html.escape(leaf_title(current_day, entries), quote=True)
            angle = -30 if is_left else 30
            parts.append(
                f'<g><title>{title}</title><ellipse cx="{x:.1f}" cy="{leaf_y:.1f}" rx="5.2" ry="3.1" transform="rotate({angle} {x:.1f} {leaf_y:.1f})" fill="{color}" stroke="#c7f5ae" stroke-width=".6"/></g>'
            )

    parts.extend(
        [
            '<path d="M416 640 Q500 625 584 640" fill="none" stroke="#456052" stroke-width="3" stroke-linecap="round"/>',
            f'<text x="500" y="670" text-anchor="middle" fill="#a9c2bd" font-family="system-ui,sans-serif" font-size="12">Each leaf is a day with commits · Hover for projects and change notes · Updated {today.isoformat()}</text>',
            "</svg>",
        ]
    )
    return "\n".join(parts) + "\n"


def main() -> None:
    today = datetime.now(timezone.utc).date()
    commits, year_days = get_commits(today)
    svg = render_svg(commits, year_days, today)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(svg, encoding="utf-8")
    print(f"Generated {OUTPUT.name}: {len(commits)} commits in the past {year_days} days")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, RuntimeError, urllib.error.URLError, urllib.error.HTTPError) as error:
        print(f"Unable to generate coding history tree: {error}", file=sys.stderr)
        raise SystemExit(1) from error
