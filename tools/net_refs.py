#!/usr/bin/env python3
"""三层云原生网络讲义的引用校验层（OVS / OVN / Kube-OVN 三仓库通用）。

引用的写法是 `repo:path:symbol`，例如：
    ovs:ofproto/ofproto-dpif-upcall.c:udpif_upcall_handler
    ovn:northd/lflow-mgr.c:lflow_table_sync_to_sb
    kube-ovn:pkg/daemon/handler.go:handleAdd

三种寻址，和 KubeVirt 那套一致：
    repo:path::#子串      按原文子串定位（注释引文、结构体字段）
    repo:path:symbol      按定义定位（函数 / 类型 / 宏 / 常量）
    repo:path:123         手写行号，可选 must 再核内容

C 与 Go 的定义风格不同，ref() 分两套正则：
  C  函数名顶格独占一行（返回类型在上一行），如 `iface_configure_qos(struct iface *...`
     （`grep -n '^iface_configure_qos' vswitchd/bridge.c` 能搜到，说明它是顶格的）
  Go `func Name(` / `func (r *Recv) Name(` / `type Name struct`
任一断言失败就记录，构建结束时统一报错退出——不让错行号上站。
"""
import os
import re

REPOS = {
    "ovs": os.environ.get("NET_OVS_REPO", "/Users/clannad/git/ovs"),
    "ovn": os.environ.get("NET_OVN_REPO", "/Users/clannad/git/ovn"),
    "kube-ovn": os.environ.get("NET_KOVN_REPO", "/Users/clannad/git/kube-ovn"),
}

_errors = []
_cache = {}


def _split(loc):
    """`repo:path:tail` -> (repo, path, tail)。path 里不含冒号，安全。"""
    repo, _, rest = loc.partition(":")
    path, _, tail = rest.partition(":")
    return repo, path, tail


def _read(repo, rel):
    key = repo + ":" + rel
    if key in _cache:
        return _cache[key]
    root = REPOS.get(repo)
    if not root:
        _errors.append("未知仓库 %r（%s）" % (repo, rel))
        return None
    p = os.path.join(root, rel)
    if not os.path.isfile(p):
        _errors.append("文件不存在: %s:%s" % (repo, rel))
        _cache[key] = None
        return None
    with open(p, encoding="utf-8", errors="ignore") as f:
        _cache[key] = f.read().split("\n")
    return _cache[key]


def line_ref(loc):
    repo, rel, tail = _split(loc)
    lines = _read(repo, rel)
    if lines is None:
        return loc
    try:
        n = int(tail)
    except ValueError:
        _errors.append("行号不是数字: %s" % loc)
        return loc
    if n < 1 or n > len(lines):
        _errors.append("行号越界: %s（该文件共 %d 行）" % (loc, len(lines)))
        return loc
    # 手写行号只能核「这一行确实像行号该指的代码」——空行或孤立括号说明它漂了。
    # 只对 C/Go 源码做这个弱校验（JSON/YAML/RST 的首行常是 `{`，误报）。
    # 它能挡住整段挪位，挡不住细微偏移，所以正文尽量用符号寻址。
    if rel.endswith((".c", ".h", ".go")):
        s = lines[n - 1].strip()
        if not s or s in ("{", "}", "};", ")", ");", "*/"):
            _errors.append("行号指向空行/孤立括号，疑似漂移: %s" % loc)
    return loc


def ref(loc, nth=1):
    """按符号定义找行号。支持 C 与 Go 两种风格。"""
    repo, rel, tail = _split(loc)
    lines = _read(repo, rel)
    if lines is None:
        return loc

    name = tail
    esc = re.escape(name)
    # 按「严格 → 宽松」排优先级，逐条扫全文件：先命中的赢。
    # 不能对每一行依次试所有正则——那样文件顶部的函数原型（`static void foo(...);`）
    # 会先于定义体命中，行号就指到声明上去了（实测：iface_configure_qos 指到 351 而非 4975）。
    pats = [
        # C: 函数名顶格独占一行（OVS 风格：返回类型在上一行）。这是最可靠的签名。
        r"^%s\(" % esc,
        # Go: 方法（接收者里可能有空格，如 (c *Controller)）
        r"^func \([^)]*\) %s\(" % esc,
        # Go: 函数
        r"^func %s\(" % esc,
        # Go: 类型
        r"^type %s\b" % esc,
        # C: 单行定义的函数（static int foo(...) / void foo(...)）
        r"^(?:static\s+|inline\s+)*(?:const\s+)?[A-Za-z_][\w \t\*]*\b%s\(" % esc,
        # C: struct / enum / union 定义
        r"^(?:typedef\s+)?(?:struct|enum|union)\s+%s\b" % esc,
        # C: 宏
        r"^#define\s+%s\b" % esc,
        # C: 顶格定义的变量 / 结构体成员
        r"^%s\s*(?:\[[^\]]*\])?\s*=" % esc,
        # C: 带类型前缀的数组定义（`static const struct ctl_command_syntax vsctl_commands[] = {`）
        # 名字不在行首，上面几条都要求 ^NAME，必须单独补一条；`[^=;]*` 保证不跨语句。
        r"^(?:static\s+)?(?:const\s+)?[A-Za-z_][\w \t\*]*\b%s\s*\[\s*[^\]]*\]\s*=" % esc,
        r"^static\s+const\s+[^=;]*\b%s\s*=" % esc,
        # Go: 常量 / 变量
        r"^\s*(?:const|var)?\s*%s\b\s*(?:[\w\*\[\]\.]+\s*)?=" % esc,
        # C: 缩进 4 格的枚举成员（最后手段，容易误伤，放最后）
        r"^\s{4}%s(?:\s*=\s*[^,;]+)?,?\s*$" % esc,
    ]
    for p in pats:
        rx = re.compile(p)
        for i, line in enumerate(lines, 1):
            if rx.match(line):
                nth -= 1
                if nth <= 0:
                    return "%s:%s:%d" % (repo, rel, i)
    _errors.append("符号未找到: %s 里没有 %s" % (loc, name))
    return loc


def grep(loc):
    """loc = `repo:path::#needle`；need 缺省时取子串本身。"""
    a, _, needle = loc.partition("::#")
    repo, _, rel = a.partition(":")
    lines = _read(repo, rel)
    if lines is None:
        return loc
    for i, line in enumerate(lines, 1):
        if needle in line:
            return "%s:%s:%d" % (repo, rel, i)
    _errors.append("子串未找到: %s 里没有 %r" % (loc, needle))
    return loc


def resolve(loc):
    """统一入口：把三种写法解析成 `repo:path:line`（用于显示出来给读者）。"""
    if not loc:
        return ""
    if "::#" in loc:
        return grep(loc)
    tail = loc.rsplit(":", 1)[-1]
    if tail.isdigit():
        return line_ref(loc)
    return ref(loc)


def report():
    return (not _errors), list(_errors)


def snippet(loc, before=0, after=0):
    """取原文，用于把真实代码嵌进页面。loc 必须已是 `repo:path:line`。"""
    repo, rel, tail = _split(loc)
    lines = _read(repo, rel)
    if not lines or not tail.isdigit():
        return []
    n = int(tail)
    lo, hi = max(1, n - before), min(len(lines), n + after)
    return [(k, lines[k - 1]) for k in range(lo, hi + 1)]
