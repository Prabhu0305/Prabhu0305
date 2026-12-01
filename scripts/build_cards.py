"""Generate the profile's stats, language and activity cards as static SVGs (assets/).



Why self-hosted: the popular hosted card services (github-readme-stats, activity graph,

trophies) were returning 503/402 when this profile was built. These cards depend only on

GitHub's public data and are refreshed daily by .github/workflows/cards.yml.



Standard library only. Uses GITHUB_TOKEN for REST calls when present (higher rate limit).

"""

from __future__ import annotations



import html

import json

import os

import re

import urllib.request

from collections import Counter

from datetime import date, timedelta

from pathlib import Path



USER = os.environ.get("PROFILE_USER", "Prabhu0305")

OUT = Path(__file__).resolve().parents[1] / "assets"

# markup, generated reports and notebooks (whose bytes are mostly saved outputs) are not counted

EXCLUDE_LANGS = {"HTML", "CSS", "TeX", "Dockerfile", "Makefile", "Jupyter Notebook"}



# dark theme (GitHub dark surface + validated categorical palette, dark-mode steps)

BG, BORDER, INK, INK2, GRID = "#0d1117", "#30363d", "#e6edf3", "#8b949e", "#21262d"

ACCENT = "#338ced"

SERIES = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"]

FONT = "font-family:'Segoe UI',Ubuntu,'Helvetica Neue',sans-serif"





def get(url: str, raw: bool = False):

    headers = {"User-Agent": "profile-cards", "Accept": "application/vnd.github+json"}

    if (tok := os.environ.get("GITHUB_TOKEN")) and "api.github.com" in url:

        headers["Authorization"] = f"Bearer {tok}"

    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:

        body = r.read().decode("utf-8")

    return body if raw else json.loads(body)





