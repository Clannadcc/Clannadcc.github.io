# -*- coding: utf-8 -*-
"""源码引用校验层：所有 path:line 都由这里生成，找不到就抛异常，防止手抄行号。"""
import json
import os

REPO = "/Users/cooldercoolder/git/kubernetes"
HERE = os.path.dirname(os.path.abspath(__file__))
FACTS = json.load(open(os.path.join(HERE, "..", "data", "facts.json"), encoding="utf-8"))
CH = json.load(open(os.path.join(HERE, "..", "data", "chains.json"), encoding="utf-8"))

_SYM = {(s["file"], s["symbol"]): s for s in FACTS["symbols"]}
_FLAG = {f["name"]: f for f in FACTS["flags"]}
_DFLT = {(d["file"], d["field"]): d for d in FACTS["defaults"]}
_GATE = {g["name"]: g for g in FACTS["featureGates"]}


def ref(path, symbol):
    """返回 'path:line'，行号来自 facts.json 的扫描结果。"""
    s = _SYM.get((path, symbol))
    if not s or s["kind"] == "missing":
        raise KeyError(f"符号未在扫描结果中：{path} :: {symbol}")
    return f"{path}:{s['line']}"


def sig(path, symbol):
    s = _SYM.get((path, symbol))
    return s["sig"] if s else ""


def line_ref(path, line, expect):
    """显式行号也要过一遍真实文件校验：该行必须包含 expect。"""
    full = os.path.join(REPO, path)
    with open(full, encoding="utf-8", errors="replace") as f:
        lines = f.readlines()
    if line < 1 or line > len(lines):
        raise IndexError(f"行号越界：{path}:{line}")
    actual = lines[line - 1].rstrip("\n")
    if expect not in actual:
        raise AssertionError(f"引用校验失败 {path}:{line}\n  期望包含: {expect}\n  实际内容: {actual}")
    return f"{path}:{line}"


def flag(name):
    f = _FLAG.get(name)
    if not f:
        raise KeyError(f"flag 未扫描到：{name}")
    return f"{f['file']}:{f['line']}"


def flag_default(name):
    f = _FLAG.get(name)
    if not f:
        raise KeyError(f"flag 未扫描到：{name}")
    return f["defaultExpr"]


def dflt(path, field):
    d = _DFLT.get((path, field))
    if not d:
        raise KeyError(f"默认值赋值未扫描到：{path} :: {field}")
    return f"{path}:{d['line']}"


def gate(name):
    g = _GATE.get(name)
    if not g:
        raise KeyError(f"feature gate 未扫描到：{name}")
    return g


def loc(path, symbol):
    """给前端用的结构化引用：{p, l, s}"""
    s = _SYM.get((path, symbol))
    if not s or s["kind"] == "missing":
        raise KeyError(f"符号未在扫描结果中：{path} :: {symbol}")
    return {"p": path, "l": s["line"], "s": symbol}
