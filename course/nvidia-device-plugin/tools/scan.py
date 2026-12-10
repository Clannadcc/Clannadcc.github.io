#!/usr/bin/env python3
"""从 NVIDIA k8s-device-plugin 源码解析结构性事实，生成 JSON。
产物:
  data/flags.json    -- CLI flags(名称/默认值/env/usage/来源行号), 三个二进制
  data/structs.json  -- api/config/v1 与关键 internal 结构体字段表(带行号)
  data/consts.json   -- 常量表(策略枚举/路径/默认值)
  data/baseline.json -- 仓库基线(commit/版本/规模)
所有字段直接从源码正则解析, 不手抄。
"""
import json
import re
import subprocess
from pathlib import Path

REPO = Path.home() / "git" / "k8s-device-plugin"
OUT = Path(__file__).resolve().parent.parent / "data"
OUT.mkdir(parents=True, exist_ok=True)


def read(p):
    return (REPO / p).read_text()


def git(*args):
    return subprocess.check_output(["git", "-C", str(REPO), *args], text=True).strip()


# ---------- 1. CLI flags ----------
# 匹配 &cli.XxxFlag{ ... } 块; 用非贪婪跨行
FLAG_RE = re.compile(
    r"&cli\.(\w+Flag)\{(.*?)\n\t*\}", re.S)
NAME_RE = re.compile(r'Name:\s*"([^"]+)"')
VALUE_RE = re.compile(r"Value:\s*(.+?),\s*\n")
ENV_RE = re.compile(r'EnvVars:\s*\[\]string\{([^}]*)\}')
USAGE_RE = re.compile(r'Usage:\s*"((?:[^"\\]|\\.)*)"')
ALIAS_RE = re.compile(r'Aliases:\s*\[\]string\{([^}]*)\}')


def resolve_value_expr(expr, src):
    """把 Value 表达式解析成字面量; spec.XXX 常量去 consts 查"""
    expr = expr.strip()
    if expr.startswith('"') and expr.endswith('"'):
        return expr[1:-1]
    if expr in ("true", "false"):
        return expr == "true"
    m = re.match(r"cli\.NewStringSlice\((.+)\)", expr)
    if m:
        inner = m.group(1).strip()
        sm = re.match(r"string\(spec\.(\w+)\)", inner)
        if sm:
            inner = "spec." + sm.group(1)
        return [resolve_value_expr(inner, src)]
    m = re.match(r"spec\.NewDurationValue\((.+)\)", expr)
    if m:
        return resolve_value_expr(m.group(1), src)
    m = re.match(r"spec\.(\w+)", expr)
    if m:
        return CONSTS.get(m.group(1), expr)
    m = re.match(r"pluginapi\.(\w+)", expr)
    if m:
        # kubelet socket 常量在 vendor 中
        for vf in ("constants.go", "api.pb.go"):
            try:
                v = read("vendor/k8s.io/kubelet/pkg/apis/deviceplugin/v1beta1/" + vf)
            except FileNotFoundError:
                continue
            mm = re.search(m.group(1) + r'\s*(?:string\s*)?=\s*"([^"]+)"', v)
            if mm:
                return mm.group(1)
            # 拼接表达式: KubeletSocket = DevicePluginPath + "kubelet.sock"
            mm = re.search(m.group(1) + r'\s*=\s*(\w+)\s*\+\s*"([^"]+)"', v)
            if mm:
                base = re.search(mm.group(1) + r'\s*=\s*"([^"]+)"', v)
                if base:
                    return base.group(1) + mm.group(2)
        return expr
    m = re.match(r"spec\.NewDurationValue\((.+)\)", expr)
    if m:
        return resolve_value_expr(m.group(1), src)
    m = re.match(r"(\d+)\s*\*\s*time\.Second", expr)
    if m:
        return m.group(1) + "s"
    if expr == "int(syscall.SIGHUP)":
        return "SIGHUP (1)"
    return expr


# 先收集所有包级常量(api/config/v1 + cmd)
CONSTS = {}
CONST_BLOCK_RE = re.compile(r"const\s*\((.*?)\n\)", re.S)
CONST_LINE_RE = re.compile(r'^\s*(\w+)\s*(?:[\w\.\[\]]+\s*)?=\s*("[^"]*"|[^\s/]+)', re.M)


