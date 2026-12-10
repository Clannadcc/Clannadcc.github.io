#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""装配 data.js：人工讲解 + 脚本事实。
所有源码引用经 refs.py 校验，行号对不上直接构建失败。
运行：python3 tools/scan.py && python3 tools/build_data.py"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import refs
from refs import ref, line_ref, param, dparam, nvreg, uvmparam, FACTS

OUT = os.path.join(os.path.dirname(__file__), "..", "assets", "data.js")

# repo 前缀 -> 展示用短前缀
PREFIX = {"nccl": "nccl/", "drv": "drv/", "gdr": "gdrcopy/"}


def R(repo, symbol):
    return PREFIX[repo] + ref(repo, symbol)


def L(repo, path, line, expect):
    return PREFIX[repo] + line_ref(repo, path, line, expect)


def P(env, note, c, I, F, T=False):
    """策展参数卡：默认值从扫描结果取，不手抄。"""
    p = param(env)
    return {"n": env, "d": p["default"], "x": note, "c": c, "I": I, "F": F, "T": T,
            "loc": "nccl/" + p["loc"]}


def DP(env, note, c, I, F, T=False):
    p = dparam(env)
    return {"n": env, "d": p["default"], "x": note, "c": c, "I": I, "F": F, "T": T,
            "loc": "nccl/" + p["loc"]}


def LP(env, note, c, I, F, T=False):
    """ncclGetLevel 型距离参数（P2P_LEVEL/P2P_DISABLE/NET_GDR_LEVEL）。"""
    p = refs.lparam(env)
    return {"n": env, "d": p["default"], "x": note, "c": c, "I": I, "F": F, "T": T,
            "loc": "nccl/" + p["loc"]}


def NV(name, note, I, F, T=False, resolve=None):
    p = nvreg(name)
    d = resolve if resolve else p["default"]
    return {"n": name, "d": d, "x": note, "c": "nvidia.ko", "I": I, "F": F, "T": T,
            "loc": "drv/" + p["loc"]}


def UV(name, note, I, F, T=False, resolve=None):
    p = uvmparam(name)
    d = resolve if resolve else p["default"]
    return {"n": name, "d": d, "x": note, "c": "nvidia-uvm.ko", "I": I, "F": F, "T": T,
            "loc": "drv/" + p["loc"]}


# ============================================================
# 主流程 20 步：一次 8 卡 AllReduce 的三层接力
# ============================================================
steps = [
    dict(n=1, phase="引导", actor="rank0 进程", fast=True,
         title="ncclGetUniqueId：生成一张「集合通知单」",
         io="输入: 无 → 处理: 起 root 监听线程, 把 {magic, root地址} 塞进 128B 的 uniqueId → 输出: 可广播的 id",
         why="NCCL 没有中心服务器。rank0 起一个临时 TCP root（bootstrapRoot 线程），把自己的地址和随机 magic 写进 ncclUniqueId。应用负责把这个 id 传给所有进程（MPI/环境变量/文件都行）——NCCL 不管你怎么传。",
         loc=R("nccl", "ncclGetUniqueId") + " · " + R("nccl", "bootstrapCreateRoot"),
         fastNote="root 只是「婚介所」：帮所有 rank 互相认识，之后集合通信不再经过它。"),
    dict(n=2, phase="引导", actor="每个 rank", fast=True,
         title="ncclCommInitRank：进入异步初始化",
         io="输入: (nranks=8, id, myrank) → 处理: 建 ncclComm、挂异步 job → 输出: 立即返回的 comm 句柄",
         why="ncclCommInitRank → ncclCommInitRankDev 把重活交给 ncclCommInitRankFunc 异步 job（ncclAsyncLaunch），主线程不阻塞。默认非阻塞模式下初始化错误之后才通过 ncclCommGetAsyncError 报出来。",
         loc=R("nccl", "ncclCommInitRank") + " · " + R("nccl", "asyncLaunchInit")),
    dict(n=3, phase="引导", actor="bootstrap 线程", fast=True,
         title="bootstrapInit：TCP 环形握手",
         io="输入: root 地址 → 处理: 各 rank 连 root 拿邻居地址, 建 rank i→i+1 的 socket 环 → 输出: bootstrapState.ring",
         why="所有 rank 先连 root 上报自己的监听地址，root 把「你的下家是谁」发回来，形成 TCP 环。之后 bootstrapAllGather 就沿这个环转圈传数据（socketRingAllGather），root 退场。",
         loc=R("nccl", "bootstrapInit") + " · " + R("nccl", "bootstrapState")),
    dict(n=4, phase="拓扑", actor="每个 rank", fast=True,
         title="AllGather1：交换 peerInfo",
         io="输入: 本 rank 的 {busId, hostHash, gdrSupport…} → 处理: 环上转 8 圈 → 输出: 全员 peerInfo[8]",
         why="hostHash 判断是否同机，shmDev 判断容器是否共享 /dev/shm，busId 定位 PCIe 位置，gdrSupport 标记能否 GPUDirect RDMA。这些是后面所有选路决策的原料。",
         loc=R("nccl", "allGather1") + " · nccl/" + "src/include/transport.h:46"),
    dict(n=5, phase="拓扑", actor="每个 rank", fast=True,
         title="ncclTopoGetSystem：画出本机硬件地图",
         io="输入: /sys PCIe 树 + NVML NVLink 查询 → 处理: 生成 XML → 融合 8 rank 的 XML → 输出: ncclTopoSystem 图",
         why="每个 rank 只探测自己的 GPU（ncclTopoFillGpu 走 /sys/bus/pci + NVML 拿 NVLink 远端），再把各 rank 的 XML 融合成整机视图。NCCL_TOPO_FILE 可以直接喂一份 XML 跳过探测（虚拟机/容器里救急用）。",
         loc=R("nccl", "ncclTopoGetSystem") + " · " + R("nccl", "ncclTopoFillGpu")),
    dict(n=6, phase="拓扑", actor="每个 rank", fast=False,
         title="ComputePaths + Trim：算距离、砍无关枝",
         io="输入: 拓扑图 → 处理: 逐对算路径类型(LOC/NVL/PIX/PXB/PHB/SYS), 砍掉不影响本 comm 的节点 → 输出: paths 矩阵",
         why="路径类型就是「距离等级」：NVL=直连 NVLink，PXB=穿多个 PCIe switch 但不过 CPU，PHB=过 CPU root complex，SYS=跨 NUMA。等级越靠后带宽越低。先算一遍→剪枝→再算一遍，保证矩阵干净。",
         loc=R("nccl", "ncclTopoComputePaths") + " · " + R("nccl", "pathTypes")),
    dict(n=7, phase="拓扑", actor="每个 rank", fast=True,
         title="ncclTopoCompute：搜出 Ring 和 Tree",
         io="输入: 带宽度/距离的图 → 处理: 回溯搜索(ncclTopoSearchRec), 从最高带宽档往低档试 → 输出: ringGraph/treeGraph(含每链带宽)",
         why="搜索本质是「在图上找一条经过所有 GPU 的回路，使最窄链路尽量宽」。NVLink 全互联时随便绕都是 900GB/s；PCIe 机器就要精心排顺序避免踩 SYS。搜到的 graph 还决定复制几份 channel。",
         loc=R("nccl", "ncclTopoCompute") + " · " + R("nccl", "ncclTopoSearchRec")),
    dict(n=8, phase="建链", actor="每个 rank", fast=False,
         title="AllGather3 + Postset：拼出全局环",
         io="输入: 各 rank 的局部图 → 处理: 交换图信息, ncclTopoPostset 把每机的环段接成跨机大环 → 输出: 每 channel 的 prev/next",
         why="单机内环好排，跨机要约定「哪个 GPU 负责出网、对接远端哪个 GPU」。Postset 之后每个 rank 都知道自己在每个 channel 里的上家和下家——Ring 算法的拓扑就此冻结。",
         loc=R("nccl", "allGather3") + " · " + R("nccl", "ncclTopoPostset")),
    dict(n=9, phase="建链", actor="proxy 服务线程", fast=True,
         title="ncclProxyCreate：每 rank 拉起「经纪人」线程",
         io="输入: comm 配置 → 处理: 起 ncclProxyService + UDS 线程 → 输出: 可接收建链/进度请求的服务",
         why="GPU kernel 不能自己调 ibv_post_send。每个 rank 配一个 CPU proxy：Service 线程管建链（socket 监听），Progress 线程管数据搬运（稍后按需创建）。跨进程共享 proxy 时走 Unix Domain Socket 传 fd。",
         loc=R("nccl", "ncclProxyCreate") + " · " + R("nccl", "ncclProxyService")),
    dict(n=10, phase="建链", actor="transport 层", fast=True,
         title="selectTransport：P2P→SHM→NET 依次问「你行吗」",
         io="输入: 两个 rank 的 peerInfo+路径 → 处理: 按数组顺序调 canConnect → 输出: 选中的传输方式",
         why="ncclTransports[] = {p2p, shm, net, collNet}，顺序即优先级。同机 NVLink/PCIe 可达→P2P；同机但 P2P 不通（如跨 PCIe root）→SHM 走主机内存中转；跨机→NET。这就是「为什么我的机器没走 NVLink」的第一排查点。",
         loc=R("nccl", "ncclTransports") + " · " + R("nccl", "selectTransport")),
    dict(n=11, phase="建链", actor="驱动 nvidia.ko", fast=True,
         title="P2P 建链背后：cudaIpc/驱动 ioctl 进 RM",
         io="输入: 显存句柄 → 处理: libcuda→ioctl(/dev/nvidiactl, NV_ESC_RM_ALLOC/CONTROL)→RM→GSP RPC → 输出: 对端 GPU 可直接 load/store 的映射",
         why="NCCL 的 P2P 用 CUDA IPC/cuMem API，落到驱动就是 RM 对象分配与控制调用。GSP 模式下 CPU 侧 RM 只是「前台」，真正的资源管理 RPC 到 GPU 上的 GSP-RM 执行。UVM 缺页、BAR 映射同理都走这条 ioctl 干道。",
         loc=R("drv", "nvidia_ioctl") + " · " + R("drv", "esc_rm_alloc") + " · " + R("drv", "rpcGspAssign")),
    dict(n=12, phase="建链", actor="NET/IB", fast=True,
         title="跨机建链：IB QP 握手 + 显存注册",
         io="输入: 对端 QP 号/GID/rkey → 处理: socket 交换元数据, QP INIT→RTR→RTS, ibv_reg_mr(_dmabuf) 注册显存 → 输出: 可 RDMA 的连接",
         why="QP（Queue Pair）是 IB 的「插座」。ncclIbConnect/Accept 走带外 socket 交换 QP 信息后 modify_qp 三连跳。显存注册是关键：有 nvidia_peermem 或 dma-buf 时网卡直接 DMA 显存（GPUDirect RDMA），否则先拷到主机 bounce buffer。",
         loc=R("nccl", "ncclIbConnect") + " · " + R("nccl", "ibRtrQp") + " · " + R("nccl", "ibGdrSupport")),
    dict(n=13, phase="建链", actor="nvidia-peermem", fast=False,
         title="GPUDirect RDMA 的内核支点：nvidia_p2p_get_pages",
         io="输入: GPU 虚拟地址(64KB 对齐) → 处理: pin 显存页, 返回 BAR1 物理地址表 → 输出: ib_core 可 dma_map 的 sg_table",
         why="peermem 模块向 ib_core 注册 peer_memory_client。ibv_reg_mr 遇到显存地址时回调 nv_mem_get_pages→nvidia_p2p_get_pages 拿到 BAR1 总线地址，网卡从此绕开 CPU 内存直读显存。地址必须 64KB 对齐（GPU 页大小）。",
         loc=R("drv", "peermem_get_pages") + " · " + R("drv", "nv_p2p_get_pages") + " · " + R("drv", "p2p_api_doc")),
    dict(n=14, phase="下发", actor="用户线程", fast=True,
         title="ncclAllReduce：只是「记账」，不通信",
         io="输入: (sendbuff, recvbuff, count, …) → 处理: 组 ncclInfo→ncclEnqueueCheck→taskAppend 挂到 planner → 输出: 任务队列+1",
         why="最反直觉的一点：调 ncclAllReduce 时一个字节都没动。它把任务追加进 comm 的 planner，等 group 结束（隐式或显式 ncclGroupEnd）才统一调度。这也是为什么单独调一次 AllReduce 也隐含一对 GroupStart/End。",
         loc=R("nccl", "ncclAllReduce") + " · " + R("nccl", "ncclEnqueueCheck") + " · " + R("nccl", "taskAppend")),
    dict(n=15, phase="下发", actor="tuning 模块", fast=True,
         title="选算法×协议：成本模型打分",
         io="输入: 字节数/拓扑/延迟带宽表 → 处理: 每对(algo,proto)算 time=lat+nBytes/bw, 取最小 → 输出: 如 Ring+Simple, 16 channel, 512 线程",
         why="ncclTuningCompute 枚举 Ring/Tree/NVLS…×LL/LL128/Simple，用内置延迟带宽常数表打分。小消息延迟主导→Tree+LL；大消息带宽主导→Ring+Simple；NVSwitch SHARP 可用→NVLS。NCCL_ALGO/NCCL_PROTO 是硬开关，直接过滤候选。",
         loc=R("nccl", "tuningCompute") + " · " + R("nccl", "costModelDefaults") + " · " + R("nccl", "tuningGetTime")),
    dict(n=16, phase="下发", actor="enqueue", fast=True,
         title="ncclLaunchKernel：一个 kernel 管所有 channel",
         io="输入: kernelPlan(work批次+通道掩码) → 处理: cuLaunchKernelEx, grid=channel数, block=线程数 → 输出: GPU 上排队的通信 kernel",
         why="不是每 channel 一个 kernel，而是一个 kernel 的每个 block 对应一个 channel（channelMask 位图映射 blockIdx→channelId）。sm90+ 还会设置 CGA cluster 与 mem sync domain，减少通信 kernel 对计算 SM 的干扰。",
         loc=R("nccl", "ncclLaunchKernel") + " · " + R("nccl", "cuLaunchKernelEx") + " · " + R("nccl", "ncclKernelMain")),
    dict(n=17, phase="执行", actor="GPU kernel", fast=True,
         title="runRing：2(k-1) 步流水线（ReduceScatter+AllGather）",
         io="输入: 每 rank 的梯度块 → 处理: k-1 步边收边加边转发(reduce-scatter), 再 k-1 步纯转发(allgather) → 输出: 每 rank 都持有全量归约结果",
         why="8 卡=14 步：前 7 步每站「收上一站的部分和+本地数据→加→发给下一站」，第 7 步产生最终块；后 7 步把最终块绕环广播。每步只传 1/8 数据，链路利用率与卡数无关——这就是 Ring 带宽最优的原因。",
         loc=R("nccl", "runRing") + " · " + R("nccl", "ringReduceSend") + " · " + R("nccl", "ringFinalRecv")),
    dict(n=18, phase="执行", actor="GPU↔proxy", fast=True,
         title="跨机一步的暗线：connFifo 共享内存接力",
         io="输入: kernel 写好 FIFO slot → 处理: kernel 更新 tail→proxy 轮询看到→ibv_post_send→网卡 DMA 显存 → 输出: 远端 GPU 显存",
         why="Simple 协议下 GPU 与 CPU 靠 head/tail 计数器+FIFO 槽位同步：kernel 的 waitPeer 自旋等 tail，proxy 的 sendProxyProgress 看到新槽就 isend。NCCL_STEPS=8 个槽位形成流水线，GPU 计算与网络发送重叠。",
         loc=R("nccl", "primsWaitPeer") + " · " + R("nccl", "connFifo") + " · " + R("nccl", "sendProxyProgress") + " · " + R("nccl", "ibPostSend")),
    dict(n=19, phase="执行", actor="接收端", fast=True,
         title="收包与 GDR flush：确保数据真落地",
         io="输入: 网卡写入显存(BAR1) → 处理: irecv 完成→nvls/p2p 直写或 flush RDMA_READ → 输出: kernel 读到一致数据",
         why="PCIe 写是 posted 的：网卡 CQE 完成不代表数据已到 GPU 显存（可能还在 root complex 缓冲）。NCCL 在收端补一个 RDMA_READ（ncclIbIflush）把路径上的写「冲」到显存，这是 GPUDirect RDMA 正确性的关键补丁。",
         loc=R("nccl", "ibIflush") + " · " + R("nccl", "ibFlushRead") + " · " + R("nccl", "ibFlushEnable")),
    dict(n=20, phase="完成", actor="用户 stream", fast=True,
         title="完成：stream 序保证，无需 CPU 参与",
         io="输入: kernel 结束 → 处理: 同一 stream 上的后续计算 kernel 自然看到新梯度 → 输出: AllReduce 语义完成",
         why="通信 kernel 挂在用户 stream 上，CUDA stream 语义保证顺序。CPU 侧 proxy 只做异步收尾（回收 proxyArgs）。整条数据面：CPU 只在第 14-16 步出现，第 17-19 步全是 GPU+网卡自治。",
         loc=R("nccl", "ncclLaunchKernel") + " · " + R("nccl", "progressOps")),
]

