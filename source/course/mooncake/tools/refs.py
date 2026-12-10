#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""引用校验层：讲解内容里的每条源码引用必须经过这里。
- R(symbol)：符号必须在 scan.py 的扫描结果里（Class::method 或自由函数）
- L(path, line, expect)：读真实文件确认该行包含预期文本
- S(name)：结构体必须在扫描结果里
- E(env)：环境变量必须在扫描结果里（config.cpp getenv）
- G(name, comp)：gflags 必须在扫描结果里
- O(name)：CMake option 必须在扫描结果里
任一失败抛异常，构建失败。"""
import json
import os

HOME = os.path.expanduser("~")
REPO = os.path.join(HOME, "git/Mooncake")
FACTS = json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "facts.json"),
                       encoding="utf-8"))
SYMBOLS = FACTS["symbols"]
STRUCTS = {s["name"]: s for s in FACTS["structs"]}
ENVS = {e["name"]: e for e in FACTS["envVars"]}
GFLAGS = {(g["name"], g["comp"]): g for g in FACTS["gflags"]}
OPTIONS = {o["name"]: o for o in FACTS["cmakeOptions"]}
ENUMS = {e["name"]: e for e in FACTS["enums"]}
PYBIND = {(p["name"], p["comp"]): p for p in FACTS["pybind"]}
_cache = {}
USED = []


def R(symbol):
    s = SYMBOLS.get(symbol)
    if not s:
        raise KeyError(f"symbol {symbol} not scanned")
    USED.append(s["loc"])
    return s["loc"]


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


def S(name):
    s = STRUCTS.get(name)
    if not s:
        raise KeyError(f"struct {name} not scanned")
    USED.append(s["loc"])
    return s["loc"]


def E(env):
    e = ENVS.get(env)
    if not e:
        raise KeyError(f"env {env} not scanned")
    USED.append(e["loc"])
    return e


def G(name, comp):
    g = GFLAGS.get((name, comp))
    if not g:
        raise KeyError(f"gflag {name} ({comp}) not scanned")
    USED.append(g["loc"])
    return g


def O(name):
    o = OPTIONS.get(name)
    if not o:
        raise KeyError(f"cmake option {name} not scanned")
    USED.append(o["loc"])
    return o


def EN(name):
    e = ENUMS.get(name)
    if not e:
        raise KeyError(f"enum {name} not scanned")
    USED.append(e["loc"])
    return e


def PB(name, comp):
    p = PYBIND.get((name, comp))
    if not p:
        raise KeyError(f"pybind {name} ({comp}) not scanned")
    USED.append(p["loc"])
    return p