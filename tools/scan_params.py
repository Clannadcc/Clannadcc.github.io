#!/usr/bin/env python3
"""从源码提取参数与默认值，生成参数手册的原始数据。

三个来源，分开采集，避免混为一谈：
  A. 命令行 flag：两种注册器都要抓
       - pflag.String("name", default, "usage")      —— virt-launcher 用这个
       - flag.StringVar(&dst, "name", default, "usage") —— virt-handler / virt-controller / virt-api 用这个
     （只抓一种会漏掉 56 个参数，这是实测过的坑）
  B. CRD 默认值：func SetDefaults_Xxx(obj) 里的 obj.Field = value
  C. 结构体字段：types.go 里的 json tag，用于说明"有哪些可配项"

筛选标准（用户要求说明标准），按顺序：
  1. 影响大：出现在 sync/render/start 这些主流程函数里的参数，或控制资源分配
  2. 常调：flag 名里 debug/verbosity/timeout/period 等运维高频项
  3. 易误解：类型是指针（默认值不在此处）、布尔取反语义、单位不是直觉单位

用法:
    python3 tools/scan_params.py --repo /Users/clannad/git/kubevirt \
        --out source/course/kubevirt-internals/data/params.json
"""
import argparse
import json
import os
import re
import subprocess
import sys

# 要扫 flag 的文件。前五个是 cmd/ 下的入口，后三个是 pkg/ 下的应用装配体
# （kubevirt 的入口文件极薄，真正的 flag 注册常常在 pkg/*/application.go 或 api.go 里）
FLAG_FILES = [
    ("virt-launcher", "cmd/virt-launcher/virt-launcher.go"),
    ("virt-handler", "cmd/virt-handler/virt-handler.go"),
    ("virt-api", "pkg/virt-api/api.go"),
    ("virt-controller", "pkg/virt-controller/watch/application.go"),
    ("virt-operator", "pkg/virt-operator/application.go"),
    ("virtctl", "pkg/virtctl/root.go"),
]

# 注册器名字 -> (类型名, 是否带 &dst 首参)
#   pflag 写法: pflag.String("name", def, "usage")        无 dst
#   flag  写法: flag.StringVar(&dst, "name", def, "usage")  有 dst
REGISTRARS = {
    "pflag.String": ("String", False), "pflag.Bool": ("Bool", False),
    "pflag.Int": ("Int", False), "pflag.Int64": ("Int64", False),
    "pflag.Uint": ("Uint", False), "pflag.Duration": ("Duration", False),
    "pflag.Float64": ("Float64", False), "pflag.StringSlice": ("StringSlice", False),
    "flag.StringVar": ("String", True), "flag.BoolVar": ("Bool", True),
    "flag.IntVar": ("Int", True), "flag.Int64Var": ("Int64", True),
    "flag.UintVar": ("Uint", True), "flag.DurationVar": ("Duration", True),
    "flag.Float64Var": ("Float64", True), "flag.StringSliceVar": ("StringSlice", True),
}

# 注册调用可能跨行，且默认值本身也可能是个调用（如 filepath.Join(...)），
# 所以不能按行匹配，必须先按括号配对把整条语句切出来。
REG_START_RE = re.compile(
    r"\b(?:pflag\.(?:String|Bool|Int|Int64|Uint|Duration|Float64|StringSlice)"
    r"|flag\.(?:String|Bool|Int|Int64|Uint|Duration|Float64|StringSlice)Var)\s*\("
)


def split_top_level(s):
    """按顶层逗号切分参数，跳过括号与引号内部的逗号。

    没有这一步，`filepath.Join(util.VirtShareDir, "container-disks")` 这种
    默认值会被切成两段，后面全部错位。
    """
    out, buf, depth, quote, esc = [], [], 0, None, False
    for ch in s:
        if esc:
            buf.append(ch)
            esc = False
            continue
        if ch == "\\" and quote:
            buf.append(ch)
            esc = True
            continue
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in "\"'`":
            quote = ch
            buf.append(ch)
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == "," and depth == 0:
            out.append("".join(buf).strip())
            buf = []
            continue
        buf.append(ch)
    if buf:
        out.append("".join(buf).strip())
    return out


def iter_registrations(text):
    """产出 (注册器名, 参数列表, 起始行号)。"""
    for m in REG_START_RE.finditer(text):
        name = m.group(0)[: -1].strip()
        i, depth, quote, esc = m.end(), 1, None, False
        while i < len(text) and depth > 0:
            ch = text[i]
            if esc:
                esc = False
            elif ch == "\\" and quote:
                esc = True
            elif quote:
                if ch == quote:
                    quote = None
            elif ch in "\"'`":
                quote = ch
            elif ch in "([{":
                depth += 1
            elif ch in ")]}":
                depth -= 1
            i += 1
        body = text[m.end(): i - 1]
        line = text.count("\n", 0, m.start()) + 1
        yield name, split_top_level(body), line