def contributions() -> dict[date, int]:

    page = get(f"https://github.com/users/{USER}/contributions", raw=True)

    ids = dict(re.findall(r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*id="(contribution-day-component-[\d-]+)"', page))

    id_to_date = {v: date.fromisoformat(k) for k, v in ids.items()}

    days = {}

    for for_id, text in re.findall(r'<tool-tip[^>]*for="(contribution-day-component-[\d-]+)"[^>]*>([^<]*)</tool-tip>', page):

        m = re.match(r"(\d+) contributions?", text.strip())

        if for_id in id_to_date:

            days[id_to_date[for_id]] = int(m.group(1)) if m else 0

    return dict(sorted(days.items()))





def streaks(days: dict[date, int]) -> tuple[int, int]:

    longest = run = 0

    for c in days.values():

        run = run + 1 if c > 0 else 0

        longest = max(longest, run)

    current, d = 0, max(days)

    if days.get(d, 0) == 0:          # today may not have activity yet

        d -= timedelta(days=1)

    while days.get(d, 0) > 0:

        current += 1

        d -= timedelta(days=1)

    return current, longest





def card(w: int, h: int, title: str, body: str) -> str:

    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '

            f'role="img" aria-label="{html.escape(title)}">'

            f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="10" fill="{BG}" stroke="{BORDER}"/>'

            f'<text x="24" y="36" fill="{INK}" style="{FONT};font-size:16px;font-weight:600">{html.escape(title)}</text>'

            f"{body}</svg>")





def stats_card(user: dict, repos: list[dict], days: dict[date, int]) -> str:

    cur, longest = streaks(days)

    stars = sum(r["stargazers_count"] for r in repos)

    rows = [("Public repositories", user["public_repos"]),

            *([("Stars earned", stars)] if stars else []),

            ("Contributions (last year)", sum(days.values())),

            ("Active days (last year)", sum(1 for c in days.values() if c > 0)),

            ("Current streak", f"{cur} day{'s' if cur != 1 else ''}"),

            ("Longest streak", f"{longest} day{'s' if longest != 1 else ''}")]

    body = ""

    for i, (k, v) in enumerate(rows):

        y = 72 + i * 28

        body += (f'<text x="24" y="{y}" fill="{INK2}" style="{FONT};font-size:13px">{k}</text>'

                 f'<text x="376" y="{y}" fill="{INK}" text-anchor="end" style="{FONT};font-size:14px;font-weight:600">{v}</text>')

    return card(400, 240, "GitHub stats", body)





def languages_card(repos: list[dict]) -> str:

    totals = Counter()

    for r in repos:

        for lang, n in get(r["languages_url"]).items():

            if lang not in EXCLUDE_LANGS:

                totals[lang] += n

    top = totals.most_common(6)

    total = sum(n for _, n in top) or 1

    body, x = "", 24.0

    bar_w = 352

    for i, (lang, n) in enumerate(top):            # stacked bar, 2px surface gaps between segments

        w = bar_w * n / total

        body += f'<rect x="{x:.1f}" y="56" width="{max(w - 2, 1):.1f}" height="10" rx="3" fill="{SERIES[i]}"/>'

        x += w

    for i, (lang, n) in enumerate(top):            # legend, 2 columns

        cx, cy = 24 + (i % 2) * 180, 98 + (i // 2) * 30

        body += (f'<circle cx="{cx + 5}" cy="{cy - 4}" r="5" fill="{SERIES[i]}"/>'

                 f'<text x="{cx + 16}" y="{cy}" fill="{INK}" style="{FONT};font-size:13px">{html.escape(lang)}</text>'

                 f'<text x="{cx + 160}" y="{cy}" fill="{INK2}" text-anchor="end" style="{FONT};font-size:13px">{100 * n / total:.1f}%</text>')

    body += (f'<text x="24" y="222" fill="{INK2}" style="{FONT};font-size:11px">'

             f'Share of code bytes in public repos · notebooks and markup excluded</text>')

    return card(400, 240, "Most used languages", body)





def activity_card(days: dict[date, int]) -> str:

    """Weekly contributions over the last 52 weeks as an area + line chart."""

    items = list(days.items())

    weeks = [sum(c for _, c in items[i:i + 7]) for i in range(0, len(items), 7)][-52:]

    w, h, left, right, top, bottom = 830, 240, 48, 20, 56, 196

    ymax = max(max(weeks), 1)

    step = 2 * 10 ** max(len(str(ymax)) - 1, 0)          # even ceiling -> integer mid tick

    ymax = ((ymax + step - 1) // step) * step

    sx = (w - left - right) / max(len(weeks) - 1, 1)



    def pt(i, v):

        return left + i * sx, bottom - (bottom - top) * v / ymax



    grid = ""

    for frac in (0, 0.5, 1):

        y = bottom - (bottom - top) * frac

        grid += (f'<line x1="{left}" y1="{y:.1f}" x2="{w - right}" y2="{y:.1f}" stroke="{GRID}"/>'

                 f'<text x="{left - 8}" y="{y + 4:.1f}" fill="{INK2}" text-anchor="end" style="{FONT};font-size:11px">{int(ymax * frac)}</text>')

    pts = [pt(i, v) for i, v in enumerate(weeks)]

    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)

    area = f"{pts[0][0]:.1f},{bottom} {line} {pts[-1][0]:.1f},{bottom}"

    first = min(days) + timedelta(days=7 * (len(items) // 7 - len(weeks)))

    labels = ""

    for i in range(0, len(weeks), 13):

        d = first + timedelta(weeks=i)

        labels += f'<text x="{pt(i, 0)[0]:.1f}" y="{bottom + 20}" fill="{INK2}" text-anchor="middle" style="{FONT};font-size:11px">{d:%b %Y}</text>'

    lx, ly = pts[-1]

    body = (f'<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{ACCENT}" stop-opacity="0.35"/>'

            f'<stop offset="1" stop-color="{ACCENT}" stop-opacity="0"/></linearGradient></defs>{grid}'

            f'<polygon points="{area}" fill="url(#g)"/>'

            f'<polyline points="{line}" fill="none" stroke="{ACCENT}" stroke-width="2" stroke-linejoin="round"/>'

            f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="4" fill="{ACCENT}" stroke="{BG}" stroke-width="2"/>{labels}'

            f'<text x="{w - 24}" y="36" fill="{INK2}" text-anchor="end" style="{FONT};font-size:12px">'

            f'{sum(days.values())} contributions in the last year · weekly totals</text>')

    return card(w, h, "Contribution activity", body)





def main() -> None:

    OUT.mkdir(exist_ok=True)

    user = get(f"https://api.github.com/users/{USER}")

    repos = [r for r in get(f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner")

             if not r["fork"] and r["name"] != USER]

    days = contributions()

    (OUT / "stats.svg").write_text(stats_card(user, repos, days), encoding="utf-8")

    (OUT / "languages.svg").write_text(languages_card(repos), encoding="utf-8")

    (OUT / "activity.svg").write_text(activity_card(days), encoding="utf-8")

    print(f"cards written for {USER}: {len(repos)} repos, {sum(days.values())} contributions, "

          f"streak {streaks(days)}")





if __name__ == "__main__":

    main()

