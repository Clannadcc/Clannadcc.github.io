#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把人工撰写的讲解与脚本扫描的事实装配成页面数据，并逐条校验引用。

这是三层云原生网络讲义的可信度闸门。设计原则与 build_data.py 一致：
    宁可构建失败，也不让错误的行号上站。

任一校验失败 -> 打印全部错误、退出码 1、**不写 data.js**。

校验分三层：
  1. 引用层   每个 `repo:path:symbol` / `::#子串` / `:行号` 都要在源码里解析成功，
              由 net_refs 记账，装配结束时统一结算。
  2. 结构层   STRUCT_NOTES 的键必须与扫描出的结构体一一对应；STEPS 序号必须连续；
              模块 id 必须与 SECTIONS 对齐；schema / 命令表的文件路径必须真实存在。
  3. 语义层   带 loc 的字段（files / params / pitfalls）必须三层齐全——这是
              「三层递进、都看」这条硬要求在构建期的固化。

关于第 3 层为什么只对带 loc 的字段做硬校验：
  purpose / why / flow 是纯文本，「这段话属于哪一层」只能靠关键词猜，而 OVS 层
  的正文里提到 `ovs-vsctl` 是常事（Kube-OVN 也要调它），关键词判定必然误判。
  所以纯文本字段只做统计并打印警告，不阻断构建——把判断权留给读的人。

用法:
    python3 tools/build_net.py
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import net_refs  # noqa: E402
import net_content as C  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BASE = os.path.join(ROOT, "source/course/ovn-kube-ovn")
DATA = os.path.join(BASE, "data")
OUT = os.path.join(BASE, "assets/data.js")

REPOS = ("ovs", "ovn", "kube-ovn")

# schema 名 -> (repo, 文件)。facts.json 里只记了表/列规模，没记文件路径，
# 这里补一张小表，并在装配时用 line_ref 核一次文件确实存在——路径写错会在构建期暴露。
SCHEMA_FILE = {
    "ovn-nb": ("ovn", "ovn-nb.ovsschema"),
    "ovn-sb": ("ovn", "ovn-sb.ovsschema"),
    "ovn-ic-nb": ("ovn", "ovn-ic-nb.ovsschema"),
    "ovn-ic-sb": ("ovn", "ovn-ic-sb.ovsschema"),
    "ovs": ("ovs", "vswitchd/vswitch.ovsschema"),
}

# 纯文本字段的层归属判定：只列「不会跨层出现」的专有词。
# 刻意不收 daemon（OVS 有 lib/daemon.h）、annotation 之外的通用词。
# 已知局限：Kube-OVN 层正文里也会调 ovs-vsctl / ovn-nbctl，会被误判成下两层，
# 所以这份统计只作警告。
LAYER_WORDS = {
    "ovs": re.compile(
        r"ovs-vswitchd|ovsdb-server|ovs-vsctl|ovs-ofctl|ovs-dpctl|ovs-appctl"
        r"|dpif|upcall|vswitchd|revalidator|ofproto|datapath|EMC|dpcls|PMD", re.I),
    "ovn": re.compile(
        r"ovn-northd|northd|ovn-controller|lflow|Logical_Flow|Chassis"
        r"|ovn-nbctl|ovn-sbctl|ovn-trace|inc-proc|Geneve|encap", re.I),
    "kube-ovn": re.compile(
        r"kube-ovn|kubeovn|Kube-OVN|kubectl-ko|Subnet|IPPool|VPC"
        r"|ProviderNetwork|CRD|CNI|kubelet|apiserver|Kubernetes|K8s", re.I),
}


# ---------------------------------------------------------------- 闸门
class Gate:
    def __init__(self):
        self.errs = []
        self.warns = []

    def err(self, fmt, *a):
        self.errs.append(fmt % a if a else fmt)

    def warn(self, fmt, *a):
        self.warns.append(fmt % a if a else fmt)


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- loc 形态
def loc_kind(s):
    """判断一条「依据」是不是源码引用。

    返回三种形态：
      loc   `repo:path:tail` 或 `repo:path::#子串` —— 交给 net_refs 解析成行号
      file  `repo:path` —— 整文件引用，没有行号可言，原样保留
      text  其余（`—`、脚本名、中文说明）—— 不是引用，原样保留

    为什么要区分形态而不是「解析失败就放过」：后者会让闸门形同虚设，
    写错的 loc 会静默变成正文里的一串字符。形态判定是显式白名单。
    """
    if not isinstance(s, str) or not s:
        return "text"
    if "::#" in s:
        return "loc"
    repo, _, rest = s.partition(":")
    if repo not in net_refs.REPOS or not rest:
        return "text"
    return "loc" if ":" in rest else "file"


