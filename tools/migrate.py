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

# 站点换名（COOLMSF -> Clannadcc）后，旧站名在正文、页脚、课程页里还大量存在。
# 统一在这里做替换，保证每次构建产物都是新站名，而不是靠手工改 source/。
# 顺序有意义：先换完整域名，再换裸名字，避免剩下的残缺字符串。
RENAME = [
    ("coolmsf.github.io", "clannadcc.github.io"),
    ("COOLMSF.github.io", "Clannadcc.github.io"),
    ("github.com/COOLMSF", "github.com/Clannadcc"),
    ("coolmsf", "clannadcc"),
    ("COOLMSF", "Clannadcc"),
    ("coolder", "clannadcc"),
]

# 正文里的 /Users/<名字>/git/... 表达的是"源码克隆在哪"，属于技术事实。
# 但旧站数据里的家目录段是账号名重复写了一遍（coolder + coolder），对应的目录
# 从来不存在，所以统一纠正为本机真实路径 /Users/<当前用户>/git。
#
# 早先的实现是 r"/Users/[A-Za-z0-9_]+(?:/?[Gg]it)"，也就是"换掉任何人的家目录"。
# 那样会误伤正文里引用的第三方路径（快照里就有一条上游 mermaid 的
# /Users/ashishj/projects/...，只是不含 /git 才躲过去），而且不做任何记录，
# 到底是"改对了"还是"没命中"看不出来。现在只认已知的旧家目录段。
#
# 实测证据（全快照 grep -ra，含二进制）：
#   /Users/cooldercoolder/git  21 处
#   /Users/cooldercoolder/Git   1 处   （只有大小写差异，斜杠始终存在）
#   分布在 18 个文件：api/ 12 处，course/ 6 处，另有 search.json / PROMPT.md
# 所以不保留"可缺斜杠"的宽松分支——那是凭想象加的，数据里没有这种写法。
LEGACY_HOMES = ("cooldercoolder",)

# 取当前用户的家目录名（/Users/clannad -> clannad），与真实本地路径一致
CURRENT_HOME = os.path.basename(os.path.expanduser("~"))

_LEGACY_PATH_RE = re.compile(
    r"/Users/(?:%s)/[Gg]it\b" % "|".join(map(re.escape, LEGACY_HOMES))
)
_CANONICAL_GIT = "/Users/%s/git" % CURRENT_HOME

# 已知豁免：这些家目录不是旧账号，属于第三方产物的原始构建路径，改了反而失真。
# 快照里 mermaid/mermaid.min.js.map 记着上游作者的
# /Users/ashishj/projects/mermaid/node_modules/...，是 mermaid 官方包自带的
# source map 元数据，不影响页面渲染，也不代表本站的源码位置。
EXEMPT_HOMES = {
    "ashishj": "mermaid 上游 source map 的构建机路径，非本站内容",
}

# ~/git/... 是家目录相对写法，语义上等价于 /Users/<当前用户>/git/...。
# 是否统一成绝对路径属于内容风格取舍，默认不动，但必须统计出来——
# 这一轮就是因为它不在任何正则里，漏了 96 处都没人发现。
RELATIVE_GIT_RE = re.compile(r"~/git/[A-Za-z0-9_/.-]*")

# 归一化命中计数，供构建日志核对（0 或异常放大都说明快照变了，值得看一眼）
PATH_HITS = {"paths": 0, "relative": 0}

# 做文本替换的文件类型白名单，二进制（图片、字体）原样跳过，避免把字节改坏。
# .map 也要包含：source map 是纯文本，里面记的是构建机上的绝对路径
# （快照里 mermaid.min.js.map 就带着上游作者的家目录），漏掉就会悄悄放过。
TEXT_EXT = {".html", ".htm", ".js", ".json", ".css", ".svg", ".txt", ".md",
            ".py", ".sh", ".yml", ".yaml", ".map"}


def rename_site(text: str) -> str:
    # 先把本地克隆路径归一化，再跑站名替换。顺序反了会被 RENAME 里的
    # coolder -> clannadcc 命中前半段，留下 coolderclannadcc 这种半截字符串。
    text, n = _LEGACY_PATH_RE.subn(_CANONICAL_GIT, text)
    PATH_HITS["paths"] += n
    PATH_HITS["relative"] += len(RELATIVE_GIT_RE.findall(text))
    for old, new in RENAME:
        text = text.replace(old, new)
    return text


