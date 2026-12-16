#!/usr/bin/env python3
"""Upgrades Platane/snk's 4 snake rects (s0..s3) into a pixel-art Doomsday viper while preserving exact snk keyframes and layout."""
import math
import re
import sys


def parse_keyframes(css: str, name: str):
    start_marker = f"@keyframes {name}{{"
    idx = css.find(start_marker)
    if idx == -1:
        return []
    i = idx + len(start_marker)
    depth = 1
    while i < len(css) and depth > 0:
        if css[i] == "{":
            depth += 1
        elif css[i] == "}":
            depth -= 1
        i += 1
    body = css[idx + len(start_marker) : i - 1]
    events = []
    for m in re.finditer(r"([0-9.,%]+)\{transform:translate\((-?[0-9.]+)px,(-?[0-9.]+)px\)\}", body):
        pcts = [float(p.rstrip("%")) for p in m.group(1).split(",") if p.strip()]
        x, y = float(m.group(2)), float(m.group(3))
        for p in pcts:
            events.append((p, x, y))
    events.sort(key=lambda e: e[0])
    return events


def sample_pos(events, t: float):
    if not events:
        return 0.0, 0.0
    if t <= events[0][0]:
        return events[0][1], events[0][2]
    for i in range(len(events) - 1):
        t0, x0, y0 = events[i]
        t1, x1, y1 = events[i + 1]
        if t0 <= t <= t1:
            if t1 == t0:
                return x1, y1
            f = (t - t0) / (t1 - t0)
            return x0 + (x1 - x0) * f, y0 + (y1 - y0) * f
    return events[-1][1], events[-1][2]


def build_head_rotation_keyframes(s0_events, s1_events):
    """Derives exact forward angle from neck->head vector (s0 - s1) so head never faces its own body."""
    # Sample at midpoints of every s0 segment where s0 and s1 are aligned on an axis
    samples = []
    for i in range(len(s0_events) - 1):
        t0, x0, y0 = s0_events[i]
        t1, x1, y1 = s0_events[i + 1]
        if t1 <= t0 + 0.01:
            continue
        dx = x1 - x0
        dy = y1 - y0
        if abs(dx) + abs(dy) < 0.1:
            # Stationary pause: sample s0 - s1 at midpoint
            tm = (t0 + t1) * 0.5
            hx, hy = sample_pos(s0_events, tm)
            nx, ny = sample_pos(s1_events, tm)
            vdx, vdy = hx - nx, hy - ny
            if abs(vdx) + abs(vdy) > 0.1:
                ang = math.degrees(math.atan2(vdy, vdx))
                samples.append((t0, t1, ang))
        else:
            ang = math.degrees(math.atan2(dy, dx))
            samples.append((t0, t1, ang))

    if not samples:
        return "@keyframes headRot{0%,100%{transform:rotate(0deg)}}"

    kf = []
    prev_ang = samples[0][2]
    prev_saved = prev_ang
    for idx, (t0, t1, ang) in enumerate(samples):
        while ang - prev_ang > 180:
            ang -= 360
        while ang - prev_ang < -180:
            ang += 360
        prev_ang = ang
        t_hold = min(t1, t0 + 0.08)
        if idx == 0:
            kf.append(f"0.00%{{transform:rotate({ang:.0f}deg)}}")
        else:
            kf.append(f"{t0:.2f}%{{transform:rotate({prev_saved:.0f}deg)}}")
            kf.append(f"{t_hold:.2f}%{{transform:rotate({ang:.0f}deg)}}")
        prev_saved = ang
    kf.append(f"100.00%{{transform:rotate({prev_saved:.0f}deg)}}")
    return f"@keyframes headRot{{{''.join(kf)}}}"