def resolve_strict(loc, g, where):
    """模块内的 loc 必须是真引用；不是就报错，不放过。"""
    if loc_kind(loc) != "loc":
        g.err("%s：不是合法引用（应为 repo:path:符号 / ::#子串 / :行号）：%r", where, loc)
        return ""
    return net_refs.resolve(loc)


def resolve_basis(basis, g, where):
    """自检清单的依据列：三种形态都允许，返回 (kind, raw, locs)。"""
    if isinstance(basis, list):
        locs = []
        for x in basis:
            if loc_kind(x) != "loc":
                g.err("%s：列表里的元素不是合法引用：%r", where, x)
                continue
            locs.append(net_refs.resolve(x))
        return "locs", basis, locs
    k = loc_kind(basis)
    if k == "loc":
        return "loc", basis, [net_refs.resolve(basis)]
    return k, basis, []


# ---------------------------------------------------------------- 装配
def build_meta(facts, g):
    repos = facts["repos"]
    for k in REPOS:
        if k not in repos:
            g.err("facts.json 缺仓库基线：%s", k)
    # 模块体量：三个仓库同一模块的 files / lines 求和，供首页与模块页显示
    mods = []
    for m in C.MODULES:
        files = sum(facts["volume"].get(r, {}).get(m["id"], {}).get("files", 0) for r in REPOS)
        lines = sum(facts["volume"].get(r, {}).get(m["id"], {}).get("lines", 0) for r in REPOS)
        mods.append({"id": m["id"], "title": m["nav"], "files": files, "lines": lines})

    schemas = []
    for name, v in facts["schemas"].items():
        repo, rel = SCHEMA_FILE.get(name, (None, None))
        if not repo:
            g.err("schema %s 没有登记文件路径，请补 SCHEMA_FILE", name)
            continue
        # 核一次文件存在（弱校验对 .ovsschema 不生效，只防路径写错）
        net_refs.line_ref("%s:%s:1" % (repo, rel))
        schemas.append({
            "name": name, "repo": repo, "file": rel,
            "loc": "%s:%s:1" % (repo, rel),
            "version": v.get("version"), "count": v["count"],
            "columns": v["columns"], "tables": v.get("tables", []),
        })

    ctl = {}
    for repo, key in (("ovs", "ovsCtlCommands"), ("ovn", "ovnCtlCommands")):
        for name, v in facts.get(key, {}).items():
            loc = "%s:%s:%d" % (repo, v["file"], v["start"])
            net_refs.line_ref(loc)
            ctl[name] = {"repo": repo, "file": v["file"], "loc": loc,
                         "count": v["count"], "commands": v["commands"]}

    return {
        "title": C.META["title"],
        "kicker": C.META["kicker"],
        "repos": repos,
        "overall": facts["overall"],
        "volume": facts["volume"],
        "entries": facts["entries"],
        "schemas": schemas,
        "tests": facts["tests"],
        "unixctl": facts["unixctl"],
        "testsuiteAt": facts["testsuiteAt"],
        "ctl": ctl,
        "modules": mods,
        "counts": {
            "modules": len(C.MODULES),
            "steps": len(C.STEPS),
            "structs": len(facts["structs"]),
            "crds": len(facts["crds"]),
            "ko": len(facts["koCommands"]),
            "ovsOtherConfig": len(facts["ovsOtherConfig"]),
            "ovnOptions": len(facts["ovnOptions"]),
            "kubeovnFlags": len(facts["kubeovnFlags"]),
            "glossary": len(C.GLOSSARY),
            "checklist": len(C.CHECKLIST),
        },
    }


def build_sections(g):
    ids = [s[0] for s in C.SECTIONS]
    if len(set(ids)) != len(ids):
        g.err("SECTIONS 有重复 id：%s", ids)
    for m in C.MODULES:
        if m["id"] not in ids:
            g.err("模块 %s 不在 SECTIONS 里", m["id"])
    for mid in ids:
        if mid.startswith("m") and mid not in [m["id"] for m in C.MODULES]:
            g.err("SECTIONS 里的 %s 没有对应模块", mid)
    return [{"id": i, "idx": x, "nav": n, "group": gr} for i, x, n, gr in C.SECTIONS]


