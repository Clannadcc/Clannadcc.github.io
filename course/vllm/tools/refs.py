#!/usr/bin/env python3
"""引用校验层：讲解内容里的源码引用必须经过这里。
- R(symbol_key)：符号必须在 scan.py 的 symbols 里且已解析出行号
- L(path, line, expect)：读真实文件，确认该行包含预期文本
- P(cls, name)：参数必须在 configParams 扫描结果里，返回其 loc
任一失败抛异常，构建失败。"""
import json
import os

REPO = os.path.expanduser("~/git/vllm")
FACTS = json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "facts.json"), encoding="utf-8"))
_cache = {}


def R(key):
    if key not in FACTS["symbols"]:
        raise KeyError(f"symbol not scanned: {key}")
    loc = FACTS["symbols"][key]
    if not loc:
        raise ValueError(f"symbol unresolved: {key}")
    return loc


def L(path, line, expect):
    if path not in _cache:
        with open(os.path.join(REPO, path), encoding="utf-8") as f:
            _cache[path] = f.read().splitlines()
    lines = _cache[path]
    if not (1 <= line <= len(lines)):
        raise ValueError(f"{path}:{line} out of range")
    if expect not in lines[line - 1]:
        raise ValueError(f"{path}:{line} does not contain {expect!r}; actual: {lines[line-1]!r}")
    return f"{path}:{line}"


def P(cls, name):
    hits = [p for p in FACTS["configParams"] if p["cls"] == cls and p["name"] == name]
    if not hits:
        raise KeyError(f"config param not scanned: {cls}.{name}")
    return hits[0]["loc"]


def PV(cls, name):
    """返回参数扫描记录（含 default/doc）"""
    hits = [p for p in FACTS["configParams"] if p["cls"] == cls and p["name"] == name]
    if not hits:
        raise KeyError(f"config param not scanned: {cls}.{name}")
    return hits[0]


def EV(name):
    hits = [e for e in FACTS["envVars"] if e["name"] == name]
    if not hits:
        raise KeyError(f"env var not scanned: {name}")
    return hits[0]["loc"]


def CONST(name):
    hits = [c for c in FACTS["constants"] if c["name"] == name]
    if not hits:
        raise KeyError(f"constant not scanned: {name}")
    return hits[0]