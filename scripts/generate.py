#!/usr/bin/env python3
"""
Living 3D Isometric Campus SVG generator for GitHub Profile README.
Zero external dependencies — Python 3 stdlib + live GitHub REST API.

1 repository = 1 unique 3D building (no placeholder buildings; grows as repos are added):
  - Footprint (width x depth) scales with codebase size (KB)
  - Height (floors) scales with real commit count
  - Every building gets a unique combination of 3D archetype, facade material,
    window style, and rooftop detail
  - Optimized with SVG <defs>/<use> instancing for trees, lamps, and isometric 3D vehicles
"""

from __future__ import annotations

import hashlib
import html
import json
import math
import os
import re
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
README = ROOT / "README.md"


def resolve_username() -> str:
    if len(sys.argv) > 1 and sys.argv[1].strip():
        return sys.argv[1].strip()
    for key in ("GITHUB_USERNAME", "GITHUB_REPOSITORY_OWNER"):
        val = os.environ.get(key, "").strip()
        if val:
            return val
    try:
        url = subprocess.check_output(
            ["git", "-C", str(ROOT), "config", "--get", "remote.origin.url"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        m = re.search(r"github\.com[:/]([^/]+)/", url)
        if m:
            return m.group(1)
    except Exception:
        pass
    raise SystemExit("Set GITHUB_USERNAME / GITHUB_REPOSITORY_OWNER or pass <username> as an argument.")


def format_tz_label(offset_hours: float) -> str:
    custom = os.environ.get("TZ_LABEL", "").strip()
    if custom:
        return custom
    if offset_hours == 0:
        return "UTC"
    sign = "+" if offset_hours > 0 else "-"
    total_min = int(round(abs(offset_hours) * 60))
    hrs, mins = divmod(total_min, 60)
    return f"UTC{sign}{hrs}:{mins:02d}" if mins else f"UTC{sign}{hrs}"


TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
TZ_OFFSET = float(os.environ.get("TZ_OFFSET_HOURS", "0"))
TZ_LABEL = format_tz_label(TZ_OFFSET)

# 20x20 isometric campus island in a 1040x620 viewport
GRID_N = 20
TILE_W = 23.0
TILE_H = 11.5
OX = 520.0
OY = 148.0
Z_SCALE = 10.2

LANG_ACCENTS = {
    "Rust": "#e06c4e",
    "C#": "#4eb882",
    "Python": "#5c9ce6",
    "TypeScript": "#4f8fd9",
    "JavaScript": "#d9a94e",
    "Java": "#c9854d",
    "C++": "#d96b8a",
    "C": "#8c96a4",
    "Go": "#45b2cc",
    "HTML": "#d97548",
    "CSS": "#7d88c4",
    "Shell": "#6ab56c",
    "PowerShell": "#5482b8",
    "Other": "#93a0b0",
}

# 20x20 grid with two avenues on each axis:
#   Road X: [5.4..6.6] and [13.4..14.6]
#   Road Y: [5.4..6.6] and [13.4..14.6]
# 9 city blocks (each ~4.8x4.8):
#   Center-West block (x: 0.6..5.0, y: 7.0..13.0) is the Campus Quad + Pond + Fountain.
#   The other 8 blocks hold 28 non-overlapping building lots (ordered flagship-first).
#   Only as many lots as actual repositories are populated!
LOTS: list[tuple[float, float, float, float]] = [
    # Back-most mega flagship lots (lowest x+y -> tallest/largest buildings form the backdrop)
    (0.9, 0.9, 3.8, 3.8),    # North-West Mega #1 (very back corner, up to 3.8x3.8)
    (7.0, 0.8, 3.4, 3.6),    # North-Center Mega #2 (back center, up to 3.4x3.6)
    (10.7, 0.8, 2.3, 3.6),   # North-Center Large #3 (back center-right)
    # Mid-back row (Center + North-East blocks, ordered back-to-front)
    (7.0, 7.0, 2.7, 2.7),
    (15.1, 0.7, 1.9, 1.9),
    (10.1, 7.0, 2.7, 2.7),
    (7.0, 10.1, 2.7, 2.7),
    (17.4, 0.7, 1.9, 1.9),
    (15.1, 3.0, 1.9, 1.9),
    (17.4, 3.0, 1.9, 1.9),
    # Mid-front row (Center front, South-West, South-Center, Center-East)
    (10.1, 10.1, 2.7, 2.7),
    (0.7, 15.1, 1.9, 1.9),
    (3.0, 15.1, 1.9, 1.9),
    (0.7, 17.4, 1.9, 1.9),
    (3.0, 17.4, 1.9, 1.9),
    (15.1, 7.1, 2.0, 2.6),
    (7.0, 15.1, 2.7, 1.9),
    (17.4, 7.1, 2.0, 2.6),
    (15.1, 10.1, 2.0, 2.6),
    (10.1, 15.1, 2.7, 1.9),
    (7.0, 17.4, 2.7, 1.9),
    (17.4, 10.1, 2.0, 2.6),
    (10.1, 17.4, 2.7, 1.9),
    # Front-most corner (South-East block — smallest/newest repos in foreground)
    (15.1, 15.1, 1.9, 1.9),
    (17.4, 15.1, 1.9, 1.9),
    (15.1, 17.4, 1.9, 1.9),
    (17.4, 17.4, 1.9, 1.9),
]

ARCHETYPES = [
    "setback_tower",
    "twin_towers",
    "green_terrace",
    "observatory",
    "glass_atrium",
    "pitched_hall",
    "clock_tower",
    "l_wing",
    "sawtooth_studio",
    "radome_hub",
    "solar_lab",
    "courtyard_dorm",
    "water_tower_loft",
    "cantilever_lab",
    "stepped_pyramid",
    "arched_library",
    "helipad_hq",
    "greenhouse_pavilion",
    "art_deco_spire",
    "brutalist_slab",
    "gable_dorm",
    "penthouse_studio",
    "tech_bunker",
]

# 12 distinct architectural facade palettes (roof, left_wall, right_wall)
MATS_DARK = [
    ("#3c4452", "#2b323d", "#1f252e"),  # charcoal steel
    ("#2f423d", "#21312d", "#172421"),  # emerald slate
    ("#473730", "#362924", "#271d19"),  # red brick
    ("#2d3c52", "#202c3d", "#17202e"),  # cobalt glass
    ("#464033", "#343026", "#26231b"),  # warm limestone
    ("#393545", "#292633", "#1e1c26"),  # basalt
    ("#4a3a2f", "#382c23", "#292019"),  # terracotta
    ("#2f3e45", "#212e34", "#172126"),  # marine steel
    ("#403c3c", "#2f2c2c", "#222020"),  # concrete
    ("#374234", "#283226", "#1d241b"),  # moss stone
    ("#45343c", "#34262d", "#251b20"),  # plum brick
    ("#353e47", "#262e36", "#1b2128"),  # graphite
]
MATS_LIGHT = [
    ("#dfe5ee", "#c2cbd7", "#a5b0c0"),
    ("#d3e3dc", "#b4ccc1", "#96b3a6"),
    ("#e6cfc4", "#cfa998", "#b38a78"),
    ("#cfe0f0", "#a9c2db", "#8aa7c4"),
    ("#ede4d2", "#d6cab0", "#bdb094"),
    ("#dcdbe6", "#bebdcf", "#a2a1b5"),
    ("#edd6c5", "#d4b299", "#ba9479"),
    ("#d4e2e8", "#b3c9d1", "#95aeb8"),
    ("#e3e2df", "#c9c7c2", "#b0aea8"),
    ("#d9e3d5", "#bac9b5", "#9eb098"),
    ("#e6d5dc", "#ccb2bd", "#b394a1"),
    ("#d9e0e6", "#bcc7d1", "#9fabba"),
]


def api_request(url: str, user: str) -> tuple[object, dict[str, str]]:
    headers = {"User-Agent": f"{user}-campus", "Accept": "application/vnd.github+json"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        hdrs = {k.lower(): v for k, v in resp.headers.items()}
        return json.loads(resp.read().decode("utf-8")), hdrs


def commit_count(user: str, repo_name: str) -> int:
    try:
        data, hdrs = api_request(f"https://api.github.com/repos/{user}/{repo_name}/commits?per_page=1", user)
        m = re.search(r'page=(\d+)>;\s*rel="last"', hdrs.get("link", ""))
        return int(m.group(1)) if m else (len(data) if isinstance(data, list) else 1)
    except Exception:
        return 1


def collect_campus(user: str) -> dict:
    now_utc = datetime.now(timezone.utc)
    local_now = now_utc.astimezone(timezone(timedelta(hours=TZ_OFFSET)))
    user_info, _ = api_request(f"https://api.github.com/users/{user}", user)
    repos_raw, _ = api_request(
        f"https://api.github.com/users/{user}/repos?per_page=100&type=owner&sort=pushed", user
    )
    # 1 building for EVERY public repository owned by the user (only exists if repo exists)
    own = [r for r in repos_raw if isinstance(r, dict)]
    own.sort(key=lambda r: r.get("pushed_at", ""), reverse=True)

    buildings = []
    for r in own[: len(LOTS)]:
        lang = r.get("language") or "Other"
        buildings.append(
            {
                "name": r["name"],
                "url": r.get("html_url", f"https://github.com/{user}/{r['name']}"),
                "lang": lang,
                "accent": LANG_ACCENTS.get(lang, "#93a0b0"),
                "size_kb": max(1, int(r.get("size", 1))),
                "commits": commit_count(user, r["name"]),
                "stars": int(r.get("stargazers_count", 0)),
            }
        )
    # Sort tallest & largest repos first so they occupy the back-most lots and never block smaller buildings
    buildings.sort(key=lambda b: (b["size_kb"] >= 5000, b["commits"] // 5, b["size_kb"]), reverse=True)
    return {
        "login": user_info.get("login", user),
        "total_repos": len(own),
        "updated": local_now.strftime(f"%d %b %H:%M {TZ_LABEL}"),
        "buildings": buildings,
    }


def iso(x: float, y: float, z: float = 0.0) -> tuple[float, float]:
    return (OX + (x - y) * TILE_W, OY + (x + y) * TILE_H - z * Z_SCALE)


def pts(points: list[tuple[float, float]]) -> str:
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in points)


def poly(points: list[tuple[float, float]], fill: str, stroke: str = "none", sw: float = 0.6, opacity: float = 1.0) -> str:
    op = f' opacity="{opacity:.2f}"' if opacity < 0.99 else ""
    st = f' stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round"' if stroke != "none" else ""
    return f'<polygon points="{pts(points)}" fill="{fill}"{st}{op}/>'


def box(x: float, y: float, z0: float, w: float, d: float, h: float, roof: str, left: str, right: str, stroke: str) -> str:
    z1 = z0 + h
    return (
        poly([iso(x, y + d, z0), iso(x + w, y + d, z0), iso(x + w, y + d, z1), iso(x, y + d, z1)], left, stroke)
        + poly([iso(x + w, y, z0), iso(x + w, y + d, z0), iso(x + w, y + d, z1), iso(x + w, y, z1)], right, stroke)
        + poly([iso(x, y, z1), iso(x + w, y, z1), iso(x + w, y + d, z1), iso(x, y + d, z1)], roof, stroke)
    )


def windows(p: dict[str, str], x: float, y: float, z_base: float, w: float, d: float, h: float, seed: int, mode: str = "grid") -> str:
    out = []
    floors = max(1, int(h / 0.82))
    if mode == "ribbon":
        # Continuous horizontal architectural ribbon windows
        for fl in range(floors):
            z0 = z_base + 0.36 + fl * 0.78
            z1 = z0 + 0.34
            if z1 >= z_base + h - 0.16:
                break
            wc = p["win_cool"] if (fl + seed) % 3 == 0 else p["win_warm"]
            out.append(poly([iso(x + 0.12, y + d, z0), iso(x + w - 0.12, y + d, z0), iso(x + w - 0.12, y + d, z1), iso(x + 0.12, y + d, z1)], wc, opacity=0.72))
            out.append(poly([iso(x + w, y + 0.12, z0), iso(x + w, y + d - 0.12, z0), iso(x + w, y + d - 0.12, z1), iso(x + w, y + 0.12, z1)], wc, opacity=0.60))
        return "".join(out)

    glass = mode == "glass"
    cols_l = max(1, int(w * (2.2 if glass else 1.75)))
    cols_r = max(1, int(d * (2.2 if glass else 1.75)))
    for fl in range(floors):
        z0 = z_base + 0.34 + fl * 0.78
        z1 = z0 + (0.52 if glass else 0.38)
        if z1 >= z_base + h - 0.16:
            break
        for c in range(cols_l):
            wx0 = x + 0.15 + c * ((w - 0.30) / max(1, cols_l))
            wx1 = wx0 + min(0.24 if glass else 0.19, (w - 0.30) / max(1, cols_l) * (0.76 if glass else 0.58))
            lit = glass or (((seed * 13 + fl * 7 + c * 5) % 5) != 0)
            wc = (p["win_cool"] if glass else (p["win_warm"] if (fl + c + seed) % 3 != 0 else p["win_cool"])) if lit else p["win_off"]
            out.append(poly([iso(wx0, y + d, z0), iso(wx1, y + d, z0), iso(wx1, y + d, z1), iso(wx0, y + d, z1)], wc, opacity=0.74 if glass else (0.88 if lit else 0.65)))
        for c in range(cols_r):
            wy0 = y + 0.15 + c * ((d - 0.30) / max(1, cols_r))
            wy1 = wy0 + min(0.24 if glass else 0.19, (d - 0.30) / max(1, cols_r) * (0.76 if glass else 0.58))
            lit = glass or (((seed * 17 + fl * 11 + c * 3) % 4) != 0)
            wc = (p["win_cool"] if glass else (p["win_warm"] if (fl + c + seed) % 4 != 0 else p["win_cool"])) if lit else p["win_off"]
            out.append(poly([iso(x + w, wy0, z0), iso(x + w, wy1, z0), iso(x + w, wy1, z1), iso(x + w, wy0, z1)], wc, opacity=0.64 if glass else (0.80 if lit else 0.65)))
    return "".join(out)


def palette(dark: bool) -> dict[str, str]:
    if dark:
        return {
            "bg0": "#141c24", "bg1": "#090c10",
            "slab_top": "#1c2b21", "slab_grid": "#223428", "slab_l": "#1b2127", "slab_r": "#12171c",
            "shadow": "#06080b", "sidewalk": "#333a42", "road": "#1b2026", "lane": "#576270", "cross": "#7b8794",
            "quad": "#2a3138", "quad_b": "#3a434d", "pond_rim": "#444e59", "pond": "#1c4d66", "pond_b": "#2d6d8c",
            "b_stroke": "#0f1318", "win_warm": "#f5c774", "win_cool": "#8cc8e6", "win_off": "#131820",
            "tree_a": "#29573a", "tree_b": "#39734d", "trunk": "#594333",
            "lamp_pool": "#f5c774", "lamp_op": "0.13", "lamp_bulb": "#ffe099",
            "cloud": "#9ab3cc", "cloud_op": "0.10",
            "title": "#eef2f6", "sub": "#7f8c9b", "tag_bg": "#0d1117", "tag_fg": "#eef2f6",
        }
    return {
        "bg0": "#ebf3fb", "bg1": "#d6e4f2",
        "slab_top": "#7cb27f", "slab_grid": "#6fa472", "slab_l": "#b5afa4", "slab_r": "#948e84",
        "shadow": "#6b7b88", "sidewalk": "#cfd6de", "road": "#4d555f", "lane": "#c9d1d9", "cross": "#e8edf2",
        "quad": "#d9dfe5", "quad_b": "#bcc5ce", "pond_rim": "#b8c2cc", "pond": "#4e9ec4", "pond_b": "#3b84a8",
        "b_stroke": "#8692a2", "win_warm": "#5d7b99", "win_cool": "#7fa5c7", "win_off": "#93a3b5",
        "tree_a": "#3d7a4a", "tree_b": "#529960", "trunk": "#6e533e",
        "lamp_pool": "#ffffff", "lamp_op": "0.0", "lamp_bulb": "#f5f7fa",
        "cloud": "#ffffff", "cloud_op": "0.74",
        "title": "#18202a", "sub": "#526071", "tag_bg": "#ffffff", "tag_fg": "#18202a",
    }


def draw_slab_and_roads(p: dict[str, str]) -> str:
    n = GRID_N
    out = [
        poly([iso(0.3, 0.3, -2.1), iso(n + 0.3, 0.3, -2.1), iso(n + 0.3, n + 0.3, -2.1), iso(0.3, n + 0.3, -2.1)], p["shadow"], opacity=0.45),
        poly([iso(0, n, 0), iso(n, n, 0), iso(n, n, -1.6), iso(0, n, -1.6)], p["slab_l"], p["slab_r"], 0.7),
        poly([iso(n, 0, 0), iso(n, n, 0), iso(n, n, -1.6), iso(n, 0, -1.6)], p["slab_r"], p["slab_r"], 0.7),
        poly([iso(0, 0, 0), iso(n, 0, 0), iso(n, n, 0), iso(0, n, 0)], p["slab_top"], p["slab_grid"], 0.9),
    ]
    # 2x2 Campus Avenue Network: X in [5.4..6.6] & [13.4..14.6], Y in [5.4..6.6] & [13.4..14.6]
    for r0, r1 in [(5.4, 6.6), (13.4, 14.6)]:
        # Sidewalks
        out.append(poly([iso(r0 - 0.32, 0, 0.02), iso(r1 + 0.32, 0, 0.02), iso(r1 + 0.32, n, 0.02), iso(r0 - 0.32, n, 0.02)], p["sidewalk"]))
        out.append(poly([iso(0, r0 - 0.32, 0.02), iso(n, r0 - 0.32, 0.02), iso(n, r1 + 0.32, 0.02), iso(0, r1 + 0.32, 0.02)], p["sidewalk"]))
    for r0, r1 in [(5.4, 6.6), (13.4, 14.6)]:
        out.append(poly([iso(r0, 0, 0.03), iso(r1, 0, 0.03), iso(r1, n, 0.03), iso(r0, n, 0.03)], p["road"]))
        out.append(poly([iso(0, r0, 0.03), iso(n, r0, 0.03), iso(n, r1, 0.03), iso(0, r1, 0.03)], p["road"]))
        mid = (r0 + r1) * 0.5
        for t in range(0, n):
            if 5 <= t <= 6 or 13 <= t <= 14:
                continue
            a, b = iso(mid, t + 0.25, 0.04), iso(mid, t + 0.72, 0.04)
            c, d = iso(t + 0.25, mid, 0.04), iso(t + 0.72, mid, 0.04)
            out.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="{p["lane"]}" stroke-width="0.95"/>')
            out.append(f'<line x1="{c[0]:.1f}" y1="{c[1]:.1f}" x2="{d[0]:.1f}" y2="{d[1]:.1f}" stroke="{p["lane"]}" stroke-width="0.95"/>')

    # Crosswalks at all 4 intersections
    for ix in (6.0, 14.0):
        for iy in (6.0, 14.0):
            for k in range(4):
                off = -0.42 + k * 0.28
                for x1, y1, x2, y2 in [
                    (ix + off, iy - 0.85, ix + off, iy - 0.62),
                    (ix + off, iy + 0.62, ix + off, iy + 0.85),
                    (ix - 0.85, iy + off, ix - 0.62, iy + off),
                    (ix + 0.62, iy + off, ix + 0.85, iy + off),
                ]:
                    a, b = iso(x1, y1, 0.04), iso(x2, y2, 0.04)
                    out.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="{p["cross"]}" stroke-width="1.3"/>')

    # Center-West Campus Quad (x: 0.7..4.9, y: 7.2..12.8) with Reflecting Pond & Fountain
    out.append(poly([iso(0.8, 7.3, 0.02), iso(4.8, 7.3, 0.02), iso(4.8, 12.7, 0.02), iso(0.8, 12.7, 0.02)], p["quad"], p["quad_b"], 0.7))
    out.append(poly([iso(1.6, 8.3, 0.04), iso(4.0, 8.3, 0.04), iso(4.0, 11.7, 0.04), iso(1.6, 11.7, 0.04)], p["pond_rim"]))
    out.append(poly([iso(1.75, 8.45, 0.05), iso(3.85, 8.45, 0.05), iso(3.85, 11.55, 0.05), iso(1.75, 11.55, 0.05)], p["pond"], p["pond_b"], 0.7))
    fc = iso(2.8, 10.0, 0.07)
    out.append(f'<ellipse cx="{fc[0]:.1f}" cy="{fc[1]:.1f}" rx="8" ry="4" fill="none" stroke="#bce6fa" stroke-width="0.9" opacity="0.55" class="shimmer"/>')
    out.append(f'<circle cx="{fc[0]:.1f}" cy="{fc[1]-2:.1f}" r="2.2" fill="#d9f3ff" opacity="0.75" class="shimmer"/>')
    return "\n".join(out)


def draw_unique_building(
    p: dict[str, str],
    dark: bool,
    x: float,
    y: float,
    w: float,
    d: float,
    h: float,
    archetype: str,
    label: str,
    accent: str,
    seed: int,
    mat_idx: int,
) -> str:
    mats = MATS_DARK if dark else MATS_LIGHT
    roof, left, right = mats[mat_idx % len(mats)]
    st = p["b_stroke"]
    out = []

    # Ground cast shadow
    sh = min(h * 0.24, 1.9)
    out.append(poly([iso(x + w, y, 0.03), iso(x + w + sh, y + sh * 0.35, 0.03), iso(x + w + sh, y + d + sh * 0.35, 0.03), iso(x + w, y + d, 0.03)], p["shadow"], opacity=0.33))

    wmode = "glass" if archetype in ("glass_atrium", "cantilever_lab", "art_deco_spire") else ("ribbon" if archetype in ("brutalist_slab", "helipad_hq", "tech_bunker") else "grid")
    top_z = h

    if archetype == "setback_tower":
        h1, h2 = h * 0.62, h * 0.38
        out.append(box(x, y, 0, w, d, h1, roof, left, right, st) + windows(p, x, y, 0, w, d, h1, seed))
        sx, sy, sw, sd = x + w * 0.16, y + d * 0.16, w * 0.68, d * 0.68
        out.append(box(sx, sy, h1, sw, sd, h2, roof, left, right, st) + windows(p, sx, sy, h1, sw, sd, h2, seed + 5))
        a0, a1 = iso(x + w * 0.5, y + d * 0.5, h), iso(x + w * 0.5, y + d * 0.5, h + 1.6)
        out.append(f'<line x1="{a0[0]:.1f}" y1="{a0[1]:.1f}" x2="{a1[0]:.1f}" y2="{a1[1]:.1f}" stroke="#9aa7b8" stroke-width="1.3"/><circle cx="{a1[0]:.1f}" cy="{a1[1]:.1f}" r="2.4" fill="{accent}" class="beacon"/>')
        top_z = h + 1.7

    elif archetype == "twin_towers":
        tw = w * 0.42
        gap = w - 2 * tw
        out.append(box(x, y, 0, tw, d, h, roof, left, right, st) + windows(p, x, y, 0, tw, d, h, seed))
        out.append(box(x + tw - 0.04, y + d * 0.25, h * 0.56, gap + 0.08, d * 0.5, 0.7, accent, p["win_cool"], p["win_warm"], st))
        out.append(box(x + tw + gap, y, 0, tw, d, h * 0.88, roof, left, right, st) + windows(p, x + tw + gap, y, 0, tw, d, h * 0.88, seed + 7))
        top_z = h + 0.5

    elif archetype == "green_terrace":
        h1, h2 = h * 0.55, h * 0.45
        out.append(box(x, y, 0, w, d, h1, p["tree_a"], left, right, st) + windows(p, x, y, 0, w, d, h1, seed))
        out.append(box(x, y, h1, w * 0.62, d * 0.64, h2, roof, left, right, st) + windows(p, x, y, h1, w * 0.62, d * 0.64, h2, seed + 3))
        for tx, ty in [(x + w * 0.78, y + d * 0.76), (x + w * 0.80, y + d * 0.30), (x + w * 0.28, y + d * 0.82)]:
            pt = iso(tx, ty, h1 + 0.3)
            out.append(f'<circle cx="{pt[0]:.1f}" cy="{pt[1]:.1f}" r="4.4" fill="{p["tree_b"]}"/>')
        top_z = h + 0.4

    elif archetype == "observatory":
        bh = h * 0.78
        out.append(box(x, y, 0, w, d, bh, roof, left, right, st) + windows(p, x, y, 0, w, d, bh, seed))
        dc = iso(x + w * 0.5, y + d * 0.5, bh + 0.4)
        dr = min(w, d) * 9.5
        out.append(f'<ellipse cx="{dc[0]:.1f}" cy="{dc[1]+dr*0.35:.1f}" rx="{dr:.1f}" ry="{dr*0.46:.1f}" fill="{right}" stroke="{st}" stroke-width="0.6"/>')
        out.append(f'<path d="M {dc[0]-dr:.1f} {dc[1]+dr*0.35:.1f} A {dr:.1f} {dr:.1f} 0 0 1 {dc[0]+dr:.1f} {dc[1]+dr*0.35:.1f} Z" fill="{roof}" stroke="{accent}" stroke-width="0.9"/>')
        out.append(f'<path d="M {dc[0]-2:.1f} {dc[1]-dr*0.56:.1f} L {dc[0]+3.8:.1f} {dc[1]+dr*0.35:.1f}" stroke="#121820" stroke-width="2.6" stroke-linecap="round"/>')
        top_z = bh + 1.5

    elif archetype == "glass_atrium":
        out.append(box(x, y, 0, w, d, h, roof, left, right, st) + windows(p, x, y, 0, w, d, h, seed, "glass"))
        ov = 0.14
        out.append(box(x - ov, y - ov, h, w + ov * 2, d + ov * 2, 0.22, roof, accent, right, st))
        top_z = h + 0.4

    elif archetype in ("pitched_hall", "gable_dorm"):
        wh = h * 0.72
        rh = wh + (1.15 if archetype == "pitched_hall" else 0.85)
        out.append(box(x, y, 0, w, d, wh, roof, left, right, st) + windows(p, x, y, 0, w, d, wh, seed))
        ym = y + d * 0.5
        r_l, r_r = iso(x, ym, rh), iso(x + w, ym, rh)
        rcol = accent if archetype == "pitched_hall" else roof
        out.append(poly([iso(x, y, wh), iso(x + w, y, wh), r_r, r_l], rcol, st, 0.65, 0.85))
        out.append(poly([iso(x, y + d, wh), iso(x + w, y + d, wh), r_r, r_l], rcol, st, 0.65))
        out.append(poly([iso(x + w, y + d, wh), iso(x + w, y, wh), r_r], right, st, 0.65))
        top_z = rh + 0.2

    elif archetype == "clock_tower":
        ch = round(max(h * 1.12, 1.6), 2)
        cw, cd = min(w, 1.3), min(d, 1.3)
        cx, cy = x + (w - cw) * 0.5, y + (d - cd) * 0.5
        out.append(box(cx, cy, 0, cw, cd, ch, roof, left, right, st) + windows(p, cx, cy, 0, cw, cd, ch * 0.64, seed))
        cf1, cf2 = iso(cx + cw * 0.5, cy + cd, ch - 0.6), iso(cx + cw, cy + cd * 0.5, ch - 0.6)
        out.append(f'<circle cx="{cf1[0]:.1f}" cy="{cf1[1]:.1f}" r="4.6" fill="#f7e7c0" stroke="{accent}" stroke-width="1.1"/>')
        out.append(f'<circle cx="{cf2[0]:.1f}" cy="{cf2[1]:.1f}" r="4.2" fill="#e6d3a8" stroke="{accent}" stroke-width="1.0"/>')
        tip = iso(cx + cw * 0.5, cy + cd * 0.5, ch + 1.55)
        out.append(poly([iso(cx, cy + cd, ch), iso(cx + cw, cy + cd, ch), tip], accent, st))
        out.append(poly([iso(cx + cw, cy, ch), iso(cx + cw, cy + cd, ch), tip], right, st))
        top_z = ch + 1.6

    elif archetype == "l_wing":
        out.append(box(x, y, 0, w, d * 0.52, h, roof, left, right, st) + windows(p, x, y, 0, w, d * 0.52, h, seed))
        out.append(box(x, y + d * 0.50, 0, w * 0.54, d * 0.50, h * 0.72, roof, left, right, st) + windows(p, x, y + d * 0.50, 0, w * 0.54, d * 0.50, h * 0.72, seed + 9))

    elif archetype == "sawtooth_studio":
        bh = h * 0.78
        out.append(box(x, y, 0, w, d, bh, roof, left, right, st) + windows(p, x, y, 0, w, d, bh, seed))
        bw = w / 3.0
        for i in range(3):
            bx0, bx1 = x + i * bw, x + (i + 1) * bw
            out.append(poly([iso(bx0, y + d, bh), iso(bx1, y + d, bh), iso(bx0, y + d, bh + 0.62)], left, st))
            out.append(poly([iso(bx0, y, bh + 0.62), iso(bx0, y + d, bh + 0.62), iso(bx1, y + d, bh), iso(bx1, y, bh)], p["win_cool"], st, 0.55, 0.72))
        top_z = bh + 0.8

    elif archetype == "radome_hub":
        out.append(box(x, y, 0, w, d, h, roof, left, right, st) + windows(p, x, y, 0, w, d, h, seed))
        db, dc = iso(x + w * 0.5, y + d * 0.5, h), iso(x + w * 0.5, y + d * 0.5, h + 0.6)
        out.append(f'<line x1="{db[0]:.1f}" y1="{db[1]:.1f}" x2="{dc[0]:.1f}" y2="{dc[1]:.1f}" stroke="#8d99a8" stroke-width="1.8"/>')
        out.append(f'<ellipse cx="{dc[0]:.1f}" cy="{dc[1]:.1f}" rx="8" ry="4.8" transform="rotate(-24 {dc[0]:.1f} {dc[1]:.1f})" fill="#dbe6f2" stroke="{accent}" stroke-width="1"/>')
        top_z = h + 1.0

    elif archetype == "solar_lab":
        out.append(box(x, y, 0, w, d, h, roof, left, right, st) + windows(p, x, y, 0, w, d, h, seed))
        for s in range(2):
            sx = x + 0.22 + s * (w * 0.40)
            out.append(poly([iso(sx, y + 0.25, h + 0.06), iso(sx + w * 0.3, y + 0.25, h + 0.06), iso(sx + w * 0.3, y + d - 0.25, h + 0.32), iso(sx, y + d - 0.25, h + 0.32)], "#245478", "#6cb8f5", 0.65))

    elif archetype == "water_tower_loft":
        out.append(box(x, y, 0, w, d, h, roof, left, right, st) + windows(p, x, y, 0, w, d, h, seed))
        wt = iso(x + w * 0.35, y + d * 0.35, h + 0.65)
        wb = iso(x + w * 0.35, y + d * 0.35, h)
        out.append(f'<line x1="{wb[0]-3:.1f}" y1="{wb[1]:.1f}" x2="{wt[0]-2:.1f}" y2="{wt[1]+4:.1f}" stroke="#7a8594" stroke-width="1.1"/>')
        out.append(f'<line x1="{wb[0]+3:.1f}" y1="{wb[1]:.1f}" x2="{wt[0]+2:.1f}" y2="{wt[1]+4:.1f}" stroke="#7a8594" stroke-width="1.1"/>')
        out.append(f'<rect x="{wt[0]-5:.1f}" y="{wt[1]-4:.1f}" width="10" height="8" rx="1.5" fill="#8c6747" stroke="{st}" stroke-width="0.6"/>')
        out.append(f'<polygon points="{wt[0]-6:.1f},{wt[1]-4:.1f} {wt[0]:.1f},{wt[1]-9:.1f} {wt[0]+6:.1f},{wt[1]-4:.1f}" fill="#5c4738"/>')
        top_z = h + 1.2

    elif archetype == "cantilever_lab":
        h1 = h * 0.45
        out.append(box(x + 0.2, y + 0.2, 0, w - 0.4, d - 0.4, h1, roof, left, right, st))
        out.append(box(x, y, h1, w, d, h - h1, roof, left, right, st) + windows(p, x, y, h1, w, d, h - h1, seed, "glass"))

    elif archetype == "stepped_pyramid":
        for tier, frac in [(0, 1.0), (1, 0.72), (2, 0.44)]:
            th = h / 3.0
            tw, td = w * frac, d * frac
            tx, ty = x + (w - tw) * 0.5, y + (d - td) * 0.5
            out.append(box(tx, ty, tier * th, tw, td, th, roof, left, right, st))
            if tier < 2:
                out.append(windows(p, tx, ty, tier * th, tw, td, th, seed + tier))

    elif archetype == "helipad_hq":
        out.append(box(x, y, 0, w, d, h, roof, left, right, st) + windows(p, x, y, 0, w, d, h, seed, "ribbon"))
        hc = iso(x + w * 0.5, y + d * 0.5, h + 0.04)
        out.append(f'<ellipse cx="{hc[0]:.1f}" cy="{hc[1]:.1f}" rx="10" ry="5" fill="none" stroke="{accent}" stroke-width="1.1"/>')
        out.append(f'<text x="{hc[0]:.1f}" y="{hc[1]+2.8:.1f}" text-anchor="middle" font-family="monospace" font-size="7.5" font-weight="700" fill="{accent}">H</text>')

    elif archetype == "greenhouse_pavilion":
        bh = h * 0.55
        out.append(box(x, y, 0, w, d, bh, p["tree_a"], left, right, st) + windows(p, x, y, 0, w, d, bh, seed))
        out.append(box(x + 0.14, y + 0.14, bh, w - 0.28, d - 0.28, h * 0.45, p["win_cool"], p["win_cool"], p["pond"], st))

    elif archetype == "art_deco_spire":
        out.append(box(x, y, 0, w, d, h * 0.75, roof, left, right, st) + windows(p, x, y, 0, w, d, h * 0.75, seed, "glass"))
        sx, sy, sw, sd = x + w * 0.24, y + d * 0.24, w * 0.52, d * 0.52
        out.append(box(sx, sy, h * 0.75, sw, sd, h * 0.25, accent, left, right, st))
        tip = iso(x + w * 0.5, y + d * 0.5, h + 1.3)
        out.append(poly([iso(sx, sy + sd, h), iso(sx + sw, sy + sd, h), tip], accent, st))
        out.append(poly([iso(sx + sw, sy, h), iso(sx + sw, sy + sd, h), tip], right, st))
        top_z = h + 1.4

    elif archetype == "penthouse_studio":
        out.append(box(x, y, 0, w, d, h * 0.80, roof, left, right, st) + windows(p, x, y, 0, w, d, h * 0.80, seed))
        out.append(box(x + 0.15, y + 0.15, h * 0.80, w * 0.55, d * 0.55, h * 0.24, accent, p["win_warm"], p["win_cool"], st))

    else:
        # courtyard_dorm / arched_library / brutalist_slab / tech_bunker
        out.append(box(x, y, 0, w, d, h, roof, left, right, st) + windows(p, x, y, 0, w, d, h, seed, wmode))
        m = 0.24
        if w > 1.1 and d > 1.1:
            fill_in = p["tree_a"] if archetype == "courtyard_dorm" else left
            out.append(poly([iso(x + m, y + m, h + 0.03), iso(x + w - m, y + m, h + 0.03), iso(x + w - m, y + d - m, h + 0.03), iso(x + m, y + d - m, h + 0.03)], fill_in, accent, 0.8))

    label_svg = ""
    if label:
        top_pt = iso(x + w * 0.5, y + d * 0.5, top_z + 0.30)
        trimmed = label[:14]
        short = html.escape(trimmed) + ("&#8230;" if len(label) > 14 else "")
        tw = max(36, (len(trimmed) + (1 if len(label) > 14 else 0)) * 5.2 + 10)
        label_svg = (
            f'<rect x="{top_pt[0] - tw/2:.1f}" y="{top_pt[1] - 14:.1f}" width="{tw:.1f}" height="13.5" rx="3" fill="{p["tag_bg"]}" fill-opacity="0.88" stroke="{accent}" stroke-width="0.8"/>'
            f'<text x="{top_pt[0]:.1f}" y="{top_pt[1] - 4.6:.1f}" text-anchor="middle" class="tag">{short}</text>'
        )
    return "\n".join(out), label_svg


def draw_iso_car_def(def_id: str, direction: str, body: str, dark: bool) -> str:
    """True 3D isometric car (sedan/shuttle) oriented cleanly along the +X, -X, +Y, or -Y avenue."""
    # Local isometric basis vectors matching TILE_W=23, TILE_H=11.5 (2:1 slope)
    # +X moves (+2, +1), -X moves (-2, -1), +Y moves (-2, +1), -Y moves (+2, -1)
    dirs = {
        "+x": (1.0, 0.5, -1.0, 0.5),
        "-x": (-1.0, -0.5, 1.0, -0.5),
        "+y": (-1.0, 0.5, -1.0, -0.5),
        "-y": (1.0, -0.5, 1.0, 0.5),
    }
    fx, fy, rx, ry = dirs[direction]

    def pt(f: float, r: float, z: float) -> tuple[float, float]:
        return (f * fx + r * rx, f * fy + r * ry - z)

    # 3D car body (length 11, width 5.2, lower height 3.2, cabin height 5.6)
    l, w, h1, h2 = 5.5, 2.5, 3.0, 5.4
    roof_col = "#dbe5f0" if dark else "#f2f5f8"
    side_dark = "#18202a"
    # Ground shadow
    sh = poly([pt(-l-1, -w-0.6, -0.3), pt(l+1, -w-0.6, -0.3), pt(l+1, w+0.6, -0.3), pt(-l-1, w+0.6, -0.3)], "#000", opacity=0.40)
    # Headlight beams (night mode)
    beam = ""
    if dark:
        beam = poly([pt(l, -w*0.65, 1.2), pt(l+16, -w*1.7, 0.2), pt(l+16, w*1.7, 0.2), pt(l, w*0.65, 1.2)], "#fff1b8", opacity=0.16)
    # Lower body top + visible sides
    chassis_top = poly([pt(-l, -w, h1), pt(l, -w, h1), pt(l, w, h1), pt(-l, w, h1)], body, "#0c1015", 0.45)
    side_a = poly([pt(-l, w, 0), pt(l, w, 0), pt(l, w, h1), pt(-l, w, h1)], body, "#0c1015", 0.45)
    side_b = poly([pt(l, -w, 0), pt(l, w, 0), pt(l, w, h1), pt(l, -w, h1)], side_dark, "#0c1015", 0.45, 0.85)
    # Cabin greenhouse
    cl, cw = 2.7, 2.0
    cabin_top = poly([pt(-cl, -cw, h2), pt(cl, -cw, h2), pt(cl, cw, h2), pt(-cl, cw, h2)], roof_col, "#0c1015", 0.4)
    windshield = poly([pt(cl, -cw, h2), pt(cl, cw, h2), pt(cl+1.2, cw, h1), pt(cl+1.2, -cw, h1)], "#8ecae6", "#0c1015", 0.4, 0.88)
    cab_side = poly([pt(-cl, cw, h1), pt(cl, cw, h1), pt(cl, cw, h2), pt(-cl, cw, h2)], "#6998b8", "#0c1015", 0.4, 0.85)
    # Headlights & taillights
    hl1, hl2 = pt(l, -w*0.55, 1.6), pt(l, w*0.55, 1.6)
    tl = pt(-l, 0, 1.6)
    lights = (
        f'<circle cx="{hl1[0]:.1f}" cy="{hl1[1]:.1f}" r="1.1" fill="#fff4bd"/>'
        f'<circle cx="{hl2[0]:.1f}" cy="{hl2[1]:.1f}" r="1.1" fill="#fff4bd"/>'
        f'<circle cx="{tl[0]:.1f}" cy="{tl[1]:.1f}" r="1.0" fill="#e6533c"/>'
    )
    return f'<g id="{def_id}">{beam}{sh}{side_a}{side_b}{chassis_top}{cab_side}{windshield}{cabin_top}{lights}</g>'


def draw_walker(name: str, x1: float, y1: float, x2: float, y2: float, color: str, dur: float, delay: float) -> tuple[str, str]:
    p1, p2 = iso(x1, y1, 0.05), iso(x2, y2, 0.05)
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    css = f"@keyframes {name}{{0%,100%{{transform:translate(0,0)}}50%{{transform:translate({dx:.1f}px,{dy:.1f}px)}}}}"
    svg = (
        f'<g style="animation:{name} {dur:.1f}s linear {delay:.1f}s infinite" class="mv">'
        f'<ellipse cx="{p1[0]:.1f}" cy="{p1[1]+1:.1f}" rx="2.4" ry="1.2" fill="#000" opacity="0.38"/>'
        f'<line x1="{p1[0]:.1f}" y1="{p1[1]:.1f}" x2="{p1[0]:.1f}" y2="{p1[1]-4.8:.1f}" stroke="{color}" stroke-width="2.1" stroke-linecap="round"/>'
        f'<circle cx="{p1[0]:.1f}" cy="{p1[1]-6.4:.1f}" r="1.6" fill="#f3d5b5"/>'
        f"</g>"
    )
    return css, svg


def draw_moving_car(name: str, def_id: str, x1: float, y1: float, x2: float, y2: float, dur: float, delay: float) -> tuple[str, str]:
    p1, p2 = iso(x1, y1, 0.06), iso(x2, y2, 0.06)
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    css = f"@keyframes {name}{{0%{{transform:translate(0,0);opacity:0}}6%{{opacity:1}}94%{{opacity:1}}100%{{transform:translate({dx:.1f}px,{dy:.1f}px);opacity:0}}}}"
    svg = f'<g style="animation:{name} {dur:.1f}s linear {delay:.1f}s infinite" class="mv"><use href="#{def_id}" x="{p1[0]:.1f}" y="{p1[1]:.1f}"/></g>'
    return css, svg


def draw_clouds(p: dict[str, str]) -> tuple[str, str]:
    specs = [
        ("cl1", 90, 72, 1.10, 44.0, 0.0),
        ("cl2", 390, 46, 0.88, 54.0, -19.0),
        ("cl3", 680, 88, 1.18, 48.0, -31.0),
    ]
    css_list, svgs = [], []
    for cname, x, y, sc, dur, delay in specs:
        css_list.append(
            f"@keyframes {cname}{{0%{{transform:translateX(-120px);opacity:0}}"
            f"12%{{opacity:1}}88%{{opacity:1}}100%{{transform:translateX(280px);opacity:0}}}}"
        )
        svgs.append(
            f'<g style="animation:{cname} {dur:.1f}s linear {delay:.1f}s infinite" class="mv">'
            f'<g transform="translate({x},{y}) scale({sc:.2f})" opacity="{p["cloud_op"]}">'
            f'<ellipse cx="34" cy="18" rx="36" ry="11" fill="{p["cloud"]}"/>'
            f'<ellipse cx="58" cy="14" rx="25" ry="12" fill="{p["cloud"]}"/>'
            f'<ellipse cx="18" cy="14" rx="19" ry="9" fill="{p["cloud"]}"/>'
            f"</g></g>"
        )
    return "".join(css_list), "".join(svgs)


def commits_to_floors(commits: int) -> int:
    if commits <= 50:
        return 1 + (commits // 5)
    return 11 + ((commits - 50) // 15)


def render_campus_svg(data: dict, dark: bool) -> str:
    global OY
    p = palette(dark)
    items: list[tuple[float, str]] = []
    labels: list[str] = []

    b_list = data["buildings"]

    # Uncapped floors: auto-expand SVG upward if tall skyscrapers rise near the header
    OY = 148.0
    min_top_y = 74.0
    for idx, b in enumerate(b_list[: len(LOTS)]):
        lx, ly, max_w, max_d = LOTS[idx]
        floors = commits_to_floors(b["commits"])
        h = 0.95 + (floors - 1) * 0.78
        top_y = iso(lx + max_w * 0.5, ly + max_d * 0.5, h + 2.2)[1] - 18.0
        if top_y < min_top_y:
            min_top_y = top_y
    extra_h = max(0, math.ceil(74.0 - min_top_y))
    OY = 148.0 + extra_h
    svg_h = 620 + extra_h

    for idx, b in enumerate(b_list[: len(LOTS)]):
        lx, ly, max_w, max_d = LOTS[idx]
        # Absolute codebase-size scaling (anchored to real KB, independent of other repos)
        # ~0-10 KB -> ~0.85 tiles; ~100 KB -> ~1.55; ~3,000 KB -> ~2.48; ~80,000 KB -> ~3.55 tiles
        size_score = min(1.0, (math.log10(max(1, b["size_kb"]) + 1) / 5.0) ** 1.35)
        w = round(min(max_w, 0.72 + 2.88 * size_score), 2)
        d = round(min(max_d, 0.72 + 2.78 * size_score), 2)

        # Uncapped absolute commit-to-floor scaling: +1 floor / 5 commits (up to 50), then +1 floor / 15 commits
        floors = commits_to_floors(b["commits"])
        h = round(0.95 + (floors - 1) * 0.78, 2)

        bx = lx + (max_w - w) * 0.5
        by = ly + (max_d - d) * 0.5
        # Every repository gets a distinct archetype (cycle through all 23 unique archetypes)
        archetype = ARCHETYPES[idx % len(ARCHETYPES)]
        hval = int(hashlib.md5(b["name"].encode("utf-8")).hexdigest()[:6], 16)
        depth = (bx + w * 0.5) + (by + d * 0.5)
        b_svg, l_svg = draw_unique_building(p, dark, bx, by, w, d, h, archetype, b["name"], b["accent"], hval % 997, idx)
        items.append((depth, b_svg))
        if l_svg:
            labels.append(l_svg)

    # Reusable <defs> symbols for optimized SVG size
    tree_def = (
        f'<g id="tr">'
        f'<ellipse cx="3" cy="1" rx="6.2" ry="3" fill="{p["shadow"]}" opacity="0.34"/>'
        f'<line x1="0" y1="0" x2="0" y2="-5.5" stroke="{p["trunk"]}" stroke-width="2"/>'
        f'<circle cx="0" cy="-9.5" r="6.2" fill="{p["tree_a"]}"/>'
        f'<circle cx="-1.4" cy="-13" r="4.4" fill="{p["tree_b"]}"/>'
        f"</g>"
    )
    lamp_pool = f'<ellipse cx="0" cy="0" rx="11" ry="5.5" fill="{p["lamp_pool"]}" opacity="{p["lamp_op"]}"/>' if p["lamp_op"] != "0.0" else ""
    lamp_def = (
        f'<g id="lp">{lamp_pool}'
        f'<line x1="0" y1="0" x2="0" y2="-10" stroke="#6c7785" stroke-width="1.1"/>'
        f'<circle cx="0" cy="-10.5" r="1.9" fill="{p["lamp_bulb"]}"/>'
        f"</g>"
    )
    car_defs = "".join([
        draw_iso_car_def("car_px", "+x", "#c95b42", dark),
        draw_iso_car_def("car_mx", "-x", "#4f86b8", dark),
        draw_iso_car_def("car_py", "+y", "#d4a359", dark),
        draw_iso_car_def("car_my", "-y", "#4ca67b", dark),
        draw_iso_car_def("car_px2", "+x", "#d8e0ea", dark),
        draw_iso_car_def("car_py2", "+y", "#e06c4e", dark),
    ])

    # Trees around quad & campus edges
    for tx, ty in [
        (0.4, 7.6), (0.4, 10.2), (0.4, 12.6), (1.3, 7.6), (4.4, 7.6), (1.3, 12.3), (4.4, 12.3),
        (5.0, 9.4), (5.0, 11.2), (0.4, 5.1), (19.6, 5.1), (19.6, 8.8), (19.6, 12.2),
        (5.1, 15.0), (5.1, 18.6), (14.9, 18.6), (19.5, 18.6), (0.5, 19.4), (10.0, 19.5),
    ]:
        pt = iso(tx, ty, 0.02)
        items.append((tx + ty, f'<use href="#tr" x="{pt[0]:.1f}" y="{pt[1]:.1f}"/>'))

    # Streetlights along both avenues
    for lx, ly in [
        (5.2, 2.5), (5.2, 9.8), (5.2, 17.0), (14.8, 2.5), (14.8, 9.8), (14.8, 17.0),
        (2.5, 5.2), (9.8, 5.2), (17.2, 5.2), (2.5, 14.8), (9.8, 14.8), (17.2, 14.8),
    ]:
        pt = iso(lx, ly, 0.03)
        items.append((lx + ly, f'<use href="#lp" x="{pt[0]:.1f}" y="{pt[1]:.1f}"/>'))

    items.sort(key=lambda it: it[0])

    anim_css, movers = [], []
    # Walking students on sidewalks & around quad
    for spec in [
        ("w1", 5.25, 0.8, 5.25, 4.9, "#e06c4e", 13.5, 0.0),
        ("w2", 6.75, 7.4, 6.75, 12.8, "#5c9ce6", 15.0, -4.0),
        ("w3", 13.25, 7.4, 13.25, 12.8, "#4eb882", 14.0, -2.0),
        ("w4", 1.0, 5.25, 4.9, 5.25, "#e6a94e", 12.0, -6.0),
        ("w5", 7.4, 6.75, 12.8, 6.75, "#d4a359", 13.0, -3.0),
        ("w6", 7.4, 13.25, 12.8, 13.25, "#7cc6e8", 12.5, -5.0),
        ("w7", 1.2, 7.9, 4.4, 7.9, "#e06c4e", 11.0, -1.5),
        ("w8", 4.4, 8.0, 4.4, 12.2, "#a8c7fa", 12.5, -7.0),
        ("w9", 1.2, 12.2, 4.4, 12.2, "#4eb882", 11.5, -4.5),
        ("w10", 14.75, 15.2, 14.75, 19.2, "#f3c677", 13.0, -8.0),
    ]:
        c, s = draw_walker(*spec)
        anim_css.append(c)
        movers.append(s)

    # Realistic 3D isometric cars cruising along both avenues
    for spec in [
        ("c1", "car_py", 5.72, 0.3, 5.72, 19.7, 10.5, 0.0),
        ("c2", "car_my", 6.28, 19.7, 6.28, 0.3, 11.8, -5.0),
        ("c3", "car_px", 0.3, 6.28, 19.7, 6.28, 11.2, -2.2),
        ("c4", "car_mx", 19.7, 5.72, 0.3, 5.72, 10.8, -6.5),
        ("c5", "car_py2", 13.72, 0.3, 13.72, 19.7, 11.0, -3.5),
        ("c6", "car_my", 14.28, 19.7, 14.28, 0.3, 12.2, -8.0),
        ("c7", "car_px2", 0.3, 14.28, 19.7, 14.28, 10.6, -1.5),
        ("c8", "car_mx", 19.7, 13.72, 0.3, 13.72, 11.5, -7.2),
    ]:
        c, s = draw_moving_car(*spec)
        anim_css.append(c)
        movers.append(s)

    cloud_css, cloud_svg = draw_clouds(p)
    anim_css.append(cloud_css)

    seen_langs = []
    for b in b_list:
        if b["lang"] not in seen_langs:
            seen_langs.append(b["lang"])
    legend = []
    lx = 28
    for lang in seen_langs[:6]:
        col = LANG_ACCENTS.get(lang, "#93a0b0")
        legend.append(
            f'<rect x="{lx}" y="{svg_h - 32}" width="8" height="8" rx="1.5" fill="{col}"/>'
            f'<text x="{lx + 13}" y="{svg_h - 25}" class="sub">{html.escape(lang)}</text>'
        )
        lx += 28 + len(lang) * 6.8

    login = html.escape(data["login"])
    subtitle = html.escape(
        f"{len(b_list)} buildings = {data['total_repos']} repos  |  footprint = codebase KB  |  +1 floor / 5 commits (15 after 50)"
    )
    updated = html.escape(data["updated"])

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1040 {svg_h}" width="1040" height="{svg_h}" role="img" aria-label="Living 3D GitHub Campus for {login}">
  <defs>
    <radialGradient id="bgGlow" cx="50%" cy="46%" r="60%">
      <stop offset="0%" stop-color="{p['bg0']}"/>
      <stop offset="100%" stop-color="{p['bg1']}"/>
    </radialGradient>
    {tree_def}
    {lamp_def}
    {car_defs}
  </defs>
  <style><![CDATA[
    .title {{ font: 600 15.5px 'Segoe UI', -apple-system, Helvetica, Arial, sans-serif; fill: {p['title']}; }}
    .sub {{ font: 400 11px 'Cascadia Code', ui-monospace, Consolas, monospace; fill: {p['sub']}; }}
    .tag {{ font: 600 8.2px 'Cascadia Code', ui-monospace, Consolas, monospace; fill: {p['tag_fg']}; }}
    @keyframes beacon {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.25; }} }}
    @keyframes shimmer {{ 0%, 100% {{ opacity: 0.55; }} 50% {{ opacity: 0.18; }} }}
    .beacon {{ animation: beacon 2.4s ease-in-out infinite; }}
    .shimmer {{ animation: shimmer 3.6s ease-in-out infinite; }}
    {''.join(anim_css)}
    @media (prefers-reduced-motion: reduce) {{
      .mv, .beacon, .shimmer {{ animation: none !important; }}
    }}
  ]]></style>

  <rect width="1040" height="{svg_h}" rx="16" fill="url(#bgGlow)"/>
  {draw_slab_and_roads(p)}
  {''.join(movers)}
  {''.join(frag for _, frag in items)}
  {''.join(labels)}
  {cloud_svg}

  <text x="28" y="34" class="title">{login}</text>
  <text x="28" y="52" class="sub">{subtitle}</text>
  <text x="1012" y="34" text-anchor="end" class="sub">{updated}</text>
  {''.join(legend)}
</svg>
"""


def update_readme(data: dict) -> None:
    if not README.exists():
        return
    links = " &nbsp;·&nbsp; ".join(
        f'<a href="{html.escape(b["url"])}">{html.escape(b["name"])}</a>'
        for b in data["buildings"]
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
    user = resolve_username()
    ASSETS.mkdir(parents=True, exist_ok=True)
    data = collect_campus(user)
    (ASSETS / "campus-dark.svg").write_text(render_campus_svg(data, dark=True), encoding="utf-8")
    (ASSETS / "campus-light.svg").write_text(render_campus_svg(data, dark=False), encoding="utf-8")
    update_readme(data)
    print(f"Generated 3D campus for {data['login']}: {len(data['buildings'])} unique buildings ({data['total_repos']} repos)")


if __name__ == "__main__":
    main()
