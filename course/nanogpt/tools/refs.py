#!/usr/bin/env python3
"""引用校验层：讲解内容里的源码引用必须经过这里。
- A(file, key)：锚点必须在 scan.py 的 anchors 里且已解析出行号
- AJ(file, *keys)：多锚点拼接
- L(path, line, expect)：读真实文件，确认该行包含预期文本
- TD(name)/SD(name)/BD(name)：train/sample/bench 全局默认值必须在扫描结果里
- GC(name)：GPTConfig 字段必须在扫描结果里
任一失败抛异常，构建失败。"""
import json
import os

REPO = os.path.expanduser("~/git/nanoGPT")
FACTS = json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "facts.json"), encoding="utf-8"))
_cache = {}


def A(file, key):
    anchors = FACTS["anchors"][file]
    if key not in anchors:
        raise KeyError(f"anchor not scanned: {file}:{key}")
    v = anchors[key]
    if not v:
        raise ValueError(f"anchor unresolved: {file}:{key}")
    return f"{file}:{v['line']}"


def AJ(file, *keys):
    return " · ".join(A(file, k) for k in keys)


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


def _find_global(key, name):
    hits = [g for g in FACTS[key] if g["name"] == name]
    if not hits:
        raise KeyError(f"{key} global not scanned: {name}")
    return hits[0]


def TD(name):
    return _find_global("train_globals", name)


def SD(name):
    return _find_global("sample_globals", name)


def BD(name):
    return _find_global("bench_globals", name)


def GC(name):
    hits = [g for g in FACTS["gptconfig_fields"] if g["name"] == name]
    if not hits:
        raise KeyError(f"GPTConfig field not scanned: {name}")
    return hits[0]


def CLS(name):
    hits = [c for c in FACTS["classes"]["model.py"] if c["name"] == name]
    if not hits:
        raise KeyError(f"class not scanned: {name}")
    return hits[0]


def M(clsname, method):
    c = CLS(clsname)
    hits = [m for m in c["methods"] if m["name"] == method]
    if not hits:
        raise KeyError(f"method not scanned: {clsname}.{method}")
    return f"model.py:{hits[0]['line']}"


def CFG(fn):
    hits = [c for c in FACTS["config_files"] if c["file"] == f"config/{fn}"]
    if not hits:
        raise KeyError(f"config file not scanned: {fn}")
    return hits[0]