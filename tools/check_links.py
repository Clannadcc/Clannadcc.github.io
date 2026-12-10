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

# 旧家目录白名单只维护在 migrate.py 一处，避免两边各写一份而漂移
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from migrate import LEGACY_HOMES  # noqa: E402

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

    # 源码路径审计：不只看链接，还要看正文里引用的本机路径是否漏改。
    # 旧家目录残留直接判失败；~/git 相对写法只统计不阻断（风格取舍未定）。
    legacy_re = re.compile(r"/Users/(?:%s)\b" % "|".join(map(re.escape, LEGACY_HOMES)))
    rel_re = re.compile(r"~/git/[A-Za-z0-9_/.-]*")
    old_hits, rel_hits, old_files = 0, 0, []
    for base, _, files in os.walk(PUB):
        for name in files:
            f = os.path.join(base, name)
            try:
                with open(f, encoding="utf-8", errors="ignore") as fh:
                    text = fh.read()
            except OSError:
                continue
            n = len(legacy_re.findall(text))
            if n:
                old_hits += n
                old_files.append(os.path.relpath(f, PUB))
            rel_hits += len(rel_re.findall(text))

    print("旧家目录残留:", old_hits)
    for f in old_files[:10]:
        print("  <- %s" % f)
    print("~/git 相对写法:", rel_hits, "处（不阻断）")

    return 1 if missing or post_missing or old_hits else 0


if __name__ == "__main__":
    sys.exit(main())
