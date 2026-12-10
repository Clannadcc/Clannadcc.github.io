#!/usr/bin/env python3
"""引用校验层（双仓库版）：讲解内容里的源码引用必须经过这里。
- R(symbol_key)：符号必须在 scan.py 的 symbols 里且已解析出行号（键带 fi:/fa: 前缀）
- L(prefix, path, line, expect)：读真实文件，确认该行包含预期文本；prefix ∈ {"fi","fa"}
- P(api, name)：Python API 参数必须在 pyParams 扫描结果里，返回其 loc
- PV(api, name)：返回参数扫描记录（含 default/doc/type）
- EV(name)：环境变量必须在 envVars 里
- CONST(idx_or_name)：constants 里的常量行
- MACRO(name)：macros 里的宏定义
任一失败抛异常，构建失败。"""
import json
import os

REPOS = {
    "fi": os.path.expanduser("~/git/flashinfer"),
    "fa": os.path.expanduser("~/git/flash-attention"),
}
FACTS = json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "facts.json"), encoding="utf-8"))
_cache = {}


def R(key):
    if key not in FACTS["symbols"]:
        raise KeyError(f"symbol not scanned: {key}")
    loc = FACTS["symbols"][key]
    if not loc:
        raise ValueError(f"symbol unresolved: {key}")
    return loc


def L(prefix, path, line, expect):
    if prefix not in REPOS:
        raise KeyError(f"unknown repo prefix: {prefix}")
    key = (prefix, path)
    if key not in _cache:
        with open(os.path.join(REPOS[prefix], path), encoding="utf-8") as f:
            _cache[key] = f.read().splitlines()
    lines = _cache[key]
    if not (1 <= line <= len(lines)):
        raise ValueError(f"{prefix}:{path}:{line} out of range")
    if expect not in lines[line - 1]:
        raise ValueError(f"{prefix}:{path}:{line} does not contain {expect!r}; actual: {lines[line-1]!r}")
    return f"{prefix}:{path}:{line}"


def P(api, name):
    return PV(api, name)["loc"]


def PV(api, name):
    hits = [p for p in FACTS["pyParams"] if p["api"] == api and p["name"] == name]
    if not hits:
        raise KeyError(f"py param not scanned: {api}.{name}")
    return hits[0]


def EV(name):
    hits = [e for e in FACTS["envVars"] if e["name"] == name]
    if not hits:
        raise KeyError(f"env var not scanned: {name}")
    return hits[0]["loc"]


def EVV(name):
    hits = [e for e in FACTS["envVars"] if e["name"] == name]
    if not hits:
        raise KeyError(f"env var not scanned: {name}")
    return hits[0]


def CONST(name_frag):
    hits = [c for c in FACTS["constants"] if name_frag in c["name"]]
    if not hits:
        raise KeyError(f"constant not scanned: {name_frag}")
    return hits[0]


def MACRO(name):
    hits = [m for m in FACTS["macros"] if m["name"] == name]
    if not hits:
        raise KeyError(f"macro not scanned: {name}")
    return hits[0]