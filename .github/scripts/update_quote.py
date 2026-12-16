#!/usr/bin/env python3
"""Generates a full-width Doomsday-themed Dev Transmission quote SVG with guaranteed non-clipped layout."""
import html
import json
import os
import random
import textwrap
import urllib.request

DEV_QUOTES = [
    ("Any sufficiently advanced technology is indistinguishable from magic.", "Arthur C. Clarke"),
    ("Programs must be written for people to read, and only incidentally for machines to execute.", "Harold Abelson"),
    ("First, solve the problem. Then, write the code.", "John Johnson"),
    ("Simplicity is prerequisite for reliability.", "Edsger W. Dijkstra"),
    ("Make it work, make it right, make it fast.", "Kent Beck"),
    ("Talk is cheap. Show me the code.", "Linus Torvalds"),
    ("The best way to predict the future is to invent it.", "Alan Kay"),
    ("Code is like humor. When you have to explain it, it's bad.", "Cory House"),
    ("Controlling complexity is the essence of computer programming.", "Brian Kernighan"),
]


def fetch_quote():
    return random.choice(DEV_QUOTES)


def build_quote_svg(out_path: str):
    quote, author = fetch_quote()
    lines = textwrap.wrap(f'"{quote}"', width=76)[:3]
    line_height = 24
    text_block_h = len(lines) * line_height
    height = 68 + text_block_h
    tspans = "\n".join(
        f'    <tspan x="440" dy="{"0" if i == 0 else str(line_height)}">{html.escape(line)}</tspan>'
        for i, line in enumerate(lines)
    )
    author_y = 36 + text_block_h + 18

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 {height}" width="100%" role="img" aria-label="Dev Transmission Quote">
  <defs>
    <linearGradient id="qBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#050606" />
      <stop offset="100%" stop-color="#0c180f" />
    </linearGradient>
    <linearGradient id="qBorder" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#1D761C" stop-opacity="0.9" />
      <stop offset="50%" stop-color="#4ade80" stop-opacity="0.7" />
      <stop offset="100%" stop-color="#B07D37" stop-opacity="0.85" />
    </linearGradient>
  </defs>
  <rect x="2" y="2" width="876" height="{height - 4}" rx="12" fill="url(#qBg)" stroke="url(#qBorder)" stroke-width="1.5" />
  <rect x="18" y="18" width="4" height="{height - 36}" rx="2" fill="#4ade80" />
  <text x="440" y="38" text-anchor="middle" font-family="'Fira Code', 'JetBrains Mono', 'Segoe UI', sans-serif" font-size="16" font-style="italic" font-weight="500" fill="#86efac">
{tspans}
  </text>
  <text x="842" y="{author_y}" text-anchor="end" font-family="'Fira Code', 'JetBrains Mono', monospace" font-size="13.5" font-weight="600" fill="#B07D37">— {html.escape(author)}</text>
</svg>
"""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Wrote {out_path} ({height}px high)")


if __name__ == "__main__":
    build_quote_svg(os.path.join(os.path.dirname(__file__), "..", "..", "assets", "doomsday-quote.svg"))
