#!/usr/bin/env python3
"""HAMi 课程 · 源码事实扫描器
从 ~/git/HAMi（含 libvgpu 子模块）解析结构性事实，产出 data/facts.json：
- 关键符号（函数/结构体/常量）的文件与行号
- cobra Flags 注册（名称/默认值表达式/行号）
- Helm values.yaml 关键默认值（带行号）
- annotation 常量表
- 关键结构体字段表（Go struct）
- C 侧宏与 getenv 环境读取点
所有行号由本脚本读取真实文件生成，禁止手抄。
"""
import json
import os
import re
import subprocess
import sys

REPO = os.path.expanduser("~/git/HAMi")
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "facts.json")


def rel(p):
    return os.path.relpath(p, REPO)


def read_lines(path):
    with open(os.path.join(REPO, path), encoding="utf-8") as f:
        return f.read().splitlines()


def find_symbol(path, pattern):
    """返回第一个匹配 regex 的行号(1-based)与该行文本"""
    rx = re.compile(pattern)
    for i, line in enumerate(read_lines(path), 1):
        if rx.search(line):
            return {"loc": f"{path}:{i}", "line": i, "text": line.strip()}
    return None


def scan_symbols(symbols):
    out = {}
    missing = []
    for name, (path, pattern) in symbols.items():
        hit = find_symbol(path, pattern)
        if hit:
            out[name] = hit
        else:
            missing.append(name)
    if missing:
        print("MISSING SYMBOLS:", missing, file=sys.stderr)
        sys.exit(1)
    return out


def scan_go_flags(path):
    """解析 rootCmd.Flags().XxxVar(&target, "name", default, "usage") 形式"""
    flags = []
    rx = re.compile(
        r'Flags\(\)\.(\w+Var)\(&?[\w.]+,\s*"([^"]+)",\s*(.+?),\s*"')
    for i, line in enumerate(read_lines(path), 1):
        m = rx.search(line)
        if m:
            kind, name, default = m.groups()
            flags.append({"n": name, "kind": kind, "d": default.strip(),
                          "loc": f"{path}:{i}", "line": i})
    return flags


def scan_values_keys(path, keys):
    """从 Helm values.yaml 抓取顶层缩进感知的 key: value（含行号）。
    同名 key 多处出现时全部记录，附上下文（最近的二级段落名）。"""
    lines = read_lines(path)
    out = []
    section = ""
    for i, line in enumerate(lines, 1):
        sm = re.match(r"^  (\w+):\s*$", line)
        if sm:
            section = sm.group(1)
        for key in keys:
            m = re.match(r"^(\s+)" + re.escape(key) + r":\s*(.*?)\s*$", line)
            if m and not line.lstrip().startswith("#"):
                out.append({"n": key, "d": m.group(2), "section": section,
                            "loc": f"{path}:{i}", "line": i})
    return out


def scan_annotations(path):
    """pkg/util/types.go 与 nvidia/device.go 中的 annotation 常量"""
    out = []
    rx = re.compile(r'^\s*(\w+)\s*(?:string)?\s*=\s*"((?:hami\.io|nvidia\.com|scheduling\.)[^"]+)"')
    for i, line in enumerate(read_lines(path), 1):
        m = rx.match(line)
        if m:
            out.append({"n": m.group(1), "v": m.group(2),
                        "loc": f"{path}:{i}", "line": i})
    return out


def scan_struct(path, type_name):
    """解析 Go struct 字段：名称/类型/行号（到匹配的右花括号为止）"""
    lines = read_lines(path)
    start = None
    rx = re.compile(r"^type\s+" + re.escape(type_name) + r"\s+struct\s*\{")
    for i, line in enumerate(lines, 1):
        if rx.match(line):
            start = i
            break
    if start is None:
        raise RuntimeError(f"struct {type_name} not found in {path}")
    fields = []
    depth = 1
    for j in range(start, len(lines)):
        line = lines[j]
        depth += line.count("{") - line.count("}")
        if depth <= 0:
            break
        s = line.strip()
        if not s or s.startswith("//") or s.startswith("/*"):
            continue
        m = re.match(r"^(\w+)\s+(.+?)(?:\s+`.*`)?$", s)
        if m and m.group(1) not in ("struct",):
            ftype = re.sub(r"\s*`.*`$", "", m.group(2)).strip()
            fields.append({"name": m.group(1), "type": ftype, "line": j + 1})
        elif re.match(r"^\*?[\w]+(?:\.[\w]+)+$", s) or re.match(r"^\*[\w]+$", s):  # embedded field
            fields.append({"name": s, "type": "(embedded)", "line": j + 1})
    return {"type": type_name, "loc": f"{path}:{start}", "fields": fields}