def clean_const_val(val):
    val = val.strip().rstrip(",")
    if val.startswith('"') and val.endswith('"'):
        return val[1:-1]
    if val == "int(syscall.SIGHUP)":
        return "SIGHUP (1)"
    return val


def collect_consts(paths):
    out = {}
    for p in paths:
        src = read(p)
        for block in CONST_BLOCK_RE.findall(src):
            for m in CONST_LINE_RE.finditer(block):
                out[m.group(1)] = clean_const_val(m.group(2))
        # 单行 const
        for m in re.finditer(r'^const (\w+)\s*(?:[\w\.]+\s*)?=\s*"([^"]+)"', src, re.M):
            out[m.group(1)] = m.group(2)
    return out


CONSTS = collect_consts([
    "api/config/v1/consts.go",
    "api/config/v1/sharing.go",
    "cmd/config-manager/main.go",
])
# cdiapi.AnnotationPrefix 在 vendor
v = read("vendor/tags.cncf.io/container-device-interface/pkg/cdi/annotations.go")
m = re.search(r'AnnotationPrefix\s*=\s*"([^"]+)"', v)
if m:
    CONSTS["DefaultCDIAnnotationPrefix"] = m.group(1)


def parse_flags(path):
    src = read(path)
    flags = []
    for m in FLAG_RE.finditer(src):
        typ, body = m.group(1), m.group(2)
        nm = NAME_RE.search(body)
        if not nm:
            continue
        line = src[: m.start()].count("\n") + 1
        vm = VALUE_RE.search(body)
        em = ENV_RE.search(body)
        um = USAGE_RE.search(body)
        am = ALIAS_RE.search(body)
        flags.append({
            "name": nm.group(1),
            "type": typ.replace("Flag", "").lower(),
            "default": resolve_value_expr(vm.group(1), src) if vm else None,
            "env": re.findall(r'"([^"]+)"', em.group(1)) if em else [],
            "aliases": re.findall(r'"([^"]+)"', am.group(1)) if am else [],
            "usage": um.group(1).replace("\\n", " ").replace("\\t", " ").strip() if um else "",
            "ref": f"{path}:{line}",
        })
    return flags


flags_data = {
    "nvidia-device-plugin": parse_flags("cmd/nvidia-device-plugin/main.go"),
    "gpu-feature-discovery": parse_flags("cmd/gpu-feature-discovery/main.go"),
    "mps-control-daemon": parse_flags("cmd/mps-control-daemon/main.go"),
    "config-manager": parse_flags("cmd/config-manager/main.go"),
}
# config-manager 的 Value 是 Default* 常量, 解析
for binname in flags_data:
    for f in flags_data[binname]:
        d = f["default"]
        if isinstance(d, str):
            if d in CONSTS:
                f["default"] = CONSTS[d]
            elif d in ("true", "false"):
                f["default"] = d == "true"

(OUT / "flags.json").write_text(json.dumps(flags_data, ensure_ascii=False, indent=1))

# ---------- 2. 结构体字段表 ----------
STRUCT_RE = re.compile(r"^type (\w+) struct \{(.*?)^\}", re.S | re.M)
FIELD_RE = re.compile(
    r"^\t(\w+)\s+([\w\*\[\]\.]+)\s*(?:`([^`]*)`)?", re.M)


def parse_structs(paths):
    out = []
    for p in paths:
        src = read(p)
        for m in STRUCT_RE.finditer(src):
            name, body = m.group(1), m.group(2)
            line = src[: m.start()].count("\n") + 1
            fields = []
            for fm in FIELD_RE.finditer(body):
                tag = fm.group(3) or ""
                jm = re.search(r'json:"([^",]+)', tag)
                fline = src[: m.start() + fm.start()].count("\n") + 2
                fields.append({
                    "name": fm.group(1),
                    "type": fm.group(2),
                    "json": jm.group(1) if jm else "",
                    "line": fline,
                })
            if fields:
                out.append({"struct": name, "file": p, "line": line, "fields": fields})
    return out


