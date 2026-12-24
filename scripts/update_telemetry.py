#!/usr/bin/env python3
"""Fetches GitHub contribution telemetry via GraphQL and writes assets/telemetry.svg.

Uses only the Python 3 standard library (no pip dependencies required).
Set GITHUB_TOKEN (default in GitHub Actions) or PROFILE_TOKEN (optional PAT with
read:user to include private contribution counts).
"""

from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
import urllib.request

USERNAME = os.environ.get("GITHUB_USERNAME", "Luuizzz")
OUTPUT_PATH = Path("assets/telemetry.svg")

BG_CARD = "#11161d"
BORDER = "#30363d"
HAIRLINE = "#21262d"
TEXT_MUTED = "#7d8590"
TEXT_DIM = "#5c646d"
ACCENT = "#c8a96e"

FONT_MONO = (
    "'JetBrains Mono', 'Cascadia Code', ui-monospace, "
    "SFMono-Regular, Menlo, Consolas, monospace"
)

LEVEL_COLORS = {
    "NONE": "#171d26",
    "FIRST_QUARTILE": "#252e3a",
    "SECOND_QUARTILE": "#4a4232",
    "THIRD_QUARTILE": "#8c7548",
    "FOURTH_QUARTILE": ACCENT,
}

MONTH_NAMES = [
    "JAN", "FEB", "MAR", "APR", "MAY", "JUN",
    "JUL", "AUG", "SEP", "OCT", "NOV", "DEC",
]

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            contributionLevel
            weekday
          }
        }
      }
    }
  }
}
"""


def fetch_calendar(username: str, token: str) -> dict:
    payload = json.dumps({"query": QUERY, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "luuizzz-telemetry-updater",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GitHub GraphQL error: {data['errors']}")
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def render_svg(calendar: dict, username: str, updated_iso: str) -> str:
    w, h = 880, 186
    cell = 11
    gap = 4
    weeks = calendar["weeks"][-52:]
    cols = len(weeks)
    grid_w = cols * (cell + gap) - gap
    ox = (w - grid_w) // 2
    oy = 50

    rects: list[str] = []
    month_labels: list[str] = []
    last_month = None
    last_label_col = -4

    for col_idx, week in enumerate(weeks):
        days = week["contributionDays"]
        if days:
            first_date = dt.date.fromisoformat(days[0]["date"])
            if first_date.month != last_month and (col_idx - last_label_col) >= 3:
                mx = ox + col_idx * (cell + gap)
                month_labels.append(
                    f'<text x="{mx}" y="44" fill="{TEXT_DIM}" '
                    f'font-family="{FONT_MONO}" font-size="8.5" letter-spacing="0.6">'
                    f'{MONTH_NAMES[first_date.month - 1]}</text>'
                )
                last_month = first_date.month
                last_label_col = col_idx

        for day in days:
            row = int(day["weekday"])  # 0 = Sun .. 6 = Sat
            level = day.get("contributionLevel", "NONE")
            fill = LEVEL_COLORS.get(level, LEVEL_COLORS["NONE"])
            x = ox + col_idx * (cell + gap)
            y = oy + row * (cell + gap)
            count = day.get("contributionCount", 0)
            date_str = day["date"]
            rects.append(
                f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2" fill="{fill}">'
                f'<title>{date_str}: {count} contributions</title></rect>'
            )

    day_labels = "".join(
        f'<text x="{ox - 14}" y="{oy + row * (cell + gap) + 9}" text-anchor="end" '
        f'fill="{TEXT_DIM}" font-family="{FONT_MONO}" font-size="8.5">{lbl}</text>'
        for row, lbl in [(1, "M"), (3, "W"), (5, "F")]
    )

    total = int(calendar["totalContributions"])
    footer_left = f"{total:,} CONTRIBUTIONS // LAST 12 MONTHS // LIVE"

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Activity Telemetry Matrix">
  <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="6" fill="{BG_CARD}" stroke="{BORDER}" stroke-width="1"/>
  <path d="M 1 30 H {w-1}" stroke="{BORDER}" stroke-width="1"/>
  <text x="18" y="19" fill="{TEXT_MUTED}" font-family="{FONT_MONO}" font-size="10" letter-spacing="1.2">ACTIVITY TELEMETRY // CONTRIBUTION MATRIX</text>
  <text x="{w-18}" y="19" text-anchor="end" fill="{TEXT_MUTED}" font-family="{FONT_MONO}" font-size="10" letter-spacing="1.2">365 DAYS &#183; UPDATED {updated_iso}</text>

  {''.join(month_labels)}
  {day_labels}
  {''.join(rects)}

  <line x1="18" y1="160" x2="{w-18}" y2="160" stroke="{HAIRLINE}" stroke-width="1"/>
  <text x="18" y="176" fill="{TEXT_MUTED}" font-family="{FONT_MONO}" font-size="9.5" letter-spacing="1.0">{footer_left}</text>
  <text x="{w-18}" y="176" text-anchor="end" fill="{ACCENT}" font-family="{FONT_MONO}" font-size="9.5" letter-spacing="1.0">{username.upper()}</text>
</svg>
'''


def main() -> None:
    token = os.environ.get("PROFILE_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("Missing GITHUB_TOKEN (or PROFILE_TOKEN) environment variable.")

    calendar = fetch_calendar(USERNAME, token)
    updated_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    svg = render_svg(calendar, USERNAME, updated_iso)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(svg, encoding="utf-8")
    print(f"Updated {OUTPUT_PATH} ({calendar['totalContributions']} contributions)")


if __name__ == "__main__":
    main()
