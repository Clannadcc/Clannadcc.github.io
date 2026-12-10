#!/usr/bin/env python3
"""解析 kubevirt 主流程的关键跳转点，生成阶段表。

硬约束：路径与行号必须来自源码，不许手抄。本脚本对每个"阶段"校验：
  1. 文件是否存在
  2. 符号是否真的在该文件里（按正则找函数定义）
  3. 行号是否指向那一行
任何一条不满足就打印 FAIL —— 这样主题升级导致代码漂移时，
讲义会立刻失效而不是悄悄讲错。

用法:
    python3 tools/scan_flow.py --repo /Users/clannad/git/kubevirt \
        --out source/course/kubevirt-internals/data/flow.json
"""
import argparse
import json
import os
import re
import subprocess
import sys

# 主流程 10 个阶段。每项：阶段名、所在文件、要确认的符号、说明。
# 顺序 = 真实执行顺序，讲课时按这个走。
STAGES = [
    {
        "id": "apply",
        "name": "提交资源",
        "actor": "用户 / kubectl",
        "what": "kubectl apply 一个 VirtualMachine 或直接创建 VMI",
        "file": "staging/src/kubevirt.io/api/core/v1/types.go",
        "symbol": "VirtualMachineInstanceSpec",
        "kind": "定义",
    },
    {
        "id": "admit",
        "name": "准入校验",
        "actor": "virt-api",
        "what": "MutatingWebhook 补默认值，ValidatingWebhook 校验合法性",
        "file": "pkg/virt-api/webhooks/mutating-webhook/mutators/vmi-mutator.go",
        "symbol": "Mutate",
        "kind": "实现",
    },
    {
        "id": "persist",
        "name": "落盘 etcd",
        "actor": "kube-apiserver",
        "what": "VMI 作为 CRD 对象写入 etcd，成为集群的期望状态",
        "file": "staging/src/kubevirt.io/api/core/v1/register.go",
        "symbol": "SchemeGroupVersion",
        "kind": "定义",
    },
    {
        "id": "enqueue",
        "name": "进入工作队列",
        "actor": "virt-controller",
        "what": "Informer 收到 Add 事件，把 key 放进 rate-limited 队列",
        "file": "pkg/virt-controller/watch/vmi/vmi.go",
        "symbol": "addVirtualMachineInstance",
        "kind": "实现",
    },
    {
        "id": "execute",
        "name": "工作循环取出",
        "actor": "virt-controller",
        "what": "worker 从队列取 key，查缓存拿到 VMI，等 expections 齐",
        "file": "pkg/virt-controller/watch/vmi/vmi.go",
        "symbol": "execute",
        "kind": "实现",
    },
    {
        "id": "gate",
        "name": "Pod 创建前的闸门",
        "actor": "virt-controller",
        # 数量不写死：由 scan_pod_gates.py 从 lifecycle.go 里数出来。
        # 最初我写"7 道"，逐行解析后发现 PodExists 分支里有 15 个提前返回点，
        # 其中 4 个是显式"Delaying pod creation"，其余是保护性返回。
        "what": "数据卷就绪 / 拓扑提示 / 迁移冲突 / 后端存储 / feature gate / 网络校验 / Pod 未存在",
        "file": "pkg/virt-controller/watch/vmi/lifecycle.go",
        "symbol": "sync",
        "kind": "实现",
    },
    {
        "id": "render",
        "name": "生成 Pod 模板",
        "actor": "virt-controller",
        "what": "把 VMI spec 渲染成带 compute 容器的 Pod，算 memory overhead",
        "file": "pkg/virt-controller/services/template.go",
        "symbol": "RenderLaunchManifest",
        "kind": "实现",
    },
    {
        "id": "claim",
        "name": "virt-handler 认领",
        "actor": "virt-handler（每节点一个）",
        "what": "只处理落在本节点的 VMI，先确认 launcher client 已初始化",
        "file": "pkg/virt-handler/controller.go",
        "symbol": "checkLauncherClient",
        "kind": "实现",
    },
    {
        "id": "rpc",
        "name": "跨进程下发",
        "actor": "virt-handler → virt-launcher",
        "what": "通过 gRPC 调 SyncVirtualMachine（注意不是 SyncVMI，那是更下层）",
        "file": "pkg/virt-launcher/virtwrap/cmd-server/server.go",
        "symbol": "SyncVirtualMachine",
        "kind": "实现",
    },
    {
        "id": "convert",
        "name": "VMI → libvirt XML",
        "actor": "virt-launcher",
        "what": "converter 把 KubeVirt 的 spec 翻译成 libvirt 的 domain 定义",
        "file": "pkg/virt-launcher/virtwrap/converter/converter.go",
        "symbol": "Convert_v1_VirtualMachineInstance_To_api_Domain",
        "kind": "实现",
    },
    {
        "id": "syncvmi",
        "name": "定义并启动域",
        "actor": "virt-launcher",
        "what": "SyncVMI 里 lookupOrCreateVirDomain，域处于 down 且 VMI 未运行则 startDomain",
        "file": "pkg/virt-launcher/virtwrap/manager.go",
        "symbol": "SyncVMI",
        "kind": "实现",
    },
    {
        "id": "qemu",
        "name": "QEMU 起来",
        "actor": "QEMU / libvirt",
        "what": "libvirt 拉起 qemu 进程，VM 进入 Running",
        "file": "pkg/virt-launcher/virtwrap/manager.go",
        "symbol": "startDomain",
        "kind": "实现",
    },
    {
        "id": "status",
        "name": "状态回写",
        "actor": "virt-controller",
        "what": "updateStatus 把 Pod/VMI 状态同步到 VMI.Status，用户看到 Running",
        "file": "pkg/virt-controller/watch/vmi/lifecycle.go",
        "symbol": "updateStatus",
        "kind": "实现",
    },
]


