#!/usr/bin/env python3
"""引用校验层：讲解内容里的每条源码引用必须经过这里。
- ref(repo, symbol)：符号必须在 scan.py 的扫描结果里
- line_ref(repo, path, line, expect)：读真实文件确认该行包含预期文本
任一失败抛异常，构建失败。"""
import json
import os

HOME = os.path.expanduser("~")
REPOS = {
    "kern": os.path.join(HOME, "git/linux-bpf-tar"),
    "libbpf": os.path.join(HOME, "git/libbpf"),
    "cilium": os.path.join(HOME, "git/cilium-tar"),
}
FACTS = json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "facts.json"), encoding="utf-8"))
SYMBOLS = {
    "kern": FACTS["kernSymbols"],
    "libbpf": FACTS["libbpfSymbols"],
    "cilium": {**FACTS["ciliumSymbols"], **FACTS["ciliumCSymbols"]},
}
_cache = {}
USED = []


def ref(repo, symbol):
    s = SYMBOLS[repo].get(symbol)
    if not s or not s.get("loc"):
        raise KeyError(f"{repo}:{symbol} not scanned")
    USED.append((repo, s["loc"]))
    return s["loc"]


def line_ref(repo, path, line, expect):
    key = (repo, path)
    if key not in _cache:
        with open(os.path.join(REPOS[repo], path), encoding="utf-8", errors="replace") as f:
            _cache[key] = f.read().splitlines()
    lines = _cache[key]
    if not (1 <= line <= len(lines)):
        raise ValueError(f"{repo} {path}:{line} out of range")
    if expect not in lines[line - 1]:
        raise ValueError(f"{repo} {path}:{line} lacks {expect!r}; actual {lines[line-1]!r}")
    USED.append((repo, f"{path}:{line}"))
    return f"{path}:{line}"


def flag(name):
    """cilium-agent flag（--xxx）。"""
    hits = [p for p in FACTS["agentFlags"] if p["n"] == name]
    if not hits:
        raise KeyError(f"flag {name} not scanned")
    return hits[0]


def default(name):
    """pkg/defaults/defaults.go 常量。"""
    hits = [p for p in FACTS["defaults"] if p["n"] == name]
    if not hits:
        raise KeyError(f"default {name} not scanned")
    return hits[0]


def cmap(name):
    """cilium BTF map 定义。"""
    hits = [p for p in FACTS["ciliumMaps"] if p["n"] == name]
    if not hits:
        raise KeyError(f"cilium map {name} not scanned")
    return hits[0]


def sec(name):
    """libbpf sec_defs 条目。"""
    hits = [p for p in FACTS["secDefs"] if p["sec"] == name]
    if not hits:
        raise KeyError(f"sec {name} not scanned")
    return hits[0]


def enum_val(enum, name):
    """uapi 枚举值。"""
    e = FACTS["uapiEnums"][enum]
    hits = [v for v in e["values"] if v["n"] == name]
    if not hits:
        raise KeyError(f"enum {enum}.{name} not scanned")
    return {"n": name, "v": hits[0]["v"], "loc": f"include/uapi/linux/bpf.h:{hits[0]['line']}"}
