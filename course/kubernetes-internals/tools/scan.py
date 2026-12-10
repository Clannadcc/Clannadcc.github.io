#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Kubernetes 源码事实扫描器。
所有进入网页的结构性事实（符号行号、flag 定义、默认值赋值）都由本脚本生成，
输出 data/facts.json，网页侧再由 build_data.py 转成 JS 数据文件。
禁止手写行号。
"""
import json
import os
import re
import subprocess
import sys

REPO = "/Users/cooldercoolder/git/kubernetes"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

# 需要建索引的符号：路径 -> 符号名列表（函数/方法/结构体/接口）
SYMBOLS = {
    "cmd/kube-apiserver/apiserver.go": ["main"],
    "cmd/kubelet/kubelet.go": ["main"],
    "cmd/kube-scheduler/scheduler.go": ["main"],
    "cmd/kube-controller-manager/controller-manager.go": ["main"],
    "cmd/kube-proxy/proxy.go": ["main"],
    "cmd/kubectl/kubectl.go": ["main"],
    "cmd/kubeadm/kubeadm.go": ["main"],
    "staging/src/k8s.io/apiserver/pkg/server/config.go": ["Config", "NewConfig", "Complete", "DefaultBuildHandlerChain", "installAPI"],
    "staging/src/k8s.io/apiserver/pkg/server/genericapiserver.go": ["GenericAPIServer", "PrepareRun", "Run"],
    "cmd/kube-apiserver/app/server.go": ["Run", "CreateServerChain"],
    "staging/src/k8s.io/apiserver/pkg/endpoints/handlers/create.go": ["CreateResource", "createHandler"],
    "staging/src/k8s.io/apiserver/pkg/endpoints/handlers/get.go": ["GetResource"],
    "staging/src/k8s.io/apiserver/pkg/endpoints/handlers/update.go": ["UpdateResource"],
    "staging/src/k8s.io/apiserver/pkg/endpoints/installer.go": ["APIInstaller", "Install", "registerResourceHandlers"],
    "staging/src/k8s.io/apiserver/pkg/storage/etcd3/store.go": ["store", "Create", "Get", "GuaranteedUpdate", "Delete", "Watch"],
    "staging/src/k8s.io/apiserver/pkg/storage/etcd3/watcher.go": ["watcher", "Watch", "run"],
    "vendor/go.etcd.io/etcd/client/v3/kubernetes/client.go": ["OptimisticPut", "OptimisticDelete"],
    "staging/src/k8s.io/apiserver/pkg/storage/cacher/cacher.go": ["Cacher", "NewCacherFromConfig", "Watch", "GetList", "dispatchEvents", "processEvent"],
    "staging/src/k8s.io/apiserver/pkg/storage/cacher/ready.go": ["ready"],
    "staging/src/k8s.io/apiserver/pkg/registry/generic/registry/store.go": ["Store", "Create", "Update", "Get", "Delete", "DeleteCollection"],
    "staging/src/k8s.io/apiserver/pkg/registry/rest/create.go": ["BeforeCreate"],
    "staging/src/k8s.io/apiserver/pkg/registry/generic/registry/dryrun.go": ["Create", "GuaranteedUpdate"],
    "pkg/apis/core/v1/helper/qos/qos.go": ["ComputePodQOS"],
    "pkg/apis/core/helper/qos/qos.go": ["ComputePodQOS"],
    "staging/src/k8s.io/apiserver/pkg/endpoints/filters/authorization.go": ["WithAuthorization"],
    "staging/src/k8s.io/apiserver/pkg/endpoints/filters/authentication.go": ["WithAuthentication"],
    "staging/src/k8s.io/apiserver/pkg/server/filters/maxinflight.go": ["WithMaxInFlightLimit"],
    "staging/src/k8s.io/apiserver/pkg/util/flowcontrol/apf_filter.go": ["New", "Handle"],
    "staging/src/k8s.io/apiserver/pkg/util/flowcontrol/apf_controller.go": ["configController"],
    "staging/src/k8s.io/apiserver/pkg/server/filters/priority-and-fairness.go": ["WithPriorityAndFairness"],
    "staging/src/k8s.io/apiserver/pkg/util/flowcontrol/fairqueuing/queueset/queueset.go": ["queueSet", "StartRequest", "dispatchAsMuchAsPossibleLocked"],
    "pkg/scheduler/scheduler.go": ["Scheduler", "Run", "New"],
    "pkg/scheduler/schedule_one.go": ["ScheduleOne", "scheduleOnePod", "schedulingCycle", "schedulingAlgorithm", "bindingCycle", "prioritizeNodes", "bind", "finishBinding"],
    "pkg/scheduler/algorithm.go": ["SchedulingAlgorithm", "SchedulePod", "findNodesThatFitPod", "findNodesThatPassFilters", "numFeasibleNodesToFind", "nodeFilterCoordinator"],
    "pkg/scheduler/framework/runtime/framework.go": ["frameworkImpl", "RunFilterPlugins", "RunScorePlugins", "RunPreFilterPlugins"],
    "pkg/scheduler/backend/queue/scheduling_queue.go": ["PriorityQueue", "Add", "Pop"],
    "pkg/scheduler/backend/cache/cache.go": ["cacheImpl", "AddPod", "AssumePod", "UpdateSnapshot"],
    "pkg/scheduler/framework/plugins/registry.go": ["NewInTreeRegistry"],
    "pkg/kubelet/kubelet.go": ["Kubelet", "NewMainKubelet", "Run", "SyncPod", "syncLoop", "syncLoopIteration", "HandlePodAdditions"],
    "pkg/kubelet/pleg/generic.go": ["GenericPLEG", "Relist", "Watch"],
    "pkg/kubelet/kuberuntime/kuberuntime_manager.go": ["kubeGenericRuntimeManager", "SyncPod", "computePodActions"],
    "pkg/kubelet/kuberuntime/kuberuntime_container.go": ["startContainer", "generateContainerConfig"],
    "pkg/kubelet/cm/container_manager_linux.go": ["containerManagerImpl", "Start"],
    "pkg/kubelet/eviction/eviction_manager.go": ["managerImpl", "synchronize"],
    "pkg/kubelet/status/status_manager.go": ["manager", "SetPodStatus", "syncBatch"],
    "pkg/kubelet/server/server.go": ["Server"],
    "pkg/proxy/iptables/proxier.go": ["Proxier", "Sync", "syncProxyRules"],
    "pkg/proxy/nftables/proxier.go": ["Proxier", "Sync", "syncProxyRules"],
    "pkg/controller/replicaset/replica_set.go": ["ReplicaSetController", "syncReplicaSet"],
    "pkg/controller/deployment/deployment_controller.go": ["DeploymentController", "syncDeployment"],
    "pkg/registry/core/pod/storage/storage.go": ["REST", "NewStorage"],
    "pkg/apis/core/validation/validation.go": ["ValidatePodCreate", "ValidatePodSpec"],
    "staging/src/k8s.io/apimachinery/pkg/watch/watch.go": ["Interface"],
    "staging/src/k8s.io/apimachinery/pkg/watch/filter.go": ["Filter"],
    "staging/src/k8s.io/client-go/tools/cache/reflector.go": ["Reflector", "Run", "ListAndWatch"],
    "staging/src/k8s.io/client-go/tools/cache/shared_informer.go": ["sharedIndexInformer", "AddEventHandler"],
    "staging/src/k8s.io/apimachinery/pkg/util/wait/backoff.go": ["Backoff", "ExponentialBackoff"],
    "staging/src/k8s.io/cri-api/pkg/apis/services.go": ["RuntimeService"],
}

# 参数手册候选：在这些文件里抓 pflag 注册
FLAG_FILES = [
    "staging/src/k8s.io/apiserver/pkg/server/options/server_run_options.go",
    "staging/src/k8s.io/apiserver/pkg/server/options/etcd.go",
    "staging/src/k8s.io/apiserver/pkg/server/options/serving.go",
    "staging/src/k8s.io/apiserver/pkg/server/options/authentication.go",
    "staging/src/k8s.io/apiserver/pkg/server/options/authorization.go",
    "staging/src/k8s.io/apiserver/pkg/server/options/feature.go",
    "staging/src/k8s.io/apiserver/pkg/server/options/admission.go",
    "cmd/kube-apiserver/app/options/options.go",
    "cmd/kubelet/app/options/options.go",
    "cmd/kube-scheduler/app/options/options.go",
    "cmd/kube-controller-manager/app/options/options.go",
    "cmd/kube-proxy/app/options.go",
    "pkg/kubelet/apis/config/v1beta1/defaults.go",
    "pkg/scheduler/apis/config/v1/defaults.go",
    "pkg/controller/apis/config/v1/defaults.go",
    "staging/src/k8s.io/apiserver/pkg/storage/storagebackend/factory/etcd3.go",
]

# 默认值赋值：在这些 SetDefaults_* 文件里抓 `obj.X = <literal>`
DEFAULTS_FILES = [
    "pkg/kubelet/apis/config/v1beta1/defaults.go",
    "pkg/scheduler/apis/config/v1/defaults.go",
    "pkg/controller/apis/config/v1/defaults.go",
    "pkg/proxy/apis/config/v1beta1/defaults.go",
    "pkg/kubelet/apis/config/defaults.go",
]

# 注释原话摘录（用于"注释说明"可信度）
QUOTES = [
    ("staging/src/k8s.io/apiserver/pkg/storage/cacher/cacher.go", r"// Cacher is responsible for serving WATCH"),
    ("staging/src/k8s.io/apiserver/pkg/storage/etcd3/store.go", r"// store implements k8s.io/apiserver/pkg/storage.Interface"),
    ("pkg/kubelet/kubelet.go", r"// syncPod is the transaction script"),
    ("pkg/scheduler/schedule_one.go", r"// ScheduleOne does the entire scheduling workflow"),
    ("pkg/kubelet/pleg/generic.go", r"// PLEG is an agent"),
    ("staging/src/k8s.io/apiserver/pkg/util/flowcontrol/apf_filter.go", r"// WithPriorityAndFairness"),
]

FLAG_RE = re.compile(
    r"fs\.(?P<kind>String|StringSlice|StringArray|StringToString|Int|Int32|Int64|Uint|Uint32|Bool|Duration|Float32|Float64)"
    r"(?P<var>Var)?\(\s*(?:&?(?P<target>[A-Za-z0-9_.\[\]]+)\s*,\s*)?\"(?P<name>[a-z0-9\-\.]+)\"\s*,\s*(?P<default>[^,]+),"
)
SYM_FUNC_RE = re.compile(r"^func\s+(?:\([^)]*\)\s*)?(?P<name>[A-Za-z0-9_]+)\s*\(")
SYM_TYPE_RE = re.compile(r"^type\s+(?P<name>[A-Za-z0-9_]+)\s+(?:struct|interface)\b")


def sh(cmd):
    return subprocess.run(cmd, shell=True, cwd=REPO, capture_output=True, text=True).stdout.strip()


def find_symbol(path, symbol):
    """返回 (kind, line, signature) 或 None"""
    full = os.path.join(REPO, path)
    if not os.path.exists(full):
        return None
    with open(full, encoding="utf-8", errors="replace") as f:
        for i, line in enumerate(f, 1):
            m = SYM_FUNC_RE.match(line)
            if m and m.group("name") == symbol:
                return ("func", i, line.rstrip())
            m = SYM_TYPE_RE.match(line)
            if m and m.group("name") == symbol:
                return ("type", i, line.rstrip())
    return None


def scan_symbols():
    out = []
    for path, names in SYMBOLS.items():
        for name in names:
            hit = find_symbol(path, name)
            if hit:
                out.append({"file": path, "symbol": name, "kind": hit[0], "line": hit[1], "sig": hit[2][:160]})
            else:
                out.append({"file": path, "symbol": name, "kind": "missing", "line": None, "sig": ""})
    return out


def scan_flags():
    seen = {}
    for path in FLAG_FILES:
        full = os.path.join(REPO, path)
        if not os.path.exists(full):
            continue
        with open(full, encoding="utf-8", errors="replace") as f:
            for i, line in enumerate(f, 1):
                m = FLAG_RE.search(line)
                if not m:
                    vm = re.search(r"fs\.Var\(\s*&?(?P<target>[A-Za-z0-9_.\[\]]+)\s*,\s*\"(?P<name>[a-z0-9\-\.]+)\"", line)
                    if vm and vm.group("name") not in seen:
                        seen[vm.group("name")] = {
                            "name": vm.group("name"), "kind": "Var",
                            "target": vm.group("target").strip(),
                            "defaultExpr": "（自定义类型，默认值见实现）",
                            "file": path, "line": i,
                        }
                    continue
                name = m.group("name")
                if name in seen:
                    continue
                seen[name] = {
                    "name": name,
                    "kind": m.group("kind"),
                    "target": (m.group("target") or "").strip(),
                    "defaultExpr": m.group("default").strip(),
                    "file": path,
                    "line": i,
                }
    return sorted(seen.values(), key=lambda x: x["name"])


ASSIGN_RE = re.compile(r"^\s+(?:obj|o|config|c)\.(?P<field>[A-Za-z0-9_]+)\s*(?:=|:=)\s*(?P<val>.+?)\s*$")


def scan_defaults():
    out = []
    for path in DEFAULTS_FILES:
        full = os.path.join(REPO, path)
        if not os.path.exists(full):
            continue
        fn = ""
        with open(full, encoding="utf-8", errors="replace") as f:
            for i, line in enumerate(f, 1):
                if line.startswith("func "):
                    fn = line.split("(")[0].replace("func ", "").strip()
                m = ASSIGN_RE.match(line)
                if not m:
                    continue
                val = m.group("val")
                if val.startswith("//") or "#" in val:
                    continue
                val = re.sub(r"\s*//.*$", "", val)
                out.append({"file": path, "line": i, "func": fn, "field": m.group("field"), "value": val.strip()})
    return out


GATE_SPEC_RE = re.compile(
    r"\{Version:\s*version\.MustParse\(\"(?P<ver>[0-9.]+)\"\),\s*Default:\s*(?P<def>true|false),\s*PreRelease:\s*featuregate\.(?P<stage>\w+)\}"
)


def scan_feature_gates():
    """解析 feature gate 默认表：Go 里对应"条件编译"的机制，运行时求值而非编译期剪裁。"""
    out = []
    for path in ["pkg/features/kube_features.go",
                 "staging/src/k8s.io/apiserver/pkg/features/kube_features.go"]:
        full = os.path.join(REPO, path)
        if not os.path.exists(full):
            continue
        with open(full, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        for i, line in enumerate(lines):
            if not re.match(r"^\t[A-Za-z0-9_]+:\s*\{$", line):
                continue
            name = line.strip().rstrip(": {").strip()
            for j in range(i + 1, min(i + 4, len(lines))):
                m = GATE_SPEC_RE.search(lines[j])
                if m:
                    out.append({
                        "name": name,
                        "file": path,
                        "line": j + 1,
                        "since": m.group("ver"),
                        "default": m.group("def") == "true",
                        "stage": m.group("stage"),
                    })
                    break
    return out



STRUCT_TARGETS = {
    "staging/src/k8s.io/apiserver/pkg/storage/etcd3/store.go": ["store"],
    "staging/src/k8s.io/apiserver/pkg/storage/cacher/cacher.go": ["Cacher"],
    "staging/src/k8s.io/apiserver/pkg/registry/generic/registry/store.go": ["Store"],
    "pkg/scheduler/framework/runtime/framework.go": ["frameworkImpl"],
    "pkg/scheduler/backend/queue/scheduling_queue.go": ["PriorityQueue"],
    "pkg/kubelet/kubelet.go": ["Kubelet"],
    "staging/src/k8s.io/apiserver/pkg/server/config.go": ["Config"],
}

FIELD_RE = re.compile(r"^\t(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s+(?P<type>[^\s`]+)")


def scan_structs():
    out = []
    for path, names in STRUCT_TARGETS.items():
        full = os.path.join(REPO, path)
        if not os.path.exists(full):
            continue
        lines = open(full, encoding="utf-8", errors="replace").readlines()
        for name in names:
            start = None
            for i, line in enumerate(lines):
                if re.match(r"^type\s+" + name + r"\s+struct\s*\{", line):
                    start = i
                    break
            if start is None:
                continue
            fields = []
            depth = 0
            for j in range(start, min(start + 400, len(lines))):
                line = lines[j]
                depth += line.count("{") - line.count("}")
                if j == start:
                    continue
                if depth <= 0:
                    break
                m = FIELD_RE.match(line)
                if not m:
                    continue
                nm = m.group("name")
                if nm in ("func", "return", "if", "for"):
                    continue
                fields.append({"name": nm, "type": m.group("type"), "line": j + 1})
                if len(fields) >= 40:
                    break
            out.append({"type": name, "file": path, "line": start + 1, "fields": fields})
    return out


def scan_handler_chain():
    """统计 DefaultBuildHandlerChain 的包裹次数、埋点次数、条件分支数。"""
    path = "staging/src/k8s.io/apiserver/pkg/server/config.go"
    lines = open(os.path.join(REPO, path), encoding="utf-8").read().split("\n")
    start = next(i for i, l in enumerate(lines) if l.startswith("func DefaultBuildHandlerChain"))
    end = next(i for i, l in enumerate(lines) if i > start and l == "}")
    body = lines[start:end]
    assigns = [(start + i + 1, l.strip()) for i, l in enumerate(body) if re.match(r"\s*handler = ", l)]
    latency = [a for a in assigns if "filterlatency." in a[1]]
    filters = [a for a in assigns if "filterlatency." not in a[1]]
    ifs = [start + i + 1 for i, l in enumerate(body)
           if re.match(r"\s*if .*\{", l) and "utilfeature" in l or re.match(r"\s*if c\.[A-Za-z]+ ", l)]
    cond = [start + i + 1 for i, l in enumerate(body) if re.match(r"\s*}\s*else\s*\{", l)]
    return {"assignments": len(assigns), "latency": len(latency), "filters": len(filters),
            "ifBlocks": len(ifs), "elseBlocks": len(cond),
            "first": assigns[0][0], "last": assigns[-1][0]}

def scan_quotes():
    out = []
    for path, pat in QUOTES:
        full = os.path.join(REPO, path)
        if not os.path.exists(full):
            continue
        with open(full, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        for i, line in enumerate(lines):
            if re.search(pat, line):
                # 抓连续注释块
                block = [line.rstrip()]
                j = i + 1
                while j < len(lines) and lines[j].lstrip().startswith("//") and len(block) < 6:
                    block.append(lines[j].rstrip())
                    j += 1
                out.append({"file": path, "line": i + 1, "text": "\n".join(block)[:400]})
                break
    return out


def dir_stats():
    stats = {}
    for top in sorted(os.listdir(REPO)):
        p = os.path.join(REPO, top)
        if not os.path.isdir(p) or top in (".git",):
            continue
        n = sh(f"find {top} -name '*.go' -not -path '*/vendor/*' | wc -l")
        loc = sh(f"find {top} -name '*.go' -not -path '*/vendor/*' -exec cat {{}} + 2>/dev/null | wc -l")
        stats[top] = {"goFiles": int(n or 0), "loc": int(loc or 0)}
    return stats


def main():
    os.makedirs(OUT, exist_ok=True)
    facts = {
        "repo": REPO,
        "head": sh("git log -1 --format='%H'"),
        "headDate": sh("git log -1 --format='%ad' --date=short"),
        "latestTag": sh("git describe --tags --abbrev=0"),
        "goVersion": open(os.path.join(REPO, ".go-version")).read().strip(),
        "goFiles": int(sh("find . -name '*.go' -not -path './vendor/*' | wc -l") or 0),
        "goLoc": int(sh("find . -name '*.go' -not -path './vendor/*' -exec cat {} + 2>/dev/null | wc -l") or 0),
        "stagingModules": sh("ls staging/src/k8s.io/").split("\n"),
        "cmdBinaries": sh("ls -d cmd/*/ | sed 's#cmd/##;s#/##'").split("\n"),
        "dirStats": dir_stats(),
        "symbols": scan_symbols(),
        "flags": scan_flags(),
        "defaults": scan_defaults(),
        "featureGates": scan_feature_gates(),
        "structs": scan_structs(),
        "handlerChain": scan_handler_chain(),
        "quotes": scan_quotes(),
    }
    dst = os.path.join(OUT, "facts.json")
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(facts, f, ensure_ascii=False, indent=1)
    miss = [s for s in facts["symbols"] if s["kind"] == "missing"]
    print(f"facts -> {dst}")
    print(f"symbols={len(facts['symbols'])} missing={len(miss)} flags={len(facts['flags'])} defaults={len(facts['defaults'])}")
    for m in miss:
        print("  MISSING:", m["file"], m["symbol"])


if __name__ == "__main__":
    main()
