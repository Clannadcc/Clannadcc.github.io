#!/usr/bin/env python3
"""引用校验层：讲解内容里的源码引用必须经过这里。
- R(symbol_key)：符号必须在 scan.py 的 symbols 里且已解析出行号
- L(path, line, expect)：读真实文件，确认该行包含预期文本
- CD(name)/MD(name)：common/model/context 默认值必须在扫描结果里
- ARG(flag)：CLI 参数必须在扫描结果里
任一失败抛异常，构建失败。"""
import json
import os

REPO = os.path.expanduser("~/git/llama.cpp")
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


def CD(name):
    hits = [p for p in FACTS["commonDefaults"] if p["name"] == name]
    if not hits:
        raise KeyError(f"common default not scanned: {name}")
    return hits[0]


def MD(name):
    hits = [p for p in FACTS["modelDefaults"] if p["name"] == name]
    if not hits:
        raise KeyError(f"model default not scanned: {name}")
    return hits[0]


def XD(name):
    hits = [p for p in FACTS["contextDefaults"] if p["name"] == name]
    if not hits:
        raise KeyError(f"context default not scanned: {name}")
    return hits[0]


def ARG(flag):
    hits = [a for a in FACTS["cliArgs"] if flag in a["flags"]]
    if not hits:
        raise KeyError(f"cli arg not scanned: {flag}")
    return hits[0]


def CONST(name):
    hits = [c for c in FACTS["constants"] if c["name"] == name]
    if not hits:
        raise KeyError(f"constant not scanned: {name}")
    return hits[0]