structs = parse_structs([
    "api/config/v1/config.go",
    "api/config/v1/flags.go",
    "api/config/v1/sharing.go",
    "api/config/v1/replicas.go",
    "api/config/v1/resources.go",
    "api/config/v1/imex.go",
    "internal/rm/devices.go",
    "internal/rm/allocate.go",
    "internal/plugin/server.go",
    "internal/plugin/mps.go",
    "cmd/mps-control-daemon/mps/daemon.go",
])
(OUT / "structs.json").write_text(json.dumps(structs, ensure_ascii=False, indent=1))

# ---------- 3. 常量与关键行号映射 ----------
KEY_LINES = {}


def find_line(path, pattern):
    src = read(path)
    for i, ln in enumerate(src.split("\n"), 1):
        if re.search(pattern, ln):
            return f"{path}:{i}"
    return None


anchors = {
    "main入口": ("cmd/nvidia-device-plugin/main.go", r"^func main\(\)"),
    "start重启循环": ("cmd/nvidia-device-plugin/main.go", r"^func start\("),
    "startPlugins": ("cmd/nvidia-device-plugin/main.go", r"^func startPlugins\("),
    "validateFlags": ("cmd/nvidia-device-plugin/main.go", r"^func validateFlags\("),
    "loadConfig": ("cmd/nvidia-device-plugin/main.go", r"^func loadConfig\("),
    "GetPlugins": ("cmd/nvidia-device-plugin/plugin-manager.go", r"^func GetPlugins\("),
    "resolveStrategy": ("cmd/nvidia-device-plugin/plugin-manager.go", r"^func resolveStrategy\("),
    "plugin.New": ("internal/plugin/factory.go", r"^func New\("),
    "getResourceManagers": ("internal/plugin/factory.go", r"func \(o \*options\) getResourceManagers"),
    "plugin.Start": ("internal/plugin/server.go", r"func \(plugin \*nvidiaDevicePlugin\) Start\("),
    "plugin.Serve": ("internal/plugin/server.go", r"func \(plugin \*nvidiaDevicePlugin\) Serve\("),
    "plugin.Register": ("internal/plugin/server.go", r"func \(plugin \*nvidiaDevicePlugin\) Register\("),
    "ListAndWatch": ("internal/plugin/server.go", r"func \(plugin \*nvidiaDevicePlugin\) ListAndWatch\("),
    "Allocate": ("internal/plugin/server.go", r"func \(plugin \*nvidiaDevicePlugin\) Allocate\("),
    "getAllocateResponse": ("internal/plugin/server.go", r"func \(plugin \*nvidiaDevicePlugin\) getAllocateResponse\("),
    "GetPreferredAllocation_server": ("internal/plugin/server.go", r"func \(plugin \*nvidiaDevicePlugin\) GetPreferredAllocation\("),
    "apiDeviceSpecs": ("internal/plugin/server.go", r"func \(plugin \*nvidiaDevicePlugin\) apiDeviceSpecs\("),
    "NewConfig": ("api/config/v1/config.go", r"^func NewConfig\("),
    "DisableResourceNamingInConfig": ("api/config/v1/config.go", r"^func DisableResourceNamingInConfig\("),
    "SharingStrategy": ("api/config/v1/sharing.go", r"func \(s \*Sharing\) SharingStrategy\("),
    "NewNVMLResourceManagers": ("internal/rm/nvml_manager.go", r"^func NewNVMLResourceManagers\("),
    "getPreferredAllocation_rm": ("internal/rm/nvml_manager.go", r"func \(r \*nvmlResourceManager\) getPreferredAllocation\("),
    "alignedAlloc": ("internal/rm/nvml_manager.go", r"func \(r \*nvmlResourceManager\) alignedAlloc\("),
    "greedyAlloc": ("internal/rm/allocate.go", r"func \(r \*resourceManager\) greedyAlloc\("),
    "allocationComparators": ("internal/rm/allocate.go", r"^var allocationComparators"),
    "NewDeviceMap": ("internal/rm/device_map.go", r"^func NewDeviceMap\("),
    "buildGPUDeviceMap": ("internal/rm/device_map.go", r"func \(b \*deviceMapBuilder\) buildGPUDeviceMap"),
    "buildMigDeviceMap": ("internal/rm/device_map.go", r"func \(b \*deviceMapBuilder\) buildMigDeviceMap"),
    "updateDeviceMapWithReplicas": ("internal/rm/device_map.go", r"^func updateDeviceMapWithReplicas\("),
    "NewAnnotatedID": ("internal/rm/devices.go", r"^func NewAnnotatedID\("),
    "ValidateRequest": ("internal/rm/rm.go", r"func \(r \*resourceManager\) ValidateRequest\("),
    "AddDefaultResourcesToConfig": ("internal/rm/rm.go", r"^func AddDefaultResourcesToConfig\("),
    "checkHealth": ("internal/rm/health.go", r"func \(r \*nvmlResourceManager\) checkHealth\("),
    "getDisabledHealthCheckXids": ("internal/rm/health.go", r"^func getDisabledHealthCheckXids\("),
    "ignoredXids硬编码": ("internal/rm/health.go", r"ignoredXids := \[\]uint64\{"),
    "nvmlDevice.GetPaths": ("internal/rm/nvml_devices.go", r"func \(d nvmlDevice\) GetPaths\("),
    "nvmlMigDevice.GetPaths": ("internal/rm/nvml_devices.go", r"func \(d nvmlMigDevice\) GetPaths\("),
    "GetNumaNode": ("internal/rm/nvml_devices.go", r"func \(d nvmlDevice\) GetNumaNode\("),
    "cdi.New": ("internal/cdi/cdi.go", r"^func New\("),
    "cdiRoot常量": ("internal/cdi/cdi.go", r'cdiRoot = "'),
    "mps.Start": ("cmd/mps-control-daemon/mps/daemon.go", r"func \(d \*Daemon\) Start\("),
    "pinnedMemLimits": ("cmd/mps-control-daemon/mps/daemon.go", r"func \(m \*Daemon\) perDevicePinnedDeviceMemoryLimits"),
    "activeThreadPercentage": ("cmd/mps-control-daemon/mps/daemon.go", r"func \(m \*Daemon\) activeThreadPercentage"),
    "setComputeMode": ("cmd/mps-control-daemon/mps/daemon.go", r"func \(d \*Daemon\) setComputeMode\("),
    "updateResponseForMPS": ("internal/plugin/mps.go", r"func \(m \*mpsOptions\) updateReponse\("),
    "getMPSOptions": ("internal/plugin/mps.go", r"func \(o \*options\) getMPSOptions\("),
    "tryResolveLibrary": ("cmd/nvidia-device-plugin/root.go", r"func \(r root\) tryResolveLibrary\("),
    "GFD输出NodeFeature": ("internal/lm/output.go", r"func \(n \*nodeFeatureObject\) Output\("),
    "GFDToFile": ("internal/lm/output.go", r"^func ToFile\("),
    "watch.Files": ("internal/watch/watchers.go", r"^func Files\("),
    "watch.Signals": ("internal/watch/watchers.go", r"^func Signals\("),
}
for k, (p, pat) in anchors.items():
    KEY_LINES[k] = find_line(p, pat)

(OUT / "consts.json").write_text(json.dumps(
    {"consts": CONSTS, "anchors": KEY_LINES}, ensure_ascii=False, indent=1))

# ---------- 4. 基线 ----------
go_files = [p for p in REPO.rglob("*.go")
            if "vendor" not in p.parts and not p.name.endswith("_test.go")]
total_lines = sum(len(p.read_text().splitlines()) for p in go_files)
test_files = [p for p in REPO.rglob("*_test.go") if "vendor" not in p.parts]
baseline = {
    "repo": "https://github.com/NVIDIA/k8s-device-plugin",
    "commit": git("rev-parse", "HEAD"),
    "commit_short": git("rev-parse", "--short", "HEAD"),
    "commit_date": git("log", "-1", "--format=%ad", "--date=short"),
    "describe": git("describe", "--tags"),
    "go_files": len(go_files),
    "go_lines": total_lines,
    "test_files": len(test_files),
}
(OUT / "baseline.json").write_text(json.dumps(baseline, ensure_ascii=False, indent=1))

print("flags:", {k: len(v) for k, v in flags_data.items()})
print("structs:", len(structs))
print("anchors missing:", [k for k, v in KEY_LINES.items() if not v])
print("baseline:", baseline)