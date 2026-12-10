#!/usr/bin/env python3
"""扫描 converter.go 的 Configurator 流水线，产出真实数量与清单。

为什么要单独扫这一项：正文里写了「N 个 Configurator 串成一次翻译」，
这个 N 是结构性事实。手写会错——第一次手写成 34，脚本数出来是 37（列表项）
+ 1（互斥的 append 分支）= 38。差 4 个，读者按 34 去数源码会对不上。

口径说明（必须在文档里交代，否则同一段代码能数出不同结果）：
  listItems  = 切片字面量里的顶层元素（两个 tab 缩进、非注释）
  appendArms = `configurators = append(configurators, ...)` 出现次数
  运行时实际长度 = listItems + 1
                  （三个 append 在 switch 里互斥：HyperV 走 mshv 一支，
                   其余走 kvm 的两支之一，任何情况下只追加一个）
  maxPossible = listItems + appendArms（三个分支全命中时的理论上限，实际不会发生）

用法:
    python3 tools/scan_configurators.py --repo ~/git/kubevirt \
        --out source/course/kubevirt-internals/data/configurators.json
"""
import argparse
import json
import os
import re


def scan(root):
    rel = "pkg/virt-launcher/virtwrap/converter/converter.go"
    path = os.path.join(root, rel)
    if not os.path.isfile(path):
        raise SystemExit("找不到 %s" % rel)
    with open(path, encoding="utf-8") as f:
        src = f.read()

    anchor = "configurators := []convertertypes.Configurator{"
    i = src.index(anchor)
    j = src.index("builder := convertertypes.NewDomainBuilder")
    block = src[i:j]

    # 1) 切片字面量：从 `{` 开始找配对的 `}`
    body = block[block.index("{") + 1:]
    depth, end = 0, None
    for k, ch in enumerate(body):
        if ch in "({":
            depth += 1
        elif ch in ")}":
            if depth == 0:
                end = k
                break
            depth -= 1
    if end is None:
        raise SystemExit("无法定位 configurators 切片的右括号")
    literal = body[:end]

    # 2) 顶层元素 = 两个 tab 缩进的行（更深缩进属于上一个元素的多行参数）
    items = []
    for line in literal.split("\n"):
        if re.match(r"^\t\t\S", line):
            s = line.strip().rstrip(",")
            if s and not s.startswith("//") and s not in (")", "}"):
                items.append(s)

    # 3) append 分支
    appends = re.findall(r"configurators = append\(configurators,\s*([\w\.]+)\(", block)

    return {
        "file": rel,
        "listItems": len(items),
        "appendArms": len(appends),
        "runtimeLength": len(items) + 1,
        "maxPossible": len(items) + len(appends),
        "items": items,
        "appendTargets": appends,
        "anchorLine": src[:i].count("\n") + 1,
    }


def scan_virtctl(root):
    """数 virtctl 的子命令注册数。

    口径：`rootCmd.AddCommand(` 与 `return rootCmd` 之间、以 `,` 结尾的实参行。
    这是「对外暴露了几个子命令」的唯一权威来源——文档会漏，代码不会。
    """
    rel = "pkg/virtctl/root.go"
    path = os.path.join(root, rel)
    if not os.path.isfile(path):
        return {"file": rel, "count": 0, "items": []}
    with open(path, encoding="utf-8") as f:
        src = f.read()
    i = src.index("rootCmd.AddCommand(")
    j = src.index("return rootCmd", i)
    seg = src[i:j]
    items = []
    for line in seg.split("\n")[1:]:
        t = line.strip()
        # 跳过空行、注释、以及列表的收尾括号——`)` 不是子命令
        if not t or t.startswith("//") or t in (")", "("):
            continue
        items.append(t.rstrip(","))
    return {"file": rel, "count": len(items), "items": items,
            "anchorLine": src[:i].count("\n") + 1}


def scan_counts(root):
    """数几个正文会引用的结构性数量。

    共同原则：这些数字读者会拿去对照源码数，手写必然有一半是错的
    （本次已实测：Configurator 34→31、virtctl 34→35、路由 48→实际见下）。
    """
    out = {}

    # virt-api 的 subws.Route 注册数
    rel = "pkg/virt-api/api.go"
    path = os.path.join(root, rel)
    n = 0
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            n = f.read().count("subws.Route(")
    out["subresourceRoutes"] = {"file": rel, "count": n}

    # tests/ 下的功能测试文件数
    tdir = os.path.join(root, "tests")
    cnt = 0
    if os.path.isdir(tdir):
        for dirpath, _, files in os.walk(tdir):
            cnt += sum(1 for x in files if x.endswith("_test.go"))
    out["testFiles"] = {"dir": "tests/", "count": cnt}

    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    data = scan(os.path.expanduser(a.repo))
    data["virtctl"] = scan_virtctl(os.path.expanduser(a.repo))
    data["counts"] = scan_counts(os.path.expanduser(a.repo))
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)

    print("切片字面量元素:", data["listItems"])
    print("append 分支:   ", data["appendArms"], data["appendTargets"])
    print("运行时长度:    ", data["runtimeLength"], "（互斥分支，实际只追加一个）")
    print("virtctl 子命令:  ", data["virtctl"]["count"])
    print("subresource 路由: ", data["counts"]["subresourceRoutes"]["count"])
    print("功能测试文件:    ", data["counts"]["testFiles"]["count"])
    print("->", a.out)


if __name__ == "__main__":
    main()