def audit_paths(root: str) -> int:
    """对产物反向扫一遍，返回必须修的问题数。

    替换是静默的：快照换一份、路径换个写法，正则不命中也不报错，线上就会留下
    指向别人机器的路径。所以这里不依赖白名单，而是**扫描所有文件**（含二进制，
    用 errors='ignore' 解码），找 /Users/ 前缀，再分类：

      旧家目录残留   -> 计入返回值，main 里 SystemExit(1)
      外部家目录     -> 命中 EXEMPT_HOMES 的静默跳过，其余只提示不阻断
                        （可能是正文里正当引用的第三方路径）
      ~/git 相对写法 -> 只统计条数，不阻断（是否统一由内容策略决定）
    """
    legacy, foreign, relative = {}, {}, {}
    legacy_re = re.compile(r"/Users/(?:%s)\b" % "|".join(map(re.escape, LEGACY_HOMES)))
    any_home_re = re.compile(r"/Users/([A-Za-z0-9_.-]+)")

    for base, _, files in os.walk(root):
        for name in files:
            path = os.path.join(base, name)
            try:
                # 不按扩展名过滤：二进制里的字符串同样算残留
                with open(path, encoding="utf-8", errors="ignore") as f:
                    text = f.read()
            except OSError:
                continue

            n = len(legacy_re.findall(text))
            if n:
                legacy[path] = n
            rel = relative.get(path, 0) + len(RELATIVE_GIT_RE.findall(text))
            if rel:
                relative[path] = rel
            for home in set(any_home_re.findall(text)):
                if home != CURRENT_HOME and home not in EXEMPT_HOMES:
                    foreign.setdefault(home, set()).add(path)

    for path, n in sorted(legacy.items()):
        print("  !! 旧家目录残留 %d 处: %s" % (n, path))
    for home, paths in sorted(foreign.items()):
        print("  提示: 外部家目录 /Users/%s/ 出现在 %d 个文件（非本项目路径，仅供确认）"
              % (home, len(paths)))
    if relative:
        print("  统计: ~/git/ 相对写法 %d 处，分布在 %d 个文件（当前不做改写）"
              % (sum(relative.values()), len(relative)))
    return sum(legacy.values())


def rewrite_links(html: str) -> str:
    for old, new in LINK_REWRITE.items():
        html = html.replace('href="%s"' % old, 'href="%s"' % new)
    return rename_site(html)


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


def rename_in_tree(root: str) -> int:
    """课程页是整目录拷贝的，不经过 rewrite_links，这里单独做一次站名替换。

    只处理文本类文件，二进制（图片、字体）原样跳过，避免把字节改坏。
    """
    changed = 0
    for base, _, files in os.walk(root):
        for name in files:
            if os.path.splitext(name)[1].lower() not in TEXT_EXT:
                continue
            path = os.path.join(base, name)
            try:
                with open(path, encoding="utf-8") as f:
                    text = f.read()
            except (UnicodeDecodeError, OSError):
                continue
            new = rename_site(text)
            if new != text:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(new)
                changed += 1
    return changed


def copy_tree(src: str, dst: str) -> None:
    """把 src 覆盖式同步到 dst。

    早期实现是 rmtree(dst) + copytree(src, dst)，重建最省事。但本机安全策略对
    单次批量删除 50+ 文件会要求交互确认，172 个课程文件的目录直接被拦下来了。
    改成"只覆盖、不删除"：同名文件改写，目标端多出来的文件保留。
    对 course/ 这类整目录发布物，多出来的文件最多是上一版残留，不影响正确性；
    真要清理用 tools/prune.py 单独跑。
    """
    if not os.path.exists(src):
        print("  skip (missing):", src)
        return
    shutil.copytree(src, dst, dirs_exist_ok=True)
    n = rename_in_tree(dst)
    if n:
        print("  站名替换: %d 个文件" % n)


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
    # 头像不从旧站快照拷贝：那是旧账号的图，本站用 source/data/avatar.jpg（Clannadcc 头像）
    if not os.path.exists(os.path.join(source, "data", "avatar.jpg")):
        print("  !! 缺少 source/data/avatar.jpg，头像会 404")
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

    # 归一化结果自检：旧家目录必须清零，否则产物里会留下指向别人机器的路径
    print("源码路径: 归一化 %d 处 -> %s" % (PATH_HITS["paths"], _CANONICAL_GIT))
    bad = audit_paths(source)
    if bad:
        print("!! 仍有 %d 处旧家目录残留，请检查 LEGACY_HOMES 是否需要补充" % bad)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
