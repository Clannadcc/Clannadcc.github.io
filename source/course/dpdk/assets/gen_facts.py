#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DPDK 学习报告结构性事实生成器。
所有字段表 / 行号映射 / 参数默认值都从 ~/git/dpdk 源码解析，禁止手抄。
输出 assets/data.js（window.DPDK_DATA = {...}）。
用法: python3 gen_facts.py [dpdk_repo_path]
"""
import json
import os
import re
import subprocess
import sys

REPO = os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else "~/git/dpdk")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.js")


def read(path):
    with open(os.path.join(REPO, path), encoding="utf-8") as f:
        return f.read().splitlines()


def commit():
    return subprocess.check_output(
        ["git", "-C", REPO, "rev-parse", "HEAD"], text=True).strip()


def version():
    return read("VERSION")


# ---------- 1. struct 字段解析 ----------
def parse_struct(path, struct_name):
    """解析 C struct 顶层字段: 返回 [{name, type, line, comment}]。
    处理注释剥离、union/嵌套 struct 折叠为一个字段。"""
    lines = read(path)
    # 找 struct 开头
    start = None
    pat = re.compile(r"struct\s+(?:__rte_cache_aligned\s+)?%s\s*\{" % re.escape(struct_name))
    for i, ln in enumerate(lines):
        if pat.search(ln):
            start = i
            break
    if start is None:
        return []
    # 收集到匹配的 '}' 结束（深度计数），先做去注释（保留行号）
    depth = 0
    body = []
    in_block_comment = False
    for i in range(start, len(lines)):
        raw = lines[i]
        s = raw
        # 提取行尾注释作为 doc
        doc = ""
        m = re.search(r"/\*\*<?\s*(.*?)\s*\*/", s)
        if m:
            doc = m.group(1)
        # 逐字符去注释，跟踪块注释状态
        clean = []
        j = 0
        while j < len(s):
            if in_block_comment:
                k = s.find("*/", j)
                if k == -1:
                    j = len(s)
                else:
                    in_block_comment = False
                    j = k + 2
            elif s.startswith("/*", j):
                in_block_comment = True
                j += 2
            elif s.startswith("//", j):
                break
            else:
                clean.append(s[j])
                j += 1
        code = "".join(clean)
        # union { / struct { 开头（含匿名嵌套里的具名 union）也要记入 body
        depth += code.count("{") - code.count("}")
        body.append((i + 1, code, doc))
        if depth == 0 and i > start:
            break
    fields = []
    nest = 0
    pending_doc = []
    pending_start = None
    stmt = ""
    stmt_line = None
    pp_stack = []  # 条件编译分支标记
    for lineno, code, doc in body[1:]:
        pp = re.match(r"\s*#\s*(if\w*|else|elif|endif)\b(.*)", code)
        if pp:
            kw, rest = pp.group(1), pp.group(2).strip()
            if kw.startswith("if"):
                pp_stack.append("#" + kw + " " + rest)
            elif kw in ("else", "elif") and pp_stack:
                pp_stack[-1] = "#else of " + pp_stack[-1].lstrip("#")
            elif kw == "endif" and pp_stack:
                pp_stack.pop()
            continue
        if doc:
            pending_doc.append(doc)
        stripped = code.strip()
        if not stripped:
            continue
        opens = code.count("{")
        closes = code.count("}")
        if nest == 0 and pending_start is None:
            pending_start = lineno
        if stmt_line is None:
            stmt_line = lineno
        stmt += " " + code
        nest += opens - closes
        if nest == 0 and ";" in code:
            # 完整声明
            decl = stmt.strip().rstrip(";").strip()
            decl = re.sub(r"\s+", " ", decl)
            # 匿名 union/struct：展开其顶层成员（以第一个成员名为代表）
            manon = re.match(r"(union|struct)\s*(?:__rte_cache_aligned\s*)?\{(.*)\}$", decl)
            if manon:
                inner = manon.group(2)
                # 取顶层第一个成员声明
                d2 = 0; first = ""
                for ch in inner:
                    if ch == "{": d2 += 1
                    elif ch == "}": d2 -= 1
                    first += ch
                    if ch == ";" and d2 == 0:
                        break
                mfirst = re.search(r"([A-Za-z_]\w*)\s*(\[[^\]]*\])?\s*;\s*$", first.strip())
                if mfirst:
                    fields.append({
                        "name": mfirst.group(1),
                        "type": "匿名%s成员之一" % ("联合体" if manon.group(1)=="union" else "结构体"),
                        "line": stmt_line,
                        "doc": " ".join(pending_doc)[:220],
                        "path": path,
                        "cond": " / ".join(pp_stack) if pp_stack else "",
                    })
                stmt = ""; stmt_line = None; pending_doc = []; pending_start = None
                continue
            # 跳过 RTE_MARKER 等
            fname = None
            m = re.search(r"([A-Za-z_]\w*)\s*(\[[^\]]*\])?\s*$", decl)
            if m:
                fname = m.group(1)
            ftype = decl[: m.start()].strip() if m else decl
            mu = re.match(r"union\s*\{.*\}\s*([A-Za-z_]\w*)$", decl)
            if mu:
                fields.append({
                    "name": mu.group(1),
                    "type": "union {…}",
                    "line": stmt_line,
                    "doc": " ".join(pending_doc)[:220] or "多用途联合体，同一内存多种解释",
                    "path": path,
                    "cond": " / ".join(pp_stack) if pp_stack else "",
                })
                stmt = ""; stmt_line = None; pending_doc = []; pending_start = None
                continue
            if fname and not decl.startswith(("RTE_MARKER", "typedef")):
                fields.append({
                    "name": fname,
                    "type": ftype,
                    "line": stmt_line,
                    "doc": " ".join(pending_doc)[:220],
                    "path": path,
                    "cond": " / ".join(pp_stack) if pp_stack else "",
                })
            elif "RTE_MARKER" in decl:
                fields.append({
                    "name": decl.split()[-1],
                    "type": "RTE_MARKER",
                    "line": stmt_line,
                    "doc": " ".join(pending_doc)[:220] or "cache line 边界标记",
                    "path": path,
                })
            stmt = ""
            stmt_line = None
            pending_doc = []
            pending_start = None
    return fields


# ---------- 2. 宏与默认值 ----------
def parse_defines(path, names):
    out = []
    lines = read(path)
    for i, ln in enumerate(lines):
        for name in names:
            m = re.match(r"\s*#\s*define\s+%s\b\s*(.*)" % re.escape(name), ln)
            if m:
                val = m.group(1).strip()
                # 续行
                j = i
                while val.endswith("\\") and j + 1 < len(lines):
                    j += 1
                    val = val[:-1].strip() + " " + lines[j].strip()
                val = re.sub(r"/\*.*?\*/", "", val).strip()
                out.append({"name": name, "value": val, "path": path, "line": i + 1})
    return out


def parse_meson_options(names):
    """meson_options.txt: option('name', type:..., value: X, description:...)"""
    out = []
    lines = read("meson_options.txt")
    text = "\n".join(lines)
    for name in names:
        m = re.search(
            r"option\('%s',\s*type:\s*'(\w+)',\s*value:\s*([^,]+),\s*description:\s*\n?\s*'([^']*)'" % re.escape(name),
            text)
        if m:
            lineno = text[: m.start()].count("\n") + 1
            out.append({
                "name": name, "type": m.group(1), "value": m.group(2).strip().strip("'"),
                "desc": m.group(3), "path": "meson_options.txt", "line": lineno,
            })
    return out


# ---------- 3. EAL 长选项表 ----------
def parse_eal_options():
    hdr = read("lib/eal/common/eal_options.h")
    macro = {}
    for i, ln in enumerate(hdr):
        m = re.match(r'#define\s+(OPT_\w+)\s+"([^"]+)"', ln)
        if m:
            macro[m.group(1)] = {"str": m.group(2), "line": i + 1}
    src = read("lib/eal/common/eal_common_options.c")
    opts = []
    in_table = False
    for i, ln in enumerate(src):
        if "eal_long_options[]" in ln:
            in_table = True
            continue
        if in_table:
            if ln.strip().startswith("};"):
                break
            m = re.match(r"\s*\{(OPT_\w+),\s*(\d),\s*NULL,\s*(OPT_\w+_NUM)\s*\}", ln)
            if m and m.group(1) in macro:
                info = macro[m.group(1)]
                opts.append({
                    "opt": "--" + info["str"],
                    "has_arg": int(m.group(2)),
                    "enum": m.group(1),
                    "hdr_line": info["line"],
                    "table_line": i + 1,
                })
    return opts


# ---------- 4. 函数行号映射 ----------
def func_map(specs):
    """specs: [(path, [func_names])] -> [{path, func, line}]"""
    out = []
    for path, funcs in specs:
        lines = read(path)
        for fn in funcs:
            found = None
            for i, ln in enumerate(lines):
                # 定义行：行首函数名( 或 类型 函数名(，排除声明/调用
                if re.match(r"^%s\(" % re.escape(fn), ln) or \
                   re.match(r"^(static\s+)?[\w\s\*]+?\b%s\(" % re.escape(fn), ln) and \
                   not ln.rstrip().endswith(";"):
                    found = i + 1
                    break
            if found is None:
                # 兜底: grep -n
                for i, ln in enumerate(lines):
                    if re.search(r"\b%s\s*\(" % re.escape(fn), ln):
                        found = i + 1
                        break
            out.append({"path": path, "func": fn,
                        "line": found if found else None})
    return out


def main():
    data = {}
    data["baseline"] = {
        "commit": commit(),
        "version": version(),
        "repo": REPO,
    }

    data["mbuf_fields"] = parse_struct("lib/mbuf/rte_mbuf_core.h", "rte_mbuf")
    data["ring_fields"] = parse_struct("lib/ring/rte_ring_core.h", "rte_ring")
    data["ring_headtail_fields"] = parse_struct("lib/ring/rte_ring_core.h", "rte_ring_headtail")
    data["mempool_cache_fields"] = parse_struct("lib/mempool/rte_mempool.h", "rte_mempool_cache")

    data["macros"] = (
        parse_defines("lib/mbuf/rte_mbuf_core.h",
                      ["RTE_MBUF_DEFAULT_DATAROOM", "RTE_MBUF_DEFAULT_BUF_SIZE"])
        + parse_defines("lib/eal/include/rte_common.h", ["RTE_CACHE_LINE_MIN_SIZE"])
        + parse_defines("config/rte_config.h",
                        ["RTE_MEMPOOL_CACHE_MAX_SIZE", "RTE_MAX_LCORE_FREQS"])
        + parse_defines("lib/ring/rte_ring_core.h",
                        ["RING_F_SP_ENQ", "RING_F_SC_DEQ", "RING_F_EXACT_SZ"])
        + parse_defines("examples/l2fwd/main.c",
                        ["MAX_PKT_BURST", "BURST_TX_DRAIN_US", "MEMPOOL_CACHE_SIZE",
                         "RX_DESC_DEFAULT", "TX_DESC_DEFAULT", "MAX_RX_QUEUE_PER_LCORE",
                         "MAX_TIMER_PERIOD"])
        + parse_defines("drivers/net/ixgbe/ixgbe_ethdev.c",
                        ["IXGBE_DEFAULT_RX_FREE_THRESH", "IXGBE_DEFAULT_TX_FREE_THRESH",
                         "IXGBE_DEFAULT_TX_RSBIT_THRESH"])
        + parse_defines("drivers/net/ixgbe/ixgbe_rxtx.h",
                        ["IXGBE_MIN_RING_DESC", "IXGBE_MAX_RING_DESC",
                         "RTE_PMD_IXGBE_RX_MAX_BURST"])
        + parse_defines("lib/eal/linux/eal.c", ["MEMSIZE_IF_NO_HUGE_PAGE"])
        + parse_defines("lib/ethdev/rte_ethdev.h", ["RTE_ETH_TX_OFFLOAD_MBUF_FAST_FREE"])
    )

    data["meson_options"] = parse_meson_options(
        ["max_ethports", "max_lcores", "max_numa_nodes", "pkt_mbuf_headroom",
         "enable_iova_as_pa", "mbuf_refcnt_atomic", "use_hpet"])

    data["eal_options"] = parse_eal_options()

    data["funcmap"] = func_map([
        ("examples/l2fwd/main.c",
         ["main", "l2fwd_main_loop", "l2fwd_simple_forward", "l2fwd_mac_updating",
          "l2fwd_launch_one_lcore", "print_stats"]),
        ("lib/eal/linux/eal.c", ["rte_eal_init", "eal_parse_args"]),
        ("lib/eal/common/eal_common_thread.c", ["eal_thread_loop"]),
        ("lib/eal/common/eal_common_launch.c",
         ["rte_eal_remote_launch", "rte_eal_mp_remote_launch", "rte_eal_wait_lcore"]),
        ("lib/eal/linux/eal_hugepage_info.c", ["eal_hugepage_info_init"]),
        ("lib/eal/linux/eal_vfio.c", ["vfio_type1_dma_mem_map"]),
        ("lib/mbuf/rte_mbuf.c",
         ["rte_pktmbuf_pool_create", "rte_pktmbuf_pool_create_by_ops"]),
        ("lib/mbuf/rte_mbuf.h",
         ["rte_pktmbuf_free_seg", "rte_pktmbuf_prefree_seg", "rte_mbuf_raw_free",
          "rte_pktmbuf_alloc"]),
        ("lib/mempool/rte_mempool.h",
         ["rte_mempool_do_generic_get", "rte_mempool_do_generic_put",
          "rte_mempool_get", "rte_mempool_put"]),
        ("lib/ring/rte_ring_elem_pvt.h",
         ["__rte_ring_do_enqueue_elem", "__rte_ring_do_dequeue_elem"]),
        ("lib/ring/rte_ring_c11_pvt.h",
         ["__rte_ring_move_prod_head", "__rte_ring_update_tail"]),
        ("lib/ethdev/rte_ethdev.h",
         ["rte_eth_rx_burst", "rte_eth_tx_burst",
          "rte_eth_tx_buffer", "rte_eth_tx_buffer_flush"]),
        ("lib/ethdev/rte_ethdev.c",
         ["rte_eth_dev_configure", "rte_eth_rx_queue_setup",
          "rte_eth_tx_queue_setup", "rte_eth_dev_start"]),
        ("drivers/net/ixgbe/ixgbe_rxtx.c",
         ["ixgbe_recv_pkts", "ixgbe_xmit_pkts", "ixgbe_tx_free_bufs",
          "ixgbe_set_rx_function"]),
        ("drivers/net/ixgbe/ixgbe_rxtx_vec_sse.c", ["ixgbe_recv_pkts_vec"]),
        ("drivers/bus/pci/linux/pci_vfio.c", ["pci_vfio_map_resource"]),
        ("app/test-pmd/testpmd.c", ["start_port", "run_pkt_fwd_on_lcore"]),
        ("app/test-pmd/iofwd.c", ["pkt_burst_io_forward"]),
    ])

    with open(OUT, "w", encoding="utf-8") as f:
        f.write("/* AUTO-GENERATED by gen_facts.py from DPDK source. DO NOT EDIT BY HAND. */\n")
        f.write("window.DPDK_DATA = ")
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write(";\n")
    # 摘要
    print("baseline:", data["baseline"]["version"], data["baseline"]["commit"][:12])
    print("mbuf fields:", len(data["mbuf_fields"]))
    print("ring fields:", len(data["ring_fields"]))
    print("macros:", len(data["macros"]))
    print("eal options:", len(data["eal_options"]))
    print("funcmap:", len(data["funcmap"]),
          "missing:", [x for x in data["funcmap"] if x["line"] is None])
    print("written:", OUT)


if __name__ == "__main__":
    main()