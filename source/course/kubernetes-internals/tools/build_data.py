# -*- coding: utf-8 -*-
"""把内容 + 扫描事实装配成前端数据文件 assets/data.js。
任何引用校验失败都会在这里抛错，构建即失败。"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from refs import FACTS, CH  # noqa: E402
import content_a as A  # noqa: E402
import content_b as B  # noqa: E402
import content_c as C  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "assets", "data.js")

COMPONENT_BY_PREFIX = [
    ("staging/src/k8s.io/apiserver/", "kube-apiserver"),
    ("staging/src/k8s.io/apimachinery/", "apimachinery"),
    ("staging/src/k8s.io/client-go/", "client-go"),
    ("staging/src/k8s.io/cri-api/", "CRI"),
    ("cmd/kube-apiserver/", "kube-apiserver"),
    ("cmd/kubelet/", "kubelet"),
    ("pkg/kubelet/", "kubelet"),
    ("cmd/kube-scheduler/", "kube-scheduler"),
    ("pkg/scheduler/", "kube-scheduler"),
    ("cmd/kube-controller-manager/", "kube-controller-manager"),
    ("pkg/controller/", "kube-controller-manager"),
    ("cmd/kube-proxy/", "kube-proxy"),
    ("pkg/proxy/", "kube-proxy"),
    ("cmd/kubectl/", "kubectl"),
    ("pkg/features/", "feature gate"),
    ("vendor/", "etcd client"),
    ("build/", "构建系统"),
    ("hack/", "构建系统"),
]


def component_of(path):
    for prefix, name in COMPONENT_BY_PREFIX:
        if path.startswith(prefix):
            return name
    return "其他"


STRUCT_NOTES = {
    "Config": "apiserver 的全部可调项。读懂它就等于读懂了 apiserver 的启动参数 —— 每一个字段几乎都对应一个 flag。",
    "Cacher": "watch cache 的本体：一个环形缓冲（watchCache）+ 一组 watcher + 一个 dispatch 循环。字段里的 waitGroup 与 stopCh 是它优雅退出的关键。",
    "store": "etcd3 存储实现：client 是 etcd 客户端封装，codec 负责编解码，transformer 负责加密，leaseManager 负责 TTL。",
    "Store": "registry 层的通用 CRUD：Storage 是后端，CreateStrategy/UpdateStrategy 是资源特有的策略，DestroyFunc 负责清理。",
    "frameworkImpl": "调度框架的实现：pluginsNeeded 记录每个扩展点要跑哪些插件，parallelizer 决定并发度。",
    "PriorityQueue": "调度队列：三个子队列（active/backoff/unschedulable）+ 一个 podBackoffQ 计时器，nominatedPods 用于抢占场景。",
    "Kubelet": "kubelet 本体，字段极多。重点关注 podManager（谁归我）、podWorkers（串行 sync）、pleg（发现死亡）、statusManager（回写状态）。",
}


def build():
    modules = [A.M1, A.M2, A.M3, B.M4, B.M5, B.M6, B.M7, B.M8, B.M9]

    flags = []
    for f in FACTS["flags"]:
        flags.append({
            "n": f["name"],
            "kind": f["kind"],
            "d": f["defaultExpr"],
            "loc": f"{f['file']}:{f['line']}",
            "c": component_of(f["file"]),
        })

    gates = []
    for g in FACTS["featureGates"]:
        gates.append({
            "n": g["name"], "since": g["since"], "d": g["default"],
            "stage": g["stage"], "loc": f"{g['file']}:{g['line']}",
        })
    gates.sort(key=lambda x: (-int(x["d"]), x["n"]))

    structs = []
    for st in FACTS["structs"]:
        structs.append({
            "type": st["type"],
            "loc": f"{st['file']}:{st['line']}",
            "note": STRUCT_NOTES.get(st["type"], ""),
            "fields": st["fields"],
        })

    data = {
        "meta": {
            "repo": "kubernetes/kubernetes",
            "tag": FACTS["latestTag"],
            "head": FACTS["head"][:8],
            "date": FACTS["headDate"],
            "go": FACTS["goVersion"],
            "goFiles": FACTS["goFiles"],
            "goLoc": FACTS["goLoc"],
            "gateCount": len(gates),
            "gateOn": sum(1 for g in gates if g["d"]),
            "flagCount": len(flags),
            "symbolCount": len(FACTS["symbols"]),
            "dirStats": FACTS["dirStats"],
            "binaries": [b for b in FACTS["cmdBinaries"] if b],
        },
        "modules": modules,
        "steps": A.STEPS,
        "params": C.PARAMS,
        "criteria": C.CRITERIA,
        "allFlags": flags,
        "gates": gates,
        "structs": structs,
        "glossary": [{"en": e, "cn": c, "x": x} for e, c, x in C.GLOSSARY],
        "checklist": C.CHECKLIST,
        "chains": CH,
    }

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("/* 由 tools/build_data.py 生成，勿手改。*/\nwindow.K8S=")
        f.write(payload)
        f.write(";\n")
    print(f"data.js 写入完成：{len(payload)/1024:.1f} KB")
    print(f"  模块 {len(modules)} / 步骤 {len(A.STEPS)} / 策展参数 {len(C.PARAMS)} / 全量 flag {len(flags)} / gate {len(gates)} / 术语 {len(C.GLOSSARY)} / 自检 {len(C.CHECKLIST)} / 结构体 {len(structs)}")


if __name__ == "__main__":
    build()
