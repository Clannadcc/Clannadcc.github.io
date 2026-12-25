#!/usr/bin/env python3
"""扫描三层云原生网络（OVS / OVN / Kube-OVN）的仓库事实，产出 facts.json。

只采集「结构性事实」，不写任何讲解：
  - 三仓库基线（commit / 版本 / 日期）、文件数与代码行数
  - 九个模块各自落在哪些目录、多少文件多少行（模块归属用路径前缀表）
  - 关键结构体的字段清单（C 结构体 + Go 结构体，字段名/类型/行号）
  - 参数来源：OVS 的 other_config 键（从 vswitch.xml 抽）、OVN 的 CLI 选项
    （从 long_options[] 抽）、Kube-OVN 的 pflag 注册（从 config.go 抽）
  - OVN 四套 OVSDB schema 的表与列数
  - Kube-OVN 的 CRD 数量与清单

用法:
    python3 tools/scan_net.py
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "source/course/ovn-kube-ovn/data/facts.json")

REPOS = {
    "ovs": "/Users/clannad/git/ovs",
    "ovn": "/Users/clannad/git/ovn",
    "kube-ovn": "/Users/clannad/git/kube-ovn",
}

# 九个模块 -> 每仓库的目录前缀。前缀为空表示整仓。
# 归属有重叠是正常的：一个文件可以同时讲「主流程」和「协议栈」，
# 这里只用于「体量」这类粗粒度数字，不参与引用校验。
MODULES = [
    ("m1", "整体架构与进程/线程模型", {
        "ovs": ["vswitchd/", "ofproto/", "lib/", "ovsdb/"],
        "ovn": ["controller/", "northd/", "lib/"],
        "kube-ovn": ["cmd/", "pkg/controller/", "pkg/daemon/"],
    }),
    ("m2", "主流程：一个 Pod 的网络是怎么接上的", {
        "ovs": ["ofproto/", "lib/"],
        "ovn": ["controller/", "northd/"],
        "kube-ovn": ["cmd/cni/", "pkg/cni/", "pkg/daemon/", "pkg/ipam/", "pkg/controller/"],
    }),
    ("m3", "持久化 / 配置存储层", {
        "ovs": ["vswitchd/", "ovsdb/", "lib/"],
        "ovn": ["northd/", "lib/"],
        "kube-ovn": ["pkg/apis/", "pkg/ovsdb/", "pkg/client/"],
    }),
    ("m4", "对外协议栈", {
        "ovs": ["ofproto/", "lib/"],
        "ovn": ["controller/", "lib/"],
        "kube-ovn": ["pkg/controller/", "pkg/webhook/", "pkg/apis/"],
    }),
    ("m5", "底层执行引擎", {
        "ovs": ["lib/", "ofproto/"],
        "ovn": ["controller/"],
        "kube-ovn": ["pkg/daemon/", "pkg/ovs/"],
    }),
    ("m6", "高性能路径 / 加速技术", {
        "ovs": ["lib/"],
        "ovn": ["controller/", "lib/"],
        "kube-ovn": ["pkg/daemon/", "fastpath/"],
    }),
    ("m7", "资源控制（QoS / 限流 / 调度）", {
        "ovs": ["lib/", "vswitchd/"],
        "ovn": ["northd/", "controller/"],
        "kube-ovn": ["pkg/controller/", "pkg/daemon/"],
    }),
    ("m8", "命令行与运维入口", {
        "ovs": ["utilities/", "vswitchd/"],
        "ovn": ["utilities/", "controller/"],
        "kube-ovn": ["cmd/kubectl-ko/", "cmd/", "pkg/ko/"],
    }),
    ("m9", "构建、测试与调试手段", {
        "ovs": ["tests/", "utilities/"],
        "ovn": ["tests/", "utilities/"],
        "kube-ovn": ["test/", "Makefile", "hack/"],
    }),
]

C_EXTS = (".c", ".h")
GO_EXTS = (".go",)


def sh(cmd, cwd):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True).stdout.strip()


def git_head(path):
    return {
        "commit": sh(["git", "log", "-1", "--format=%H"], path),
        "date": sh(["git", "log", "-1", "--format=%ad", "--date=short"], path),
        "subject": sh(["git", "log", "-1", "--format=%s"], path),
    }


def count_files(path, prefixes, exts, skip_tests=False):
    """统计某目录前缀下的文件数与总行数（跳过测试文件与会话缓存）。"""
    n = lines = 0
    for pre in prefixes:
        p = os.path.join(path, pre.rstrip("/"))
        if os.path.isfile(p):
            files = [p]
        elif os.path.isdir(p):
            files = []
            for root, dirs, fs in os.walk(p):
                dirs[:] = [d for d in dirs if d not in (".git", ".deps", "node_modules")]
                for f in fs:
                    if f.endswith(exts):
                        files.append(os.path.join(root, f))
        else:
            continue
        for f in files:
            base = os.path.basename(f)
            if skip_tests and ("_test." in base or base.startswith("test_")):
                continue
            try:
                with open(f, "rb") as fh:
                    lines += fh.read().count(b"\n") + 1
            except OSError:
                continue
            n += 1
    return n, lines


def repo_meta(name):
    path = REPOS[name]
    meta = git_head(path)
    meta["path"] = path
    meta["head"] = meta["commit"][:10]
    if name == "kube-ovn":
        with open(os.path.join(path, "VERSION")) as f:
            meta["version"] = f.read().strip()
    elif name in ("ovs", "ovn"):
        ac = os.path.join(path, "configure.ac")
        with open(ac, encoding="utf-8", errors="ignore") as f:
            m = re.search(r"AC_INIT\([^,]+,\s*([^,]+),", f.read())
        meta["version"] = m.group(1) if m else ""
    return meta


# ----------------------------------------------------------------- 结构体
def scan_c_struct(path, rel, name, max_fields=60):
    """从 C 头/源文件里抽 `struct name { ... };` 的字段。

    只收「形如 `类型 字段名;` 或 `类型 字段名; /* 注释 */`」的行；
    函数指针、嵌套匿名 struct、位域等复杂写法跳过（记进 skipped 供人工确认）。
    """
    full = os.path.join(path, rel)
    if not os.path.isfile(full):
        return None
    lines = open(full, encoding="utf-8", errors="ignore").read().split("\n")
    start = None
    for i, line in enumerate(lines, 1):
        if re.match(r"^struct\s+%s\s*\{" % re.escape(name), line):
            start = i
            break
    if start is None:
        return None
    fields, skipped = [], 0
    for i in range(start, min(len(lines), start + 400)):
        line = lines[i]
        if i > start and re.match(r"^\};", line):
            break
        s = line.strip()
        if not s or s.startswith("*") or s.startswith("/*") or s.startswith("//"):
            continue
        if "(" in s and ")" in s:  # 函数指针 / 宏
            skipped += 1
            continue
        # 去掉行尾注释再判
        s2 = s.split("/*")[0].strip()
        if not s2.endswith(";"):
            skipped += 1
            continue
        body = s2[:-1].strip()
        # 可能一行多个字段（`int a, b;`）
        parts = body.split(",")
        first = parts[0].strip()
        m = re.match(r"^(.*?)([A-Za-z_]\w*)$", first)
        if not m:
            skipped += 1
            continue
        typ, fname = m.group(1).strip(), m.group(2)
        if not typ or fname in ("struct", "enum", "union"):
            skipped += 1
            continue
        fields.append({"name": fname, "type": typ, "line": i + 1})
        for extra in parts[1:]:
            e = extra.strip()
            if re.fullmatch(r"[A-Za-z_]\w*", e):
                fields.append({"name": e, "type": typ, "line": i + 1})
        if len(fields) >= max_fields:
            break
    return {"name": name, "file": rel, "line": start, "fields": fields, "skipped": skipped}


def scan_go_struct(path, rel, name, max_fields=60):
    """从 Go 文件里抽 `type Name struct { ... }` 的字段与 json tag。"""
    full = os.path.join(path, rel)
    if not os.path.isfile(full):
        return None
    lines = open(full, encoding="utf-8", errors="ignore").read().split("\n")
    start = None
    for i, line in enumerate(lines, 1):
        if re.match(r"^type\s+%s\s+struct\s*\{" % re.escape(name), line):
            start = i
            break
    if start is None:
        return None
    fields, skipped = [], 0
    for i in range(start, min(len(lines), start + 300)):
        line = lines[i]
        s = line.strip()
        if re.match(r"^\}", s):
            break
        if not s or s.startswith("//"):
            continue
        m = re.match(r"^([A-Za-z_]\w*)\s+([^\s`]+)?\s*(?:`([^`]*)`)?", s)
        if not m:
            skipped += 1
            continue
        json_tag = ""
        tag = m.group(3) or ""
        jm = re.search(r'json:"([^",]+)', tag)
        if jm:
            json_tag = jm.group(1)
        fields.append({"name": m.group(1), "type": m.group(2) or "", "line": i + 1, "json": json_tag})
        if len(fields) >= max_fields:
            break
    return {"name": name, "file": rel, "line": start, "fields": fields, "skipped": skipped}


# ----------------------------------------------------------------- 参数
def scan_ovs_other_config():
    """OVS 的参数主要不是命令行，而是 OVSDB 里的 other_config 键。

    从 vswitchd/vswitch.xml 里抽 `<column name="other_config" key="xxx"`，
    同时把紧跟的 <dd> 第一段当说明。这是官方参数文档，比硬编码可靠。
    """
    rel = "vswitchd/vswitch.xml"
    lines = open(os.path.join(REPOS["ovs"], rel), encoding="utf-8", errors="ignore").read().split("\n")
    out = []
    for i, line in enumerate(lines, 1):
        m = re.search(r'<column name="other_config" key="([^"]+)"', line)
        if not m:
            continue
        key = m.group(1)
        # 描述体在 <p>...</p> 里，不是 <dd>（实测 vswitch.xml 用 <p>）。
        # 从当前行起往下收，直到 </column>。
        seg, j = [], i
        while j < len(lines) and "</column>" not in lines[j]:
            seg.append(lines[j])
            j += 1
        seg.append(lines[j] if j < len(lines) else "")
        txt = " ".join(seg)
        # 去掉类型属性段（type='{...}'>），否则会混进描述开头
        txt = re.sub(r"^.*?type='[^']*'[^>]*>", "", txt)
        txt = re.sub(r"<p>|</p>", " ", txt)
        txt = re.sub(r"<[^>]+>", " ", txt)
        txt = re.sub(r"\s+", " ", txt).strip()
        # 默认值：从文本里抓 "default is X" / "defaults to X"
        dm = re.search(r"[Dd]efault(?: is|s to|:)\s*([^.,;]{1,40})", txt)
        default = dm.group(1).strip() if dm else ""
        out.append({"name": key, "line": i, "desc": txt[:500], "defaultText": default})
    return out


def scan_ovn_options():
    """OVN 守护进程的 CLI 选项：从 long_options[] 数组里抽名字。"""
    files = [
        ("ovn-northd", "northd/ovn-northd.c"),
        ("ovn-controller", "controller/ovn-controller.c"),
        ("ovn-nbctl", "utilities/ovn-nbctl.c"),
        ("ovn-sbctl", "utilities/ovn-sbctl.c"),
    ]
    out = []
    for comp, rel in files:
        full = os.path.join(REPOS["ovn"], rel)
        if not os.path.isfile(full):
            continue
        lines = open(full, encoding="utf-8", errors="ignore").read().split("\n")
        # 先找 long_options 数组的起止
        start = None
        for i, line in enumerate(lines, 1):
            if "long_options[]" in line and "=" in line:
                start = i
                break
        if start is None:
            continue
        for i in range(start, min(len(lines), start + 200)):
            s = lines[i].strip()
            if s.startswith("};"):
                break
            m = re.match(r'\{\s*"([a-z0-9][a-z0-9-]*)"', s)
            if m:
                out.append({"name": m.group(1), "component": comp, "file": rel, "line": i + 1})

    # long_options[] 里大量选项来自宏，不展开就会漏（实测 17 -> 40+）。
    # 宏在别处定义，逐个文件手工登记，比写通用 C 宏展开器稳。
    macros = [
        ("ovn", "lib/ovn-util.h", "OVN_DAEMON_LONG_OPTIONS"),
        ("ovs", "lib/daemon.h", "DAEMON_LONG_OPTIONS"),
        ("ovs", "lib/vlog.h", "VLOG_LONG_OPTIONS"),
        ("ovs", "lib/stream-ssl.h", "STREAM_SSL_LONG_OPTIONS"),
    ]
    seen = {(o["component"], o["name"]) for o in out}
    for repo, rel, macro in macros:
        full = os.path.join(REPOS[repo], rel)
        if not os.path.isfile(full):
            continue
        lines = open(full, encoding="utf-8", errors="ignore").read().split("\n")
        on = False
        for i, line in enumerate(lines, 1):
            if re.match(r"^#define\s+%s\b" % macro, line):
                on = True
                continue
            if on:
                if line.strip() and not line.rstrip().endswith("\\"):
                    on = False
                    continue
                m = re.match(r'\s*\{"([a-z0-9][a-z0-9-]*)"', line)
                if m:
                    for comp in (["ovn-northd", "ovn-controller"] if repo == "ovn" else
                                 ["ovs-vswitchd", "ovsdb-server"]):
                        key = (comp, m.group(1))
                        if key not in seen:
                            seen.add(key)
                            out.append({"name": m.group(1), "component": comp,
                                        "file": rel, "line": i, "viaMacro": macro})
    return out


def scan_ovn_ctl_commands():
    """ovn-nbctl / ovn-sbctl 的子命令表。运维排障时真正敲的就是这些。"""
    out = {}
    for name, rel, arr in [
        ("ovn-nbctl", "utilities/ovn-nbctl.c", "nbctl_commands"),
        ("ovn-sbctl", "utilities/ovn-sbctl.c", "sbctl_commands"),
    ]:
        full = os.path.join(REPOS["ovn"], rel)
        if not os.path.isfile(full):
            continue
        lines = open(full, encoding="utf-8", errors="ignore").read().split("\n")
        start = None
        for i, line in enumerate(lines, 1):
            if arr in line and "=" in line and "[" in line:
                start = i
                break
        if start is None:
            continue
        # 不能用「行首是 } 就结束」：数组里的选项字符串可能以 } 开头（如 "{SWITCH | PORTGROUP} ..."），
        # 会提前截断（实测 nbctl 只数到 29，真实 121）。改用花括号深度配平。
        cmds = []
        depth = 0
        started = False
        for i in range(start - 1, len(lines)):
            line = lines[i]
            m = re.match(r'\s*\{\s*"([a-z0-9][a-z0-9-]*)"', line)
            if m and depth == 1:
                cmds.append({"name": m.group(1), "line": i + 1})
            for ch in line:
                if ch == "{":
                    depth += 1
                    started = True
                elif ch == "}":
                    depth -= 1
            if started and depth == 0:
                break
        out[name] = {"file": rel, "start": start, "count": len(cmds), "commands": cmds}
    return out


def _count_array(path, rel, arr):
    """数一个 `static const struct xxx_commands[] = { {...} };` 数组里的命令条数。

    用花括号深度配平判断结束，不靠「行首是 }」——命令的用法字符串可能以 } 开头。
    """
    full = os.path.join(path, rel)
    if not os.path.isfile(full):
        return None
    lines = open(full, encoding="utf-8", errors="ignore").read().split("\n")
    start = None
    for i, line in enumerate(lines, 1):
        if arr in line and "=" in line and "{" in line:
            start = i
            break
    if start is None:
        return None
    cmds = []
    depth = 0
    started = False
    for i in range(start - 1, len(lines)):
        line = lines[i]
        m = re.match(r'\s*\{\s*"([a-z0-9][a-z0-9-]*)"', line)
        if m and depth == 1:
            cmds.append({"name": m.group(1), "line": i + 1})
        for ch in line:
            if ch == "{":
                depth += 1
                started = True
            elif ch == "}":
                depth -= 1
        if started and depth == 0:
            break
    return {"file": rel, "start": start, "count": len(cmds), "commands": cmds}


def scan_ovs_ctl_commands():
    """OVS 的 CLI 子命令表：ovs-vsctl / ovs-ofctl / ovs-dpctl。

    注意 ovs-dpctl 的命令表不在 utilities/ovs-dpctl.c（那只是个 200 多行的薄壳），
    而在 lib/dpctl.c 的 all_commands[]——运维时敲的 `ovs-dpctl dump-flows`
    真正实现在这里。
    """
    out = {}
    for name, rel, arr in [
        ("ovs-vsctl", "utilities/ovs-vsctl.c", "vsctl_commands[]"),
        ("ovs-ofctl", "utilities/ovs-ofctl.c", "all_commands[]"),
        ("ovs-dpctl", "lib/dpctl.c", "all_commands[]"),
    ]:
        r = _count_array(REPOS["ovs"], rel, arr)
        if r:
            out[name] = r
    return out


def scan_tests():
    """三个仓库的测试规模：.at 集成测试文件数、Go 单测文件数。"""
    res = {}

    def count_glob(repo, sub, suffix, recursive=False):
        base = os.path.join(REPOS[repo], sub)
        n = 0
        if not os.path.isdir(base):
            return 0
        if recursive:
            for root, dirs, fs in os.walk(base):
                dirs[:] = [d for d in dirs if d != ".git"]
                n += sum(1 for f in fs if f.endswith(suffix))
        else:
            n = sum(1 for f in os.listdir(base) if f.endswith(suffix))
        return n

    res["ovs"] = {"at": count_glob("ovs", "tests", ".at"),
                  "py": count_glob("ovs", "tests", ".py")}
    res["ovn"] = {"at": count_glob("ovn", "tests", ".at")}
    res["kube-ovn"] = {"go_test": count_glob("kube-ovn", "", "_test.go", recursive=True),
                       "e2e_dirs": len([d for d in os.listdir(os.path.join(REPOS["kube-ovn"], "test/e2e"))])
                       if os.path.isdir(os.path.join(REPOS["kube-ovn"], "test/e2e")) else 0}
    return res


# 要采集的结构体：三仓库里排障与读代码最常撞见的那些。
# (repo, 相对路径, 结构体名)。这个名字必须与源码里 `struct X {` / `type X struct {` 完全一致。
STRUCT_TARGETS = [
    ("ovs", "ofproto/ofproto-dpif-upcall.c", "udpif"),
    ("ovs", "ofproto/ofproto-dpif-upcall.c", "upcall"),
    ("ovs", "ofproto/ofproto-dpif-upcall.c", "udpif_key"),
    ("ovs", "ofproto/ofproto-dpif-xlate.c", "xlate_ctx"),
    ("ovs", "vswitchd/bridge.c", "bridge"),
    ("ovs", "lib/dpif-netdev-thread.h", "dp_netdev_pmd_thread"),
    ("ovs", "lib/dpif-netdev-flow.h", "dp_netdev_flow"),
    ("ovs", "lib/dpif-netdev-dpcls.h", "dpcls_subtable"),
    ("ovs", "lib/dpif-netdev-dfc.h", "dfc_cache"),
    ("ovn", "controller/ofctrl.c", "ovn_flow"),
    ("ovn", "controller/lflow.h", "lflow_ctx_in"),
    ("ovn", "northd/lflow-mgr.h", "lflow_table"),
    ("ovn", "lib/inc-proc-eng.h", "engine_node"),
    ("ovn", "lib/ovn-parallel-hmap.h", "worker_pool"),
    ("kube-ovn", "pkg/request/cniserver.go", "CniRequest"),
    ("kube-ovn", "pkg/request/cniserver.go", "CNIPlan"),
    ("kube-ovn", "pkg/request/cniserver.go", "CniResponse"),
    ("kube-ovn", "pkg/request/cniserver.go", "CNIExecutionResult"),
]


def scan_structs():
    out = []
    for repo, rel, name in STRUCT_TARGETS:
        fn = scan_go_struct if repo == "kube-ovn" else scan_c_struct
        r = fn(REPOS[repo], rel, name)
        if r is None:
            print("!! 结构体未找到: %s %s %s" % (repo, rel, name))
            continue
        r["repo"] = repo
        r["lang"] = "go" if repo == "kube-ovn" else "c"
        out.append(r)
    return out


def scan_kubeovn_flags():
    """Kube-OVN 的 pflag 注册：两种写法都抓。"""
    files = [
        ("controller", "pkg/controller/config.go"),
        ("daemon", "pkg/daemon/config.go"),
        ("webhook", "cmd/webhook/server.go"),
    ]
    out = []
    for comp, rel in files:
        full = os.path.join(REPOS["kube-ovn"], rel)
        if not os.path.isfile(full):
            continue
        lines = open(full, encoding="utf-8", errors="ignore").read().split("\n")
        for i, line in enumerate(lines, 1):
            # pflag.String("name", default, "usage")  /  pflag.StringVar(&x, "name", default, "usage")
            m = re.search(r'pflag\.(String|Bool|Int|Int64|Uint|Duration|StringVar|BoolVar|IntVar|Int64Var|StringSlice)\(\s*(?:&[\w\.]+\s*,\s*)?"([^"]+)"\s*,\s*([^,]+),\s*"', line)
            if m:
                out.append({"name": m.group(2), "kind": m.group(1), "default": m.group(3).strip(),
                            "component": comp, "file": rel, "line": i})
    return out


def scan_schemas():
    """OVN 的 OVSDB schema：表名、列数、版本。OVS 的 vswitch.ovsschema 同理。"""
    res = {}
    for label, repo, rel in [
        ("ovn-nb", "ovn", "ovn-nb.ovsschema"),
        ("ovn-sb", "ovn", "ovn-sb.ovsschema"),
        ("ovn-ic-nb", "ovn", "ovn-ic-nb.ovsschema"),
        ("ovn-ic-sb", "ovn", "ovn-ic-sb.ovsschema"),
        ("ovs", "ovs", "vswitchd/vswitch.ovsschema"),
    ]:
        p = os.path.join(REPOS[repo], rel)
        if not os.path.isfile(p):
            continue
        d = json.load(open(p, encoding="utf-8"))
        tables = []
        for t, v in sorted(d["tables"].items()):
            tables.append({"name": t, "columns": len(v.get("columns", {})), "max_rows": v.get("maxRows")})
        res[label] = {
            "version": d.get("version", "").split(".")[0],
            "count": len(tables),
            "columns": sum(t["columns"] for t in tables),
            "tables": tables,
            "file": rel,
        }
    return res


def scan_crds():
    """Kube-OVN 的 CRD 清单：从 charts 的 crds 目录抽文件名与 kind。"""
    base = os.path.join(REPOS["kube-ovn"], "charts/kube-ovn-v2/crds")
    out = []
    if not os.path.isdir(base):
        return out
    for f in sorted(os.listdir(base)):
        if not f.endswith(".yaml"):
            continue
        txt = open(os.path.join(base, f), encoding="utf-8", errors="ignore").read()
        kind = ""
        m = re.search(r"kind:\s*(\w+)", txt)
        if m:
            kind = m.group(1)
        # 只收 CustomResourceDefinition 的，Kustomize 里可能有别的
        out.append({"file": "charts/kube-ovn-v2/crds/" + f, "kind": kind})
    return out


def scan_code_volume():
    """三仓库 × 九模块的体量。"""
    res = {}
    for repo in REPOS:
        res[repo] = {}
        for mid, title, prefs in MODULES:
            pre = prefs[repo]
            exts = GO_EXTS if repo == "kube-ovn" else C_EXTS
            n, lines = count_files(REPOS[repo], pre, exts, skip_tests=True)
            res[repo][mid] = {"files": n, "lines": lines}
    return res


def scan_overall():
    res = {}
    for repo in REPOS:
        exts = GO_EXTS if repo == "kube-ovn" else C_EXTS
        n, lines = count_files(REPOS[repo], [""], exts, skip_tests=True)
        res[repo] = {"files": n, "lines": lines}
    return res


def scan_entries():
    """各仓库的二进制入口。"""
    out = {}
    # OVS：utilities/ 下的 main() 与 vswitchd、ovsdb-server
    ovs_entries = [
        ("ovs-vswitchd", "vswitchd/ovs-vswitchd.c", "main"),
        ("ovsdb-server", "ovsdb/ovsdb-server.c", "main"),
        ("ovs-vsctl", "utilities/ovs-vsctl.c", "main"),
        ("ovs-ofctl", "utilities/ovs-ofctl.c", "main"),
        ("ovs-appctl", "utilities/ovs-appctl.c", "main"),
        ("ovs-dpctl", "utilities/ovs-dpctl.c", "main"),
        ("ovsdb-tool", "utilities/ovsdb-tool.c", "main"),
    ]
    out["ovs"] = []
    for name, rel, fn in ovs_entries:
        full = os.path.join(REPOS["ovs"], rel)
        if not os.path.isfile(full):
            continue
        lines = open(full, encoding="utf-8", errors="ignore").read().split("\n")
        ln = next((i for i, l in enumerate(lines, 1) if re.match(r"^main\(", l)), 0)
        out["ovs"].append({"name": name, "file": rel, "lines": len(lines), "main": ln})

    out["ovn"] = []
    for name, rel in [
        ("ovn-northd", "northd/ovn-northd.c"),
        ("ovn-controller", "controller/ovn-controller.c"),
        ("ovn-nbctl", "utilities/ovn-nbctl.c"),
        ("ovn-sbctl", "utilities/ovn-sbctl.c"),
        ("ovn-trace", "utilities/ovn-trace.c"),
        ("ovn-detrace", "utilities/ovn-detrace.in"),
    ]:
        full = os.path.join(REPOS["ovn"], rel)
        if not os.path.isfile(full):
            continue
        lines = open(full, encoding="utf-8", errors="ignore").read().split("\n")
        ln = next((i for i, l in enumerate(lines, 1) if re.match(r"^main\(", l)), 0)
        out["ovn"].append({"name": name, "file": rel, "lines": len(lines), "main": ln})

    out["kube-ovn"] = []
    for d in sorted(os.listdir(os.path.join(REPOS["kube-ovn"], "cmd"))):
        p = os.path.join(REPOS["kube-ovn"], "cmd", d)
        if not os.path.isdir(p):
            continue
        for f in sorted(os.listdir(p)):
            if not f.endswith(".go") or "_test" in f:
                continue
            txt = open(os.path.join(p, f), encoding="utf-8", errors="ignore").read()
            m = re.search(r"^func main\(\)", txt, re.M)
            if m:
                ln = txt[:m.start()].count("\n") + 1
                out["kube-ovn"].append({
                    "name": d + "/" + f[:-3], "file": "cmd/%s/%s" % (d, f),
                    "lines": txt.count("\n") + 1, "main": ln,
                })
                break
    return out


def scan_testsuite_at():
    """数 tests/automake.mk 里 `TESTSUITE_AT =` 这一串（m4_include 的 .at 文件）。

    它和「目录下有多少 .at」不是一回事：这份清单是被 include 进 testsuite.at 的，
    没列进去的 .at 只是辅助宏文件。计数用「反斜杠续行」的写法，撞到第一个不以反斜杠收尾的行就停。
    """
    out = {}
    for repo in ("ovs", "ovn"):
        rel = "tests/automake.mk"
        full = os.path.join(REPOS[repo], rel)
        if not os.path.isfile(full):
            continue
        lines = open(full, encoding="utf-8", errors="ignore").read().split("\n")
        start = None
        for i, line in enumerate(lines, 1):
            if re.match(r"^TESTSUITE_AT\s*=", line):
                start = i
                break
        if start is None:
            continue
        items = []
        for i in range(start - 1, len(lines)):
            line = lines[i]
            m = re.search(r"(tests/[A-Za-z0-9_.-]+\.at)", line)
            if m and i + 1 > start:
                items.append(m.group(1))
            if i + 1 > start and not line.rstrip().endswith("\\"):
                break
        out[repo] = {"count": len(items), "files": items}
    return out


def scan_unixctl():
    """数一数每个仓库注册了多少条 unixctl 命令（ovs-appctl / ovn-appctl 能敲的那些）。

    只认字面量注册：`unixctl_command_register("name", ...)`。动态拼名字的
    （如 dpctl/%s）另算一类，记在 dynamic 里——它们不是一条命令，是一族。
    """
    res = {}
    for repo, dirs in (("ovs", ["vswitchd", "ofproto", "lib", "ovsdb"]),
                       ("ovn", ["controller", "northd", "lib"])):
        base = REPOS[repo]
        n, dynamic = 0, 0
        for d in dirs:
            for root, ds, fs in os.walk(os.path.join(base, d)):
                ds[:] = [x for x in ds if x != ".git"]
                for f in fs:
                    if not f.endswith(".c"):
                        continue
                    txt = open(os.path.join(root, f), encoding="utf-8", errors="ignore").read()
                    n += len(re.findall(r'unixctl_command_register\(\s*"', txt))
                    dynamic += len(re.findall(r'unixctl_command_register\(\s*[a-z_]+,', txt))
        res[repo] = {"literal": n, "dynamic": dynamic}
    return res


def scan_ko_commands():
    """kubectl-ko 的子命令名：从 pkg/ko/*.go 的 cobra.Command{Use: "..."} 抽。"""
    base = os.path.join(REPOS["kube-ovn"], "pkg/ko")
    names = []
    if os.path.isdir(base):
        for f in sorted(os.listdir(base)):
            if not f.endswith(".go") or f.endswith("_test.go"):
                continue
            txt = open(os.path.join(base, f), encoding="utf-8", errors="ignore").read()
            for m in re.finditer(r'Use:\s*"([a-z][a-z0-9-]*)', txt):
                if m.group(1) not in names:
                    names.append(m.group(1))
    return sorted(names)


def main():
    facts = {
        "repos": {k: repo_meta(k) for k in REPOS},
        "overall": scan_overall(),
        "volume": scan_code_volume(),
        "entries": scan_entries(),
        "schemas": scan_schemas(),
        "crds": scan_crds(),
        "ovsOtherConfig": scan_ovs_other_config(),
        "ovnOptions": scan_ovn_options(),
        "ovnCtlCommands": scan_ovn_ctl_commands(),
        "ovsCtlCommands": scan_ovs_ctl_commands(),
        "tests": scan_tests(),
        "structs": scan_structs(),
        "kubeovnFlags": scan_kubeovn_flags(),
        "unixctl": scan_unixctl(),
        "koCommands": scan_ko_commands(),
        "testsuiteAt": scan_testsuite_at(),
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(facts, f, ensure_ascii=False, indent=1)
    print("repo baseline:")
    for k, v in facts["repos"].items():
        print("  %-8s %s %s  files=%d lines=%d" % (k, v["head"], v.get("version", ""),
                                                    facts["overall"][k]["files"], facts["overall"][k]["lines"]))
    print("volumes:")
    for repo in REPOS:
        print(" ", repo, {m: v["files"] for m, v in facts["volume"][repo].items()})
    print("entries:", {k: len(v) for k, v in facts["entries"].items()})
    print("schemas:", {k: (v["count"], v["columns"]) for k, v in facts["schemas"].items()})
    print("crds:", len(facts["crds"]))
    print("ovs other_config:", len(facts["ovsOtherConfig"]))
    print("ovn options:", len(facts["ovnOptions"]))
    print("ovn ctl cmds:", {k: v["count"] for k, v in facts["ovnCtlCommands"].items()})
    print("ovs ctl cmds:", {k: v["count"] for k, v in facts["ovsCtlCommands"].items()})
    print("tests:", facts["tests"])
    print("structs:", [(s["name"], len(s["fields"]), s["skipped"]) for s in facts["structs"]])
    print("kube-ovn flags:", len(facts["kubeovnFlags"]))
    print("unixctl:", facts["unixctl"])
    print("kubectl-ko cmds:", len(facts["koCommands"]), facts["koCommands"])
    print("testsuite_at:", {k: v["count"] for k, v in facts["testsuiteAt"].items()})
    print("->", OUT)


if __name__ == "__main__":
    main()
