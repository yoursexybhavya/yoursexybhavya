#!/usr/bin/env python3
"""Generates the Doomsday Multiverse Tree & 3D Dotted Donut Data-Collector SVG card.

Python 3 standard library only. Reads a curated repository subset config,
fetches metadata ONLY for those selected repositories (or uses --fixture /
--offline cache), and emits a GitHub-compatible declarative SVG.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import html
import json
import math
import os
import subprocess
import textwrap
import unicodedata
import urllib.error
import urllib.request
from typing import Any

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_CONFIG = os.path.join(REPO_ROOT, ".github", "multiverse-repos.json")
DEFAULT_OUTPUT = os.path.join(REPO_ROOT, "assets", "multiverse-collector.svg")
DEFAULT_CACHE = os.path.join(REPO_ROOT, ".github", "multiverse-cache.json")

PALETTE = {
    "void": "#050606",
    "void_mid": "#0a150c",
    "void_card": "#0c180f",
    "forest": "#152416",
    "emerald": "#1D761C",
    "emerald_mid": "#22c55e",
    "neon": "#4ADE80",
    "mint": "#86efac",
    "bone": "#DBD8CC",
    "title": "#f0fdf4",
    "muted": "#9ca3af",
    "gold": "#B07D37",
    "gold_mid": "#d4a259",
    "gold_bright": "#fbbf24",
    "armor": "#585855",
}

STRAND_COLORS = {
    1: {"glow": "#4ADE80", "mid": "#22c55e", "core": "#86efac", "label": "STRAND 01"},
    2: {"glow": "#22c55e", "mid": "#B07D37", "core": "#fbbf24", "label": "STRAND 02"},
    3: {"glow": "#1D761C", "mid": "#4ADE80", "core": "#DBD8CC", "label": "STRAND 03"},
}

DONUT_CX = 600.0
DONUT_CY = 490.0
DONUT_R = 215.0
DONUT_r = 72.0
DONUT_TILT = math.radians(30.0)

LEFT_JUNCTIONS = {
    1: (385.0, 430.0),
    2: (355.0, 488.0),
    3: (405.0, 550.0),
}
RIGHT_JUNCTIONS = {
    1: (815.0, 430.0),
    2: (845.0, 488.0),
    3: (795.0, 550.0),
}
SLOT_YS = [110, 292, 474]


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def char_mono_width(ch: str) -> float:
    """Conservative display-width weight for monospace rendering (1.0 = ASCII cell)."""
    if ch in ("\u200d", "\ufe0e", "\ufe0f") or unicodedata.combining(ch):
        return 0.0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2.0
    if ord(ch) >= 0x2600 and unicodedata.category(ch) == "So":
        return 2.0
    return 1.0


def char_sans_width(ch: str) -> float:
    """Conservative display-width weight for proportional sans-serif rendering."""
    if ch in ("\u200d", "\ufe0e", "\ufe0f") or unicodedata.combining(ch):
        return 0.0
    if unicodedata.east_asian_width(ch) in ("W", "F") or (ord(ch) >= 0x2600 and unicodedata.category(ch) == "So"):
        return 2.2
    if ch in ("W", "M", "@", "%"):
        return 1.65
    if ch in ("w", "m"):
        return 1.35
    if "A" <= ch <= "Z":
        return 1.25
    return 1.0


def mono_display_width(text: str) -> float:
    return sum(char_mono_width(ch) for ch in text)


def sans_display_width(text: str) -> float:
    return sum(char_sans_width(ch) for ch in text)


def clamp_weighted(text: str, max_units: float, ellipsis: str = "...", proportional: bool = False) -> str:
    """Truncates text cleanly to a weighted display-width budget without splitting base chars."""
    w_fn = sans_display_width if proportional else mono_display_width
    if w_fn(text) <= max_units:
        return text
    ell_w = w_fn(ellipsis)
    target = max(0.0, max_units - ell_w)
    out: list[str] = []
    acc = 0.0
    for ch in text:
        cw = char_sans_width(ch) if proportional else char_mono_width(ch)
        if cw == 0.0:
            if out:
                out.append(ch)
            continue
        if acc + cw > target:
            break
        out.append(ch)
        acc += cw
    return "".join(out).rstrip() + ellipsis


def format_compact_count(n: int) -> str:
    if n >= 999_950:
        return f"{n / 1_000_000:.1f}M"
    if n >= 10_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def clamp_tag(raw: str | None) -> str:
    val = (raw or "").strip().upper()
    if not val:
        return "NODE"
    return clamp_weighted(val, 10.0, ellipsis="..")


def clamp_title(raw: str) -> str:
    return clamp_weighted(raw.strip(), 18.0, ellipsis="...")


def clamp_lang(raw: str | None) -> str:
    val = (raw or "").strip()
    if not val:
        return "CODE"
    return clamp_weighted(val, 10.0, ellipsis="..")


def wrap_summary(raw: str | None) -> list[str]:
    """Wraps summary into max 2 lines within 36.0 proportional display-width units."""
    text = " ".join((raw or "").split()).strip()
    if not text:
        text = "Active repository node"

    max_w = 36.0
    if sans_display_width(text) <= max_w:
        return [text]

    words = text.split(" ")
    lines: list[str] = []
    current = ""
    idx = 0

    while idx < len(words):
        word = words[idx]
        candidate = word if not current else f"{current} {word}"
        if sans_display_width(candidate) <= max_w:
            current = candidate
            idx += 1
        elif not current:
            # Single token wider than line budget
            if len(lines) == 0 and idx + 1 < len(words):
                lines.append(clamp_weighted(word, max_w, ellipsis="", proportional=True))
                idx += 1
                current = ""
            else:
                lines.append(clamp_weighted(word, max_w, ellipsis="...", proportional=True))
                return lines[:2]
        else:
            lines.append(current)
            current = ""
            if len(lines) == 1:
                rest = " ".join(words[idx:])
                lines.append(clamp_weighted(rest, max_w, ellipsis="...", proportional=True))
                return lines[:2]

    if current and len(lines) < 2:
        lines.append(current)
    return lines[:2] if lines else ["Active repository node"]


def parse_ym(date_str: str | None) -> str:
    if isinstance(date_str, str) and len(date_str) >= 7 and date_str[4] == "-":
        return date_str[:7]
    return "----"


def parse_ymd(date_str: str | None) -> str:
    if isinstance(date_str, str) and len(date_str) >= 10 and date_str[4] == "-" and date_str[7] == "-":
        return date_str[:10]
    return ""


def safe_int(value: Any) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, (int, float)):
        return max(0, int(value))
    try:
        return max(0, int(str(value).strip()))
    except (TypeError, ValueError):
        return 0


def load_and_validate_config(config_path: str) -> dict[str, Any]:
    with open(config_path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    if not isinstance(raw, dict):
        raise ValueError("Configuration root must be a JSON object.")

    owner = raw.get("owner", "yoursexybhavya")
    if not isinstance(owner, str) or not owner.strip():
        raise ValueError("'owner' must be a non-empty string.")
    owner = owner.strip()

    title = raw.get("title", "MULTIVERSE TIMELINE COLLECTOR")
    if not isinstance(title, str) or not title.strip():
        title = "MULTIVERSE TIMELINE COLLECTOR"
    title = title.strip()

    repos_raw = raw.get("repositories")
    if not isinstance(repos_raw, list) or not (1 <= len(repos_raw) <= 6):
        raise ValueError("'repositories' must be a list containing 1 to 6 entries.")

    normalized: list[dict[str, Any]] = []
    seen_names: set[str] = set()

    for idx, entry in enumerate(repos_raw):
        if isinstance(entry, str):
            item: dict[str, Any] = {"name": entry}
        elif isinstance(entry, dict):
            item = dict(entry)
        else:
            raise ValueError(f"Repository entry at index {idx} must be a string or object.")

        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"Repository entry at index {idx} must have a non-empty 'name'.")
        name = name.strip()

        low = name.lower()
        if low in seen_names:
            raise ValueError(f"Duplicate repository name '{name}' in configuration.")
        seen_names.add(low)

        strand = item.get("strand")
        if strand is None:
            strand = (idx % 3) + 1
        elif isinstance(strand, bool) or not isinstance(strand, int) or strand not in (1, 2, 3):
            raise ValueError(
                f"Repository '{name}' has invalid strand {strand!r}; must be 1, 2, or 3."
            )

        tag = item.get("tag")
        if tag is not None and not isinstance(tag, str):
            raise ValueError(f"Repository '{name}' tag must be a string if provided.")

        summary = item.get("summary")
        if summary is not None and not isinstance(summary, str):
            raise ValueError(f"Repository '{name}' summary must be a string if provided.")

        language = item.get("language")
        if language is not None and not isinstance(language, str):
            raise ValueError(f"Repository '{name}' language must be a string if provided.")

        normalized.append(
            {
                "name": name,
                "strand": strand,
                "tag": tag.strip() if isinstance(tag, str) and tag.strip() else None,
                "summary": summary.strip() if isinstance(summary, str) and summary.strip() else None,
                "language": language.strip() if isinstance(language, str) and language.strip() else None,
            }
        )

    return {"owner": owner, "title": title, "repositories": normalized}


def fetch_github_repo(owner: str, repo_name: str) -> dict[str, Any] | None:
    """Fetches metadata strictly for one curated repo (never /users/{owner}/repos)."""
    url = f"https://api.github.com/repos/{owner}/{repo_name}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "yoursexybhavya-multiverse-collector/1.0",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token.strip()}"

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status == 200:
                payload = json.loads(resp.read().decode("utf-8"))
                if isinstance(payload, dict):
                    return payload
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError, OSError):
        pass

    try:
        proc = subprocess.run(
            ["gh", "api", f"repos/{owner}/{repo_name}"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            payload = json.loads(proc.stdout)
            if isinstance(payload, dict):
                return payload
    except (FileNotFoundError, subprocess.SubprocessError, json.JSONDecodeError, OSError):
        pass

    return None


def load_cache(cache_path: str) -> dict[str, Any]:
    if not cache_path or not os.path.exists(cache_path):
        return {}
    try:
        with open(cache_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_cache(cache_path: str, cache_data: dict[str, Any]) -> None:
    parent = os.path.dirname(os.path.abspath(cache_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(cache_path, "w", encoding="utf-8") as fh:
        json.dump(cache_data, fh, indent=2, sort_keys=True)
        fh.write("\n")


def normalize_repo_record(cfg_entry: dict[str, Any], meta: dict[str, Any] | None) -> dict[str, Any]:
    meta = meta or {}
    raw_lang = meta.get("language")
    if not isinstance(raw_lang, str) or not raw_lang.strip():
        raw_lang = cfg_entry.get("language")

    raw_desc = cfg_entry.get("summary") or meta.get("description")
    if not isinstance(raw_desc, str) or not raw_desc.strip():
        raw_desc = "Active repository node"

    pushed = meta.get("pushed_at") or meta.get("updated_at")
    ym = parse_ym(pushed)
    ymd = parse_ymd(pushed)

    stars = safe_int(meta.get("stargazers_count"))
    forks = safe_int(meta.get("forks_count"))

    tag_source = cfg_entry.get("tag") or raw_lang or "NODE"
    return {
        "name": cfg_entry["name"],
        "display_title": clamp_title(cfg_entry["name"]),
        "strand": cfg_entry["strand"],
        "tag": clamp_tag(tag_source),
        "summary_lines": wrap_summary(raw_desc),
        "raw_language": raw_lang.strip() if isinstance(raw_lang, str) and raw_lang.strip() else None,
        "display_language": clamp_lang(raw_lang),
        "stars": stars,
        "forks": forks,
        "updated_ym": ym,
        "pushed_ymd": ymd,
    }


def resolve_repositories(
    config: dict[str, Any],
    cache_path: str,
    fixture_path: str | None,
    offline: bool,
) -> tuple[list[dict[str, Any]], str]:
    owner = config["owner"]
    entries = config["repositories"]
    resolved: list[dict[str, Any]] = []

    if fixture_path:
        with open(fixture_path, "r", encoding="utf-8") as fh:
            fixture_data = json.load(fh)
        if not isinstance(fixture_data, dict):
            raise ValueError("Fixture file must contain a JSON object keyed by repository name.")

        dates: list[str] = []
        for entry in entries:
            name = entry["name"]
            record = fixture_data.get(name)
            if record is None:
                record = fixture_data.get(f"{owner}/{name}")
            if not isinstance(record, dict):
                raise ValueError(f"Configured repository '{name}' is missing from fixture '{fixture_path}'.")
            norm = normalize_repo_record(entry, record)
            if norm["pushed_ymd"]:
                dates.append(norm["pushed_ymd"])
            resolved.append(norm)

        meta_sync = fixture_data.get("_synced_at")
        if isinstance(meta_sync, str) and parse_ymd(meta_sync):
            synced_date = parse_ymd(meta_sync)
        elif dates:
            synced_date = max(dates)
        else:
            synced_date = "2026-01-01"
        return resolved, synced_date

    cache_data = load_cache(cache_path)
    cache_updated = False
    dates = []

    for entry in entries:
        name = entry["name"]
        cache_key = f"{owner}/{name}"
        meta: dict[str, Any] | None = None

        if not offline:
            live = fetch_github_repo(owner, name)
            if live is not None:
                meta = {
                    "name": live.get("name", name),
                    "description": live.get("description"),
                    "language": live.get("language"),
                    "stargazers_count": safe_int(live.get("stargazers_count")),
                    "forks_count": safe_int(live.get("forks_count")),
                    "pushed_at": live.get("pushed_at"),
                    "updated_at": live.get("updated_at"),
                    "html_url": live.get("html_url"),
                }
                cache_data[cache_key] = meta
                cache_updated = True

        if meta is None:
            cached_rec = cache_data.get(cache_key)
            if cached_rec is None:
                cached_rec = cache_data.get(name)
            if isinstance(cached_rec, dict):
                meta = cached_rec
            else:
                meta = {
                    "name": name,
                    "description": entry.get("summary") or "Active repository node",
                    "language": entry.get("language"),
                    "stargazers_count": 0,
                    "forks_count": 0,
                    "pushed_at": None,
                }

        norm = normalize_repo_record(entry, meta)
        if norm["pushed_ymd"]:
            dates.append(norm["pushed_ymd"])
        resolved.append(norm)

    if cache_updated and not offline and cache_path:
        cache_data["_meta"] = {
            "owner": owner,
            "synced_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        }
        save_cache(cache_path, cache_data)
        synced_date = cache_data["_meta"]["synced_at"]
    elif offline:
        meta_sync = (cache_data.get("_meta") or {}).get("synced_at") if isinstance(cache_data.get("_meta"), dict) else None
        if isinstance(meta_sync, str) and parse_ymd(meta_sync):
            synced_date = parse_ymd(meta_sync)
        elif dates:
            synced_date = max(dates)
        else:
            synced_date = "2026-01-01"
    else:
        synced_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    return resolved, synced_date


def build_donut_layers() -> tuple[str, str]:
    """Generates true 3D depth-sorted dotted torus points split into back and front halves."""
    u_steps = 68
    v_steps = 24
    cos_t = math.cos(DONUT_TILT)
    sin_t = math.sin(DONUT_TILT)

    lx, ly, lz = 0.14, -0.82, 0.55
    l_len = math.sqrt(lx * lx + ly * ly + lz * lz)
    lx, ly, lz = lx / l_len, ly / l_len, lz / l_len

    points: list[tuple[float, float, float, float, str, float]] = []

    for iu in range(u_steps):
        u = (2.0 * math.pi * iu) / u_steps
        cos_u = math.cos(u)
        sin_u = math.sin(u)

        for iv in range(v_steps):
            v = (2.0 * math.pi * iv) / v_steps
            cos_v = math.cos(v)
            sin_v = math.sin(v)

            ring_r = DONUT_R + DONUT_r * cos_v
            x0 = ring_r * cos_u
            z0 = ring_r * sin_u
            y0 = -DONUT_r * sin_v

            y_proj = y0 * cos_t + z0 * sin_t
            z_depth = -y0 * sin_t + z0 * cos_t

            persp = 940.0 / (940.0 - z_depth * 0.45)
            sx = DONUT_CX + x0 * persp
            sy = DONUT_CY + y_proj * persp

            nx0 = cos_v * cos_u
            nz0 = cos_v * sin_u
            ny0 = -sin_v
            nx = nx0
            ny = ny0 * cos_t + nz0 * sin_t
            nz = -ny0 * sin_t + nz0 * cos_t

            lum = max(0.0, min(1.0, nx * lx + ny * ly + nz * lz))
            inner_facing = cos_v < -0.32 and ny0 < 0.25
            ridge_hotspot = (iu % 11 == 0 and iv % 4 == 0) or (abs(cos_v) > 0.85 and iu % 7 == 0)

            if inner_facing and lum > 0.35:
                color = PALETTE["gold_bright"] if lum > 0.65 else PALETTE["gold"]
                opacity = 0.72 + 0.25 * lum
            elif inner_facing:
                color = PALETTE["bone"] if nz > 0 else PALETTE["gold"]
                opacity = 0.52 + 0.3 * lum
            elif lum > 0.72 or (ridge_hotspot and nz > 0.1):
                color = PALETTE["mint"] if lum > 0.86 else PALETTE["neon"]
                opacity = 0.78 + 0.2 * lum
            elif lum > 0.42:
                color = PALETTE["emerald_mid"] if nz > 0 else PALETTE["emerald"]
                opacity = 0.55 + 0.28 * lum
            elif lum > 0.20:
                color = PALETTE["emerald"]
                opacity = 0.36 + 0.25 * lum
            else:
                color = PALETTE["forest"]
                opacity = 0.28 + 0.18 * max(0.0, nz + 0.5)

            if nz < -0.25:
                opacity *= 0.45

            radius = (1.15 + 1.05 * lum + (0.35 if inner_facing else 0.0)) * persp
            points.append((z_depth, sx, sy, radius, color, min(0.96, opacity)))

    points.sort(key=lambda p: p[0])

    z_split = 12.0
    back_elems: list[str] = []
    front_elems: list[str] = []

    back_spikes: list[str] = []
    front_spikes: list[str] = []
    for k in range(36):
        ang = (2.0 * math.pi * k) / 36.0
        ca, sa = math.cos(ang), math.sin(ang)
        r_in = DONUT_R + DONUT_r * 0.96
        r_out = DONUT_R + DONUT_r + (18.0 if k % 3 == 0 else 10.0)
        x1 = DONUT_CX + r_in * ca
        y1 = DONUT_CY + (r_in * sa) * sin_t
        x2 = DONUT_CX + r_out * ca
        y2 = DONUT_CY + (r_out * sa) * sin_t
        z_s = (r_in * sa) * cos_t
        col = PALETTE["gold"] if k % 6 == 0 else PALETTE["neon"]
        op = "0.52" if k % 3 == 0 else "0.26"
        line = (
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{col}" stroke-width="1.1" stroke-opacity="{op}" stroke-linecap="round"/>'
        )
        if k % 3 == 0:
            line += f'<circle cx="{x2:.1f}" cy="{y2:.1f}" r="1.7" fill="{col}" fill-opacity="0.75"/>'
        if z_s < z_split:
            back_spikes.append(line)
        else:
            front_spikes.append(line)

    for z_d, sx, sy, rad, col, op in points:
        circ = f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{rad:.2f}" fill="{col}" fill-opacity="{op:.2f}"/>'
        if z_d < z_split:
            back_elems.append(circ)
        else:
            front_elems.append(circ)

    back_svg = "\n    ".join(back_spikes + back_elems)
    front_svg = "\n    ".join(front_spikes + front_elems)
    return back_svg, front_svg


def build_multiverse_tree() -> str:
    """Builds organic Yggdrasil: glowing roots in the torus well, braided trunk, cosmic canopy."""
    parts: list[str] = []

    # Soft radial-gradient cosmic nebula halos (no hard-edged ellipses)
    parts.append(
        """
    <!-- Canopy Cosmic Nebula Glow -->
    <ellipse cx="600" cy="172" rx="235" ry="104" fill="url(#canopyNebula)"/>
    <ellipse cx="475" cy="186" rx="130" ry="74" fill="url(#canopySubGlow)"/>
    <ellipse cx="725" cy="186" rx="130" ry="74" fill="url(#canopySubGlow)"/>
    <ellipse cx="600" cy="128" rx="150" ry="64" fill="url(#canopyCoreGlow)"/>
    <ellipse cx="600" cy="316" rx="145" ry="135" fill="url(#coreAura)"/>
    <ellipse cx="600" cy="488" rx="130" ry="44" fill="url(#wellMist)"/>
    """
    )

    # Luminous Root Tendrils anchored inside the central torus well (x=495..705, y=425..530)
    root_paths = [
        ("M 584 432 C 566 462, 535 486, 496 508", 7.2, PALETTE["forest"], 0.9),
        ("M 584 432 C 566 462, 535 486, 496 508", 2.2, PALETTE["neon"], 0.85),
        ("M 592 436 C 578 472, 554 498, 526 522", 5.8, PALETTE["emerald"], 0.68),
        ("M 592 436 C 578 472, 554 498, 526 522", 1.8, PALETTE["mint"], 0.9),
        ("M 598 440 C 594 478, 586 504, 574 528", 4.8, PALETTE["emerald_mid"], 0.62),
        ("M 602 440 C 606 478, 614 504, 626 528", 4.8, PALETTE["emerald_mid"], 0.62),
        ("M 608 436 C 622 472, 646 498, 674 522", 5.8, PALETTE["emerald"], 0.68),
        ("M 608 436 C 622 472, 646 498, 674 522", 1.8, PALETTE["mint"], 0.9),
        ("M 616 432 C 634 462, 665 486, 704 508", 7.2, PALETTE["forest"], 0.9),
        ("M 616 432 C 634 462, 665 486, 704 508", 2.2, PALETTE["neon"], 0.85),
        ("M 578 444 C 556 468, 534 474, 512 482", 2.8, PALETTE["gold"], 0.55),
        ("M 622 444 C 644 468, 666 474, 688 482", 2.8, PALETTE["gold"], 0.55),
    ]
    for d, w, col, op in root_paths:
        parts.append(
            f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{w}" stroke-opacity="{op}" stroke-linecap="round"/>'
        )

    # Sculpted Organic Gnarled Tree Trunk (x=548..652, y=228..454)
    parts.append(
        """
    <path d="M 544 456 C 568 418, 574 335, 562 246 C 552 226, 536 212, 514 196
             L 532 192 C 556 210, 578 228, 594 236 L 606 236 C 622 228, 644 210, 668 192
             L 686 196 C 664 212, 648 226, 638 246 C 626 335, 632 418, 656 456 Z"
          fill="url(#trunkFill)" stroke="#1D761C" stroke-width="1.3" stroke-opacity="0.72"/>
    """
    )

    # Braided timeline veins climbing the trunk
    veins = [
        ("M 572 452 C 584 388, 568 312, 578 242", 2.0, PALETTE["neon"], 0.72),
        ("M 588 454 C 578 380, 606 306, 592 232", 2.2, PALETTE["mint"], 0.82),
        ("M 612 454 C 622 380, 594 306, 608 232", 2.2, PALETTE["neon"], 0.82),
        ("M 628 452 C 616 388, 632 312, 622 242", 2.0, PALETTE["emerald_mid"], 0.72),
        ("M 600 452 C 594 385, 606 312, 600 228", 1.6, PALETTE["gold_bright"], 0.62),
    ]
    for d, w, col, op in veins:
        parts.append(
            f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{w}" stroke-opacity="{op}" stroke-linecap="round"/>'
        )

    # Organic Multi-Fork Multiverse Canopy Boughs (x=355..845, y=78..264)
    branches = [
        # Outer sweeping left boughs + organic forks
        ("M 578 248 C 538 232, 488 238, 434 232 C 402 228, 376 238, 360 246", 6.5, "#0b1a0e", 0.95),
        ("M 578 248 C 538 232, 488 238, 434 232 C 402 228, 376 238, 360 246", 2.1, PALETTE["emerald_mid"], 0.82),
        ("M 498 234 C 464 214, 422 204, 378 208", 3.8, PALETTE["forest"], 0.9),
        ("M 498 234 C 464 214, 422 204, 378 208", 1.5, PALETTE["neon"], 0.85),
        ("M 580 240 C 536 202, 476 184, 412 182 C 388 181, 368 172, 356 164", 5.8, "#0b1a0e", 0.95),
        ("M 580 240 C 536 202, 476 184, 412 182 C 388 181, 368 172, 356 164", 1.9, PALETTE["neon"], 0.85),
        ("M 476 190 C 446 166, 412 148, 382 144", 1.4, PALETTE["mint"], 0.8),
        ("M 584 234 C 548 180, 504 146, 454 134 C 428 128, 404 118, 392 108", 5.2, "#0b1a0e", 0.95),
        ("M 584 234 C 548 180, 504 146, 454 134 C 428 128, 404 118, 392 108", 1.8, PALETTE["neon"], 0.88),
        ("M 516 162 C 492 132, 466 112, 434 100", 1.4, PALETTE["gold_bright"], 0.72),

        # Central crown forks
        ("M 592 232 C 572 178, 548 134, 514 96 C 502 84, 490 80, 476 80", 4.6, "#0b1a0e", 0.92),
        ("M 592 232 C 572 178, 548 134, 514 96 C 502 84, 490 80, 476 80", 1.7, PALETTE["mint"], 0.9),
        ("M 562 154 C 556 122, 542 98, 526 82", 1.3, PALETTE["neon"], 0.82),
        ("M 600 230 C 594 172, 606 128, 600 78", 5.0, "#0b1a0e", 0.92),
        ("M 600 230 C 594 172, 606 128, 600 78", 1.8, PALETTE["bone"], 0.86),
        ("M 598 142 C 584 114, 574 94, 566 78", 1.2, PALETTE["gold_bright"], 0.72),
        ("M 602 142 C 616 114, 626 94, 634 78", 1.2, PALETTE["gold_bright"], 0.72),
        ("M 608 232 C 628 178, 652 134, 686 96 C 698 84, 710 80, 724 80", 4.6, "#0b1a0e", 0.92),
        ("M 608 232 C 628 178, 652 134, 686 96 C 698 84, 710 80, 724 80", 1.7, PALETTE["mint"], 0.9),
        ("M 638 154 C 644 122, 658 98, 674 82", 1.3, PALETTE["neon"], 0.82),

        # Outer sweeping right boughs + organic forks
        ("M 616 234 C 652 180, 696 146, 746 134 C 772 128, 796 118, 808 108", 5.2, "#0b1a0e", 0.95),
        ("M 616 234 C 652 180, 696 146, 746 134 C 772 128, 796 118, 808 108", 1.8, PALETTE["neon"], 0.88),
        ("M 684 162 C 708 132, 734 112, 766 100", 1.4, PALETTE["gold_bright"], 0.72),
        ("M 620 240 C 664 202, 724 184, 788 182 C 812 181, 832 172, 844 164", 5.8, "#0b1a0e", 0.95),
        ("M 620 240 C 664 202, 724 184, 788 182 C 812 181, 832 172, 844 164", 1.9, PALETTE["neon"], 0.85),
        ("M 724 190 C 754 166, 788 148, 818 144", 1.4, PALETTE["mint"], 0.8),
        ("M 622 248 C 662 232, 712 238, 766 232 C 798 228, 824 238, 840 246", 6.5, "#0b1a0e", 0.95),
        ("M 622 248 C 662 232, 712 238, 766 232 C 798 228, 824 238, 840 246", 2.1, PALETTE["emerald_mid"], 0.82),
        ("M 702 234 C 736 214, 778 204, 822 208", 3.8, PALETTE["forest"], 0.9),
        ("M 702 234 C 736 214, 778 204, 822 208", 1.5, PALETTE["neon"], 0.85),
    ]
    for d, w, col, op in branches:
        parts.append(
            f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{w}" stroke-opacity="{op}" stroke-linecap="round"/>'
        )

    # Organic starry canopy blossoms & timeline nexus sparkles (scattered across the dome)
    canopy_clusters = [
        (360, 246, 2.2, PALETTE["neon"]), (378, 208, 2.5, PALETTE["mint"]),
        (356, 164, 2.4, PALETTE["neon"]), (382, 144, 2.1, PALETTE["bone"]),
        (392, 108, 2.6, PALETTE["gold_bright"]), (434, 100, 2.4, PALETTE["gold_bright"]),
        (476, 80, 2.6, PALETTE["mint"]), (526, 82, 2.2, PALETTE["neon"]),
        (566, 78, 2.1, PALETTE["gold_bright"]), (600, 78, 3.4, PALETTE["bone"]),
        (634, 78, 2.1, PALETTE["gold_bright"]), (674, 82, 2.2, PALETTE["neon"]),
        (724, 80, 2.6, PALETTE["mint"]), (766, 100, 2.4, PALETTE["gold_bright"]),
        (808, 108, 2.6, PALETTE["gold_bright"]), (818, 144, 2.1, PALETTE["bone"]),
        (844, 164, 2.4, PALETTE["neon"]), (822, 208, 2.5, PALETTE["mint"]),
        (840, 246, 2.2, PALETTE["neon"]),
        # Mid-crown organic foliage dust
        (414, 182, 2.8, PALETTE["emerald_mid"]), (448, 134, 3.0, PALETTE["neon"]),
        (492, 152, 2.0, PALETTE["gold_bright"]), (516, 114, 2.3, PALETTE["mint"]),
        (556, 108, 2.2, PALETTE["bone"]), (644, 108, 2.2, PALETTE["bone"]),
        (684, 114, 2.3, PALETTE["mint"]), (708, 152, 2.0, PALETTE["gold_bright"]),
        (752, 134, 3.0, PALETTE["neon"]), (786, 182, 2.8, PALETTE["emerald_mid"]),
        (434, 232, 2.4, PALETTE["mint"]), (766, 232, 2.4, PALETTE["mint"]),
        (402, 128, 1.6, PALETTE["neon"]), (420, 154, 1.5, PALETTE["gold_bright"]),
        (462, 118, 1.7, PALETTE["mint"]), (504, 132, 1.5, PALETTE["neon"]),
        (542, 136, 1.8, PALETTE["bone"]), (580, 118, 1.6, PALETTE["neon"]),
        (620, 118, 1.6, PALETTE["neon"]), (658, 136, 1.8, PALETTE["bone"]),
        (696, 132, 1.5, PALETTE["neon"]), (738, 118, 1.7, PALETTE["mint"]),
        (780, 154, 1.5, PALETTE["gold_bright"]), (798, 128, 1.6, PALETTE["neon"]),
        (396, 194, 1.6, PALETTE["mint"]), (456, 212, 1.5, PALETTE["neon"]),
        (744, 212, 1.5, PALETTE["neon"]), (804, 194, 1.6, PALETTE["mint"]),
        (488, 94, 1.4, PALETTE["gold_bright"]), (544, 92, 1.5, PALETTE["mint"]),
        (656, 92, 1.5, PALETTE["mint"]), (712, 94, 1.4, PALETTE["gold_bright"]),
    ]
    for x, y, r, col in canopy_clusters:
        if r >= 2.2:
            parts.append(f'<circle cx="{x}" cy="{y}" r="{r * 2.6:.1f}" fill="{col}" fill-opacity="0.18"/>')
        parts.append(f'<circle cx="{x}" cy="{y}" r="{r:.1f}" fill="{col}" fill-opacity="0.92"/>')

    return "\n    ".join(parts)


def build_central_character() -> str:
    """Builds the Doomsday / Loki Multiverse Weaver centered at (600, 358) grasping the strands."""
    return """
    <!-- Central Character Figure: Doomsday / Loki Multiverse Weaver -->
    <g id="multiverse-weaver">
      <!-- Dark contrast shadow behind Weaver so silhouette pops crisply over trunk veins -->
      <ellipse cx="600" cy="368" rx="64" ry="96" fill="#050606" fill-opacity="0.62"/>
      <!-- Radiant Backlight Halo behind Weaver -->
      <circle cx="600" cy="342" r="78" fill="url(#weaverHalo)"/>

      <!-- Flowing Emerald Cloak (sweeping into the glowing donut well mist) -->
      <path d="M 550 322 C 530 356, 518 416, 512 468 C 542 482, 574 474, 600 478 C 626 474, 658 482, 688 468 C 682 416, 670 356, 650 322 C 630 306, 570 306, 550 322 Z"
            fill="url(#cloakFill)" stroke="#4ADE80" stroke-opacity="0.48" stroke-width="1.2"/>
      <!-- Cloak shoulder folds & inner drape shadows -->
      <path d="M 558 332 C 546 382, 540 430, 536 470" fill="none" stroke="#050606" stroke-width="4.5" stroke-opacity="0.62"/>
      <path d="M 642 332 C 654 382, 660 430, 664 470" fill="none" stroke="#050606" stroke-width="4.5" stroke-opacity="0.62"/>
      <!-- Subtle lower tunic fade inside donut well -->
      <ellipse cx="600" cy="476" rx="88" ry="18" fill="url(#wellMist)"/>

      <!-- Outstretched Armored Arms & Gauntlets -->
      <!-- Left Arm & Bracer reaching to (512, 362) -->
      <path d="M 562 328 C 542 336, 526 348, 514 360" fill="none" stroke="#152416" stroke-width="15" stroke-linecap="round"/>
      <path d="M 562 328 C 542 336, 526 348, 514 360" fill="none" stroke="#4ADE80" stroke-width="1.3" stroke-opacity="0.55" stroke-linecap="round"/>
      <path d="M 542 336 L 518 354 L 525 365 L 549 347 Z" fill="#585855" stroke="#B07D37" stroke-width="1.1"/>
      <!-- Right Arm & Bracer reaching to (688, 362) -->
      <path d="M 638 328 C 658 336, 674 348, 686 360" fill="none" stroke="#152416" stroke-width="15" stroke-linecap="round"/>
      <path d="M 638 328 C 658 336, 674 348, 686 360" fill="none" stroke="#4ADE80" stroke-width="1.3" stroke-opacity="0.55" stroke-linecap="round"/>
      <path d="M 658 336 L 682 354 L 675 365 L 651 347 Z" fill="#585855" stroke="#B07D37" stroke-width="1.1"/>

      <!-- Armored Doomsday Lattice Torso -->
      <path d="M 568 322 L 632 322 L 626 416 L 574 416 Z" fill="#0f1911" stroke="#585855" stroke-width="1.3"/>
      <!-- Geometric quilted chest lattice (ref image 5) -->
      <g stroke="#4ADE80" stroke-opacity="0.32" stroke-width="0.9">
        <line x1="581" y1="326" x2="581" y2="394"/>
        <line x1="593" y1="326" x2="593" y2="394"/>
        <line x1="607" y1="326" x2="607" y2="394"/>
        <line x1="619" y1="326" x2="619" y2="394"/>
        <line x1="571" y1="338" x2="629" y2="338"/>
        <line x1="572" y1="352" x2="628" y2="352"/>
        <line x1="573" y1="366" x2="627" y2="366"/>
        <line x1="574" y1="380" x2="626" y2="380"/>
      </g>
      <!-- Doomsday Gold Belt & Buckle -->
      <rect x="572" y="395" width="56" height="11" rx="2" fill="#232018" stroke="#B07D37" stroke-width="1.2"/>
      <rect x="590" y="393" width="20" height="15" rx="2.5" fill="#15130d" stroke="#fbbf24" stroke-width="1.3"/>
      <rect x="596" y="397" width="8" height="7" rx="1" fill="#4ADE80" fill-opacity="0.78"/>

      <!-- Twin Golden Cloak Clasps & Connecting Collar Chain (ref image 5) -->
      <path d="M 570 326 Q 600 345 630 326" fill="none" stroke="#B07D37" stroke-width="1.9" stroke-dasharray="2.5 2"/>
      <circle cx="569" cy="325" r="8.5" fill="#2a2212" stroke="#fbbf24" stroke-width="1.5"/>
      <circle cx="569" cy="325" r="3.4" fill="#B07D37"/>
      <circle cx="631" cy="325" r="8.5" fill="#2a2212" stroke="#fbbf24" stroke-width="1.5"/>
      <circle cx="631" cy="325" r="3.4" fill="#B07D37"/>

      <!-- Hooded Cowl & Curved Horned Helmet -->
      <!-- Dark outline behind horns so they stand out cleanly against the trunk -->
      <path d="M 586 284 C 566 268, 548 242, 560 218 C 559 236, 574 256, 594 276 Z"
            fill="#050606" stroke="#050606" stroke-width="3.5"/>
      <path d="M 614 284 C 634 268, 652 242, 640 218 C 641 236, 626 256, 606 276 Z"
            fill="#050606" stroke="#050606" stroke-width="3.5"/>
      <!-- Outer emerald hood silhouette -->
      <path d="M 571 322 C 562 296, 572 270, 600 264 C 628 270, 638 296, 629 322 Z"
            fill="#152416" stroke="#4ADE80" stroke-width="1.4" stroke-opacity="0.78"/>
      <path d="M 577 318 C 571 296, 579 276, 600 272 C 621 276, 629 296, 623 318 Z"
            fill="#070e08"/>
      <!-- Sweeping Curved Loki Golden Horns -->
      <path d="M 586 284 C 566 268, 548 242, 560 218 C 559 236, 574 256, 594 276 Z"
            fill="url(#hornGold)" stroke="#DBD8CC" stroke-width="0.75" stroke-opacity="0.75"/>
      <path d="M 614 284 C 634 268, 652 242, 640 218 C 641 236, 626 256, 606 276 Z"
            fill="url(#hornGold)" stroke="#DBD8CC" stroke-width="0.75" stroke-opacity="0.75"/>
      <!-- Golden crown brow band -->
      <path d="M 583 285 Q 600 276 617 285 L 615 292 Q 600 285 585 292 Z" fill="#B07D37" stroke="#fbbf24" stroke-width="0.8"/>

      <!-- Metallic Doctor Doom Mask -->
      <path d="M 584 288 C 584 279, 616 279, 616 288 L 614 311 C 611 321, 605 326, 600 327 C 595 326, 589 321, 586 311 Z"
            fill="url(#maskSteel)" stroke="#DBD8CC" stroke-width="0.95" stroke-opacity="0.85"/>
      <!-- Mask brow ridge & cheek plates -->
      <path d="M 587 295 L 600 300 L 613 295" fill="none" stroke="#1b1d1c" stroke-width="1.6"/>
      <line x1="600" y1="291" x2="600" y2="318" stroke="#DBD8CC" stroke-opacity="0.5" stroke-width="1"/>
      <!-- Mask mouth grille -->
      <rect x="592.5" y="312" width="15" height="7.5" rx="2" fill="#141615" stroke="#585855" stroke-width="0.75"/>
      <line x1="596" y1="312" x2="596" y2="319.5" stroke="#585855" stroke-width="0.75"/>
      <line x1="600" y1="312" x2="600" y2="319.5" stroke="#585855" stroke-width="0.75"/>
      <line x1="604" y1="312" x2="604" y2="319.5" stroke="#585855" stroke-width="0.75"/>
      <!-- Piercing Glowing #4ADE80 Eyes -->
      <ellipse cx="593.2" cy="299.5" rx="3.7" ry="1.9" fill="#4ADE80"/>
      <ellipse cx="606.8" cy="299.5" rx="3.7" ry="1.9" fill="#4ADE80"/>
      <circle cx="593.2" cy="299.5" r="1.3" fill="#f0fdf4"/>
      <circle cx="606.8" cy="299.5" r="1.3" fill="#f0fdf4"/>

      <!-- Outstretched Hands & Energy Flares (Grasping Timeline Strands) -->
      <g class="pulse-aura">
        <circle cx="512" cy="362" r="24" fill="url(#handFlare)"/>
        <circle cx="688" cy="362" r="24" fill="url(#handFlare)"/>
      </g>
      <path d="M 512 362 L 472 344 M 512 362 L 468 378 M 688 362 L 728 344 M 688 362 L 732 378"
            stroke="#86efac" stroke-width="1.1" stroke-opacity="0.45" stroke-linecap="round"/>
      <circle cx="512" cy="362" r="6.5" fill="#1D761C" stroke="#86efac" stroke-width="1.5"/>
      <circle cx="512" cy="362" r="2.8" fill="#f0fdf4"/>
      <circle cx="688" cy="362" r="6.5" fill="#1D761C" stroke="#86efac" stroke-width="1.5"/>
      <circle cx="688" cy="362" r="2.8" fill="#f0fdf4"/>
    </g>
    """


def render_strand_ribbon(
    path_d: str,
    strand_idx: int,
    flow_cls: str,
    packet_points: list[tuple[float, float]],
) -> str:
    st = STRAND_COLORS[strand_idx]
    out = [
        f'<path d="{path_d}" fill="none" stroke="{st["glow"]}" stroke-width="11" stroke-opacity="0.14" stroke-linecap="round"/>',
        f'<path d="{path_d}" fill="none" stroke="{st["mid"]}" stroke-width="4.2" stroke-opacity="0.48" stroke-linecap="round"/>',
        f'<path d="{path_d}" fill="none" stroke="{st["core"]}" stroke-width="1.6" stroke-opacity="0.92" stroke-linecap="round" class="{flow_cls}"/>',
    ]
    for px, py in packet_points:
        out.append(
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.8" fill="{st["glow"]}" fill-opacity="0.26"/>'
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="2.3" fill="{st["core"]}" fill-opacity="0.95"/>'
        )
    return "\n    ".join(out)


def build_primary_strands(has_right_cards: bool) -> str:
    """Three sweeping primary glowing timeline strands + braided wisps + matrix/right-rim links."""
    parts: list[str] = []

    # Primary Strand 1 (Upper Arc)
    s1_left = "M 385 430 C 428 408, 462 380, 512 362 C 544 348, 566 318, 580 248 C 554 190, 496 146, 392 108"
    s1_wisp = "M 385 430 C 440 422, 476 392, 512 362 C 550 335, 574 284, 558 224 C 520 182, 468 156, 414 182"
    parts.append(render_strand_ribbon(s1_left, 1, "strand-flow-1", [(445, 396), (558, 315), (482, 152)]))
    parts.append(f'<path d="{s1_wisp}" fill="none" stroke="#86efac" stroke-width="1.0" stroke-opacity="0.45" stroke-dasharray="4 6"/>')

    # Primary Strand 2 (Core Equatorial Arc)
    s2_core = "M 355 488 C 410 462, 468 408, 512 362 C 548 345, 578 352, 600 355 C 622 352, 652 345, 688 362 C 732 408, 790 462, 845 488"
    s2_apex = "M 600 355 C 598 286, 602 184, 600 78"
    parts.append(render_strand_ribbon(s2_core, 2, "strand-flow-2", [(432, 436), (600, 355), (768, 436)]))
    parts.append(render_strand_ribbon(s2_apex, 2, "strand-flow-2", [(600, 212), (600, 128)]))

    # Primary Strand 3 (Lower Orbital Arc)
    s3_loop = "M 405 550 C 475 568, 558 538, 600 458 C 632 405, 656 378, 688 362 C 654 316, 630 278, 620 245 C 668 186, 728 144, 808 108"
    s3_right = "M 688 362 C 722 418, 756 502, 795 550"
    parts.append(render_strand_ribbon(s3_loop, 3, "strand-flow-3", [(496, 548), (642, 404), (718, 154)]))
    parts.append(render_strand_ribbon(s3_right, 3, "strand-flow-3", [(748, 472)]))

    if not has_right_cards:
        parts.append(
            '<path d="M 688 362 C 742 365, 782 394, 815 430 C 845 436, 870 432, 896 432" '
            'fill="none" stroke="#4ADE80" stroke-width="2.0" stroke-opacity="0.55" class="strand-flow-1"/>'
        )
        parts.append(
            '<path d="M 845 488 C 864 488, 878 488, 896 488" '
            'fill="none" stroke="#fbbf24" stroke-width="2.2" stroke-opacity="0.65" class="strand-flow-2"/>'
        )
        parts.append(
            '<path d="M 795 550 C 835 550, 868 544, 896 544" '
            'fill="none" stroke="#4ADE80" stroke-width="1.8" stroke-opacity="0.50" class="strand-flow-3"/>'
        )
    else:
        parts.append(
            '<path d="M 688 362 C 738 380, 772 408, 815 430" '
            'fill="none" stroke="#4ADE80" stroke-width="2.6" stroke-opacity="0.65" class="strand-flow-1"/>'
        )

    for strand_idx, (jx, jy) in LEFT_JUNCTIONS.items():
        st = STRAND_COLORS[strand_idx]
        parts.append(
            f'<circle cx="{jx:.1f}" cy="{jy:.1f}" r="9" fill="{st["glow"]}" fill-opacity="0.18" stroke="{st["core"]}" stroke-width="1.1" stroke-opacity="0.6"/>'
            f'<circle cx="{jx:.1f}" cy="{jy:.1f}" r="3.4" fill="{st["core"]}"/>'
        )
    for strand_idx, (jx, jy) in RIGHT_JUNCTIONS.items():
        st = STRAND_COLORS[strand_idx]
        parts.append(
            f'<circle cx="{jx:.1f}" cy="{jy:.1f}" r="8" fill="{st["glow"]}" fill-opacity="0.15" stroke="{st["core"]}" stroke-width="1.0" stroke-opacity="0.5"/>'
            f'<circle cx="{jx:.1f}" cy="{jy:.1f}" r="3.0" fill="{st["core"]}"/>'
        )

    return "\n    ".join(parts)


def build_repo_card(repo: dict[str, Any], card_idx: int, card_x: int, card_y: int, side: str) -> str:
    """Renders a 280x136 curated repo telemetry card with strict clipPath & text budgets."""
    st = STRAND_COLORS[repo["strand"]]
    clip_id = f"card-clip-{card_idx}"

    line1 = repo["summary_lines"][0]
    line2 = repo["summary_lines"][1] if len(repo["summary_lines"]) > 1 else ""

    port_x = card_x + 280 if side == "left" else card_x
    port_y = card_y + 68
    jx, jy = (LEFT_JUNCTIONS if side == "left" else RIGHT_JUNCTIONS)[repo["strand"]]

    if side == "left":
        ctrl1_x, ctrl2_x = port_x + 36, jx - 28
    else:
        ctrl1_x, ctrl2_x = port_x - 36, jx + 28
    feeder_d = f"M {port_x} {port_y} C {ctrl1_x:.1f} {port_y}, {ctrl2_x:.1f} {jy:.1f}, {jx:.1f} {jy:.1f}"

    return f"""
    <g id="repo-card-{card_idx}">
      <clipPath id="{clip_id}">
        <rect x="{card_x}" y="{card_y}" width="280" height="136" rx="10"/>
      </clipPath>
      <!-- Feeder line to configured strand junction -->
      <path d="{feeder_d}" fill="none" stroke="{st['glow']}" stroke-width="6.5" stroke-opacity="0.18" stroke-linecap="round"/>
      <path d="{feeder_d}" fill="none" stroke="{st['core']}" stroke-width="2.0" stroke-opacity="0.88" stroke-linecap="round" class="strand-flow-{repo['strand']}"/>

      <!-- Card Shell -->
      <rect x="{card_x}" y="{card_y}" width="280" height="136" rx="10" fill="url(#cardBg)" stroke="{st['glow']}" stroke-opacity="0.55" stroke-width="1.3"/>
      <g clip-path="url(#{clip_id})">
        <!-- Accent bar -->
        <rect x="{card_x + 14}" y="{card_y + 18}" width="3.5" height="22" rx="1.75" fill="{st['core']}"/>
        <!-- Repo Title (max 18 chars) -->
        <text x="{card_x + 24}" y="{card_y + 33}" font-family="'Fira Code', 'JetBrains Mono', Consolas, monospace" font-size="13.5" font-weight="700" fill="#f0fdf4">{esc(repo['display_title'])}</text>
        <!-- Tag Pill (max 10 chars) -->
        <rect x="{card_x + 182}" y="{card_y + 18}" width="86" height="20" rx="5" fill="#171208" stroke="#B07D37" stroke-opacity="0.88" stroke-width="1"/>
        <text x="{card_x + 225}" y="{card_y + 31.5}" text-anchor="middle" font-family="'Fira Code', 'JetBrains Mono', monospace" font-size="9.5" font-weight="700" fill="#fbbf24">{esc(repo['tag'])}</text>

        <line x1="{card_x + 14}" y1="{card_y + 49}" x2="{card_x + 266}" y2="{card_y + 49}" stroke="#152416" stroke-width="1"/>

        <!-- Summary (max 2 lines x 36 chars) -->
        <text x="{card_x + 16}" y="{card_y + 69}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif" font-size="11.5" fill="#DBD8CC">{esc(line1)}</text>
        <text x="{card_x + 16}" y="{card_y + 87}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif" font-size="11.5" fill="#9ca3af">{esc(line2)}</text>

        <line x1="{card_x + 14}" y1="{card_y + 100}" x2="{card_x + 266}" y2="{card_y + 100}" stroke="#152416" stroke-width="1"/>

        <!-- Bottom Telemetry Row -->
        <text x="{card_x + 16}" y="{card_y + 118}" font-family="'Fira Code', 'JetBrains Mono', monospace" font-size="10.5" font-weight="600" fill="#86efac">{esc(repo['display_language'])}</text>
        <text x="{card_x + 150}" y="{card_y + 118}" text-anchor="middle" font-family="'Fira Code', 'JetBrains Mono', monospace" font-size="10.5" fill="#DBD8CC">&#9733; {format_compact_count(repo['stars'])}  &#9282; {format_compact_count(repo['forks'])}</text>
        <text x="{card_x + 264}" y="{card_y + 118}" text-anchor="end" font-family="'Fira Code', 'JetBrains Mono', monospace" font-size="10.5" fill="#9ca3af">{esc(repo['updated_ym'])}</text>
      </g>

      <!-- Glowing Flank Port -->
      <circle cx="{port_x}" cy="{port_y}" r="6.5" fill="#050606" stroke="{st['core']}" stroke-width="1.6"/>
      <circle cx="{port_x}" cy="{port_y}" r="3.0" fill="{st['glow']}" class="pulse-dot"/>
    </g>
    """


def build_standby_anchor(slot_idx: int) -> str:
    """Ambient standby nexus anchor for unused left slots when len(repositories) < 3."""
    strand_num = slot_idx + 1
    port_x = 304
    port_y = SLOT_YS[slot_idx] + 68
    jx, jy = LEFT_JUNCTIONS[strand_num]
    st = STRAND_COLORS[strand_num]
    feeder_d = f"M {port_x} {port_y} C {port_x + 36} {port_y}, {jx - 28:.1f} {jy:.1f}, {jx:.1f} {jy:.1f}"
    return f"""
    <g id="standby-slot-{slot_idx}" opacity="0.68">
      <path d="{feeder_d}" fill="none" stroke="{st['glow']}" stroke-width="1.5" stroke-dasharray="4 5" stroke-opacity="0.55"/>
      <rect x="194" y="{port_y - 14}" width="106" height="28" rx="8" fill="#071009" stroke="#152416" stroke-width="1"/>
      <circle cx="208" cy="{port_y}" r="3" fill="{st['glow']}" fill-opacity="0.55"/>
      <text x="218" y="{port_y + 3.5}" font-family="'Fira Code', monospace" font-size="9.5" font-weight="600" fill="#9ca3af">STANDBY S0{strand_num}</text>
      <circle cx="{port_x}" cy="{port_y}" r="5.5" fill="#050606" stroke="{st['glow']}" stroke-opacity="0.65" stroke-width="1.3"/>
      <circle cx="{port_x}" cy="{port_y}" r="2.2" fill="{st['core']}" fill-opacity="0.7"/>
    </g>
    """


def build_telemetry_matrix(repos: list[dict[str, Any]], total_stars: int, total_forks: int, latest_push: str) -> str:
    """Right-flank COLLECTED TELEMETRY MATRIX panel (shown when len(repositories) <= 3)."""
    mx, my, mw, mh = 896, 110, 280, 500

    lang_counts: dict[str, int] = {}
    for r in repos:
        lang_label = r["raw_language"] or "Other"
        lang_counts[lang_label] = lang_counts.get(lang_label, 0) + 1
    sorted_langs = sorted(lang_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    lang_palette = [PALETTE["neon"], PALETTE["gold_bright"], PALETTE["emerald_mid"], PALETTE["armor"]]

    total_repos = len(repos)
    bar_x = mx + 16
    bar_y = my + 216
    bar_w = 248.0
    segments: list[str] = []
    legend_rows: list[str] = []
    cur_x = bar_x

    for idx, (lname, count) in enumerate(sorted_langs[:4]):
        seg_w = (count / total_repos) * bar_w
        col = lang_palette[idx % len(lang_palette)]
        segments.append(
            f'<rect x="{cur_x:.1f}" y="{bar_y}" width="{max(4.0, seg_w):.1f}" height="10" rx="2" fill="{col}"/>'
        )
        cur_x += seg_w
        pct = round((count / total_repos) * 100)
        ly = bar_y + 28 + idx * 20
        disp_l = clamp_weighted(lname, 18.0, ellipsis="..")
        legend_rows.append(
            f'<rect x="{mx + 16}" y="{ly - 8}" width="8" height="8" rx="2" fill="{col}"/>'
            f'<text x="{mx + 31}" y="{ly}" font-family="\'Fira Code\', monospace" font-size="10.5" fill="#DBD8CC">{esc(disp_l)}</text>'
            f'<text x="{mx + 264}" y="{ly}" text-anchor="end" font-family="\'Fira Code\', monospace" font-size="10.5" fill="#9ca3af">{count} ({pct}%)</text>'
        )

    # Compact filter badge when <= 2 languages keep vertical rhythm balanced
    filter_note = ""
    if len(sorted_langs) <= 2:
        filter_note = (
            f'<rect x="{mx + 14}" y="{my + 284}" width="252" height="24" rx="5" fill="#071009" stroke="#152416" stroke-width="1"/>'
            f'<text x="{mx + 24}" y="{my + 299.5}" font-family="\'Fira Code\', monospace" font-size="9.5" fill="#86efac">SUBSET FILTER: ISOLATED ({total_repos} {"NODE" if total_repos == 1 else "NODES"})</text>'
        )

    strand_rows: list[str] = []
    for s_idx in (1, 2, 3):
        st = STRAND_COLORS[s_idx]
        ry = my + 356 + (s_idx - 1) * 44
        fed = [r["name"] for r in repos if r["strand"] == s_idx]
        if fed:
            feed_label = clamp_weighted(", ".join(fed), 20.0, ellipsis="...")
            status_col = st["core"]
            bars_active = min(5, 2 + len(fed))
        else:
            feed_label = "STANDBY"
            status_col = PALETTE["muted"]
            bars_active = 1

        sig_bars = []
        for b in range(5):
            b_col = st["glow"] if (fed and b < bars_active) else PALETTE["forest"]
            sig_bars.append(
                f'<rect x="{mx + 214 + b * 10}" y="{ry + 11}" width="6" height="{6 + b * 2}" rx="1" fill="{b_col}"/>'
            )

        strand_rows.append(
            f'<rect x="{mx + 14}" y="{ry}" width="252" height="36" rx="6" fill="#071009" stroke="#152416" stroke-width="1"/>'
            f'<circle cx="{mx + 26}" cy="{ry + 13}" r="3.2" fill="{status_col}" class="pulse-dot"/>'
            f'<text x="{mx + 35}" y="{ry + 16}" font-family="\'Fira Code\', monospace" font-size="9.5" font-weight="700" fill="{st["core"]}">{st["label"]}</text>'
            f'<text x="{mx + 26}" y="{ry + 29}" font-family="\'Fira Code\', monospace" font-size="10" fill="{status_col}">{esc(feed_label)}</text>'
            + "".join(sig_bars)
        )

    return f"""
    <g id="telemetry-matrix">
      <clipPath id="matrix-clip">
        <rect x="{mx}" y="{my}" width="{mw}" height="{mh}" rx="12"/>
      </clipPath>
      <rect x="{mx}" y="{my}" width="{mw}" height="{mh}" rx="12" fill="url(#cardBg)" stroke="url(#borderGlow)" stroke-width="1.3"/>
      <g clip-path="url(#matrix-clip)">
        <rect x="{mx}" y="{my}" width="{mw}" height="34" fill="#08130b"/>
        <line x1="{mx}" y1="{my + 34}" x2="{mx + mw}" y2="{my + 34}" stroke="#152416" stroke-width="1"/>
        <circle cx="{mx + 18}" cy="{my + 17}" r="3.5" fill="#4ADE80" class="pulse-dot"/>
        <text x="{mx + 29}" y="{my + 21}" font-family="'Fira Code', monospace" font-size="10.5" font-weight="700" letter-spacing="0.8" fill="#DBD8CC">COLLECTED TELEMETRY MATRIX</text>

        <text x="{mx + 16}" y="{my + 55}" font-family="'Fira Code', monospace" font-size="9.5" font-weight="700" letter-spacing="1.2" fill="#4ADE80">SUBSET SUMMARY</text>

        <rect x="{mx + 14}" y="{my + 64}" width="120" height="50" rx="6" fill="#071009" stroke="#152416" stroke-width="1"/>
        <text x="{mx + 24}" y="{my + 81}" font-family="'Fira Code', monospace" font-size="9" fill="#9ca3af">ACTIVE REPOS</text>
        <text x="{mx + 24}" y="{my + 104}" font-family="'Fira Code', monospace" font-size="18" font-weight="700" fill="#4ADE80">{total_repos:02d}</text>

        <rect x="{mx + 146}" y="{my + 64}" width="120" height="50" rx="6" fill="#071009" stroke="#152416" stroke-width="1"/>
        <text x="{mx + 156}" y="{my + 81}" font-family="'Fira Code', monospace" font-size="9" fill="#9ca3af">TOTAL STARS</text>
        <text x="{mx + 156}" y="{my + 104}" font-family="'Fira Code', monospace" font-size="18" font-weight="700" fill="#fbbf24">{total_stars}</text>

        <rect x="{mx + 14}" y="{my + 122}" width="120" height="50" rx="6" fill="#071009" stroke="#152416" stroke-width="1"/>
        <text x="{mx + 24}" y="{my + 139}" font-family="'Fira Code', monospace" font-size="9" fill="#9ca3af">TOTAL FORKS</text>
        <text x="{mx + 24}" y="{my + 162}" font-family="'Fira Code', monospace" font-size="18" font-weight="700" fill="#DBD8CC">{total_forks}</text>

        <rect x="{mx + 146}" y="{my + 122}" width="120" height="50" rx="6" fill="#071009" stroke="#152416" stroke-width="1"/>
        <text x="{mx + 156}" y="{my + 139}" font-family="'Fira Code', monospace" font-size="9" fill="#9ca3af">LATEST PUSH</text>
        <text x="{mx + 156}" y="{my + 161}" font-family="'Fira Code', monospace" font-size="13" font-weight="700" fill="#86efac">{esc(latest_push)}</text>

        <line x1="{mx + 14}" y1="{my + 186}" x2="{mx + mw - 14}" y2="{my + 186}" stroke="#152416" stroke-width="1"/>

        <text x="{mx + 16}" y="{my + 205}" font-family="'Fira Code', monospace" font-size="9.5" font-weight="700" letter-spacing="1.2" fill="#4ADE80">LANGUAGE MIX</text>
        <rect x="{bar_x}" y="{bar_y}" width="{bar_w:.0f}" height="10" rx="2" fill="#0b150d"/>
        {''.join(segments)}
        {''.join(legend_rows)}
        {filter_note}

        <line x1="{mx + 14}" y1="{my + 324}" x2="{mx + mw - 14}" y2="{my + 324}" stroke="#152416" stroke-width="1"/>

        <text x="{mx + 16}" y="{my + 344}" font-family="'Fira Code', monospace" font-size="9.5" font-weight="700" letter-spacing="1.2" fill="#4ADE80">STRAND TELEMETRY</text>
        {''.join(strand_rows)}
      </g>
    </g>
    """


def render_svg(config: dict[str, Any], repos: list[dict[str, Any]], synced_date: str) -> str:
    owner = config["owner"]
    title = clamp_weighted(config["title"], 36.0, ellipsis="...")

    total_stars = sum(r["stars"] for r in repos)
    total_forks = sum(r["forks"] for r in repos)
    push_dates = [r["pushed_ymd"] for r in repos if r["pushed_ymd"]]
    latest_push = max(push_dates) if push_dates else "----"

    unique_langs: list[str] = []
    for r in repos:
        lbl = r["raw_language"] or "Other"
        if lbl not in unique_langs:
            unique_langs.append(lbl)
    raw_langs = ", ".join(unique_langs[:3]) if unique_langs else "N/A"

    # Dynamically budget AGGREGATE line <= 58 weighted chars so it stays safely left of SYNCED (x ~ 1015)
    stars_disp = str(total_stars)
    forks_disp = str(total_forks)
    agg_prefix = f"AGGREGATE: * {stars_disp} . F {forks_disp} . LANGS: "
    max_agg_units = 58.0
    if len(agg_prefix) > 48:
        stars_disp = format_compact_count(total_stars)
        forks_disp = format_compact_count(total_forks)
        agg_prefix = f"AGGREGATE: * {stars_disp} . F {forks_disp} . LANGS: "
    remaining_lang_units = max(8.0, min(26.0, max_agg_units - len(agg_prefix)))
    top_langs = clamp_weighted(raw_langs, remaining_lang_units, ellipsis="...")

    donut_back, donut_front = build_donut_layers()
    tree_svg = build_multiverse_tree()
    weaver_svg = build_central_character()

    has_right_cards = len(repos) > 3
    strands_svg = build_primary_strands(has_right_cards=has_right_cards)

    flank_parts: list[str] = []
    left_repos = repos[:3]
    for idx, r in enumerate(left_repos):
        flank_parts.append(build_repo_card(r, idx, 24, SLOT_YS[idx], "left"))

    if not has_right_cards:
        for slot_idx in range(len(left_repos), 3):
            flank_parts.append(build_standby_anchor(slot_idx))
        flank_parts.append(build_telemetry_matrix(repos, total_stars, total_forks, latest_push))
    else:
        right_repos = repos[3:6]
        for idx, r in enumerate(right_repos):
            flank_parts.append(build_repo_card(r, idx + 3, 896, SLOT_YS[idx], "right"))

    star_coords = [
        (348, 92, 1.4, "#DBD8CC", 0.5),
        (412, 82, 1.1, "#4ADE80", 0.6),
        (502, 74, 1.5, "#fbbf24", 0.55),
        (698, 76, 1.3, "#4ADE80", 0.6),
        (788, 86, 1.4, "#DBD8CC", 0.5),
        (855, 112, 1.2, "#86efac", 0.55),
        (336, 295, 1.3, "#4ADE80", 0.45),
        (864, 285, 1.3, "#4ADE80", 0.45),
        (345, 620, 1.4, "#B07D37", 0.5),
        (852, 622, 1.4, "#B07D37", 0.5),
        (465, 655, 1.2, "#4ADE80", 0.45),
        (735, 655, 1.2, "#4ADE80", 0.45),
    ]
    stars_svg = "\n    ".join(
        f'<circle cx="{sx}" cy="{sy}" r="{sr}" fill="{sc}" fill-opacity="{so}"/>'
        for sx, sy, sr, sc, so in star_coords
    )

    owner_badge = clamp_weighted(f"OWNER: {owner}", 22.0, ellipsis="...")

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 760" width="100%" role="img" aria-label="{esc(title)} — {esc(owner)}">
  <defs>
    <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#050606"/>
      <stop offset="50%" stop-color="#0a150c"/>
      <stop offset="100%" stop-color="#050606"/>
    </linearGradient>
    <linearGradient id="headerGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#0b170e"/>
      <stop offset="50%" stop-color="#060e08"/>
      <stop offset="100%" stop-color="#0b170e"/>
    </linearGradient>
    <linearGradient id="borderGlow" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#1D761C" stop-opacity="0.95"/>
      <stop offset="50%" stop-color="#4ADE80" stop-opacity="0.72"/>
      <stop offset="100%" stop-color="#B07D37" stop-opacity="0.88"/>
    </linearGradient>
    <linearGradient id="cardBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#060907"/>
      <stop offset="100%" stop-color="#0c180f"/>
    </linearGradient>
    <radialGradient id="cosmicVignette" cx="50%" cy="51%" r="48%">
      <stop offset="0%" stop-color="#1D761C" stop-opacity="0.22"/>
      <stop offset="55%" stop-color="#152416" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="#050606" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="canopyNebula" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#4ADE80" stop-opacity="0.24"/>
      <stop offset="48%" stop-color="#1D761C" stop-opacity="0.20"/>
      <stop offset="100%" stop-color="#050606" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="canopyCoreGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#86efac" stop-opacity="0.22"/>
      <stop offset="55%" stop-color="#1D761C" stop-opacity="0.12"/>
      <stop offset="100%" stop-color="#050606" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="canopySubGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#B07D37" stop-opacity="0.16"/>
      <stop offset="55%" stop-color="#1D761C" stop-opacity="0.14"/>
      <stop offset="100%" stop-color="#050606" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="coreAura" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#4ADE80" stop-opacity="0.20"/>
      <stop offset="65%" stop-color="#1D761C" stop-opacity="0.10"/>
      <stop offset="100%" stop-color="#050606" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="wellMist" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#4ADE80" stop-opacity="0.26"/>
      <stop offset="50%" stop-color="#152416" stop-opacity="0.35"/>
      <stop offset="100%" stop-color="#050606" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="weaverHalo" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#86efac" stop-opacity="0.32"/>
      <stop offset="50%" stop-color="#1D761C" stop-opacity="0.18"/>
      <stop offset="100%" stop-color="#050606" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="handFlare" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#f0fdf4" stop-opacity="0.92"/>
      <stop offset="35%" stop-color="#4ADE80" stop-opacity="0.65"/>
      <stop offset="100%" stop-color="#1D761C" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="trunkFill" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#08140a"/>
      <stop offset="50%" stop-color="#152d19"/>
      <stop offset="100%" stop-color="#08140a"/>
    </linearGradient>
    <linearGradient id="cloakFill" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#1D761C"/>
      <stop offset="48%" stop-color="#152416"/>
      <stop offset="100%" stop-color="#070e08" stop-opacity="0.88"/>
    </linearGradient>
    <linearGradient id="hornGold" x1="0%" y1="100%" x2="50%" y2="0%">
      <stop offset="0%" stop-color="#7c5622"/>
      <stop offset="55%" stop-color="#B07D37"/>
      <stop offset="100%" stop-color="#fbbf24"/>
    </linearGradient>
    <linearGradient id="maskSteel" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#9ca3af"/>
      <stop offset="48%" stop-color="#585855"/>
      <stop offset="100%" stop-color="#2b2d2c"/>
    </linearGradient>
  </defs>

  <style>
    .pulse-dot {{
      animation: pulseGlow 2.2s ease-in-out infinite;
    }}
    .pulse-aura {{
      animation: auraPulse 2.8s ease-in-out infinite;
    }}
    .strand-flow-1 {{
      stroke-dasharray: 14 10;
      animation: flowForward 3.2s linear infinite;
    }}
    .strand-flow-2 {{
      stroke-dasharray: 18 12;
      animation: flowForward 2.6s linear infinite;
    }}
    .strand-flow-3 {{
      stroke-dasharray: 12 10;
      animation: flowForward 3.6s linear infinite;
    }}
    @keyframes pulseGlow {{
      0%, 100% {{ opacity: 0.96; }}
      50% {{ opacity: 0.42; }}
    }}
    @keyframes auraPulse {{
      0%, 100% {{ opacity: 0.92; }}
      50% {{ opacity: 0.58; }}
    }}
    @keyframes flowForward {{
      from {{ stroke-dashoffset: 48; }}
      to {{ stroke-dashoffset: 0; }}
    }}
  </style>

  <!-- 1. Outer Terminal Card & Atmospheric Void -->
  <rect x="4" y="4" width="1192" height="752" rx="16" fill="url(#bgGrad)" stroke="url(#borderGlow)" stroke-width="1.8"/>
  <ellipse cx="600" cy="390" rx="440" ry="320" fill="url(#cosmicVignette)"/>

  <!-- Subtle HUD Grid Lines -->
  <g stroke="#1D761C" stroke-opacity="0.06" stroke-width="1">
    <line x1="4" y1="140" x2="1196" y2="140"/>
    <line x1="4" y1="240" x2="1196" y2="240"/>
    <line x1="4" y1="340" x2="1196" y2="340"/>
    <line x1="4" y1="440" x2="1196" y2="440"/>
    <line x1="4" y1="540" x2="1196" y2="540"/>
    <line x1="4" y1="640" x2="1196" y2="640"/>
    <line x1="312" y1="54" x2="312" y2="692"/>
    <line x1="888" y1="54" x2="888" y2="692"/>
  </g>

  <!-- Central Stage Reticle Brackets -->
  <g stroke="#1D761C" stroke-opacity="0.48" stroke-width="1.4" fill="none">
    <path d="M 322 86 L 322 70 L 338 70"/>
    <path d="M 878 86 L 878 70 L 862 70"/>
    <path d="M 322 664 L 322 680 L 338 680"/>
    <path d="M 878 664 L 878 680 L 862 680"/>
  </g>

  <!-- Ambient Cosmic Starfield -->
  <g id="cosmic-stars">
    {stars_svg}
  </g>

  <!-- 2. Top HUD Header Bar (y=4..54) -->
  <path d="M 5 20 Q 5 5 20 5 L 1180 5 Q 1195 5 1195 20 L 1195 54 L 5 54 Z" fill="url(#headerGrad)"/>
  <line x1="5" y1="54" x2="1195" y2="54" stroke="#152416" stroke-width="1.3"/>
  <circle cx="28" cy="29.5" r="4.8" fill="#4ADE80" class="pulse-dot"/>
  <text x="42" y="34" font-family="'Fira Code', 'JetBrains Mono', monospace" font-size="13" font-weight="700" letter-spacing="1.1" fill="#DBD8CC">{esc(title)} <tspan fill="#4ADE80">// YGGDRASIL-01</tspan></text>

  <!-- Header Right Badges -->
  <rect x="646" y="16" width="184" height="26" rx="13" fill="#050606" stroke="#152416" stroke-width="1.1"/>
  <text x="738" y="33" text-anchor="middle" font-family="'Fira Code', monospace" font-size="10.5" font-weight="600" fill="#DBD8CC">{esc(owner_badge)}</text>

  <rect x="840" y="16" width="154" height="26" rx="13" fill="#07130a" stroke="#1D761C" stroke-width="1.1"/>
  <text x="917" y="33" text-anchor="middle" font-family="'Fira Code', monospace" font-size="10.5" font-weight="700" fill="#4ADE80">CURATED: {len(repos)} REPOS</text>

  <rect x="1004" y="16" width="172" height="26" rx="13" fill="#141007" stroke="#B07D37" stroke-width="1.2"/>
  <text x="1090" y="33" text-anchor="middle" font-family="'Fira Code', monospace" font-size="10.5" font-weight="700" fill="#fbbf24">DOOMSDAY PROTOCOL</text>

  <!-- 3a. Back Hemisphere of 3D Dotted Circular Donut (behind tree roots & weaver) -->
  <g id="donut-back">
    {donut_back}
  </g>

  <!-- 3b. Marvel Multiverse Tree (Yggdrasil) -->
  <g id="multiverse-tree">
    {tree_svg}
  </g>

  <!-- 3c. Central Character Figure (Doomsday / Loki Weaver) -->
  {weaver_svg}

  <!-- 3d. Front Hemisphere of 3D Dotted Circular Donut (in front of lower roots, enclosing weaver inside) -->
  <g id="donut-front">
    {donut_front}
  </g>

  <!-- 4. Three Primary Glowing Timeline Strands -->
  <g id="primary-strands">
    {strands_svg}
  </g>

  <!-- 5. Curated Repository Flank Cards & Telemetry Matrix -->
  <g id="flank-panels">
    {''.join(flank_parts)}
  </g>

  <!-- 6. Bottom HUD Footer Bar (y=694..752) -->
  <clipPath id="footer-agg-clip">
    <rect x="588" y="698" width="406" height="44"/>
  </clipPath>
  <rect x="24" y="698" width="1152" height="44" rx="8" fill="#071009" stroke="#152416" stroke-width="1.2"/>
  <circle cx="42" cy="720" r="3.4" fill="#4ADE80" class="pulse-dot"/>
  <text x="54" y="724" font-family="'Fira Code', monospace" font-size="11" fill="#DBD8CC"><tspan fill="#9ca3af">SOURCE:</tspan> .github/multiverse-repos.json</text>
  <text x="344" y="724" font-family="'Fira Code', monospace" font-size="11" fill="#4ADE80"><tspan fill="#9ca3af">SUBSET:</tspan> {len(repos)} SELECTED (FILTERED)</text>
  <g clip-path="url(#footer-agg-clip)">
    <text x="588" y="724" font-family="'Fira Code', monospace" font-size="11" fill="#DBD8CC"><tspan fill="#9ca3af">AGGREGATE:</tspan> &#9733; {esc(stars_disp)} &#8226; &#9282; {esc(forks_disp)} &#8226; <tspan fill="#86efac">LANGS: {esc(top_langs)}</tspan></text>
  </g>
  <text x="1160" y="724" text-anchor="end" font-family="'Fira Code', monospace" font-size="11" font-weight="600" fill="#B07D37">SYNCED: {esc(synced_date)} UTC</text>
</svg>
"""
    return svg


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate the Doomsday Multiverse Tree & 3D Dotted Donut SVG card."
    )
    parser.add_argument("--config", default=DEFAULT_CONFIG, help="Path to multiverse-repos.json")
    parser.add_argument("--output", default=DEFAULT_OUTPUT, help="Path to write SVG output")
    parser.add_argument("--cache", default=DEFAULT_CACHE, help="Path to metadata cache JSON")
    parser.add_argument("--fixture", default=None, help="Path to local JSON fixture (no network)")
    parser.add_argument("--offline", action="store_true", help="Use cache/fallback only (no network)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    config = load_and_validate_config(args.config)
    repos, synced_date = resolve_repositories(
        config=config,
        cache_path=args.cache,
        fixture_path=args.fixture,
        offline=args.offline,
    )
    svg = render_svg(config=config, repos=repos, synced_date=synced_date)
    out_parent = os.path.dirname(os.path.abspath(args.output))
    if out_parent:
        os.makedirs(out_parent, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as fh:
        fh.write(svg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
