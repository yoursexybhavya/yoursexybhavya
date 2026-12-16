#!/usr/bin/env python3
"""Generates a GitHub-safe animated SVG of Marvel's Multiverse Tree matching the reference palette, shadows, and organic silhouette."""
import math
import os
import random

OUT_DEFAULT = os.path.join(os.path.dirname(__file__), "..", "..", "assets", "multiverse-tree.svg")


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def make_organic_curve(rng, x0, y0, angle, length, bend_bias=0.0):
    x3 = x0 + math.cos(angle) * length
    y3 = y0 + math.sin(angle) * length
    perp = angle + math.pi / 2.0
    w1 = (rng.uniform(-0.20, 0.20) + bend_bias) * length
    w2 = (rng.uniform(-0.22, 0.22) - bend_bias * 0.5) * length
    x1 = x0 + math.cos(angle) * length * 0.34 + math.cos(perp) * w1
    y1 = y0 + math.sin(angle) * length * 0.34 + math.sin(perp) * w1
    x2 = x0 + math.cos(angle) * length * 0.68 + math.cos(perp) * w2
    y2 = y0 + math.sin(angle) * length * 0.68 + math.sin(perp) * w2
    end_ang = math.atan2(y3 - y2, x3 - x2)
    return (x0, y0), (x1, y1), (x2, y2), (x3, y3), end_ang