def build_qa(items, g, where):
    """把 (块类型标记, 文本) 的扁平序列配成「问 / 答」。

    net_content 里 purpose / why 写的是严格交替的 ('t', 小标题) / ('x', 正文)：
    70 组，t 平均 32 字、x 平均 215 字，实测 9 个模块全部严格交替。
    配成 q/a 后页面才能用「一问一答」的版式渲染。

    a 保持为段落数组而不是拼好的字符串：正文在 app.js 里要过 esc()，
    预先拼 <br> 会被转义成字面量。

    交错不是 t/x 时报错——那说明内容层改了写法而这里没跟上，
    静默配错会让小标题变成正文、正文变成标题。
    """
    out, cur = [], None
    for mark, text in items:
        if mark == "t":
            # 只有上一组还没收到正文时才是异常。第一版写成 `if cur is not None`，
            # 结果每个正常配对完成后的 t 都被报成「连续两个 t」。
            if cur is not None and not cur["a"]:
                g.err("%s：连续两个 t，标题 %r 没有正文", where, cur["q"])
            if cur is not None:
                out.append(cur)
            cur = {"q": text, "a": []}
        elif mark == "x":
            if cur is None:
                g.err("%s：正文出现在标题之前：%.30s", where, text)
                cur = {"q": "", "a": []}
            cur["a"].append(text)
        else:
            g.err("%s：未知块标记 %r（只认 t / x）", where, mark)
    if cur is not None:
        out.append(cur)
    for it in out:
        if not it["q"]:
            g.err("%s：有一组正文没有标题", where)
        if not it["a"]:
            g.err("%s：标题 %r 没有正文", where, it["q"])
    return out


def build_modules(g):
    out = []
    for m in C.MODULES:
        mid = m["id"]
        files = []
        for loc, what in m["files"]:
            files.append({"loc": resolve_strict(loc, g, "%s.files" % mid), "what": what})
        params = []
        for name, default, loc, note in m["params"]:
            r = resolve_strict(loc, g, "%s.params[%s]" % (mid, name))
            params.append({"name": name, "default": default, "loc": r,
                           "repo": r.partition(":")[0], "note": note})
        pitfalls = []
        for wrong, right, loc in m["pitfalls"]:
            pitfalls.append({"wrong": wrong, "right": right,
                             "loc": resolve_strict(loc, g, "%s.pitfalls" % mid)})
        out.append({
            "id": mid, "nav": m["nav"], "tag": m["tag"],
            "title": m["title"], "lead": m["lead"],
            "analogy": m["analogy"], "def": m["def"],
            # 注意：purpose / why 的元组是 (块类型标记, 文本)，不是 (标题, 正文)。
            # 第一版我当成 (问, 答) 直接解包，警告里就打印出了裸的 't' / 'x'。
            "purpose": build_qa(m["purpose"], g, "%s.purpose" % mid),
            "files": files, "params": params,
            "flow": list(m["flow"]),
            "why": build_qa(m["why"], g, "%s.why" % mid),
            "pitfalls": pitfalls,
        })
    return out


def build_steps(g):
    out = []
    for i, s in enumerate(C.STEPS, 1):
        if s["n"] != i:
            g.err("STEPS 序号不连续：第 %d 项的 n=%r（应为 %d）", i, s["n"], i)
        for k in ("phase", "actor", "title", "io", "why"):
            if not s.get(k):
                g.err("STEPS 第 %d 段缺字段 %s", i, k)
        out.append({
            "n": s["n"], "phase": s["phase"], "actor": s["actor"],
            "title": s["title"], "io": s["io"], "why": s["why"],
            "fast": bool(s["fast"]),
            "loc": resolve_strict(s["loc"], g, "STEPS[%d]" % i),
        })
    return out