def upgrade_svg(path: str):
    svg = open(path, "r", encoding="utf-8").read()

    # Make empty contribution cells clearly visible against #0d1117 dark GitHub background
    svg = svg.replace("--ce:#0b140d;--c0:#0b140d;", "--ce:#112316;--c0:#112316;")
    svg = svg.replace("--cb:#1b1f230a;", "--cb:#22c55e18;")

    dur_m = re.search(r"\.s\{[^}]*animation:none linear (\d+ms)", svg)
    dur = dur_m.group(1) if dur_m else "20100ms"

    s0_events = parse_keyframes(svg, "s0")
    s1_events = parse_keyframes(svg, "s1")
    head_rot_kf = build_head_rotation_keyframes(s0_events, s1_events)

    extra_css = (
        head_rot_kf
        + f".head-rot{{transform-box:fill-box;transform-origin:8px 8px;animation:headRot {dur} linear infinite}}"
        + "@keyframes tongueFlick{0%,45%,100%{transform:scaleX(1)}52%,62%{transform:scaleX(0.35)}}"
        + ".tongue{transform-box:fill-box;transform-origin:left center;animation:tongueFlick 1.3s ease-in-out infinite}"
    )
    svg = svg.replace("</style>", extra_css + "</style>", 1)

    # Replace ONLY the 4 exact s0..s3 elements (preserving exact Platane/snk movement & zero self-collision!)
    # Draw tail (s3) -> body (s2) -> neck (s1) -> rotating head (s0) so head always paints on top.
    pixel_snake = (
        '<g style="filter:drop-shadow(0 0 2px #22c55e)">'
        # Tail tip (s3)
        '<g class="s s3">'
        '<rect x="2.5" y="2.5" width="11" height="11" rx="3.5" fill="#14532d"/>'
        '<rect x="4" y="4" width="8" height="8" rx="2" fill="#22c55e"/>'
        '<rect x="5.8" y="5.8" width="4.4" height="4.4" rx="1" fill="#86efac"/>'
        '</g>'
        # Mid-body (s2)
        '<g class="s s2">'
        '<rect x="0.8" y="0.8" width="14.4" height="14.4" rx="4" fill="#14532d"/>'
        '<rect x="2.2" y="2.2" width="11.6" height="11.6" rx="2.8" fill="#4ade80"/>'
        '<rect x="4.8" y="4.8" width="6.4" height="6.4" rx="1.4" fill="#166534"/>'
        '<rect x="6.4" y="6.4" width="3.2" height="3.2" rx="0.8" fill="#bbf7d0"/>'
        '</g>'
        # Neck (s1)
        '<g class="s s1">'
        '<rect x="0.2" y="0.2" width="15.6" height="15.6" rx="4.4" fill="#14532d"/>'
        '<rect x="1.6" y="1.6" width="12.8" height="12.8" rx="3.2" fill="#22c55e"/>'
        '<rect x="4.2" y="4.2" width="7.6" height="7.6" rx="1.6" fill="#86efac"/>'
        '<rect x="6" y="6" width="4" height="4" rx="1" fill="#15803d"/>'
        '</g>'
        # Pixel-Art Viper Head (s0, rotates to face travel direction)
        '<g class="s s0"><g class="head-rot">'
        '<g class="tongue">'
        '<rect x="16" y="7" width="5" height="2" fill="#ef4444"/>'
        '<rect x="20" y="5" width="3" height="1.8" fill="#f87171"/>'
        '<rect x="20" y="9.2" width="3" height="1.8" fill="#f87171"/>'
        '</g>'
        '<rect x="-1" y="-1" width="18" height="18" rx="4.8" fill="#14532d"/>'
        '<rect x="0.4" y="0.4" width="15.6" height="15.2" rx="3.8" fill="#22c55e"/>'
        '<rect x="1.8" y="2" width="12.8" height="12" rx="2.8" fill="#4ade80"/>'
        '<rect x="13.5" y="3" width="3.8" height="10" rx="1.8" fill="#4ade80"/>'
        '<rect x="2.8" y="5.6" width="5" height="4.8" rx="1.1" fill="#166534"/>'
        '<rect x="3.8" y="6.6" width="3" height="2.8" rx="0.7" fill="#bbf7d0"/>'
        '<rect x="9.4" y="1.8" width="3.6" height="3.2" rx="0.8" fill="#050606"/>'
        '<rect x="10.2" y="2.4" width="1.4" height="1.4" fill="#fef08a"/>'
        '<rect x="9.4" y="11" width="3.6" height="3.2" rx="0.8" fill="#050606"/>'
        '<rect x="10.2" y="11.6" width="1.4" height="1.4" fill="#fef08a"/>'
        '<rect x="14.8" y="5.1" width="1.4" height="1.2" fill="#050606"/>'
        '<rect x="14.8" y="9.7" width="1.4" height="1.2" fill="#050606"/>'
        '</g></g></g>'
    )

    svg = re.sub(
        r'<rect class="s s0"[^>]*/>.*?<rect class="s s3"[^>]*/>',
        pixel_snake,
        svg,
        flags=re.DOTALL,
    )

    with open(path, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Upgraded {path} ({len(svg)} bytes)")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        upgrade_svg(p)
