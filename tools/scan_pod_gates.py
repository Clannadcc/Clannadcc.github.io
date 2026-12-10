#!/usr/bin/env python3
"""从 lifecycle.go 里数出"创建 Pod 前到底有几道闸门"。

为什么单独写这个脚本：最初我在正文里写"7 道前置闸门"，那是凭印象数的。
实际逐行解析 sync() 里 `if !controller.PodExists(pod) {` 这个分支，
提前返回点有 9 个（6 个显式延迟 + 1 个已处理保护 + 1 个迁移目标等待
+ 1 个 PVC informer 等待）。差两个就会让读者对着代码数不清。

做法：以缩进为骨架，找出该分支内每个"条件 + 提前返回"的组合，
把条件表达式、返回语句、行号原样抓出来。正文只引用这里的结果。
"""
import argparse
import json
import os
import re
import sys

LIFECYCLE = "pkg/virt-controller/watch/vmi/lifecycle.go"
SYNC_FUNC = "func (c *Controller) sync("
POD_BRANCH = "if !controller.PodExists(pod) {"
RENDER_CALL = "c.templateService.RenderLaunchManifest"


def indentation(line):
    return len(line) - len(line.lstrip("\t"))


def scan(root):
    path = os.path.join(root, LIFECYCLE)
    if not os.path.isfile(path):
        print("!! 找不到", path, file=sys.stderr)
        sys.exit(1)
    with open(path, encoding="utf-8", errors="ignore") as f:
        lines = f.read().split("\n")

    sync_line = next((i for i, l in enumerate(lines, 1) if l.startswith(SYNC_FUNC)), None)
    branch_line = next((i for i, l in enumerate(lines, 1) if POD_BRANCH in l), None)
    if not sync_line or not branch_line:
        print("!! 没找到 sync() 或 PodExists 分支，源码结构可能变了", file=sys.stderr)
        sys.exit(1)

    base = indentation(lines[branch_line - 1])

    # 找到分支结束（缩进回到 base 的 "}"）
    end = len(lines)
    for i in range(branch_line, len(lines)):
        s = lines[i]
        if s.strip() == "}" and indentation(s) == base:
            end = i + 1
            break

    gates = []
    i = branch_line  # 0-based index，指向分支体第一行
    while i < end - 1:
        line = lines[i]
        stripped = line.strip()
        ind = indentation(line)

        # 只关心直接位于分支体一层的 if（缩进 = base + 1）
        if stripped.startswith("if ") and ind == base + 1:
            # 条件可能跨行：从 if 开始拼到遇到 '{'
            cond, j = stripped, i
            while not cond.rstrip().endswith("{") and j < end - 1:
                j += 1
                cond += " " + lines[j].strip()
            cond = re.sub(r"^if\s+", "", cond).rstrip("{").strip()

            # 找这个 if 块里的第一条 return
            ret, ret_line, k = None, None, j + 1
            while k < end:
                s2 = lines[k]
                if s2.strip() == "}" and indentation(s2) <= ind:
                    break
                if s2.strip().startswith("return ") or s2.strip().startswith("return\n"):
                    ret, ret_line = s2.strip(), k + 1
                    break
                k += 1
            if ret:
                gates.append({
                    "cond": cond,
                    "return": ret,
                    "line": i + 1,
                    "returnLine": ret_line,
                    "isDelay": "Delaying" in "\n".join(lines[i:k + 1]),
                    "delayMsg": next((l.strip().split('"')[1] for l in lines[i:k + 1]
                                      if "Delaying" in l and '"' in l), None),
                })
        i += 1

    # 分支外的两道：迁移目标未同步（在本分支之前），网络校验（在 render 之后）
    pre_migration = next((i for i, l in enumerate(lines[sync_line:branch_line], sync_line + 1)
                          if "IsMigrationTargetNodeLabelSet" in l), None)
    net_validate = next((i for i, l in enumerate(lines[branch_line:end + 60], branch_line + 1)
                         if "validateNetworkSpec" in l), None)
    render_line = next((i for i, l in enumerate(lines, 1) if RENDER_CALL in l), None)

    return {
        "file": LIFECYCLE,
        "syncLine": sync_line,
        "branchLine": branch_line,
        "branchEnd": end,
        "renderLine": render_line,
        "podGates": gates,
        "podGateCount": len(gates),
        "delayedCount": sum(1 for g in gates if g["isDelay"]),
        "preMigrationGateLine": pre_migration,
        "postNetworkValidateLine": net_validate,
        "total": len(gates) + (1 if pre_migration else 0),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    data = scan(args.repo)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)

    print("sync() 起始: %s:%d" % (LIFECYCLE, data["syncLine"]))
    print("PodExists 分支: %d - %d" % (data["branchLine"], data["branchEnd"]))
    print("RenderLaunchManifest: %d" % data["renderLine"])
    print("\n=== Pod 创建前的提前返回点 ===")
    for n, g in enumerate(data["podGates"], 1):
        mark = "延迟" if g["isDelay"] else "保护"
        print("  %d. [%s] %s:%d" % (n, mark, LIFECYCLE, g["line"]))
        print("     条件: %s" % g["cond"][:110])
        if g["delayMsg"]:
            print("     日志: %s" % g["delayMsg"][:100])
    print("\n合计: %d 个（其中显式延迟 %d 个）" % (data["podGateCount"], data["delayedCount"]))
    print("另: 迁移目标等待在 %s:%s" % (LIFECYCLE, data["preMigrationGateLine"]))
    print("->", args.out)


if __name__ == "__main__":
    main()