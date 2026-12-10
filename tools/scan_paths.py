#!/usr/bin/env python3
"""穷举扫描产物里的路径类残留。

不预设写法，用一组互补的正则交叉覆盖，任何一条命中都打印出来供人工判断。
比 migrate.py 的 audit 更宽：audit 只认已知旧家目录，这里连"看起来像绝对路径
但不是当前用户"的也要列出来。
"""
import os
import re
import sys
from collections import Counter, defaultdict

ROOT = sys.argv[1] if len(sys.argv) > 1 else "public"

PATTERNS = {
    "旧家目录绝对路径": re.compile(r"/Users/(?:coolder\w*|COOLER\w*)/[Gg]it\b", re.I),
    "任意家目录绝对路径": re.compile(r"/Users/[A-Za-z0-9_.-]+/[Gg]it\b"),
    "任意 /Users 绝对路径": re.compile(r"/Users/[A-Za-z0-9_.-]+"),
    "~/git 相对路径": re.compile(r"~/git/[A-Za-z0-9_/.-]*"),
    "家目录变量形式": re.compile(r"\$(?:HOME|\{HOME\})/[Gg]it\b"),
    "URL 编码斜杠": re.compile(r"%2[Ff]Users|Users%2[Ff]"),
    "Windows 反斜杠": re.compile(r"Users\\\\[A-Za-z0-9_.-]+\\\\"),
    "旧站名 coolmsf": re.compile(r"coolmsf", re.I),
    "旧站名 COOLMSF": re.compile(r"COOLMSF"),
    "旧账号 coolder": re.compile(r"coolder", re.I),
}

hits = defaultdict(Counter)     # pattern -> {file: count}
samples = defaultdict(list)

for base, _, files in os.walk(ROOT):
    for name in files:
        path = os.path.join(base, name)
        try:
            with open(path, encoding="utf-8", errors="ignore") as fh:
                text = fh.read()
        except OSError:
            continue
        for label, rx in PATTERNS.items():
            found = rx.findall(text)
            if found:
                rel = os.path.relpath(path, ROOT)
                hits[label][rel] += len(found)
                if len(samples[label]) < 6:
                    for m in re.finditer(rx, text):
                        s = text[max(0, m.start() - 25):m.end() + 25].replace("\n", " ")
                        samples[label].append((rel, s))
                        break

print("扫描根目录:", os.path.abspath(ROOT))
print("=" * 70)
for label in PATTERNS:
    c = hits.get(label)
    if not c:
        print("%-22s 0 处" % label)
        continue
    total = sum(c.values())
    print("%-22s %d 处 / %d 个文件" % (label, total, len(c)))
    for f, n in c.most_common(6):
        print("      %5d  %s" % (n, f))
    if label != "任意 /Users 绝对路径":
        for f, s in samples[label][:2]:
            print("      例: %s" % s[:110])
    print()