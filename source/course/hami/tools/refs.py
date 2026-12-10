#!/usr/bin/env python3
"""引用校验层：所有讲解内容里的源码引用必须经过这里。
- ref(symbol)：符号必须在 scan.py 的扫描结果里
- line_ref(path, line, expect)：读真实文件，确认该行包含预期文本
两者任一失败直接抛异常，构建失败。"""
import json
import os

REPO = os.path.expanduser("~/git/HAMi")
FACTS = json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "facts.json"), encoding="utf-8"))
_cache = {}


def ref(symbol):
    if symbol not in FACTS["symbols"]:
        raise KeyError(f"symbol not scanned: {symbol}")
    return FACTS["symbols"][symbol]["loc"]


def sym(symbol):
    if symbol not in FACTS["symbols"]:
        raise KeyError(f"symbol not scanned: {symbol}")
    return FACTS["symbols"][symbol]


def line_ref(path, line, expect):
    if path not in _cache:
        with open(os.path.join(REPO, path), encoding="utf-8") as f:
            _cache[path] = f.read().splitlines()
    lines = _cache[path]
    if not (1 <= line <= len(lines)):
        raise ValueError(f"{path}:{line} out of range")
    if expect not in lines[line - 1]:
        raise ValueError(f"{path}:{line} does not contain {expect!r}; actual: {lines[line-1]!r}")
    return f"{path}:{line}"


def values_at(section, name):
    """取 values.yaml 中某 section 下的 key 记录"""
    hits = [v for v in FACTS["values"] if v["n"] == name and v["section"] == section]
    if not hits:
        raise KeyError(f"values {section}.{name} not scanned")
    return hits[0]