# ============================================================
# 模块页
# ============================================================
modules = []


def M(id, tag, title, lead, analogy, definition, purpose, files, params, flow, why, pitfalls):
    modules.append(dict(id=id, tag=tag, title=title, lead=lead, analogy=analogy,
                        **{"def": definition}, purpose=purpose, files=files,
                        params=params, flow=flow, why=why, pitfalls=pitfalls))


M("m1", "ARCHITECTURE", "全景：一颗 GPU 的「三层政府」",
  "从 SM 里的 warp 到机房里的 IB 交换机，中间隔着两套完全不同的软件：内核驱动（管资源）和 NCCL（管协作）。这一页把三层的边界、进程线程模型一次画清。",
  "把一台 8 卡服务器想成一家公司：<b>硬件</b>是厂房和流水线（SM 干活、NVLink 是车间内部传送带、PCIe 是大门、IB 是跨城高速）；<b>驱动</b>是物业+保安（谁能用哪台机器、门禁怎么开、水电怎么接）；<b>NCCL</b>是生产调度部（八个车间怎么分工接力，货走哪条路）。应用层（PyTorch）只是下单的甲方——本课不讲甲方。",
  "NVIDIA 数据中心栈 = GPU 硬件（Hopper/Blackwell + NVLink/NVSwitch + HBM）→ 内核驱动（nvidia.ko 的 RM/GSP + nvidia-uvm.ko 统一内存 + nvidia-peermem.ko RDMA 支点）→ 用户态通信库 NCCL（拓扑探测、算法选择、GPU kernel + CPU proxy 双引擎）。",
  [dict(t="p", x="三层各自的「进程/线程模型」完全不同，这是理解全栈的钥匙："),
   dict(t="ul", x=[
     "<b>驱动层没有自己的进程</b>：它是内核代码，跑在「谁调用就在谁的上下文里」——用户进程 ioctl 进来就在该进程内核栈执行；GPU 中断进来就在中断/内核线程上下文执行。GSP 模式下还有一台「编外处理器」：GPU 板上的 RISC-V 核跑 GSP-RM 固件，CPU 侧驱动通过消息队列 RPC 请它办事。",
     "<b>NCCL 是纯用户态线程模型</b>：每个 rank（通常一进程一 GPU）里有——调用线程（跑 ncclAllReduce 的用户线程）、bootstrap 线程（TCP 环）、proxy Service 线程（建链服务）、proxy Progress 线程（网络搬运）、RAS 线程（可靠性观测，2.32 新增）。" + R("nccl", "ncclProxyCreate"),
     "<b>GPU 侧是 kernel 不是线程</b>：一次集合通信 = 一个 CUDA kernel，grid 的每个 block 管一个 channel，block 内 warp 分工做「收/归约/发」。" + R("nccl", "ncclKernelMain"),
   ]),
   dict(t="note", kind="src", x="驱动仓库的自我描述：kernel-open/ 是「kernel interface layer」（适配 Linux 内核版本），src/ 是「OS-agnostic code」（操作系统无关的 RM 核心）。README 原话：<i>“Most of NVIDIA's kernel modules are split into two components… An 'OS-agnostic' component… A 'kernel interface layer'”</i>。" + R("drv", "readme_layout"))],
  [dict(loc=R("drv", "readme_layout"), what="驱动仓库分层说明（README）"),
   dict(loc=R("drv", "nvidia_init_module"), what="nvidia.ko 模块入口"),
   dict(loc=R("drv", "uvm_init_entry"), what="nvidia-uvm.ko 模块入口"),
   dict(loc=R("drv", "peermem_client_init"), what="nvidia-peermem.ko 模块入口"),
   dict(loc=R("nccl", "ncclProxyCreate"), what="NCCL 每 rank 的 proxy 线程创建"),
   dict(loc=R("nccl", "ncclKernelMain"), what="GPU 侧通信 kernel 主函数")],
  [dict(name="NVreg_EnableGpuFirmware", default="0x12（默认策略+允许回退）", note="GSP 固件总开关，决定 RM 跑在 CPU 还是 GPU", loc=R("drv", "firmware_default")),
   dict(name="NCCL_DEBUG", default="NCCL_LOG_NONE", note="排障第一开关，INFO 级能看到选路全过程", loc="nccl/" + dparam("NCCL_DEBUG")["loc"]),
   dict(name="NCCL_DEBUG_SUBSYS", default="INIT|BOOTSTRAP|ENV", note="配合 DEBUG=INFO 只看初始化/环境子系统", loc="nccl/" + dparam("NCCL_DEBUG_SUBSYS")["loc"])],
  ["应用进程调 CUDA API → libcuda（闭源用户态驱动，本课不展开）",
   "libcuda → ioctl(/dev/nvidiactl 或 /dev/nvidia0) → nvidia.ko 的 RM → （GSP 模式）RPC → GPU 上的 GSP-RM",
   "NCCL 进程内：调用线程记账 → group 结束统一 launch kernel → GPU kernel 与 proxy 线程共享内存协作",
   "跨机数据面：GPU 显存 ↔ NVLink（机内） / GPU 显存 ↔ PCIe ↔ IB 网卡（机间，GPUDirect RDMA）"],
  [dict(t="p", x="<b>为什么把 RM 搬上 GPU（GSP）？</b>源码注释可证：RC 错误处理（Channel Teardown）已在 GSP-RM 执行——<i>“RC error handling ('Channel Teardown sequence') is executed in GSP-RM.”</i> " + R("drv", "gspRcComment") + " 好处（推断）：资源管理贴近硬件、CPU 侧驱动变薄、开源才成为可能（敏感的物理层逻辑留在签名固件里）。"),
   dict(t="p", x="<b>为什么 NCCL 要 CPU proxy？</b>GPU kernel 无法执行 verbs/系统调用；把「等网络」的自旋放 CPU，GPU 只做「搬数据+归约」，两者用无锁 FIFO 解耦。注释原话解释了轮询频率的权衡：<i>“Too frequent call of ncclProxyGetPostedOps() will result in perf regression for small message communication.”</i> " + R("nccl", "proxyAppendComment"))],
  [dict(wrong="「开源 NVIDIA 驱动 = 全部驱动开源」", right="开源的是内核模块；libcuda 用户态与 GSP 固件仍是二进制。README 明确要求配套同版本闭源组件：<i>“must be used with GSP firmware and user-space NVIDIA GPU driver components from a corresponding 620.85.02 driver release”</i>", loc=R("drv", "readme_gsp")),
   dict(wrong="「NCCL 是驱动的一部分」", right="NCCL 是普通用户态共享库 libnccl.so，通过 CUDA API 使用驱动，与内核无直接接口；它甚至可以被整体替换（MSCCL 等）。", loc=R("nccl", "ncclAllReduce")),
   dict(wrong="「一个 rank = 一张物理卡」", right="rank 是通信域里的逻辑编号。默认一进程一 GPU，但 2.32 有 MultiRankGpuEnable 参数支持一进程多 rank 共卡。", loc="nccl/" + param("NCCL_MULTI_RANK_GPU_ENABLE")["loc"])])

M("m2", "MAIN FLOW", "主流程：一次 AllReduce 的 20 步三层接力",
  "这是全课最重要的一页。8 张卡各有一份梯度，要让每张卡都拿到 8 份之和。跟着动画走一遍：前 13 步是「铺路」（引导/拓扑/建链），后 7 步才是「跑车」（下发/执行）。",
  "像组织一场八城接力赛：先打电话互相认识（bootstrap），再画地图定路线（拓扑+图搜索），修好传送带（P2P/IB 建链），最后才鸣枪。比赛开始后选手（GPU kernel）自己跑，裁判（CPU proxy）只在跨城路段递接力棒。",
  "一次 ncclAllReduce 的完整生命周期：初始化期（ncclGetUniqueId→ncclCommInitRank→bootstrap→拓扑→建链，一次性）+ 每次调用期（记账→tuning→launch kernel→GPU 执行→proxy 网络搬运→完成）。",
  [dict(t="p", x="动画分五个阶段：<b>引导</b>（1-3，TCP 握手）→ <b>拓扑</b>（4-8，画地图选路线）→ <b>建链</b>（9-13，P2P/IB/QP/显存注册）→ <b>下发</b>（14-16，记账与 launch）→ <b>执行</b>（17-20，GPU+网卡自治）。「快速路径」跳过 3 个纯衔接步骤。"),
   dict(t="note", kind="src", x="初始化用两次 AllGather 交换信息，注释原话：<i>“We use 2 AllGathers: 1. { peerInfo, comm, compCap} 2. { nChannels, graphInfo, topoRanks }”</i>（代码里变量名为 AllGather1/AllGather3，历史遗留编号）。" + R("nccl", "initTransportsRank")),
   dict(t="note", kind="infer", x="推断：初始化是 O(nranks) 的 socket 环传递，千卡规模时 bootstrap 可达秒级——这也是 2.32 引入 ncclCommGrow/RAS 等机制的背景之一（源码有对应目录，动机为推断）。")],
  [dict(loc=R("nccl", "ncclGetUniqueId"), what="起点：生成集合 id"),
   dict(loc=R("nccl", "bootstrapInit"), what="TCP 环建立"),
   dict(loc=R("nccl", "initTransportsRank"), what="初始化总装线（两次 AllGather）"),
   dict(loc=R("nccl", "ncclTopoGetSystem"), what="拓扑探测"),
   dict(loc=R("nccl", "ncclTopoCompute"), what="Ring/Tree 图搜索"),
   dict(loc=R("nccl", "ncclEnqueueCheck"), what="每次调用的入口"),
   dict(loc=R("nccl", "ncclLaunchKernel"), what="kernel 下发"),
   dict(loc=R("nccl", "runRing"), what="GPU 端 Ring AllReduce")],
  [dict(name="NCCL_COMM_BLOCKING", default="NCCL_CONFIG_UNDEF_INT（未设=用 config）", note="阻塞/非阻塞通信器语义", loc="nccl/" + param("NCCL_COMM_BLOCKING")["loc"]),
   dict(name="NCCL_SOCKET_IFNAME", default="未设（自动选网卡）", note="bootstrap TCP 走哪张网卡，多网卡机器最常见的坑", loc=R("nccl", "socketIfname")),
   dict(name="NCCL_TOPO_FILE", default="未设（自动探测）", note="直接喂 XML 拓扑，容器/VM 里探测不准时的逃生门", loc="nccl/" + "src/graph/topo.cc:2006"),
   dict(name="NCCL_RUNTIME_CONNECT", default="1", note="允许运行期按需建链而非初始化全建", loc="nccl/" + param("NCCL_RUNTIME_CONNECT")["loc"])],
  ["输入：8 进程各持 sendbuff（梯度）、一个共享的 ncclUniqueId",
   "处理：见上方 20 步动画——初始化一次性铺路，每次调用只走 14-20 步",
   "输出：8 进程的 recvbuff 都等于 Σ sendbuff；用户 stream 上后续 kernel 可直接消费"],
  [dict(t="p", x="<b>为什么初始化这么重？</b>因为 NCCL 要在「零先验」下自动适配任意拓扑： PCIe 树、NVLink 网格、IB 轨道都要现场探测。一次重初始化换每次调用的零决策开销（tuning 查表即可）。"),
   dict(t="p", x="<b>为什么 AllReduce = ReduceScatter + AllGather？</b>数学上每卡最终都要全量和，直接全量广播是 k 倍流量；先让每卡「认领」1/k 的块负责归约（reduce-scatter），再把 k 个成品块绕环一圈（allgather），总流量 2(k-1)/k·N ≈ 2N，与卡数无关。runRing 的循环结构就是这个公式的直接实现。" + R("nccl", "runRing"))],
  [dict(wrong="「调 ncclAllReduce 就开始传数据」", right="只是 taskAppend 记账；group 结束才统一调度 launch。单独调用也隐含 GroupStart/End。", loc=R("nccl", "taskAppend")),
   dict(wrong="「初始化慢是故障」", right="千卡 bootstrap+图搜索本来就重；用 NCCL_DEBUG=INFO NCCL_DEBUG_SUBSYS=INIT 看卡在哪个阶段再判断。", loc=R("nccl", "initTransportsRank")),
   dict(wrong="「Ring 一定比 Tree 慢/快」", right="小消息 Tree 延迟低（log k 层），大消息 Ring 带宽优。tuning 按消息大小自动切换，不是二选一。", loc=R("nccl", "costModelDefaults"))])

