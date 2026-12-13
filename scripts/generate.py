#!/usr/bin/env python3
"""
Living 3D Isometric Campus SVG generator for GitHub Profile README.
Zero external dependencies — Python 3 stdlib + live GitHub REST API.

Each non-fork repository becomes a unique 3D campus building:
  - Footprint (width x depth) scales with codebase size (KB)
  - Height (floors) scales with real commit count
  - Distinct architectural archetype & facade material per lot/repo
Animated pure-CSS walkers, cars with headlights, drifting clouds, pond shimmer, and beacons.
"""

from __future__ import annotations

import html
import json
import math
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

TILE_W = 28.0
TILE_H = 14.0
OX = 460.0
OY = 142.0
Z_SCALE = 11.0

LANG_ACCENTS = {
    "Rust": "#e06c4e",
    "C#": "#4eb882",
    "Python": "#5c9ce6",
    "TypeScript": "#5c9ce6",
    "JavaScript": "#d4a359",
    "Java": "#c88652",
    "C++": "#d96b8a",
    "C": "#8c96a4",
    "Go": "#45b2cc",
    "HTML": "#d97548",
    "CSS": "#7d88c4",
    "Shell": "#6ab56c",
    "PowerShell": "#5482b8",
}

# 12 non-overlapping campus lots, each paired with a distinct architectural archetype
# (base_x, base_y, max_w, max_d, archetype)
LOTS = [
    (1.0, 1.0, 2.7, 2.5, "setback_tower"),   # NW flagship
    (8.7, 1.1, 2.6, 2.4, "twin_towers"),     # NE flagship
    (8.7, 8.7, 2.6, 2.3, "green_terrace"),   # SE flagship
    (11.7, 1.2, 2.2, 2.0, "observatory"),    # NE outer
    (1.1, 4.0, 2.2, 1.7, "glass_atrium"),    # NW south
    (8.8, 4.0, 2.1, 1.7, "pitched_hall"),    # NE inner
    (11.8, 8.8, 2.1, 2.1, "l_wing"),         # SE east
    (4.1, 1.1, 1.6, 1.7, "clock_tower"),     # NW east
    (3.8, 3.6, 1.8, 1.9, "sawtooth_studio"), # NW corner
    (11.4, 3.9, 1.8, 1.7, "radome_hub"),     # NE south
    (8.9, 11.6, 2.0, 2.0, "solar_lab"),      # SE south-west
    (11.5, 11.7, 2.2, 1.9, "courtyard_dorm"),# SE south-east
]

# Distinct facade materials (roof, left_wall, right_wall) for dark and light modes
MATERIALS_DARK = [
    ("#39414d", "#29303b", "#1e242c"),  # charcoal steel
    ("#2f403c", "#21302d", "#182421"),  # dark emerald slate
    ("#3f3530", "#302723", "#231c19"),  # warm brick
    ("#2f3b4d", "#212b3a", "#18202c"),  # midnight glass
    ("#403c32", "#302d25", "#24211b"),  # sandstone dark
    ("#363340", "#272530", "#1d1b24"),  # slate basalt
]
MATERIALS_LIGHT = [
    ("#dfe5ee", "#c2cbd7", "#a5b0c0"),  # light steel
    ("#d4e3dc", "#b5ccc1", "#98b3a6"),  # sage stone
    ("#e6d5cb", "#cfaea0", "#b59283"),  # campus brick
    ("#d1dfed", "#acc2d9", "#8ea7c2"),  # sky glass
    ("#ebe2d0", "#d4c7ae", "#baac92"),  # limestone
    ("#dcdbe6", "#bebdcf", "#a2a1b5"),  # granite
]


def api_request(url: str) -> tuple[object, dict[str, str]]:
    headers = {"User-Agent": f"{USER}-campus", "Accept": "application/vnd.github+json"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        hdrs = {k.lower(): v for k, v in resp.headers.items()}
        return json.loads(resp.read().decode("utf-8")), hdrs


def commit_count(repo_name: str) -> int:
    try:
        data, hdrs = api_request(f"https://api.github.com/repos/{USER}/{repo_name}/commits?per_page=1")
        m = re.search(r'page=(\d+)>;\s*rel="last"', hdrs.get("link", ""))
        return int(m.group(1)) if m else (len(data) if isinstance(data, list) else 1)
    except Exception:
        return 1


def collect_campus() -> dict:
    now_utc = datetime.now(timezone.utc)
    local_now = now_utc.astimezone(timezone(timedelta(hours=TZ_OFFSET)))
    user, _ = api_request(f"https://api.github.com/users/{USER}")
    repos_raw, _ = api_request(
        f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner&sort=pushed"
    )
    own = [
        r for r in repos_raw
        if not r.get("fork") and not r.get("archived") and r.get("name", "").lower() != USER.lower()
    ]
    own.sort(key=lambda r: r.get("pushed_at", ""), reverse=True)

    buildings = []
    for r in own[: len(LOTS)]:
        lang = r.get("language") or "Other"
        buildings.append(
            {
                "name": r["name"],
                "url": r.get("html_url", f"https://github.com/{USER}/{r['name']}"),
                "lang": lang,
                "accent": LANG_ACCENTS.get(lang, "#8b98a8"),
                "size_kb": max(1, int(r.get("size", 1))),
                "commits": commit_count(r["name"]),
                "stars": int(r.get("stargazers_count", 0)),
            }
        )
    buildings.sort(key=lambda b: (b["commits"] * 3 + math.log1p(b["size_kb"]) * 4), reverse=True)
    return {
        "login": user.get("login", USER),
        "total_repos": int(user.get("public_repos", len(own))),
        "updated": local_now.strftime("%d %b %H:%M IST"),
        "buildings": buildings,
    }


def iso(x: float, y: float, z: float = 0.0) -> tuple[float, float]:
    return (OX + (x - y) * TILE_W, OY + (x + y) * TILE_H - z * Z_SCALE)


def pts_str(points: list[tuple[float, float]]) -> str:
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in points)


