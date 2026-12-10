#!/usr/bin/env python3
"""扫描 kubevirt 仓库，生成讲义需要的结构性事实。

硬约束：字段表、行号映射、参数默认值必须由脚本从源码解析，不许手抄。
本脚本产出的 facts.json 是后续所有正文的唯一数据来源；正文里出现的
每个 路径:行号 都应能在 facts.json 里找到出处。

用法:
    python3 tools/scan_kubevirt.py --repo /Users/clannad/git/kubevirt \
        --out source/course/kubevirt-internals/data/facts.json
"""
import argparse
import json
import os
import re
import subprocess
import sys

# 9 个模块与对应的源码区域（顺序即讲解顺序，越靠前越重要）
MODULES = [
    ("arch", "整体架构与进程/线程模型",
     ["cmd/virt-api", "cmd/virt-controller", "cmd/virt-handler",
      "cmd/virt-launcher", "cmd/virt-operator", "pkg/virt-api",
      "pkg/virt-controller", "pkg/virt-handler", "pkg/virt-launcher",
      "pkg/virt-operator"]),
    ("flow", "主流程：一个 VMI 从提交到运行",
     ["pkg/virt-controller/watch", "pkg/virt-handler", "pkg/virt-launcher"]),
    ("store", "持久化/配置存储层",
     ["staging/src/kubevirt.io/api", "pkg/virt-config", "pkg/storage"]),
    ("proto", "对外协议栈",
     ["pkg/virt-api/webhooks", "pkg/virt-api/rest", "pkg/virt-api/definitions"]),
    ("engine", "底层执行引擎",
     ["pkg/virt-launcher/virtwrap"]),
    ("perf", "高性能路径/加速技术",
     ["pkg/virt-launcher/virtwrap/device", "pkg/virt-launcher/virtwrap/network"]),
    ("res", "资源控制（QoS/限流/调度）",
     ["pkg/virt-handler/cgroup", "pkg/virt-controller/watch/topology"]),
    ("cli", "命令行与运维入口",
     ["cmd/virtctl", "pkg/virtctl"]),
    ("build", "构建、测试与调试手段",
     ["hack", "tests"]),
]

GO_ENTRY = [
    ("virt-api", "cmd/virt-api/virt-api.go"),
    ("virt-controller", "cmd/virt-controller/virt-controller.go"),
    ("virt-handler", "cmd/virt-handler/virt-handler.go"),
    ("virt-launcher", "cmd/virt-launcher/virt-launcher.go"),
    ("virt-operator", "cmd/virt-operator/virt-operator.go"),
    ("virtctl", "cmd/virtctl/virtctl.go"),
]

# 主流程关键函数：讲"数据流"时的骨架，必须逐个确认存在。
# 路径与函数名都以实际仓库为准——最初按印象写的 pkg/virt-controller/watch/vmi.go
# 已经不存在（现在拆成 watch/vmi/ 子包），扫描器一跑就暴露了，这也正是
# "结构性事实必须脚本生成"的意义。
FLOW_SYMBOLS = [
    ("pkg/virt-controller/watch/vmi/vmi.go",
     ["NewController", "Run", "Execute", "execute", "addVirtualMachineInstance"]),
    ("pkg/virt-handler/vm.go",
     ["execute", "processVmUpdate", "SyncVMI"]),
    ("pkg/virt-launcher/virtwrap/manager.go",
     ["SyncVMI", "getDomainSpec"]),
]


def sh(cmd, cwd):
    p = subprocess.run(cmd, cwd=cwd, shell=True, capture_output=True, text=True)
    return p.stdout.strip()


def count_go(root, sub):
    """统计某个子树的 Go 文件数与行数（排除 vendor 与测试）。"""
    base = os.path.join(root, sub)
    if not os.path.isdir(base):
        return {"files": 0, "lines": 0, "exists": False}
    files = lines = 0
    for base_dir, _, names in os.walk(base):
        if "/vendor/" in base_dir:
            continue
        for n in names:
            if not n.endswith(".go"):
                continue
            p = os.path.join(base_dir, n)
            try:
                with open(p, encoding="utf-8", errors="ignore") as f:
                    lines += sum(1 for _ in f)
            except OSError:
                continue
            files += 1
    return {"files": files, "lines": lines, "exists": True}


def find_symbol(root, rel, pattern):
    """在文件里找符号定义，返回 [(行号, 原文)]。"""
    path = os.path.join(root, rel)
    if not os.path.isfile(path):
        return []
    out = []
    rx = re.compile(pattern)
    with open(path, encoding="utf-8", errors="ignore") as f:
        for i, line in enumerate(f, 1):
            if rx.search(line):
                out.append({"line": i, "text": line.rstrip()[:200]})
    return out


def scan_entries(root):
    """各进程入口：文件名、行数、main 函数行号。"""
    out = []
    for name, rel in GO_ENTRY:
        path = os.path.join(root, rel)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="ignore") as f:
            lines = f.read().split("\n")
        main_line = None
        for i, line in enumerate(lines, 1):
            if re.match(r"func main\(\)", line.strip()):
                main_line = i
                break
        out.append({
            "name": name,
            "file": rel,
            "lines": len([l for l in lines if l.strip()]),
            "main_at": main_line,
        })
    return out


