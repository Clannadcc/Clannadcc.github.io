#!/usr/bin/env python3
"""引用校验层：讲解内容里的每条源码引用必须经过这里。
- R(symbol)：符号必须在 scan.py 的扫描结果里
- L(path, line, expect)：读真实文件确认该行包含预期文本
- P(name)：server_args 字段（arg_groups/fields/*.py）必须在扫描结果里
任一失败抛异常，构建失败。"""
import json
import os

HOME = os.path.expanduser("~")
REPO = os.path.join(HOME, "git/sglang-tar")
FACTS = json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "facts.json"), encoding="utf-8"))
SYMBOLS = FACTS["symbols"]
CLASSES = FACTS["classes"]
ARGS = {a["n"]: a for a in FACTS["argFields"]}
_cache = {}
USED = []


def R(symbol):
    s = SYMBOLS.get(symbol)
    if not s or not s.get("loc"):
        raise KeyError(f"symbol {symbol} not scanned")
    USED.append(s["loc"])
    return s["loc"]


def C(name):
    c = CLASSES.get(name)
    if not c:
        raise KeyError(f"class {name} not scanned")
    USED.append(c["loc"])
    return c["loc"]


def L(path, line, expect):
    if path not in _cache:
        with open(os.path.join(REPO, path), encoding="utf-8", errors="replace") as f:
            _cache[path] = f.read().splitlines()
    lines = _cache[path]
    if not (1 <= line <= len(lines)):
        raise ValueError(f"{path}:{line} out of range")
    if expect not in lines[line - 1]:
        raise ValueError(f"{path}:{line} lacks {expect!r}; actual {lines[line-1]!r}")
    USED.append(f"{path}:{line}")
    return f"{path}:{line}"


def arg(name):
    a = ARGS.get(name)
    if not a:
        raise KeyError(f"arg {name} not scanned")
    return a


def P(name):
    """参数字段引用，返回 loc。"""
    a = arg(name)
    USED.append(a["loc"])
    return a["loc"]


def route(path):
    hits = [r for r in FACTS["routes"] if r["path"] == path]
    if not hits:
        raise KeyError(f"route {path} not scanned")
    USED.append(hits[0]["loc"])
    return hits[0]


def attn(name):
    hits = [b for b in FACTS["attnBackends"] if b["name"] == name]
    if not hits:
        raise KeyError(f"attn backend {name} not scanned")
    USED.append(hits[0]["loc"])
    return hits[0]


def fmode(name):
    hits = [m for m in FACTS["forwardModes"] if m["name"] == name]
    if not hits:
        raise KeyError(f"forward mode {name} not scanned")
    USED.append(hits[0]["loc"])
    return hits[0]