DEFAULTS_FILE = "staging/src/kubevirt.io/api/core/v1/defaults.go"
TYPES_FILE = "staging/src/kubevirt.io/api/core/v1/types.go"

# 字段扫描要覆盖的文件。types.go 放主资源类型，schema.go 放 domain 层
# （磁盘/网络/设备）类型。两者合起来才是完整的"可配项"面。
API_FIELD_FILES = [
    "staging/src/kubevirt.io/api/core/v1/types.go",
    "staging/src/kubevirt.io/api/core/v1/schema.go",
]


def resolve_constants(root):
    """解析默认值里出现的符号，供手册直接显示实际值。

    默认值常写成符号或表达式，直接抄进手册等于让读者自己去翻代码：
      const defaultStartTimeout = 3 * time.Minute        -> 180s
      const defaultWatchdogTimeout = 5 * time.Minute     -> 300s
      util.VirtShareDir 这类跨包常量查不到，保留原样并标注为"符号"。

    三张表分开存，因为同一个名字在不同文件里可能是不同的值：
      plain  : 纯字面量
      dur    : N * time.Xxx
      expr   : 不带单位的算术式（如 10 * 1024 * 1024），原样保留
    """
    plain, dur = {}, {}
    const_pat = re.compile(r"^\s*(?:const\s+)?(\w+)\s*=\s*(.+?)\s*(?://.*)?$")
    unit = {"time.Second": 1, "time.Minute": 60, "time.Hour": 3600,
            "time.Millisecond": 0.001, "time.Microsecond": 1e-6}

    for _, rel in FLAG_FILES:
        path = os.path.join(root, rel)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="ignore") as f:
            for line in f:
                m = const_pat.match(line)
                if not m:
                    continue
                name, expr = m.group(1), m.group(2).strip()
                m2 = re.match(r"^([\d.]+)\s*\*\s*(time\.\w+)$", expr)
                if m2:
                    num, u = m2.groups()
                    if u in unit:
                        secs = float(num) * unit[u]
                        dur.setdefault(name, "%.0fs" % secs if secs >= 1 else "%gs" % secs)
                    continue
                if re.fullmatch(r"-?\d+", expr):
                    plain.setdefault(name, expr)
                elif re.fullmatch(r'"[^"]*"', expr):
                    plain.setdefault(name, expr)
                elif expr in ("true", "false"):
                    plain.setdefault(name, expr)
    return plain, dur


def scan_flags(root):
    """提取 flag 定义：组件、名称、类型、默认值、用途。"""
    plain, dur = resolve_constants(root)
    out = []
    for comp, rel in FLAG_FILES:
        path = os.path.join(root, rel)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="ignore") as f:
            text = f.read()

        for reg, parts, line in iter_registrations(text):
            typ, has_dst = REGISTRARS[reg]
            args = parts[1:] if has_dst else parts
            if len(args) < 3:
                continue
            raw_default = args[1].strip()
            usage = args[2].strip()
            name = args[0].strip().strip('"')
            if not name or name.startswith("%"):
                continue
            resolved = plain.get(raw_default) or dur.get(raw_default) or raw_default
            out.append({
                "source": "pflag" if reg.startswith("pflag.") else "flag",
                "component": comp,
                "file": rel,
                "line": line,
                "name": name,
                "type": typ,
                "default": resolved,
                "default_raw": raw_default,
                "resolved": resolved != raw_default,
                "usage": usage.strip('"'),
            })
    # 同一组件内同名 flag 去重
    seen, uniq = set(), []
    for f in out:
        k = (f["component"], f["name"])
        if k in seen:
            continue
        seen.add(k)
        uniq.append(f)
    return uniq


def scan_crd_defaults(root):
    """提取 SetDefaults_* 里的字段赋值。"""
    path = os.path.join(root, DEFAULTS_FILE)
    if not os.path.isfile(path):
        return []
    out = []
    with open(path, encoding="utf-8", errors="ignore") as f:
        lines = f.read().split("\n")

    cur = None
    for i, line in enumerate(lines, 1):
        m = re.match(r"^func SetDefaults_(\w+)\(", line)
        if m:
            cur = m.group(1)
            continue
        if cur and line.startswith("}"):
            cur = None
            continue
        if cur:
            m2 = re.match(r"^\s*obj\.(\w+(?:\.\w+)*)\s*=\s*(.+)$", line)
            if m2:
                out.append({
                    "source": "crd_default",
                    "target": cur,
                    "field": m2.group(1),
                    "value": m2.group(2).strip().rstrip(";"),
                    "file": DEFAULTS_FILE,
                    "line": i,
                })
    return out


