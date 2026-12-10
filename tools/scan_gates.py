#!/usr/bin/env python3
"""扫描 KubeVirt 的 feature gate 注册表。

KubeVirt 是 Go 写的，没有 C 的 #ifdef。它的"条件编译"等价物是运行时查一张
map：两份代码都编译进二进制，由 gate 的 bool 值决定走哪条分支。所以
"关掉某个 gate 能减小二进制" 是错的，"关掉它那段逻辑不执行" 才是对的。

本脚本产出 gate 的：常量名、字面量名、状态、引入版本、定义行号。

用法:
    python3 tools/scan_gates.py --repo /Users/clannad/git/kubevirt \
        --out source/course/kubevirt-internals/data/gates.json
"""
import argparse
import json
import os
import re
import sys

# 两个文件：active 是当前还在演进的，inactive 是已 GA/废弃/停用的。
# 分开扫，因为读者最常问的是"这个 gate 现在默认开还是关"。
GATE_FILES = [
    ("pkg/virt-config/featuregate/active.go", "active"),
    ("pkg/virt-config/featuregate/inactive.go", "inactive"),
]

# RegisterFeatureGate(FeatureGate{Name: XxxGate, State: Beta, Message: "..."}）
REGISTER_RE = re.compile(
    r'RegisterFeatureGate\(\s*FeatureGate\{([^}]*)\}\s*\)'
)
FIELD_RE = re.compile(r'(\w+)\s*:\s*("(?:[^"]*)"|[\w.]+)')

# const 段里的 名字 = "字面量"，以及紧邻上方的注释（Owner / Alpha / Beta）
CONST_RE = re.compile(r'^\s*(\w+)\s*=\s*"([^"]+)"\s*$')
MILESTONE_RE = re.compile(r'^//\s*(Alpha|Beta|GA|Deprecated|Discontinued):\s*(v[\d.]+)')
OWNER_RE = re.compile(r'^//\s*Owner:\s*(.+)$')
DESC_RE = re.compile(r'^//\s*(.+)$')

# State 枚举值 -> 人类可读
STATE_NOTE = {
    "Alpha": "默认关闭，需显式开启",
    "Beta": "默认开启，可关闭",
    "GA": "已 GA，开关无实际作用",
    "Deprecated": "已废弃，仅为兼容保留",
    "Discontinued": "已停用",
}


def scan_const_block(root, rel):
    """抓 const 段：常量名 -> {literal, owner, milestones, desc}。"""
    path = os.path.join(root, rel)
    if not os.path.isfile(path):
        return {}
    out = {}
    pending = []          # 累积的注释行
    with open(path, encoding="utf-8", errors="ignore") as f:
        for i, line in enumerate(f, 1):
            s = line.rstrip("\n")
            m = CONST_RE.match(s)
            if m:
                name, literal = m.groups()
                owner, milestones, desc = None, [], []
                for c in pending:
                    mo = OWNER_RE.match(c)
                    mm = MILESTONE_RE.match(c)
                    md = DESC_RE.match(c)
                    if mo:
                        owner = mo.group(1).strip()
                    elif mm:
                        milestones.append("%s %s" % mm.groups())
                    elif md:
                        t = md.group(1).strip()
                        # 跳过纯分隔行与 owner/milestone 已消费的
                        if t and not t.startswith("Owner:"):
                            desc.append(t)
                out[name] = {
                    "literal": literal,
                    "owner": owner,
                    "milestones": milestones,
                    "desc": " ".join(desc)[:300],
                    "line": i,
                }
                pending = []
                continue
            # 只累积注释；遇到代码就清空（避免把上一个 const 的注释串过来）
            if s.strip().startswith("//"):
                pending.append(s.strip())
            elif s.strip() == "" or s.strip().startswith("const") or s.strip() == ")":
                if s.strip() == "":
                    pending = []
            else:
                pending = []
    return out


def scan_registry(root, rel, consts):
    """抓 RegisterFeatureGate 调用，解析字段并与 const 段合并。"""
    path = os.path.join(root, rel)
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8", errors="ignore") as f:
        text = f.read()

    out = []
    for m in REGISTER_RE.finditer(text):
        body = m.group(1)
        fields = dict(FIELD_RE.findall(body))
        name = fields.get("Name", "")
        state = fields.get("State", "")
        message = fields.get("Message", "").strip('"')

        # Name 通常是 Go 常量名（如 SnapshotGate），要去 const 段换回真实字面量
        c = consts.get(name, {})
        out.append({
            "const": name,
            "name": c.get("literal", name),
            "state": state,
            "default": state in ("Beta", "GA"),
            "stateNote": STATE_NOTE.get(state, ""),
            "since": (c.get("milestones") or [""])[0],
            "owner": c.get("owner") or "",
            "desc": c.get("desc") or "",
            "message": message,
            "file": rel,
            "line": text.count("\n", 0, m.start()) + 1,
            "constLine": c.get("line"),
        })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    root = args.repo

    if not os.path.isdir(os.path.join(root, "pkg")):
        print("!! 不是 kubevirt 仓库根目录", file=sys.stderr)
        sys.exit(1)

    all_gates = []
    for rel, kind in GATE_FILES:
        consts = scan_const_block(root, rel)
        gates = scan_registry(root, rel, consts)
        for g in gates:
            g["kind"] = kind
        all_gates.extend(gates)

    # 去同名（active/inactive 理论上不重叠，防御性去重）
    seen, uniq = set(), []
    for g in all_gates:
        if g["name"] in seen:
            continue
        seen.add(g["name"])
        uniq.append(g)
    uniq.sort(key=lambda g: (g["state"] not in ("Alpha", "Beta"), g["name"]))

    by_state = {}
    for g in uniq:
        by_state[g["state"]] = by_state.get(g["state"], 0) + 1

    out = {
        "total": len(uniq),
        "defaultOn": sum(1 for g in uniq if g["default"]),
        "byState": by_state,
        "files": [rel for rel, _ in GATE_FILES],
        "gates": uniq,
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    print("gate 总数:", out["total"], " 默认开启:", out["defaultOn"])
    print("按状态:", by_state)
    print("\n=== 示例（前 10）===")
    for g in uniq[:10]:
        print("  %-32s %-8s %-12s %s" % (g["name"], g["state"], g["since"], g["file"].split("/")[-1] + ":" + str(g["line"])))
    print("->", args.out)
    missing = [g["name"] for g in uniq if not g["desc"]]
    if missing:
        print("\n无注释说明的 gate:", len(missing), "（正文不解释这些的动机）")


if __name__ == "__main__":
    main()