M("m3", "STATE & CONFIG", "状态与配置层：没有数据库，状态长在内存和 /sys 里",
  "这套栈没有 etcd、没有配置文件数据库。驱动的状态在 RM 对象树和 GPU 硬件寄存器里；NCCL 的状态在进程内存和共享内存里；「配置」来自模块参数、环境变量和 /sys 文件系统。",
  "像一家不开档案室的公司：物业（驱动）的账本锁在保险柜（RM 对象树+GSP）里，钥匙是 ioctl；调度部（NCCL）的排班表贴在车间白板（进程内存+mmap 共享内存）上，下班（进程退出）就擦掉。唯一的「公告栏」是 /sys 和 /proc。",
  "三类持久化/配置载体：① 驱动模块参数（NVreg_* / uvm_*，insmod 时定终身）② RM 句柄树（hClient→hDevice→hSubdevice→…，ioctl 分配，进程持有）③ NCCL 运行期状态（ncclComm、共享内存 opsPool、/sys 拓扑读取）。",
  [dict(t="p", x="<b>驱动侧</b>：一切资源都是 RM 对象。用户态先分配 NV01_ROOT_CLIENT（hClient），再挂 hDevice/hSubdevice/显存/通道，形成句柄树；释放句柄=释放资源。对象由 resserv（Resource Server）统一管理，serverAllocResource 是分配总入口。" + R("drv", "serverAllocResource")),
   dict(t="p", x="<b>NVreg 参数的实现是个宏工厂</b>：NV_DEFINE_REG_ENTRY(__NV_X, def) 展开成 <code>static NvU32 NVreg_X = def; module_param(NVreg_X, int, 0444)</code>。0444 意味着只读——加载后不可改，只能 modprobe 时传参或写 /etc/modprobe.d/。" + R("drv", "NV_DEFINE_REG_ENTRY_macro") + " · " + R("drv", "NV_MODULE_PARAMETER_macro")),
   dict(t="p", x="<b>NCCL 侧</b>：环境变量在首次使用时经 ncclLoadParam 读入并缓存（NCCL_PARAM 宏展开成带 atomic 缓存的函数）；/sys/bus/pci 与 NVML 提供拓扑原料；跨进程共享的只有 proxy opsPool（mmap）和 IPC 显存句柄。进程死了状态全没——所以 NCCL 通信域是「会话制」不是「服务制」。" + R("nccl", "NCCL_PARAM_macro")),
   dict(t="note", kind="src", x="NCCL_PARAM(Name,\"ENV\",def) 实际展开：生成 int64_t ncclParamName() 函数，内含 static cache=INT64_MIN，首次调用走 ncclLoadParam(\"NCCL_\" env, def, …) 读环境变量，之后直接返回缓存。这就是「改环境变量必须重启进程」的源码依据。" + R("nccl", "ncclLoadParam_macro_body"))],
  [dict(loc=R("drv", "NV_DEFINE_REG_ENTRY_macro"), what="NVreg 宏工厂（static 变量+module_param）"),
   dict(loc=R("drv", "serverAllocResource"), what="RM 对象分配总入口"),
   dict(loc=R("drv", "esc_rm_alloc"), what="NV_ESC_RM_ALLOC 的 ioctl 分支"),
   dict(loc=R("nccl", "NCCL_PARAM_macro"), what="NCCL 参数宏（缓存式 getenv）"),
   dict(loc=R("nccl", "ncclProxyPost"), what="共享内存 opsPool 的写入端"),
   dict(loc=R("nccl", "ncclTopoGetSystem"), what="/sys + NVML 拓扑读取")],
  [dict(name="NVreg_RegistryDwords", default="NULL", note="字符串形式的「万能注册表」，EnableGpuFirmware 等都可从这里传入", loc="drv/" + nvreg("NVreg_RegistryDwords")["loc"]),
   dict(name="NVreg_DeviceFileMode", default="0666", note="/dev/nvidia* 权限位，容器透传时常见调整点", loc="drv/" + nvreg("NVreg_DeviceFileMode")["loc"]),
   dict(name="NCCL_PARAM_DUMP_ALL", default="false", note="2.32 新参数系统：一键 dump 全部参数当前值/来源", loc="nccl/" + dparam("NCCL_PARAM_DUMP_ALL")["loc"])],
  ["配置输入：modprobe 参数（一次性）+ 环境变量（进程启动时）+ /sys（每次探测时）",
   "驱动状态：ioctl ALLOC 建对象树 → RM/resserv 记账 →（GSP 模式）同步到 GSP-RM",
   "NCCL 状态：ncclComm（进程内）+ opsPool（跨进程 mmap）+ 显存 FIFO（GPU/CPU 共享）",
   "销毁：进程退出→驱动按句柄树回收→GPU 资源释放；NCCL 无残留"],
  [dict(t="p", x="<b>为什么驱动用「句柄树」而不是全局表？</b>句柄树天然表达所有权与生命周期：父对象销毁自动级联子对象（serverFreeResourceTree），进程崩溃时内核按 fd 清理，不会泄漏 GPU 资源。这是内核驱动的经典自保设计。" + R("drv", "serverAllocResource")),
   dict(t="p", x="<b>为什么 NCCL 参数要缓存？</b>通信路径上每次调用都 getenv 会引入锁和字符串解析开销；缓存+atomic 读让热路径零开销。代价是运行期改环境变量无效——文档常说「NCCL 环境变量在 init 时读取」就是这个机制。" + R("nccl", "NCCL_PARAM_macro"))],
  [dict(wrong="「sysfs 里能改 NCCL 行为」", right="NCCL 只读 /sys 做拓扑探测，没有任何 sysfs 控制接口；行为开关全在环境变量。", loc=R("nccl", "ncclTopoGetSystem")),
   dict(wrong="「modprobe 参数加载后还能 echo 改」", right="NVreg 权限 0444 只读；UVM 参数同样 S_IRUGO。要改必须卸载重载模块（需停掉所有 GPU 进程）。", loc=R("drv", "NV_MODULE_PARAMETER_macro")),
   dict(wrong="「NCCL 状态会跨进程存活」", right="通信域是会话制：任一 rank 退出，整个 comm 报废。2.32 的 RAS/shrink 是为故障场景设计，不是常规持久化。", loc=R("nccl", "rasCommInit"))])

M("m4", "PROTOCOL STACK", "对外协议栈：ioctl、TCP bootstrap、IB verbs 三张网",
  "这套栈对外说三种「语言」：对内核说 ioctl（驱动 API），对兄弟进程说 TCP（bootstrap 带外网），对远端网卡说 IB verbs（数据面）。三张网各司其职，绝不混用。",
  "ioctl 是「政务大厅窗口」（每办一件事填一张表）；TCP bootstrap 是「微信群」（拉群对暗号，建完就静音）；IB verbs 是「货运铁路」（大宗货物专线，有自己的运单格式 QP/WQE）。",
  "① 驱动 ioctl：NV_ESC_RM_ALLOC(0x2B)/NV_ESC_RM_CONTROL(0x2A) 等 escape 号 + UVM 自有 ioctl 空间；② NCCL bootstrap：TCP socket 环，AllGather/Barrier；③ NET/IB：RC QP + RDMA_WRITE/READ + 带外 CTS FIFO。",
  [dict(t="p", x="<b>ioctl 干道</b>：nvidia_unlocked_ioctl→nvidia_ioctl→（校验 nv_validate_ioctl_data）→rm_ioctl→RmIoctl 按 escape 号分发。RM_ALLOC 建对象、RM_CONTROL 发控制命令，两者覆盖 90% 的驱动交互。注释原话：<i>“Some ioctls are handled entirely inside the OS layer and don't need to suffer the overhead of calling into RM core.”</i>——OS 事件类 ioctl 走捷径。" + R("drv", "nvidia_ioctl") + " · " + R("drv", "rm_ioctl_os_shortcut")),
   dict(t="p", x="<b>GSP RPC 协议</b>：CPU 侧 RM 的控制调用被 rpcRmApiControl_GSP 打包成 RPC 消息，经 GspMsgQueueSendCommand 写入消息队列（MCTP 封装，机密计算模式下加密），GPU 上的 GSP-RM 消费执行。同步 RPC 等回复，异步不等。" + R("drv", "rpcGspAssign") + " · " + R("drv", "GspMsgQueueSendCommand")),
   dict(t="p", x="<b>IB 数据面协议</b>：RC（可靠连接）QP，发送端 ibv_post_send 发 RDMA_WRITE；接收端先经 CTS FIFO（ncclIbPostFifo，本身也是一次 RDMA_WRITE）告知「缓冲槽已就绪+rkey」，发送端才写。流控靠 FIFO 槽位而非 TCP 窗口。" + R("nccl", "ncclIbIsend") + " · " + R("nccl", "ncclIbPostFifo")),
   dict(t="note", kind="src", x="UVM 有独立 ioctl 号空间（UVM_INITIALIZE=0x30000001 起），uvm_ioctl 里 42 条 UVM_ROUTE_CMD 路由到 uvm_api_* 处理函数。CUDA 的 cudaMallocManaged 背后就是这套。" + R("drv", "uvm_ioctl") + " · " + R("drv", "uvm_initialize_ioctl"))],
  [dict(loc=R("drv", "nv_esc_defs"), what="escape 号定义表"),
   dict(loc=R("drv", "RmIoctl"), what="RM ioctl 分发"),
   dict(loc=R("drv", "GspMsgQueueSendCommand"), what="GSP 消息队列发送"),
   dict(loc=R("nccl", "bootstrapAllGather"), what="TCP 环 AllGather"),
   dict(loc=R("nccl", "ncclIbPostFifo"), what="IB CTS FIFO"),
   dict(loc=R("nccl", "ncclIbMultiSend"), what="批量 RDMA_WRITE")],
  [dict(name="NCCL_IB_TIMEOUT", default="20（≈4.3s）", note="verbs 超时=4.096us×2^timeout；大集群常调到 22", loc="nccl/" + dparam("NCCL_IB_TIMEOUT")["loc"]),
   dict(name="NCCL_IB_RETRY_CNT", default="7", note="IB 重传次数，0-7", loc="nccl/" + dparam("NCCL_IB_RETRY_CNT")["loc"]),
   dict(name="NCCL_IB_GID_INDEX", default="AUTO", note="RoCE 场景 GID 选择，2.32 起自动探测", loc="nccl/" + dparam("NCCL_IB_GID_INDEX")["loc"]),
   dict(name="NCCL_IB_TC", default="AUTO", note="Traffic Class，RoCE QoS/DSCP 映射", loc="nccl/" + dparam("NCCL_IB_TC")["loc"])],
  ["用户态 libcuda 填 NVOS54_PARAMETERS{hClient,hObject,cmd,params} → ioctl",
   "内核 nvidia_ioctl 校验大小 → rm_ioctl → RmIoctl → Nv04ControlWithSecInfo → resserv",
   "GSP 模式：物理层控制 → rpcRmApiControl_GSP → 消息队列 → GSP-RM 执行 → 回复",
   "NCCL 数据面：kernel 写 FIFO → proxy isend → ibv_post_send(RDMA_WRITE) → 远端网卡 DMA 显存"],
  [dict(t="p", x="<b>为什么带外走 TCP 数据面走 IB？</b>建链需要「任意两进程可达」的通用通道（TCP 无处不在），而数据面要极致带宽延迟（IB RDMA）。把两者分开，建链的灵活性不拖累数据面性能。bootstrap 完成后 TCP 几乎静默。"),
   dict(t="p", x="<b>为什么 CTS FIFO 用 RDMA_WRITE 而不是 SEND？</b>WRITE 单边操作不消耗接收端 CPU/回调，接收端 kernel/proxy 只需轮询内存槽位——与 GPU 侧 head/tail 机制同构，整条链路都是「写内存+轮询」的无中断哲学。" + R("nccl", "ncclIbPostFifo"))],
  [dict(wrong="「ioctl 号是 Linux 标准 _IOR/_IOW 编码」", right="NVIDIA 用自定义 escape 号（0x2B 等）+ 结构体大小校验表，不是标准编码；UVM 又是另一套 0x30000001 起的号。", loc=R("drv", "nv_esc_defs")),
   dict(wrong="「GSP RPC 走网络」", right="消息队列在系统内存/显存里，通过 MMIO doorbell 通知，是「主机-设备」队列不是网络。", loc=R("drv", "GspMsgQueueSendCommand")),
   dict(wrong="「IB 超时 20 是 20 秒」", right="是指数：4.096us×2^20≈4.3s。参数描述原话给了算例。设 0 或 ≥32 反而是无限超时。", loc="nccl/" + dparam("NCCL_IB_TIMEOUT")["loc"])])

