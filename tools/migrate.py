#!/usr/bin/env python3
"""Migrate existing COOLMSF.github.io content (aurora/hexo SPA output) back into
Hexo source files. All structural facts (titles, dates, categories, tags, body)
are read from the published api/*.json, nothing is transcribed by hand.

Usage: python3 tools/migrate.py --src /Users/clannad/git/blog --dst /Users/clannad/git/hexo
"""
import argparse
import json
import os
import re
import shutil
from datetime import datetime, timedelta, timezone

CST = timezone(timedelta(hours=8))

# aurora 的输出里有几个 URL 只在那个主题下存在；butterfly 没有对应的路由，
# 迁移时统一改写，避免留下死链（校验脚本 tools/check_links.py 会复查）
LINK_REWRITE = {
    "/post/": "/",  # aurora 的文章列表页；butterfly 的列表就是首页
}
# 这些页面由本仓库自己维护，不用线上版本覆盖
SKIP_PAGES = {"about"}


def rewrite_links(html: str) -> str:
    for old, new in LINK_REWRITE.items():
        html = html.replace('href="%s"' % old, 'href="%s"' % new)
    return html


def yq(s: str) -> str:
    """Emit a YAML-safe double quoted scalar (JSON string is valid YAML)."""
    return json.dumps(s, ensure_ascii=False)


def fmt_date(iso: str) -> str:
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(CST)
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def load_articles(src: str):
    out = []
    d = os.path.join(src, "api", "articles")
    for name in sorted(os.listdir(d)):
        if not name.endswith(".json") or name.endswith(".html.json"):
            continue
        with open(os.path.join(d, name), encoding="utf-8") as f:
            a = json.load(f)
        if a.get("slug"):
            out.append(a)
    return out


def load_pages(src: str):
    out = []
    d = os.path.join(src, "api", "pages")
    for name in sorted(os.listdir(d)):
        p = os.path.join(d, name, "index.json")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                out.append((name, json.load(f)))
    return out


def build_post(a: dict) -> str:
    cats = [c["name"] for c in a.get("categories") or []]
    tags = [t["name"] for t in a.get("tags") or []]
    lines = ["---", "title: " + yq(a["title"]), "date: " + fmt_date(a["date"])]
    if a.get("updated"):
        lines.append("updated: " + fmt_date(a["updated"]))
    if cats:
        # aurora stores a flat list; the last entry is the leaf, order is parent-first
        lines.append("categories:")
        lines.append("  - [" + ", ".join(yq(c) for c in cats) + "]")
    if tags:
        lines.append("tags:")
        for t in tags:
            lines.append("  - " + yq(t))
    lines.append("comments: %s" % ("true" if a.get("comments") else "false"))
    lines.append("---")
    body = rewrite_links(a.get("content") or "")
    # the mermaid demo post uses <pre class="mermaid">; load mermaid only on that page
    if 'class="mermaid"' in body:
        body += (
            '\n<script src="/mermaid/mermaid.min.js"></script>\n'
            "<script>mermaid.initialize({startOnLoad:true,theme:'default',"
            "flowchart:{useMaxWidth:false,htmlLabels:true}});</script>\n"
        )
    return "\n".join(lines) + "\n\n" + body + "\n"


def build_page(name: str, p: dict) -> str:
    title = p.get("title") or name
    lines = [
        "---",
        "title: " + yq(title),
        "date: " + fmt_date(p["date"]) if p.get("date") else "date: 2026-01-01 00:00:00",
        "permalink: page/%s/" % name,
        "---",
        "",
    ]
    return "\n".join(lines) + "\n" + rewrite_links(p.get("content") or "") + "\n"


def copy_tree(src: str, dst: str) -> None:
    if not os.path.exists(src):
        print("  skip (missing):", src)
        return
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--dst", required=True)
    args = ap.parse_args()
    src, dst = args.src, args.dst
    source = os.path.join(dst, "source")

    posts = load_articles(src)
    for a in posts:
        slug = a["slug"]
        write(os.path.join(source, "_posts", slug + ".md"), build_post(a))
    print("posts:", len(posts))

    pages = load_pages(src)
    for name, p in pages:
        if name in SKIP_PAGES:
            print("  keep local page:", name)
            continue
        write(os.path.join(source, name, "index.md"), build_page(name, p))
    print("pages:", len(pages), [n for n, _ in pages])

    # static interactive course sites -> served verbatim (skip_render: course/**)
    copy_tree(os.path.join(src, "course"), os.path.join(source, "course"))
    copy_tree(os.path.join(src, "mermaid"), os.path.join(source, "mermaid"))
    copy_tree(os.path.join(src, "icons"), os.path.join(source, "icons"))
    copy_tree(os.path.join(src, "data"), os.path.join(source, "data"))
    if os.path.exists(os.path.join(src, "favicon.ico")):
        shutil.copy(os.path.join(src, "favicon.ico"), os.path.join(source, "favicon.ico"))

    # report of what exists, so the site map can be verified instead of guessed
    report = {
        "posts": [
            {
                "slug": a["slug"],
                "title": a["title"],
                "date": fmt_date(a["date"]),
                "categories": [c["name"] for c in a.get("categories") or []],
                "tags": [t["name"] for t in a.get("tags") or []],
                "chars": len(a.get("content") or ""),
            }
            for a in posts
        ],
        "pages": [{"name": n, "title": p.get("title")} for n, p in pages],
        "courses": sorted(
            os.listdir(os.path.join(source, "course"))
        ) if os.path.isdir(os.path.join(source, "course")) else [],
    }
    write(os.path.join(dst, "tools", "migrate-report.json"), json.dumps(report, ensure_ascii=False, indent=1))
    print("courses:", len(report["courses"]))


if __name__ == "__main__":
    main()
