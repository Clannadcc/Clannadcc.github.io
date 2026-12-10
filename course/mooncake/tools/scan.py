#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描 Mooncake 仓库（~/git/Mooncake），产出 data/facts.json。
全部结构性事实由脚本解析，不手抄：
- GlobalConfig 字段（config.h 的 struct 成员声明 + 默认值 + 前置注释）
- 环境变量映射（config.cpp 的 std::getenv("...") → config.<field> 赋值）
- 校验区间（getenv 块内的 val > / val < / val <= 比较）
- gflags（DEFINE_xxx(name, default, "help")，master.cpp / real_client_main.cpp / transfer_engine_bench.cpp）
- CMake option 默认值（common.cmake + transfer-engine/CMakeLists.txt）
- 关键符号（Class::method 定义行号）与结构体字段表（花括号配平解析）
- 枚举（TransferStatusEnum / OpCode / SliceStatus / EndpointStoreType / NicSelection）
- pybind11 方法绑定（.def("name" 与多行 .def(\n "name"）
所有行号来自真实文件。"""
import json
import os
import re
import subprocess

HOME = os.path.expanduser("~")
REPO = os.path.join(HOME, "git/Mooncake")
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "facts.json")

_cache = {}


def lines_of(path):
    if path not in _cache:
        with open(os.path.join(REPO, path), encoding="utf-8", errors="replace") as f:
            _cache[path] = f.read().splitlines()
    return _cache[path]


def text_of(path):
    return "\n".join(lines_of(path))


# ---------------- GlobalConfig 字段 ----------------
def scan_global_config():
    path = "mooncake-transfer-engine/include/config.h"
    lines = lines_of(path)
    start = next(i for i, l in enumerate(lines) if l.startswith("struct GlobalConfig"))
    fields = []
    pending_comment = []
    depth = 0
    for i in range(start, len(lines)):
        l = lines[i]
        depth += l.count("{") - l.count("}")
        s = l.strip()
        if s.startswith("//"):
            pending_comment.append(s[2:].strip())
            continue
        m = re.match(
            r"^(?:const\s+)?(std::(?:unordered_map|string|vector)[\w:<>,\s]*?|size_t|uint64_t|uint32_t|uint16_t|uint8_t|int64_t|int32_t|int|bool|ibv_mtu|NicSelection|EfaNicSelection|HipKfdPinFix|EndpointStoreType)\s+(\w+)\s*(?:=\s*([^;]+))?;",
            s)
        if m and depth >= 1:
            typ, name, default = m.group(1).strip(), m.group(2), m.group(3)
            comment = " ".join(pending_comment)
            # 行尾注释
            tail = re.search(r"//\s*(.+)$", s)
            if tail:
                comment = (comment + " " + tail.group(1)).strip()
            fields.append({
                "name": name, "type": typ,
                "default": default.strip() if default else None,
                "comment": comment, "line": i + 1,
                "loc": f"{path}:{i + 1}",
            })
        if not s.startswith("//"):
            pending_comment = []
        if depth == 0 and i > start:
            break
    return fields


# ---------------- 环境变量映射 ----------------
def scan_env_vars(config_fields):
    """config.cpp：找每个 getenv("NAME")，向后窗口内找 config.<field> 赋值与校验。"""
    path = "mooncake-transfer-engine/src/config.cpp"
    lines = lines_of(path)
    field_names = {f["name"]: f for f in config_fields}
    envs = {}
    for i, l in enumerate(lines):
        for m in re.finditer(r'getenv\("([A-Z0-9_]+)"\)', l):
            name = m.group(1)
            # 向后窗口找赋值目标与校验；窗口止于下一个 getenv（避免串块）
            end_i = min(i + 45, len(lines))
            for k in range(i + 1, end_i):
                if "getenv(" in lines[k]:
                    # 同一变量的 fallback 读取不算下一块
                    if re.search(r"if\s*\(!\w+\)\s*\w+\s*=\s*std::getenv", lines[k]):
                        continue
                    end_i = k
                    break
            window = lines[i:end_i]
            # MC_GID_INDEX 型：getenv 在 if 条件里、赋值目标在下一行 if 内，
            # 或先赋给临时变量。窗口首行本身可能含下一个 getenv 的 fallback
            # （如 NCCL_IB_GID_INDEX），只截断后续行。
            wtext = "\n".join(window)
            assigns = re.findall(r"config\.(\w+)\s*=", wtext)
            # parseBoolConfigEnv(value, "ENV", config.field) 第三参形式
            assigns += re.findall(r"parseBoolConfigEnv\([^;]*?config\.(\w+)\s*\)", wtext, re.S)
            # parseNicSelectionEnv("ENV", config.field)
            assigns += re.findall(r"parseNicSelectionEnv\([^;]*?config\.(\w+)\s*\)", wtext, re.S)
            # 变量间接赋值：if (!x_env) x_env = getenv(...) 形式不影响首目标
            # 也处理 pair{"ENV", &config.field} 形式
            pair = re.search(r'pair\{"' + name + r'",\s*&config\.(\w+)\}', "\n".join(lines[i:i + 4]))
            if pair:
                assigns = [pair.group(1)] + assigns
            # parseXxxEnv("NAME", config.field) 调用点形式（env 名是字面量，
            # getenv 在 helper 内部）：如 parseNicSelectionEnv / parseBoolConfigEnv 双参形式
            helper = re.search(
                r'parse\w*Env\(\s*"' + name + r'"\s*,\s*(?:[^,()]+,\s*)?config\.(\w+)',
                l)
            if helper:
                assigns = [helper.group(1)] + assigns
            field = next((a for a in assigns if a in field_names), None)
            checks = re.findall(r"val\s*(>=|<=|>|<|==)\s*([A-Za-z0-9_]+)", wtext)
            entry = envs.setdefault(name, {"name": name, "fields": [], "checks": [], "lines": []})
            entry["lines"].append(i + 1)
            if field and field not in entry["fields"]:
                entry["fields"].append(field)
            for op, bound in checks:
                c = f"val {op} {bound}"
                if c not in entry["checks"]:
                    entry["checks"].append(c)
        # helper 调用点：parseXxxEnv("NAME", config.field) —— env 名是字面量，
        # getenv 在 helper 内部（如 parseNicSelectionEnv），上面 getenv 扫描抓不到
        # 表驱动 bool env：std::pair{"NAME", &config.field}（字段可能换行）
        for m in re.finditer(r'pair\{\s*"([A-Z0-9_]+)"\s*,\s*&config\.(\w+)',
                             "\n".join(lines[i:i + 3])):
            name, fld = m.group(1), m.group(2)
            if fld not in field_names:
                continue
            entry = envs.setdefault(name, {"name": name, "fields": [], "checks": [], "lines": []})
            if (i + 1) not in entry["lines"]:
                entry["lines"].append(i + 1)
            if fld not in entry["fields"]:
                entry["fields"].append(fld)
        for m in re.finditer(r'parse\w*Env\(\s*"([A-Z0-9_]+)"\s*,\s*(?:[^,()]+,\s*)?config\.(\w+)', l):
            name, fld = m.group(1), m.group(2)
            if fld not in field_names:
                continue
            entry = envs.setdefault(name, {"name": name, "fields": [], "checks": [], "lines": []})
            entry["lines"].append(i + 1)
            if fld not in entry["fields"]:
                entry["fields"].append(fld)
    # TE src 其它文件里的直接 getenv（无 config 字段，如 topology.cpp 的
    # MC_PATH_ROUNDROBIN）：只登记名字与位置，默认值/语义靠讲解层 L() 引用。
    extra_files = []
    src_root = os.path.join(REPO, "mooncake-transfer-engine/src")
    for dirpath, _, fnames in os.walk(src_root):
        for fn in fnames:
            if fn.endswith(".cpp"):
                rel = os.path.relpath(os.path.join(dirpath, fn), REPO)
                if rel != path:
                    extra_files.append(rel)
    extra_envs = {}
    for rel in sorted(extra_files):
        for i, l in enumerate(lines_of(rel)):
            for m in re.finditer(r'getenv\("([A-Z0-9_]+)"\)', l):
                name = m.group(1)
                if name in envs:
                    continue
                e = extra_envs.setdefault(name, {"name": name, "loc": f"{rel}:{i+1}"})
    out = []
    for name, e in sorted(envs.items()):
        f0 = e["fields"][0] if e["fields"] else None
        f = field_names.get(f0)
        out.append({
            "name": name,
            "field": f0,
            "default": (f["default"] if f else None),
            "type": (f["type"] if f else None),
            "comment": (f["comment"] if f else ""),
            "checks": e["checks"],
            "loc": f"{path}:{e['lines'][0]}",
            "fieldLoc": (f["loc"] if f else None),
            "allFields": e["fields"],
        })
    for name, e in sorted(extra_envs.items()):
        out.append({
            "name": name, "field": None, "default": None, "type": None,
            "comment": "", "checks": [], "loc": e["loc"], "fieldLoc": None,
            "allFields": [],
        })
    out.sort(key=lambda x: x["name"])
    return out


# ---------------- gflags ----------------
def scan_gflags():
    files = [
        ("mooncake-store/src/master.cpp", "store-master"),
        ("mooncake-store/src/real_client_main.cpp", "store-client"),
        ("mooncake-transfer-engine/example/transfer_engine_bench.cpp", "te-bench"),
    ]
    out = []
    for path, comp in files:
        lines = lines_of(path)
        text = "\n".join(lines)
        for m in re.finditer(
                r'DEFINE_(string|int32|int64|uint64|uint32|bool|double)\(\s*(\w+)\s*,\s*', text):
            typ, name = m.group(1), m.group(2)
            start_line = text[:m.start()].count("\n") + 1
            # 从 DEFINE 开始做括号配平取完整调用
            depth = 0
            j = m.start()
            while j < len(text):
                if text[j] == "(":
                    depth += 1
                elif text[j] == ")":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            call = text[m.start():j + 1]
            # 第二参数（默认值）：跳过第一个逗号（不在引号/括号内）
            inner = call[call.index("(") + 1:-1]
            parts = split_top(inner)
            default = parts[1].strip() if len(parts) > 1 else None
            help_s = parts[2].strip() if len(parts) > 2 else ""
            helps = re.findall(r'"((?:[^"\\]|\\.)*)"', help_s)
            out.append({
                "name": name, "flag": "--" + name, "type": typ,
                "default": default, "help": " ".join(helps),
                "comp": comp, "loc": f"{path}:{start_line}",
            })
    return out


def split_top(s):
    """按顶层逗号拆分（忽略引号与括号内的逗号）。"""
    parts, depth, cur, in_str, esc = [], 0, "", False, False
    for ch in s:
        if esc:
            cur += ch
            esc = False
            continue
        if ch == "\\":
            cur += ch
            esc = True
            continue
        if ch == '"':
            in_str = not in_str
        if not in_str:
            if ch in "([{":
                depth += 1
            elif ch in ")]}":
                depth -= 1
            elif ch == "," and depth == 0:
                parts.append(cur)
                cur = ""
                continue
        cur += ch
    parts.append(cur)
    return parts


# ---------------- CMake options ----------------
def scan_cmake_options():
    files = ["mooncake-common/common.cmake",
             "mooncake-transfer-engine/CMakeLists.txt",
             "CMakeLists.txt"]
    out = []
    for path in files:
        for i, l in enumerate(lines_of(path)):
            m = re.match(r'\s*option\((\w+)\s+"((?:[^"\\]|\\.)*)"\s*(ON|OFF)\s*\)', l)
            if m:
                out.append({"name": m.group(1), "help": m.group(2),
                            "default": m.group(3), "loc": f"{path}:{i + 1}"})
            else:
                m2 = re.match(r'\s*option\((\w+)\s*$', l)
                if m2:
                    # 多行 option：help 与默认值在后续行
                    window = " ".join(x.strip() for x in lines_of(path)[i:i + 3])
                    m3 = re.search(r'"((?:[^"\\]|\\.)*)"\s*(ON|OFF)\s*\)', window)
                    if m3:
                        out.append({"name": m2.group(1), "help": m3.group(1),
                                    "default": m3.group(2), "loc": f"{path}:{i + 1}"})
    return out


# ---------------- 符号（Class::method 定义） ----------------
SYMBOL_FILES = [
    "mooncake-transfer-engine/src/transfer_engine.cpp",
    "mooncake-transfer-engine/src/transfer_engine_impl.cpp",
    "mooncake-transfer-engine/src/multi_transport.cpp",
    "mooncake-transfer-engine/src/transfer_metadata.cpp",
    "mooncake-transfer-engine/src/topology.cpp",
    "mooncake-transfer-engine/src/config.cpp",
    "mooncake-transfer-engine/src/graceful_shutdown.cpp",
    "mooncake-transfer-engine/src/transport/rdma_transport/rdma_transport.cpp",
    "mooncake-transfer-engine/src/transport/rdma_transport/rdma_context.cpp",
    "mooncake-transfer-engine/src/transport/rdma_transport/rdma_endpoint.cpp",
    "mooncake-transfer-engine/src/transport/rdma_transport/worker_pool.cpp",
    "mooncake-transfer-engine/src/transport/rdma_transport/endpoint_store.cpp",
    "mooncake-transfer-engine/src/transport/tcp_transport/tcp_transport.cpp",
    "mooncake-integration/transfer_engine/transfer_engine_py.cpp",
    "mooncake-store/src/client_service.cpp",
    "mooncake-store/src/master_service.cpp",
    "mooncake-store/src/master.cpp",
    "mooncake-store/src/transfer_task.cpp",
    "mooncake-store/src/config/transfer_submitter_config.cpp",
    "mooncake-store/src/config/client_auto_discovery_config.cpp",
    "python/mooncake/http_metadata_server.py",
    "python/mooncake/cli.py",
]


def scan_symbols():
    out = {}
    pat = re.compile(r"^[\w:<>,\s\*&~]*?\b(\w+)::(~?\w+)\s*\(")
    for path in SYMBOL_FILES:
        if not os.path.exists(os.path.join(REPO, path)):
            continue
        for i, l in enumerate(lines_of(path)):
            m = pat.match(l)
            if m and not l.strip().startswith("//"):
                cls, fn = m.group(1), m.group(2)
                key = f"{cls}::{fn}"
                if key not in out:
                    out[key] = {"cls": cls, "fn": fn, "loc": f"{path}:{i + 1}"}
        # 自由函数（无 Class:: 前缀）
        for i, l in enumerate(lines_of(path)):
            m = re.match(r"^(?:void|int|bool|GlobalConfig&|uint16_t|std::pair<int,\s*int>|std::string)\s+(\w+)\s*\(", l)
            if m and m.group(1) not in ("if", "for", "while", "switch", "return"):
                key = m.group(1)
                if key not in out:
                    out[key] = {"cls": "", "fn": key, "loc": f"{path}:{i + 1}"}
        # python def
        if path.endswith(".py"):
            for i, l in enumerate(lines_of(path)):
                m = re.match(r"^def (\w+)\(", l)
                if m:
                    out[f"py::{m.group(1)}"] = {"cls": "py", "fn": m.group(1),
                                                "loc": f"{path}:{i + 1}"}
    return out


# ---------------- 结构体字段表 ----------------
STRUCTS = [
    # (显示名, 文件, 声明起始正则, 类型标签)
    ("GlobalConfig", "mooncake-transfer-engine/include/config.h", r"^struct GlobalConfig", "struct"),
    ("TransferRequest", "mooncake-transfer-engine/include/transport/transport.h", r"^\s*struct TransferRequest", "struct"),
    ("TransferStatus", "mooncake-transfer-engine/include/transport/transport.h", r"^\s*struct TransferStatus \{", "struct"),
    ("Slice", "mooncake-transfer-engine/include/transport/transport.h", r"^\s*struct Slice \{", "struct"),
    ("TransferTask", "mooncake-transfer-engine/include/transport/transport.h", r"^\s*struct TransferTask \{", "struct"),
    ("BatchDesc", "mooncake-transfer-engine/include/transport/transport.h", r"^\s*struct BatchDesc \{", "struct"),
    ("SegmentDesc", "mooncake-transfer-engine/include/transfer_metadata.h", r"^\s*struct SegmentDesc \{", "struct"),
    ("BufferDesc", "mooncake-transfer-engine/include/transfer_metadata.h", r"^\s*struct BufferDesc \{", "struct"),
    ("HandShakeDesc", "mooncake-transfer-engine/include/transfer_metadata.h", r"^\s*struct HandShakeDesc \{", "struct"),
    ("NotifyDesc", "mooncake-transfer-engine/include/transfer_metadata.h", r"^\s*struct NotifyDesc \{", "struct"),
    ("RpcMetaDesc", "mooncake-transfer-engine/include/transfer_metadata.h", r"^\s*struct RpcMetaDesc \{", "struct"),
    ("DeviceDesc", "mooncake-transfer-engine/include/transfer_metadata.h", r"^\s*struct DeviceDesc \{", "struct"),
    ("TopologyEntry", "mooncake-transfer-engine/include/topology.h", r"^struct TopologyEntry", "struct"),
    ("SliceLengthCalculator", "mooncake-transfer-engine/src/transport/rdma_transport/rdma_transport.cpp", r"^struct SliceLengthCalculator", "struct"),
    ("Segment", "mooncake-store/include/types.h", r"^struct Segment \{", "struct"),
    ("ReplicateConfig", "mooncake-store/include/replica.h", r"^struct ReplicateConfig \{", "struct"),
]

FIELD_RE = re.compile(
    r"^(?:mutable\s+|volatile\s+|static\s+|constexpr\s+|const\s+)*"
    r"(std::[\w:<>,\s\*&]+?|[\w:]+(?:<[^;=]*>)?(?:\s*\*)*)\s+(\w+)\s*"
    r"(?:\{([^}]*)\}|=\s*([^;]+))?;\s*(?://\s*(.*))?$")


def scan_structs():
    out = []
    for name, path, start_re, kind in STRUCTS:
        lines = lines_of(path)
        start = None
        for i, l in enumerate(lines):
            if re.match(start_re, l):
                start = i
                break
        if start is None:
            raise RuntimeError(f"struct {name} not found in {path}")
        # 花括号配平到结构体结束
        depth = 0
        end = start
        for i in range(start, len(lines)):
            depth += lines[i].count("{") - lines[i].count("}")
            if depth == 0 and i > start:
                end = i
                break
            if depth == 0 and "{" in lines[start]:
                end = i
                break
        fields = []
        inner_depth = 0
        for i in range(start + 1, end):
            l = lines[i]
            s = l.strip()
            before = inner_depth
            inner_depth += l.count("{") - l.count("}")
            # 只取结构体第一层字段；跳过 union/struct 内层、函数、预处理
            if before != 0 or s.startswith(("//", "#", "/*", "*", "enum", "union", "struct", "using", "static constexpr", "public:", "private:")):
                continue
            if "(" in s and ")" in s:  # 函数
                continue
            m = FIELD_RE.match(s)
            if m:
                typ = re.sub(r"\s+", " ", m.group(1)).strip()
                default = m.group(3) if m.group(3) is not None else m.group(4)
                fields.append({
                    "name": m.group(2), "type": typ,
                    "default": (default or "").strip() or None,
                    "comment": (m.group(5) or "").strip(),
                    "line": i + 1,
                })
        out.append({"name": name, "kind": kind, "file": path,
                    "line": start + 1, "loc": f"{path}:{start + 1}",
                    "fields": fields})
    return out


# ---------------- 枚举 ----------------
ENUMS = [
    ("TransferStatusEnum", "mooncake-transfer-engine/include/transport/transport.h"),
    ("SliceStatus", "mooncake-transfer-engine/include/transport/transport.h"),
    ("OpCode", "mooncake-transfer-engine/include/transport/transport.h"),
    ("EndpointStoreType", "mooncake-transfer-engine/include/config.h"),
    ("NicSelection", "mooncake-transfer-engine/include/config.h"),
    ("HipKfdPinFix", "mooncake-transfer-engine/include/config.h"),
    ("ReplicaStatus", "mooncake-store/include/replica.h"),
]


def scan_enums():
    out = []
    for name, path in ENUMS:
        lines = lines_of(path)
        for i, l in enumerate(lines):
            if re.search(r"\benum(?:\s+class)?\s+" + name + r"\b", l):
                vals = []
                if "{" in l and "}" in l:
                    # 单行枚举：enum X { A, B };
                    body = l[l.index("{") + 1:l.rindex("}")]
                    for part in body.split(","):
                        pm = re.match(r"\s*(\w+)\s*(?:=\s*([\w:]+))?", part)
                        if pm:
                            vals.append({"name": pm.group(1), "value": pm.group(2),
                                         "comment": "", "line": i + 1})
                else:
                    j = i + 1
                    while j < len(lines) and "}" not in lines[j] and j - i <= 40:
                        pm = re.match(r"\s*(\w+)\s*(?:=\s*([\w:]+))?\s*,?\s*(?://\s*(.*))?$", lines[j])
                        if pm:
                            vals.append({"name": pm.group(1), "value": pm.group(2),
                                         "comment": (pm.group(3) or "").strip(),
                                         "line": j + 1})
                        j += 1
                out.append({"name": name, "loc": f"{path}:{i + 1}", "values": vals})
                break
    return out


# ---------------- pybind11 绑定 ----------------
def scan_pybind():
    out = []
    for path, comp in [
        ("mooncake-integration/transfer_engine/transfer_engine_py.cpp", "TransferEngine"),
        ("mooncake-integration/store/store_py.cpp", "Store"),
    ]:
        lines = lines_of(path)
        for i, l in enumerate(lines):
            m = re.search(r'\.def\(\s*"(\w+)"', l)
            if not m and re.search(r"\.def\(\s*$", l) and i + 1 < len(lines):
                m = re.match(r'\s*"(\w+)",?\s*$', lines[i + 1])
            if m:
                out.append({"name": m.group(1), "comp": comp,
                            "loc": f"{path}:{i + 1}"})
    return out


# ---------------- baseline ----------------
def baseline():
    commit = subprocess.check_output(
        ["git", "-C", REPO, "log", "-1", "--format=%h %cs"], text=True).strip()
    h, date = commit.split()
    cpp_files = cpp_loc = 0
    for root, _, files in os.walk(os.path.join(REPO, "mooncake-transfer-engine")):
        for fn in files:
            if fn.endswith((".cpp", ".h", ".hpp", ".cu")):
                cpp_files += 1
                with open(os.path.join(root, fn), encoding="utf-8", errors="replace") as f:
                    cpp_loc += sum(1 for _ in f)
    store_files = store_loc = 0
    for root, _, files in os.walk(os.path.join(REPO, "mooncake-store")):
        for fn in files:
            if fn.endswith((".cpp", ".h")):
                store_files += 1
                with open(os.path.join(root, fn), encoding="utf-8", errors="replace") as f:
                    store_loc += sum(1 for _ in f)
    return {"commit": h, "date": date, "teFiles": cpp_files, "teLoc": cpp_loc,
            "storeFiles": store_files, "storeLoc": store_loc}


def main():
    cfg = scan_global_config()
    facts = {
        "baseline": baseline(),
        "configFields": cfg,
        "envVars": scan_env_vars(cfg),
        "gflags": scan_gflags(),
        "cmakeOptions": scan_cmake_options(),
        "symbols": scan_symbols(),
        "structs": scan_structs(),
        "enums": scan_enums(),
        "pybind": scan_pybind(),
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(facts, f, ensure_ascii=False, indent=1)
    print(f"facts.json written: {len(cfg)} config fields, "
          f"{len(facts['envVars'])} env vars, {len(facts['gflags'])} gflags, "
          f"{len(facts['cmakeOptions'])} cmake options, "
          f"{len(facts['symbols'])} symbols, {len(facts['structs'])} structs, "
          f"{len(facts['enums'])} enums, {len(facts['pybind'])} pybind methods")


if __name__ == "__main__":
    main()