M("m5", "EXECUTION ENGINE", "底层执行引擎：GPU kernel 里的「收发归约」流水线",
  "NCCL 的心脏不是 CPU 代码，是 device/ 目录下的 CUDA 模板：Primitives 把「等槽位→搬数据→归约→发槽位」抽象成一组可组合的原语，Ring/Tree 只是这些原语的编排脚本。",
  "像寿司传送带厨房：每个厨师（warp）盯着自己面前的传送带格子（FIFO slot），上一格来了食材就加工（reduce），加工完放下一格。没有主厨喊话（无中心协调），全靠格子上的标签（flag/计数器）默契接力。",
  "设备端执行引擎 = ncclKernelMain（block→channel 映射、共享内存装载）+ RunWorkBatch（按 algo/proto 分发）+ Primitives<T,RedOp,Fan,Proto>（waitPeer/postPeer/reduceCopy 核心循环）。",
  [dict(t="p", x="<b>入口</b>：ncclKernelMain 把 kernel 参数和 channel 描述符拷进 shared memory（避免每线程读 global），用 channelMask 位图把 blockIdx 映射到 channelId，然后按 work 批次调 RunWorkBatch。" + R("nccl", "ncclKernelMain")),
   dict(t="p", x="<b>Ring 编排</b>：runRing 的循环体是五段式——directSend（第0步）→ k-2 次 directRecvReduceDirectSend → directRecvReduceCopyDirectSend（产生最终块）→ k-2 次 directRecvCopyDirectSend → directRecv（收尾）。每段处理的 chunk 由 ncclCollCbdPart 按连续字节分布（CBD）切分。" + R("nccl", "runRing") + " · " + R("nccl", "ringReduceCopySend")),
   dict(t="p", x="<b>Simple 协议核心</b>：waitPeer 自旋比较 connStepCache 与目标 step（head/tail 计数器），够数才放行；postPeer 推进计数器。数据搬运由 reduceCopy 模板完成——多源归约+多目标写出的向量化循环，编译期按 Unroll/源数/目标数展开。" + R("nccl", "primsWaitPeer") + " · " + R("nccl", "primsPostPeer")),
   dict(t="note", kind="src", x="线程配置有硬上限：NCCL_MAX_NTHREADS=640，Simple 协议 Ring/Tree 默认 512（NCCL_SIMPLE_MAX_NTHREADS），LL128 上限 640。每线程工作量阈值 LL=8、LL128=8、Simple=64 字节——消息小于 nc×nt×阈值时会减 channel/线程。" + R("nccl", "maxNthreads") + " · " + R("nccl", "threadThresholds") + " · " + R("nccl", "channelHalving"))],
  [dict(loc=R("nccl", "ncclKernelMain"), what="kernel 主函数"),
   dict(loc=R("nccl", "runRing"), what="Ring AllReduce 编排"),
   dict(loc=R("nccl", "runTreeUpDown"), what="Tree 上下行编排"),
   dict(loc=R("nccl", "primsGenericOp"), what="Simple 协议通用循环"),
   dict(loc=R("nccl", "primsWaitPeer"), what="等槽位（自旋）"),
   dict(loc=R("nccl", "devWorkColl"), what="下发给 kernel 的工作描述符")],
  [dict(name="NCCL_NTHREADS", default="-2（自动，Simple=512）", note="每 block 线程数，须为 32 倍数", loc="nccl/" + param("NCCL_NTHREADS")["loc"]),
   dict(name="NCCL_LL128_NTHREADS", default="-2（自动=640）", note="LL128 专用线程数", loc="nccl/" + param("NCCL_LL128_NTHREADS")["loc"]),
   dict(name="NCCL_THREAD_THRESHOLDS", default="LL=8/LL128=8/Simple=64", note="每线程字节阈值，决定小消息用多少资源", loc="nccl/" + "src/tuning/tuning_general.cc:125"),
   dict(name="NCCL_MAX_NCHANNELS", default="-2（自动）", note="channel 上限，硬顶 MAXCHANNELS=64", loc="nccl/" + param("NCCL_MAX_NCHANNELS")["loc"])],
  ["输入：ncclDevWorkColl{channelLo/Hi, nWarps, sendbuff, recvbuff, CBD 切分参数}",
   "block 内分工：部分 warp 当「网络端」（与 proxy 交互），其余当「计算端」（reduceCopy）",
   "每一步：waitPeer 等对端槽位 → reduceCopy 归约搬运 → postPeer 通知对端",
   "输出：recvbuff 全量结果；work 计数器推进，kernel 退出"],
  [dict(t="p", x="<b>为什么用模板而不是运行时分支？</b>协议/算法/数据类型/归约算子的组合爆炸（7 algo×3 proto×N 类型），模板让每种组合编译成特化 kernel，热循环里零分支。代价是编译产物巨大（device/generate.py 生成大量实例）。" + R("nccl", "runRing")),
   dict(t="p", x="<b>为什么自旋而不是中断？</b>GPU 没有「等网络中断」机制，且 kernel 内自旋读 L2 缓存的计数器延迟纳秒级；配合 NCCL_STEPS=8 槽流水线，等待与搬运重叠。注释还留了性能细节：volatile 读比 acquire 快但语义弱，代码里谨慎选择。" + R("nccl", "ncclSteps"))],
  [dict(wrong="「NCCL kernel 占满整卡 SM」", right="grid=channel 数（常见 8-32 block），每 block ≤640 线程；只占少量 SM。但自旋等待期间这些 SM 确实被占住——这是通信计算重叠调度的核心矛盾。", loc=R("nccl", "ncclLaunchKernel")),
   dict(wrong="「channel 越多越快」", right="小消息时 channel 多反而摊薄每份数据、增加同步开销；tuning 会主动减 channel（channelHalving 循环）。", loc=R("nccl", "channelHalving")),
   dict(wrong="「Ring 的 k-1 步是串行等待」", right="chunk 级流水线：不同 chunk 的不同阶段同时进行，链路始终满载。串行的是「同一 chunk 的接力顺序」。", loc=R("nccl", "runRing"))])

M("m6", "FAST PATHS", "高性能路径：LL/LL128、NVLS、PXN、GDR 四把快刀",
  "「性能高」不是形容词，是四个具体机制：小消息用 flag 内联免同步（LL/LL128）、NVSwitch 在网归约（NVLS）、借邻居 GPU 的网卡出网（PXN）、网卡直读显存（GDR）。每个都有明确的源码开关和适用条件。",
  "LL 像「快递单直接印在包裹上」（数据+标志一体，省掉单独通知）；NVLS 像「小区快递柜集中分拣」（交换机里做加法，不用挨家送）；PXN 像「借邻居家的门牌收快递」（自己的网卡远，就借同轨道邻居的）；GDR 像「货车直接开进车间」（不经仓库中转）。",
  "① LL：8B 数据+8B flag 的 16B 行，接收端比对 flag 即知数据就绪；② LL128：128B 行 120B 数据+8B flag，依赖 NVLink 128B 写原子性；③ NVLS：cuMulticastCreate 建组播对象，multimem.ld_reduce 在 NVSwitch 里归约；④ PXN：GPU→中间 GPU→其网卡；⑤ GDR：peermem/dma-buf 注册显存给网卡。",
  [dict(t="p", x="<b>LL 协议</b>：ncclLLFifoLine 是 {data1,flag1,data2,flag2} 的 16B union，注释原话：<i>“Flags follow data so that a partial network receive cannot expose a flag before its data.”</i>——flag 在数据之后，保证「见到 flag=数据必到」。readLL 用 ld.volatile.v4 一次读 16B 并比对两个 flag。带宽减半（一半字节是 flag），换来零 head/tail 同步。" + R("nccl", "llLine") + " · " + R("nccl", "llLineComment") + " · " + R("nccl", "llReadLL")),
   dict(t="p", x="<b>LL128</b>：128B 行=16 个 u64，其中 15 个数据+1 个 flag（93.75% 效率）。warp 里每 8 线程一个 flagThread 负责校验。前提是链路保证 128B 写的顺序/原子性——所以代码只在 NVLink 或 ≤PXB 的 PCIe 路径启用，跨机 PXN 默认禁用。" + R("nccl", "ll128LineSize") + " · " + R("nccl", "ll128FlagThread")),
   dict(t="p", x="<b>NVLS（NVLink SHARP）</b>：cuMulticastCreate 创建组播内存对象，把 8 卡显存映射成一个「组播地址」；kernel 用 multimem.st 写、multimem.ld_reduce 读——加法发生在 NVSwitch 芯片里，每卡只发 1 份收 1 份，AllReduce 流量从 2N 降到 ~2N/k 级别（推断：具体收益取决于 switch 代际）。" + R("nccl", "nvlsComment") + " · " + R("nccl", "cuMulticastCreate") + " · " + R("nccl", "multimemLdReduce")),
   dict(t="p", x="<b>PXN</b>：路径类型 PATH_PXN 的注释原话：<i>“Connection between a GPU and a NIC using an intermediate GPU. Used to enable rail-local, aggregated network send/recv operations.”</i>——GPU 先把数据经 NVLink 送到「轨道对口」的邻居 GPU，再从它的网卡出网，保证跨机流量走同一 rail 的交换机，避免 spine 层拥塞。" + R("nccl", "pathPXNd") + " · " + R("nccl", "pxnDisableComment")),
   dict(t="p", x="<b>GDR 判定链</b>：ncclTopoCheckGdr 依次查——网卡支持？GPU 支持？读方向额外条件（pre-Ampere 无 NVLink 时禁 GDR read）？距离 ≤NCCL_NET_GDR_LEVEL（默认 PXB）？全过才置 NCCL_DIRECT_NIC。接收端还有 flush RDMA_READ 兜底一致性。" + R("nccl", "ncclTopoCheckGdr") + " · " + R("nccl", "gdrReadPreAmpere") + " · " + R("nccl", "ibIflush"))],
  [dict(loc=R("nccl", "llLine"), what="LL 16B 行结构"),
   dict(loc=R("nccl", "ll128LineSize"), what="LL128 行常量"),
   dict(loc=R("nccl", "nvlsTransport"), what="NVLS 传输"),
   dict(loc=R("nccl", "multimemSt"), what="multimem.st PTX"),
   dict(loc=R("nccl", "ncclTopoCheckGdr"), what="GDR 判定"),
   dict(loc=R("nccl", "ibGdrSupport"), what="peermem 模块探测"),
   dict(loc=R("gdr", "gdrdrv_pin"), what="gdrcopy pin 显存")],
  [dict(name="NCCL_PROTO", default="未设（自动）", note="强制 LL/LL128/Simple，排障与基准测试用", loc=R("nccl", "algoProtoEnv")),
   dict(name="NCCL_NVLS_ENABLE", default="2（自动）", note="NVLS 开关，需 NVSwitch+驱动支持", loc="nccl/" + param("NCCL_NVLS_ENABLE")["loc"]),
   dict(name="NCCL_PXN_DISABLE", default="0", note="禁用 PXN（网络插件 v4 时自动禁用）", loc="nccl/" + param("NCCL_PXN_DISABLE")["loc"]),
   dict(name="NCCL_NET_GDR_LEVEL", default="PXB（代码默认）", note="GDR 允许的最大距离等级", loc=R("nccl", "ncclTopoCheckGdr")),
   dict(name="NCCL_GDRCOPY_ENABLE", default="0", note="用 gdrcopy 加速 CPU 写 GPU FIFO（小消息延迟）", loc="nccl/" + param("NCCL_GDRCOPY_ENABLE")["loc"])],
  ["小消息（KB 级）：LL/LL128 → flag 内联 → 无 proxy 往返 → 延迟 ~µs 级",
   "NVSwitch 机型：NVLS → 组播地址 → switch 内归约 → 每卡 1 份流量",
   "多轨 IB：PXN → NVLink 借道 → rail-local 出网 → 避免跨轨",
   "GDR 路径：显存注册（peermem/dma-buf）→ 网卡 DMA → flush 保一致"],
  [dict(t="p", x="<b>LL 为什么敢用 flag 代替计数器？</b>因为把「数据就绪」编码进数据本身，接收端一次 load 同时拿到数据和凭证，省掉「读计数器→再读数据」的两次往返和内存屏障。代价是 50% 带宽税——所以只用于延迟敏感的小消息。"),
   dict(t="p", x="<b>LL128 为什么是 128B？</b>NVLink 的写事务粒度保证 128B 内有序（推断：基于源码只在 NVLink/近 PCIe 启用的条件反推），128B 行把 flag 税降到 6.25%，是「延迟协议」向带宽的妥协点。"),
   dict(t="p", x="<b>gdrcopy 解决什么？</b>反向问题：CPU 要低延迟写 GPU 显存（如更新 FIFO 指针）。cudaMemcpy 有 6-7µs 开销（README 原话），gdrcopy 把 BAR1 映射成 WC 内存直接 store+sfence，亚微秒完成。NCCL 用它写 proxy FIFO。" + R("gdr", "readme_overhead") + " · " + R("gdr", "gdr_sfence"))],
  [dict(wrong="「LL128 在任何链路都能用」", right="代码显式限制：intra≤NVB、inter≤PXB，且 pre-Volta 或特定 Hopper 组合禁用。它是「有条件的快」。", loc=R("nccl", "ll128FlagThread")),
   dict(wrong="「NVLS = 软件组播」", right="归约发生在 NVSwitch 硬件（SHARP），multimem 指令只是入口；没有 NVSwitch 的 PCIe 机型用不了。", loc=R("nccl", "nvlsComment")),
   dict(wrong="「GDR 开了就一定快」", right="GPU-NIC 距离超过 PXB（跨 CPU root）时 GDR 反而慢，代码默认就限制在 PXB 内；ACS/IOMMU 配置不当还会直接失败。", loc=R("nccl", "ncclTopoCheckGdr")),
   dict(wrong="「gdrcopy 能拷 managed memory」", right="README 明确：<i>“it does not work with CUDA managed memory”</i>，只支持 cudaMalloc 的固定显存。", loc=R("gdr", "readme_managed"))])

