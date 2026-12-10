#!/usr/bin/env python3
"""Check that every internal link in the generated site resolves to a file.

Covers the three link shapes this site actually uses:
  /post/<slug>.html   /page/<name>/   /course/<name>/...
Also verifies that every post listed in the migrated api dump has a page,
so a silent render failure cannot pass as "build succeeded".
"""
import json
import os
import re
import sys
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUB = os.path.join(ROOT, "public")

LINK_RE = re.compile(r'(?:href|src)="([^"#]+)(?:#[^"]*)?"')


def walk_html():
    for base, _, files in os.walk(PUB):
        for f in files:
            if f.endswith(".html"):
                yield os.path.join(base, f)


def resolve(url_path: str):
    p = urllib.parse.unquote(url_path.split("?")[0])
    if not p.startswith("/"):
        return None
    target = os.path.join(PUB, p.lstrip("/"))
    if p.endswith("/"):
        target = os.path.join(target, "index.html")
    return target


def main() -> int:
    missing = {}
    total = 0
    for f in walk_html():
        html = open(f, encoding="utf-8", errors="ignore").read()
        for m in LINK_RE.finditer(html):
            href = m.group(1)
            if href.startswith(("http://", "https://", "//", "mailto:", "javascript:", "data:")):
                continue
            if not href.startswith("/"):
                continue
            total += 1
            t = resolve(href)
            if t and not os.path.exists(t):
                missing.setdefault(href, []).append(os.path.relpath(f, PUB))

    # posts must all exist
    report = os.path.join(ROOT, "tools", "migrate-report.json")
    post_missing = []
    if os.path.exists(report):
        data = json.load(open(report, encoding="utf-8"))
        for p in data["posts"]:
            f = os.path.join(PUB, "post", p["slug"] + ".html")
            if not os.path.exists(f) or os.path.getsize(f) < 5000:
                post_missing.append(p["slug"])

    print("internal links checked:", total)
    print("broken:", len(missing))
    for href, pages in sorted(missing.items())[:40]:
        print("  %-55s <- %s" % (href, ", ".join(sorted(set(pages))[:3])))
    print("posts missing/undersized:", post_missing or "none")
    return 1 if missing or post_missing else 0


if __name__ == "__main__":
    sys.exit(main())
