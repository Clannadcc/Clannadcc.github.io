#!/usr/bin/env python3
"""引用校验层：讲解内容里的源码引用必须经过这里。
- R(symbol_key)：符号必须在 scan.py 的 symbols 里且已解析出行号
- L(path, line, expect)：读真实文件，确认该行包含预期文本
- CONST(name)：常量必须在扫描结果里
- XOPT(name)/ENV(name)/CLI(flag)/CFG(name)：选项/环境变量/CLI/配置字段必须在扫描结果里
- OP(name)：opcode 必须在扫描结果里
任一失败抛异常，构建失败。"""
import json
import os

REPO = os.path.expanduser("~/git/cpython")
FACTS = json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "facts.json"), encoding="utf-8"))
_cache = {}


def R(key):
    if key not in FACTS["symbols"]:
        raise KeyError(f"symbol not scanned: {key}")
    loc = FACTS["symbols"][key]
    if not loc:
        raise ValueError(f"symbol unresolved: {key}")
    return loc


def RJ(*keys):
    return " · ".join(R(k) for k in keys)


def L(path, line, expect):
    if path not in _cache:
        with open(os.path.join(REPO, path), encoding="utf-8") as f:
            _cache[path] = f.read().splitlines()
    ls = _cache[path]
    if not (1 <= line <= len(ls)):
        raise ValueError(f"{path}:{line} out of range")
    if expect not in ls[line - 1]:
        raise ValueError(f"{path}:{line} does not contain {expect!r}; actual: {ls[line-1]!r}")
    return f"{path}:{line}"


def CONST(name):
    hits = [c for c in FACTS["constants"] if c["name"] == name]
    if not hits:
        raise KeyError(f"constant not scanned: {name}")
    return hits[0]


def XOPT(name):
    hits = [x for x in FACTS["xoptions"] if x["name"] == name]
    if not hits:
        raise KeyError(f"-X option not scanned: {name}")
    return hits[0]


def ENV(name):
    hits = [e for e in FACTS["envVars"] if e["name"] == name]
    if not hits:
        raise KeyError(f"env var not scanned: {name}")
    return hits[0]


def CLI(flag):
    hits = [c for c in FACTS["cliOptions"] if c["flag"] == flag]
    if not hits:
        raise KeyError(f"cli option not scanned: {flag}")
    return hits[0]


def CFG(name):
    hits = [c for c in FACTS["configSpecs"] if c["name"] == name]
    if not hits:
        raise KeyError(f"config spec not scanned: {name}")
    return hits[0]


def OP(name):
    hits = [o for o in FACTS["opcodes"] if o["name"] == name]
    if not hits:
        raise KeyError(f"opcode not scanned: {name}")
    return hits[0]