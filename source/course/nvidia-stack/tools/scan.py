#!/usr/bin/env python3
"""扫描三个仓库，产出 data/facts.json：
- NCCL：NCCL_PARAM 宏调用（env 名/默认值表达式/文件行号）、核心结构体字段表、关键符号
- 驱动：NV_DEFINE_REG_ENTRY(NVreg) / module_param(UVM) 默认值、核心符号
- gdrcopy：关键符号
所有行号来自真实文件，不手抄。"""
import json
import os
import re
import subprocess

HOME = os.path.expanduser("~")
NCCL = os.path.join(HOME, "git/nccl")
DRV = os.path.join(HOME, "git/open-gpu-kernel-modules")
GDR = os.path.join(HOME, "git/gdrcopy")
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "facts.json")


def head(repo):
    return subprocess.check_output(["git", "-C", repo, "log", "-1", "--format=%h %cs"], text=True).strip()


def walk(repo, sub, exts):
    for root, _, files in os.walk(os.path.join(repo, sub)):
        for f in sorted(files):
            if any(f.endswith(e) for e in exts):
                yield os.path.join(root, f)


def rel(repo, path):
    return os.path.relpath(path, repo)


def lines_of(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


# ---------------- NCCL ----------------
def scan_nccl_params():
    """NCCL_PARAM(Name, "ENV_SUFFIX", default) -> int64_t ncclParamName()（见 include/param.h:22）"""
    pat = re.compile(r'^\s*NCCL_PARAM\(\s*(\w+)\s*,\s*"([^"]+)"\s*,\s*(.+?)\)\s*;')
    out = []
    for p in walk(NCCL, "src", (".cc", ".h", ".cu")):
        for i, ln in enumerate(lines_of(p), 1):
            m = pat.match(ln)
            if m:
                out.append({
                    "fn": "ncclParam" + m.group(1),
                    "env": "NCCL_" + m.group(2),
                    "default": m.group(3).strip(),
                    "loc": f"{rel(NCCL, p)}:{i}",
                })
    return out


def scan_nccl_define_params():
    """DEFINE_NCCL_PARAM(name, type, KEY, default, flags, parser, desc) —— 新式带描述的参数。"""
    out = []
    for p in walk(NCCL, "src", (".cc", ".h")):
        text = open(p, encoding="utf-8", errors="replace").read()
        lines = text.splitlines()
        for m in re.finditer(r"DEFINE_NCCL_PARAM\(\s*(\w+)\s*,\s*([\w:]+)\s*,\s*(NCCL_\w+)\s*,\s*([^,]+),", text):
            line = text[: m.start()].count("\n") + 1
            # 提取末尾的描述字符串（同一宏调用内最后一个引号串）
            end = text.find(");", m.end())
            seg = text[m.end(): end if end > 0 else m.end() + 600]
            descs = re.findall(r'"((?:[^"\\]|\\.)*)"', seg)
            desc = descs[-1] if descs else ""
            out.append({"fn": m.group(1), "type": m.group(2), "env": m.group(3),
                        "default": m.group(4).strip(), "desc": desc,
                        "loc": f"{rel(NCCL, p)}:{line}"})
    return out


def scan_nccl_getenv():
    """字符串型参数走 ncclGetEnv("NCCL_X")，不是 NCCL_PARAM 宏。"""
    pat = re.compile(r'ncclGetEnv\("(NCCL_\w+)"\)')
    seen = {}
    for p in walk(NCCL, "src", (".cc", ".h", ".cu")):
        for i, ln in enumerate(lines_of(p), 1):
            for m in pat.finditer(ln):
                env = m.group(1)
                if env not in seen:
                    seen[env] = {"env": env, "loc": f"{rel(NCCL, p)}:{i}"}
    return list(seen.values())


def scan_c_struct(repo, path, name, limit=None):
    """从 struct <name> { 开始按大括号配对收集字段行（含行号）。"""
    lines = lines_of(os.path.join(repo, path))
    start = None
    for i, ln in enumerate(lines):
        if re.match(rf"^\s*(struct|typedef struct)\s+(alignas\(\d+\)\s+)?{name}\b", ln):
            # 大括号可能在本行或下一行
            if "{" in ln:
                start = i
                break
            if i + 1 < len(lines) and "{" in lines[i + 1]:
                start = i
                break
    if start is None:
        raise KeyError(f"struct {name} not found in {path}")
    depth = 0
    fields = []
    begun = False
    for i in range(start, min(start + 400, len(lines))):
        ln = lines[i]
        depth += ln.count("{") - ln.count("}")
        if "{" in ln:
            begun = True
        if begun and depth >= 1:
            s = ln.strip()
            m = re.match(r"^((?:struct\s+|union\s+|const\s+)?[\w:<>\s\*&\[\]\(\),]+?)[\s\*]+(\w+)\s*(\[[^\]]*\])?\s*;\s*(//.*)?$", s)
            if m and not s.startswith(("//", "*", "#", "typedef", "}")) and not re.match(r"^(struct|union)\s+\w+\s*\{", s):
                typ = m.group(1).strip()
                if typ and not typ.startswith(("return", "if", "for")):
                    fields.append({"name": m.group(2) + (m.group(3) or ""), "type": typ, "line": i + 1,
                                   "comment": (m.group(4) or "").lstrip("/ ").strip()})
        if begun and depth <= 0:
            break
    if limit:
        fields = fields[:limit]
    return {"type": name, "loc": f"{path}:{start + 1}", "fields": fields}


def find_symbol(repo, path, pattern):
    lines = lines_of(os.path.join(repo, path))
    rx = re.compile(pattern)
    for i, ln in enumerate(lines, 1):
        if rx.search(ln):
            return {"loc": f"{path}:{i}", "line": i, "text": ln.strip()[:160]}
    raise KeyError(f"{pattern} not found in {path}")


def scan_nccl_symbols():
    specs = {
        "ncclAllReduce": ("src/collectives.cc", r"^ncclResult_t ncclAllReduce\("),
        "ncclCommInitRank": ("src/init.cc", r"^ncclResult_t ncclCommInitRank\("),
        "runRing": ("src/device/all_reduce.h", r"__forceinline__ void runRing\("),
        "runTreeUpDown": ("src/device/all_reduce.h", r"__forceinline__ void runTreeUpDown\("),
        "runTreeSplit": ("src/device/all_reduce.h", r"__forceinline__ void runTreeSplit\("),
        "ncclProxyService": ("src/proxy.cc", r"^void\* ncclProxyService\("),
        "ncclProxyProgressCreate": ("src/proxy.cc", r"ncclResult_t ncclProxyProgressCreate\("),
        "NCCL_PARAM_macro": ("src/include/param.h", r"#define NCCL_PARAM\(name, env, deftVal\)"),
        "ncclLoadParam_macro_body": ("src/include/param.h", r"return ncclLoadParam\("),
        "ncclGetUniqueId": ("src/init.cc", r"^ncclResult_t ncclGetUniqueId\("),
        "ncclCommInitRankDev": ("src/init.cc", r"^static ncclResult_t ncclCommInitRankDev\("),
        "ncclCommInitRankFunc": ("src/init.cc", r"^static ncclResult_t ncclCommInitRankFunc\("),
        "initTransportsRank": ("src/init.cc", r"^static ncclResult_t initTransportsRank\("),
        "devCommSetup": ("src/init.cc", r"^static ncclResult_t devCommSetup\("),
        "allGather1": ("src/init.cc", r"bootstrapAllGather\(comm->bootstrap, comm->peerInfo"),
        "allGather3": ("src/init.cc", r"bootstrapAllGather\(comm->bootstrap, allGather3Data"),
        "launchModeEnv": ("src/init.cc", r'const char\* str = ncclGetEnv\("NCCL_LAUNCH_MODE"\)'),
        "DEFAULT_BUFFSIZE": ("src/init.cc", r"#define DEFAULT_BUFFSIZE"),
        "DEFAULT_P2P_CHUNK": ("src/init.cc", r"#define DEFAULT_P2P_NET_CHUNKSIZE"),
        "bootstrapCreateRoot": ("src/bootstrap.cc", r"^ncclResult_t bootstrapCreateRoot\("),
        "bootstrapRoot": ("src/bootstrap.cc", r"^static void\* bootstrapRoot\("),
        "bootstrapInit": ("src/bootstrap.cc", r"^ncclResult_t bootstrapInit\("),
        "bootstrapAllGather": ("src/bootstrap.cc", r"^ncclResult_t bootstrapAllGather\("),
        "bootstrapState": ("src/bootstrap.cc", r"^struct bootstrapState \{"),
        "ncclTopoGetSystem": ("src/graph/topo.cc", r"^ncclResult_t ncclTopoGetSystem\("),
        "ncclTopoGetSystemFromXml": ("src/graph/topo.cc", r"^ncclResult_t ncclTopoGetSystemFromXml\("),
        "topoPathTypeStr": ("src/graph/topo.cc", r"^const char\* topoPathTypeStr"),
        "ncclTopoFillGpu": ("src/graph/xml.cc", r"^ncclResult_t ncclTopoFillGpu\("),
        "nvlinkDetect": ("src/graph/xml.cc", r"// NVML NVLink detection"),
        "ncclTopoComputePaths": ("src/graph/paths.cc", r"^ncclResult_t ncclTopoComputePaths\("),
        "ncclTopoTrimSystem": ("src/graph/paths.cc", r"^ncclResult_t ncclTopoTrimSystem\("),
        "ncclGetLevel": ("src/graph/paths.cc", r"^ncclResult_t ncclGetLevel\("),
        "ncclTopoCheckP2p": ("src/graph/paths.cc", r"^ncclResult_t ncclTopoCheckP2p\("),
        "ncclTopoCheckGdr": ("src/graph/paths.cc", r"^ncclResult_t ncclTopoCheckGdr\("),
        "gdrReadPreAmpere": ("src/graph/paths.cc", r"// Disable GDR Reads pre-Ampere"),
        "ncclTopoCheckNet": ("src/graph/paths.cc", r"^ncclResult_t ncclTopoCheckNet\("),
        "pathTypes": ("src/include/graph.h", r"#define PATH_LOC 0"),
        "pathPXNd": ("src/include/graph.h", r"#define PATH_PXN 7"),
        "ncclTopoCompute": ("src/graph/search.cc", r"^ncclResult_t ncclTopoCompute\("),
        "ncclTopoSearchRec": ("src/graph/search.cc", r"^ncclResult_t ncclTopoSearchRec\("),
        "ncclTopoFollowPath": ("src/graph/search.cc", r"^static ncclResult_t ncclTopoFollowPath\("),
        "ncclTopoPreset": ("src/graph/connect.cc", r"^ncclResult_t ncclTopoPreset\("),
        "ncclTopoPostset": ("src/graph/connect.cc", r"^ncclResult_t ncclTopoPostset\("),
        "ncclTransports": ("src/transport.cc", r"^struct ncclTransport\* ncclTransports\[NTRANSPORTS\]"),
        "selectTransport": ("src/transport.cc", r"^static ncclResult_t selectTransport\("),
        "ncclTransportP2pSetup": ("src/transport.cc", r"^ncclResult_t ncclTransportP2pSetup\("),
        "p2pCanConnect": ("src/transport/p2p.cc", r"^ncclResult_t p2pCanConnect\("),
        "p2pSendSetup": ("src/transport/p2p.cc", r"^ncclResult_t p2pSendSetup\("),
        "shmCanConnect": ("src/transport/shm.cc", r"^static ncclResult_t shmCanConnect\("),
        "netUseGdr": ("src/transport/net.cc", r"NCCLCHECK\(ncclTopoCheckGdr\(comm->topo, myInfo->rank, netId, 1"),
        "sendProxyProgress": ("src/transport/net.cc", r"^static ncclResult_t sendProxyProgress\(struct ncclProxyState\* proxyState, struct ncclProxyArgs\* args\) \{"),
        "recvProxyProgress": ("src/transport/net.cc", r"^static ncclResult_t recvProxyProgress\(struct ncclProxyState\* proxyState, struct ncclProxyArgs\* args\) \{"),
        "netIsendCall": ("src/transport/net.cc", r"proxyState->ncclNet->isend\(resources->netSendComm"),
        "netIrecvCall": ("src/transport/net.cc", r"proxyState->ncclNet->irecv\(resources->netRecvComm"),
        "ncclIbIsend": ("src/transport/net_ib/p2p.cc", r"^ncclResult_t ncclIbIsend\("),
        "ncclIbIrecv": ("src/transport/net_ib/p2p.cc", r"^ncclResult_t ncclIbIrecv\("),
        "ncclIbMultiSend": ("src/transport/net_ib/p2p.cc", r"^ncclResult_t ncclIbMultiSend\("),
        "ncclIbPostFifo": ("src/transport/net_ib/p2p.cc", r"^ncclResult_t ncclIbPostFifo\("),
        "ncclIbConnect": ("src/transport/net_ib/connect.cc", r"^ncclResult_t ncclIbConnect\(void\* ctx"),
        "ncclIbAccept": ("src/transport/net_ib/connect.cc", r"^ncclResult_t ncclIbAccept\(void\* listenComm"),
        "ibGdrSupport": ("src/transport/net_ib/gdr.cc", r"^ncclResult_t ncclIbGdrSupport\(\)"),
        "ibPeerMemSupport": ("src/transport/net_ib/gdr.cc", r"^ncclResult_t ncclIbPeerMemSupport\(\)"),
        "ibDmaBufProbe": ("src/transport/net_ib/gdr.cc", r"// Test kernel DMA-BUF support with a dummy call"),
        "ibRegMrDmaBuf": ("src/transport/net_ib/reg.cc", r"^ncclResult_t ncclIbRegMrDmaBufInternal\("),
        "ibHcaEnv": ("src/transport/net_ib/init.cc", r'ncclGetEnv\("NCCL_IB_HCA"\)'),
        "ncclEnqueueCheck": ("src/enqueue/enqueue.cc", r"^ncclResult_t ncclEnqueueCheck\("),
        "taskAppend": ("src/enqueue/enqueue.cc", r"^static ncclResult_t taskAppend\("),
        "ncclPrepareTasks": ("src/enqueue/enqueue.cc", r"^ncclResult_t ncclPrepareTasks\("),
        "scheduleCollTasksToPlan": ("src/enqueue/enqueue.cc", r"^static ncclResult_t scheduleCollTasksToPlan\("),
        "ncclLaunchPrepare": ("src/enqueue/enqueue.cc", r"^ncclResult_t ncclLaunchPrepare\("),
        "ncclLaunchKernel": ("src/enqueue/enqueue.cc", r"^ncclResult_t ncclLaunchKernel\("),
        "cuLaunchKernelEx": ("src/enqueue/enqueue.cc", r"CUCHECKGOTO\(cuLaunchKernelEx\(&launchConfig"),
        "ncclGroupEnd": ("src/group.cc", r"^ncclResult_t ncclGroupEnd\(\)"),
        "ncclAsyncJobMain": ("src/group.cc", r"^void\* ncclAsyncJobMain\(void\* arg\)"),
        "ncclProxyProgress": ("src/proxy.cc", r"^void\* ncclProxyProgress\("),
        "ncclProxyCreate": ("src/proxy.cc", r"^ncclResult_t ncclProxyCreate\("),
        "ncclProxyGetPostedOps": ("src/proxy.cc", r"^static ncclResult_t ncclProxyGetPostedOps\("),
        "progressOps": ("src/proxy.cc", r"^static ncclResult_t progressOps\("),
        "ncclProxyPost": ("src/proxy.cc", r"^ncclResult_t ncclProxyPost\("),
        "ncclProxySaveOp": ("src/proxy.cc", r"^ncclResult_t ncclProxySaveOp\("),
        "proxyAppendComment": ("src/proxy.cc", r"Too frequent call of ncclProxyGetPostedOps"),
        "ncclProxyServiceUDS": ("src/proxy.cc", r"^void\* ncclProxyServiceUDS\(void\* _args\) \{"),
        "ncclKernelMain": ("src/device/common.h", r"__forceinline__ void ncclKernelMain\("),
        "runRingStep0": ("src/device/all_reduce.h", r"// step 0: push data to next GPU"),
        "ringReduceSend": ("src/device/all_reduce.h", r"prims.directRecvReduceDirectSend\(offset"),
        "ringReduceCopySend": ("src/device/all_reduce.h", r"prims.directRecvReduceCopyDirectSend\(offset"),
        "ringCopySend": ("src/device/all_reduce.h", r"prims.directRecvCopyDirectSend\(offset"),
        "ringFinalRecv": ("src/device/all_reduce.h", r"prims.directRecv\(offset, nelem\)"),
        "primsWaitPeer": ("src/device/prims_simple.h", r"__forceinline__ void waitPeer\("),
        "primsPostPeer": ("src/device/prims_simple.h", r"inline __device__ void postPeer\("),
        "primsGenericOp": ("src/device/prims_simple.h", r"__forceinline__ void genericOp\("),
        "llReadLL": ("src/device/prims_ll.h", r"__device__ uint64_t readLL\("),
        "llStoreLL": ("src/device/prims_ll.h", r"__device__ void storeLL\("),
        "llLine": ("src/include/nccl_device/impl/ll__types.h", r"^union ncclLLFifoLine \{"),
        "llLineComment": ("src/include/nccl_device/impl/ll__types.h", r"// Flags follow data so that a partial network receive"),
        "llCleanMask": ("src/include/nccl_device/impl/ll__types.h", r"#define NCCL_LL_CLEAN_MASK 0x7ffffff8"),
        "ll128LineSize": ("src/include/nccl_device/impl/ll128__types.h", r"#define NCCL_LL128_LINESIZE 128"),
        "ll128FlagThread": ("src/device/prims_ll128.h", r"const bool flagThread;"),
        "connFifo": ("src/include/collectives.h", r"^struct ncclConnFifo \{"),
        "protoGrainSize": ("src/include/device.h", r"constexpr int ncclProtoGrainSize\("),
        "ncclSteps": ("src/include/device.h", r"#define NCCL_STEPS 8"),
        "maxChannels": ("src/include/device.h", r"#define MAXCHANNELS 64"),
        "maxNthreads": ("src/include/device.h", r"#define NCCL_MAX_NTHREADS 640"),
        "simpleMaxNthreads": ("src/include/device.h", r"#define NCCL_SIMPLE_MAX_NTHREADS 512"),
        "threadThresholds": ("src/include/comm.h", r"#define NCCL_LL_THREAD_THRESHOLD 8"),
        "algoProtoDefs": ("src/include/plugin/nccl_tuner.h", r"#define NCCL_ALGO_TREE 0"),
        "tuningCompute": ("src/tuning/tuning.cc", r"^ncclResult_t ncclTuningCompute\("),
        "tuningSelectBest": ("src/tuning/tuning.cc", r"^static ncclResult_t ncclTuningSelectBestTuning\("),
        "tuningGetTime": ("src/tuning/tuning_general.cc", r"^float ncclTuningGetTime\("),
        "tuningSetThreads": ("src/tuning/tuning_general.cc", r"^ncclResult_t ncclTuningSetThreadThresholds\("),
        "costModelDefaults": ("src/tuning/cost_model.cc", r"static const ncclTunerConstants_t ncclTunerConstantsDefaults"),
        "algoProtoEnv": ("src/tuning/cost_model.cc", r'ncclGetEnv\("NCCL_PROTO"\)'),
        "symKernelsComment": ("src/include/sym_kernels.h", r"// ncclSymk\[Foo\]: Specialized symmetric kernels"),
        "gdrCudaCalloc": ("src/include/gdrwrap.h", r"static ncclResult_t ncclGdrCudaCalloc\("),
        "socketIfname": ("src/misc/socket.cc", r'ncclGetEnv\("NCCL_SOCKET_IFNAME"\)'),
        "devWorkColl": ("src/include/device.h", r"^struct alignas\(16\) ncclDevWorkColl \{"),
        "mnnvlCheck": ("src/mnnvl.cc", r"^ncclResult_t ncclMnnvlCheck\("),
        "rasCommInit": ("src/ras/ras.cc", r"^ncclResult_t ncclRasCommInit\("),
        "ginInit": ("src/plugin/gin.cc", r"^ncclResult_t ncclGinInit\("),
        "ginGdaki": ("src/include/gin.h", r"extern ncclGin_t ncclGinIbGdaki;"),
        "ll128MaxThreads": ("src/include/nccl_device/impl/ll128__types.h", r"#define NCCL_LL128_MAX_NTHREADS 640"),
        "ll128ElemsPerThread": ("src/include/nccl_device/impl/ll128__types.h", r"#define NCCL_LL128_ELEMS_PER_THREAD 120"),
        "nvlsComment": ("src/transport/nvls.cc", r"// Implementation of the NVLink SHARP \(NVLS\) transport"),
        "nvlsTransport": ("src/transport/nvls.cc", r'^struct ncclTransport nvlsTransport = \{"NVLS",'),
        "nvlsCanConnect": ("src/transport/nvls.cc", r"^ncclResult_t nvlsCanConnect\("),
        "cuMulticastCreate": ("src/transport/nvls.cc", r"if \(CUPFN\(cuMulticastCreate\) != NULL"),
        "multimemSt": ("src/device/op128.h", r'asm volatile\("multimem.st.global.b32'),
        "multimemLdReduce": ("src/device/reduce_kernel.h", r'asm volatile\("multimem.ld_reduce.relaxed.sys.global.add'),
        "ibPostSend": ("src/transport/net_ib/p2p.cc", r"NCCLCHECK\(wrap_ibv_post_send\(qp->qp, comm->wrs, &bad_wr\)\)"),
        "ibCreateQp": ("src/transport/net_ib/connect.cc", r"NCCLCHECK\(wrap_ibv_create_qp\(&qp->qp"),
        "ibRtrQp": ("src/transport/net_ib/connect.cc", r"NCCLCHECK\(wrap_ibv_modify_qp\(qp->qp, &qpAttr, attrMask\)\)"),
        "ibIflush": ("src/transport/net_ib/p2p.cc", r"^ncclResult_t ncclIbIflush\("),
        "ibFlushEnable": ("src/transport/net_ib/connect.cc", r"// Determine if Flush is enabled for this Comm"),
        "ibFlushRead": ("src/transport/net_ib/p2p.cc", r"wr.opcode = IBV_WR_RDMA_READ;"),
        "tuningGetChannels": ("src/tuning/tuning_general.cc", r"^ncclResult_t ncclTuningGetChannels\("),
        "channelHalving": ("src/tuning/tuning_general.cc", r"while \(input->nBytes < nc \* nt \* threadThreshold\) \{"),
        "nChannelsDouble": ("src/graph/connect.cc", r"nChannels = comm->nChannels = std::min\(MAXCHANNELS, nChannels \* 2\)"),
        "pxnDisableComment": ("src/graph/paths.cc", r'INFO\(NCCL_INIT, "PXN Disabled as plugin is v4"\)'),
        "pathNvbComment": ("src/include/graph.h", r"// Connection through NVLink using an intermediate GPU"),
        "ncclIbInit": ("src/transport/net_ib/init.cc", r"^ncclResult_t ncclIbInit\("),
        "ibGetDeviceList": ("src/transport/net_ib/init.cc", r"wrap_ibv_get_device_list\(&devices, &nIbDevs\)"),
        "ncclIbListen": ("src/transport/net_ib/connect.cc", r"^ncclResult_t ncclIbListen\("),
        "ncclNetInit": ("src/plugin/net.cc", r"^ncclResult_t ncclNetInit\(struct ncclComm\* comm\)"),
        "asyncLaunchInit": ("src/init.cc", r"ncclAsyncLaunch\(\(struct ncclAsyncJob\*\)job, ncclCommInitRankFunc"),
        "groupCudaStream": ("src/init.cc", r"#define NCCL_GROUP_CUDA_STREAM 0"),
        "collnetReload": ("src/init.cc", r'collnetEnableEnv = ncclGetEnv\("NCCL_COLLNET_ENABLE"\)'),
        "p2pDirectDisable": ("src/transport/p2p.cc", r'NCCL_PARAM\(P2pDirectDisable, "P2P_DIRECT_DISABLE", 0\)'),
    }
    return {k: find_symbol(NCCL, p, rx) for k, (p, rx) in specs.items()}


# ---------------- driver ----------------
def scan_nvreg():
    """nv-reg.h: NV_DEFINE_REG_ENTRY(__NV_X, default) -> static NvU32 NVreg_X = default + module_param"""
    path = "kernel-open/nvidia/nv-reg.h"
    lines = lines_of(os.path.join(DRV, path))
    out = []
    text = "\n".join(lines)
    pat = re.compile(r"^NV_DEFINE_REG_(?:STRING_)?ENTRY(?:_GLOBAL)?\(__NV_(\w+),\s*([^;]+?)\);", re.M)
    for m in pat.finditer(text):
        i = text[: m.start()].count("\n") + 1
        out.append({"name": "NVreg_" + m.group(1).title().replace("_", ""),
                    "raw": "NVreg_" + m.group(1), "default": " ".join(m.group(2).split()),
                    "loc": f"{path}:{i}"})
    # 修正名字：宏 __NV_REG_VAR(regkey)=NVreg_##regkey，regkey 即 __NV_X 展开后的驼峰名
    # 真实变量名是 NVreg_<驼峰>，从 #define __NV_<X> <Name> 反查
    names = {}
    for ln in lines:
        m = re.match(r"^#define __NV_(\w+)\s+(\w+)\s*$", ln)
        if m:
            names[m.group(1)] = m.group(2)
    for o in out:
        key = o["raw"].removeprefix("NVreg_")
        o["name"] = "NVreg_" + names.get(key, key)
        del o["raw"]
    return out


def scan_uvm_module_params():
    out = []
    pat = re.compile(r"^module_param\((\w+),\s*(\w+),")
    init = re.compile(r"^(?:static\s+)?(?:unsigned\s+\w+|bool|uint|int|u64|NvU32|NvU64|unsigned)\s+(\w+)\s*=\s*([^;]+);")
    for p in walk(DRV, "kernel-open/nvidia-uvm", (".c",)):
        lines = lines_of(p)
        defs = {}
        for i, ln in enumerate(lines, 1):
            m = init.match(ln.strip())
            if m:
                defs[m.group(1)] = (m.group(2).strip(), i)
        for i, ln in enumerate(lines, 1):
            m = pat.match(ln.strip())
            if m and m.group(1) in defs:
                d, dl = defs[m.group(1)]
                out.append({"name": m.group(1), "type": m.group(2), "default": d,
                            "loc": f"{rel(DRV, p)}:{i}", "def_loc": f"{rel(DRV, p)}:{dl}"})
    return out


def scan_driver_symbols():
    specs = {
        "nvidia_ioctl": ("kernel-open/nvidia/nv.c", r"^nvidia_ioctl\($"),
        "nvidia_unlocked_ioctl_call": ("kernel-open/nvidia/nv.c", r"return nvidia_ioctl\(NV_FILE_INODE"),
        "rm_ioctl_call": ("kernel-open/nvidia/nv.c", r"rmStatus = rm_ioctl\(sp, nv"),
        "rm_ioctl": ("src/nvidia/arch/nvalloc/unix/src/osapi.c", r"^NV_STATUS NV_API_CALL rm_ioctl\("),
        "uvm_ioctl": ("kernel-open/nvidia-uvm/uvm.c", r"^static long uvm_ioctl"),
        "uvm_api_initialize": ("kernel-open/nvidia-uvm/uvm.c", r"^static NV_STATUS uvm_api_initialize"),
        "NV_DEFINE_REG_ENTRY_macro": ("kernel-open/nvidia/nv-reg.h", r"#define NV_DEFINE_REG_ENTRY\(regkey, default_value\)"),
        "NV_MODULE_PARAMETER_macro": ("kernel-open/common/inc/nv-linux.h", r"#define NV_MODULE_PARAMETER\(x\)"),
        "EnableGpuFirmware_doc": ("kernel-open/nvidia/nv-reg.h", r"Option: EnableGpuFirmware"),
        "peermem_reg": ("kernel-open/nvidia-peermem/nvidia-peermem.c", r"reg_handle = ib_register_peer_memory_client"),
        "nv_p2p_get_pages": ("kernel-open/nvidia/nv-p2p.c", r"^int nvidia_p2p_get_pages\("),
        "nvidia_init_module": ("kernel-open/nvidia/nv.c", r"^static int __init nvidia_init_module\(void\)"),
        "chrdev_nvidia": ("kernel-open/nvidia/nv.c", r'&nv_linux_devices_cdev, "nvidia", &nvidia_fops\)'),
        "chrdev_nvidiactl": ("kernel-open/nvidia/nv.c", r'&nv_linux_control_device_cdev, "nvidiactl", &nvidia_fops\)'),
        "request_threaded_irq": ("kernel-open/nvidia/nv.c", r"rc = request_threaded_irq\(nv->interrupt_line, nvidia_isr,"),
        "nvidia_isr": ("kernel-open/nvidia/nv.c", r"^nvidia_isr\($"),
        "nvidia_isr_bh": ("kernel-open/nvidia/nv.c", r"^nvidia_isr_kthread_bh\($"),
        "rm_isr_call": ("kernel-open/nvidia/nv.c", r"rm_handled = rm_isr\(nvl->sp\[NV_DEV_STACK_ISR\]"),
        "nv_validate_ioctl": ("kernel-open/nvidia/nv.c", r"^static NV_STATUS nv_validate_ioctl_data\("),
        "RmIoctl": ("src/nvidia/arch/nvalloc/unix/src/escape.c", r"^NV_STATUS RmIoctl\("),
        "esc_rm_alloc": ("src/nvidia/arch/nvalloc/unix/src/escape.c", r"case NV_ESC_RM_ALLOC:"),
        "esc_rm_control": ("src/nvidia/arch/nvalloc/unix/src/escape.c", r"case NV_ESC_RM_CONTROL:"),
        "nv_esc_defs": ("src/nvidia/arch/nvalloc/unix/include/nv_escape.h", r"#define NV_ESC_RM_ALLOC_MEMORY"),
        "Nv04AllocWithSecInfo": ("src/nvidia/src/kernel/rmapi/entry_points.c", r"^void Nv04AllocWithSecInfo\("),
        "Nv04ControlWithSecInfo": ("src/nvidia/src/kernel/rmapi/entry_points.c", r"^void Nv04ControlWithSecInfo\("),
        "serverAllocResource_call": ("src/nvidia/src/kernel/rmapi/alloc_free.c", r"status = serverAllocResource\(&g_resServ"),
        "serverAllocResource": ("src/nvidia/src/libraries/resserv/src/rs_server.c", r"^serverAllocResource$"),
        "rpcRmApiSetup": ("src/nvidia/src/kernel/rmapi/rpc_common.c", r"^static void rpcRmApiSetup\(OBJGPU \*pGpu\)"),
        "rpcGspAssign": ("src/nvidia/src/kernel/rmapi/rpc_common.c", r"pRmApi->Control         = rpcRmApiControl_GSP;"),
        "rpcRmApiControl_GSP": ("src/nvidia/src/kernel/vgpu/rpc.c", r"^NV_STATUS rpcRmApiControl_GSP$"),
        "rpcRmApiAlloc_GSP": ("src/nvidia/src/kernel/vgpu/rpc.c", r"^NV_STATUS rpcRmApiAlloc_GSP$"),
        "kgspSendRpc": ("src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c", r"^NV_STATUS kgspSendRpc_IMPL$"),
        "kgspSendRpc_comment": ("src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c", r"\* GSP client RM RPC send routine"),
        "kgspRpcSendMessage": ("src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c", r"^_kgspRpcSendMessage$"),
        "GspMsgQueueSendCommand": ("src/nvidia/src/kernel/gpu/gsp/message_queue_cpu.c", r"^NV_STATUS GspMsgQueueSendCommand\("),
        "msgqTxSubmit": ("src/nvidia/src/kernel/gpu/gsp/message_queue_cpu.c", r"nRet = msgqTxSubmitBuffers\(pMQI->hQueue"),
        "kgspInitRm": ("src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c", r"^kgspInitRm_IMPL$"),
        "kgspBootstrapCall": ("src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c", r"status = kgspBootstrap_HAL\(pGpu, pKernelGsp, KGSP_BOOT_MODE_NORMAL\)"),
        "gspRmEventComment": ("src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c", r"\* Receive an event notification from GSP-RM."),
        "gspRcComment": ("src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c", r'\* RC error handling \("Channel Teardown sequence"\) is executed in GSP-RM.'),
        "readme_gsp": ("README.md", r"Note that the kernel modules built here must be used with GSP"),
        "readme_layout": ("README.md", r"## Directory Structure Layout"),
        "firmware_default": ("kernel-open/common/inc/nv-firmware-registry.h", r"#define NV_REG_ENABLE_GPU_FIRMWARE_DEFAULT_VALUE"),
        "firmware_mode_default": ("kernel-open/common/inc/nv-firmware-registry.h", r"#define NV_REG_ENABLE_GPU_FIRMWARE_MODE_DEFAULT"),
        "firmware_policy_fallback": ("kernel-open/common/inc/nv-firmware-registry.h", r"#define NV_REG_ENABLE_GPU_FIRMWARE_POLICY_ALLOW_FALLBACK"),
        "NV_ENTER_RM_RUNTIME": ("src/nvidia/arch/nvalloc/unix/include/osapi.h", r"#define NV_ENTER_RM_RUNTIME\(sp,fp\)"),
        "nv_stack_size": ("src/nvidia/arch/nvalloc/unix/include/nv.h", r"#define NV_STACK_SIZE \(NV_RM_PAGE_SIZE \* 3\)"),
        "rm_runtime_asm": ("src/nvidia/arch/nvalloc/unix/include/osapi.h", r'movq %0,%%rbp" :: "r" \(\(sp\)->top\)'),
        "objCreateDynamic": ("src/nvidia/src/libraries/nvoc/src/runtime.c", r"^NV_STATUS __nvoc_objCreateDynamic\("),
        "OBJGPU": ("src/nvidia/generated/g_gpu_nvoc.h", r"^struct OBJGPU \{"),
        "uvm_va_block_bits": ("kernel-open/nvidia-uvm/uvm_va_block_types.h", r"#define UVM_VA_BLOCK_BITS               21"),
        "uvm_block_rationale": ("kernel-open/nvidia-uvm/uvm_va_block_types.h", r"// UVM_VA_BLOCK_BITS is 21, meaning the maximum block size is 2MB"),
        "uvm_isr_top_half": ("kernel-open/nvidia-uvm/uvm_gpu_isr.c", r"^static NV_STATUS uvm_isr_top_half\("),
        "uvm_isr_schedule": ("kernel-open/nvidia-uvm/uvm_gpu_isr.c", r"num_handlers_scheduled \+= schedule_replayable_faults_handler"),
        "uvm_isr_bottom_half": ("kernel-open/nvidia-uvm/uvm_gpu_isr.c", r"^static void replayable_faults_isr_bottom_half\(void \*args\)"),
        "uvm_service_faults": ("kernel-open/nvidia-uvm/uvm_gpu_replayable_faults.c", r"^void uvm_parent_gpu_service_replayable_faults\("),
        "uvm_fetch_faults": ("kernel-open/nvidia-uvm/uvm_gpu_replayable_faults.c", r"^static NV_STATUS fetch_fault_buffer_entries\("),
        "uvm_preprocess_faults": ("kernel-open/nvidia-uvm/uvm_gpu_replayable_faults.c", r"^static NV_STATUS preprocess_fault_batch\("),
        "uvm_service_fault_batch": ("kernel-open/nvidia-uvm/uvm_gpu_replayable_faults.c", r"^static NV_STATUS service_fault_batch\("),
        "uvm_block_service": ("kernel-open/nvidia-uvm/uvm_va_block.c", r"^NV_STATUS uvm_va_block_service_locked\("),
        "uvm_block_copy": ("kernel-open/nvidia-uvm/uvm_va_block.c", r"^static NV_STATUS block_copy_resident_pages_between\("),
        "uvm_push_begin": ("kernel-open/nvidia-uvm/uvm_va_block.c", r"status = uvm_push_begin_acquire\(gpu->channel_manager,"),
        "uvm_api_migrate": ("kernel-open/nvidia-uvm/uvm_migrate.c", r"^NV_STATUS uvm_api_migrate\("),
        "uvm_hmm_comment": ("kernel-open/nvidia-uvm/uvm_hmm.c", r"// Support for HMM"),
        "uvm_hmm_migrate_vma": ("kernel-open/nvidia-uvm/uvm_hmm.c", r"ret = migrate_vma_setup\(args\)"),
        "uvm_locking_comment": ("kernel-open/nvidia-uvm/uvm_lock.h", r"// --------------------------- UVM Locking Order"),
        "uvm_prefetch_threshold": ("kernel-open/nvidia-uvm/uvm_perf_prefetch.c", r"#define UVM_PREFETCH_THRESHOLD_DEFAULT 51"),
        "uvm_prefetch_comment": ("kernel-open/nvidia-uvm/uvm_perf_prefetch.c", r"// Percentage of children subregions that need to be resident"),
        "uvm_thrashing_default": ("kernel-open/nvidia-uvm/uvm_perf_thrashing.c", r"#define UVM_PERF_THRASHING_ENABLE_DEFAULT 1"),
        "uvm_oversubscription": ("kernel-open/nvidia-uvm/uvm_pmm_gpu.c", r"^static int uvm_global_oversubscription = 1;"),
        "uvm_fault_batch_default": ("kernel-open/nvidia-uvm/uvm_gpu_replayable_faults.c", r"#define UVM_PERF_FAULT_BATCH_COUNT_DEFAULT 256"),
        "uvm_initialize_ioctl": ("kernel-open/nvidia-uvm/uvm_linux_ioctl.h", r"#define UVM_INITIALIZE"),
        "uvm_migrate_ioctl": ("kernel-open/nvidia-uvm/uvm_ioctl.h", r"#define UVM_MIGRATE  "),
        "peermem_get_pages": ("kernel-open/nvidia-peermem/nvidia-peermem.c", r"^static int nv_mem_get_pages\(unsigned long addr,"),
        "peermem_dma_map": ("kernel-open/nvidia-peermem/nvidia-peermem.c", r"^static int nv_dma_map\(struct sg_table"),
        "peermem_client_init": ("kernel-open/nvidia-peermem/nvidia-peermem.c", r"^static int __init nv_mem_client_init\(void\)"),
        "peermem_gpu_page": ("kernel-open/nvidia-peermem/nvidia-peermem.c", r"#define GPU_PAGE_SHIFT   16"),
        "peermem_64k_check": ("kernel-open/nvidia-peermem/nvidia-peermem.c", r"if \(page_table->page_size != NVIDIA_P2P_PAGE_SIZE_64KB\)"),
        "p2p_page_table": ("kernel-open/nvidia-peermem/nv-p2p.h", r"^struct nvidia_p2p_page_table \{"),
        "p2p_api_doc": ("kernel-open/nvidia-peermem/nv-p2p.h", r"Address must be aligned to the 64KB boundary"),
        "p2p_api_pinned": ("kernel-open/nvidia-peermem/nv-p2p.h", r"This API only supports pinned, GPU-resident memory"),
        "p2p_force_pcie": ("kernel-open/nvidia/nv-p2p.c", r"NvBool force_pcie = !!\(flags & NVIDIA_P2P_FLAGS_FORCE_BAR1_MAPPING\)"),
        "p2p_persistent": ("kernel-open/nvidia/nv-p2p.c", r"status = rm_p2p_get_pages_persistent\(sp, virtual_address, length,"),
        "doorbell_comment": ("src/nvidia/src/kernel/gpu/fifo/kernel_fifo.c", r"@brief Ring channel doorbell to notify gpu of new work"),
        "kchannel_usermode": ("src/nvidia/src/kernel/gpu/fifo/kernel_channel.c", r"^kchannelCheckIsUserMode_IMPL$"),
        "uvm_init": ("kernel-open/nvidia-uvm/uvm.c", r"^static int uvm_init\(void\)"),
        "uvm_init_entry": ("kernel-open/nvidia-uvm/uvm.c", r"^static int __init uvm_init_entry\(void\)"),
        "uvm_va_space_create": ("kernel-open/nvidia-uvm/uvm_va_space.c", r"^NV_STATUS uvm_va_space_create\("),
        "uvm_chardev": ("kernel-open/nvidia-uvm/uvm.c", r"uvm_init_character_device\(&g_uvm_cdev, &uvm_fops\)"),
        "uvm_open_comment": ("kernel-open/nvidia-uvm/uvm.c", r"// Called when opening /dev/nvidia-uvm"),
        "uvm_route_initialize": ("kernel-open/nvidia-uvm/uvm.c", r"UVM_ROUTE_CMD_STACK_NO_INIT_CHECK\(UVM_INITIALIZE,"),
        "uvm_pageable_ioctl": ("kernel-open/nvidia-uvm/uvm_ioctl.h", r"#define UVM_PAGEABLE_MEM_ACCESS "),
        "gpfifo_default": ("kernel-open/nvidia-uvm/uvm_channel.h", r"#define UVM_CHANNEL_NUM_GPFIFO_ENTRIES_DEFAULT 1024"),
        "preserve_auto": ("kernel-open/nvidia/nv-reg.h", r"#define NV_REG_PRESERVE_VIDEO_MEMORY_ALLOCATIONS_AUTO        2"),
        "esc_rm_alloc_num": ("src/nvidia/arch/nvalloc/unix/include/nv_escape.h", r"#define NV_ESC_RM_ALLOC                             0x2B"),
        "esc_rm_control_num": ("src/nvidia/arch/nvalloc/unix/include/nv_escape.h", r"#define NV_ESC_RM_CONTROL                           0x2A"),
        "rm_ioctl_os_shortcut": ("src/nvidia/arch/nvalloc/unix/src/osapi.c", r"// Some ioctls are handled entirely inside the OS layer"),
        "peermem_persistent_param": ("kernel-open/nvidia-peermem/nvidia-peermem.c", r"module_param\(persistent_api_support"),
        "peermem_peerdirect_param": ("kernel-open/nvidia-peermem/nvidia-peermem.c", r"module_param\(peerdirect_support"),
    }
    out = {}
    for k, (p, rx) in specs.items():
        try:
            out[k] = find_symbol(DRV, p, rx)
        except (KeyError, FileNotFoundError) as e:
            out[k] = {"loc": None, "error": str(e)}
    return out


# ---------------- gdrcopy ----------------
def scan_gdr_symbols():
    specs = {
        "gdr_open": ("src/gdrapi.c", r"^gdr_t gdr_open\(void\)"),
        "gdr_pin_buffer": ("src/gdrapi.c", r"^int gdr_pin_buffer\("),
        "gdr_map": ("src/gdrapi.c", r"^int gdr_map\(gdr_t g,"),
        "gdr_copy_to_mapping": ("src/gdrapi.c", r"^int gdr_copy_to_mapping\(gdr_mh_t"),
        "gdr_sfence": ("src/gdrapi.c", r'static inline void mapping_store_fence\(void\) \{ asm volatile\("sfence"'),
        "gdrdrv_ioctl": ("src/gdrdrv/gdrdrv.c", r"^static int gdrdrv_ioctl\(struct inode"),
        "gdrdrv_mmap": ("src/gdrdrv/gdrdrv.c", r"^static int gdrdrv_mmap\(struct file"),
        "gdrdrv_pin": ("src/gdrdrv/gdrdrv.c", r"^static int __gdrdrv_pin_buffer\("),
        "gdrdrv_pin_call": ("src/gdrdrv/gdrdrv.c", r"ret = nvidia_p2p_get_pages\(mr->p2p_token, mr->va_space"),
        "gdrdrv_pin_callback_comment": ("src/gdrdrv/gdrdrv.c", r"// After nvidia_p2p_get_pages returns \(successfully\)"),
        "gdrdrv_wc": ("src/gdrdrv/gdrdrv.c", r"// override prot to create non-coherent WC mappings"),
        "gdrdrv_wc_decide": ("src/gdrdrv/gdrdrv.c", r"cpu_mapping_type = GDR_MR_WC;"),
        "gdrdrv_remap": ("src/gdrdrv/gdrdrv.c", r"if \(gdrdrv_io_remap_pfn_range\(vma, vaddr, pfn, size, vma->vm_page_prot\)\)"),
        "readme_intro": ("README.md", r"While GPUDirect RDMA is meant for direct access to GPU memory"),
        "readme_overhead": ("README.md", r"cudaMemcpy can incur in a 6-7us overhead"),
        "readme_bar1": ("README.md", r"consumes additional BAR1 space"),
        "readme_managed": ("README.md", r"it does not work with CUDA managed memory"),
    }
    out = {}
    for k, (p, rx) in specs.items():
        try:
            out[k] = find_symbol(GDR, p, rx)
        except (KeyError, FileNotFoundError) as e:
            out[k] = {"loc": None, "error": str(e)}
    return out


def count_loc(repo, sub, exts):
    files = list(walk(repo, sub, exts))
    n = sum(len(lines_of(p)) for p in files)
    return len(files), n


NCCL_STRUCTS = [
    ("src/include/comm.h", "ncclComm"),
    ("src/include/comm.h", "ncclChannel"),
    ("src/include/device.h", "ncclConnInfo"),
    ("src/include/proxy.h", "ncclProxyOp"),
    ("src/include/proxy.h", "ncclProxyArgs"),
    ("src/include/proxy.h", "ncclProxyOpsPool"),
    ("src/include/transport.h", "ncclPeerInfo"),
    ("src/include/transport.h", "ncclTransport"),
    ("src/include/device.h", "ncclDevWorkColl"),
]
DRV_STRUCTS = [
    ("kernel-open/nvidia-uvm/uvm_va_space.h", "uvm_va_space_struct"),
    ("kernel-open/nvidia-uvm/uvm_va_block.h", "uvm_va_block_struct"),
    ("kernel-open/nvidia-uvm/uvm_gpu.h", "uvm_gpu_struct"),
    ("src/nvidia/arch/nvalloc/unix/include/nv.h", "nvidia_stack_s"),
    ("src/nvidia/generated/g_rs_resource_nvoc.h", "RsResource"),
    ("kernel-open/nvidia-peermem/nv-p2p.h", "nvidia_p2p_page_table"),
]


def main():
    facts = {
        "meta": {
            "nccl": {"head": head(NCCL), "version": "2.32.7"},
            "driver": {"head": head(DRV), "version": "620.85.02"},
            "gdrcopy": {"head": head(GDR)},
        },
        "ncclParams": scan_nccl_params(),
        "ncclDefineParams": scan_nccl_define_params(),
        "ncclGetenv": scan_nccl_getenv(),
        "ncclSymbols": scan_nccl_symbols(),
        "nvreg": scan_nvreg(),
        "uvmParams": scan_uvm_module_params(),
        "driverSymbols": scan_driver_symbols(),
        "gdrSymbols": scan_gdr_symbols(),
        "ncclStructs": [scan_c_struct(NCCL, p, n) for p, n in NCCL_STRUCTS],
        "drvStructs": [scan_c_struct(DRV, p, n) for p, n in DRV_STRUCTS],
    }
    nf, nl = count_loc(NCCL, "src", (".cc", ".h", ".cu"))
    facts["meta"]["nccl"].update(files=nf, loc=nl)
    for name, sub in (("rm", "src/nvidia"), ("uvm", "kernel-open/nvidia-uvm"), ("os", "kernel-open/nvidia")):
        nf, nl = count_loc(DRV, sub, (".c", ".h"))
        facts["meta"]["driver"][name] = {"files": nf, "loc": nl}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(facts, f, ensure_ascii=False, indent=1)
    print(f"ncclParams={len(facts['ncclParams'])} nvreg={len(facts['nvreg'])} uvmParams={len(facts['uvmParams'])}")
    print("driverSymbols missing:", [k for k, v in facts["driverSymbols"].items() if not v.get("loc")])
    print("gdrSymbols missing:", [k for k, v in facts["gdrSymbols"].items() if not v.get("loc")])


if __name__ == "__main__":
    main()