def poly(points: list[tuple[float, float]], fill: str, stroke: str = "none", sw: float = 0.7, opacity: float = 1.0) -> str:
    op = f' opacity="{opacity:.2f}"' if opacity < 0.99 else ""
    st = f' stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round"' if stroke != "none" else ""
    return f'<polygon points="{pts_str(points)}" fill="{fill}"{st}{op}/>'


def box(x: float, y: float, z0: float, w: float, d: float, h: float, roof: str, left: str, right: str, stroke: str) -> str:
    z1 = z0 + h
    return (
        poly([iso(x, y + d, z0), iso(x + w, y + d, z0), iso(x + w, y + d, z1), iso(x, y + d, z1)], left, stroke, 0.65)
        + poly([iso(x + w, y, z0), iso(x + w, y + d, z0), iso(x + w, y + d, z1), iso(x + w, y, z1)], right, stroke, 0.65)
        + poly([iso(x, y, z1), iso(x + w, y, z1), iso(x + w, y + d, z1), iso(x, y + d, z1)], roof, stroke, 0.65)
    )


def windows(p: dict[str, str], x: float, y: float, z_base: float, w: float, d: float, h: float, seed: int, glass: bool = False) -> str:
    out = []
    floors = max(1, int(h / 0.85))
    cols_l = max(1, int(w * (2.3 if glass else 1.85)))
    cols_r = max(1, int(d * (2.3 if glass else 1.85)))
    for fl in range(floors):
        z0 = z_base + 0.34 + fl * 0.78
        z1 = z0 + (0.52 if glass else 0.40)
        if z1 >= z_base + h - 0.16:
            break
        for c in range(cols_l):
            wx0 = x + 0.16 + c * ((w - 0.32) / max(1, cols_l))
            wx1 = wx0 + min(0.28 if glass else 0.22, (w - 0.32) / max(1, cols_l) * (0.76 if glass else 0.6))
            lit = glass or (((seed * 13 + fl * 7 + c * 5) % 5) != 0)
            wc = (p["win_cool"] if glass else (p["win_warm"] if (fl + c + seed) % 3 != 0 else p["win_cool"])) if lit else p["win_off"]
            out.append(poly([iso(wx0, y + d, z0), iso(wx1, y + d, z0), iso(wx1, y + d, z1), iso(wx0, y + d, z1)], wc, opacity=0.78 if glass else (0.9 if lit else 0.68)))
        for c in range(cols_r):
            wy0 = y + 0.16 + c * ((d - 0.32) / max(1, cols_r))
            wy1 = wy0 + min(0.28 if glass else 0.22, (d - 0.32) / max(1, cols_r) * (0.76 if glass else 0.6))
            lit = glass or (((seed * 17 + fl * 11 + c * 3) % 4) != 0)
            wc = (p["win_cool"] if glass else (p["win_warm"] if (fl + c + seed) % 4 != 0 else p["win_cool"])) if lit else p["win_off"]
            out.append(poly([iso(x + w, wy0, z0), iso(x + w, wy1, z0), iso(x + w, wy1, z1), iso(x + w, wy0, z1)], wc, opacity=0.68 if glass else (0.82 if lit else 0.68)))
    return "".join(out)


def palette(dark: bool) -> dict[str, str]:
    if dark:
        return {
            "bg0": "#151d26", "bg1": "#0a0d12",
            "slab_top": "#1c2b22", "slab_grid": "#23362a", "slab_l": "#1c2228", "slab_r": "#13181d",
            "shadow": "#06090c", "sidewalk": "#343b42", "road": "#1d2228", "lane": "#596370", "cross": "#7b8794",
            "quad": "#2a3138", "quad_b": "#3a434d", "pond_rim": "#434c56", "pond": "#1d4e68", "pond_b": "#2d6d8c",
            "b_stroke": "#101419", "win_warm": "#f6c978", "win_cool": "#8ecae6", "win_off": "#131820",
            "tree_a": "#2b593c", "tree_b": "#3a754f", "trunk": "#5c4636",
            "lamp_pool": "#f6c978", "lamp_op": "0.14", "lamp_bulb": "#ffe099",
            "cloud": "#9ab3cc", "cloud_op": "0.11",
            "title": "#eef2f6", "sub": "#7f8c9b", "tag_bg": "#0d1117", "tag_fg": "#eef2f6",
        }
    return {
        "bg0": "#eaf2fa", "bg1": "#d6e4f2",
        "slab_top": "#7ab07d", "slab_grid": "#6da370", "slab_l": "#b5afa4", "slab_r": "#948e84",
        "shadow": "#6f7f8c", "sidewalk": "#cfd5dc", "road": "#4f5761", "lane": "#c9d1d9", "cross": "#e6ebf0",
        "quad": "#d8dde3", "quad_b": "#bcc4cd", "pond_rim": "#b8c1cb", "pond": "#4e9ec4", "pond_b": "#3b84a8",
        "b_stroke": "#8a95a5", "win_warm": "#5d7b99", "win_cool": "#7fa5c7", "win_off": "#93a3b5",
        "tree_a": "#3f7d4c", "tree_b": "#549b62", "trunk": "#6e533e",
        "lamp_pool": "#ffffff", "lamp_op": "0.0", "lamp_bulb": "#f5f7fa",
        "cloud": "#ffffff", "cloud_op": "0.72",
        "title": "#18202a", "sub": "#526071", "tag_bg": "#ffffff", "tag_fg": "#18202a",
    }