def scan_fields(root):
    """从 API 包的 Go 文件里提取带 json tag 的字段，说明"有哪些可配项"。

    只收导出字段（首字母大写）且带 json tag 的——没有 json tag 的字段
    不会出现在 YAML 里，对读者没有意义。

    为什么要扫多个文件：卷与磁盘相关的类型（VolumeSource / DiskTarget / Disk /
    LaunchSecurity 等）定义在 schema.go，不在 types.go。只扫 types.go 会漏掉
    整整一类读者最常写的字段，而 m3 讲存储时恰恰要用它们。
    """
    out = []
    for rel in API_FIELD_FILES:
        path = os.path.join(root, rel)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="ignore") as f:
            lines = f.read().split("\n")

        owner = None
        for i, line in enumerate(lines, 1):
            m = re.match(r"^type (\w+) struct \{", line)
            if m:
                owner = m.group(1)
                continue
            if owner and line.startswith("}"):
                owner = None
                continue
            if not owner:
                continue
            m2 = re.match(r'^\s*([A-Z]\w*)\s+([^\s`]+)\s+`([^`]*)`', line)
            if not m2:
                continue
            fname, ftype, tag = m2.groups()
            jm = re.search(r'json:"([^",]+)', tag)
            if not jm:
                continue
            out.append({
                "source": "field",
                "owner": owner,
                "field": fname,
                "type": ftype,
                "json": jm.group(1),
                "line": i,
                "file": rel,
                "pointer": ftype.startswith("*"),
                "optional": "omitempty" in tag,
            })
    return out


# 筛选：影响大 / 常调 / 易误解
#
# 注意 threads 不能放进 BIG_IMPACT：virt-controller 有 13 个 *-controller-threads
# 参数，如果按「名字含 threads 就算影响大」来判，它们会全部拿满分，把真正决定
# 资源分配的参数挤出前排。线程数属于「常调」——量大了才调，平时不动。
BIG_IMPACT = re.compile(
    r"qemu-timeout|grace-period|memory|overhead|disk-memory|virt-share-dir|"
    r"allow-emulation|hypervisor|hook-sidecars|nonroot|max-devices|"
    r"migration|pull-policy|pull-secret|launcher-image|subgid|namespace",
    re.I)
OFTEN_TUNED = re.compile(
    r"verbosity|debug|interval|timeout|period|log|thread|concurrent|burst|qps|resync",
    re.I)


def classify(params):
    """给每条参数打标签，并说明命中了哪条筛选标准。

    先剔除「名字里带了关键词但语义无关」的情况，再打标签。
    典型：migration-controller-threads 里的 migration 指的是控制器，
    不是迁移行为本身；它跟 bandwidth / timeout 完全是两回事。
    """
    # 这些后缀说明参数是「控制器并发度」，不参与资源分配决策
    THREADS_SUFFIX = re.compile(r"-threads$|-resync-period$")

    for p in params:
        tags, why = [], []
        name = p.get("name") or p.get("json") or ""
        is_threads = bool(THREADS_SUFFIX.search(name))

        if BIG_IMPACT.search(name) and not is_threads:
            tags.append("影响大")
            why.append("直接决定资源分配或主流程走向")
        if OFTEN_TUNED.search(name):
            tags.append("常调")
            why.append("运维排查时常改的开关")
        if p.get("pointer"):
            tags.append("易误解")
            why.append("指针类型，默认值不在此处设置")
        if p.get("type") == "Bool" and str(p.get("default", "")).lower() == "false":
            tags.append("易误解")
            why.append("布尔默认 false，开启需显式设置")
        p["tags"] = sorted(set(tags))
        p["reason"] = "；".join(dict.fromkeys(why))
    return params


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    root = args.repo

    if not os.path.isdir(os.path.join(root, "pkg")):
        print("!! 不是 kubevirt 仓库根目录", file=sys.stderr)
        sys.exit(1)

    flags = classify(scan_flags(root))
    crd_defaults = scan_crd_defaults(root)
    fields = scan_fields(root)

    out = {
        "commit": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=root,
            capture_output=True, text=True).stdout.strip()[:12],
        "flag_files": [rel for _, rel in FLAG_FILES],
        "criteria": {
            "影响大": "直接决定资源分配(CPU/内存/磁盘)或主流程走向的开关",
            "常调": "运维排查时高频改动的日志/超时/周期类参数",
            "易误解": "指针类型默认值不在 defaults.go；布尔默认 false 需显式开启",
        },
        "flags": flags,
        "crd_defaults": crd_defaults,
        "fields": fields,
    }

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    tagged = [f for f in flags if f["tags"]]
    by_comp = {}
    for f in flags:
        by_comp.setdefault(f["component"], 0)
        by_comp[f["component"]] += 1

    print("flag 总数:", len(flags), " 命中筛选:", len(tagged))
    print("按组件:", by_comp)
    print("已解析符号默认值:", sum(1 for f in flags if f["resolved"]))
    print("CRD 默认值赋值:", len(crd_defaults))
    print("CRD 字段:", len(fields))
    print("\n=== 命中筛选的 flag（前 14）===")
    for f in tagged[:14]:
        print("  %-14s %-32s 默认 %-20s [%s]" % (
            f["component"], f["name"], str(f["default"])[:20], ",".join(f["tags"])))
    print("->", args.out)


if __name__ == "__main__":
    main()