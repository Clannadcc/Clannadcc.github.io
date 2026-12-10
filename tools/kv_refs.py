#!/usr/bin/env python3
"""KubeVirt 内部机制讲义的引用校验层。

设计原则：正文里的每个 `路径:行号` 都必须能在真实源码里核实。
本模块提供三个函数，供 build_data.py 在装配数据时调用：

  ref(rel, symbol)        断言 符号 在文件里存在，返回 "rel:行号"
  line_ref(rel, line, must) 断言 第 line 行 包含 must 子串，返回 "rel:line"
  fn_ref(rel, func)       断言 函数定义存在（带接收者与否都行）

任一断言失败 -> 收集错误，构建结束时统一报错并退出，绝不静默降级。
这正是"结构性事实必须脚本生成"的落实手段：手抄的行号会漂移，
这里让它在构建期就炸出来。
"""
import os
import re

REPO = os.environ.get("KUBEVIRT_REPO", "/Users/clannad/git/kubevirt")

_errors = []
_cache = {}


def _read(rel):
    """读文件并按行缓存。整个构建只读一轮源码。"""
    if rel in _cache:
        return _cache[rel]
    path = os.path.join(REPO, rel)
    if not os.path.isfile(path):
        _cache[rel] = None
        return None
    with open(path, encoding="utf-8", errors="ignore") as f:
        _cache[rel] = f.read().split("\n")
    return _cache[rel]


def _fail(kind, detail):
    _errors.append("%s: %s" % (kind, detail))


def line_ref(rel, line, must=None):
    """校验第 line 行（1-based）存在；给了 must 就再校验该行含此子串。"""
    lines = _read(rel)
    if lines is None:
        _fail("文件不存在", rel)
        return "%s:%d" % (rel, line)
    if line < 1 or line > len(lines):
        _fail("行号越界", "%s:%d（该文件共 %d 行）" % (rel, line, len(lines)))
        return "%s:%d" % (rel, line)
    if must and must not in lines[line - 1]:
        _fail("行内容不符", "%s:%d 期望含 %r，实际是 %r"
              % (rel, line, must, lines[line - 1].strip()[:120]))
    return "%s:%d" % (rel, line)


def ref(rel, symbol, nth=1):
    """按符号定义找行号。

    支持五类形式：
      func Name(                普通函数
      func (r *Recv) Name(      方法（接收者里允许空格，如 `c *Controller`）
      type Name struct|interface
      Name = ...                常量/变量
      带引号的 flag 字面量      如 "vmi-controller-threads" —— 参数名不是 Go 符号，
                                要用字符串字面量去匹配 flag 注册行
    """
    lines = _read(rel)
    if lines is None:
        _fail("文件不存在", rel)
        return "%s:%s" % (rel, symbol)

    # 参数名（含连字符）走字面量匹配：找 `"name"` 出现在 flag 注册里的行
    if re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)+", symbol):
        needle = '"%s"' % symbol
        for i, line in enumerate(lines, 1):
            if needle in line and ("flag." in line or "pflag." in line):
                nth -= 1
                if nth <= 0:
                    return "%s:%d" % (rel, i)
        _fail("参数未找到", "%s 里没有注册 %r" % (rel, symbol))
        return "%s:%s" % (rel, symbol)

    pats = [
        r"^func \([^)]*\) %s\(" % re.escape(symbol),            # 方法
        r"^func %s\(" % re.escape(symbol),                       # 函数
        r"^type %s\b" % re.escape(symbol),                       # 类型
        # 常量/变量：可能带 const/var 前缀，也可能带类型标注。
        # 末尾的 \b 不可省：否则查 `Connection` 会命中 `const ConnectionTimeout = ...`
        # （`[\w...]+` 把 Timeout 吃掉再匹配 =），行号就指错地方了。
        r"^\s*(?:const|var)?\s*%s\b\s*(?:[\w\*\[\]\.]+\s*)?=" % re.escape(symbol),
    ]
    for i, line in enumerate(lines, 1):
        for p in pats:
            if re.match(p, line):
                nth -= 1
                if nth <= 0:
                    return "%s:%d" % (rel, i)
    _fail("符号未找到", "%s 里没有 %s 的定义" % (rel, symbol))
    return "%s:%s" % (rel, symbol)


def method_ref(rel, recv, name):
    """精确匹配方法：func (x *Recv) Name( —— 用于同名方法散布在多个类型上的情况。"""
    lines = _read(rel)
    if lines is None:
        _fail("文件不存在", rel)
        return "%s:%s.%s" % (rel, recv, name)
    pat = r"^func \(\w+ \*?%s\) %s\(" % (re.escape(recv), re.escape(name))
    for i, line in enumerate(lines, 1):
        if re.match(pat, line):
            return "%s:%d" % (rel, i)
    _fail("方法未找到", "%s 里没有 (*%s).%s" % (rel, recv, name))
    return "%s:%s.%s" % (rel, recv, name)


def const_ref(rel, name):
    """常量/变量定义行。用于 qemuTimeoutJitterRange 这类不在 const 块首行的名字。"""
    lines = _read(rel)
    if lines is None:
        _fail("文件不存在", rel)
        return "%s:%s" % (rel, name)
    pat = r"^\s*(?:const\s+)?%s\s*(?:[\w\*\[\]\.]+\s*)?=" % re.escape(name)
    for i, line in enumerate(lines, 1):
        if re.match(pat, line):
            return "%s:%d" % (rel, i)
    _fail("常量未找到", "%s 里没有 %s" % (rel, name))
    return "%s:%s" % (rel, name)


def grep_ref(rel, needle, nth=1):
    """按原文子串找行号。适合查“某句注释”“某个字面量出现在哪”。"""
    lines = _read(rel)
    if lines is None:
        _fail("文件不存在", rel)
        return "%s:%s" % (rel, needle)
    for i, line in enumerate(lines, 1):
        if needle in line:
            nth -= 1
            if nth <= 0:
                return "%s:%d" % (rel, i)
    _fail("子串未找到", "%s 里没有 %r" % (rel, needle))
    return "%s:%s" % (rel, needle)


def mk_ref(rel, target):
    """Makefile 目标定义行（形如 `go-test:` 出现在行首）。

    不能走 ref()：ref 里「带连字符走 flag 字面量」的分支会把 `go-test` 当成命令行参数，
    而 Makefile 里没有 flag. 前缀，必然找不到。
    """
    lines = _read(rel)
    if lines is None:
        _fail("文件不存在", rel)
        return "%s:%s" % (rel, target)
    pat = r"^%s:(?!=)" % re.escape(target)
    for i, line in enumerate(lines, 1):
        if re.match(pat, line):
            return "%s:%d" % (rel, i)
    _fail("Makefile 目标未找到", "%s 里没有目标 %s" % (rel, target))
    return "%s:%s" % (rel, target)


def lines_of(rel):
    """返回文件的全部行，供需要读代码原文的场景用。"""
    return _read(rel) or []


def snippet(rel, line, before=0, after=0):
    """取一段源码原文，用于把真实代码嵌进页面。行号 1-based。"""
    lines = _read(rel)
    if not lines:
        return []
    lo = max(1, line - before)
    hi = min(len(lines), line + after)
    return [(n, lines[n - 1]) for n in range(lo, hi + 1)]


def report():
    """构建结束时调用。返回 (ok, messages)。"""
    return (not _errors), list(_errors)