#!/usr/bin/env python3
"""
Dynamic GitHub Profile SVG & README generator.
Zero external dependencies — uses Python 3 stdlib + live GitHub REST API.
"""

from __future__ import annotations

import base64
import html
import json
import os
import re
import textwrap
import urllib.error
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
    "Rust": "#dea584",
    "Python": "#3572A5",
    "TypeScript": "#3178c6",
    "JavaScript": "#f1e05a",
    "C#": "#178600",
    "C++": "#f34b7d",
    "C": "#555555",
    "Java": "#b07219",
    "Go": "#00ADD8",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "Shell": "#89e051",
    "PowerShell": "#012456",
    "Kotlin": "#A97BFF",
    "Dart": "#00B4AB",
}


def api_get(url: str) -> object:
    headers = {
        "User-Agent": f"{USER}-profile-generator",
        "Accept": "application/vnd.github+json",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_avatar_data_uri(avatar_url: str) -> str:
    if not avatar_url:
        return ""
    sep = "&" if "?" in avatar_url else "?"
    url = f"{avatar_url}{sep}s=160"
    req = urllib.request.Request(url, headers={"User-Agent": f"{USER}-profile-generator"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            ctype = resp.headers.get("Content-Type", "image/png").split(";")[0].strip()
            encoded = base64.b64encode(resp.read()).decode("ascii")
            return f"data:{ctype};base64,{encoded}"
    except Exception:
        return ""


def parse_iso(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def relative_time(dt: datetime, now_utc: datetime) -> str:
    secs = max(0, int((now_utc - dt).total_seconds()))
    if secs < 3600:
        mins = max(1, secs // 60)
        return f"{mins}m ago"
    if secs < 86400:
        return f"{secs // 3600}h ago"
    days = secs // 86400
    if days == 1:
        return "yesterday"
    if days < 30:
        return f"{days}d ago"
    months = days // 30
    if months < 12:
        return f"{months}mo ago"
    return f"{days // 365}y ago"


def student_time_state(local_now: datetime) -> dict[str, str]:
    hour = local_now.hour
    if 6 <= hour < 12:
        return {
            "mode": "morning",
            "label": "morning lecture mode",
            "sky_top": "#1f3b73",
            "sky_bot": "#e89f71",
            "celestial": "sun",
            "lamp": "0.15",
        }
    if 12 <= hour < 18:
        return {
            "mode": "afternoon",
            "label": "campus / lab hours",
            "sky_top": "#1c4b82",
            "sky_bot": "#5da9e9",
            "celestial": "clouds",
            "lamp": "0.10",
        }
    if 18 <= hour < 23:
        return {
            "mode": "evening",
            "label": "evening build session",
            "sky_top": "#1b1438",
            "sky_bot": "#8d4975",
            "celestial": "dusk",
            "lamp": "0.75",
        }
    return {
        "mode": "night",
        "label": "late-night dorm grind",
        "sky_top": "#070b18",
        "sky_bot": "#181d38",
        "celestial": "moon",
        "lamp": "0.95",
    }


def collect_data() -> dict:
    now_utc = datetime.now(timezone.utc)
    local_tz = timezone(timedelta(hours=TZ_OFFSET))
    local_now = now_utc.astimezone(local_tz)

    profile = api_get(f"https://api.github.com/users/{USER}")
    repos_raw = api_get(
        f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner&sort=pushed"
    )
    try:
        events = api_get(f"https://api.github.com/users/{USER}/events/public?per_page=100")
    except Exception:
        events = []

    own_repos = [
        r
        for r in repos_raw
        if not r.get("fork")
        and not r.get("archived")
        and r.get("name", "").lower() != USER.lower()
    ]
    own_repos.sort(key=lambda r: r.get("pushed_at", ""), reverse=True)

    total_stars = sum(int(r.get("stargazers_count", 0)) for r in own_repos)

    # Aggregate real language bytes from the most recently active repos.
    lang_totals: dict[str, int] = {}
    for repo in own_repos[:14]:
        lang_url = repo.get("languages_url")
        fetched = False
        if lang_url:
            try:
                lang_map = api_get(lang_url)
                if isinstance(lang_map, dict):
                    for lang, count in lang_map.items():
                        lang_totals[lang] = lang_totals.get(lang, 0) + int(count)
                    fetched = True
            except Exception:
                fetched = False
        if not fetched and repo.get("language"):
            lang = repo["language"]
            lang_totals[lang] = lang_totals.get(lang, 0) + 1000

    total_bytes = sum(lang_totals.values()) or 1
    top_langs = sorted(lang_totals.items(), key=lambda kv: kv[1], reverse=True)[:5]
    languages = [
        {
            "name": name,
            "pct": round((val / total_bytes) * 100, 1),
            "color": LANG_COLORS.get(name, "#9d8df1"),
        }
        for name, val in top_langs
    ]

    # 14-day public activity pulse (daily buckets, oldest -> newest).
    buckets = [0] * 14
    today_local = local_now.date()
    for ev in events if isinstance(events, list) else []:
        ts = ev.get("created_at")
        if not ts:
            continue
        ev_date = parse_iso(ts).astimezone(local_tz).date()
        delta = (today_local - ev_date).days
        if 0 <= delta < 14:
            weight = 1
            if ev.get("type") == "PushEvent":
                commits = ev.get("payload", {}).get("commits")
                if isinstance(commits, list) and commits:
                    weight = len(commits)
            buckets[13 - delta] += weight

    top_projects = []
    for r in own_repos[:4]:
        pushed = parse_iso(r["pushed_at"]) if r.get("pushed_at") else now_utc
        top_projects.append(
            {
                "name": r["name"],
                "description": (r.get("description") or "").strip(),
                "language": r.get("language") or "Code",
                "color": LANG_COLORS.get(r.get("language") or "", "#9d8df1"),
                "stars": int(r.get("stargazers_count", 0)),
                "url": r.get("html_url", f"https://github.com/{USER}/{r['name']}"),
                "updated": relative_time(pushed, now_utc),
            }
        )

    created_year = parse_iso(profile["created_at"]).year if profile.get("created_at") else 2020
    avatar_uri = fetch_avatar_data_uri(profile.get("avatar_url", ""))

    return {
        "login": profile.get("login", USER),
        "name": profile.get("name") or USER,
        "bio": (profile.get("bio") or "college student · building things I want to use").strip(),
        "public_repos": int(profile.get("public_repos", len(own_repos))),
        "stars": total_stars,
        "since": created_year,
        "avatar_uri": avatar_uri,
        "local_time": local_now.strftime("%H:%M IST"),
        "updated_stamp": local_now.strftime("%d %b · %H:%M IST"),
        "sky": student_time_state(local_now),
        "languages": languages,
        "pulse": buckets,
        "projects": top_projects,
    }


def theme_palette(dark: bool) -> dict[str, str]:
    if dark:
        return {
            "bg": "#0d1017",
            "card": "#141824",
            "card_border": "#262c3f",
            "window_frame": "#1b2030",
            "text": "#eef1f8",
            "muted": "#8e98b0",
            "accent": "#b59af2",
            "accent_soft": "#28223d",
            "bar_bg": "#1e2436",
            "pill_bg": "#1c2132",
            "mug": "#e7ebf5",
            "steam": "#d7dcf0",
            "sill": "#1f2536",
        }
    return {
        "bg": "#f6f7fb",
        "card": "#ffffff",
        "card_border": "#dfe3ef",
        "window_frame": "#e9edf7",
        "text": "#171a24",
        "muted": "#5d667d",
        "accent": "#6f4ce6",
        "accent_soft": "#efeaff",
        "bar_bg": "#e7ebf5",
        "pill_bg": "#f1f3fa",
        "mug": "#23283a",
        "steam": "#6c7693",
        "sill": "#d8deed",
    }


def celestial_markup(sky: dict[str, str]) -> str:
    kind = sky["celestial"]
    if kind == "sun":
        return """
        <circle cx="205" cy="96" r="24" fill="#ffd27d" opacity="0.92" class="float-slow"/>
        <circle cx="205" cy="96" r="36" fill="#ffd27d" opacity="0.20" class="pulse-soft"/>
        <g class="drift-1" opacity="0.72">
          <rect x="64" y="54" width="64" height="16" rx="8" fill="#ffffff"/>
          <rect x="82" y="45" width="32" height="14" rx="7" fill="#ffffff"/>
        </g>
        """
    if kind == "clouds":
        return """
        <circle cx="216" cy="56" r="18" fill="#fff2b2" opacity="0.9"/>
        <g class="drift-1" opacity="0.82">
          <rect x="48" y="64" width="70" height="17" rx="8.5" fill="#ffffff"/>
          <rect x="66" y="54" width="34" height="15" rx="7.5" fill="#ffffff"/>
        </g>
        <g class="drift-2" opacity="0.58">
          <rect x="136" y="102" width="58" height="14" rx="7" fill="#ffffff"/>
        </g>
        """
    if kind == "dusk":
        return """
        <circle cx="152" cy="118" r="22" fill="#ff9e7d" opacity="0.88"/>
        <circle cx="72" cy="48" r="1.6" fill="#fff" class="twinkle-1"/>
        <circle cx="116" cy="36" r="1.4" fill="#fff" class="twinkle-2"/>
        <circle cx="218" cy="54" r="1.7" fill="#fff" class="twinkle-3"/>
        <g class="drift-1" opacity="0.32">
          <rect x="60" y="88" width="66" height="13" rx="6.5" fill="#ffd1dc"/>
        </g>
        """
    return """
    <circle cx="210" cy="58" r="16" fill="#f3e8ff" opacity="0.95"/>
    <circle cx="217" cy="54" r="14" fill="#0d1328"/>
    <circle cx="62" cy="46" r="1.6" fill="#ffffff" class="twinkle-1"/>
    <circle cx="98" cy="68" r="1.3" fill="#b59af2" class="twinkle-2"/>
    <circle cx="142" cy="40" r="1.8" fill="#ffffff" class="twinkle-3"/>
    <circle cx="176" cy="82" r="1.2" fill="#ffffff" class="twinkle-1"/>
    <circle cx="78" cy="102" r="1.4" fill="#b59af2" class="twinkle-2"/>
    <circle cx="230" cy="96" r="1.5" fill="#ffffff" class="twinkle-3"/>
    """


def render_desk_svg(data: dict, dark: bool) -> str:
    p = theme_palette(dark)
    sky = data["sky"]
    latest = data["projects"][0] if data["projects"] else None
    latest_name = html.escape(latest["name"]) if latest else "something new"
    latest_meta = (
        f'{html.escape(latest["language"])} · updated {html.escape(latest["updated"])}'
        if latest
        else "exploring ideas"
    )

    bio = html.escape(data["bio"][:62] + ("…" if len(data["bio"]) > 62 else ""))
    login = html.escape(data["login"])
    mood = html.escape(sky["label"])
    local_time = html.escape(data["local_time"])

    # Language bar segments (width = 500px)
    bar_x = 342
    bar_y = 226
    bar_w = 504
    lang_rects = []
    lang_legend = []
    cursor_x = float(bar_x)
    legend_x = bar_x
    for lang in data["languages"]:
        seg_w = max(8.0, (lang["pct"] / 100.0) * bar_w)
        if cursor_x + seg_w > bar_x + bar_w:
            seg_w = max(0.0, (bar_x + bar_w) - cursor_x)
        if seg_w > 0:
            lang_rects.append(
                f'<rect x="{cursor_x:.1f}" y="{bar_y}" width="{seg_w:.1f}" height="9" fill="{lang["color"]}"/>'
            )
            cursor_x += seg_w
        if legend_x < bar_x + bar_w - 65:
            lbl = html.escape(f'{lang["name"]} {lang["pct"]:.0f}%')
            lang_legend.append(
                f'<circle cx="{legend_x + 4}" cy="{bar_y + 24}" r="3.6" fill="{lang["color"]}"/>'
                f'<text x="{legend_x + 13}" y="{bar_y + 28}" class="mono muted" font-size="11">{lbl}</text>'
            )
            legend_x += 18 + len(lbl) * 6.8 + 14

    # 14-day commit pulse equalizer
    pulse = data["pulse"]
    max_p = max(pulse) if any(pulse) else 1
    pulse_bars = []
    px_start = 342
    py_base = 186
    for idx, val in enumerate(pulse):
        h = 6 + int((val / max_p) * 32) if val > 0 else 4
        x = px_start + idx * 14
        y = py_base - h
        opacity = "0.95" if val > 0 else "0.28"
        delay = f"{idx * 0.12:.2f}s"
        cls = "eq-active" if val > 0 else ""
        pulse_bars.append(
            f'<rect x="{x}" y="{y}" width="8" height="{h}" rx="4" '
            f'fill="{p["accent"]}" opacity="{opacity}" class="{cls}" '
            f'style="animation-delay:{delay}"/>'
        )
    pulse_total = sum(pulse)

    avatar_block = ""
    if data["avatar_uri"]:
        avatar_block = (
            f'<image href="{data["avatar_uri"]}" x="56" y="164" width="76" height="76" '
            f'clip-path="url(#avatarClip)" preserveAspectRatio="xMidYMid slice"/>'
        )
    else:
        avatar_block = (
            f'<circle cx="94" cy="202" r="38" fill="{p["accent_soft"]}"/>'
            f'<text x="94" y="210" text-anchor="middle" class="sans title" font-size="24">A</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 330" width="900" height="330" role="img" aria-label="Antarip student desk live GitHub overview">
  <defs>
    <linearGradient id="skyGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{sky['sky_top']}"/>
      <stop offset="100%" stop-color="{sky['sky_bot']}"/>
    </linearGradient>
    <radialGradient id="lampGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#ffd28a" stop-opacity="{sky['lamp']}"/>
      <stop offset="100%" stop-color="#ffd28a" stop-opacity="0"/>
    </radialGradient>
    <clipPath id="winClip">
      <rect x="28" y="28" width="254" height="162" rx="16"/>
    </clipPath>
    <clipPath id="avatarClip">
      <circle cx="94" cy="202" r="38"/>
    </clipPath>
    <clipPath id="langClip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="9" rx="4.5"/>
    </clipPath>
  </defs>
  <style><![CDATA[
    .sans {{ font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Helvetica, Arial, sans-serif; }}
    .mono {{ font-family: 'Cascadia Code', 'JetBrains Mono', ui-monospace, SFMono-Regular, Consolas, monospace; }}
    .title {{ fill: {p['text']}; font-weight: 700; }}
    .muted {{ fill: {p['muted']}; }}
    .accent {{ fill: {p['accent']}; }}

    @keyframes twinkle {{
      0%, 100% {{ opacity: 0.25; }}
      50% {{ opacity: 1; }}
    }}
    @keyframes drift {{
      0%, 100% {{ transform: translateX(0px); }}
      50% {{ transform: translateX(12px); }}
    }}
    @keyframes floatSoft {{
      0%, 100% {{ transform: translateY(0px); }}
      50% {{ transform: translateY(-3px); }}
    }}
    @keyframes steamRise {{
      0% {{ transform: translateY(4px); opacity: 0; }}
      40% {{ opacity: 0.65; }}
      100% {{ transform: translateY(-14px); opacity: 0; }}
    }}
    @keyframes blink {{
      0%, 49% {{ opacity: 1; }}
      50%, 100% {{ opacity: 0; }}
    }}
    @keyframes eqBreath {{
      0%, 100% {{ opacity: 0.95; }}
      50% {{ opacity: 0.55; }}
    }}
    @keyframes pulseSoft {{
      0%, 100% {{ opacity: 0.16; }}
      50% {{ opacity: 0.32; }}
    }}

    .twinkle-1 {{ animation: twinkle 3.2s ease-in-out infinite; }}
    .twinkle-2 {{ animation: twinkle 4.4s ease-in-out 0.9s infinite; }}
    .twinkle-3 {{ animation: twinkle 2.8s ease-in-out 1.6s infinite; }}
    .drift-1 {{ animation: drift 9s ease-in-out infinite; }}
    .drift-2 {{ animation: drift 12s ease-in-out 1.5s infinite; }}
    .float-slow {{ animation: floatSoft 4.5s ease-in-out infinite; }}
    .steam-1 {{ animation: steamRise 2.8s ease-in-out infinite; }}
    .steam-2 {{ animation: steamRise 2.8s ease-in-out 1.2s infinite; }}
    .cursor {{ animation: blink 1.1s steps(1) infinite; }}
    .eq-active {{ animation: eqBreath 3.4s ease-in-out infinite; }}
    .pulse-soft {{ animation: pulseSoft 4s ease-in-out infinite; }}
  ]]></style>

  <!-- Outer card -->
  <rect x="1" y="1" width="898" height="328" rx="22" fill="{p['bg']}" stroke="{p['card_border']}" stroke-width="1.2"/>

  <!-- Left panel: Living Dorm Window -->
  <rect x="20" y="20" width="270" height="290" rx="18" fill="{p['card']}" stroke="{p['card_border']}" stroke-width="1"/>
  <g clip-path="url(#winClip)">
    <rect x="28" y="28" width="254" height="162" fill="url(#skyGrad)"/>
    {celestial_markup(sky)}
    <!-- Distant campus skyline silhouette -->
    <path d="M28 190 L28 156 L58 156 L58 142 L94 142 L94 162 L124 162 L124 134 L164 134 L164 154 L204 154 L204 140 L248 140 L248 158 L282 158 L282 190 Z" fill="#0b0e18" opacity="0.58"/>
    <!-- Warm dorm window lights -->
    <rect x="68" y="150" width="5" height="6" rx="1" fill="#ffd28a" opacity="0.75"/>
    <rect x="78" y="150" width="5" height="6" rx="1" fill="#ffd28a" opacity="0.45"/>
    <rect x="136" y="144" width="5" height="6" rx="1" fill="#ffd28a" opacity="0.80"/>
    <rect x="148" y="144" width="5" height="6" rx="1" fill="#b59af2" opacity="0.65"/>
    <rect x="218" y="148" width="5" height="6" rx="1" fill="#ffd28a" opacity="0.70"/>
  </g>
  <!-- Window sill -->
  <rect x="28" y="184" width="254" height="9" rx="4.5" fill="{p['sill']}"/>
  <!-- Ambient desk lamp glow (stronger at dusk/night) -->
  <circle cx="242" cy="186" r="54" fill="url(#lampGlow)"/>

  <!-- Steaming coffee / chai mug on windowsill -->
  <g transform="translate(226, 157)">
    <path d="M7 -2 C5 -8, 10 -12, 8 -18" fill="none" stroke="{p['steam']}" stroke-width="1.6" stroke-linecap="round" class="steam-1"/>
    <path d="M15 -1 C13 -7, 18 -11, 16 -17" fill="none" stroke="{p['steam']}" stroke-width="1.6" stroke-linecap="round" class="steam-2"/>
    <rect x="0" y="4" width="24" height="22" rx="5" fill="{p['mug']}"/>
    <path d="M24 9 C31 9, 31 20, 24 20" fill="none" stroke="{p['mug']}" stroke-width="2.6" stroke-linecap="round"/>
  </g>

  <!-- Real GitHub avatar with subtle floating halo -->
  <g class="float-slow">
    <circle cx="94" cy="202" r="42" fill="{p['card']}" stroke="{p['accent']}" stroke-width="2.4"/>
    {avatar_block}
  </g>

  <!-- Live status pill under avatar -->
  <rect x="34" y="258" width="242" height="36" rx="11" fill="{p['pill_bg']}" stroke="{p['card_border']}" stroke-width="1"/>
  <circle cx="50" cy="276" r="4" fill="#3fb950" class="twinkle-1"/>
  <text x="62" y="280" class="mono" fill="{p['text']}" font-size="11.5">hacking on {latest_name[:17]}</text>

  <!-- Right panel: Student OS Live Telemetry -->
  <rect x="310" y="20" width="570" height="290" rx="18" fill="{p['card']}" stroke="{p['card_border']}" stroke-width="1"/>

  <!-- Top row: handle + live IST clock & mood -->
  <text x="342" y="58" class="sans title" font-size="23">@{login}</text>
  <rect x="656" y="37" width="190" height="26" rx="13" fill="{p['accent_soft']}"/>
  <text x="751" y="54" text-anchor="middle" class="mono accent" font-size="11">{mood}</text>

  <!-- Real bio + student subtitle -->
  <text x="342" y="83" class="sans muted" font-size="13.5">{bio}</text>
  <text x="342" y="106" class="mono muted" font-size="11.5">college student  ·  coding since {data['since']}  ·  {local_time}</text>

  <!-- Divider -->
  <line x1="342" y1="124" x2="846" y2="124" stroke="{p['card_border']}" stroke-width="1"/>

  <!-- Middle row: 14-day Commit Pulse (left) + Live Numbers (right) -->
  <text x="342" y="144" class="mono muted" font-size="11">14-DAY PULSE ({pulse_total} recent commits)</text>
  {''.join(pulse_bars)}

  <g transform="translate(566, 134)">
    <rect x="0" y="0" width="132" height="54" rx="12" fill="{p['pill_bg']}" stroke="{p['card_border']}" stroke-width="1"/>
    <text x="14" y="22" class="mono muted" font-size="10.5">PUBLIC REPOS</text>
    <text x="14" y="43" class="sans title" font-size="19">{data['public_repos']}</text>

    <rect x="148" y="0" width="132" height="54" rx="12" fill="{p['pill_bg']}" stroke="{p['card_border']}" stroke-width="1"/>
    <text x="162" y="22" class="mono muted" font-size="10.5">TOTAL STARS</text>
    <text x="162" y="43" class="sans title" font-size="19">{data['stars']}</text>
  </g>

  <!-- Language distribution bar -->
  <text x="342" y="216" class="mono muted" font-size="11">LIVE LANGUAGE MIX</text>
  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="9" rx="4.5" fill="{p['bar_bg']}"/>
  <g clip-path="url(#langClip)">
    {''.join(lang_rects)}
  </g>
  {''.join(lang_legend)}

  <!-- Footer: Latest ship with blinking terminal cursor -->
  <text x="342" y="286" class="mono" fill="{p['text']}" font-size="12">
    <tspan class="accent">›</tspan> latest ship: <tspan font-weight="600">{latest_name}</tspan>
    <tspan class="muted"> ({latest_meta})</tspan>
  </text>
  <rect x="836" y="275" width="7" height="14" rx="1.5" fill="{p['accent']}" class="cursor"/>
</svg>
"""


def render_projects_svg(data: dict, dark: bool) -> str:
    p = theme_palette(dark)
    cards = []
    positions = [(20, 44), (460, 44), (20, 140), (460, 140)]

    for idx, proj in enumerate(data["projects"][:4]):
        x, y = positions[idx]
        name = html.escape(proj["name"][:28])
        lang = html.escape(proj["language"])
        updated = html.escape(proj["updated"])
        stars = proj["stars"]
        desc_raw = proj["description"] or "Active repository — check README for details."
        lines = textwrap.wrap(desc_raw, width=48)[:2]
        if len(textwrap.wrap(desc_raw, width=48)) > 2 and lines:
            lines[-1] = lines[-1][:45].rstrip() + "…"
        desc_svg = "".join(
            f'<text x="{x + 18}" y="{y + 46 + i * 16}" class="sans muted" font-size="12">{html.escape(line)}</text>'
            for i, line in enumerate(lines)
        )
        star_text = f"★ {stars}" if stars > 0 else ""

        cards.append(
            f"""
  <g>
    <rect x="{x}" y="{y}" width="420" height="84" rx="14" fill="{p['card']}" stroke="{p['card_border']}" stroke-width="1"/>
    <circle cx="{x + 22}" cy="{y + 22}" r="4.5" fill="{proj['color']}"/>
    <text x="{x + 34}" y="{y + 26}" class="sans title" font-size="14.5">{name}</text>
    <text x="{x + 402}" y="{y + 25}" text-anchor="end" class="mono muted" font-size="11">{lang} · {updated} {star_text}</text>
    {desc_svg}
  </g>"""
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 240" width="900" height="240" role="img" aria-label="Recently active GitHub repositories">
  <style><![CDATA[
    .sans {{ font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Helvetica, Arial, sans-serif; }}
    .mono {{ font-family: 'Cascadia Code', 'JetBrains Mono', ui-monospace, SFMono-Regular, Consolas, monospace; }}
    .title {{ fill: {p['text']}; font-weight: 600; }}
    .muted {{ fill: {p['muted']}; }}
    .accent {{ fill: {p['accent']}; }}
  ]]></style>
  <rect x="1" y="1" width="898" height="238" rx="20" fill="{p['bg']}" stroke="{p['card_border']}" stroke-width="1.2"/>
  <text x="24" y="28" class="mono muted" font-size="11">RECENTLY SHIPPED  ·  AUTO-SYNCED FROM GITHUB</text>
  <text x="876" y="28" text-anchor="end" class="mono accent" font-size="11">{html.escape(data['updated_stamp'])}</text>
  {''.join(cards)}
</svg>
"""


def update_readme(data: dict) -> None:
    if not README.exists():
        return
    content = README.read_text(encoding="utf-8")
    links = " &middot; ".join(
        f'<a href="{html.escape(p["url"])}">{html.escape(p["name"])}</a>'
        for p in data["projects"][:4]
    )
    block = f"<!-- PROJECTS:START -->\n{links}\n<!-- PROJECTS:END -->"
    updated = re.sub(
        r"<!-- PROJECTS:START -->.*?<!-- PROJECTS:END -->",
        block,
        content,
        flags=re.DOTALL,
    )
    README.write_text(updated, encoding="utf-8")


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    data = collect_data()
    (ASSETS / "desk-dark.svg").write_text(render_desk_svg(data, dark=True), encoding="utf-8")
    (ASSETS / "desk-light.svg").write_text(render_desk_svg(data, dark=False), encoding="utf-8")
    (ASSETS / "projects-dark.svg").write_text(
        render_projects_svg(data, dark=True), encoding="utf-8"
    )
    (ASSETS / "projects-light.svg").write_text(
        render_projects_svg(data, dark=False), encoding="utf-8"
    )
    update_readme(data)
    print(
        f"Generated live SVGs for @{data['login']} "
        f"({data['sky']['label']}, {data['public_repos']} repos, "
        f"{len(data['languages'])} languages, latest={data['projects'][0]['name'] if data['projects'] else 'none'})"
    )


if __name__ == "__main__":
    main()