def build_structs(facts, g):
    """结构体浏览器：扫描结果 + 人工注释。键必须一一对应。

    这条双向检查是故意的：扫描多出来说明注释漏写（页面上会出现没有说明的条目），
    注释多出来说明结构体改名或被删了（说明文字会指向不存在的东西）。
    """
    scanned = {s["name"]: s for s in facts["structs"]}
    notes = C.STRUCT_NOTES
    for name in scanned:
        if name not in notes:
            g.err("结构体 %s 没有写注释（STRUCT_NOTES 缺键）", name)
    for name in notes:
        if name not in scanned:
            g.err("STRUCT_NOTES 里的 %s 在扫描结果里不存在（改名或被删了？）", name)

    out = []
    for s in facts["structs"]:
        name = s["name"]
        loc = "%s:%s:%d" % (s["repo"], s["file"], s["line"])
        net_refs.line_ref(loc)
        fields = []
        for f in s["fields"]:
            floc = "%s:%s:%d" % (s["repo"], s["file"], f["line"])
            net_refs.line_ref(floc)
            fields.append({"name": f["name"], "type": f["type"],
                           "line": f["line"], "loc": floc})
        out.append({
            "name": name, "repo": s["repo"], "lang": s["lang"],
            "file": s["file"], "loc": loc,
            "note": notes.get(name, ""),
            "fields": fields, "skipped": s.get("skipped", 0),
        })
    return out


def build_curated(modules, facts, g):
    """策展参数表：把九个模块里手写的参数汇总成一张可筛的表。

    交叉核对只做单向：能在扫描注册表里按名字找到的，标记 hit；找不到的不报错。
    因为策展表里有相当一部分参数根本不是 flag——它们是 manpage 里的选项、
    configure.ac 里的编译开关、Chassis external_ids 里的键、vswitch.xml 里的
    Port 列（ingress_policing_rate 这类），不在任何一张 flag 注册表里。
    """
    reg = {
        "ovs": {x["name"] for x in facts["ovsOtherConfig"]},
        "ovn": {(x["component"], x["name"]) for x in facts["ovnOptions"]},
        "kube-ovn": {(x["component"], x["name"]) for x in facts["kubeovnFlags"]},
    }
    out = []
    for m in modules:
        for p in m["params"]:
            name = p["name"].lstrip("-")
            repo = p["repo"]
            hit = (name in reg["ovs"]) if repo == "ovs" else \
                  any(n == name for _, n in reg[repo])
            # other_config 键必须能在 vswitch.xml 的扫描结果里找到：
            # 这类是唯一「注册表里一定该有」的，缺失说明键名写错了。
            if p["loc"].endswith(".xml") and 'key="' in p["loc"]:
                key = re.search(r'key="([^"]+)"', p["loc"]).group(1)
                if key not in reg["ovs"]:
                    g.err("%s.params[%s]：other_config 键 %r 不在扫描结果里",
                          m["id"], p["name"], key)
            out.append({
                "m": m["id"], "n": p["name"], "d": p["default"],
                "loc": p["loc"], "repo": repo, "x": p["note"],
                "hit": bool(hit),
            })
    return out


def build_registries(facts, g):
    """全量参数表：三张注册表，行号逐条核。

    注意 ovsOtherConfig 有重名键（max-rate 在 Interface / Port / Queue 三处各出现一次），
    页面必须把来源列出来，否则读者会以为是重复项。
    """
    oc = []
    for x in facts["ovsOtherConfig"]:
        loc = "ovs:vswitchd/vswitch.xml:%d" % x["line"]
        net_refs.line_ref(loc)
        oc.append({"n": x["name"], "d": x.get("defaultText", ""),
                   "x": x.get("desc", ""), "loc": loc})
    oo = []
    for x in facts["ovnOptions"]:
        # 仓库归属要分三种情况，不能只看「是不是 lib/」：
        #   lib/ovn-util.h        OVN 自己的宏           -> ovn
        #   lib/daemon.h 等       OVN 借用的 OVS 头文件    -> ovs
        #   northd/... controller/...  各守护进程自己的数组  -> ovn
        # 第一版按 startswith("lib/ovn-util") 反着判，把后两类全判成了 ovs，
        # 报出「文件不存在: ovs:northd/ovn-northd.c」。
        f = x["file"]
        repo = "ovs" if (f.startswith("lib/") and not f.startswith("lib/ovn-util")) else "ovn"
        loc = "%s:%s:%d" % (repo, f, x["line"])
        net_refs.line_ref(loc)
        oo.append({"n": x["name"], "c": x["component"], "loc": loc,
                   "via": x.get("viaMacro", "")})
    kf = []
    for x in facts["kubeovnFlags"]:
        loc = "kube-ovn:%s:%d" % (x["file"], x["line"])
        net_refs.line_ref(loc)
        kf.append({"n": x["name"], "k": x["kind"], "d": x["default"],
                   "c": x["component"], "loc": loc})
    return {"ovsOtherConfig": oc, "ovnOptions": oo, "kubeovnFlags": kf}