def scan_c_getenv(paths):
    out = []
    for path in paths:
        for i, line in enumerate(read_lines(path), 1):
            for m in re.finditer(r'getenv\(\s*("?[\w]+"?)\s*\)', line):
                out.append({"env": m.group(1), "loc": f"{path}:{i}", "line": i})
    return out


def scan_c_defines(path, names):
    out = []
    for i, line in enumerate(read_lines(path), 1):
        for n in names:
            if re.match(r"^#define\s+" + re.escape(n) + r"\b", line):
                out.append({"n": n, "def": line.strip(),
                            "loc": f"{path}:{i}", "line": i})
    return out


def repo_stats():
    def count(root, exts, skip_test=True):
        n_files = n_lines = 0
        for dirpath, dirnames, filenames in os.walk(os.path.join(REPO, root)):
            dirnames[:] = [d for d in dirnames if d not in (".git",)]
            for fn in filenames:
                if not any(fn.endswith(e) for e in exts):
                    continue
                if skip_test and ("_test.go" in fn or fn.startswith("test_")):
                    continue
                p = os.path.join(dirpath, fn)
                n_files += 1
                with open(p, encoding="utf-8", errors="replace") as f:
                    n_lines += sum(1 for _ in f)
        return n_files, n_lines

    go_files, go_loc = count(".", [".go"])
    # libvgpu 单独统计
    c_files = c_loc = 0
    for sub in ("src", "include"):
        d = os.path.join(REPO, "libvgpu", sub)
        if not os.path.isdir(d):
            continue
        for dirpath, _, filenames in os.walk(d):
            for fn in filenames:
                if fn.endswith((".c", ".h", ".S")):
                    c_files += 1
                    with open(os.path.join(dirpath, fn), encoding="utf-8", errors="replace") as f:
                        c_loc += sum(1 for _ in f)
    head = subprocess.check_output(["git", "-C", REPO, "log", "-1", "--format=%H %ci"], text=True).strip()
    version = open(os.path.join(REPO, "VERSION")).read().strip()
    core_head = subprocess.check_output(
        ["git", "-C", os.path.join(REPO, "libvgpu"), "log", "-1", "--format=%H"], text=True).strip()
    vendors = sorted(d for d in os.listdir(os.path.join(REPO, "pkg", "device"))
                     if os.path.isdir(os.path.join(REPO, "pkg", "device", d))
                     and d not in ("common", "remotegpu"))
    return {"version": version, "head": head, "coreHead": core_head,
            "goFiles": go_files, "goLoc": go_loc,
            "cFiles": c_files, "cLoc": c_loc, "vendors": vendors}


