#!/usr/bin/env python3
"""Generate dark/light Swiss-grid profile SVGs from live GitHub REST API data."""

from __future__ import annotations

import base64
import html
import json
import os
import re
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
README = ROOT / "README.md"

USER = os.environ.get("GITHUB_REPOSITORY_OWNER", "antaripnandi")
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
TZ_OFFSET = float(os.environ.get("TZ_OFFSET_HOURS", "5.5"))

LANG_COLORS = {
    "Rust": "#c86d44",
    "Python": "#4a78a8",
    "TypeScript": "#3b78b5",
    "JavaScript": "#c9a838",
    "C#": "#4f8a5b",
    "C++": "#b85c75",
    "C": "#7a7a76",
    "Java": "#a86d3b",
    "Go": "#3c8da6",
    "HTML": "#c45c3e",
    "CSS": "#6e6a8a",
    "Shell": "#6b9956",
    "PowerShell": "#486a8c",
}


def api_get(url: str) -> object:
    headers = {"User-Agent": f"{USER}-profile", "Accept": "application/vnd.github+json"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def fetch_avatar(url: str) -> str:
    if not url:
        return ""
    sep = "&" if "?" in url else "?"
    try:
        req = urllib.request.Request(f"{url}{sep}s=140", headers={"User-Agent": f"{USER}-profile"})
        with urllib.request.urlopen(req, timeout=20) as r:
            ctype = r.headers.get("Content-Type", "image/png").split(";")[0].strip()
            return f"data:{ctype};base64,{base64.b64encode(r.read()).decode('ascii')}"
    except Exception:
        return ""


def parse_iso(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def ago(dt: datetime, now: datetime) -> str:
    s = max(0, int((now - dt).total_seconds()))
    if s < 3600:
        return f"{max(1, s // 60)}m ago"
    if s < 86400:
        return f"{s // 3600}h ago"
    d = s // 86400
    if d < 30:
        return f"{d}d ago"
    if d < 365:
        return f"{d // 30}mo ago"
    return f"{d // 365}y ago"


def collect() -> dict:
    now_utc = datetime.now(timezone.utc)
    tz = timezone(timedelta(hours=TZ_OFFSET))
    local = now_utc.astimezone(tz)

    user = api_get(f"https://api.github.com/users/{USER}")
    repos_raw = api_get(f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner&sort=pushed")
    try:
        events = api_get(f"https://api.github.com/users/{USER}/events/public?per_page=100")
    except Exception:
        events = []

    own = [
        r for r in repos_raw
        if not r.get("fork") and not r.get("archived") and r.get("name", "").lower() != USER.lower()
    ]
    own.sort(key=lambda r: r.get("pushed_at", ""), reverse=True)

    lang_bytes: dict[str, int] = {}
    for r in own[:12]:
        fetched = False
        if r.get("languages_url"):
            try:
                for k, v in api_get(r["languages_url"]).items():
                    lang_bytes[k] = lang_bytes.get(k, 0) + int(v)
                fetched = True
            except Exception:
                pass
        if not fetched and r.get("language"):
            lang_bytes[r["language"]] = lang_bytes.get(r["language"], 0) + 1000

    total_b = sum(lang_bytes.values()) or 1
    langs = [
        {"name": k, "pct": round(v * 100.0 / total_b, 1), "color": LANG_COLORS.get(k, "#8a8a85")}
        for k, v in sorted(lang_bytes.items(), key=lambda kv: kv[1], reverse=True)[:5]
    ]

    pulse = [0] * 14
    today = local.date()
    for ev in events if isinstance(events, list) else []:
        if not ev.get("created_at"):
            continue
        delta = (today - parse_iso(ev["created_at"]).astimezone(tz).date()).days
        if 0 <= delta < 14:
            commits = ev.get("payload", {}).get("commits") if ev.get("type") == "PushEvent" else None
            pulse[13 - delta] += len(commits) if isinstance(commits, list) and commits else 1

    projects = [
        {
            "name": r["name"],
            "desc": (r.get("description") or "").strip(),
            "lang": r.get("language") or "—",
            "url": r.get("html_url", f"https://github.com/{USER}/{r['name']}"),
            "updated": ago(parse_iso(r["pushed_at"]), now_utc) if r.get("pushed_at") else "—",
        }
        for r in own[:4]
    ]

    return {
        "login": user.get("login", USER),
        "bio": (user.get("bio") or "College student building native tools and experiments.").strip(),
        "repos": int(user.get("public_repos", len(own))),
        "since": parse_iso(user["created_at"]).year if user.get("created_at") else 2020,
        "time": local.strftime("%H:%M IST"),
        "avatar": fetch_avatar(user.get("avatar_url", "")),
        "langs": langs,
        "pulse": pulse,
        "projects": projects,
    }


def render_svg(data: dict, dark: bool) -> str:
    tokens = (
        "--bg:#111110;--ink:#ededea;--muted:#8a8a85;--rule:#242422;--track:#1e1e1c;--signal:#e05a3a;"
        if dark
        else "--bg:#faf9f6;--ink:#141413;--muted:#6b6a65;--rule:#e5e3dc;--track:#eae8e1;--signal:#c84323;"
    )
    login = html.escape(data["login"])
    bio = html.escape(data["bio"][:68] + ("…" if len(data["bio"]) > 68 else ""))

    avatar = (
        f'<image href="{data["avatar"]}" x="36" y="34" width="60" height="60" '
        f'clip-path="url(#av)" preserveAspectRatio="xMidYMid slice"/>'
        if data["avatar"]
        else '<rect x="36" y="34" width="60" height="60" rx="12" fill="var(--track)"/>'
    )

    # Precision 14-day activity ticks (right side of middle band)
    pulse = data["pulse"]
    peak = max(pulse) if any(pulse) else 1
    ticks = []
    for i, v in enumerate(pulse):
        h = 5 + int((v / peak) * 24) if v else 4
        x = 640 + i * 13
        fill = "var(--signal)" if (i == 13 and v > 0) else ("var(--ink)" if v else "var(--rule)")
        cls = ' class="live"' if (i == 13 and v > 0) else ""
        ticks.append(f'<rect x="{x}" y="{178 - h}" width="4" height="{h}" rx="2" fill="{fill}"{cls}/>')

    # Razor-thin language proportion bar (left side of middle band)
    bx, bw = 36.0, 540.0
    cx = bx
    lx = 36.0
    lang_bars, lang_labels = [], []
    for item in data["langs"]:
        w = min(bw - (cx - bx), max(6.0, (item["pct"] / 100.0) * bw))
        if w > 0:
            lang_bars.append(f'<rect x="{cx:.1f}" y="156" width="{w:.1f}" height="4" fill="{item["color"]}"/>')
            cx += w
        lbl = html.escape(f'{item["name"]} {item["pct"]:.0f}%')
        if lx < 530:
            lang_labels.append(
                f'<rect x="{lx:.1f}" y="170" width="6" height="6" rx="1.5" fill="{item["color"]}"/>'
                f'<text x="{lx + 11:.1f}" y="177" class="meta">{lbl}</text>'
            )
            lx += 26 + len(lbl) * 6.5

    # 4-row Swiss index table for live recent projects
    rows = []
    for idx, p in enumerate(data["projects"][:4]):
        y = 238 + idx * 38
        name = html.escape(p["name"][:24])
        desc = html.escape((p["desc"] or "Active repository")[:52] + ("…" if len(p["desc"]) > 52 else ""))
        lang = html.escape(p["lang"][:14])
        upd = html.escape(p["updated"])
        rule = f'<line x1="36" y1="{y - 24}" x2="824" y2="{y - 24}" stroke="var(--rule)"/>' if idx else ""
        rows.append(
            f"{rule}"
            f'<text x="36" y="{y}" class="repo">{name}</text>'
            f'<text x="228" y="{y}" class="desc">{desc}</text>'
            f'<text x="724" y="{y}" text-anchor="end" class="meta">{lang}</text>'
            f'<text x="824" y="{y}" text-anchor="end" class="mono">{upd}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 860 396" width="860" height="396" role="img" aria-label="GitHub profile overview for {login}">
  <defs>
    <clipPath id="av"><rect x="36" y="34" width="60" height="60" rx="12"/></clipPath>
    <clipPath id="lb"><rect x="36" y="156" width="540" height="4" rx="2"/></clipPath>
  </defs>
  <style><![CDATA[
    :root {{ {tokens} --sans: 'Segoe UI', -apple-system, BlinkMacSystemFont, Helvetica, Arial, sans-serif; --mono: 'Cascadia Code', ui-monospace, SFMono-Regular, Consolas, monospace; }}
    .name {{ font: 600 22px var(--sans); fill: var(--ink); }}
    .bio {{ font: 400 13.5px var(--sans); fill: var(--muted); }}
    .label {{ font: 500 12px var(--sans); fill: var(--muted); }}
    .val {{ font: 500 12.5px var(--mono); fill: var(--ink); }}
    .repo {{ font: 600 13.5px var(--sans); fill: var(--ink); }}
    .desc {{ font: 400 12.5px var(--sans); fill: var(--muted); }}
    .meta {{ font: 400 12px var(--sans); fill: var(--muted); }}
    .mono {{ font: 400 12px var(--mono); fill: var(--muted); }}
    @keyframes calm {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.45; }} }}
    .live {{ animation: calm 4s ease-in-out infinite; }}
    @media (prefers-reduced-motion: reduce) {{ .live {{ animation: none; }} }}
  ]]></style>

  <rect x="0.5" y="0.5" width="859" height="395" rx="14" fill="var(--bg)" stroke="var(--rule)"/>

  <!-- Identity -->
  {avatar}
  <text x="114" y="59" class="name">{login}</text>
  <text x="114" y="82" class="bio">{bio}</text>

  <!-- Quiet tabular metadata -->
  <text x="640" y="50" class="label">Student</text>
  <text x="824" y="50" text-anchor="end" class="val">{html.escape(data['time'])}</text>
  <text x="640" y="70" class="label">Public repos</text>
  <text x="824" y="70" text-anchor="end" class="val">{data['repos']}</text>
  <text x="640" y="90" class="label">Coding since</text>
  <text x="824" y="90" text-anchor="end" class="val">{data['since']}</text>

  <line x1="36" y1="118" x2="824" y2="118" stroke="var(--rule)"/>

  <!-- Languages + 14-day activity -->
  <text x="36" y="143" class="label">Languages across active repos</text>
  <rect x="36" y="156" width="540" height="4" rx="2" fill="var(--track)"/>
  <g clip-path="url(#lb)">{''.join(lang_bars)}</g>
  {''.join(lang_labels)}

  <text x="640" y="143" class="label">Recent activity</text>
  <text x="824" y="143" text-anchor="end" class="mono">{sum(pulse)} commits / 14d</text>
  {''.join(ticks)}

  <line x1="36" y1="200" x2="824" y2="200" stroke="var(--rule)"/>

  <!-- Live project index -->
  {''.join(rows)}
</svg>
"""


def update_readme(data: dict) -> None:
    if not README.exists():
        return
    links = " &nbsp;&nbsp; ".join(
        f'<a href="{html.escape(p["url"])}">{html.escape(p["name"])}</a>'
        for p in data["projects"][:4]
    )
    block = f"<!-- PROJECTS:START -->\n{links}\n<!-- PROJECTS:END -->"
    updated = re.sub(
        r"<!-- PROJECTS:START -->.*?<!-- PROJECTS:END -->",
        block,
        README.read_text(encoding="utf-8"),
        flags=re.DOTALL,
    )
    README.write_text(updated, encoding="utf-8")


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    data = collect()
    (ASSETS / "profile-dark.svg").write_text(render_svg(data, dark=True), encoding="utf-8")
    (ASSETS / "profile-light.svg").write_text(render_svg(data, dark=False), encoding="utf-8")
    update_readme(data)
    print(f"Updated profile SVGs for {data['login']} ({data['repos']} repos, {sum(data['pulse'])} commits/14d)")


if __name__ == "__main__":
    main()