def build_tree_svg(seed: int = 2026) -> str:
    rng = random.Random(seed)
    W, H = 1200, 720
    cx, base_y = 588.0, 565.0
    crown_y = 355.0

    # 1. Cosmic Nebula Backdrop (strictly sampled from reference image)
    nebula_clouds = [
        (985, 175, 340, 220, "#001848", 0.78),
        (1065, 420, 340, 260, "#000018", 0.90),
        (155, 175, 290, 210, "#003048", 0.65),
        (565, 235, 360, 200, "#006078", 0.85),
        (400, 230, 260, 165, "#007878", 0.72),
        (745, 240, 260, 165, "#006078", 0.64),
        (575, 185, 220, 145, "#009090", 0.68),
        # Upper-left subtle cosmic lilac/lavender nebula haze
        (335, 205, 165, 115, "#7e76c4", 0.28),
        (450, 130, 155, 100, "#8f8ad4", 0.22),
        # Luminous emerald mist around trunk & root base
        (588, 470, 275, 165, "#007830", 0.78),
        (430, 530, 250, 140, "#004830", 0.72),
        (750, 520, 240, 145, "#004830", 0.62),
        (220, 550, 270, 170, "#003018", 0.70),
    ]
    nebula_els = [
        f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{col}" opacity="{op:.2f}"/>'
        for x, y, rx, ry, col, op in nebula_clouds
    ]

    # Framing cosmic ink shadows (kept clear of root silhouette zone so roots remain visible!)
    dark_clouds = [
        (135, 355, 155, 115, 0.78),
        (80, 445, 130, 105, 0.86),
        (1055, 220, 215, 160, 0.84),
        (985, 585, 275, 155, 0.90),
        (840, 675, 240, 95, 0.88),
        (220, 675, 230, 95, 0.86),
    ]
    dark_cloud_els = [
        f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="#000503" opacity="{op:.2f}"/>'
        for x, y, rx, ry, op in dark_clouds
    ]

    # 2. Organic Recursive Canopy (contained cleanly inside y=55..400, x=210..960)
    glow_branches = []
    dark_branches = []
    canopy_mist_puffs = []
    foliage_clusters = []
    sparks = []

    primary_specs = [
        (-2.82, 122, 12.5, -0.08),
        (-2.52, 126, 14.5, -0.06),
        (-2.20, 114, 15.5, -0.04),
        (-1.90, 108, 16.5, -0.02),
        (-1.66, 106, 16.0, -0.01),
        (-1.46, 106, 16.0, 0.01),
        (-1.22, 108, 15.5, 0.03),
        (-0.94, 114, 14.5, 0.05),
        (-0.64, 122, 13.5, 0.06),
        (-0.34, 120, 12.0, 0.08),
    ]

    def grow_branch(x, y, angle, length, width, depth, max_depth, bend):
        p0, p1, p2, p3, end_ang = make_organic_curve(rng, x, y, angle, length, bend)
        if p3[1] < 48:
            # Softly redirect upward overshoot outward rather than flat clamping
            p3 = (p3[0], 48 + (48 - p3[1]) * 0.25)
        d_str = f"M{p0[0]:.1f},{p0[1]:.1f} C{p1[0]:.1f},{p1[1]:.1f} {p2[0]:.1f},{p2[1]:.1f} {p3[0]:.1f},{p3[1]:.1f}"

        dist_from_heart = math.hypot(p3[0] - 580, (p3[1] - 235) * 1.2)

        dark_col = "#010d09" if depth <= 2 else ("#021714" if dist_from_heart < 230 else "#010b0c")
        dark_op = 0.94 if depth <= 2 else (0.86 if depth <= 4 else 0.72)
        dark_branches.append((depth, width, d_str, dark_col, dark_op))

        if depth <= 2:
            glow_col = "#00a85c" if depth == 1 else "#00c49a"
            glow_branches.append((depth, max(1.6, width * 0.44), d_str, glow_col, 0.62))
        elif depth >= 4:
            if p3[0] < 520 and p3[1] < 255 and rng.random() < 0.36:
                gcol = "#cbbcf7"
            elif dist_from_heart < 185:
                gcol = "#b0f6c9"
            else:
                gcol = "#2ed8c4"
            glow_branches.append((depth, max(0.8, width * 0.7), d_str, gcol, 0.56))

        if depth >= 2:
            n_puffs = 2 if depth >= 4 else 1
            for _ in range(n_puffs):
                mx = p3[0] + rng.uniform(-18, 18)
                my = p3[1] + rng.uniform(-14, 14)
                if my < 395:
                    if mx < 520 and my < 255 and rng.random() < 0.40:
                        pcol = rng.choice(["#d8c8fb", "#bbb2eb", "#c5cccd"])
                        pop = rng.uniform(0.22, 0.42)
                    elif math.hypot(mx - 575, my - 215) < 170:
                        pcol = rng.choice(["#baf6c3", "#8ef2be", "#7de8d8"])
                        pop = rng.uniform(0.24, 0.44)
                    else:
                        pcol = rng.choice(["#009090", "#007878", "#22c8b8", "#007855"])
                        pop = rng.uniform(0.18, 0.38)
                    pr = rng.uniform(16, 40) if depth <= 3 else rng.uniform(10, 26)
                    canopy_mist_puffs.append((mx, my, pr, pcol, pop))

        if depth >= 3 and p3[1] < 410:
            n_leaf = rng.randint(3, 7)
            for _ in range(n_leaf):
                lx = p3[0] + rng.uniform(-24, 24)
                ly = p3[1] + rng.uniform(-16, 16)
                if 55 < lx < 1145 and 38 < ly < 425:
                    if lx < 520 and ly < 250 and rng.random() < 0.34:
                        lcol = rng.choice(["#e5d8ff", "#c7b8f5", "#c5cccd"])
                    elif math.hypot(lx - 575, ly - 220) < 175:
                        lcol = rng.choice(["#d4f8a7", "#baf6c3", "#64e8c0"])
                    else:
                        lcol = rng.choice(["#28ccb8", "#009090", "#76e8d4", "#007858"])
                    lr = rng.uniform(2.2, 5.4)
                    lop = rng.uniform(0.28, 0.62)
                    foliage_clusters.append((lx, ly, lr, lcol, lop))

        if depth >= max_depth:
            for _ in range(rng.randint(2, 4)):
                sx = p3[0] + rng.uniform(-18, 18)
                sy = p3[1] + rng.uniform(-14, 14)
                if 50 < sx < 1150 and 34 < sy < 430:
                    if sx < 520 and sy < 255 and rng.random() < 0.40:
                        scol = rng.choice(["#f0e4ff", "#d4bfff", "#ffffff"])
                    elif math.hypot(sx - 575, sy - 215) < 175:
                        scol = rng.choice(["#d4f8a7", "#baf6c3", "#f0fff5"])
                    else:
                        scol = rng.choice(["#7cf0d8", "#48d8d0", "#b0f6c9"])
                    sparks.append((sx, sy, rng.uniform(0.8, 2.2), scol))
            return

        n_kids = 3 if (depth <= 2 and rng.random() < 0.55) else 2
        spread = rng.uniform(0.32, 0.48) if depth <= 2 else rng.uniform(0.38, 0.66)
        for k in range(n_kids):
            offset = (k - (n_kids - 1) / 2.0) * spread + rng.uniform(-0.12, 0.12)
            child_ang = end_ang + offset
            if child_ang > 0.22:
                child_ang -= 0.34
            if child_ang < -math.pi - 0.22:
                child_ang += 0.34
            child_len = length * rng.uniform(0.62, 0.76)
            child_w = max(0.75, width * rng.uniform(0.56, 0.68))
            grow_branch(p3[0], p3[1], child_ang, child_len, child_w, depth + 1, max_depth, rng.uniform(-0.08, 0.08))

    for idx, (ang, ln, w, bend) in enumerate(primary_specs):
        ox = cx + (idx - 4.5) * 7.2
        oy = crown_y + abs(idx - 4.5) * 2.2
        grow_branch(ox, oy, ang, ln, w, 1, 5, bend)

    dark_branches.sort(key=lambda b: b[0])
    glow_branches.sort(key=lambda b: b[0])

    # 3. Seamless Organic Twisted Trunk (tapers smoothly into roots & boughs with zero sharp edge)
    trunk_body = (
        "M472,592 C528,522 548,458 548,388 C548,364 544,348 538,334 "
        "C564,344 612,344 638,334 "
        "C632,348 628,364 628,388 C628,458 650,522 712,592 "
        "C648,578 530,578 472,592 Z"
    )
    trunk_strands = []
    trunk_pulses = []
    for i in range(26):
        frac = (i / 25.0) - 0.5
        x_bot = cx + frac * 116 + rng.uniform(-5, 5)
        # Fan top endpoints smoothly into the left/center/right boughs
        x_top = cx + frac * 138 + rng.uniform(-6, 6)
        twist_x1 = cx - frac * 28 + rng.uniform(-7, 7)
        twist_x2 = cx + frac * 44 + rng.uniform(-7, 7)
        y_bot = 582 + abs(frac) * 14
        y_top = 335 - (0.5 - abs(frac)) * 45 + rng.uniform(-6, 6)
        d_tr = f"M{x_bot:.1f},{y_bot:.1f} C{twist_x1:.1f},495 {twist_x2:.1f},395 {x_top:.1f},{y_top:.1f}"
        core_dist = abs(frac)
        if core_dist < 0.16:
            col, sw, op = rng.choice(["#d4f8a7", "#caf399", "#b0f6c9"]), rng.uniform(2.0, 3.0), 0.88
        elif core_dist < 0.34:
            col, sw, op = rng.choice(["#30e87a", "#00b85c", "#74f09c"]), rng.uniform(1.5, 2.4), 0.72
        else:
            col, sw, op = rng.choice(["#007830", "#006030", "#009048"]), rng.uniform(1.2, 2.0), 0.55
        trunk_strands.append(
            f'<path d="{d_tr}" fill="none" stroke="{col}" stroke-width="{sw:.1f}" stroke-linecap="round" opacity="{op:.2f}"/>'
        )
        if i % 3 == 0:
            cls = "strand-flow" if i % 2 == 0 else "strand-flow-slow"
            trunk_pulses.append(
                f'<path d="{d_tr}" fill="none" stroke="#eaffd0" stroke-width="1.6" stroke-linecap="round" opacity="0.65" class="{cls}"/>'
            )

    bark_ridges = [
        "M532,575 C556,508 564,440 554,356",
        "M652,578 C626,510 616,438 624,352",
        "M562,582 C576,522 570,462 586,385",
        "M618,582 C602,520 608,452 595,375",
    ]
    bark_els = [
        f'<path d="{d}" fill="none" stroke="#02160b" stroke-width="5.2" stroke-linecap="round" opacity="0.76"/>'
        for d in bark_ridges
    ]

    # 4. Gnarled Spreading Roots (clearly silhouetted over emerald root mist)
    root_glow_paths = []
    root_dark_paths = []

    def grow_root(x, y, angle, length, width, depth):
        p0, p1, p2, p3, end_ang = make_organic_curve(rng, x, y, angle, length, rng.uniform(-0.14, 0.14))
        d_str = f"M{p0[0]:.1f},{p0[1]:.1f} C{p1[0]:.1f},{p1[1]:.1f} {p2[0]:.1f},{p2[1]:.1f} {p3[0]:.1f},{p3[1]:.1f}"
        if depth <= 2:
            root_glow_paths.append((max(1.2, width * 0.40), d_str, "#008f3d" if depth == 1 else "#45d878", 0.62))
        root_dark_paths.append((width, d_str, "#010905" if depth <= 2 else "#02140b", 0.94))
        if depth >= 3:
            return
        for k in range(2):
            off = (-0.34 if k == 0 else 0.34) + rng.uniform(-0.14, 0.14)
            c_ang = clamp(end_ang + off, 0.08, math.pi - 0.08)
            grow_root(p3[0], p3[1], c_ang, length * rng.uniform(0.62, 0.78), max(1.6, width * 0.6), depth + 1)

    root_starts = [
        (518, 560, 2.74, 98, 13.5),
        (540, 566, 2.46, 108, 14.5),
        (564, 572, 2.16, 94, 12.5),
        (586, 576, 1.72, 86, 11.5),
        (608, 574, 1.32, 94, 12.5),
        (630, 568, 0.86, 108, 14.5),
        (652, 560, 0.52, 100, 13.5),
        (672, 554, 0.32, 92, 11.5),
    ]
    for rx, ry, rang, rlen, rw in root_starts:
        grow_root(rx, ry, rang, rlen, rw, 1)

    fg_root_arches = [
        "M300,645 C368,592 432,566 506,584 C458,622 418,654 362,695",
        "M405,672 C462,608 514,592 552,608 C518,644 488,672 452,704",
        "M632,610 C678,590 740,604 824,664 C760,654 704,664 658,704",
        "M692,592 C762,564 842,592 932,650 C860,640 808,666 758,704",
    ]

    mist_puff_els = [
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{c}" opacity="{op:.2f}"/>'
        for x, y, r, c, op in canopy_mist_puffs
    ]
    foliage_els = [
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{c}" opacity="{op:.2f}"/>'
        for x, y, r, c, op in foliage_clusters
    ]
    glow_branch_els = [
        f'<path d="{d}" fill="none" stroke="{c}" stroke-width="{w:.1f}" stroke-linecap="round" opacity="{op:.2f}"/>'
        for _, w, d, c, op in glow_branches
    ]
    dark_branch_els = [
        f'<path d="{d}" fill="none" stroke="{c}" stroke-width="{w:.1f}" stroke-linecap="round" opacity="{op:.2f}"/>'
        for _, w, d, c, op in dark_branches
    ]
    root_glow_els = [
        f'<path d="{d}" fill="none" stroke="{c}" stroke-width="{w:.1f}" stroke-linecap="round" opacity="{op:.2f}"/>'
        for w, d, c, op in root_glow_paths
    ]
    root_dark_els = [
        f'<path d="{d}" fill="none" stroke="{c}" stroke-width="{w:.1f}" stroke-linecap="round" opacity="{op:.2f}"/>'
        for w, d, c, op in root_dark_paths
    ]
    fg_arch_els = [
        f'<path d="{d}" fill="none" stroke="#010704" stroke-width="11" stroke-linecap="round" opacity="0.94"/>'
        for d in fg_root_arches
    ]

    spark_els = [
        f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{sr:.1f}" fill="{scol}" class="sp sp{i % 4}"/>'
        for i, (sx, sy, sr, scol) in enumerate(sparks)
    ]

    spore_els = []
    for i in range(30):
        sx = rng.uniform(410, 765)
        sy = rng.uniform(210, 565)
        sr = rng.uniform(1.0, 2.2)
        scol = rng.choice(["#d4f8a7", "#baf6c3", "#8ef3ff", "#e8dcff"])
        spore_els.append(
            f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{sr:.1f}" fill="{scol}" class="spore sp{i % 4}"/>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Multiverse Tree">
<defs>
  <clipPath id="tree-clip"><rect x="0" y="0" width="{W}" height="{H}" rx="14" ry="14"/></clipPath>
  <filter id="nebula-blur" x="-25%" y="-25%" width="150%" height="150%">
    <feGaussianBlur stdDeviation="44"/>
  </filter>
  <filter id="puff-blur" x="-40%" y="-40%" width="180%" height="180%">
    <feGaussianBlur stdDeviation="14"/>
  </filter>
  <filter id="soft-glow" x="-30%" y="-30%" width="160%" height="160%">
    <feGaussianBlur stdDeviation="4" result="b"/>
    <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
  </filter>
  <radialGradient id="void-bg" cx="49%" cy="44%" r="68%">
    <stop offset="0%" stop-color="#05383f"/>
    <stop offset="48%" stop-color="#02141a"/>
    <stop offset="100%" stop-color="#010506"/>
  </radialGradient>
  <radialGradient id="trunk-heart-glow" cx="50%" cy="50%" r="50%">
    <stop offset="0%" stop-color="#d4f8a7" stop-opacity="0.96"/>
    <stop offset="28%" stop-color="#34eb7e" stop-opacity="0.68"/>
    <stop offset="62%" stop-color="#007830" stop-opacity="0.32"/>
    <stop offset="100%" stop-color="#003018" stop-opacity="0"/>
  </radialGradient>
  <radialGradient id="crown-heart-glow" cx="50%" cy="50%" r="50%">
    <stop offset="0%" stop-color="#baf6c3" stop-opacity="0.92"/>
    <stop offset="35%" stop-color="#48e5d0" stop-opacity="0.56"/>
    <stop offset="70%" stop-color="#007878" stop-opacity="0.24"/>
    <stop offset="100%" stop-color="#004860" stop-opacity="0"/>
  </radialGradient>
  <radialGradient id="root-base-glow" cx="50%" cy="50%" r="50%">
    <stop offset="0%" stop-color="#7ef29e" stop-opacity="0.58"/>
    <stop offset="45%" stop-color="#007830" stop-opacity="0.32"/>
    <stop offset="100%" stop-color="#001800" stop-opacity="0"/>
  </radialGradient>
  <linearGradient id="trunk-bark-grad" x1="0%" y1="100%" x2="0%" y2="0%">
    <stop offset="0%" stop-color="#02150b"/>
    <stop offset="50%" stop-color="#052f1a"/>
    <stop offset="100%" stop-color="#03211b"/>
  </linearGradient>
  <radialGradient id="vignette" cx="50%" cy="45%" r="64%">
    <stop offset="52%" stop-color="#000000" stop-opacity="0"/>
    <stop offset="100%" stop-color="#000504" stop-opacity="0.72"/>
  </radialGradient>
</defs>
<style>
  .aura-breathe{{transform-box:fill-box;transform-origin:center;animation:auraPulse 6.5s ease-in-out infinite}}
  .strand-flow{{stroke-dasharray:90 140;animation:flowUp 3.8s linear infinite}}
  .strand-flow-slow{{stroke-dasharray:65 155;animation:flowUp 5.4s linear infinite}}
  .sp{{animation:sparkTwinkle 4.6s ease-in-out infinite}}
  .sp0{{animation-delay:0s;animation-duration:3.8s}}
  .sp1{{animation-delay:1.1s;animation-duration:4.7s}}
  .sp2{{animation-delay:2.3s;animation-duration:5.4s}}
  .sp3{{animation-delay:3.2s;animation-duration:4.1s}}
  .spore{{animation:driftUp 7.5s ease-in-out infinite}}
  @keyframes auraPulse{{
    0%,100%{{opacity:0.86;transform:scale(0.98)}}
    50%{{opacity:1;transform:scale(1.04)}}
  }}
  @keyframes flowUp{{
    from{{stroke-dashoffset:0}}
    to{{stroke-dashoffset:230}}
  }}
  @keyframes sparkTwinkle{{
    0%,100%{{opacity:0.35}}
    50%{{opacity:1}}
  }}
  @keyframes driftUp{{
    0%,100%{{opacity:0.25;transform:translateY(6px)}}
    50%{{opacity:0.95;transform:translateY(-10px)}}
  }}
  @media (prefers-reduced-motion:reduce){{
    .aura-breathe,.strand-flow,.strand-flow-slow,.sp,.spore{{animation:none!important;opacity:0.85!important;transform:none!important}}
  }}
</style>

<g clip-path="url(#tree-clip)">
  <!-- 1. Cosmic Void & Sampled Nebula -->
  <rect width="{W}" height="{H}" fill="url(#void-bg)"/>
  <g filter="url(#nebula-blur)">
    {''.join(nebula_els)}
  </g>

  <!-- 2. Luminous Canopy, Trunk Heart & Root Mist Glow -->
  <g class="aura-breathe">
    <ellipse cx="565" cy="230" rx="215" ry="155" fill="url(#crown-heart-glow)"/>
    <ellipse cx="590" cy="465" rx="140" ry="145" fill="url(#trunk-heart-glow)"/>
    <ellipse cx="588" cy="595" rx="240" ry="90" fill="url(#root-base-glow)"/>
  </g>

  <!-- 3. Lush Volumetric Canopy Foliage & Dappled Clusters -->
  <g filter="url(#puff-blur)">
    {''.join(mist_puff_els)}
  </g>
  <g opacity="0.88">
    {''.join(foliage_els)}
  </g>

  <!-- 4. Backlit Luminous Branch Veins & Twigs -->
  <g filter="url(#soft-glow)">
    {''.join(glow_branch_els)}
  </g>

  <!-- 5. Seamless Twisted Organic Trunk & Continuous Woven Emerald Strands -->
  <path d="{trunk_body}" fill="url(#trunk-bark-grad)" opacity="0.90"/>
  <g filter="url(#soft-glow)">
    {''.join(trunk_strands)}
    {''.join(trunk_pulses)}
  </g>
  {''.join(bark_els)}

  <!-- 6. Foreground Dark Silhouette Branches -->
  {''.join(dark_branch_els)}

  <!-- 7. Gnarled Spreading Roots Over Luminous Emerald Mist -->
  <g filter="url(#soft-glow)">
    {''.join(root_glow_els)}
  </g>
  {''.join(root_dark_els)}
  {''.join(fg_arch_els)}

  <!-- 8. Dark Framing Ink Shadows -->
  <g filter="url(#nebula-blur)">
    {''.join(dark_cloud_els)}
  </g>

  <!-- 9. Twinkling Canopy Sparks & Drifting Spores -->
  <g filter="url(#soft-glow)">
    {''.join(spark_els)}
    {''.join(spore_els)}
  </g>

  <!-- Subtle Vignette & Rim -->
  <rect width="{W}" height="{H}" fill="url(#vignette)"/>
  <rect x="1" y="1" width="{W-2}" height="{H-2}" rx="13" fill="none" stroke="#007855" stroke-opacity="0.35" stroke-width="1.5"/>
</g>
</svg>
"""


if __name__ == "__main__":
    svg = build_tree_svg()
    os.makedirs(os.path.dirname(OUT_DEFAULT), exist_ok=True)
    with open(OUT_DEFAULT, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Wrote {OUT_DEFAULT} ({len(svg)} bytes)")