M("m7", "RESOURCE CONTROL", "资源控制：channel/线程配额、SM 占用与「不患寡患不均」",
  "NCCL 没有 cgroup 式 QoS，它的资源控制是「算法级配额」：用多少 channel（SM）、多少线程、多大缓冲、什么协议，全由 tuning 按消息大小和拓扑算出来。理解这套配额，就理解了通信与计算的 SM 之争。",
  "像餐厅排班：大宴会（大消息）多开几个灶台（channel）多雇厨师（线程）；小炒（小消息）一个灶就够，人多反而打架。经理（tuning）按菜量排班，老板（NCCL_MAX_NCHANNELS 等）可以硬性封顶。",
  "资源旋钮四件套：channel 数（=SM 占用）、每 block 线程数、协议缓冲大小（BUFFSIZE）、算法选择。配额逻辑在 ncclTuningGetChannels：消息小于 nc×nt×阈值就逐级减 channel/线程。",
  [dict(t="p", x="<b>channel 配额</b>：初始化时图搜索决定基础 channel 数（可翻倍复制，上限 MAXCHANNELS=64）；每次调用时 GetChannels 按 nBytes < nc×nt×threadThreshold 循环递减。Ring+Simple 还会 +1 warp 做同步，Tree +4 warp。" + R("nccl", "nChannelsDouble") + " · " + R("nccl", "tuningGetChannels")),
   dict(t="p", x="<b>缓冲配额</b>：Simple 默认每连接 4MiB（DEFAULT_BUFFSIZE=1<<22），分 NCCL_STEPS=8 槽；LL/LL128 缓冲按线程数×行数×8 槽公式算。缓冲越大流水线越深，但显存占用=连接数×缓冲，千卡时不可忽视。" + R("nccl", "DEFAULT_BUFFSIZE") + " · " + R("nccl", "ncclSteps")),
   dict(t="p", x="<b>SM 干扰控制</b>：sm90+ launch 时设 CU_LAUNCH_ATTRIBUTE_MEM_SYNC_DOMAIN（默认 Remote 域），把通信 kernel 的内存同步域与计算分开，减少 fence 干扰；CGA cluster 让通信 block 聚簇调度。" + R("nccl", "cuLaunchKernelEx") + " · " + "nccl/" + param("NCCL_MEM_SYNC_DOMAIN")["loc"]),
   dict(t="note", kind="infer", x="推断：NCCL 与计算 kernel 并发时争 SM 是「通信计算重叠」的主要瓶颈；业界方案（如 SM 分区/绿色上下文）不在本仓库源码内，未在本源码中确认。NCCL 自身提供的控制就是 channel/线程配额 + mem sync domain。")],
  [dict(loc=R("nccl", "tuningGetChannels"), what="channel/线程配额主逻辑"),
   dict(loc=R("nccl", "channelHalving"), what="小消息递减循环"),
   dict(loc=R("nccl", "DEFAULT_BUFFSIZE"), what="缓冲默认值"),
   dict(loc=R("nccl", "maxChannels"), what="channel 硬上限"),
   dict(loc=R("nccl", "cuLaunchKernelEx"), what="launch 属性（cluster/mem域）")],
  [dict(name="NCCL_MIN_NCHANNELS", default="-2（自动）", note="抬高下限可强制多 SM 参与（重叠调优）", loc="nccl/" + param("NCCL_MIN_NCHANNELS")["loc"]),
   dict(name="NCCL_MAX_NCHANNELS", default="-2（自动）", note="压低上限给计算留 SM", loc="nccl/" + param("NCCL_MAX_NCHANNELS")["loc"]),
   dict(name="NCCL_BUFFSIZE", default="-2（=4MiB）", note="Simple 每连接缓冲", loc="nccl/" + param("NCCL_BUFFSIZE")["loc"]),
   dict(name="NCCL_MEM_SYNC_DOMAIN", default="cudaLaunchMemSyncDomainRemote", note="通信 kernel 内存同步域", loc="nccl/" + param("NCCL_MEM_SYNC_DOMAIN")["loc"]),
   dict(name="NCCL_CTA_POLICY", default="未设", note="EFFICIENCY 策略偏向省 SM 的 NVLS 路径", loc="nccl/" + "src/tuning/tuning.cc:246")],
  ["输入：消息字节数 + 拓扑带宽 + 算法协议",
   "tuning：先选 algo/proto（成本模型），再定 nc（channel）与 nt（线程）",
   "launch：grid=nc, block=nt, 附加 cluster/mem-domain 属性",
   "效果：通信占用 nc 个 SM 级资源，其余 SM 留给计算"],
  [dict(t="p", x="<b>为什么按「每线程字节数」配额？</b>线程太少搬不动数据（带宽不饱和），太多则同步开销超过收益。threadThreshold（LL=8/Simple=64 字节/线程）就是经验平衡点，消息缩小就同比例缩编。" + R("nccl", "threadThresholds")),
   dict(t="p", x="<b>为什么 mem sync domain 有用？</b>（机制为源码明确，收益为推断）通信 kernel 频繁 system-scope fence 会波及同域的计算 kernel；分到 Remote 域后 fence 影响范围隔离。参数默认值直接写在 NCCL_PARAM 里。")],
  [dict(wrong="「NCCL_MAX_NCHANNELS=32 一定更快」", right="大消息可能更快（更多 SM 搬运），小消息更慢（同步开销）；还会挤占计算 SM。没有普适最优值。", loc=R("nccl", "tuningGetChannels")),
   dict(wrong="「BUFFSIZE 越大越好」", right="显存占用=连接数×BUFFSIZE，且超过带宽时延积后无收益；LL 协议缓冲另有公式。", loc=R("nccl", "DEFAULT_BUFFSIZE")),
   dict(wrong="「NCCL 有优先级/抢占机制」", right="本源码未见通信流优先级抢占实现；资源控制只有配额类旋钮。多 comm 竞争靠 CUDA stream 优先级（应用层），未在 NCCL 源码中确认。", loc=R("nccl", "tuningGetChannels"))])

M("m8", "OPS & DEBUG", "运维与排障：日志、拓扑 dump、RAS 与 nvidia-smi 视角",
  "不改源码也要会看病：NCCL 的 INFO 日志几乎把每个决策都打印出来；拓扑和图可以 dump 成 XML；2.32 的 RAS 提供进程级健康观测。驱动侧则有 /proc/driver/nvidia 与 nvidia-smi。",
  "像汽车 OBD 接口：NCCL_DEBUG 是「读故障码」，TOPO_DUMP 是「导出底盘图纸」，RAS 是「车载体检仪」，nvidia-smi 是「仪表盘」。先读码再拆车。",
  "排障四板斧：① NCCL_DEBUG=INFO + SUBSYS 过滤 ② NCCL_TOPO_DUMP_FILE / GRAPH_DUMP_FILE 导出决策依据 ③ RAS（ras/ 目录，进程内线程+本地 socket）④ 驱动 /proc/driver/nvidia + dmesg 的 NVRM 日志。",
  [dict(t="p", x="<b>日志子系统</b>：NCCL_DEBUG 设级别（VERSION/WARN/INFO/TRACE），NCCL_DEBUG_SUBSYS 按位过滤（INIT/GRAPH/TUNING/NET/ENV…）。选路问题看 INIT+GRAPH，网络问题看 NET，参数生效看 ENV。2.32 参数系统还支持 NCCL_PARAM_DUMP_ALL 一键打印所有参数当前值与来源。" + "nccl/" + dparam("NCCL_DEBUG")["loc"] + " · " + "nccl/" + dparam("NCCL_PARAM_DUMP_ALL")["loc"]),
   dict(t="p", x="<b>拓扑/图 dump</b>：NCCL_TOPO_DUMP_FILE 把探测到的 XML 写盘（默认 rank0 写），NCCL_GRAPH_DUMP_FILE 导出搜索出的环/树。对照两份文件能回答「为什么没走 NVLink」「为什么 ring 这么绕」。" + R("nccl", "ncclTopoGetSystem")),
   dict(t="p", x="<b>RAS</b>：每进程一个 RAS 线程（ras/），本地 socket 接收 NCCL 线程上报，进程间组成观测网；ncclRasCommInit 在 comm 初始化时注册。它是 2.32 的「集群体检」基础设施（客户端工具在独立仓库，本课不展开）。" + R("nccl", "rasCommInit")),
   dict(t="p", x="<b>驱动侧</b>：/proc/driver/nvidia/ 暴露版本/参数/每卡信息（nv-procfs.c）；RM 的 NVreg_ResmanDebugLevel 控制 NVRM 日志详细度；GSP 日志可经 NVreg_EnableGpuFirmwareLogs 导入 syslog。UVM 有 uvm_enable_debug_procfs 开关。" + "drv/" + nvreg("NVreg_EnableGpuFirmwareLogs")["loc"] if any(p["name"]=="NVreg_EnableGpuFirmwareLogs" for p in FACTS["nvreg"]) else R("drv", "EnableGpuFirmware_doc"))],
  [dict(loc="nccl/" + dparam("NCCL_DEBUG")["loc"], what="日志级别参数（带描述）"),
   dict(loc=R("nccl", "rasCommInit"), what="RAS 注册"),
   dict(loc=R("nccl", "ncclProxyGetPostedOps"), what="proxy 卡死时的观测点"),
   dict(loc=R("drv", "EnableGpuFirmware_doc"), what="GSP 开关注释文档"),
   dict(loc=R("gdr", "gdrdrv_pin_callback_comment"), what="pin 回调竞态注释（排障参考）")],
  [dict(name="NCCL_DEBUG", default="NONE", note="INFO 是排障标配", loc="nccl/" + dparam("NCCL_DEBUG")["loc"]),
   dict(name="NCCL_DEBUG_SUBSYS", default="INIT,BOOTSTRAP,ENV", note="按需加 GRAPH/TUNING/NET", loc="nccl/" + dparam("NCCL_DEBUG_SUBSYS")["loc"]),
   dict(name="NCCL_TOPO_DUMP_FILE", default="未设", note="导出拓扑 XML", loc="nccl/" + "src/graph/topo.cc:2006"),
   dict(name="NCCL_PROXY_DUMP_SIGNAL", default="-1（关）", note="给进程发信号 dump proxy 状态（卡死排查）", loc="nccl/" + param("NCCL_PROXY_DUMP_SIGNAL")["loc"]),
   dict(name="uvm_enable_debug_procfs", default="0", note="UVM 调试 procfs", loc="drv/" + uvmparam("uvm_enable_debug_procfs")["loc"])],
  ["症状：初始化 hang → 看 INIT 日志最后一行 + bootstrap 网卡选择（SOCKET_IFNAME）",
   "症状：带宽低 → dump 拓扑/图，确认路径类型与算法；看 TUNING 日志的 algo/proto 选择",
   "症状：运行中 hang → PROXY_DUMP_SIGNAL dump proxy；检查 IB 超时/重传日志",
   "症状：Xid/掉卡 → dmesg NVRM 日志 + nvidia-smi -q；GSP 日志开 EnableGpuFirmwareLogs"],
  [dict(t="p", x="<b>为什么日志按子系统位掩码？</b>TRACE 全开每秒百万行会拖垮通信本身；位掩码让「只看关心的子系统」成本可控。默认 SUBSYS 只含 INIT/BOOTSTRAP/ENV 正是「初始化问题最常见」的经验固化。"),
   dict(t="p", x="<b>为什么 proxy 要信号触发 dump？</b>hang 时进程还活着但线程状态才是关键；信号处理函数里 dump proxyArgs 链表能在不 attach gdb 的情况下拿到「哪些 op 卡在哪个 step」。" + R("nccl", "ncclProxyGetPostedOps"))],
  [dict(wrong="「NCCL_DEBUG=INFO 影响性能所以生产不开」", right="INFO 只在初始化/异常路径打印，热路径无日志；TRACE 才有热路径开销。生产排障放心开 INFO。", loc="nccl/" + dparam("NCCL_DEBUG")["loc"]),
   dict(wrong="「hang 就是 NCCL 的 bug」", right="绝大多数 hang 是集合调用不匹配（某 rank 没调/顺序不同）或网络丢包；先对齐各 rank 日志的 opCount 再怀疑库。", loc=R("nccl", "ncclEnqueueCheck")),
   dict(wrong="「nvidia-smi 看不到进程就是驱动坏了」", right="容器 PID namespace 隔离时 smi 可能列不出进程名；看 /proc/driver/nvidia 与 fd 占用更可靠（推断自容器常见现象，非本源码直接实现）。", loc=R("drv", "chrdev_nvidia"))])

