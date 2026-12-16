#!/usr/bin/env python3
"""Generates minimal Doomsday SVG section dividers and project cards to eliminate plain HTML text."""
import html
import os

ASSETS = os.path.join(os.path.dirname(__file__), "..", "..", "assets")
os.makedirs(ASSETS, exist_ok=True)


def make_divider(filename: str, label: str):
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 28" width="100%" role="img" aria-label="{html.escape(label)}">
  <defs>
    <linearGradient id="lGrad" gradientUnits="userSpaceOnUse" x1="20" y1="0" x2="345" y2="0">
      <stop offset="0%" stop-color="#1D761C" stop-opacity="0" />
      <stop offset="100%" stop-color="#1D761C" stop-opacity="0.85" />
    </linearGradient>
    <linearGradient id="rGrad" gradientUnits="userSpaceOnUse" x1="535" y1="0" x2="860" y2="0">
      <stop offset="0%" stop-color="#1D761C" stop-opacity="0.85" />
      <stop offset="100%" stop-color="#1D761C" stop-opacity="0" />
    </linearGradient>
  </defs>
  <line x1="20" y1="14" x2="345" y2="14" stroke="url(#lGrad)" stroke-width="1.2" />
  <rect x="355" y="4" width="170" height="20" rx="10" fill="#07120a" stroke="#1D761C" stroke-opacity="0.7" stroke-width="1" />
  <circle cx="371" cy="14" r="2.6" fill="#4ade80" />
  <text x="444" y="18" text-anchor="middle" font-family="'Fira Code', 'JetBrains Mono', monospace" font-size="10.5" font-weight="700" letter-spacing="2.2" fill="#DBD8CC">{html.escape(label)}</text>
  <line x1="535" y1="14" x2="860" y2="14" stroke="url(#rGrad)" stroke-width="1.2" />
</svg>
"""
    p = os.path.join(ASSETS, filename)
    open(p, "w", encoding="utf-8").write(svg)


def make_project_card(filename: str, title: str, tag: str, line1: str, line2: str, stack: list[str]):
    # 430x172 crisp card matching bhavya-terminal.svg & doomsday-quote.svg
    pills = []
    px = 24
    for s in stack:
        w = max(56, len(s) * 7.6 + 18)
        pills.append(
            f'<rect x="{px}" y="128" width="{w:.0f}" height="22" rx="5" fill="#0d1f12" stroke="#1D761C" stroke-opacity="0.8" stroke-width="1"/>'
            f'<text x="{px + w/2:.1f}" y="142.5" text-anchor="middle" font-family="\'Fira Code\', monospace" font-size="10.5" font-weight="600" fill="#86efac">{html.escape(s)}</text>'
        )
        px += int(w) + 8

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 430 172" width="100%" role="img" aria-label="{html.escape(title)}">
  <defs>
    <linearGradient id="cBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#050606" />
      <stop offset="100%" stop-color="#0c180f" />
    </linearGradient>
    <linearGradient id="cBdr" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#1D761C" stop-opacity="0.95" />
      <stop offset="55%" stop-color="#4ade80" stop-opacity="0.55" />
      <stop offset="100%" stop-color="#B07D37" stop-opacity="0.85" />
    </linearGradient>
  </defs>
  <rect x="2" y="2" width="426" height="168" rx="12" fill="url(#cBg)" stroke="url(#cBdr)" stroke-width="1.5" />
  <rect x="18" y="20" width="3.5" height="22" rx="1.75" fill="#4ade80" />
  <text x="30" y="36" font-family="'Fira Code', 'JetBrains Mono', 'Segoe UI', monospace" font-size="15.5" font-weight="700" fill="#f0fdf4">{html.escape(title)}</text>
  <rect x="326" y="20" width="82" height="22" rx="6" fill="#171208" stroke="#B07D37" stroke-opacity="0.85" stroke-width="1" />
  <text x="367" y="34.5" text-anchor="middle" font-family="'Fira Code', monospace" font-size="10" font-weight="700" fill="#fbbf24">{html.escape(tag)}</text>
  <text x="24" y="72" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" font-size="13" fill="#DBD8CC">{html.escape(line1)}</text>
  <text x="24" y="93" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" font-size="13" fill="#9ca3af">{html.escape(line2)}</text>
  {''.join(pills)}
  <text x="406" y="143" text-anchor="end" font-family="'Fira Code', monospace" font-size="11" font-weight="700" fill="#4ade80">REPO →</text>
</svg>
"""
    p = os.path.join(ASSETS, filename)
    open(p, "w", encoding="utf-8").write(svg)


if __name__ == "__main__":
    make_divider("sec-terminal.svg", "TERMINAL")
    make_divider("sec-projects.svg", "PROJECTS")
    make_divider("sec-stack.svg", "STACK")
    make_divider("sec-telemetry.svg", "TELEMETRY")
    make_divider("sec-snake.svg", "ACTIVITY")
    make_divider("sec-quote.svg", "TRANSMISSION")
    make_project_card(
        "card-smriti-sathi.svg",
        "SMRITI SATHI",
        "SIH26003",
        "AI cognitive gaming & memory assistance platform",
        "for dementia patients with adaptive caregiver sync.",
        ["TypeScript", "React", "AI / ML"],
    )
    make_project_card(
        "card-campus-finder.svg",
        "CAMPUS ROOM FINDER",
        "LIVE NAV",
        "Real-time classroom availability & indoor campus",
        "wayfinding system engineered for students & faculty.",
        ["TypeScript", "Next.js", "Full-Stack"],
    )
    print("Generated all Doomsday dividers and project cards")