def draw_slab(p: dict[str, str], n: int = 15) -> str:
    top = [iso(0, 0, 0), iso(n, 0, 0), iso(n, n, 0), iso(0, n, 0)]
    left = [iso(0, n, 0), iso(n, n, 0), iso(n, n, -1.6), iso(0, n, -1.6)]
    right = [iso(n, 0, 0), iso(n, n, 0), iso(n, n, -1.6), iso(n, 0, -1.6)]
    out = [
        poly([iso(0.25, 0.25, -2.1), iso(n + 0.25, 0.25, -2.1), iso(n + 0.25, n + 0.25, -2.1), iso(0.25, n + 0.25, -2.1)], p["shadow"], opacity=0.45),
        poly(left, p["slab_l"], p["slab_r"], 0.7),
        poly(right, p["slab_r"], p["slab_r"], 0.7),
        poly(top, p["slab_top"], p["slab_grid"], 1.0),
    ]
    for i in range(1, n):
        a, b = iso(i, 0, 0), iso(i, n, 0)
        c, d = iso(0, i, 0), iso(n, i, 0)
        out.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="{p["slab_grid"]}" stroke-width="0.6" opacity="0.55"/>')
        out.append(f'<line x1="{c[0]:.1f}" y1="{c[1]:.1f}" x2="{d[0]:.1f}" y2="{d[1]:.1f}" stroke="{p["slab_grid"]}" stroke-width="0.6" opacity="0.55"/>')
    return "\n".join(out)


