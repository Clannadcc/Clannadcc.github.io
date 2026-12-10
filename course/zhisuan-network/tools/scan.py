#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描 ~/git/nccl，产出 data/facts.json（智算组网课）：
- NCCL_PARAM / DEFINE_NCCL_PARAM / ncclGetEnv 参数（env 名/默认值表达式/文件行号/描述）
- src/graph 与建链路径上的关键符号行号
- 核心结构体字段表（字段名/类型/注释/行号）
- PATH_* / LINK_* 宏及注释原文、带宽常量、搜索带宽档位数组、超时常量
- docs/userguide/source/env.rst 的参数文档段落
所有行号来自真实文件，不手抄。"""
import json
import os
import re
import subprocess

HOME = os.path.expanduser("~")
NCCL = os.path.join(HOME, "git/nccl")
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "facts.json")


def head(repo):
    return subprocess.check_output(["git", "-C", repo, "log", "-1", "--format=%h %cs"], text=True).strip()


def version():
    txt = open(os.path.join(NCCL, "makefiles/version.mk"), encoding="utf-8").read()
    d = dict(re.findall(r"^(NCCL_\w+)\s*:=\s*(\S+)", txt, re.M))
    return f"{d['NCCL_MAJOR']}.{d['NCCL_MINOR']}.{d['NCCL_PATCH']}"


def walk(sub, exts):
    for root, _, files in os.walk(os.path.join(NCCL, sub)):
        for f in sorted(files):
            if any(f.endswith(e) for e in exts):
                yield os.path.join(root, f)


def rel(path):
    return os.path.relpath(path, NCCL)


def lines_of(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def repo_stats():
    n_files, n_lines = 0, 0
    for p in walk("src", (".cc", ".h", ".cu", ".hpp")):
        n_files += 1
        n_lines += len(lines_of(p))
    return n_files, n_lines


def graph_stats():
    n_files, n_lines = 0, 0
    for p in walk("src/graph", (".cc", ".h")):
        n_files += 1
        n_lines += len(lines_of(p))
    return n_files, n_lines


# ---------------- 参数 ----------------
def scan_params():
    pat = re.compile(r'^\s*NCCL_PARAM\(\s*(\w+)\s*,\s*"([^"]+)"\s*,\s*(.+?)\)\s*;')
    out = []
    for p in walk("src", (".cc", ".h", ".cu")):
        for i, ln in enumerate(lines_of(p), 1):
            m = pat.match(ln)
            if m:
                out.append({"fn": "ncclParam" + m.group(1), "env": "NCCL_" + m.group(2),
                            "default": m.group(3).strip(), "kind": "NCCL_PARAM", "loc": f"{rel(p)}:{i}"})
    return out


def scan_define_params():
    out = []
    for p in walk("src", (".cc", ".h")):
        text = open(p, encoding="utf-8", errors="replace").read()
        for m in re.finditer(r"DEFINE_NCCL_PARAM\(\s*(\w+)\s*,\s*([\w:]+)\s*,\s*(NCCL_\w+)\s*,\s*([^,]+),", text):
            line = text[: m.start()].count("\n") + 1
            end = text.find(");", m.end())
            seg = text[m.end(): end if end > 0 else m.end() + 900]
            descs = re.findall(r'"((?:[^"\\]|\\.)*)"', seg)
            desc = " ".join(descs) if descs else ""
            out.append({"fn": m.group(1), "type": m.group(2), "env": m.group(3),
                        "default": m.group(4).strip(), "kind": "DEFINE_NCCL_PARAM",
                        "desc": desc, "loc": f"{rel(p)}:{line}"})
    return out


def scan_getenv():
    pat = re.compile(r'ncclGetEnv\("(NCCL_\w+)"\)')
    seen = {}
    for p in walk("src", (".cc", ".h", ".cu")):
        for i, ln in enumerate(lines_of(p), 1):
            for m in pat.finditer(ln):
                env = m.group(1)
                if env not in seen:
                    seen[env] = {"env": env, "loc": f"{rel(p)}:{i}"}
    return list(seen.values())


# ---------------- 符号 ----------------
SYMBOL_PATTERNS = [
    # (显示名, 匹配定义行的正则)
    r"^(?:static\s+)?(?:ncclResult_t|void|int|bool|float|int64_t)\s+(\w+)\(",
]


def scan_symbols():
    """收集 src/graph 全部函数定义 + init/transport 关键调用点。"""
    out = {}
    pat = re.compile(r"^(?:static\s+)?(?:ncclResult_t|void|int|bool|float|int64_t)\s+(nccl\w+|bootstrap\w+|followPath|addInterStep|mergePathType|exchangeValues|selectTransport)\s*\(")
    for sub in ("src/graph", "src"):
        files = walk(sub, (".cc",)) if sub == "src/graph" else [
            os.path.join(NCCL, f) for f in ("src/init.cc", "src/transport.cc", "src/bootstrap.cc",
                                            "src/misc/ibvwrap.cc", "src/transport/net.cc",
                                            "src/transport/nvls.cc", "src/transport/net_ib/connect.cc",
                                            "src/transport/net_ib/init.cc")]
        for p in files:
            for i, ln in enumerate(lines_of(p), 1):
                m = pat.match(ln)
                if m and m.group(1) not in out:
                    out[m.group(1)] = {"loc": f"{rel(p)}:{i}", "line": ln.strip()}
    return out


def find_line(path, needle, nth=1):
    """按文本定位行号（用于调用点/宏/常量），找不到抛错。"""
    hits = [i for i, ln in enumerate(lines_of(os.path.join(NCCL, path)), 1) if needle in ln]
    if len(hits) < nth:
        raise RuntimeError(f"{path}: {needle!r} hit#{nth} not found")
    return {"loc": f"{path}:{hits[nth-1]}", "text": lines_of(os.path.join(NCCL, path))[hits[nth-1]].strip()}


# ---------------- 宏与常量 ----------------
def scan_macros():
    """graph.h 的 PATH_* 宏 + 上方注释原文；topo.h 的 LINK_* 与带宽常量。"""
    out = {"paths": [], "links": [], "bw": []}
    gh = lines_of(os.path.join(NCCL, "src/include/graph.h"))
    for i, ln in enumerate(gh):
        m = re.match(r"#define (PATH_\w+)\s+(\S+)", ln)
        if m:
            cmt = gh[i - 1].strip().lstrip("/ ").strip() if i > 0 and gh[i - 1].strip().startswith("//") else ""
            out["paths"].append({"name": m.group(1), "val": m.group(2), "comment": cmt, "loc": f"src/include/graph.h:{i+1}"})
    th = lines_of(os.path.join(NCCL, "src/graph/topo.h"))
    for i, ln in enumerate(th):
        m = re.match(r"#define (LINK_\w+)\s+(\S+)", ln)
        if m:
            out["links"].append({"name": m.group(1), "val": m.group(2), "loc": f"src/graph/topo.h:{i+1}"})
        m = re.match(r"#define (\w*(?:_BW|BW_)\w*|\w+_BW)\s+([\d.]+)\s*(//.*)?", ln)
        if m:
            out["bw"].append({"name": m.group(1), "val": m.group(2),
                              "comment": (m.group(3) or "").lstrip("/ ").strip(), "loc": f"src/graph/topo.h:{i+1}"})
    # 搜索带宽档位数组（原样整行）
    sc = lines_of(os.path.join(NCCL, "src/graph/search.cc"))
    out["speedArrays"] = []
    for i, ln in enumerate(sc):
        m = re.match(r"float (\w*[sS]peedArray\w*)\[\]\s*=", ln)
        if m:
            # 数组可能跨行，收集到分号
            j, buf = i, ln
            while ";" not in buf and j + 1 < len(sc):
                j += 1
                buf += " " + sc[j].strip()
            vals = re.search(r"=\s*\{(.+?)\}", buf)
            nums = re.findall(r"[\d.]+", vals.group(1)) if vals else []
            out["speedArrays"].append({"name": m.group(1), "values": [float(x) for x in nums],
                                       "loc": f"src/graph/search.cc:{i+1}"})
    out["timeouts"] = []
    for i, ln in enumerate(sc):
        m = re.match(r"#define (NCCL_SEARCH\w*TIMEOUT\w*)\s+(.+)", ln)
        if m:
            expr = m.group(2).strip()
            val = eval(expr.replace("ULL", "").replace("<<", "<<")) if re.match(r"^[\d()<UL\s]+$", expr.replace("ULL", "")) else None
            out["timeouts"].append({"name": m.group(1), "expr": expr, "val": val, "loc": f"src/graph/search.cc:{i+1}"})
    return out


# ---------------- 结构体 ----------------
STRUCTS = [
    ("ncclTopoNode", "src/graph/topo.h"),
    ("ncclTopoSystem", "src/graph/topo.h"),
    ("ncclTopoLink", "src/graph/topo.h"),
    ("ncclTopoLinkList", "src/graph/topo.h"),
    ("ncclTopoGraph", "src/include/graph.h"),
    ("ncclTopoRanks", "src/include/graph.h"),
    ("ncclXmlNode", "src/graph/xml.h"),
    ("ncclPeerInfo", "src/include/transport.h"),
]


def scan_struct(name, path):
    lines = lines_of(os.path.join(NCCL, path))
    start = None
    for i, ln in enumerate(lines, 1):
        if re.match(rf"struct {name} \{{", ln):
            start = i
            break
    if start is None:
        raise RuntimeError(f"struct {name} not found in {path}")
    fields, depth, i = [], 0, start - 1
    field_pat = re.compile(r"^\s*((?:struct\s+|union\s+)?[\w:]+(?:\s*\*)*)\s+(\w+)\s*(\[[^\]]*\])?\s*;\s*(//.*)?")
    while i < len(lines):
        ln = lines[i]
        depth_before = depth
        depth += ln.count("{") - ln.count("}")
        if depth == 0 and i > start - 1:
            break
        # 只取顶层字段（depth==1 且非 union 内部）
        m = field_pat.match(ln)
        if m and depth == 1 and not ln.strip().startswith(("struct {", "union")):
            fields.append({"name": m.group(2), "type": (m.group(1) + (" " + m.group(3) if m.group(3) else "")).strip(),
                           "comment": (m.group(4) or "").lstrip("/ ").strip(), "line": i + 1})
        # 匿名 union/struct 的收尾行 "} gpu;" / "} attrs[..];" 也是顶层字段
        m2 = re.match(r"^\s*\}\s*(\w+)\s*(\[[^\]]*\])?\s*;\s*(//.*)?", ln)
        if m2 and depth >= 1 and depth_before > depth and not ln.strip().startswith("};"):
            fields.append({"name": m2.group(1), "type": ("union 成员 struct" if depth == 2 else "匿名 struct") + (" " + m2.group(2) if m2.group(2) else ""),
                           "comment": (m2.group(3) or "").lstrip("/ ").strip(), "line": i + 1})
        i += 1
    return {"type": name, "loc": f"{path}:{start}", "fields": fields}


# ---------------- 文档 ----------------
def scan_env_doc():
    """env.rst：每个 NCCL_* 小节标题行号 + 正文（截断 4000 字符）。"""
    p = "docs/userguide/source/env.rst"
    lines = lines_of(os.path.join(NCCL, p))
    out = []
    for i, ln in enumerate(lines):
        if re.match(r"^NCCL_\w+$", ln.strip()) and i + 1 < len(lines) and set(lines[i + 1].strip()) == {"-"}:
            j = i + 2
            body = []
            while j < len(lines):
                if re.match(r"^NCCL_\w+$", lines[j].strip()) and j + 1 < len(lines) and set(lines[j + 1].strip()) == {"-"}:
                    break
                body.append(lines[j])
                j += 1
            out.append({"env": ln.strip(), "loc": f"{p}:{i+1}", "body": "\n".join(body)[:4000]})
    return out


def main():
    n_files, n_lines = repo_stats()
    g_files, g_lines = graph_stats()
    facts = {
        "meta": {
            "repo": "~/git/nccl", "version": version(), "head": head(NCCL),
            "srcFiles": n_files, "srcLoc": n_lines, "graphFiles": g_files, "graphLoc": g_lines,
        },
        "ncclParams": scan_params(),
        "ncclDefineParams": scan_define_params(),
        "ncclGetenv": scan_getenv(),
        "ncclSymbols": scan_symbols(),
        "macros": scan_macros(),
        "structs": [scan_struct(n, p) for n, p in STRUCTS],
        "envDoc": scan_env_doc(),
        # 关键调用点/证据行（文本定位，非手抄）
        "callSites": {
            "initGetSystem": find_line("src/init.cc", "ncclTopoGetSystem(comm, &comm->topo)"),
            "initComputePaths1": find_line("src/init.cc", "ncclTopoComputePaths(comm->topo, comm)"),
            "initTrim": find_line("src/init.cc", "ncclTopoTrimSystem(comm->topo, comm)"),
            "initComputePaths2": find_line("src/init.cc", "ncclTopoComputePaths(comm->topo, comm)", 2),
            "initSearchInit": find_line("src/init.cc", "ncclTopoSearchInit(comm->topo)"),
            "initRingCompute": find_line("src/init.cc", "ncclTopoCompute(comm->topo, ringGraph)"),
            "initTreeCompute": find_line("src/init.cc", "ncclTopoCompute(comm->topo, treeGraph)"),
            "initNvlsCompute": find_line("src/init.cc", "ncclTopoCompute(comm->topo, nvlsGraph)"),
            "initPostset": find_line("src/init.cc", "ncclTopoPostset(comm, nodesFirstRank"),
            "initAllGather1": find_line("src/init.cc", "bootstrapAllGather(comm->bootstrap, comm->peerInfo"),
            "initAllGather3": find_line("src/init.cc", "bootstrapAllGather(comm->bootstrap, allGather3Data"),
            "initNetInit": find_line("src/init.cc", "ncclNetInit(comm)"),
            "topoFileEnv": find_line("src/graph/topo.cc", 'ncclGetEnv("NCCL_TOPO_FILE")'),
            "topoDefaultXml": find_line("src/graph/topo.cc", "virtualTopology.xml"),
            "topoFillGpuCall": find_line("src/graph/topo.cc", "ncclTopoFillGpu(xml, busId, &node)"),
            "topoFusion": find_line("src/graph/topo.cc", "bootstrapIntraNodeAllGather(comm->bootstrap"),
            "topoFuseLoop": find_line("src/graph/topo.cc", "ncclTopoFuseXml(xml, peerXml)"),
            "topoDump": find_line("src/graph/topo.cc", "ncclTopoDumpXmlToFile(dumpXmlFile, xml)"),
            "topoFromXml": find_line("src/graph/topo.cc", "ncclTopoGetSystemFromXml(xml, system, getHostHash())"),
            "netBw": find_line("src/graph/topo.cc", "net->net.bw = mbps / 8000.0"),
            "netBwFallback": find_line("src/graph/topo.cc", "mbps = 10000"),
            "railKey": find_line("src/graph/topo.cc", "Create the unique key per device"),
            "railKeyIndex": find_line("src/graph/topo.cc", "ncclTopoGetNetRailKeyIndex(struct ncclTopoNetRailKeyList* list"),
            "railPlane": find_line("src/graph/topo.cc", "ncclTopoGetRailPlane(struct ncclTopoNetRailKeyList* list"),
            "pxnComment": find_line("src/graph/paths.cc", "Check whether we can access the NIC through another NVLink-connected GPU"),
            "pxnCond1": find_line("src/graph/paths.cc", "peerNode->paths[NET][n].type <= pxnType"),
            "pxnCond2": find_line("src/graph/paths.cc", "peerNode->paths[GPU][g].type <= PATH_NVL"),
            "pxnCond4": find_line("src/graph/paths.cc", "has either higher bw to that NIC"),
            "pxnType": find_line("src/graph/paths.cc", "if (tx == GPU) path->type = PATH_PXN"),
            "gdrLevelDefault": find_line("src/graph/paths.cc", "int netGdrLevel = PATH_PXB"),
            "gdrDistance": find_line("src/graph/paths.cc", "if (distance > netGdrLevel)"),
            "gdrPxnProxy": find_line("src/graph/paths.cc", "In case of PXN, use the intermediate GPU distance instead"),
            "p2pLevelCall": find_line("src/graph/paths.cc", '"NCCL_P2P_DISABLE", "NCCL_P2P_LEVEL"'),
            "gdrLevelCall": find_line("src/graph/paths.cc", '"NCCL_NET_GDR_LEVEL"'),
            "pathPxb": find_line("src/graph/paths.cc", "newType = PATH_PXB"),
            "pathPhb": find_line("src/graph/paths.cc", "newType = PATH_PHB"),
            "pathNvb": find_line("src/graph/paths.cc", "newType = PATH_NVB"),
            "crossNicParam": find_line("src/graph/search.cc", 'NCCL_PARAM(CrossNic, "CROSS_NIC", 2)'),
            "checkNetPlane": find_line("src/graph/search.cc", "Always forbid connections between different networking planes"),
            "checkNetRail": find_line("src/graph/search.cc", "net->net.railId != startNet->net.railId"),
            "checkNetTree": find_line("src/graph/search.cc", "Trees are symmetric"),
            "searchTimeoutCmt": find_line("src/graph/search.cc", "Try to keep all searchs within one second"),
            "searchRecCall": find_line("src/graph/search.cc", "ncclTopoSearchRec(system, tmpGraph, graph, &time)"),
            "searchCrossNicRetry": find_line("src/graph/search.cc", "Try again with crossNic if permitted"),
            "searchBwDecrease": find_line("src/graph/search.cc", "Decrease bw until we find a solution"),
            "graphFileEnv": find_line("src/graph/search.cc", 'ncclGetEnv("NCCL_GRAPH_FILE")'),
            "scatterParam": find_line("src/graph/search.cc", 'NCCL_PARAM(ScatterEnable, "MNNVL_SCATTER_NETS_ENABLE", 1)'),
            "mnnvlRailParam": find_line("src/graph/search.cc", 'NCCL_PARAM(MnnvlRailPerHost, "MNNVL_RAIL_PER_HOST", -1)'),
            "alternateRings": find_line("src/graph/connect.cc", "Alternate rings to avoid crossing rails"),
            "exchangeRing": find_line("src/graph/connect.cc", "exchangeValues(allTopoRanks[r]->ringRecv + c"),
            "transportsArray": find_line("src/transport.cc", "ncclTransports[NTRANSPORTS]"),
            "canConnectLoop": find_line("src/transport.cc", "transport->canConnect(&ret, comm, graph, myInfo, peerInfo)"),
            "ibRailHint": find_line("src/misc/ibvwrap.cc", "the NICs are not cross-rail connected"),
            "ibGidHint": find_line("src/misc/ibvwrap.cc", "an incorrect GID index is forced"),
            "ibQpRc": find_line("src/transport/net_ib/connect.cc", "qpCreateAttrs.type = IBV_QPT_RC"),
            "ibRailPolicyEnv": find_line("src/transport/net_ib/init.cc", 'ncclGetEnv("NCCL_IB_RAIL_POLICY")'),
            "ibCx9Rail": find_line("src/transport/net_ib/init.cc", "ncclIbCx9RailId(enum ncclIbRailPolicy policy"),
            "socketIfname": find_line("src/misc/socket.cc", 'ncclGetEnv("NCCL_SOCKET_IFNAME")'),
            "buffSizeDefault": find_line("src/init.cc", "#define DEFAULT_BUFFSIZE"),
            "buffSizeParam": find_line("src/init.cc", 'NCCL_PARAM(BuffSize, "BUFFSIZE", -2)'),
            "sysfsProbe": find_line("src/graph/xml.cc", "ncclTopoGetXmlFromSys(struct ncclXmlNode* pciNode"),
            "fillGpuDef": find_line("src/graph/xml.cc", "ncclTopoFillGpu(struct ncclXml* xml"),
            "fillNetDef": find_line("src/graph/xml.cc", "ncclTopoFillNet(struct ncclXml* xml"),
            "maxLinksCmt": find_line("src/graph/topo.h", "Allows for up to 32 NICs per node on GB200-NVL72"),
            "maxNodesCmt": find_line("src/include/graph.h", "Allows for up to 576 GPUs"),
            "intelOverhead": find_line("src/graph/topo.h", "INTEL_P2P_OVERHEAD"),
            "cpuNumaCmt": find_line("src/graph/topo.h", "#define CPU 3"),
        },
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(facts, f, ensure_ascii=False, indent=1)
    print(f"facts.json written: {len(facts['ncclParams'])} NCCL_PARAM, "
          f"{len(facts['ncclDefineParams'])} DEFINE, {len(facts['ncclGetenv'])} getenv, "
          f"{len(facts['ncclSymbols'])} symbols, {len(facts['structs'])} structs, "
          f"{len(facts['envDoc'])} doc sections, {len(facts['callSites'])} call sites")


if __name__ == "__main__":
    main()