def find_def(root, rel, symbol):
    """找符号定义行；返回 (行号, 原文) 或 (None, None)。"""
    path = os.path.join(root, rel)
    if not os.path.isfile(path):
        return None, None
    # 匹配 func 名、type 名、var 名等多种定义形式
    patterns = [
        r"^func\s+(\([^)]*\)\s*)?%s\(",       # 方法 / 函数
        r"^type\s+%s\s",                        # 类型
        r"^var\s+%s\s*=",                       # 变量
        r"^\s*%s\s*[=:]",                       # 常量 / 字段
    ]
    for pat in patterns:
        rx = re.compile(pat % re.escape(symbol))
        with open(path, encoding="utf-8", errors="ignore") as f:
            for i, line in enumerate(f, 1):
                if rx.search(line):
                    return i, line.rstrip()[:160]
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    root = args.repo

    if not os.path.isdir(os.path.join(root, "pkg")):
        print("!! 不是 kubevirt 仓库根目录", file=sys.stderr)
        sys.exit(1)

    stages, bad = [], 0
    for i, s in enumerate(STAGES, 1):
        line, text = find_def(root, s["file"], s["symbol"])
        ok = line is not None
        if not ok:
            bad += 1
        stages.append({
            "step": i,
            "id": s["id"],
            "name": s["name"],
            "actor": s["actor"],
            "what": s["what"],
            "file": s["file"],
            "symbol": s["symbol"],
            "kind": s["kind"],
            "line": line,
            "verified": ok,
            "text": text,
        })

    # 闸门数量单独从源码数，不写进 STAGES 的文案里
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import scan_pod_gates
        gate_data = scan_pod_gates.scan(root)
        for s in stages:
            if s["id"] == "gate":
                s["gateCount"] = gate_data["podGateCount"]
                s["gateDelayed"] = gate_data["delayedCount"]
                s["name"] = "Pod 创建前的 %d 个闸门" % gate_data["podGateCount"]
    except Exception as e:      # 闸门扫描失败不能污染主流程校验结果
        print("!! 闸门扫描失败: %s" % e, file=sys.stderr)

    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root,
                            capture_output=True, text=True).stdout.strip()

    out = {
        "commit": commit,
        "commit_short": commit[:12],
        "total": len(stages),
        "verified": len(stages) - bad,
        "failed": bad,
        "stages": stages,
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    for s in stages:
        flag = "OK  " if s["verified"] else "FAIL"
        print("%s %2d. %-16s %-22s %s:%s" % (
            flag, s["step"], s["name"], s["actor"][:20],
            s["file"].split("/")[-1], s["line"]))
    print("\n校验通过 %d/%d" % (len(stages) - bad, len(stages)))
    if bad:
        print("!! 有 %d 个阶段未在源码中找到，讲义不能引用这些行号" % bad)
    print("->", args.out)


if __name__ == "__main__":
    main()