def draw_roads_and_quad(p: dict[str, str], n: int = 15) -> str:
    out = [
        poly([iso(5.95, 0, 0.03), iso(8.05, 0, 0.03), iso(8.05, n, 0.03), iso(5.95, n, 0.03)], p["sidewalk"]),
        poly([iso(0, 5.95, 0.03), iso(n, 5.95, 0.03), iso(n, 8.05, 0.03), iso(0, 8.05, 0.03)], p["sidewalk"]),
        poly([iso(6.3, 0, 0.04), iso(7.7, 0, 0.04), iso(7.7, n, 0.04), iso(6.3, n, 0.04)], p["road"]),
        poly([iso(0, 6.3, 0.04), iso(n, 6.3, 0.04), iso(n, 7.7, 0.04), iso(0, 7.7, 0.04)], p["road"]),
    ]
    for t in [0.4, 1.4, 2.4, 3.4, 4.4, 5.2, 8.6, 9.6, 10.6, 11.6, 12.6, 13.6, 14.4]:
        a, b = iso(7.0, t, 0.05), iso(7.0, min(n - 0.2, t + 0.55), 0.05)
        c, d = iso(t, 7.0, 0.05), iso(min(n - 0.2, t + 0.55), 7.0, 0.05)
        out.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="{p["lane"]}" stroke-width="1.1"/>')
        out.append(f'<line x1="{c[0]:.1f}" y1="{c[1]:.1f}" x2="{d[0]:.1f}" y2="{d[1]:.1f}" stroke="{p["lane"]}" stroke-width="1.1"/>')

    for k in range(5):
        off = 6.45 + k * 0.26
        for x1, y1, x2, y2 in [(off, 5.98, off, 6.24), (off, 7.76, off, 8.02), (5.98, off, 6.24, off), (7.76, off, 8.02, off)]:
            a, b = iso(x1, y1, 0.05), iso(x2, y2, 0.05)
            out.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="{p["cross"]}" stroke-width="1.5"/>')

    out.append(poly([iso(1.3, 8.9, 0.03), iso(5.1, 8.9, 0.03), iso(5.1, 13.1, 0.03), iso(1.3, 13.1, 0.03)], p["quad"], p["quad_b"], 0.8))
    out.append(poly([iso(2.1, 9.7, 0.05), iso(4.3, 9.7, 0.05), iso(4.3, 12.1, 0.05), iso(2.1, 12.1, 0.05)], p["pond_rim"]))
    out.append(poly([iso(2.25, 9.85, 0.06), iso(4.15, 9.85, 0.06), iso(4.15, 11.95, 0.06), iso(2.25, 11.95, 0.06)], p["pond"], p["pond_b"], 0.8))
    for sx, sy, ex in [(2.6, 10.5, 3.5), (2.9, 11.2, 3.8)]:
        a, b = iso(sx, sy, 0.07), iso(ex, sy, 0.07)
        out.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="#bce6fa" stroke-width="1.1" opacity="0.45" class="shimmer"/>')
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
    idx: int,
) -> str:
    mats = MATERIALS_DARK if dark else MATERIALS_LIGHT
    roof, left, right = mats[idx % len(mats)]
    st = p["b_stroke"]
    seed = (idx + 1) * 19
    out = []

    # Ground cast shadow
    sh = min(h * 0.26, 2.2)
    out.append(poly([iso(x + w, y, 0.04), iso(x + w + sh, y + sh * 0.35, 0.04), iso(x + w + sh, y + d + sh * 0.35, 0.04), iso(x + w, y + d, 0.04)], p["shadow"], opacity=0.35))

    top_z = h

    if archetype == "setback_tower":
        # Two-tier stepped skyscraper + glowing beacon spire
        h1, h2 = h * 0.62, h * 0.38
        out.append(box(x, y, 0, w, d, h1, roof, left, right, st))
        out.append(windows(p, x, y, 0, w, d, h1, seed))
        sx, sy, sw, sd = x + w * 0.16, y + d * 0.16, w * 0.68, d * 0.68
        out.append(box(sx, sy, h1, sw, sd, h2, roof, left, right, st))
        out.append(windows(p, sx, sy, h1, sw, sd, h2, seed + 5))
        out.append(poly([iso(sx + 0.1, sy + 0.1, h + 0.03), iso(sx + sw - 0.1, sy + 0.1, h + 0.03), iso(sx + sw - 0.1, sy + sd - 0.1, h + 0.03), iso(sx + 0.1, sy + sd - 0.1, h + 0.03)], left, accent, 1.0))
        a0, a1 = iso(x + w * 0.5, y + d * 0.5, h), iso(x + w * 0.5, y + d * 0.5, h + 1.8)
        out.append(f'<line x1="{a0[0]:.1f}" y1="{a0[1]:.1f}" x2="{a1[0]:.1f}" y2="{a1[1]:.1f}" stroke="#9aa7b8" stroke-width="1.4"/>')
        out.append(f'<circle cx="{a1[0]:.1f}" cy="{a1[1]:.1f}" r="2.7" fill="{accent}" class="beacon"/>')
        top_z = h + 1.9

    elif archetype == "twin_towers":
        # Two linked slim towers with a 3D skybridge
        tw = w * 0.42
        gap = w - 2 * tw
        out.append(box(x, y, 0, tw, d, h, roof, left, right, st))
        out.append(windows(p, x, y, 0, tw, d, h, seed))
        # Skybridge
        bz = h * 0.58
        out.append(box(x + tw - 0.05, y + d * 0.25, bz, gap + 0.1, d * 0.5, 0.75, accent, p["win_cool"], p["win_warm"], st))
        out.append(box(x + tw + gap, y, 0, tw, d, h * 0.88, roof, left, right, st))
        out.append(windows(p, x + tw + gap, y, 0, tw, d, h * 0.88, seed + 7))
        a0, a1 = iso(x + tw * 0.5, y + d * 0.5, h), iso(x + tw * 0.5, y + d * 0.5, h + 1.1)
        out.append(f'<line x1="{a0[0]:.1f}" y1="{a0[1]:.1f}" x2="{a1[0]:.1f}" y2="{a1[1]:.1f}" stroke="#9aa7b8" stroke-width="1.2"/>')
        out.append(f'<circle cx="{a1[0]:.1f}" cy="{a1[1]:.1f}" r="2.3" fill="{accent}" class="beacon"/>')
        top_z = h + 1.2

    elif archetype == "green_terrace":
        # Stepped eco-library with rooftop garden trees
        h1, h2 = h * 0.56, h * 0.44
        out.append(box(x, y, 0, w, d, h1, p["tree_a"], left, right, st))
        out.append(windows(p, x, y, 0, w, d, h1, seed))
        out.append(box(x, y, h1, w * 0.62, d * 0.65, h2, roof, left, right, st))
        out.append(windows(p, x, y, h1, w * 0.62, d * 0.65, h2, seed + 3))
        # Rooftop garden bushes on lower terrace
        for tx, ty in [(x + w * 0.78, y + d * 0.76), (x + w * 0.80, y + d * 0.32), (x + w * 0.30, y + d * 0.82)]:
            pt = iso(tx, ty, h1 + 0.35)
            out.append(f'<circle cx="{pt[0]:.1f}" cy="{pt[1]:.1f}" r="5.2" fill="{p["tree_b"]}"/>')
            out.append(f'<circle cx="{pt[0]-1.5:.1f}" cy="{pt[1]-1.5:.1f}" r="3.4" fill="#54a86c"/>')
        top_z = h + 0.5

    elif archetype == "observatory":
        # Science hall topped with a 3D observatory dome + telescope slit
        out.append(box(x, y, 0, w, d, h * 0.78, roof, left, right, st))
        out.append(windows(p, x, y, 0, w, d, h * 0.78, seed))
        dc = iso(x + w * 0.5, y + d * 0.5, h * 0.78 + 0.45)
        dr = min(w, d) * 11.5
        out.append(f'<ellipse cx="{dc[0]:.1f}" cy="{dc[1]+dr*0.35:.1f}" rx="{dr:.1f}" ry="{dr*0.48:.1f}" fill="{right}" stroke="{st}" stroke-width="0.7"/>')
        out.append(f'<path d="M {dc[0]-dr:.1f} {dc[1]+dr*0.35:.1f} A {dr:.1f} {dr:.1f} 0 0 1 {dc[0]+dr:.1f} {dc[1]+dr*0.35:.1f} Z" fill="{roof}" stroke="{accent}" stroke-width="1.0"/>')
        out.append(f'<path d="M {dc[0]-2.5:.1f} {dc[1]-dr*0.58:.1f} L {dc[0]+4.5:.1f} {dc[1]+dr*0.35:.1f}" stroke="#121820" stroke-width="3.2" stroke-linecap="round"/>')
        top_z = h * 0.78 + 1.8

    elif archetype == "glass_atrium":
        # Modern glass curtain-wall building with cantilevered roof overhang
        out.append(box(x, y, 0, w, d, h, roof, left, right, st))
        out.append(windows(p, x, y, 0, w, d, h, seed, glass=True))
        # Cantilevered canopy slab
        ov = 0.16
        out.append(box(x - ov, y - ov, h, w + ov * 2, d + ov * 2, 0.24, roof, accent, right, st))
        top_z = h + 0.5

    elif archetype == "pitched_hall":
        # Classic university academic hall with 3D pitched gable roof
        wall_h = h * 0.72
        ridge_h = h * 0.72 + 1.25
        out.append(box(x, y, 0, w, d, wall_h, roof, left, right, st))
        out.append(windows(p, x, y, 0, w, d, wall_h, seed))
        # Gable roof sloping along Y
        ym = y + d * 0.5
        p_fl, p_fr = iso(x, y + d, wall_h), iso(x + w, y + d, wall_h)
        p_bl, p_br = iso(x, y, wall_h), iso(x + w, y, wall_h)
        r_l, r_r = iso(x, ym, ridge_h), iso(x + w, ym, ridge_h)
        out.append(poly([p_bl, p_br, r_r, r_l], accent, st, 0.7, opacity=0.85))
        out.append(poly([p_fl, p_fr, r_r, r_l], accent, st, 0.75))
        out.append(poly([p_fr, p_br, r_r], right, st, 0.7))
        top_z = ridge_h + 0.3

    elif archetype == "l_wing":
        # L-shaped two-wing building
        out.append(box(x, y, 0, w, d * 0.52, h, roof, left, right, st))
        out.append(windows(p, x, y, 0, w, d * 0.52, h, seed))
        out.append(box(x, y + d * 0.50, 0, w * 0.54, d * 0.50, h * 0.74, roof, left, right, st))
        out.append(windows(p, x, y + d * 0.50, 0, w * 0.54, d * 0.50, h * 0.74, seed + 9))
        top_z = h + 0.4

    elif archetype == "clock_tower":
        # Tall narrow campus clock tower with glowing clock face + pyramid spire
        ch = max(h, 4.6)
        cw, cd = min(w, 1.35), min(d, 1.35)
        cx, cy = x + (w - cw) * 0.5, y + (d - cd) * 0.5
        out.append(box(cx, cy, 0, cw, cd, ch, roof, left, right, st))
        out.append(windows(p, cx, cy, 0, cw, cd, ch * 0.65, seed))
        # Luminous clock face on left & right upper walls
        cf1 = iso(cx + cw * 0.5, cy + cd, ch - 0.65)
        cf2 = iso(cx + cw, cy + cd * 0.5, ch - 0.65)
        out.append(f'<circle cx="{cf1[0]:.1f}" cy="{cf1[1]:.1f}" r="5.5" fill="#f7e7c0" stroke="{accent}" stroke-width="1.2"/>')
        out.append(f'<circle cx="{cf2[0]:.1f}" cy="{cf2[1]:.1f}" r="5.0" fill="#e6d3a8" stroke="{accent}" stroke-width="1.1"/>')
        # Pyramid spire
        tip = iso(cx + cw * 0.5, cy + cd * 0.5, ch + 1.65)
        out.append(poly([iso(cx, cy + cd, ch), iso(cx + cw, cy + cd, ch), tip], accent, st, 0.7))
        out.append(poly([iso(cx + cw, cy, ch), iso(cx + cw, cy + cd, ch), tip], right, st, 0.7))
        top_z = ch + 1.8

    elif archetype == "sawtooth_studio":
        # Makerspace with 3D sawtooth skylight bays
        out.append(box(x, y, 0, w, d, h * 0.78, roof, left, right, st))
        out.append(windows(p, x, y, 0, w, d, h * 0.78, seed))
        bays = 3
        bw = w / bays
        base_z = h * 0.78
        for i in range(bays):
            bx0, bx1 = x + i * bw, x + (i + 1) * bw
            out.append(poly([iso(bx0, y + d, base_z), iso(bx1, y + d, base_z), iso(bx0, y + d, base_z + 0.68)], left, st, 0.6))
            out.append(poly([iso(bx0, y, base_z + 0.68), iso(bx0, y + d, base_z + 0.68), iso(bx1, y + d, base_z), iso(bx1, y, base_z)], p["win_cool"], st, 0.6, opacity=0.75))
        top_z = base_z + 0.9

    elif archetype == "radome_hub":
        # Comms / cybersecurity lab with rooftop satellite dish & mast
        out.append(box(x, y, 0, w, d, h, roof, left, right, st))
        out.append(windows(p, x, y, 0, w, d, h, seed))
        dc = iso(x + w * 0.5, y + d * 0.5, h + 0.65)
        db = iso(x + w * 0.5, y + d * 0.5, h)
        out.append(f'<line x1="{db[0]:.1f}" y1="{db[1]:.1f}" x2="{dc[0]:.1f}" y2="{dc[1]:.1f}" stroke="#8d99a8" stroke-width="2"/>')
        out.append(f'<ellipse cx="{dc[0]:.1f}" cy="{dc[1]:.1f}" rx="9" ry="5.5" transform="rotate(-24 {dc[0]:.1f} {dc[1]:.1f})" fill="#dbe6f2" stroke="{accent}" stroke-width="1.1"/>')
        out.append(f'<circle cx="{dc[0]+2:.1f}" cy="{dc[1]-3:.1f}" r="1.8" fill="{accent}" class="beacon"/>')
        top_z = h + 1.2

    elif archetype == "solar_lab":
        # Research lab with angled solar panels
        out.append(box(x, y, 0, w, d, h, roof, left, right, st))
        out.append(windows(p, x, y, 0, w, d, h, seed))
        for s in range(2):
            sx = x + 0.25 + s * (w * 0.4)
            out.append(poly([iso(sx, y + 0.3, h + 0.08), iso(sx + w * 0.3, y + 0.3, h + 0.08), iso(sx + w * 0.3, y + d - 0.3, h + 0.36), iso(sx, y + d - 0.3, h + 0.36)], "#245478", "#6cb8f5", 0.7))
        top_z = h + 0.6

    else:
        # courtyard_dorm — warm low-rise dorm with recessed roof courtyard
        out.append(box(x, y, 0, w, d, h, roof, left, right, st))
        out.append(windows(p, x, y, 0, w, d, h, seed))
        m = 0.32
        if w > 1.2 and d > 1.2:
            out.append(poly([iso(x + m, y + m, h + 0.03), iso(x + w - m, y + m, h + 0.03), iso(x + w - m, y + d - m, h + 0.03), iso(x + m, y + d - m, h + 0.03)], p["tree_a"], accent, 0.85))
        top_z = h + 0.4

    if label:
        top_pt = iso(x + w * 0.5, y + d * 0.5, top_z + 0.45)
        short = html.escape(label[:18])
        tw = max(46, len(short) * 6.5 + 16)
        out.append(
            f'<rect x="{top_pt[0] - tw/2:.1f}" y="{top_pt[1] - 18:.1f}" width="{tw:.1f}" height="17" rx="4" fill="{p["tag_bg"]}" fill-opacity="0.88" stroke="{accent}" stroke-width="0.9"/>'
            f'<text x="{top_pt[0]:.1f}" y="{top_pt[1] - 6.5:.1f}" text-anchor="middle" class="tag">{short}</text>'
        )
    return "\n".join(out)