def build_crds(facts, g):
    out = []
    for c in facts["crds"]:
        loc = "kube-ovn:%s:1" % c["file"]
        net_refs.line_ref(loc)
        kind = os.path.basename(c["file"]).replace("kubeovn.io_", "").replace(".yaml", "")
        out.append({"kind": kind, "file": c["file"], "loc": loc})
    return out


def build_checklist(g):
    out = []
    for i, c in enumerate(C.CHECKLIST):
        if len(c) != 4:
            g.err("CHECKLIST 第 %d 条应为 4 元组，实际 %d 个元素", i, len(c))
            continue
        claim, label, basis, note = c
        kind, raw, locs = resolve_basis(basis, g, "CHECKLIST[%d]" % i)
        out.append({"claim": claim, "label": label, "kind": kind,
                    "basis": raw if isinstance(raw, str) else list(raw),
                    "locs": locs, "note": note})
    return out


def audit_layers(modules, g):
    """三层齐全性：带 loc 的字段做硬校验，纯文本字段只警告。"""
    stats = {}
    for m in modules:
        for fld in ("files", "params", "pitfalls"):
            got = set()
            for it in m[fld]:
                repo = (it.get("loc") or "").partition(":")[0]
                if repo in REPOS:
                    got.add(repo)
            miss = [r for r in REPOS if r not in got]
            stats[(m["id"], fld)] = miss
            if miss:
                g.err("%s.%s 缺层：%s", m["id"], fld, " / ".join(miss))
        for fld in ("purpose", "why"):
            for it in m[fld]:
                blob = it["q"] + " " + " ".join(it["a"])
                if not any(rx.search(blob) for rx in LAYER_WORDS.values()):
                    g.warn("%s.%s 有一段没识别出任何层：%.40s", m["id"], fld, it["q"])
    return stats


def assemble(facts, g):
    modules = build_modules(g)
    audit_layers(modules, g)
    return {
        "meta": build_meta(facts, g),
        "sections": build_sections(g),
        "modules": modules,
        "steps": build_steps(g),
        "structs": build_structs(facts, g),
        "curated": build_curated(modules, facts, g),
        "registries": build_registries(facts, g),
        "crds": build_crds(facts, g),
        "ko": facts["koCommands"],
        "criteria": [{"k": k, "x": x} for k, x in C.CRITERIA],
        "glossary": [{"en": e, "cn": c, "x": x} for e, c, x in C.GLOSSARY],
        "checklist": build_checklist(g),
    }


def main():
    facts = load("facts.json")

    ok, errs = net_refs.report()
    if not ok:
        print("!! 预检失败（引用解析层自身报错）：")
        for e in errs:
            print("   -", e)
        sys.exit(1)

    g = Gate()
    data = assemble(facts, g)

    ok, errs = net_refs.report()
    for e in errs:
        g.err("引用解析失败：%s", e)

    if g.warns:
        print("（%d 条警告，不阻断）" % len(g.warns))
        for w in g.warns:
            print("   ~", w)
        print()

    if g.errs:
        print("!! 装配校验失败 %d 条：" % len(g.errs))
        for e in g.errs:
            print("   -", e)
        print("\n未写出 data.js。")
        sys.exit(1)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("/* 由 tools/build_net.py 生成，勿手改。*/\n")
        f.write("window.NET=")
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")

    c = data["meta"]["counts"]
    print("模块:", c["modules"], "| 动画步骤:", c["steps"],
          "| 结构体:", c["structs"], "| CRD:", c["crds"])
    print("策展参数:", len(data["curated"]),
          "（命中扫描注册表 %d）" % sum(1 for p in data["curated"] if p["hit"]))
    print("全量注册表: other_config %d / ovn 选项 %d / kube-ovn flag %d"
          % (c["ovsOtherConfig"], c["ovnOptions"], c["kubeovnFlags"]))
    print("术语:", c["glossary"], "| 自检清单:", c["checklist"])
    print("引用校验: 全部通过")
    print("->", OUT)
    print("   大小 %.1f KB" % (os.path.getsize(OUT) / 1024))


if __name__ == "__main__":
    main()