M("m9", "BUILD & TEST", "构建与测试：三个仓库怎么编、怎么验",
  "NCCL 用 make/CMake 生成海量特化 kernel；驱动模块必须对着目标内核头文件编；gdrcopy 分用户态库+内核模块两截。测试手段从 nccl-tests 到 UVM 自带 selftest 各不相同。",
  "像三种厨房：NCCL 是「中央厨房」（一次备齐所有菜式的半成品=特化 kernel）；驱动是「现场装修」（必须量你家的墙=内核版本）；gdrcopy 是「前店后厂」（库+驱动配套）。",
  "NCCL：make src.build（device/generate.py 生成 kernel 实例）；驱动：make modules（kernel-open 对着 /lib/modules/$(uname -r)/build 编，src/nvidia 是 OS 无关核心）；gdrcopy：make lib + make driver。",
  [dict(t="p", x="<b>NCCL 构建</b>：src/device/generate.py 按 algo×proto×dtype×redop 组合生成 .cu 实例（这是编译慢的根源）；makefiles/version.mk 定版本 2.32.7。产物 libnccl.so 通过 libnccl.map 控制导出符号。" + R("nccl", "ncclAllReduce")),
   dict(t="p", x="<b>驱动构建</b>：README 明确 kernel-open 是「kernel interface layer」必须对目标内核编译；conftest.sh 做内核特性探测（几百个编译小测试决定宏开关）。产物 nvidia.ko/nvidia-uvm.ko/nvidia-modeset.ko/nvidia-drm.ko/nvidia-peermem.ko。" + R("drv", "readme_layout") + " · " + R("drv", "readme_gsp")),
   dict(t="p", x="<b>UVM 自测</b>：uvm.c 里有 tools 接口（uvm_tools_init.c），配合 CUDA 侧测试可注入故障/读内部状态；nv-kthread-q-selftest.c 是内核线程队列自测。驱动仓库还有 kernel-open/nvidia-uvm/*_test.c 一族单元测试。" + R("drv", "uvm_init")),
   dict(t="note", kind="comment", x="gdrcopy README 原话：<i>“On gdr_open(), GDRCopy tries gdrdrv first. If gdrdrv is not installed or [unsupported]… falls back to the dma-buf backend”</i>——2.x 起支持无 gdrdrv 的 dma-buf 后端，测试两条路径都要覆盖。" + R("gdr", "gdr_open"))],
  [dict(loc="nccl/" + "makefiles/version.mk:1", what="版本定义"),
   dict(loc="nccl/" + "src/device/generate.py:1", what="kernel 实例生成器"),
   dict(loc=R("drv", "readme_layout"), what="驱动目录/构建说明"),
   dict(loc=R("gdr", "gdr_open"), what="gdrcopy 后端选择"),
   dict(loc=R("drv", "uvm_init"), what="UVM 初始化（含 tools）")],
  [dict(name="NVreg_OpenRmEnableUnsupportedGpus", default="1", note="开源 RM 允许非官方支持 GPU（消费卡）", loc="drv/" + nvreg("NVreg_OpenRmEnableUnsupportedGpus")["loc"]),
   dict(name="GDRCOPY_USE_DMABUF_MMAP", default="未设", note="强制 gdrcopy 走 dma-buf 后端", loc=R("gdr", "gdr_open")),
   dict(name="NCCL_DMABUF_ENABLE", default="1", note="NCCL 显存注册走 dma-buf 路径", loc="nccl/" + param("NCCL_DMABUF_ENABLE")["loc"])],
  ["NCCL：git clone → make -j src.build → libnccl.so（CUDA_HOME 指定工具链）",
   "驱动：make modules -j → insmod nvidia.ko → nvidia-uvm.ko（需配套 GSP 固件与闭源用户态）",
   "gdrcopy：make lib && make driver → insmod gdrdrv → sanity/apiperf 测试",
   "验证：nccl-tests 的 all_reduce_perf 扫消息大小；UVM 用 CUDA managed memory 样例"],
  [dict(t="p", x="<b>为什么驱动要 conftest 而不是版本号判断？</b>发行版内核大量回移补丁，版本号不可靠；直接编译探测「这个内核有没有这个符号/结构体字段」才准确。这是 out-of-tree 模块的标准生存术（机制见 kernel-open/conftest.sh）。"),
   dict(t="p", x="<b>为什么 NCCL 编译那么慢？</b>模板组合爆炸：7 算法×3 协议×十余数据类型×多种归约×多架构，generate.py 生成数百个编译单元。换来的是热路径零分支——编译时间换运行时间。")],
  [dict(wrong="「开源驱动可以配任意版本 CUDA」", right="README 要求 GSP 固件与用户态组件必须同版本（620.85.02）；混版直接初始化失败。", loc=R("drv", "readme_gsp")),
   dict(wrong="「nvidia-uvm 可以单独用」", right="UVM 依赖 nvidia.ko 的 RM 接口（nv_uvm_interface），必须先加载主模块。", loc=R("drv", "uvm_init")),
   dict(wrong="「gdrcopy 必须装内核模块」", right="2.x 支持 dma-buf 后端免 gdrdrv；但性能/语义有差异（README Behavior differences 一节）。", loc=R("gdr", "gdr_open"))])

# ============================================================
# 数据结构浏览器：字段从扫描结果取
# ============================================================
STRUCT_NOTES = {
    "ncclComm": "通信器的「总账本」：rank/拓扑/图/通道/proxy 全挂在上面。198 个字段只展示与主流程相关的。",
    "ncclChannel": "一条并行流水线：ring/tree/nvls 三种编排各存一份邻居关系，peers 指向连接。",
    "ncclConnInfo": "一条连接的数据面：三协议缓冲、head/tail 计数器、GPU↔proxy 的 connFifo。",
    "ncclProxyOp": "一次网络搬运的「工单」：字节数/步数/chunk/协议算法，proxy 照单执行。",
    "ncclProxyArgs": "proxy 执行中的工单状态：子请求数组+进度函数+共享缓冲槽。",
    "ncclProxyOpsPool": "跨进程共享内存工单池：用户线程投递，proxy 线程消费。",
    "ncclPeerInfo": "每个 rank 的「名片」：busId/hostHash/gdrSupport，选路决策的原料。",
    "ncclTransport": "传输插件接口：canConnect + send/recv 两组函数指针，四种传输同构。",
    "ncclDevWorkColl": "下发给 GPU 的工作描述符：通道范围/warp 数/CBD 切分，16B 对齐。",
    "uvm_va_space_struct": "UVM 的「进程地址空间账本」：range 树+GPU 注册表+ peer 位图。",
    "uvm_va_block_struct": "2MB 管理块：resident 位图记录哪些处理器有副本，是迁移的记账单位。",
    "uvm_gpu_struct": "UVM 视角的 GPU：parent/uuid/引用计数/通道管理。",
    "nvidia_stack_s": "RM 专用栈：ioctl 进来切换到这块 12KB 栈，防内核栈溢出。",
    "RsResource": "resserv 资源基类：所有 RM 对象的公共底座（NVOC 生成）。",
    "nvidia_p2p_page_table": "pin 显存返回的 BAR1 物理页表：网卡 DMA 的地址来源。",
}
STRUCT_PICK = {
    "ncclComm": ["rank", "nRanks", "cudaDev", "nvmlDev", "busId", "compCap", "topo", "channels[MAXCHANNELS]",
                 "graphs[NCCL_NUM_ALGORITHMS]", "nChannels", "bootstrap", "proxyState", "connectSend", "connectRecv",
                 "commHash", "magic", "cuMemSupport", "MNNVL"],
    "ncclChannel": ["peers", "devPeers", "ring", "tree", "collnetChain", "collnetDirect", "nvls", "id", "workFifoProduced"],
    "ncclConnInfo": None,
    "ncclProxyOp": ["connection", "nbytes", "opCount", "nsteps", "chunkSize", "sliceSize", "channelId", "protocol",
                    "algorithm", "pattern", "sendbuff", "recvbuff"],
    "ncclProxyArgs": ["subs[NCCL_PROXY_MAX_SUBS]", "progress", "nsubs", "done", "opCount", "chunkSize", "protocol",
                      "algorithm", "state", "sharedBuff[NCCL_STEPS]", "nChannels"],
    "ncclProxyOpsPool": None,
    "ncclPeerInfo": ["rank", "cudaDev", "nvmlDev", "gdrSupport", "hostHash", "pidHash", "shmDev", "busId",
                     "cudaCompCap", "cuMemSupport", "fabricInfo"],
    "ncclTransport": None,
    "ncclDevWorkColl": None,
    "uvm_va_space_struct": ["registered_gpus", "lock", "va_range_tree", "mapping", "enabled_peers", "can_access[UVM_ID_MAX_PROCESSORS]"],
    "uvm_va_block_struct": ["kref", "lock", "managed_range", "start", "end", "resident", "mapped", "cpu", "gpus"],
    "uvm_gpu_struct": ["parent", "uuid", "name", "retained_count", "gpu_kref"],
    "nvidia_stack_s": None,
    "RsResource": ["pResourceRef", "bConstructed", "pClient", "hClient", "internalResourceId"],
    "nvidia_p2p_page_table": None,
}

structs = []
for s in FACTS["ncclStructs"] + FACTS["drvStructs"]:
    name = s["type"]
    pick = STRUCT_PICK.get(name)
    fields = s["fields"]
    if pick:
        byname = {f["name"]: f for f in fields}
        sel = [byname[n] for n in pick if n in byname]
        if sel:
            fields = sel
    repo = "nccl" if s in FACTS["ncclStructs"] else "drv"
    structs.append({"type": name, "loc": PREFIX[repo] + s["loc"],
                    "note": STRUCT_NOTES.get(name, ""),
                    "fields": fields})

# ============================================================
# 参数手册
# ============================================================
criteria = [
    dict(k="影响大（I=3）", x="改变数据路径或正确性：选错传输/协议/网卡，性能差数倍甚至 hang。"),
    dict(k="常调（F=3）", x="生产集群几乎必调：DEBUG、SOCKET_IFNAME、IB_HCA、IB_TC、ALGO/PROTO 基准测试。"),
    dict(k="易误解（T）", x="名字或默认值与直觉不符：-2 不是负数配置、IB_TIMEOUT 是指数、NVLS_ENABLE=2 是自动。"),
]