def draw_tree(p: dict[str, str], x: float, y: float, sc: float = 1.0) -> str:
    tb, tt = iso(x, y, 0), iso(x, y, 0.55 * sc)
    c1, c2 = iso(x, y, 0.95 * sc), iso(x, y, 1.35 * sc)
    sh = iso(x + 0.25, y + 0.12, 0.03)
    r1, r2 = 7.4 * sc, 5.4 * sc
    return (
        f'<ellipse cx="{sh[0]:.1f}" cy="{sh[1]:.1f}" rx="{r1:.1f}" ry="{r1*0.48:.1f}" fill="{p["shadow"]}" opacity="0.35"/>'
        f'<line x1="{tb[0]:.1f}" y1="{tb[1]:.1f}" x2="{tt[0]:.1f}" y2="{tt[1]:.1f}" stroke="{p["trunk"]}" stroke-width="2.2"/>'
        f'<circle cx="{c1[0]:.1f}" cy="{c1[1]:.1f}" r="{r1:.1f}" fill="{p["tree_a"]}"/>'
        f'<circle cx="{c2[0]-1.5:.1f}" cy="{c2[1]:.1f}" r="{r2:.1f}" fill="{p["tree_b"]}"/>'
    )


def draw_lamp(p: dict[str, str], x: float, y: float) -> str:
    b, t = iso(x, y, 0.04), iso(x, y, 1.05)
    pool = f'<ellipse cx="{b[0]:.1f}" cy="{b[1]:.1f}" rx="12" ry="6" fill="{p["lamp_pool"]}" opacity="{p["lamp_op"]}"/>' if p["lamp_op"] != "0.0" else ""
    return f'{pool}<line x1="{b[0]:.1f}" y1="{b[1]:.1f}" x2="{t[0]:.1f}" y2="{t[1]:.1f}" stroke="#6c7785" stroke-width="1.2"/><circle cx="{t[0]:.1f}" cy="{t[1]:.1f}" r="2.2" fill="{p["lamp_bulb"]}"/>'


