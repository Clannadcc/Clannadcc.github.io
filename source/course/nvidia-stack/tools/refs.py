#!/usr/bin/env python3
"""引用校验层：讲解内容里的每条源码引用必须经过这里。
- ref(repo, symbol)：符号必须在 scan.py 的扫描结果里
- line_ref(repo, path, line, expect)：读真实文件确认该行包含预期文本
任一失败抛异常，构建失败。"""
import json
import os

HOME = os.path.expanduser("~")
REPOS = {
    "nccl": os.path.join(HOME, "git/nccl"),
    "drv": os.path.join(HOME, "git/open-gpu-kernel-modules"),
    "gdr": os.path.join(HOME, "git/gdrcopy"),
}
FACTS = json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "facts.json"), encoding="utf-8"))
SYMBOLS = {
    "nccl": FACTS["ncclSymbols"],
    "drv": FACTS["driverSymbols"],
    "gdr": FACTS["gdrSymbols"],
}
_cache = {}
USED = []


def ref(repo, symbol):
    s = SYMBOLS[repo].get(symbol)
    if not s or not s.get("loc"):
        raise KeyError(f"{repo}:{symbol} not scanned")
    USED.append((repo, s["loc"]))
    return s["loc"]


def line_ref(repo, path, line, expect):
    key = (repo, path)
    if key not in _cache:
        with open(os.path.join(REPOS[repo], path), encoding="utf-8", errors="replace") as f:
            _cache[key] = f.read().splitlines()
    lines = _cache[key]
    if not (1 <= line <= len(lines)):
        raise ValueError(f"{repo} {path}:{line} out of range")
    if expect not in lines[line - 1]:
        raise ValueError(f"{repo} {path}:{line} lacks {expect!r}; actual {lines[line-1]!r}")
    USED.append((repo, f"{path}:{line}"))
    return f"{path}:{line}"


def param(env):
    """按 env 名取 NCCL_PARAM 记录（可能多处定义，取第一处）；
    回退到 ncclGetEnv 直读（字符串型参数无 int 默认）。"""
    hits = [p for p in FACTS["ncclParams"] if p["env"] == env]
    if not hits:
        hits = [p for p in FACTS["ncclDefineParams"] if p["env"] == env]
    if hits:
        return hits[0]
    ghits = [p for p in FACTS["ncclGetenv"] if p["env"] == env]
    if ghits:
        return {"env": env, "default": "（字符串型，getenv 直读，未设=自动）", "loc": ghits[0]["loc"]}
    raise KeyError(f"param {env} not scanned")


# 距离级别类参数：经 ncclGetLevel 解析（paths.cc），支持 LOC/NVL/PIX/PXB/PHB/SYS 字符串或旧式数字。
# 未设置时哨兵值 -2（= 沿用自动逻辑），见 paths.cc:298 "*level = l >= 0 ? l : -2;"
_LEVEL_PARAMS = {
    "NCCL_P2P_DISABLE": ("src/graph/paths.cc", 310, '"NCCL_P2P_DISABLE"'),
    "NCCL_P2P_LEVEL": ("src/graph/paths.cc", 310, '"NCCL_P2P_LEVEL"'),
    "NCCL_NET_GDR_LEVEL": ("src/graph/paths.cc", 542, '"NCCL_NET_GDR_LEVEL"'),
}


def lparam(env):
    """ncclGetLevel 型参数：用 line_ref 实证调用点后返回。"""
    path, line, expect = _LEVEL_PARAMS[env]
    loc = line_ref("nccl", path, line, expect)
    return {"env": env, "default": "未设=自动（哨兵 -2）", "loc": loc}


def dparam(env):
    hits = [p for p in FACTS["ncclDefineParams"] if p["env"] == env]
    if not hits:
        raise KeyError(f"DEFINE param {env} not scanned")
    return hits[0]


def nvreg(name):
    hits = [p for p in FACTS["nvreg"] if p["name"] == name]
    if not hits:
        raise KeyError(f"nvreg {name} not scanned")
    return hits[0]


def uvmparam(name):
    hits = [p for p in FACTS["uvmParams"] if p["name"] == name]
    if not hits:
        raise KeyError(f"uvm param {name} not scanned")
    return hits[0]