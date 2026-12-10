#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""引用校验层：讲解内容里的每条源码引用必须经过这里。
- ref(symbol)：符号必须在 scan.py 的扫描结果里
- line_ref(path, line, expect)：读真实文件确认该行包含预期文本
- cs(key)：callSites 里脚本定位的证据行
任一失败抛异常，构建失败。"""
import json
import os

HOME = os.path.expanduser("~")
NCCL = os.path.join(HOME, "git/nccl")
FACTS = json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "facts.json"), encoding="utf-8"))
SYMBOLS = FACTS["ncclSymbols"]
CALLSITES = FACTS["callSites"]
_cache = {}
USED = []


def ref(symbol):
    s = SYMBOLS.get(symbol)
    if not s or not s.get("loc"):
        raise KeyError(f"nccl:{symbol} not scanned")
    USED.append(s["loc"])
    return s["loc"]


def line_ref(path, line, expect):
    if path not in _cache:
        with open(os.path.join(NCCL, path), encoding="utf-8", errors="replace") as f:
            _cache[path] = f.read().splitlines()
    lines = _cache[path]
    if not (1 <= line <= len(lines)):
        raise ValueError(f"{path}:{line} out of range")
    if expect not in lines[line - 1]:
        raise ValueError(f"{path}:{line} lacks {expect!r}; actual {lines[line-1]!r}")
    USED.append(f"{path}:{line}")
    return f"{path}:{line}"


def cs(key):
    c = CALLSITES.get(key)
    if not c:
        raise KeyError(f"callSite {key} not scanned")
    USED.append(c["loc"])
    return c["loc"]


def cstext(key):
    return CALLSITES[key]["text"]


def param(env):
    for coll in ("ncclParams", "ncclDefineParams"):
        hits = [p for p in FACTS[coll] if p["env"] == env]
        if hits:
            return hits[0]
    ghits = [p for p in FACTS["ncclGetenv"] if p["env"] == env]
    if ghits:
        return {"env": env, "default": "（字符串型，getenv 直读，未设=自动）", "loc": ghits[0]["loc"]}
    raise KeyError(f"param {env} not scanned")


# ncclGetLevel 型距离参数（paths.cc），支持字符串/旧式数字，未设哨兵 -2。
_LEVEL_PARAMS = {
    "NCCL_P2P_DISABLE": ("src/graph/paths.cc", 310, '"NCCL_P2P_DISABLE"'),
    "NCCL_P2P_LEVEL": ("src/graph/paths.cc", 310, '"NCCL_P2P_LEVEL"'),
    "NCCL_NET_GDR_LEVEL": ("src/graph/paths.cc", 542, '"NCCL_NET_GDR_LEVEL"'),
}


def lparam(env):
    path, line, expect = _LEVEL_PARAMS[env]
    loc = line_ref(path, line, expect)
    return {"env": env, "default": "未设=自动（哨兵 -2）", "loc": loc}


def doc(env):
    hits = [d for d in FACTS["envDoc"] if d["env"] == env]
    if not hits:
        raise KeyError(f"doc section {env} not found")
    return hits[0]


def struct(name):
    hits = [s for s in FACTS["structs"] if s["type"] == name]
    if not hits:
        raise KeyError(f"struct {name} not scanned")
    return hits[0]