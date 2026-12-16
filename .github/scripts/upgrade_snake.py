#!/usr/bin/env python3
"""Upgrades a Platane/snk SVG into a framed Avengers: Doomsday pixel-art viper snake."""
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
    t = t % 100.0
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


def build_shifted_keyframes(events, name: str, lag_pct: float):
    # Sample at every event timestamp + shifted timestamps for exact linear path following
    # Since s0 moves along Manhattan grid, sampling at (t - lag) on s0's timeline preserves exact corners!
    pts = []
    # Collect all critical timestamps wrapped into [0, 100)
    ts = sorted(set([0.0, 99.99] + [((e[0] + lag_pct) % 100.0) for e in events]))
    for t in ts:
        # Position of segment at time t is s0's position at (t - lag_pct)
        t_src = (t - lag_pct) % 100.0
        x, y = sample_pos(events, t_src)
        pts.append(f"{t:.2f}%{{transform:translate({x:.1f}px,{y:.1f}px)}}")
    return f"@keyframes {name}{{{''.join(pts)}}}"


def build_head_rotation_keyframes(events):
    import math
    # Compute heading angle on each segment [events[i], events[i+1]]
    segs = []
    for i in range(len(events) - 1):
        t0, x0, y0 = events[i]
        t1, x1, y1 = events[i + 1]
        dx, dy = x1 - x0, y1 - y0
        if abs(dx) + abs(dy) > 0.1 and t1 > t0:
            ang = math.degrees(math.atan2(dy, dx))
            segs.append((t0, t1, ang))
    if not segs:
        return "@keyframes headRot{0%,100%{transform:rotate(0deg)}}"

    # Unwrap angles to avoid 180 -> -180 spin-the-long-way
    kf = []
    prev_ang = segs[0][2]
    for idx, (t0, t1, ang) in enumerate(segs):
        while ang - prev_ang > 180:
            ang -= 360
        while ang - prev_ang < -180:
            ang += 360
        prev_ang = ang
        t_hold_start = min(t1, t0 + 0.08)
        if idx == 0:
            kf.append(f"0.00%{{transform:rotate({ang:.0f}deg)}}")
        else:
            kf.append(f"{t0:.2f}%{{transform:rotate({prev_saved:.0f}deg)}}")
            kf.append(f"{t_hold_start:.2f}%{{transform:rotate({ang:.0f}deg)}}")
        prev_saved = ang
    kf.append(f"100.00%{{transform:rotate({prev_saved:.0f}deg)}}")
    return f"@keyframes headRot{{{''.join(kf)}}}"