def draw_walker(name: str, x1: float, y1: float, x2: float, y2: float, color: str, dur: float, delay: float) -> tuple[str, str]:
    p1, p2 = iso(x1, y1, 0.06), iso(x2, y2, 0.06)
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    css = f"@keyframes {name}{{0%,100%{{transform:translate(0,0)}}50%{{transform:translate({dx:.1f}px,{dy:.1f}px)}}}}"
    svg = (
        f'<g style="animation:{name} {dur:.1f}s linear {delay:.1f}s infinite" class="mover">'
        f'<ellipse cx="{p1[0]:.1f}" cy="{p1[1]+1:.1f}" rx="2.8" ry="1.4" fill="#000" opacity="0.38"/>'
        f'<line x1="{p1[0]:.1f}" y1="{p1[1]:.1f}" x2="{p1[0]:.1f}" y2="{p1[1]-5.5:.1f}" stroke="{color}" stroke-width="2.4" stroke-linecap="round"/>'
        f'<circle cx="{p1[0]:.1f}" cy="{p1[1]-7.2:.1f}" r="1.9" fill="#f3d5b5"/>'
        f"</g>"
    )
    return css, svg


def draw_car(name: str, x1: float, y1: float, x2: float, y2: float, body: str, dur: float, delay: float, dark: bool) -> tuple[str, str]:
    p1, p2 = iso(x1, y1, 0.08), iso(x2, y2, 0.08)
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    angle = math.degrees(math.atan2(dy, dx))
    css = f"@keyframes {name}{{0%{{transform:translate(0,0);opacity:0}}7%{{opacity:1}}93%{{opacity:1}}100%{{transform:translate({dx:.1f}px,{dy:.1f}px);opacity:0}}}}"
    beam = '<polygon points="7,-2 24,-7 24,5 7,2" fill="#fff2b2" opacity="0.18"/>' if dark else ""
    svg = (
        f'<g style="animation:{name} {dur:.1f}s linear {delay:.1f}s infinite" class="mover">'
        f'<g transform="translate({p1[0]:.1f},{p1[1]:.1f}) rotate({angle:.1f})">'
        f"{beam}"
        f'<ellipse cx="0" cy="2" rx="8" ry="4" fill="#000" opacity="0.38"/>'
        f'<rect x="-7" y="-3.5" width="14" height="6" rx="2.5" fill="{body}"/>'
        f'<rect x="-3.5" y="-5" width="7" height="3.2" rx="1.4" fill="#dbe6f2" opacity="0.85"/>'
        f'<circle cx="6.5" cy="-1.2" r="1.3" fill="#fff2b2"/>'
        f'<circle cx="-6.8" cy="-1.2" r="1.1" fill="#e05a3a"/>'
        f"</g></g>"
    )
    return css, svg