def scan_types(root):
    """从 types.go 解析核心类型与字段数。"""
    rel = "staging/src/kubevirt.io/api/core/v1/types.go"
    path = os.path.join(root, rel)
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8", errors="ignore") as f:
        lines = f.read().split("\n")

    types, cur = [], None
    for i, line in enumerate(lines, 1):
        m = re.match(r"^type (\w+) struct \{", line)
        if m:
            cur = {"name": m.group(1), "line": i, "fields": 0}
            types.append(cur)
            continue
        if cur is not None:
            if line.startswith("}"):
                cur = None
                continue
            s = line.strip()
            # 统计顶层字段：非注释、非空、非嵌入，且以标识符开头
            if s and not s.startswith("//") and re.match(r"^[A-Z]\w*\s+\S", s):
                cur["fields"] += 1
    # 只保留有字段的类型，按字段数降序
    types = [t for t in types if t["fields"] > 0]
    types.sort(key=lambda t: -t["fields"])
    return types[:60]


def scan_defaults(root):
    """从 defaults.go 解析 SetDefaults_* 函数，这是参数默认值的权威来源。"""
    rel = "staging/src/kubevirt.io/api/core/v1/defaults.go"
    path = os.path.join(root, rel)
    if not os.path.isfile(path):
        return []
    out = []
    with open(path, encoding="utf-8", errors="ignore") as f:
        lines = f.read().split("\n")
    cur = None
    for i, line in enumerate(lines, 1):
        m = re.match(r"^func SetDefaults_(\w+)\(", line)
        if m:
            cur = {"target": m.group(1), "line": i, "file": rel, "assigns": []}
            out.append(cur)
            continue
        if cur is not None:
            if line.startswith("}"):
                cur = None
                continue
            s = line.strip()
            # 抓 obj.Field = 值 的赋值，这就是默认值
            m2 = re.match(r"^obj\.(\w+(?:\.\w+)?)\s*=\s*(.+)$", s)
            if m2 and len(cur["assigns"]) < 8:
                cur["assigns"].append({"field": m2.group(1), "value": m2.group(2)[:80]})
    return [d for d in out if d["assigns"]]


def scan_flow_symbols(root):
    """确认主流程关键函数是否存在，给出准确行号。"""
    out = []
    for rel, symbols in FLOW_SYMBOLS:
        for sym in symbols:
            hits = find_symbol(root, rel, r"^func (\([^)]*\) )?%s\(" % re.escape(sym))
            out.append({
                "file": rel,
                "symbol": sym,
                "found": bool(hits),
                "line": hits[0]["line"] if hits else None,
            })
    return out


def scan_rpc_bridge(root):
    """virt-handler 与 virt-launcher 是跨进程调用，不是函数直调。

    handler 里没有 SyncVMI 的实现，它通过 launcherClients 拿到 gRPC 客户端，
    再由 cmd-server 侧落到 virtwrap 的 SyncVMI。这条链路是理解进程模型的关键，
    这里把它涉及的符号位置全部抓出来，避免正文里凭印象描述。
    """
    probes = [
        ("pkg/virt-handler/vm.go", r"launcherClients\.(GetLauncherClient|GetVerifiedLauncherClient)"),
        ("pkg/virt-handler/cmd-client/client.go", r"^func .*?(SyncVirtualMachine|Exec|Close)\("),
        # 注意：gRPC 服务端方法叫 SyncVirtualMachine，不是 SyncVMI。
        # SyncVMI 是 virtwrap.DomainManager 的内部接口方法（manager.go:1795）。
        # 两者名字相近但是不同层，正文里必须区分，否则读者会搜不到。
        ("pkg/virt-launcher/virtwrap/cmd-server/server.go", r"^func \(l \*Launcher\) SyncVirtualMachine\("),
    ]
    out = []
    for rel, pattern in probes:
        hits = find_symbol(root, rel, pattern)
        out.append({
            "file": rel,
            "pattern": pattern.replace("\\", ""),
            "hits": len(hits),
            "first_line": hits[0]["line"] if hits else None,
            "sample": hits[0]["text"] if hits else None,
        })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    root = args.repo

    if not os.path.isdir(os.path.join(root, "pkg")):
        print("!! %s 不像 kubevirt 仓库根目录" % root, file=sys.stderr)
        sys.exit(1)

    commit = sh("git rev-parse HEAD", root)
    date = sh("git log -1 --format=%ad --date=short", root)

    facts = {
        "repo": {
            "path": root,
            "commit": commit,
            "commit_short": commit[:12],
            "date": date,
            "go_files": int(sh("find . -name '*.go' -not -path './vendor/*' | wc -l", root) or 0),
        },
        "entries": scan_entries(root),
        "modules": [],
        "core_types": scan_types(root),
        "defaults": scan_defaults(root),
        "flow_symbols": scan_flow_symbols(root),
        "rpc_bridge": scan_rpc_bridge(root),
    }

    for key, title, paths in MODULES:
        sub = []
        for p in paths:
            c = count_go(root, p)
            if c["exists"]:
                sub.append({"path": p, **c})
        facts["modules"].append({
            "key": key,
            "title": title,
            "paths": sub,
            "files": sum(s["files"] for s in sub),
            "lines": sum(s["lines"] for s in sub),
        })

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(facts, f, ensure_ascii=False, indent=1)

    print("commit:", facts["repo"]["commit_short"], facts["repo"]["date"])
    print("Go 文件:", facts["repo"]["go_files"])
    print("入口:", len(facts["entries"]))
    print("核心类型:", len(facts["core_types"]))
    print("默认值函数:", len(facts["defaults"]))
    print("主流程符号:", sum(1 for s in facts["flow_symbols"] if s["found"]),
          "/", len(facts["flow_symbols"]))
    print("模块:")
    for m in facts["modules"]:
        print("  %-8s %-28s %4d 文件 %7d 行" % (m["key"], m["title"], m["files"], m["lines"]))
    print("->", args.out)


if __name__ == "__main__":
    main()