def upgrade_svg(path: str):
    svg = open(path, "r", encoding="utf-8").read()

    # Extract animation duration from .s rule (e.g. 20100ms)
    dur_m = re.search(r"\.s\{[^}]*animation:none linear (\d+ms)", svg)
    dur = dur_m.group(1) if dur_m else "20100ms"

    s0_events = parse_keyframes(svg, "s0")
    s1_events = parse_keyframes(svg, "s1")

    # Determine single-cell step lag (lag between s0 and s1)
    lag_step = 0.50
    if s0_events and s1_events:
        # Find first move time of s0 vs s1
        for (t0, x0, y0), (t1, x1, y1) in zip(s0_events, s1_events):
            pass
        # Estimate lag from first non-zero movement distance
        for i in range(len(s0_events) - 1):
            dt = s0_events[i + 1][0] - s0_events[i][0]
            dist = abs(s0_events[i + 1][1] - s0_events[i][1]) + abs(s0_events[i + 1][2] - s0_events[i][2])
            if dist >= 16 and dt > 0:
                lag_step = dt / (dist / 16.0)
                break

    # Build extra segments s4, s5, s6, s7 lagging behind s0 by 4..7 steps for a full 8-segment serpent!
    extra_kf = []
    for seg_idx in (4, 5, 6, 7):
        extra_kf.append(build_shifted_keyframes(s0_events, f"s{seg_idx}", lag_step * seg_idx))

    head_rot_kf = build_head_rotation_keyframes(s0_events)

    extra_css = (
        "".join(extra_kf)
        + head_rot_kf
        + f".s{{animation:none linear {dur} infinite}}"
        + ".s.s4{animation-name:s4}.s.s5{animation-name:s5}.s.s6{animation-name:s6}.s.s7{animation-name:s7}"
        + f".head-rot{{transform-box:fill-box;transform-origin:8px 8px;animation:headRot {dur} linear infinite}}"
        + "@keyframes tongueFlick{0%,45%,100%{transform:scaleX(1)}52%,62%{transform:scaleX(0.35)}}"
        + ".tongue{transform-box:fill-box;transform-origin:left center;animation:tongueFlick 1.4s ease-in-out infinite}"
        + ".card-title{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif;font-size:15px;font-weight:600;fill:#e2e8f0}"
        + ".card-legend{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif;font-size:11.5px;fill:#8ba393}"
    )

    # Update viewBox to frame the Doomsday Contribution Snake card cleanly
    svg = re.sub(
        r'<svg viewBox="[^"]*" width="[^"]*" height="[^"]*"',
        '<svg viewBox="-36 -74 920 256" width="920" height="256"',
        svg,
        count=1,
    )

    # Inject card background right after <style>...</style>
    card_bg = (
        '<rect x="-35" y="-73" width="918" height="254" rx="12" fill="#07120a" stroke="#1d761c" stroke-opacity="0.65" stroke-width="1.5"/>'
        '<circle cx="-12" cy="-47" r="4.5" fill="#4ade80"/>'
        '<text x="0" y="-42" class="card-title">Contribution Snake</text>'
        '<text x="720" y="154" class="card-legend">Less</text>'
        '<rect x="752" y="144" width="11" height="11" rx="2" fill="var(--c0)" stroke="#1d761c" stroke-opacity="0.35"/>'
        '<rect x="767" y="144" width="11" height="11" rx="2" fill="var(--c1)"/>'
        '<rect x="782" y="144" width="11" height="11" rx="2" fill="var(--c2)"/>'
        '<rect x="797" y="144" width="11" height="11" rx="2" fill="var(--c3)"/>'
        '<rect x="812" y="144" width="11" height="11" rx="2" fill="var(--c4)"/>'
        '<text x="830" y="154" class="card-legend">More</text>'
    )
    svg = svg.replace("</style>", extra_css + "</style>" + card_bg, 1)

    # Replace the 4 plain <rect class="s s0..s3"> circles with an 8-segment pixel-art emerald viper!
    # Tail-to-head order inside one unified glow group so segments connect seamlessly.
    pixel_snake = (
        '<g style="filter:drop-shadow(0 0 2.5px #22c55e)">'
        # Tail tip s7
        '<g class="s s7">'
        '<rect x="3" y="4" width="10" height="8" rx="3" fill="#14532d"/>'
        '<rect x="5" y="5.2" width="6" height="5.6" rx="1.5" fill="#22c55e"/>'
        '</g>'
        # Tail taper s6
        '<g class="s s6">'
        '<rect x="1.5" y="2.5" width="13" height="11" rx="3.5" fill="#14532d"/>'
        '<rect x="3.2" y="3.8" width="9.6" height="8.4" rx="2" fill="#22c55e"/>'
        '<rect x="5.5" y="5.5" width="5" height="5" rx="1" fill="#86efac"/>'
        '</g>'
        # Body s5
        '<g class="s s5">'
        '<rect x="0.2" y="1.2" width="15.6" height="13.6" rx="4" fill="#14532d"/>'
        '<rect x="1.6" y="2.5" width="12.8" height="11" rx="2.5" fill="#22c55e"/>'
        '<rect x="4.5" y="4.5" width="7" height="7" rx="1.5" fill="#166534"/>'
        '<rect x="6" y="6" width="4" height="4" rx="1" fill="#86efac"/>'
        '</g>'
        # Body s4
        '<g class="s s4">'
        '<rect x="-0.4" y="0.6" width="16.8" height="14.8" rx="4" fill="#14532d"/>'
        '<rect x="1" y="2" width="14" height="12" rx="3" fill="#4ade80"/>'
        '<rect x="4.5" y="4.5" width="7" height="7" rx="1.5" fill="#15803d"/>'
        '<rect x="6.2" y="6.2" width="3.6" height="3.6" rx="0.8" fill="#bbf7d0"/>'
        '</g>'
        # Body s3
        '<g class="s s3">'
        '<rect x="-0.6" y="0.4" width="17.2" height="15.2" rx="4.5" fill="#14532d"/>'
        '<rect x="0.8" y="1.8" width="14.4" height="12.4" rx="3" fill="#22c55e"/>'
        '<rect x="4.2" y="4.2" width="7.6" height="7.6" rx="1.5" fill="#86efac"/>'
        '<rect x="6.2" y="6.2" width="3.6" height="3.6" rx="0.8" fill="#15803d"/>'
        '</g>'
        # Body s2
        '<g class="s s2">'
        '<rect x="-0.8" y="0.2" width="17.6" height="15.6" rx="4.5" fill="#14532d"/>'
        '<rect x="0.6" y="1.6" width="14.8" height="12.8" rx="3.2" fill="#4ade80"/>'
        '<rect x="4.2" y="4.2" width="7.6" height="7.6" rx="1.5" fill="#166534"/>'
        '<rect x="6.2" y="6.2" width="3.6" height="3.6" rx="0.8" fill="#bbf7d0"/>'
        '</g>'
        # Neck s1
        '<g class="s s1">'
        '<rect x="-1" y="0" width="18" height="16" rx="4.8" fill="#14532d"/>'
        '<rect x="0.5" y="1.5" width="15" height="13" rx="3.5" fill="#22c55e"/>'
        '<rect x="4" y="4" width="8" height="8" rx="1.8" fill="#86efac"/>'
        '<rect x="6" y="6" width="4" height="4" rx="1" fill="#15803d"/>'
        '</g>'
        # Pixel-Art Viper Head s0 (rotates to face direction of travel!)
        '<g class="s s0"><g class="head-rot">'
        # Flickering red forked tongue extending forward (+x)
        '<g class="tongue">'
        '<rect x="16.5" y="7" width="5.5" height="2" fill="#ef4444"/>'
        '<rect x="21" y="4.8" width="3.2" height="2" fill="#f87171"/>'
        '<rect x="21" y="9.2" width="3.2" height="2" fill="#f87171"/>'
        '</g>'
        # Head armor / scales
        '<rect x="-1.5" y="-1.5" width="19" height="19" rx="5" fill="#14532d"/>'
        '<rect x="0" y="0" width="16.5" height="16" rx="4" fill="#22c55e"/>'
        '<rect x="1.5" y="1.8" width="13.5" height="12.4" rx="3" fill="#4ade80"/>'
        # Snout taper
        '<rect x="14" y="2.8" width="4" height="10.4" rx="2" fill="#4ade80"/>'
        # Crown dorsal scales
        '<rect x="2.5" y="5.5" width="5.5" height="5" rx="1.2" fill="#166534"/>'
        '<rect x="3.8" y="6.6" width="3.2" height="2.8" rx="0.8" fill="#bbf7d0"/>'
        # Fierce eyes (symmetrical top/bottom so rotation stays clean in all 4 directions)
        '<rect x="9.5" y="1.6" width="3.8" height="3.4" rx="0.9" fill="#050606"/>'
        '<rect x="10.4" y="2.3" width="1.5" height="1.5" fill="#fef08a"/>'
        '<rect x="9.5" y="11" width="3.8" height="3.4" rx="0.9" fill="#050606"/>'
        '<rect x="10.4" y="11.7" width="1.5" height="1.5" fill="#fef08a"/>'
        # Nostrils
        '<rect x="15.2" y="5" width="1.5" height="1.3" fill="#050606"/>'
        '<rect x="15.2" y="9.7" width="1.5" height="1.3" fill="#050606"/>'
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