SYMBOLS = {
    # 入口与进程
    "scheduler_main_start": ("cmd/scheduler/main.go", r"^func start\(ctx context.Context\) error"),
    "extenderRouter": ("cmd/scheduler/main.go", r"^func extenderRouter"),
    "clusterRouter": ("cmd/scheduler/main.go", r"^func clusterRouter"),
    "NewScheduler": ("pkg/scheduler/scheduler.go", r"^func NewScheduler"),
    "SchedulerStart": ("pkg/scheduler/scheduler.go", r"^func \(s \*Scheduler\) Start\(\)"),
    "RegisterFromNodeAnnotations": ("pkg/scheduler/scheduler.go", r"^func \(s \*Scheduler\) RegisterFromNodeAnnotations"),
    "register": ("pkg/scheduler/scheduler.go", r"^func \(s \*Scheduler\) register\(labelSelector"),
    "WatchAllocateTimeouts": ("pkg/scheduler/scheduler.go", r"^func \(s \*Scheduler\) WatchAllocateTimeouts"),
    # 主流程
    "webhookHandle": ("pkg/scheduler/webhook.go", r"^func \(h \*webhook\) Handle"),
    "handleUpdate": ("pkg/scheduler/webhook.go", r"^func \(h \*webhook\) handleUpdate"),
    "schedulerOwnedAnnotation": ("pkg/scheduler/webhook.go", r"^func schedulerOwnedAnnotation\(pod"),
    "canWriteNodes": ("pkg/scheduler/webhook.go", r"^func canWriteNodes"),
    "fitResourceQuota": ("pkg/scheduler/webhook.go", r"^func fitResourceQuota"),
    "injectSuperpodAffinity": ("pkg/scheduler/webhook.go", r"^func injectSuperpodAffinity"),
    "PredicateRoute": ("pkg/scheduler/routes/route.go", r"^func PredicateRoute"),
    "BindRoute": ("pkg/scheduler/routes/route.go", r"^func Bind\(s \*scheduler.Scheduler\)"),
    "maxRequestSize": ("pkg/scheduler/routes/route.go", r"^const maxRequestSize"),
    "Filter": ("pkg/scheduler/scheduler.go", r"^func \(s \*Scheduler\) Filter\(args"),
    "authoritativePod": ("pkg/scheduler/scheduler.go", r"^func \(s \*Scheduler\) authoritativePod"),
    "Bind": ("pkg/scheduler/scheduler.go", r"^func \(s \*Scheduler\) Bind\(args"),
    "verifyBindTarget": ("pkg/scheduler/scheduler.go", r"^func \(s \*Scheduler\) verifyBindTarget"),
    "acquireNodeLocks": ("pkg/scheduler/scheduler.go", r"^func \(s \*Scheduler\) acquireNodeLocks"),
    "calcScore": ("pkg/scheduler/score.go", r"^func \(s \*Scheduler\) calcScore\("),
    "calcScoreWithOptions": ("pkg/scheduler/score.go", r"^func \(s \*Scheduler\) calcScoreWithOptions"),
    "scoreNode": ("pkg/scheduler/score.go", r"^func \(s \*Scheduler\) scoreNode"),
    "fitInDevices": ("pkg/scheduler/score.go", r"^func fitInDevices"),
    "resolveNodeSchedulerPolicy": ("pkg/scheduler/score.go", r"^func resolveNodeSchedulerPolicy"),
    "applyTaintTolerationScore": ("pkg/scheduler/score.go", r"^func \(s \*Scheduler\) applyTaintTolerationScore"),
    "ComputeDefaultScore": ("pkg/scheduler/policy/node_policy.go", r"^func \(ns \*NodeScore\) ComputeDefaultScore"),
    "OverrideScore": ("pkg/scheduler/policy/node_policy.go", r"^func \(ns \*NodeScore\) OverrideScore"),
    "NodeScoreLess": ("pkg/scheduler/policy/node_policy.go", r"^func \(l NodeScoreList\) Less"),
    "ComputeScore": ("pkg/scheduler/policy/gpu_policy.go", r"^func \(ds \*DeviceListsScore\) ComputeScore"),
    "DeviceUsageLess": ("pkg/scheduler/policy/gpu_policy.go", r"^func \(l DeviceUsageList\) Less"),
    # 设备接口与 nvidia 后端
    "DevicesInterface": ("pkg/device/devices.go", r"^type Devices interface"),
    "InitNvidiaDevice": ("pkg/device/nvidia/device.go", r"^func InitNvidiaDevice"),
    "MutateAdmission": ("pkg/device/nvidia/device.go", r"^func \(dev \*NvidiaGPUDevices\) MutateAdmission"),
    "mutateContainerResource": ("pkg/device/nvidia/device.go", r"^func \(dev \*NvidiaGPUDevices\) mutateContainerResource"),
    "defaultExclusiveCoreIfNeeded": ("pkg/device/nvidia/device.go", r"^func \(dev \*NvidiaGPUDevices\) defaultExclusiveCoreIfNeeded"),
    "GenerateResourceRequests": ("pkg/device/nvidia/device.go", r"^func \(dev \*NvidiaGPUDevices\) GenerateResourceRequests"),
    "NvidiaFit": ("pkg/device/nvidia/device.go", r"^func \(nv \*NvidiaGPUDevices\) Fit\("),
    "nvidiaFitInner": ("pkg/device/nvidia/device.go", r"^func \(nv \*NvidiaGPUDevices\) fit\("),
    "PatchAnnotations": ("pkg/device/nvidia/device.go", r"^func \(dev \*NvidiaGPUDevices\) PatchAnnotations"),
    "GetNodeDevices": ("pkg/device/nvidia/device.go", r"^func \(dev \*NvidiaGPUDevices\) GetNodeDevices"),
    "NvidiaLockNode": ("pkg/device/nvidia/device.go", r"^func \(dev \*NvidiaGPUDevices\) LockNode"),
    "InitDevicesWithConfig": ("pkg/scheduler/config/config.go", r"^func InitDevicesWithConfig"),
    "InitDevices": ("pkg/scheduler/config/config.go", r"^func InitDevices\(\)"),
    # 编解码
    "EncodeNodeDevices": ("pkg/device/devices.go", r"^func EncodeNodeDevices"),
    "MarshalNodeDevices": ("pkg/device/devices.go", r"^func MarshalNodeDevices"),
    "UnMarshalNodeDevices": ("pkg/device/devices.go", r"^func UnMarshalNodeDevices"),
    "EncodePodDevices": ("pkg/device/devices.go", r"^func EncodePodDevices"),
    "DecodePodDevices": ("pkg/device/devices.go", r"^func DecodePodDevices"),
    "DecodeContainerDevices": ("pkg/device/devices.go", r"^func DecodeContainerDevices"),
    "SplitSymbolContainer": ("pkg/device/devices.go", r'OneContainerMultiDeviceSplitSymbol = ":"'),
    "SplitSymbolPod": ("pkg/device/devices.go", r'OnePodMultiContainerSplitSymbol = ";"'),
    # device-plugin
    "Allocate": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/server.go", r"^func \(plugin \*NvidiaDevicePlugin\) Allocate\("),
    "ListAndWatch": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/server.go", r"^func \(plugin \*NvidiaDevicePlugin\) ListAndWatch"),
    "Register": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/server.go", r"^func \(plugin \*NvidiaDevicePlugin\) Register\("),
    "RegisterInAnnotation": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/register.go", r"^func \(plugin \*NvidiaDevicePlugin\) RegisterInAnnotation"),
    "deviceSplitCountDefault": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/register.go", r"deviceSplitCount := uint\(10\)"),
    "envMemLimit": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/server.go", r'limitKey := fmt.Sprintf\("CUDA_DEVICE_MEMORY_LIMIT_%v", i\)'),
    "envSmLimit": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/server.go", r'response.Envs\["CUDA_DEVICE_SM_LIMIT"\]'),
    "envSharedCache": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/server.go", r'response.Envs\["CUDA_DEVICE_MEMORY_SHARED_CACHE"\]'),
    "envOversub": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/server.go", r'response.Envs\["CUDA_OVERSUBSCRIBE"\] = "true"'),
    "mountLibvgpu": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/server.go", r'ContainerPath: fmt.Sprintf\("%s/vgpu/libvgpu.so", hostHookPath\)'),
    "mountPreload": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/server.go", r'ContainerPath: "/etc/ld.so.preload"'),
    "envDisableControl": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/server.go", r'response.Envs\["CUDA_DISABLE_CONTROL"\] = "true"'),
    "popNextContainerDevices": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/util.go", r"^func popNextContainerDevices"),
    "validateContainerAllocation": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/util.go", r"^func \(plugin \*NvidiaDevicePlugin\) validateContainerAllocation"),
    "patchErasedAnnotation": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/util.go", r"^func patchErasedAnnotation"),
    "PodAllocationTrySuccess": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/util.go", r"^func PodAllocationTrySuccess"),
    "updatePodAnnotationsAndReleaseLock": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/util.go", r"^func updatePodAnnotationsAndReleaseLock"),
    # pending pod 与节点锁
    "GetPendingPod": ("pkg/util/util.go", r"^func GetPendingPod"),
    "checkPendingPod": ("pkg/util/util.go", r"^func checkPendingPod"),
    "GetAllocatePodByNode": ("pkg/util/util.go", r"^func GetAllocatePodByNode"),
    "NodeLockKey": ("pkg/util/nodelock/nodelock.go", r'NodeLockKey = "hami.io/mutex.lock"'),
    "NodeLockTimeout": ("pkg/util/nodelock/nodelock.go", r"NodeLockTimeout time.Duration = time.Minute \* 5"),
    "setupNodeLockTimeout": ("pkg/util/nodelock/nodelock.go", r"^func setupNodeLockTimeout"),
    "LockNode": ("pkg/util/nodelock/nodelock.go", r"^func LockNode\(nodeName"),
    "setNodeLockLocked": ("pkg/util/nodelock/nodelock.go", r"^func setNodeLockLocked"),
    "ReleaseNodeLock": ("pkg/util/nodelock/nodelock.go", r"^func ReleaseNodeLock"),
    # 监控
    "monitorMetricsBind": ("cmd/vGPUmonitor/main.go", r'"metrics-bind-address", ":9394"'),
    "watchAndFeedback": ("cmd/vGPUmonitor/feedback.go", r"^func watchAndFeedback"),
    "CheckPriority": ("cmd/vGPUmonitor/feedback.go", r"^func CheckPriority"),
    "CheckBlocking": ("cmd/vGPUmonitor/feedback.go", r"^func CheckBlocking"),
    # C 侧 HAMi-core
    "initialize_dlsym": ("libvgpu/src/libvgpu.c", r"^static void initialize_dlsym"),
    "cuMemAlloc_v2": ("libvgpu/src/cuda/memory.c", r"^CUresult cuMemAlloc_v2\("),
    "cuLaunchKernel": ("libvgpu/src/cuda/memory.c", r"^CUresult cuLaunchKernel \( CUfunction"),
    "check_oom": ("libvgpu/src/cuda/memory.c", r"^int check_oom\(\)"),
    "oom_check": ("libvgpu/src/allocator/allocator.c", r"^int oom_check\(const int dev"),
    "reserve_device_memory": ("libvgpu/src/allocator/allocator.c", r"^int reserve_device_memory\(CUdevice dev"),
    "rate_limiter": ("libvgpu/src/multiprocess/multiprocess_utilization_watcher.c", r"^void rate_limiter\(int64_t grids"),
    "change_token": ("libvgpu/src/multiprocess/multiprocess_utilization_watcher.c", r"^static void change_token"),
    "delta": ("libvgpu/src/multiprocess/multiprocess_utilization_watcher.c", r"^static int64_t delta\("),
    "utilization_watcher": ("libvgpu/src/multiprocess/multiprocess_utilization_watcher.c", r"^void\* utilization_watcher\(\)"),
    "init_utilization_watcher": ("libvgpu/src/multiprocess/multiprocess_utilization_watcher.c", r"^void init_utilization_watcher\(\)"),
    "choose_watcher_interval": ("libvgpu/src/multiprocess/multiprocess_utilization_watcher.c", r"^static void choose_watcher_interval"),
    "g_cycle": ("libvgpu/src/multiprocess/multiprocess_utilization_watcher.h", r"static const struct timespec g_cycle"),
    "g_wait": ("libvgpu/src/multiprocess/multiprocess_utilization_watcher.h", r"static const struct timespec g_wait"),
    "g_idle_wait": ("libvgpu/src/multiprocess/multiprocess_utilization_watcher.h", r"static const struct timespec g_idle_wait"),
    "set_env_utilization_switch": ("libvgpu/src/multiprocess/multiprocess_memory_limit.c", r"^int set_env_utilization_switch"),
    "do_init_device_memory_limits": ("libvgpu/src/multiprocess/multiprocess_memory_limit.c", r"^void do_init_device_memory_limits"),
    "do_init_device_sm_limits": ("libvgpu/src/multiprocess/multiprocess_memory_limit.c", r"^void do_init_device_sm_limits"),
    "try_create_shrreg": ("libvgpu/src/multiprocess/multiprocess_memory_limit.c", r"^void try_create_shrreg"),
    "shrregCacheEnv": ("libvgpu/src/multiprocess/multiprocess_memory_limit.h", r'#define MULTIPROCESS_SHARED_REGION_CACHE_ENV'),
    "macroMemLimit": ("libvgpu/src/include/memory_limit.h", r'#define CUDA_DEVICE_MEMORY_LIMIT "'),
    "macroSmLimit": ("libvgpu/src/include/memory_limit.h", r'#define CUDA_DEVICE_SM_LIMIT "'),
    "macroEnsureRunning": ("libvgpu/src/include/memory_limit.h", r"#define ENSURE_RUNNING"),
    "vgpuInitPreload": ("docker/vgpu-init.sh", r"printf '%s/libvgpu.so"),
    "cudaLibraryEntry": ("libvgpu/src/cuda/hook.c", r"^cuda_entry_t cuda_library_entry\[\]"),
    "kernel_charged": ("libvgpu/src/cuda/memory.c", r"^static int kernel_charged"),
    "pre_launch_kernel": ("libvgpu/src/multiprocess/multiprocess_memory_limit.c", r"^void pre_launch_kernel"),
    "hostHookPathInit": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/server.go", r'hostHookPath, _ = os.LookupEnv\("HOOK_PATH"\)'),
    "sharedCacheName": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/limits.go", r'sharedCacheName = "usage.cache"'),
    "ConfigFilePath": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/server.go", r'ConfigFilePath = "/config/config.json"'),
    "GetGPUSchedulerPolicyByPod": ("pkg/util/util.go", r"^func GetGPUSchedulerPolicyByPod"),
    "GetLibPath": ("pkg/device-plugin/nvidiadevice/nvinternal/plugin/util.go", r"^func GetLibPath"),
    "recordKernelInterval": ("libvgpu/src/multiprocess/multiprocess_memory_limit.c", r'getenv\("RECORD_KERNEL_INTERVAL"\)'),
    "taskPriorityEnv": ("libvgpu/src/multiprocess/multiprocess_memory_limit.c", r"getenv\(CUDA_TASK_PRIORITY_ENV\)"),
    "dlsymHookSection": ("libvgpu/src/cuda/hook.c", r"pfn = __dlsym_hook_section\(NULL, real_symbol\)"),
    # 构建
    "MakefileBuild": ("Makefile", r"^build: \$\(CMDS\)"),
    "MakefileTest": ("Makefile", r"^test:"),
    "MakefileDocker": ("Makefile", r"^docker:"),
    "validateCmd": ("cmd/scheduler/validate.go", r'Use:\s+"validate"'),
    # 常量
    "Weight": ("pkg/util/types.go", r"Weight int = 10"),
    "DefaultTopologyScoreWeight": ("pkg/scheduler/config/config.go", r"const DefaultTopologyScoreWeight float32 = 20"),
    "DefaultTimeout": ("pkg/util/client/options.go", r"DefaultTimeout int\s+= 0"),
}

STRUCTS = [
    ("pkg/scheduler/scheduler.go", "Scheduler"),
    ("pkg/device/devices.go", "DeviceUsage"),
    ("pkg/device/devices.go", "DeviceInfo"),
    ("pkg/device/devices.go", "ContainerDevice"),
    ("pkg/device/devices.go", "ContainerDeviceRequest"),
    ("pkg/device/pods.go", "PodInfo"),
    ("pkg/scheduler/nodes.go", "NodeUsage"),
    ("pkg/device/nvidia/device.go", "NvidiaConfig"),
]

VALUES_KEYS = [
    "schedulerName", "nodeSchedulerPolicy", "gpuSchedulerPolicy",
    "deviceSplitCount", "deviceMemoryScaling", "deviceCoreScaling",
    "defaultMemory", "defaultCores", "defaultGPUNum", "memoryFactor",
    "resourceCountName", "resourceMemoryName", "resourceCoreName",
    "resourceMemoryPercentageName", "resourcePriorityName",
    "gpuCorePolicy", "libCudaLogLevel", "limitDelivery", "overwriteEnv",
    "metricsBindAddress", "nodeAffinityScoreWeight", "taintTolerationScoreWeight",
    "enableNumaTopology", "adoptExistingMIGInstances", "runtimeClassName",
]


def main():
    facts = {
        "meta": repo_stats(),
        "symbols": scan_symbols(SYMBOLS),
        "schedulerFlags": scan_go_flags("cmd/scheduler/main.go"),
        "values": scan_values_keys("charts/hami/values.yaml", VALUES_KEYS),
        "annotations": scan_annotations("pkg/util/types.go")
        + scan_annotations("pkg/device/nvidia/device.go"),
        "structs": [scan_struct(p, t) for p, t in STRUCTS],
        "cGetenv": scan_c_getenv([
            "libvgpu/src/multiprocess/multiprocess_memory_limit.c",
            "libvgpu/src/libvgpu.c",
            "libvgpu/src/utils.c",
        ]),
        "cDefines": scan_c_defines("libvgpu/src/include/memory_limit.h",
                                   ["CUDA_DEVICE_MEMORY_LIMIT", "CUDA_DEVICE_SM_LIMIT", "ENSURE_RUNNING"]),
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(facts, f, ensure_ascii=False, indent=1)
    print(f"facts.json written: {len(facts['symbols'])} symbols, "
          f"{len(facts['schedulerFlags'])} flags, {len(facts['values'])} values, "
          f"{len(facts['annotations'])} annotations, {len(facts['structs'])} structs, "
          f"{len(facts['cGetenv'])} getenv, meta={facts['meta']['version']}")


if __name__ == "__main__":
    main()