def draw_clouds(p: dict[str, str]) -> tuple[str, str]:
    specs = [
        ("cl1", 70, 74, 1.05, 40.0, 0.0),
        ("cl2", 330, 48, 0.85, 50.0, -17.0),
        ("cl3", 590, 86, 1.15, 44.0, -28.0),
    ]
    css_list, svgs = [], []
    for cname, x, y, sc, dur, delay in specs:
        css_list.append(
            f"@keyframes {cname}{{0%{{transform:translateX(-110px);opacity:0}}"
            f"12%{{opacity:1}}88%{{opacity:1}}100%{{transform:translateX(260px);opacity:0}}}}"
        )
        svgs.append(
            f'<g style="animation:{cname} {dur:.1f}s linear {delay:.1f}s infinite" class="mover">'
            f'<g transform="translate({x},{y}) scale({sc:.2f})" opacity="{p["cloud_op"]}">'
            f'<ellipse cx="32" cy="18" rx="34" ry="11" fill="{p["cloud"]}"/>'
            f'<ellipse cx="56" cy="14" rx="24" ry="12" fill="{p["cloud"]}"/>'
            f'<ellipse cx="18" cy="14" rx="18" ry="9" fill="{p["cloud"]}"/>'
            f"</g></g>"
        )
    return "".join(css_list), "".join(svgs)