params_curated = [
    DP("NCCL_DEBUG", "日志级别。排障第一开关；INFO 只打初始化与异常，热路径无开销。", "日志", 2, 3),
    DP("NCCL_DEBUG_SUBSYS", "子系统位掩码：INIT/GRAPH/TUNING/NET/ENV…默认只含 INIT|BOOTSTRAP|ENV。", "日志", 2, 3),
    P("NCCL_SOCKET_IFNAME", "bootstrap TCP 网卡选择（前缀匹配，^排除）。多网卡/docker 桥环境 hang 的头号解药。", "引导", 3, 3, True),
    P("NCCL_IB_HCA", "IB 网卡白名单（=精确匹配，^排除）。多轨机器指定 rail 网卡必调。", "IB", 3, 3),
    DP("NCCL_IB_GID_INDEX", "RoCE GID 索引。AUTO=自动探测（旧版 -1 同义）；RoCEv2 环境选错 GID 直接不通。", "IB", 3, 2, True),
    DP("NCCL_IB_TIMEOUT", "verbs 超时指数：4.096us×2^t。默认 20≈4.3s；0 或 ≥32 反而无限。千卡常调 22。", "IB", 3, 2, True),
    DP("NCCL_IB_RETRY_CNT", "IB 重传次数 0-7，默认 7。与 TIMEOUT 共同决定「多久报网络错」。", "IB", 2, 2),
    DP("NCCL_IB_TC", "Traffic Class（DSCP）。AUTO=按网络类型自动；RoCE 无损网络 QoS 关键。", "IB", 3, 3, True),
    DP("NCCL_IB_SL", "Service Level。AUTO 自动；IB 子网 QoS 用。", "IB", 2, 2),
    DP("NCCL_IB_QPS_PER_CONNECTION", "每连接 QP 数。>1 配合自适应路由可分散流量（多路径）。", "IB", 2, 2),
    P("NCCL_IB_ADAPTIVE_ROUTING", "-2=按网络自动（IB 默认开、RoCE 默认关，推断自参数语义与文档）。", "IB", 2, 2, True),
    P("NCCL_IB_PCI_RELAXED_ORDERING", "2=自动。PCIe RO 提升 GDR 写带宽（尤其跨 root）；虚拟机里常需显式开。", "IB", 2, 2, True),
    P("NCCL_IB_DISABLE", "1=禁用 IB 退回 socket。排障对照用，生产别开。", "IB", 3, 2),
    LP("NCCL_NET_GDR_LEVEL", "GDR 最大距离（默认 PXB）。字符串 LOC/NVL/PIX/PXB/PHB/SYS 或旧式数字。跨 root 强开常更慢。", "GDR", 3, 2, True),
    P("NCCL_NET_GDR_READ", "-2=自动：pre-Ampere 且无 NVLink 时禁 GDR read（发送方向）。", "GDR", 2, 1, True),
    DP("NCCL_GDR_FLUSH_DISABLE", "关掉收端 flush RDMA_READ。除非平台保证写序，否则有数据一致性风险。", "GDR", 3, 1, True),
    P("NCCL_DMABUF_ENABLE", "1=允许 dma-buf 注册显存（需内核+驱动支持）。peermem 的现代替代。", "GDR", 2, 2),
    LP("NCCL_P2P_DISABLE", "1=禁 P2P（经 ncclGetLevel 读）。禁后同机走 SHM/NET，带宽大跌；排障对照用。", "P2P", 3, 2),
    LP("NCCL_P2P_LEVEL", "P2P 允许的最大距离（默认按拓扑自动）。NVL/PIX/PXB/SYS…；虚拟机里常被迫 SYS。", "P2P", 3, 2, True),
    P("NCCL_SHM_DISABLE", "1=禁主机共享内存中转。P2P 不通又禁 SHM 就只剩 NET。", "SHM", 2, 1),
    P("NCCL_ALGO", "强制算法：Ring/Tree/NVLS/NVLSTree/CollNet…（可逗号列表）。基准测试与规避 bug 用。", "调优", 3, 3),
    P("NCCL_PROTO", "强制协议：LL/LL128/Simple。小消息延迟测试 LL，带宽测试 Simple。", "调优", 3, 3),
    P("NCCL_NTHREADS", "-2=自动（Simple 512）。须 32 倍数、上限 512（Simple）。改大不一定快。", "调优", 2, 2, True),
    P("NCCL_MIN_NCHANNELS", "-2=自动。抬高强制多 SM；与 MAX 一起夹逼配额。", "调优", 2, 2),
    P("NCCL_MAX_NCHANNELS", "-2=自动，硬顶 64。压低给计算留 SM。", "调优", 2, 2),
    P("NCCL_BUFFSIZE", "-2=默认 4MiB（Simple 每连接）。显存占用=连接数×它。", "调优", 2, 2, True),
    P("NCCL_NVLS_ENABLE", "2=自动（有 NVSwitch+组播支持才开）。0 关 1 强开。", "NVLS", 2, 2, True),
    P("NCCL_PXN_DISABLE", "0=启用 PXN（借邻居 GPU 网卡出网）。网络插件 v4 自动禁。", "网络", 2, 1),
    P("NCCL_CROSS_NIC", "2=自动：环两端是否允许不同网卡。多轨拓扑一致性相关。", "网络", 2, 1, True),
    P("NCCL_COLLNET_ENABLE", "未设=自动探测 SHARP。需 collnet 插件+交换机支持。", "网络", 2, 1),
    P("NCCL_GDRCOPY_ENABLE", "0=默认关。开后 CPU 经 gdrcopy 直写 GPU FIFO，小消息延迟改善。", "延迟", 2, 2),
    P("NCCL_LAUNCH_MODE", "GROUP/Parallel（默认 Parallel）。老式多 comm 同卡 launch 顺序问题的开关。", "调优", 1, 1, True),
    P("NCCL_TOPO_FILE", "直接加载 XML 拓扑跳过探测。容器/VM 拓扑失真时的逃生门。", "拓扑", 3, 2),
    P("NCCL_GRAPH_DUMP_FILE", "导出搜索出的环/树 XML。分析「为什么这么绕」。", "拓扑", 1, 2),
    P("NCCL_MEM_SYNC_DOMAIN", "默认 Remote 域。sm90+ 通信 kernel 内存同步域隔离。", "调优", 2, 1),
    P("NCCL_RUNTIME_CONNECT", "1=运行期按需建链。大 comm 省初始化时间。", "初始化", 2, 1),
    P("NCCL_COMM_BLOCKING", "未设=随 config。阻塞语义下错误立即返回而非异步查询。", "初始化", 2, 1),
    P("NCCL_PROXY_DUMP_SIGNAL", "-1=关。设信号号后 kill -SIG 可 dump proxy 状态，hang 排查利器。", "排障", 2, 1),
    DP("NCCL_PARAM_DUMP_ALL", "true=启动时 dump 全部参数（值+来源+默认）。2.32 新参数系统的自检入口。", "排障", 1, 2),
    NV("NVreg_EnableGpuFirmware", "GSP 固件开关。0x12=默认策略+允许回退；开源驱动必须 GSP 模式。", 3, 2, True,
       resolve="0x12（mode=2 默认策略 + 0x10 允许回退）"),
    NV("NVreg_EnableMSI", "MSI 中断。默认 1；老平台兼容问题才关。", 2, 1),
    NV("NVreg_DeviceFileMode", "/dev/nvidia* 权限。默认 0666。", 2, 1),
    NV("NVreg_PreserveVideoMemoryAllocations", "休眠时保留显存。默认 2=AUTO。", 1, 1, resolve="2（AUTO）"),
    NV("NVreg_EnableResizableBar", "PCIe BAR 重缩放。默认 0；大 BAR 平台可开。", 2, 1),
    NV("NVreg_RegistryDwords", "字符串注册表：\"Key=Val;Key2=Val2\"。EnableGpuFirmware 等可从此传。", 2, 2),
    UV("uvm_perf_prefetch_enable", "缺页预取启发式开关。默认 1。", 2, 1),
    UV("uvm_perf_prefetch_threshold", "块内驻留比例达阈值触发预取。默认 51%。", 2, 1, resolve="51（%）"),
    UV("uvm_perf_thrashing_enable", "CPU/GPU 乒乓迁移抑制。默认 1。", 2, 1),
    UV("uvm_global_oversubscription", "允许显存超卖（换出到主机）。默认 1。", 2, 1),
    UV("uvm_disable_hmm", "强制关 HMM（普通 malloc 内存 GPU 直达）。默认 false=能开则开。", 2, 1),
    UV("uvm_perf_fault_batch_count", "每批服务缺页数。默认 256。", 1, 1, resolve="256"),
    UV("uvm_channel_num_gpfifo_entries", "UVM 内部通道 GPFIFO 深度。默认 1024。", 1, 1, resolve="1024"),
]

# 全量表（脚本抓取）
all_nccl_params = sorted(
    [dict(n=p["env"], d=p["default"], loc="nccl/" + p["loc"], kind="NCCL_PARAM") for p in FACTS["ncclParams"]] +
    [dict(n=p["env"], d=p["default"], loc="nccl/" + p["loc"], kind="DEFINE_NCCL_PARAM") for p in FACTS["ncclDefineParams"]],
    key=lambda x: x["n"])
all_nvreg = [dict(n=p["name"], d=p["default"], loc="drv/" + p["loc"]) for p in FACTS["nvreg"]]
all_uvm = [dict(n=p["name"], d=p["default"], loc="drv/" + p["loc"]) for p in FACTS["uvmParams"]]
getenv_list = [dict(n=g["env"], loc="nccl/" + g["loc"]) for g in FACTS["ncclGetenv"]]

# ============================================================
# 硬件层事实（官方文档/博客，标注来源）
# ============================================================
hw_facts = [
    dict(k="H100 SXM", v="80GB HBM3，显存带宽 ~3.35TB/s；NVLink4 每 GPU 18 link×50GB/s=900GB/s 双向总带宽", src="NVIDIA H100  datasheet（nvidia.com/h100）", c="官方文档"),
    dict(k="H200", v="141GB HBM3e，~4.8TB/s；NVLink 同 H100 900GB/s", src="NVIDIA H200 datasheet", c="官方文档"),
    dict(k="B200 / GB200", v="192GB HBM3e，~8TB/s；NVLink5 每 GPU 1.8TB/s（2×H100）", src="NVIDIA Blackwell 架构页", c="官方文档"),
    dict(k="NVSwitch", v="第三代（Hopper）64 端口 NVLink4；第四代（Blackwell）支持 NVL72：72 GPU 单一 NVLink 域，交换机内 SHARP 归约（NVLS）", src="NVIDIA NVLink/NVSwitch 页", c="官方文档"),
    dict(k="PCIe Gen5 x16", v="~64GB/s 单向——与 NVLink 900GB/s 差一个数量级，这就是「机内 NVLink、机间 IB」的算术依据", src="PCI-SIG 规范", c="官方文档"),
    dict(k="MIG", v="A100/H100 最多 7 实例；GPU Instance（显存+SM 切片）内再分 Compute Instance。硬隔离，与 HAMi 软限互补", src="NVIDIA MIG 用户指南", c="官方文档"),
    dict(k="GSP", v="GPU System Processor：板上 RISC-V 核跑签名固件承载 RM。源码旁证：crashcat 报告直接 dump「RISC-V CSR/GPR State」", src="drv/src/nvidia/src/libraries/crashcat/v1/crashcat_report_v1.c:361", c="源码明确"),
    dict(k="IB NDR/XDR", v="NDR 400Gb/s（ConnectX-7/Quantum-2），XDR 800Gb/s（ConnectX-8）；SHARPv3/v4 在交换机内做归约（CollNet 的硬件底座）", src="NVIDIA Networking 文档", c="官方文档"),
    dict(k="GPUDirect 家族", v="P2P=GPU 间直访；RDMA=网卡直访显存；Storage=存储直访显存。三者共用 BAR1 映射机制", src="NVIDIA GPUDirect 文档 + gdrcopy README", c="官方文档"),
]

# ============================================================
# 术语表
# ============================================================
glossary = [
    dict(en="SM (Streaming Multiprocessor)", cn="流式多处理器", x="GPU 的计算单元，H100 有 132 个。NCCL kernel 的每个 block 占一个 SM 的槽位。"),
    dict(en="HBM (High Bandwidth Memory)", cn="高带宽显存", x="堆叠在 GPU 封装内的 DRAM，H100 3.35TB/s。所有通信的起点/终点。"),
    dict(en="NVLink", cn="NV 高速互联", x="GPU 间点对点直连，H100 每卡 900GB/s 总带宽，远超 PCIe。"),
    dict(en="NVSwitch", cn="NV 交换芯片", x="让 8/72 卡全互联的交换机，第四代支持 SHARP 在网归约（NVLS）。"),
    dict(en="NVLS (NVLink SHARP)", cn="NVLink 在网归约", x="multimem 指令+NVSwitch 硬件加法，AllReduce 每卡只发收一份。"),
    dict(en="MIG (Multi-Instance GPU)", cn="多实例 GPU", x="硬件级切分（最多 7 份），与 vGPU 软限不同层面。"),
    dict(en="GSP (GPU System Processor)", cn="GPU 系统处理器", x="板上 RISC-V 核，跑 GSP-RM 固件；开源驱动把物理层 RM 逻辑留在固件里。"),
    dict(en="RM (Resource Manager)", cn="资源管理器", x="驱动核心：管理 GPU 对象/显存/通道。CPU 侧 KernelXxx + GSP 侧物理 RM。"),
    dict(en="UVM (Unified Virtual Memory)", cn="统一虚拟内存", x="cudaMallocManaged 的底座：CPU/GPU 同址，缺页自动迁移。2MB block 记账。"),
    dict(en="HMM (Heterogeneous Memory Management)", cn="异构内存管理", x="Linux 内核机制，让普通 malloc 内存也能被 GPU 缺页访问（uvm_hmm.c）。"),
    dict(en="BAR1", cn="PCIe 基址寄存器 1", x="GPU 显存暴露给 PCIe 的窗口；GDRCopy/peermem 的物理地址都来自这里。"),
    dict(en="GPUDirect RDMA", cn="GPU 直连 RDMA", x="网卡直接 DMA 显存，绕开 CPU 内存。需 peermem 或 dma-buf。"),
    dict(en="peermem (nvidia-peermem)", cn="对等内存模块", x="向 ib_core 注册显存 pin/map 回调的桥接模块。"),
    dict(en="dma-buf", cn="DMA 缓冲共享", x="内核标准缓冲共享框架；NCCL/ gdrcopy 的新路径，免 peermem。"),
    dict(en="QP (Queue Pair)", cn="队列对", x="IB 的连接端点：发送队列+接收队列。RC QP 可靠有序。"),
    dict(en="WQE / post_send", cn="工作请求", x="往 QP 里投递的「运单」，RDMA_WRITE/READ 是操作码。"),
    dict(en="GID / RoCE", cn="全局标识 / RDMA over Ethernet", x="RoCE 用 GID 索引选地址；选错不通是经典坑。"),
    dict(en="SHARP / CollNet", cn="在网归约", x="IB 交换机内做加法；NCCL 经 collnet 插件使用。"),
    dict(en="PXN", cn="借道出网", x="GPU 经 NVLink 借邻居 GPU 的网卡出网，保证 rail-local。"),
    dict(en="Rail", cn="轨道", x="多网卡集群里「第 i 张网卡」组成的独立交换平面。"),
    dict(en="rank / comm", cn="秩 / 通信域", x="rank=通信域内逻辑编号；comm=一次集合通信的会话上下文。"),
    dict(en="channel", cn="通道", x="一条并行流水线=一个 GPU block+一组连接。最多 64。"),
    dict(en="Ring / Tree", cn="环 / 树算法", x="Ring 带宽最优（2(k-1) 步），Tree 延迟优（log k）。"),
    dict(en="LL / LL128 / Simple", cn="三协议", x="LL=8B 数据+8B flag；LL128=120B+8B；Simple=head/tail 计数器+大缓冲。"),
    dict(en="proxy", cn="代理线程", x="每 rank 的 CPU 线程：Service 建链、Progress 搬网络数据。"),
    dict(en="connFifo", cn="连接 FIFO", x="GPU↔proxy 的共享内存槽位队列（size/offset/mode）。"),
    dict(en="bootstrap", cn="引导", x="TCP 环带外网：交换 peerInfo/建链元数据，完成后静默。"),
    dict(en="ioctl / escape", cn="设备控制调用", x="用户态进驱动的门；NVIDIA 用自定义 escape 号（0x2B ALLOC 等）。"),
    dict(en="resserv / NVOC", cn="资源服务器 / NV 对象系统", x="RM 的对象框架：句柄树+构造/析构+RTTI（代码生成）。"),
    dict(en="RAS", cn="可靠性观测子系统", x="2.32 新增：进程内线程+本地 socket 组成健康观测网。"),
    dict(en="MNNVL", cn="多节点 NVLink", x="GB200 NVL72 类机型：NVLink 域跨节点，NCCL 按 fabric 信息识别。"),
    dict(en="GIN", cn="GPU 发起网络", x="2.32 新框架（gin/）：GPU 侧直接发起网络操作的设备 API 底座。"),
    dict(en="symmetric memory", cn="对称内存", x="各 rank 同布局注册的缓冲，启用专用对称 kernel（sym_kernels）。"),
    dict(en="CBD", cn="连续字节分布", x="channel 间按字节连续切分（首尾 channel 尺寸不同），ncclCollCbdPart。"),
    dict(en="Xid", cn="NVIDIA 错误码", x="dmesg 里 NVRM Xid 事件，掉卡/ECC/页错误的诊断入口。"),
]

