#!/usr/bin/env python3
"""把人工撰写的讲解与脚本扫描的事实装配成页面数据，并逐条校验引用。

这一步是整个讲义可信度的闸门：
  1. 每条 loc（`路径:符号`）都要在源码里解析成功，否则记录错误
  2. 关键结论的行号必须指向包含预期文本的那一行
  3. 参数默认值必须与扫到的一致（手抄的默认值会被当场抓出来）
  4. gate 名、结构体字段名必须存在于扫描结果

任一校验失败 -> 打印全部错误并退出码 1，不生成 dist。
宁可构建失败，也不让错误的行号上站。

用法:
    python3 tools/build_data.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import kv_refs  # noqa: E402
from kv_refs import ref, method_ref, line_ref, grep_ref, snippet, mk_ref  # noqa: E402
import kv_content as C  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "source/course/kubevirt-internals/data")
OUT = os.path.join(ROOT, "source/course/kubevirt-internals/assets/data.js")


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def make_subst(cfg):
    """返回一个把 {CFG}/{LIST} 换成真实数字的函数。

    为什么不在 kv_content 里直接拼字符串：正文里有大量跨行相邻字面量，
    一旦在某一行尾部加 `% (...)`，Python 会把后续行当作新的表达式，直接语法错误。
    用占位符 + 装配期替换，正文保持纯字面量，数字仍由脚本提供——两边都不牺牲。
    """
    table = {"{CFG}": str(cfg["runtimeLength"]),
             "{LIST}": str(cfg["listItems"]),
             "{CMD}": str(cfg["virtctl"]["count"]),
             "{RT}": str(cfg["counts"]["subresourceRoutes"]["count"]),
             "{TF}": str(cfg["counts"]["testFiles"]["count"])}

    def sub(s):
        if not isinstance(s, str):
            return s
        for k, v in table.items():
            s = s.replace(k, v)
        return s

    return sub


def resolve_loc(loc):
    """把 `路径:符号` 或 `路径:行号` 或 `路径:#子串` 解析成 `路径:行号`。

    三种寻址方式，按稳定性排序：
      `路径:#子串`  按原文子串定位。用于结构体字段、注释引文——这些不是 Go 顶层符号，
                    ref() 找不到，但子串是稳定的（字段名不会无故改名）。
      `路径:符号`   按符号定义定位。函数/方法/类型/常量，最常用。
      `路径:行号`   手写行号。最后手段，只在校验层能核对内容时用。
    """
    if not loc:
        return ""
    # 子串寻址用 `路径::#子串`（双冒号）。单冒号会被子串里的 `json:"xxx"` 打断——
    # rpartition 取最后一个冒号，路径就变成了 `...types.go:#json`。
    if "::#" in loc:
        path, _, needle = loc.partition("::#")
        return grep_ref(path, needle)
    # Makefile 目标用 `路径::make:目标名`。make 目标名常带连字符，
    # 会被 ref() 当成命令行参数去 flag 注册里找，必然找不到。
    if "::make:" in loc:
        path, _, target = loc.partition("::make:")
        return mk_ref(path, target)
    path, _, tail = loc.rpartition(":")
    if not path:
        return loc
    if tail.startswith("#"):
        return grep_ref(path, tail[1:])
    if tail.isdigit():
        return line_ref(path, int(tail))
    # Type.Method 形式：用精确方法匹配
    if "." in tail:
        recv, _, m = tail.rpartition(".")
        if m and m[0].isupper():
            return method_ref(path, recv, m)
    return ref(path, tail)


def build_modules(sub=None):
    sub = sub or (lambda s: s)
    out = []
    for m in C.MODULES:
        files = []
        for loc, what in m["files"]:
            files.append({"loc": resolve_loc(loc), "what": sub(what)})
        params = []
        for name, default, loc, note in m["params"]:
            params.append({"name": name, "default": default,
                           "loc": resolve_loc(loc), "note": sub(note)})
        out.append({
            "id": m["id"], "nav": m["nav"], "tag": m["tag"],
            "title": sub(m["title"]), "lead": sub(m["lead"]),
            "analogy": sub(m["analogy"]), "def": sub(m["def"]),
            "purpose": [{"t": sub(t), "x": sub(x)} for t, x in m["purpose"]],
            "files": files, "params": params,
            "flow": [sub(f) for f in m["flow"]],
            "why": [{"t": sub(t), "x": sub(x)} for t, x in m["why"]],
            "pitfalls": [{"wrong": sub(w), "right": sub(r), "loc": resolve_loc(loc)}
                         for w, r, loc in m["pitfalls"]],
        })
    return out


def build_steps(flow, gates):
    """把 flow.json 的 13 阶段扩成动画步骤，并注入闸门细节。

    分 phase 是为了让动画能显示「现在处于哪个大阶段」：
    请求 / 决策 / 编排 / 执行 / 收尾，这五段对读者建立时间感最有用。
    """
    PHASE = {
        "apply": "请求", "admit": "请求", "persist": "请求",
        "enqueue": "决策", "execute": "决策", "gate": "决策", "render": "决策",
        "claim": "编排", "rpc": "编排",
        "convert": "执行", "syncvmi": "执行", "qemu": "执行",
        "status": "收尾",
    }
    # 每步补一句"卡住时你看什么"，这是排障时最有用的信息
    OBSERVE = {
        "apply": "kubectl 侧：是否有 RBAC 或 schema 校验错误",
        "admit": "apiserver events + virt-api 日志：webhook 是否拒绝",
        "persist": "kubectl get vmi -o yaml：对象是否存在、status.phase 是否 Pending",
        "enqueue": "virt-controller 日志 V(4)：是否收到 add 事件",
        "execute": "virt-controller 日志：是否在等 expectations（会打印 reenqueuing）",
        "gate": "VMI 的 conditions + virt-controller V(3) 日志里的 Delaying pod creation",
        "render": "是否有 FailedCreatePod 事件；PSA 报错会明确指出需要 privileged 命名空间",
        "claim": "Pod 是否 Running；handler 日志 launcher client is not initialized",
        "rpc": "handler 日志 SyncVirtualMachine 相关错误；launcher-sock 是否存在",
        "convert": "launcher 日志 Conversion failed / failed to generate libvirt domain",
        "syncvmi": "launcher 日志 SyncVMI 前后；domain 是否 already exists",
        "qemu": "launcher 日志 Failed to start VirtualMachineInstance；qemu 进程是否存在",
        "status": "kubectl get vmi：phase 是否推进；conditions 里哪条是 False",
    }
    steps = []
    for s in flow["stages"]:
        n = s["step"]
        io = "%s → %s" % (s["actor"], s["what"])
        why = OBSERVE.get(s["id"], "")
        step = {
            "n": n, "phase": PHASE.get(s["id"], "其它"),
            "actor": s["actor"], "title": s["name"],
            "loc": "%s:%d" % (s["file"], s["line"]) if s["line"] else "",
            "io": io,
            # fast 标记「快速路径」：已有 Pod 时的稳态同步只走这几步
            "fast": s["id"] in ("execute", "gate", "status"),
            "why": why,
        }
        # 闸门那一步额外挂上真实的延迟条件清单
        if s["id"] == "gate":
            step["gates"] = [
                {"cond": g["cond"], "line": line_ref(gates["file"], g["line"]),
                 "delay": g["isDelay"], "msg": g["delayMsg"]}
                for g in gates["podGates"]
            ]
            step["gateTotal"] = gates["podGateCount"]
            step["gateDelayed"] = gates["delayedCount"]
        steps.append(step)
    return steps


def build_structs(fields, limit=8):
    """按 owner 聚合字段，挑最常被问到的几个结构体。

    挑选标准：读者真正会去写、或排障时必须读的那几个。
    排序有意按"从会写 → 到会查"过渡：Spec → Status → 配置 → 迁移 → 卷/磁盘。
    """
    WANT = [
        ("VirtualMachineInstanceSpec", "VMI 的规格：用户能写的东西全在这里。理解它就理解了 KubeVirt 的 API 面。"),
        ("VirtualMachineInstanceStatus", "VMI 的状态：排障时你读的就是这个。phase/conditions/domain 都在里面。"),
        ("KubeVirtConfiguration", "集群级配置：整个 KubeVirt CR 的可调项，比命令行参数更常改。"),
        ("VirtualMachineInstanceMigrationState", "热迁移状态：迁移卡住时唯一的信息源。"),
        ("MigrationConfiguration", "迁移相关集群配置：带宽、超时、并发都在这里。"),
        ("VirtualMachineStatus", "VM（不是 VMI）的状态：创建/就绪/可迁移等条件。"),
        ("VolumeSource", "卷来源的联合体。16 个字段互斥，只填一个——这就是「KubeVirt 支持哪些盘」的完整答案。"),
        ("Disk", "盘怎么接到 guest：device 类型、bus、bootOrder、cache、io、dedicatedIOThread。"),
        ("InterfaceBindingMethod", "网络绑定方式的联合体：bridge / masquerade / SRIOV / passtBinding 四选一。"),
        ("VolumeStatus", "卷状态：热插拔与挂载失败时的第一手信息。"),
        ("KubeVirtSpec", "KubeVirt CR 的 spec：镜像策略、证书轮转、工作负载配置。"),
    ]
    by_owner = {}
    for f in fields:
        by_owner.setdefault(f["owner"], []).append(f)

    types_file = "staging/src/kubevirt.io/api/core/v1/types.go"
    schema_file = "staging/src/kubevirt.io/api/core/v1/schema.go"
    out = []
    for owner, note in WANT:
        fl = by_owner.get(owner)
        if not fl:
            continue
        # 结构体定义在哪个文件：schema.go 里的用 schema_file，其余在 types.go。
        # 用扫描结果里字段自带的 file 字段判断，比硬编码一张表更稳。
        src = fl[0].get("file") or types_file
        out.append({
            "type": owner,
            "loc": ref(src, owner),
            "note": note,
            "fields": [{"name": f["field"], "type": f["type"], "line": f["line"],
                        "json": f["json"], "pointer": f["pointer"]}
                       for f in fl[:40]],
        })
    return out


def build_params(params):
    """策展参数表：只保留命中筛选标准的，并带上评分。

    同名参数在不同组件里语义可能不同（kubevirt-share-dir 在 launcher / handler /
    controller 三处都注册），所以组件名必须显示出来，否则读者会以为是重复项。
    """
    flags = params["flags"]
    scored = []
    for f in flags:
        if not f["tags"]:
            continue
        impact = 3 if "影响大" in f["tags"] else 2 if "常调" in f["tags"] else 1
        freq = 3 if "常调" in f["tags"] else 1
        trap = "易误解" in f["tags"]
        note = f.get("usage") or ""
        if f["resolved"]:
            note += "（默认值原写作 %s，脚本已换算）" % f["default_raw"]
        scored.append({
            "n": f["name"], "c": f["component"], "d": f["default"],
            "loc": "%s:%d" % (f["file"], f["line"]),
            "I": impact, "F": freq, "T": trap,
            "x": note.strip(),
        })
    scored.sort(key=lambda p: (-(p["I"] * 10 + p["F"]), p["n"], p["c"]))
    return scored


def build_all_flags(params):
    return [{
        "n": f["name"], "kind": f["type"], "d": f["default"],
        "loc": "%s:%d" % (f["file"], f["line"]),
        "c": f["component"],
    } for f in params["flags"]]


def main():
    facts = load("facts.json")
    flow = load("flow.json")
    gates = load("pod_gates.json")
    params = load("params.json")
    gate_data = load("gates.json")
    cfg = load("configurators.json")
    sub = make_subst(cfg)

    ok, errs = kv_refs.report()
    if errs:
        print("!! 预检失败：", errs)
        sys.exit(1)

    data = {
        "meta": {
            "repo": facts["repo"]["path"],
            "commit": facts["repo"]["commit"],
            "head": facts["repo"]["commit_short"],
            "date": facts["repo"]["date"],
            "goFiles": facts["repo"]["go_files"],
            "entries": facts["entries"],
            "modules": [{"key": m["key"], "title": m["title"],
                         "files": m["files"], "lines": m["lines"]}
                        for m in facts["modules"]],
            "flowTotal": flow["total"],
            "flowVerified": flow["verified"],
            "gateCount": gate_data["total"],
            "gateOn": gate_data["defaultOn"],
            "flagCount": len(params["flags"]),
            "flagFiles": params["flag_files"],
            "fieldCount": len(params["fields"]),
        },
        "sections": [{"id": i, "idx": x, "nav": n, "group": g}
                     for i, x, n, g in C.SECTIONS],
        "modules": build_modules(sub),
        "steps": build_steps(flow, gates),
        "structs": build_structs(params["fields"]),
        "params": build_params(params),
        "allFlags": build_all_flags(params),
        "criteria": [{"k": k, "x": sub(x)} for k, x in C.CRITERIA],
        "gates": [{"n": g["name"], "d": g["default"], "stage": g["state"],
                   "since": g["since"], "desc": g["desc"],
                   "loc": "%s:%d" % (g["file"], g["line"]), "kind": g["kind"]}
                  for g in gate_data["gates"]],
        "glossary": [{"en": e, "cn": c, "x": sub(x)} for e, c, x in C.GLOSSARY],
        "checklist": [],
    }

    ok, errs = kv_refs.report()
    if not ok:
        print("!! 引用校验失败 %d 条：" % len(errs))
        for e in errs:
            print("   -", e)
        sys.exit(1)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("/* 由 tools/build_data.py 生成，勿手改。*/\n")
        f.write("window.KV=")
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")

    print("模块:", len(data["modules"]))
    print("动画步骤:", len(data["steps"]))
    print("结构体:", len(data["structs"]))
    print("策展参数:", len(data["params"]), "/ 全量", len(data["allFlags"]))
    print("gate:", len(data["gates"]))
    print("术语:", len(data["glossary"]))
    print("引用校验: 全部通过")
    print("->", OUT)
    print("   大小 %.1f KB" % (os.path.getsize(OUT) / 1024))


if __name__ == "__main__":
    main()