def render_campus_svg(data: dict, dark: bool) -> str:
    p = palette(dark)
    items: list[tuple[float, str]] = []

    b_list = data["buildings"]
    max_commits = max((b["commits"] for b in b_list), default=1)
    max_size = max((b["size_kb"] for b in b_list), default=1)

    for idx, b in enumerate(b_list[: len(LOTS)]):
        lx, ly, max_w, max_d, archetype = LOTS[idx]
        size_ratio = math.log1p(b["size_kb"]) / max(1.0, math.log1p(max_size))
        comm_ratio = math.log1p(b["commits"]) / max(1.0, math.log1p(max_commits))

        w = round(1.25 + (max_w - 1.25) * (0.35 + 0.65 * size_ratio), 2)
        d = round(1.25 + (max_d - 1.25) * (0.35 + 0.65 * size_ratio), 2)
        h = round(1.9 + 5.3 * (0.22 + 0.78 * comm_ratio), 2)

        bx = lx + (max_w - w) * 0.5
        by = ly + (max_d - d) * 0.5
        label = b["name"] if idx < 6 else ""
        depth = (bx + w * 0.5) + (by + d * 0.5)
        items.append((depth, draw_unique_building(p, dark, bx, by, w, d, h, archetype, label, b["accent"], idx)))

    trees = [
        (0.5, 6.0, 0.9), (0.6, 8.4, 1.0), (0.6, 10.6, 1.1), (0.7, 13.6, 0.95),
        (2.4, 13.8, 1.05), (4.6, 13.8, 0.95), (5.5, 9.2, 0.85), (5.5, 12.2, 0.9),
        (1.6, 9.2, 0.8), (4.7, 9.3, 0.85), (1.6, 12.6, 0.85), (4.7, 12.6, 0.85),
        (5.6, 2.5, 0.85), (5.6, 4.9, 0.8), (8.3, 0.6, 0.9), (14.2, 2.6, 0.95),
        (14.3, 5.4, 0.9), (14.2, 8.4, 1.0), (14.2, 11.2, 0.95), (14.1, 13.8, 1.05),
        (8.3, 14.1, 0.9), (11.0, 14.1, 0.95),
    ]
    for tx, ty, sc in trees:
        items.append((tx + ty, draw_tree(p, tx, ty, sc)))

    lamps = [
        (6.05, 1.8), (6.05, 4.5), (6.05, 9.5), (6.05, 12.8),
        (7.95, 2.8), (7.95, 5.4), (7.95, 10.8),
        (2.2, 6.05), (4.8, 6.05), (9.8, 6.05), (12.8, 6.05),
        (3.2, 7.95), (10.8, 7.95),
    ]
    for lx, ly in lamps:
        items.append((lx + ly, draw_lamp(p, lx, ly)))

    items.sort(key=lambda it: it[0])

    anim_css, movers = [], []
    for spec in [
        ("w1", 6.1, 1.2, 6.1, 5.6, "#e06c4e", 14.0, 0.0),
        ("w2", 7.9, 8.4, 7.9, 13.8, "#5c9ce6", 16.0, -4.0),
        ("w3", 1.2, 6.1, 5.6, 6.1, "#4eb882", 13.0, -2.0),
        ("w4", 8.4, 7.9, 13.8, 7.9, "#e6a94e", 15.0, -7.0),
        ("w5", 1.6, 9.3, 4.8, 9.3, "#d4a359", 11.0, -3.0),
        ("w6", 4.8, 9.4, 4.8, 12.6, "#7cc6e8", 12.0, -5.0),
        ("w7", 1.7, 12.6, 4.7, 12.6, "#e06c4e", 10.5, -1.5),
        ("w8", 6.1, 8.5, 6.1, 13.6, "#a8c7fa", 14.5, -8.0),
    ]:
        c, s = draw_walker(*spec)
        anim_css.append(c)
        movers.append(s)

    for spec in [
        ("c1", 6.65, 0.3, 6.65, 14.7, "#c95b42", 8.8, 0.0, dark),
        ("c2", 7.35, 14.7, 7.35, 0.3, "#4f86b8", 10.2, -4.5, dark),
        ("c3", 0.3, 7.35, 14.7, 7.35, "#d4a359", 11.0, -2.0, dark),
        ("c4", 14.7, 6.65, 0.3, 6.65, "#4ca67b", 9.6, -6.0, dark),
        ("c5", 6.65, 0.3, 6.65, 14.7, "#e2e8f0", 8.8, -4.4, dark),
        ("c6", 0.3, 7.35, 14.7, 7.35, "#e06c4e", 11.0, -7.5, dark),
    ]:
        c, s = draw_car(*spec)
        anim_css.append(c)
        movers.append(s)

    cloud_css, cloud_svg = draw_clouds(p)
    anim_css.append(cloud_css)

    seen_langs = []
    for b in b_list:
        if b["lang"] not in seen_langs:
            seen_langs.append(b["lang"])
    legend_items = []
    lx = 28
    for lang in seen_langs[:5]:
        col = LANG_ACCENTS.get(lang, "#8b98a8")
        legend_items.append(
            f'<rect x="{lx}" y="530" width="8" height="8" rx="1.5" fill="{col}"/>'
            f'<text x="{lx + 13}" y="537" class="sub">{html.escape(lang)}</text>'
        )
        lx += 28 + len(lang) * 7

    login = html.escape(data["login"])
    subtitle = html.escape(
        f"{data['total_repos']} repos  |  footprint = codebase size  |  height = commits"
    )
    updated = html.escape(data["updated"])

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 564" width="920" height="564" role="img" aria-label="Living 3D GitHub Campus for {login}">
  <defs>
    <radialGradient id="bgGlow" cx="50%" cy="46%" r="60%">
      <stop offset="0%" stop-color="{p['bg0']}"/>
      <stop offset="100%" stop-color="{p['bg1']}"/>
    </radialGradient>
  </defs>
  <style><![CDATA[
    .title {{ font: 600 15px 'Segoe UI', -apple-system, Helvetica, Arial, sans-serif; fill: {p['title']}; }}
    .sub {{ font: 400 11px 'Cascadia Code', ui-monospace, Consolas, monospace; fill: {p['sub']}; }}
    .tag {{ font: 600 9.5px 'Cascadia Code', ui-monospace, Consolas, monospace; fill: {p['tag_fg']}; }}
    @keyframes beacon {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.25; }} }}
    @keyframes shimmer {{ 0%, 100% {{ opacity: 0.55; }} 50% {{ opacity: 0.15; }} }}
    .beacon {{ animation: beacon 2.4s ease-in-out infinite; }}
    .shimmer {{ animation: shimmer 3.6s ease-in-out infinite; }}
    {''.join(anim_css)}
    @media (prefers-reduced-motion: reduce) {{
      .mover, .beacon, .shimmer {{ animation: none !important; }}
    }}
  ]]></style>

  <rect width="920" height="564" rx="16" fill="url(#bgGlow)"/>

  <!-- 3D Campus Ground Slab & Roads -->
  {draw_slab(p, 15)}
  {draw_roads_and_quad(p, 15)}

  <!-- Animated People & Cars -->
  {''.join(movers)}

  <!-- Depth-Sorted Unique 3D Buildings, Trees & Streetlights -->
  {''.join(frag for _, frag in items)}

  <!-- Drifting Clouds -->
  {cloud_svg}

  <!-- Clean Architectural Header & Legend -->
  <text x="28" y="34" class="title">{login}</text>
  <text x="28" y="52" class="sub">{subtitle}</text>
  <text x="892" y="34" text-anchor="end" class="sub">{updated}</text>
  {''.join(legend_items)}
</svg>
"""


def update_readme(data: dict) -> None:
    if not README.exists():
        return
    links = " &nbsp;&nbsp; ".join(
        f'<a href="{html.escape(b["url"])}">{html.escape(b["name"])}</a>'
        for b in data["buildings"][:6]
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
    data = collect_campus()
    (ASSETS / "campus-dark.svg").write_text(render_campus_svg(data, dark=True), encoding="utf-8")
    (ASSETS / "campus-light.svg").write_text(render_campus_svg(data, dark=False), encoding="utf-8")
    update_readme(data)
    print(f"Generated unique 3D campus for {data['login']}: {len(data['buildings'])} buildings ({data['total_repos']} total repos)")


if __name__ == "__main__":
    main()