# ============================================================
# 自检清单
# ============================================================
checklist = [
    dict(i="NCCL 初始化用 TCP bootstrap 环交换 peerInfo，两次 AllGather", c="源码支撑", loc=R("nccl", "bootstrapInit") + " " + R("nccl", "initTransportsRank"), n="注释明说 2 AllGathers；变量名 AllGather1/3 为历史编号"),
    dict(i="拓扑来自 /sys PCIe + NVML NVLink，可被 NCCL_TOPO_FILE 覆盖", c="源码支撑", loc=R("nccl", "ncclTopoGetSystem"), n="xmlTopoFile 分支与默认路径 /var/run/nvidia-topologyd/virtualTopology.xml 均在函数内"),
    dict(i="Ring/Tree 由带宽度约束的回溯搜索产生", c="源码支撑", loc=R("nccl", "ncclTopoCompute") + " " + R("nccl", "ncclTopoSearchRec"), n="速度档位递减重试结构可读"),
    dict(i="传输优先级 P2P>SHM>NET>CollNet", c="源码支撑", loc=R("nccl", "ncclTransports"), n="数组顺序+selectTransport 循环"),
    dict(i="同机 P2P 不通走 SHM，需同 hostHash 且同 shmDev", c="源码支撑", loc=R("nccl", "shmCanConnect"), n="两个 if 直接可读"),
    dict(i="ncclAllReduce 仅入队，group 结束才 launch", c="源码支撑", loc=R("nccl", "taskAppend") + " " + R("nccl", "ncclEnqueueCheck"), n="EnqueueCheck 内含隐式 GroupStart/End"),
    dict(i="算法×协议由成本模型 time=lat+bytes/bw 选最小", c="源码支撑", loc=R("nccl", "tuningGetTime") + " " + R("nccl", "costModelDefaults"), n="常数表含 Volta→Rubin 各代"),
    dict(i="一个 kernel 管全部 channel，blockIdx→channelId 位图映射", c="源码支撑", loc=R("nccl", "ncclKernelMain"), n="channelMask popcount 映射可读"),
    dict(i="Ring AllReduce = reduce-scatter(k-1 步)+allgather(k-1 步)", c="源码支撑", loc=R("nccl", "runRing"), n="五段循环与注释 step 0/k-2/k-1 对应"),
    dict(i="Simple 协议 GPU/proxy 经 head/tail+connFifo 同步，8 槽流水", c="源码支撑", loc=R("nccl", "primsWaitPeer") + " " + R("nccl", "connFifo") + " " + R("nccl", "ncclSteps"), n="NCCL_STEPS=8"),
    dict(i="LL 行=16B{data,flag,data,flag}，flag 在数据后", c="源码支撑", loc=R("nccl", "llLine") + " " + R("nccl", "llLineComment"), n="注释原话已引"),
    dict(i="LL128 行=128B，15/16 数据；仅 NVLink/近 PCIe 启用", c="源码支撑", loc=R("nccl", "ll128LineSize") + " nccl/src/tuning/cost_model.cc:130", n="启用条件在 cost_model.cc 的 LL128 支持判定"),
    dict(i="NVLS 用 cuMulticastCreate+multimem.ld_reduce，归约在 NVSwitch", c="源码支撑", loc=R("nccl", "cuMulticastCreate") + " " + R("nccl", "multimemLdReduce"), n="「归约发生在 switch 硬件」为注释+指令语义；具体流量收益数字为推断"),
    dict(i="PXN=经中间 GPU 借网卡出网，rail-local", c="注释说明", loc=R("nccl", "pathPXNd"), n="graph.h 注释原话已引"),
    dict(i="GDR 判定：双方支持+距离≤PXB（默认）+读方向 pre-Ampere 限制", c="源码支撑", loc=R("nccl", "ncclTopoCheckGdr") + " " + R("nccl", "gdrReadPreAmpere"), n="netGdrLevel=PATH_PXB 默认值在函数内"),
    dict(i="收端 flush 用 RDMA_READ 保 PCIe posted write 落地", c="源码支撑", loc=R("nccl", "ibIflush") + " " + R("nccl", "ibFlushRead"), n="「为什么需要 flush」的 PCIe 语义解释为推断+社区共识"),
    dict(i="IB 建链带外 socket 换 QP 信息，INIT→RTR→RTS", c="源码支撑", loc=R("nccl", "ncclIbConnect") + " " + R("nccl", "ibRtrQp"), n="modify_qp attrMask 序列可读"),
    dict(i="显存注册走 peermem 或 dma-buf；探测用 dummy reg_dmabuf_mr", c="源码支撑", loc=R("nccl", "ibGdrSupport") + " " + R("nccl", "ibDmaBufProbe"), n="读 /sys/module/nvidia_peermem/version"),
    dict(i="驱动 ioctl：nvidia_ioctl→rm_ioctl→RmIoctl→Nv04Alloc/Control", c="源码支撑", loc=R("drv", "nvidia_ioctl") + " " + R("drv", "rm_ioctl") + " " + R("drv", "RmIoctl"), n="全链函数名行号已验"),
    dict(i="GSP 模式物理层控制经 rpcRmApiControl_GSP→消息队列 RPC", c="源码支撑", loc=R("drv", "rpcGspAssign") + " " + R("drv", "GspMsgQueueSendCommand"), n="MCTP 封装+CC 加密分支可读"),
    dict(i="GSP 是 RISC-V 核", c="源码支撑", loc="drv/src/nvidia/src/libraries/crashcat/v1/crashcat_report_v1.c:361", n="crashcat dump RISC-V CSR/GPR；「Turing 引入」为官方文档说法，未在本源码确认"),
    dict(i="RM 对象=resserv 句柄树，父毁子随", c="源码支撑", loc=R("drv", "serverAllocResource") + " drv/src/nvidia/src/kernel/rmapi/alloc_free.c:1560", n="serverFreeResourceTree 调用可读"),
    dict(i="NVreg 宏展开=static NvU32+module_param(int,0444)", c="源码支撑", loc=R("drv", "NV_DEFINE_REG_ENTRY_macro") + " " + R("drv", "NV_MODULE_PARAMETER_macro"), n="nv-linux.h:526 原样"),
    dict(i="RM 用独立 12KB 栈（x86_64），rbp 切换", c="源码支撑", loc=R("drv", "nv_stack_size") + " " + R("drv", "rm_runtime_asm"), n="NV_STACK_SIZE=3 页；非 x86_64 为 2 页（条件编译）"),
    dict(i="UVM 缺页：top half 调度 bottom half→fetch→preprocess→service→va_block", c="源码支撑", loc=R("drv", "uvm_isr_top_half") + " " + R("drv", "uvm_service_faults") + " " + R("drv", "uvm_block_service"), n="全链行号已验"),
    dict(i="UVM 管理粒度 2MB block，匹配 Turing 大页且不跨 PDE", c="注释说明", loc=R("drv", "uvm_block_rationale") + " " + R("drv", "uvm_va_block_bits"), n="注释原话三条理由"),
    dict(i="UVM 预取阈值 51%、thrashing 抑制默认开", c="源码支撑", loc=R("drv", "uvm_prefetch_threshold") + " " + R("drv", "uvm_thrashing_default"), n="module_param 默认值"),
    dict(i="HMM 让普通内存 GPU 直达，migrate_vma_setup 集成", c="源码支撑", loc=R("drv", "uvm_hmm_comment") + " " + R("drv", "uvm_hmm_migrate_vma"), n="uvm_disable_hmm 默认 false"),
    dict(i="peermem 向 ib_core 注册 client；GPU 页 64KB 对齐", c="源码支撑", loc=R("drv", "peermem_reg") + " " + R("drv", "peermem_gpu_page") + " " + R("drv", "p2p_api_doc"), n="nv-p2p.h 注释原话"),
    dict(i="nvidia_p2p_get_pages 只支持 pinned cudaMalloc 显存", c="注释说明", loc=R("drv", "p2p_api_pinned"), n="头文件注释原话"),
    dict(i="gdrcopy：pin→BAR1 页表→mmap WC→SSE/AVX copy+sfence", c="源码支撑", loc=R("gdr", "gdrdrv_pin") + " " + R("gdr", "gdrdrv_wc") + " " + R("gdr", "gdr_sfence"), n="x86 专有驱动走 WC（注释原话）"),
    dict(i="gdrcopy 不支持 managed memory；cudaMemcpy 开销 6-7us", c="注释说明", loc=R("gdr", "readme_managed") + " " + R("gdr", "readme_overhead"), n="README 原话"),
    dict(i="NCCL_PARAM 宏=缓存式 getenv，改环境需重启", c="源码支撑", loc=R("nccl", "NCCL_PARAM_macro") + " " + R("nccl", "ncclLoadParam_macro_body"), n="static cache+atomic 读"),
    dict(i="小消息自动减 channel/线程（nc×nt×阈值）", c="源码支撑", loc=R("nccl", "channelHalving") + " " + R("nccl", "threadThresholds"), n="LL=8/LL128=8/Simple=64"),
    dict(i="H100 900GB/s NVLink、H200 141GB、B200 1.8TB/s", c="注释说明", loc="NVIDIA 官方 datasheet（见 01 节硬件表）", n="非源码事实，来源为官方页面；具体 SKU 差异未逐一核对"),
    dict(i="NVSwitch SHARP 归约的具体流量收益数字", c="推断", loc="—", n="源码只见 multimem 指令与组播对象；收益量级为架构推断"),
    dict(i="GSP 把 RM 搬上 GPU 的动机（安全/开源/贴近硬件）", c="推断", loc=R("drv", "gspRcComment"), n="注释证明部分 RM 在 GSP 执行；动机为推断"),
    dict(i="NCCL 与计算 kernel 的 SM 争抢缓解方案（SM 分区等）", c="未确认", loc="—", n="本仓库未见 SM 分区实现；mem sync domain 是源码内唯一相关机制"),
    dict(i="NCCL 通信优先级/抢占", c="未确认", loc="—", n="未在源码中找到流优先级抢占逻辑"),
    dict(i="IB_ADAPTIVE_ROUTING 的 IB 默认开/RoCE 默认关细节", c="推断", loc="nccl/" + param("NCCL_IB_ADAPTIVE_ROUTING")["loc"], n="-2 自动档的具体策略未逐行核对，标注为推断"),
    dict(i="千卡 bootstrap 秒级耗时", c="推断", loc=R("nccl", "initTransportsRank"), n="O(nranks) 环结构推断，未实测"),
    dict(i="UVM ATS/SVA 与机密计算细节", c="未确认", loc="drv/kernel-open/nvidia-uvm/uvm_ats.c uvm_conf_computing.c", n="文件存在已确认，内部机制本课未展开核对"),
]

# ============================================================
# 装配
# ============================================================
meta = {
    "title": "NVIDIA 全栈源码课",
    "ncclVersion": FACTS["meta"]["nccl"]["version"],
    "ncclHead": FACTS["meta"]["nccl"]["head"],
    "drvVersion": FACTS["meta"]["driver"]["version"],
    "drvHead": FACTS["meta"]["driver"]["head"],
    "gdrHead": FACTS["meta"]["gdrcopy"]["head"],
    "ncclFiles": FACTS["meta"]["nccl"]["files"],
    "ncclLoc": FACTS["meta"]["nccl"]["loc"],
    "rmLoc": FACTS["meta"]["driver"]["rm"]["loc"],
    "uvmLoc": FACTS["meta"]["driver"]["uvm"]["loc"],
    "osLoc": FACTS["meta"]["driver"]["os"]["loc"],
    "stepCount": len(steps),
    "symbolCount": len(refs.USED),
    "paramCount": len(params_curated),
    "allParamCount": len(all_nccl_params),
    "nvregCount": len(all_nvreg),
    "uvmParamCount": len(all_uvm),
    "structCount": len(structs),
    "checkCount": len(checklist),
}

data = {
    "meta": meta,
    "steps": steps,
    "modules": modules,
    "structs": structs,
    "criteria": criteria,
    "params": params_curated,
    "allNcclParams": all_nccl_params,
    "allNvreg": all_nvreg,
    "allUvm": all_uvm,
    "getenv": getenv_list,
    "hwFacts": hw_facts,
    "glossary": glossary,
    "checklist": checklist,
}

with open(OUT, "w", encoding="utf-8") as f:
    f.write("window.NVSTACK = ")
    json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    f.write(";\n")

print(f"OK: {len(steps)} steps, {len(modules)} modules, {len(structs)} structs, "
      f"{len(params_curated)} curated params, {len(all_nccl_params)} nccl params, "
      f"{len(checklist)} checklist items, {len(refs.USED)} verified refs")