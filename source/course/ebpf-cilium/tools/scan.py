#!/usr/bin/env python3
"""扫描三个仓库，产出 data/facts.json：
- 内核（linux-bpf-tar）：bpf_map_types 注册表、uapi 枚举（bpf_cmd/map_type/prog_type/attach_type）、关键符号、结构体
- libbpf：sec_defs 表、关键符号、结构体
- Cilium v1.20.5：BTF map 定义（__section_maps_btf）、agent flags（cmdref）、defaults.go 默认值、
  option 名常量、C 侧 SEC() 入口、Go/C 关键符号、结构体
所有行号来自真实文件，不手抄。"""
import json
import os
import re

HOME = os.path.expanduser("~")
KERN = os.path.join(HOME, "git/linux-bpf-tar")
LIBBPF = os.path.join(HOME, "git/libbpf")
CILIUM = os.path.join(HOME, "git/cilium-tar")
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "facts.json")


def walk(repo, sub, exts):
    for root, _, files in os.walk(os.path.join(repo, sub)):
        for f in sorted(files):
            if any(f.endswith(e) for e in exts):
                yield os.path.join(root, f)


def rel(repo, path):
    return os.path.relpath(path, repo)


def lines_of(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def text_of(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


# ---------------- 内核 ----------------
def scan_map_ops():
    """X-macro 注册表：include/linux/bpf_types.h 的 BPF_MAP_TYPE(_id, _ops) 行，
    被 kernel/bpf/syscall.c:71 的 bpf_map_types[] #include 展开。"""
    p = os.path.join(KERN, "include/linux/bpf_types.h")
    out = []
    for i, ln in enumerate(lines_of(p), 1):
        m = re.match(r"^BPF_MAP_TYPE\(\s*(BPF_MAP_TYPE_\w+)\s*,\s*(\w+)\)", ln)
        if m:
            out.append({"type": m.group(1), "ops": m.group(2),
                        "loc": f"include/linux/bpf_types.h:{i}"})
    if not out:
        raise KeyError("bpf_map_types empty")
    return out


def scan_uapi_enums():
    """include/uapi/linux/bpf.h 的四个关键枚举，逐值带行号。"""
    p = os.path.join(KERN, "include/uapi/linux/bpf.h")
    lines = lines_of(p)
    want = ["bpf_cmd", "bpf_map_type", "bpf_prog_type", "bpf_attach_type"]
    out = {}
    for name in want:
        start = None
        for i, ln in enumerate(lines):
            if re.match(rf"^enum {name}\s*\{{", ln):
                start = i
                break
        if start is None:
            raise KeyError(f"enum {name} not found")
        vals = []
        for i in range(start + 1, min(start + 200, len(lines))):
            ln = lines[i].strip()
            if ln.startswith("};"):
                break
            m = re.match(r"^(BPF_\w+|__BPF_\w+)\s*(=\s*([^,]+))?,", ln)
            if m:
                vals.append({"n": m.group(1), "v": (m.group(3) or "").strip(), "line": i + 1})
        out[name] = {"loc": f"include/uapi/linux/bpf.h:{start+1}", "values": vals}
    return out


def scan_symbols(repo, subs, names, exts=(".c", ".h")):
    """函数定义行：行首（可带 static/返回类型）name( 且不以 ; 结尾。"""
    found = {}
    # 三种定义形式：普通函数定义行；BPF_CALL_N(name,...) helper 宏；Go 方法 func (r *T) Name(
    pats = {n: re.compile(rf"^(?:[\w\s\*]*?\b{re.escape(n)}\s*\(|{re.escape(n)}\s*\(|BPF_CALL_\d\(\s*{re.escape(n)}\s*,|func\s*\([^)]*\)\s*{re.escape(n)}\s*\()") for n in names}
    for sub in subs:
        for p in walk(repo, sub, exts):
            for i, ln in enumerate(lines_of(p), 1):
                if ln.lstrip().startswith(("//", "*", "#")):
                    continue
                for n, pat in pats.items():
                    if n in found:
                        continue
                    if not pat.match(ln) or ln.rstrip().endswith(";"):
                        continue
                    if ln.lstrip().startswith(("BPF_CALL_", "func ")):
                        found[n] = {"loc": f"{rel(repo, p)}:{i}"}
                        continue
                    # 普通定义：行首到函数名之间只有类型/修饰词，排除调用/赋值行
                    pre = ln.split(n)[0]
                    if re.match(r"^[\w\s\*]*$", pre) and "return" not in pre and "=" not in pre:
                        found[n] = {"loc": f"{rel(repo, p)}:{i}"}
    missing = [n for n in names if n not in found]
    if missing:
        raise KeyError(f"symbols not found in {repo}: {missing}")
    return found


def scan_c_struct(repo, path, name, limit=None):
    """从 struct <name> { 开始按大括号配对收集字段行（含行号）。"""
    lines = lines_of(os.path.join(repo, path))
    start = None
    for i, ln in enumerate(lines):
        if re.match(rf"^(struct|typedef struct)\s+(alignas\(\d+\)\s+)?{name}\b", ln) and not ln.rstrip().endswith(";"):
            if "{" in ln:
                start = i
                break
            if i + 1 < len(lines) and "{" in lines[i + 1]:
                start = i
                break
    if start is None:
        raise KeyError(f"struct {name} not found in {path}")
    depth = 0
    fields = []
    begun = False
    for i in range(start, min(start + 500, len(lines))):
        ln = lines[i]
        depth += ln.count("{") - ln.count("}")
        if "{" in ln:
            begun = True
        if begun and depth >= 1:
            s = ln.strip()
            # 函数指针字段：int (*map_alloc_check)(...);
            fp = re.match(r"^([\w\s\*]+?)\(\*(\w+)\)\s*\([^;]*\)\s*;\s*(//.*|/\*.*)?$", s)
            if fp and not s.startswith(("//", "*", "#")):
                cmt = (fp.group(3) or "").lstrip("/ ").strip().rstrip("*/").strip()
                fields.append({"name": fp.group(2), "type": fp.group(1).strip() + " (*)()", "line": i + 1, "comment": cmt})
                continue
            m = re.match(r"^((?:struct\s+|union\s+|const\s+)?[\w:<>\s\*&\[\]\(\),]+?)[\s\*]+(\w+)\s*(\[[^\]]*\])?\s*;\s*(//.*|/\*.*)?$", s)
            if m and not s.startswith(("//", "*", "#", "typedef", "}")) and not re.match(r"^(struct|union)\s+\w+\s*\{", s):
                typ = m.group(1).strip()
                if typ and not typ.startswith(("return", "if", "for")):
                    cmt = (m.group(4) or "").lstrip("/ ").strip().rstrip("*/").strip()
                    fields.append({"name": m.group(2) + (m.group(3) or ""), "type": typ, "line": i + 1, "comment": cmt})
        if begun and depth <= 0:
            break
    if not fields:
        raise KeyError(f"struct {name} fields empty in {path}")
    if limit:
        fields = fields[:limit]
    return {"type": name, "loc": f"{path}:{start+1}", "fields": fields}


# ---------------- libbpf ----------------
def scan_sec_defs():
    """src/libbpf.c: static const struct bpf_sec_def section_defs[] = { SEC_DEF("xdp", ...), ... }"""
    p = os.path.join(LIBBPF, "src/libbpf.c")
    text = text_of(p)
    out = []
    for m in re.finditer(r'SEC_DEF\("([^"]+)"\s*,\s*(\w+)\s*,\s*([\w]+)([^)]*)\)', text):
        line = text[: m.start()].count("\n") + 1
        out.append({"sec": m.group(1), "prog_type": "BPF_PROG_TYPE_" + m.group(2),
                    "attach": m.group(3) if m.group(3) != "0" else "",
                    "loc": f"src/libbpf.c:{line}"})
    if not out:
        raise KeyError("sec_defs empty")
    return out


# ---------------- Cilium ----------------
def scan_cilium_maps():
    """BTF map 定义：struct { __uint(type,...); ... } NAME __section_maps_btf;（可跨行）"""
    out = []
    for p in walk(CILIUM, "bpf", (".h", ".c")):
        text = text_of(p)
        for m in re.finditer(r"struct\s*\{([^{}]*?)\}\s*(\w+)\s+__section_maps_btf\s*;", text, re.S):
            body, name = m.group(1), m.group(2)
            line = text[: m.start()].count("\n") + 1
            def grab(key):
                mm = re.search(rf"__{key}\(\s*\w+\s*,\s*([^)]+?)\s*\)", body) if key == "uint" else None
                return mm
            typ = re.search(r"__uint\(type,\s*([^)]+)\)", body)
            key = re.search(r"__type\(key,\s*([^)]+)\)", body)
            val = re.search(r"__type\(value,\s*([^)]+)\)", body)
            mx = re.search(r"__uint\(max_entries,\s*([^)]+)\)", body)
            pin = re.search(r"__uint\(pinning,\s*([^)]+)\)", body)
            out.append({"n": name,
                        "type": typ.group(1).strip() if typ else "?",
                        "key": key.group(1).strip() if key else "",
                        "val": val.group(1).strip() if val else "",
                        "max": mx.group(1).strip() if mx else "",
                        "pin": pin.group(1).strip() if pin else "",
                        "loc": f"{rel(CILIUM, p)}:{line}"})
    if not out:
        raise KeyError("cilium maps empty")
    return out


def scan_agent_flags():
    """Documentation/cmdref/cilium-agent.md 的 flag 表：--name type  desc (default X)"""
    p = os.path.join(CILIUM, "Documentation/cmdref/cilium-agent.md")
    out = []
    for i, ln in enumerate(lines_of(p), 1):
        m = re.match(r"^\s+--([\w.-]+)\s+(\w+)?\s{2,}(.*)$", ln)
        if not m:
            m2 = re.match(r"^\s+--([\w.-]+)\s{2,}(.*)$", ln)
            if m2:
                name, typ, desc = m2.group(1), "bool", m2.group(2)
            else:
                continue
        else:
            name, typ, desc = m.group(1), m.group(2) or "bool", m.group(3)
        d = re.search(r"\(default (.+)\)\s*$", desc)
        out.append({"n": "--" + name, "type": typ, "desc": desc.strip(),
                    "default": d.group(1).strip() if d else "",
                    "loc": f"Documentation/cmdref/cilium-agent.md:{i}"})
    if len(out) < 100:
        raise KeyError(f"agent flags too few: {len(out)}")
    return out


def scan_defaults():
    """pkg/defaults/defaults.go 的常量默认值。"""
    p = os.path.join(CILIUM, "pkg/defaults/defaults.go")
    out = []
    for i, ln in enumerate(lines_of(p), 1):
        m = re.match(r"^\s*(\w+)\s*=\s*(.+?)\s*(//.*)?$", ln)
        if m and not ln.strip().startswith("//"):
            out.append({"n": m.group(1), "d": m.group(2).strip(), "loc": f"pkg/defaults/defaults.go:{i}"})
    return out


def scan_option_names():
    """pkg/option/config.go 的 option 名常量：Name = "flag-name"。"""
    p = os.path.join(CILIUM, "pkg/option/config.go")
    out = []
    for i, ln in enumerate(lines_of(p), 1):
        m = re.match(r'^\s*(\w+)\s*=\s*"([\w.-]+)"\s*$', ln)
        if m:
            out.append({"n": m.group(1), "flag": m.group(2), "loc": f"pkg/option/config.go:{i}"})
    return out


def scan_cilium_sec():
    """bpf/*.c 的 SEC() 入口：__section("tc/...") / SEC("...") 后跟函数名。"""
    out = []
    for p in walk(CILIUM, "bpf", (".c",)):
        if "/lib/" in p or "/complexity" in p:
            continue
        lines = lines_of(p)
        for i, ln in enumerate(lines):
            m = re.search(r'(?:__section|SEC)\("([^"]+)"\)', ln)
            if m:
                # 函数名在本行或随后几行
                fn = None
                for j in range(i, min(i + 4, len(lines))):
                    fm = re.search(r"\b(\w+)\s*\(\s*(?:struct\s+\w+\s*\*\s*\w+|void\s*\*\s*\w+)", lines[j])
                    if fm and fm.group(1) not in ("if", "for", "while", "switch"):
                        fn = fm.group(1)
                        break
                out.append({"sec": m.group(1), "fn": fn or "?", "loc": f"{rel(CILIUM, p)}:{i+1}"})
    return out


def main():
    facts = {}
    facts["meta"] = {
        "kernHead": "36727e33d 2026-12-07",
        "kernVersion": "7.4.0-rc（master）",
        "libbpfHead": "4f05fb0 2026-11-18",
        "libbpfVersion": "1.9.0",
        "ciliumHead": "a5d08be2 2026-11-16",
        "ciliumVersion": "v1.20.5",
    }
    facts["mapOps"] = scan_map_ops()
    facts["uapiEnums"] = scan_uapi_enums()
    facts["secDefs"] = scan_sec_defs()
    facts["ciliumMaps"] = scan_cilium_maps()
    facts["agentFlags"] = scan_agent_flags()
    facts["defaults"] = scan_defaults()
    facts["optionNames"] = scan_option_names()
    facts["ciliumSec"] = scan_cilium_sec()

    facts["kernSymbols"] = scan_symbols(KERN, ["kernel/bpf", "net/core", "arch/x86/net"], [
        "bpf_check", "do_check", "check_mem_access", "bpf_prog_load", "map_create",
        "htab_map_alloc", "htab_map_lookup_elem", "htab_map_update_elem",
        "array_map_alloc", "array_map_lookup_elem",
        "bpf_ringbuf_reserve", "bpf_ringbuf_commit", "ringbuf_map_alloc",
        "trie_lookup_elem", "trie_update_elem",
        "do_jit", "bpf_int_jit_compile", "___bpf_prog_run",
        "bpf_redirect", "bpf_clone_redirect", "bpf_skb_fib_lookup", "bpf_skb_load_bytes",
        "xdp_do_redirect", "bpf_xdp_adjust_head",
        "bpf_prog_array_copy",
        "sock_map_update_elem",
        "bpf_map_lookup_elem", "bpf_map_update_elem",
        "tcx_prog_attach", "tcx_link_attach", "bpf_lru_pop_free",
    ])
    facts["libbpfSymbols"] = scan_symbols(LIBBPF, ["src"], [
        "bpf_object__open_file", "bpf_object__open_mem", "bpf_object__elf_collect",
        "bpf_object__load", "bpf_object__relocate", "bpf_object__relocate_core",
        "bpf_object__create_maps", "bpf_object__create_map", "bpf_map__pin", "bpf_map__reuse_fd",
        "bpf_prog_load", "bpf_program__attach", "bpf_link_create",
        "bpf_tc_attach", "bpf_xdp_attach",
        "ring_buffer__new", "ring_buffer__poll", "ring_buffer__consume",
        "perf_buffer__new", "sys_bpf_prog_load", "bpf_map_create",
        "bpf_object__init_maps", "parse_btf_map_def",
        "bpf_core_parse_spec", "bpf_core_calc_relo_insn", "bpf_core_patch_insn",
    ])
    facts["ciliumSymbols"] = scan_symbols(CILIUM, ["pkg/datapath", "pkg/maps", "pkg/socketlb", "pkg/loadbalancer"], [
        "ReloadDatapath", "compile", "compileAndLoadXDPProg",
        "attachSKBProgram", "upsertTCProgram", "replaceQdisc",
        "newLoader", "writeNodeConfigHeader", "writeNetdevHeader", "Reinitialize",
        "ReinitializeHostDev", "reinitializeXDPLocked",
    ], exts=(".go",))
    # C 侧符号单独扫（bpf/ 目录）
    facts["ciliumCSymbols"] = scan_symbols(CILIUM, ["bpf"], [
        "ct_lookup4", "ct_create4", "lb4_lookup_service", "lb4_lookup_backend",
        "ipcache_lookup4", "policy_can_egress", "policy_can_ingress",
        "handle_ipv4_from_lxc", "lxc_redirect_to_host",
        "nodeport_lb4", "send_trace_notify", "_send_drop_notify",
        "cil_sock4_connect", "lb4_xlate",
    ], exts=(".c", ".h"))

    # 结构体
    KS = [
        ("kernel/bpf", "include/linux/bpf_verifier.h", "bpf_reg_state"),
        ("kernel/bpf", "include/linux/bpf.h", "bpf_map"),
        ("kernel/bpf", "include/linux/bpf.h", "bpf_prog"),
        ("kernel/bpf", "include/linux/bpf.h", "bpf_map_ops"),
        ("kernel/bpf", "kernel/bpf/hashtab.c", "bpf_htab"),
        ("kernel/bpf", "kernel/bpf/ringbuf.c", "bpf_ringbuf"),
        ("kernel/bpf", "include/linux/bpf.h", "bpf_prog_aux"),
        ("kernel/bpf", "include/uapi/linux/bpf.h", "bpf_insn"),
    ]
    facts["kernStructs"] = []
    for _, path, name in KS:
        facts["kernStructs"].append(scan_c_struct(KERN, path, name))
    facts["libbpfStructs"] = [
        scan_c_struct(LIBBPF, "src/libbpf.c", "bpf_object"),
        scan_c_struct(LIBBPF, "src/libbpf.c", "bpf_map"),
        scan_c_struct(LIBBPF, "src/libbpf.c", "bpf_program"),
    ]
    CS = [
        ("bpf/lib/common.h", "ipv4_ct_tuple"),
        ("bpf/lib/conntrack.h", "ct_entry"),
        ("bpf/lib/lb.h", "lb4_key"),
        ("bpf/lib/lb.h", "lb4_service"),
        ("bpf/lib/lb.h", "lb4_backend"),
        ("bpf/lib/policy.h", "policy_key"),
        ("bpf/lib/policy.h", "policy_entry"),
        ("bpf/lib/eps.h", "ipcache_key"),
        ("bpf/lib/eps.h", "remote_endpoint_info"),
        ("bpf/lib/eps.h", "endpoint_info"),
    ]
    facts["ciliumStructs"] = []
    for path, name in CS:
        try:
            facts["ciliumStructs"].append(scan_c_struct(CILIUM, path, name))
        except KeyError:
            pass  # 个别结构体可能在别的头文件，build 阶段再补

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(facts, f, ensure_ascii=False, indent=1)
    print(f"OK: mapOps={len(facts['mapOps'])} enums={ {k: len(v['values']) for k, v in facts['uapiEnums'].items()} } "
          f"secDefs={len(facts['secDefs'])} ciliumMaps={len(facts['ciliumMaps'])} flags={len(facts['agentFlags'])} "
          f"defaults={len(facts['defaults'])} opts={len(facts['optionNames'])} sec={len(facts['ciliumSec'])} "
          f"kernSym={len(facts['kernSymbols'])} libbpfSym={len(facts['libbpfSymbols'])} "
          f"ciliumSym={len(facts['ciliumSymbols'])}+{len(facts['ciliumCSymbols'])} "
          f"structs={len(facts['kernStructs'])}+{len(facts['libbpfStructs'])}+{len(facts['ciliumStructs'])}")


if __name__ == "__main__":
    main()
