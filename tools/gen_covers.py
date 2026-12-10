#!/usr/bin/env python3
"""Generate the abstract cover images used by Butterfly cards.

Covers are produced from a palette table instead of being hand-drawn, so adding a
new colour variant is a one-line change.
"""
import os

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "source", "img")

PALETTE = [
    ("cover-1", "#0f2027", "#203a43", "#24c6dc"),
    ("cover-2", "#1a1a2e", "#16213e", "#5433ff"),
    ("cover-3", "#12100e", "#2b1d3a", "#ff0099"),
    ("cover-4", "#0b1d26", "#12324a", "#00d2ff"),
    ("cover-5", "#1b1b1b", "#2d3e50", "#f7971e"),
]

TEMPLATE = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 420" preserveAspectRatio="xMidYMid slice">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{c1}"/>
      <stop offset="60%" stop-color="{c2}"/>
      <stop offset="100%" stop-color="{c1}"/>
    </linearGradient>
    <radialGradient id="glow" cx="0.75" cy="0.2" r="0.7">
      <stop offset="0%" stop-color="{c3}" stop-opacity="0.55"/>
      <stop offset="100%" stop-color="{c3}" stop-opacity="0"/>
    </radialGradient>
    <pattern id="dots" width="26" height="26" patternUnits="userSpaceOnUse">
      <circle cx="1.5" cy="1.5" r="1.4" fill="#ffffff" fill-opacity="0.09"/>
    </pattern>
  </defs>
  <rect width="800" height="420" fill="url(#bg)"/>
  <rect width="800" height="420" fill="url(#glow)"/>
  <rect width="800" height="420" fill="url(#dots)"/>
  <g fill="none" stroke="{c3}" stroke-opacity="0.35" stroke-width="1.6">
    <path d="M60 330 H240 L300 270 H520 L580 210 H740"/>
    <path d="M60 130 H180 L250 200 H430 L500 150 H740" stroke-opacity="0.2"/>
  </g>
  <g fill="{c3}" fill-opacity="0.9">
    <rect x="236" y="326" width="8" height="8" rx="2"/>
    <rect x="296" y="266" width="8" height="8" rx="2"/>
    <rect x="576" y="206" width="8" height="8" rx="2"/>
    <rect x="246" y="196" width="6" height="6" rx="2" fill-opacity="0.6"/>
  </g>
</svg>
"""


def main() -> None:
    for name, c1, c2, c3 in PALETTE:
        path = os.path.join(OUT, name + ".svg")
        with open(path, "w", encoding="utf-8") as f:
            f.write(TEMPLATE.format(c1=c1, c2=c2, c3=c3))
        print("wrote", path)


if __name__ == "__main__":
    main()
