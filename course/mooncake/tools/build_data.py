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
from refs import R, L, S, E, G, O, EN, PB, FACTS

OUT = os.path.join(os.path.dirname(__file__), "..", "assets", "data.js")
TE = "mooncake-transfer-engine/"
SRC = TE + "src/"
INC = TE + "include/"
RD = SRC + "transport/rdma_transport/"
ST = "mooncake-store/"
IT = "mooncake-integration/"


def envp(name, note, c, I, F, T=False, d=None):
    """策展环境变量卡：默认值/校验区间来自扫描。"""
    e = E(name)
    default = e["default"] if e["default"] is not None else (d or "(见说明)")
    return {"n": name, "flag": "env", "d": default, "x": note, "c": c,
            "I": I, "F": F, "T": T,
            "checks": e["checks"], "field": e["field"],
            "loc": e["loc"] + (" · " + e["fieldLoc"] if e["fieldLoc"] else "")}


def gp(name, comp, note, c, I, F, T=False):
    """策展 gflags 卡：默认值/help 来自扫描。"""
    g = G(name, comp)
    return {"n": name, "flag": g["flag"], "d": g["default"], "x": note, "c": c,
            "I": I, "F": F, "T": T, "checks": [], "field": None,
            "help": g["help"], "loc": g["loc"]}


# ============================================================
# 主流程 18 步：一块 KV cache，从 Prefill 节点的显存到 Decode 节点的显存
# 准备期（1-8）铺路，传输期（9-18）跑车
# ============================================================
steps = [
    dict(n=1, phase="准备", actor="进程内库", fast=True,
         title="globalConfig()：83 个字段一次性从环境变量定型",
         io="输入: MC_* 环境变量 → 处理: loadGlobalConfig（call_once）→ 输出: 进程级 GlobalConfig 单例",
         why="Mooncake 没有配置文件，Transfer Engine 的全部行为参数走环境变量。globalConfig() 用 std::call_once 保证只加载一次；非法值不崩溃，打 WARNING 后保留默认值。之后所有模块（切片大小、QP 数、worker 数、超时）都读这个单例。这就是「为什么改环境变量必须重启进程」。",
         loc=R("globalConfig") + " · " + R("loadGlobalConfig") + " · " + S("GlobalConfig")),
    dict(n=2, phase="准备", actor="TransferEngine", fast=True,
         title="init：起 RPC 端口，连元数据服务",
         io="输入: metadata_conn_string + local_server_name → 处理: TransferEngineImpl::init → 输出: TransferMetadata + MultiTransport",
         why="init 先解析 local_server_name（ip:port），再选一个可用的本机 TCP 端口做 RPC 通道（新式随机选端口防冲突，范围 15000-17000），把「名字→ip:port」写进元数据服务。conn_string 决定后端：http://、etcd、redis 或 P2PHANDSHAKE（无中心服务，点对点互换元数据）。注意：元数据服务只存「地址簿」，永远不过数据。",
         loc=R("TransferEngineImpl::init") + " · " + L(SRC + "transfer_metadata.cpp", 339, "conn_string == P2PHANDSHAKE") + " · " + E("MC_MIN_RPC_PORT")["loc"]),
    dict(n=3, phase="准备", actor="Topology", fast=False,
         title="拓扑发现：给每块内存列出「近网卡」和「远网卡」",
         io="输入: /sys 的 NUMA/PCIe 信息 + ibv 设备列表 + GPU PCI 地址 → 处理: Topology::discover → 输出: {cpu:0, cuda:0…} → preferred_hca/avail_hca 矩阵",
         why="多网卡机器上，GPU 和网卡之间的 PCIe 距离差异巨大：同 PCIe switch 下的网卡走 GPUDirect 不绕 CPU，跨 NUMA 的网卡要过 QPI/UPI。discover 按 PCIe 路径把网卡分成 preferred（近）和 avail（远）两档。这个矩阵后面会发布给对端——对端选「往你哪张网卡写」也靠它。",
         loc=R("Topology::discover") + " · " + S("TopologyEntry") + " · " + L(SRC + "topology.cpp", 547, 'cpu:')),
    dict(n=4, phase="准备", actor="MultiTransport", fast=True,
         title="装 transport：有 HCA 用 RDMA，没有就 TCP",
         io="输入: 拓扑里的 HCA 列表 + 编译宏 → 处理: installTransport(\"rdma\"/\"tcp\"/…) → 输出: transport_map_",
         why="auto_discover 开启时按构建自动选：发现 RDMA 网卡→RdmaTransport；一张都没有→TcpTransport 兜底；MC_FORCE_TCP 可强制 TCP（无 RDMA 环境调试用）。USE_CUDA/USE_MNNVL 等编译宏决定 NVLink/hip 等设备直连路径是否可选。装哪个 transport，segment 的 protocol 字段就写什么——对端路由靠它。",
         loc=R("MultiTransport::installTransport") + " · " + L(SRC + "transfer_engine_impl.cpp", 243, 'MC_FORCE_TCP') + " · " + L(SRC + "transfer_engine_impl.cpp", 483, "Using RDMA transport")),
    dict(n=5, phase="准备", actor="RdmaTransport", fast=False,
         title="每张网卡一个 RdmaContext：PD + CQ + 2 个 worker 线程",
         io="输入: HCA 列表 → 处理: initializeRdmaResources → RdmaContext::construct → 输出: context_list_（每卡一个）+ WorkerPool",
         why="RdmaContext 封装一张 RNIC 的全部资源：ibv_open_device 打开设备、ibv_alloc_pd 建保护域、建 CQ（数量自动抬到 ≥ workers_per_ctx）。每个 context 配一个 WorkerPool：默认 2 个 transferWorker 线程（忙轮询 post/poll）+ 1 个 monitorWorker（回收端点、熔断恢复）。打开失败的网卡不删槽位——lkey/rkey 数组按 HCA 索引对齐，删了会串位。",
         loc=R("RdmaTransport::initializeRdmaResources") + " · " + L(RD + "rdma_context.cpp", 328, "ibv_alloc_pd") + " · " + L(RD + "worker_pool.cpp", 765, "transferWorker") + " · " + L(RD + "worker_pool.cpp", 767, "monitorWorker")),
    dict(n=6, phase="准备", actor="RdmaTransport", fast=True,
         title="握手守护线程：监听 RPC 端口，等对端来换 QP 号",
         io="输入: RPC 端口 → 处理: startHandshakeDaemon → 注册 onSetupRdmaConnections 回调 → 输出: 被动握手服务",
         why="RDMA RC QP 建链需要双方的 qp_num/gid/lid。Mooncake 用 TCP RPC 做这个「电话交换」：每端监听自己的 RPC 端口，收到 HandShakeDesc 就建本地 QP 并回自己的参数。这一步只是把服务挂上，真正的连接建立发生在第一次传输时（第 13 步）。",
         loc=R("RdmaTransport::startHandshakeDaemon") + " · " + R("TransferMetadata::startHandshakeDaemon") + " · " + S("HandShakeDesc")),
    dict(n=7, phase="准备", actor="应用（vLLM/SGLang）", fast=False,
         title="registerLocalMemory：把 KV 池注册给网卡，发布 rkey",
         io="输入: KV cache 大 buffer 的 addr/length → 处理: 每个 transport 注册 → ibv_reg_mr（GPU 内存走 dma-buf 或 peermem）→ 输出: BufferDesc{lkey[], rkey[]} 发布到元数据",
         why="RDMA 网卡只能读写「注册过」的内存：ibv_reg_mr 把页面 pin 住并建立地址翻译表，返回 lkey（本地钥匙）/rkey（远端钥匙）。GPU 显存注册需要 nvidia-peermem 内核模块或 dma-buf 导出（源码按 /sys/module/nvidia_peermem 是否存在自动选）。注册完把 rkey 数组（每张网卡一个）发布出去，对端才有资格直接读写这块内存。这是「零拷贝」的地基。",
         loc=R("TransferEngineImpl::registerLocalMemory") + " · " + L(RD + "rdma_context.cpp", 897, "ibv_reg_mr") + " · " + L(SRC + "config.cpp", 127, "nvidia_peermem") + " · " + S("BufferDesc")),
    dict(n=8, phase="准备", actor="TransferMetadata", fast=True,
         title="发布 SegmentDesc：名字 → 网卡列表 + buffer 列表 + 拓扑",
         io="输入: 本地设备/缓冲区/拓扑 → 处理: encodeSegmentDesc → 写元数据服务（或等 P2P 拉取）→ 输出: 全网可查的 segment 描述符",
         why="Segment 是「一段可被远端访问的地址空间」的名字（通常是 ip:port）。SegmentDesc 把三样东西打包：devices（每张网卡的 gid/lid）、buffers（每块注册的内存 + rkey 数组）、topology（近远网卡矩阵）。对端拿到它，就知道「你的内存在哪、钥匙是什么、走哪张网卡最快」。控制面到此铺完，接下来数据不经过任何中间服务。",
         loc=S("SegmentDesc") + " · " + R("TransferMetadata::updateLocalSegmentDesc") + " · " + L(SRC + "transfer_metadata.cpp", 569, "encodeSegmentDesc"),
         fastNote="准备期 1-8 步只在进程启动/注册时走一次。传输期 9-18 步每次搬 KV 都走；QP 连接和 segment 缓存命中后，11/13 步的热路径只剩查表。"),
    dict(n=9, phase="传输", actor="Decode 节点", fast=True,
         title="openSegment：按名字拿到对端的「地址簿快照」",
         io="输入: 对端 segment 名（ip:port）→ 处理: getSegmentID → 缓存命中或拉取 SegmentDesc → 输出: SegmentID（本地整数句柄）",
         why="第一次 open 某名字时从元数据服务（或 P2P 握手）拉 SegmentDesc，decode 后缓存进 segment_id_to_desc_map_，分配一个本地自增 ID。之后同名字直接查缓存（metacache 默认开）。注意 SegmentID 是本地编号，不是全局的——两端对同一 segment 的 ID 可以不同。",
         loc=R("TransferEngineImpl::openSegment") + " · " + R("TransferMetadata::getSegmentID") + " · " + R("TransferMetadata::getSegmentDescByName")),
    dict(n=10, phase="传输", actor="调用方", fast=True,
         title="allocateBatchID + 填 TransferRequest：下订单",
         io="输入: batch_size + {opcode=READ, source=本地GPU地址, target_id, target_offset, length} → 处理: new BatchDesc → 输出: BatchID",
         why="BatchID 不是查表句柄——它就是 BatchDesc 指针 reinterpret_cast 成的 uint64（源码注释明说为了热路径省一次 map 查找）。爱指针的读者注意：这意味着 free 之后再用 BatchID 是悬垂指针，框架用 active_completion_callbacks 引用计数防「回调还在读、batch 已被 free」的竞态。TransferRequest 的 source 是本地虚拟地址，target_offset 是对端注册 buffer 内的偏移。",
         loc=R("MultiTransport::allocateBatchID") + " · " + L(INC + "transport/transport.h", 179, "reinterpret_cast<BatchDesc *>(id)") + " · " + S("TransferRequest")),
    dict(n=11, phase="传输", actor="MultiTransport", fast=True,
         title="submitTransfer：按 segment 的 protocol 路由到 transport",
         io="输入: BatchID + requests[] → 处理: selectTransports（查 SegmentDesc.protocol）→ 建 TransferTask → 输出: 按 transport 分组的任务",
         why="每个 request 按目标 segment 声明的 protocol 找 transport：rdma→RdmaTransport，tcp→TcpTransport。多协议 segment（ENABLE_MULTI_PROTOCOL 构建）按固定优先级挑：hylink(5) > hip/maca/musa/shm(4) > cxl(3) > rdma(2) > tcp(1)，同机 GPU IPC 可达才允许 hip。同一目标 segment 的连续 request 复用路由结果，省重复查表。",
         loc=R("MultiTransport::submitTransfer") + " · " + R("MultiTransport::selectTransport") + " · " + L(SRC + "multi_transport.cpp", 1344, '"shm"') + " · " + S("TransferTask")),
    dict(n=12, phase="传输", actor="RdmaTransport", fast=False,
         title="切片：大请求按 64KB 剁成 Slice，每片选一张源网卡",
         io="输入: TransferTask → 处理: SliceLengthCalculator（slice_size=65536，尾部 ≤64K+16K 合并）→ selectDevice 按拓扑选源网卡 → 输出: Slice 链表 + lkey",
         why="不切片的话一个大请求只能走一张网卡；切成 64KB 的片就能撒到多张网卡上并行（多轨 striping）。切片边界还要对齐两端注册 buffer 的边界（src_rem/tgt_rem 取 min）。每片按源地址所在内存（cpu:N / cuda:N）查拓扑矩阵：首选 preferred 列表随机挑一张（负载分摊），重试时轮换到 avail 列表——这就是「拓扑感知 + 多网卡聚合」的实现体。",
         loc=R("RdmaTransport::submitTransferTask") + " · " + S("SliceLengthCalculator") + " · " + L(RD + "rdma_transport.cpp", 1880, "kBlockSize") + " · " + R("Topology::selectDevice") + " · " + S("Slice")),
    dict(n=13, phase="传输", actor="WorkerPool", fast=False,
         title="选对端网卡 + 首次建链：TCP 握手换 QP 号",
         io="输入: Slice（带 target_id/dest_addr）→ 处理: submitPostSend 选 peer 网卡 → 无连接则 sendHandshake（TCP）→ doSetupConnection（QP: RESET→INIT→RTR→RTS）→ 输出: CONNECTED 的 RdmaEndPoint + dest_rkey",
         why="worker 拿到 slice 后先选对端网卡（用对端发布的拓扑，优先与本地网卡同名的「轨道」），从对端 BufferDesc.rkey[device_id] 拿到远端钥匙。第一次向这个「本地网卡×对端网卡」组合传输时，走 TCP RPC 交换 qp_num/gid/lid，各自把 QP 状态机推到 RTS。连接按 peer_nic_path 缓存复用（SIEVE 淘汰算法，默认容量 65536），后续传输不再握手。",
         loc=R("WorkerPool::submitPostSend") + " · " + R("TransferMetadata::sendHandshake") + " · " + R("RdmaEndPoint::setupConnectionsByActive") + " · " + L(RD + "rdma_endpoint.cpp", 496, "ibv_modify_qp") + " · " + L(INC + "config.h", 211, "SIEVE")),
    dict(n=14, phase="传输", actor="RdmaEndPoint", fast=True,
         title="ibv_post_send：READ/WRITE WR 链一次门铃发出去",
         io="输入: slice 列表 → 处理: 按 QP 分桶（默认 2 QP/端点）→ 填 ibv_send_wr{sge, lkey, rkey, remote_addr} → ibv_post_send → 输出: 网卡开始 DMA",
         why="一个端点默认 2 个 QP，slice 均分到 QP 上并行；WR 用链表串起来一次 ibv_post_send 提交（一次门铃写多个 WR，省 MMIO）。wr_id 直接放 Slice 指针——完成时从 CQE 里拿回来就知道是哪片。默认每个 WR 都 SIGNALED；MC_RDMA_SIGNAL_INTERVAL>1 时改「每 N 个信号一次」省 CQE。发送深度受 max_wr=256/QP 和 max_cqe=4096/CQ 双重限制。",
         loc=L(RD + "rdma_endpoint.cpp", 1448, "ibv_post_send") + " · " + L(RD + "rdma_endpoint.cpp", 1426, "IBV_WR_RDMA_READ") + " · " + L(RD + "rdma_endpoint.cpp", 1424, "wr.wr_id") + " · " + E("MC_NUM_QP_PER_EP")["loc"]),
    dict(n=15, phase="传输", actor="RNIC 硬件", fast=False,
         title="单边 RDMA：对端 CPU 全程不知情",
         io="输入: READ/WRITE WR → 处理: 本端网卡 DMA 读本地内存 → 网络 → 对端网卡 DMA 写/读对端内存 → 输出: 数据落位 + CQE",
         why="READ/WRITE 是单边操作（one-sided）：对端网卡凭 rkey 直接访问注册内存，不产生对端 CPU 中断、不消耗对端接收队列——这就是 KV 传输不打扰 Decode 节点推理的原因。GPU 显存间传输时两端都是 GPUDirect RDMA：网卡直接 DMA 显存，不过主机内存。整个路径没有任何 memcpy（注册时页面已 pin）。",
         loc=L(RD + "rdma_endpoint.cpp", 1426, "IBV_WR_RDMA_READ") + " · " + L(INC + "config.h", 71, "never posts a receive") + " · " + L(SRC + "config.cpp", 141, "ibv_reg_mr() fails"),
         fastNote="「零拷贝」的确切含义：数据从源 GPU 显存到目的 GPU 显存只有网卡 DMA，无 CPU 拷贝。前提：两端内存都注册过 + GPUDirect 可用。"),
    dict(n=16, phase="传输", actor="transferWorker", fast=False,
         title="poll CQ：收割完成，markSuccess 原子累加",
         io="输入: CQE（wr_id=Slice*）→ 处理: performPollCq（每次最多 64 个）→ markSuccess：transferred_bytes/success_slice_count 原子加 → 输出: task 计数逼近终态",
         why="worker 线程死循环「performPostSend + performPollCq」，空闲时先忙自旋 100ms（MC_RDMA_WORKER_IDLE_SPIN_US）再挂起等条件变量——热路径无系统调用，冷路径不烧核。完成计数用 __atomic_fetch_add；success+failed==slice_count 时任务终态。同一 peer 的 slice 哈希到固定 worker（postingThreadForPeer），同端点的 post/poll 单线程化，省锁。",
         loc=R("WorkerPool::performPollCq") + " · " + R("WorkerPool::transferWorker") + " · " + L(INC + "transport/transport.h", 319, "__atomic_fetch_add") + " · " + R("RdmaContext::postingThreadForPeer")),
    dict(n=17, phase="传输", actor="失败路径", fast=True,
         title="坏了怎么办：换网卡重试 → 熔断 → 失败上报",
         io="输入: 失败 CQE / 握手超时 → 处理: redispatch（retry_cnt++ 换源/目的网卡）→ 轨道暂停 30s / context 熔断 5s → 输出: 重试成功或 slice markFailed",
         why="三层容错：① slice 级重试（默认 retry_cnt=9），重试时拓扑轮换到别的网卡；② 轨道级熔断——某「本地×对端」网卡路径持续失败就暂停 30s（MC_RDMA_RAIL_PAUSE_SECONDS），期间走别的轨道；③ context 级熔断——本地网卡连续失败暂停 5s 后由 monitorWorker 复活。全部失败才 markFailed，任务终态 FAILED，调用方在 getTransferStatus 看到。",
         loc=R("WorkerPool::redispatch") + " · " + R("WorkerPool::markRailFailed") + " · " + L(RD + "worker_pool.cpp", 1054, "context_pause_ttl_ms") + " · " + E("MC_RETRY_CNT")["loc"] + " · " + E("MC_RDMA_RAIL_PAUSE_SECONDS")["loc"]),
    dict(n=18, phase="传输", actor="调用方", fast=True,
         title="getTransferStatus 轮到 COMPLETED → freeBatchID",
         io="输入: BatchID → 处理: 查 task 计数（可叠加 slice 超时检查）→ 输出: WAITING/COMPLETED/FAILED/TIMEOUT + transferred_bytes",
         why="经典引擎的完成通知是「调用方轮询」：Python transferSync 就是 while 循环查 getTransferStatus（默认 30s + 每 GiB 1s 的总超时）。终态判定就是 success+failed==slice_count 的计数比对。freeBatchID 释放 BatchDesc；若还有在途回调持有 pin，返回 BatchCleanupDeferred 由后台线程延迟回收——不会崩，但 buffer 要等真正回收后才能复用。",
         loc=R("MultiTransport::getTransferStatus") + " · " + R("TransferEnginePy::transferSync") + " · " + L(IT + "transfer_engine/transfer_engine_py.cpp", 1083, "1GiB per second") + " · " + R("MultiTransport::freeBatchID")),
]

# ============================================================
# 九个模块
# ============================================================
modules = [
    # ---------------- m1 架构 ----------------
    dict(id="m1", tag="ARCHITECTURE", title="整体架构：一个库，不是服务",
         lead="Mooncake Transfer Engine 是嵌进 vLLM/SGLang 进程里的 C++ 库。没有独立的 transfer 守护进程——「进程模型」其实是「宿主进程 + 引擎内部线程组」。控制面（元数据）与数据面（RDMA）彻底分离。",
         analogy="把集群想成一个大型图书馆联盟。Transfer Engine 不是快递公司（不搬书的中间商），而是给每个图书馆装的「直邮系统」：书目索引（元数据服务）大家共享，但书（KV cache）从 A 馆书架直接寄到 B 馆书架，不经过任何中转仓库。Master（Store 场景）是索引台管理员，只管登记「哪本书在哪个架子」，从不亲手搬书。",
         definition="Transfer Engine（传输引擎）：进程内库，暴露 Segment（可远端访问的地址空间）与 BatchTransfer（异步批量读写）两个核心抽象。数据面支持 RDMA/TCP/NVLink 等 transport；控制面走 etcd/Redis/HTTP 元数据服务或 P2P 握手。Mooncake Store 在其上加了 Master（控制面）+ Client（数据面）的分布式对象池。",
         purpose=[
             {"t": "p", "x": "Mooncake 定位是 LLM 推理的「通信+存储底座」：PD 分离（Prefill/Decode 拆到不同节点）时 KV cache 要跨节点搬；多实例共享前缀缓存时要有一个全局 KV 池。官方架构文档明确四条设计原则：数据高效可靠移动、控制与数据分离、存储计算弹性池化、按需组合分层。"},
             {"t": "note", "kind": "comment", "x": "架构文档原话：\"Large tensors move directly between the processes that own the source and destination buffers. Control services exchange locations, leases, membership, and cache-index metadata.\"（docs/source/design/architecture.md）"},
             {"t": "ul", "x": [
                 "<b>Transfer Engine</b>：C++ 库，链接进推理进程。本课主角（模块 2/4/5/6）。",
                 "<b>Mooncake Store</b>：Master Service（独立进程，默认端口 50051）管对象目录/分配/淘汰/租约；Client（库）嵌在推理进程里直接搬数据（模块 3）。",
                 "<b>Python 绑定</b>：pybind11 封装 transfer_sync_read/write、store.put/get 等（模块 8）。",
                 "<b>其余组件</b>：PG（torch.distributed 后端）、EP（MoE dispatch/combine）、Conductor（前缀索引路由）、Reshard（权重迁移规划）——本课不展开，未在源码中逐一确认其内部实现。",
             ]},
         ],
         files=[
             {"loc": INC + "transfer_engine.h:92", "what": "TransferEngine 门面类：init/openSegment/registerLocalMemory/submitTransfer/getTransferStatus 全部公开 API"},
             {"loc": R("TransferEngineImpl::init"), "what": "impl 层：真正的初始化逻辑（RPC 端口、元数据、transport 安装）"},
             {"loc": INC + "multi_transport.h:44", "what": "MultiTransport：transport 注册表 + 按 protocol 路由 + BatchDesc 生命周期"},
             {"loc": INC + "transport/transport.h:50", "what": "Transport 基类：TransferRequest/Slice/TransferTask/BatchDesc 全在这里定义"},
             {"loc": ST + "include/master_service.h:109", "what": "MasterService：Store 控制面（对象目录、分配、淘汰、租约）"},
             {"loc": ST + "include/client_service.h:83", "what": "Client：Store 数据面（Put/Get 编排 + 内嵌 TransferEngine）"},
         ],
         params=[
             {"name": "MC_USE_TENT", "default": "未设=classic", "note": "切到新一代 TENT 引擎（需 USE_TENT=ON 构建，默认 OFF）。本课讲 classic 路径", "loc": L(SRC + "transfer_engine.cpp", 588, "MC_USE_TENT") + " · " + O("USE_TENT")["loc"]},
             {"name": "MC_FORCE_TCP", "default": "未设", "note": "强制只装 TCP transport，无 RDMA 环境调试/跑通流程用", "loc": L(SRC + "transfer_engine_impl.cpp", 243, "MC_FORCE_TCP")},
             {"name": "metadata_conn_string", "default": "无默认（必填）", "note": "http://host:8080/metadata、etcd://…、redis://… 或 P2PHANDSHAKE", "loc": L(SRC + "transfer_metadata.cpp", 339, "P2PHANDSHAKE")},
         ],
         flow=[
             "宿主进程（vLLM/SGLang worker）构造 TransferEngine → init(conn_string, local_name)。",
             "引擎内部起线程：每张 RNIC 2 个 transferWorker + 1 个 monitorWorker + 1 个握手守护线程（TCP）+ 可选 notify 线程。",
             "控制面：SegmentDesc/RpcMeta 经元数据服务发布与查询；P2P 模式下点对点互换。",
             "数据面：submitTransfer 后由 worker 线程直接 post RDMA WR，宿主线程只轮询状态。",
             "Store 场景：Client 先 RPC 问 Master 要位置（PutStart/GetReplicaList），再用 TransferEngine 搬字节，Master 不在数据路径上。",
         ],
         why=[
             {"t": "p", "x": "为什么是库不是服务？KV cache 动辄几十 GB，若经独立 transfer 进程中转就要多一次进程间拷贝 + 调度延迟。进程内库 + RDMA 单边操作 = 数据从 GPU 显存直达对端 GPU 显存。"},
             {"t": "p", "x": "为什么控制面可以随便换（etcd/Redis/HTTP/P2P）？因为控制面只传 KB 级 JSON 描述符，性能不敏感；数据面才是性能敏感的。两者解耦后，小规模部署用 P2PHANDSHAKE 连元数据服务都不用起。"},
             {"t": "note", "kind": "infer", "x": "推断：worker 线程忙轮询设计（默认自旋 100ms）意味着高负载下每张网卡吃满约 2 个 CPU 核。这是「延迟优先」的取舍，与 DPDK PMD 轮询同一思路。"},
         ],
         pitfalls=[
             {"wrong": "Mooncake 是个要单独部署的传输服务", "right": "Transfer Engine 是进程内库；只有 Store 的 Master 和可选的元数据服务是独立进程", "loc": INC + "transfer_engine.h:92 · " + ST + "src/master.cpp:1588"},
             {"wrong": "数据经过 Master/元数据服务中转", "right": "元数据服务只存 SegmentDesc（地址+钥匙），Master 只回副本位置；字节永远点对点", "loc": R("MasterService::PutStart") + " · " + R("Client::TransferData")},
             {"wrong": "MC_USE_TENT=1 就能用新引擎", "right": "TENT 需要构建时 USE_TENT=ON（默认 OFF）；没编译进去时环境变量无效", "loc": O("USE_TENT")["loc"] + " · " + L(ST + "src/client_service.cpp", 976, "built without USE_TENT")},
         ]),
    # ---------------- m2 主流程 ----------------
    dict(id="m2", tag="MAIN FLOW", title="主流程：一块 KV 的 18 步跨节点之旅",
         lead="场景：PD 分离部署，Prefill 节点算完 prompt 的 KV cache，Decode 节点要把它拉过来接着生成。走 Transfer Engine 的 READ 路径（Python transfer_sync_read 或 vLLM connector），18 步全景。",
         analogy="跨国网购。准备期：你在海关登记收货地址（元数据发布）、给仓库货架贴条形码（内存注册拿 rkey）。传输期：下单（TransferRequest）→ 订单拆成多个包裹分批发货（64KB 切片）→ 每个包裹选最近的口岸（拓扑选网卡）→ 首次发货前兩國海关先通话建交（QP 握手）→ 集装箱直邮到家门口（单边 RDMA，对方不用签收盖章）→ 物流平台刷单号查到货（轮询 CQ/状态）。",
         definition="BatchTransfer（批量传输）：一组 TransferRequest{opcode, source, target_id, target_offset, length} 提交给引擎，引擎切片（Slice）、选路（Topology）、建链（QP handshake）、投递（ibv_post_send）、收割（poll CQ），调用方按 BatchID 轮询终态。READ=把对端内存读进本地；WRITE=把本地内存写进对端。",
         purpose=[
             {"t": "p", "x": "这是全课最重要的一节。下方动画 18 步可单步/自动播放，「快速路径」只看有状态变更的关键步。每步给输入→处理→输出与源码行号。"},
             {"t": "note", "kind": "src", "x": "数据流总纲：TransferRequest → TransferTask（每 request 一个）→ Slice（每 64KB 一片）→ ibv_send_wr（每片一个 WR）→ CQE → markSuccess 计数 → getTransferStatus 终态。四层结构一一对应，粒度逐层变细。"},
         ],
         files=[
             {"loc": R("TransferEnginePy::transferSync"), "what": "Python 同步读写的实现：openSegment 缓存 + allocateBatchID + 轮询 + 超时"},
             {"loc": R("MultiTransport::submitTransfer"), "what": "路由 + 建 TransferTask + 分发到 transport"},
             {"loc": R("RdmaTransport::submitTransferTask"), "what": "切片循环：SliceLengthCalculator + selectDevice + 水位提交"},
             {"loc": R("WorkerPool::submitPostSend"), "what": "选对端网卡 + 取 rkey + 轨道可用性检查 + 按 owner worker 分桶"},
             {"loc": L(RD + "rdma_endpoint.cpp", 1348, "submitPostSend"), "what": "真正填 WR 链 + ibv_post_send 的地方"},
             {"loc": R("WorkerPool::performPollCq"), "what": "收割 CQE，展开 unsignaled 前缀，processCompletions"},
             {"loc": R("MultiTransport::getTransferStatus"), "what": "终态判定 + slice 超时叠加检查"},
         ],
         params=[
             {"name": "MC_SLICE_SIZE", "default": "65536", "note": "切片粒度。大→单片开销低但多网卡摊不开；小→并行度高但 WR 数量爆炸", "loc": E("MC_SLICE_SIZE")["loc"]},
             {"name": "MC_FRAGMENT_RATIO", "default": "4（fragment_limit=16384）", "note": "尾片合并阈值：剩余 ≤ slice_size+slice_size/ratio 时不再切", "loc": E("MC_FRAGMENT_RATIO")["loc"] + " · " + L(SRC + "config.cpp", 631, "slice_size / val")},
             {"name": "MC_NUM_QP_PER_EP", "default": "2", "note": "每个端点（本地卡×对端卡）的 QP 数，slice 在 QP 间分摊", "loc": E("MC_NUM_QP_PER_EP")["loc"]},
             {"name": "MC_MAX_WR", "default": "256", "note": "每 QP 发送深度上限，配合 max_cqe=4096 双重限流", "loc": E("MC_MAX_WR")["loc"]},
             {"name": "MC_TRANSFER_TIMEOUT", "default": "30（秒，下限 5）", "note": "Python 同步接口总超时=该值+每 GiB 1s；C++ 层无此参数", "loc": L(IT + "transfer_engine/transfer_engine_py.cpp", 333, "MC_TRANSFER_TIMEOUT")},
         ],
         flow=[
             "准备期（1-8）：配置定型 → init → 拓扑发现 → 装 transport → 建 context/worker → 握手守护 → 注册内存 → 发布 SegmentDesc。",
             "传输期（9-18）：openSegment → 下单 → 路由 → 切片选源卡 → 选对端卡/建链 → post WR → 硬件 DMA → poll CQ 计数 →（失败重试）→ 轮询终态释放。",
             "批量接口 batchTransferSync 同构，只是 entries 多于一条；vLLM 的 MooncakeConnector 走 batch_transfer_sync_read。",
         ],
         why=[
             {"t": "p", "x": "为什么切片而不是整块发？三个理由：① 多网卡聚合——片撒到不同 RNIC 才能吃满多轨带宽；② 失败粒度——坏一片重试一片，不用重传整个大请求；③ 流水线——切片准备与 worker 发送重叠（kSubmitWatermark = max_wr×num_qp 水位批量 flush）。"},
             {"t": "p", "x": "为什么 BatchID 直接用指针？热路径每次 getTransferStatus 都要 BatchID→BatchDesc，查 map 至少一次哈希+可能 cache miss；reinterpret_cast 零开销。代价是生命周期纪律：free 后不得再用，框架用 pin 计数防回调竞态。"},
             {"t": "note", "kind": "comment", "x": "源码注释原话（transport.h:169）：\"The conversion intentionally bypasses any map or lookup to minimize overhead on hot paths. The caller must ensure that the underlying BatchDesc object remains alive and valid for as long as the handle is in use.\""},
         ],
         pitfalls=[
             {"wrong": "slice_size 越大性能越好", "right": "大片减少 WR 数但削弱多网卡并行；64KB 默认是带宽/开销平衡点，改动前先跑 transfer_engine_bench 对比", "loc": E("MC_SLICE_SIZE")["loc"] + " · " + R("RdmaTransport::submitTransferTask")},
             {"wrong": "submitTransfer 返回 OK = 数据已到对端", "right": "OK 只代表提交成功；数据落位要等 getTransferStatus 到 COMPLETED（所有 slice 的 CQE 收齐）", "loc": R("MultiTransport::submitTransfer") + " · " + R("MultiTransport::getTransferStatus")},
             {"wrong": "freeBatchID 后 buffer 立即可复用", "right": "可能返回 BatchCleanupDeferred：在途 transfer 还持有 buffer，句柄已失效但内存要等后台回收", "loc": R("MultiTransport::freeBatchID") + " · " + L(SRC + "multi_transport.cpp", 199, "still busy")},
             {"wrong": "READ 需要对端 CPU 参与", "right": "单边 READ 对端 CPU 零参与；只有握手（第一次）走对端 TCP 线程", "loc": L(INC + "config.h", 71, "never posts a receive")},
         ]),
    # ---------------- m3 元数据与 Store ----------------
    dict(id="m3", tag="METADATA & STORE", title="元数据与存储层：地址簿、对象池与淘汰",
         lead="两级存储：Transfer Engine 的 TransferMetadata（segment 地址簿，JSON 描述符）+ Mooncake Store 的 Master（对象目录、副本、租约、淘汰）。都只管「东西在哪」，不管字节搬运。",
         analogy="地址簿像 DNS：把「张三的家」（segment 名）翻译成「经纬度+门钥匙」（gid+rkey）。Store Master 像图书馆总索引台：登记每本书（对象）在哪个分馆（segment）哪个书架（offset），书被借走时给个借阅保护期（lease），书架满了按最久没人借的先下架（LRU 淘汰）。索引台从不亲自搬书。",
         definition="SegmentDesc：一个 segment 的完整描述（devices/buffers/topology/protocol），JSON 编码存元数据服务。Master Service：Store 控制面，coro_rpc 服务，管对象生命周期（PutStart→客户端写数据→PutEnd）、副本选择（GetReplicaList）、租约（lease）与水位淘汰（eviction）。",
         purpose=[
             {"t": "p", "x": "TransferMetadata 支持四种后端：HTTP（默认编译开）、etcd、Redis（都要编译开关）、P2PHANDSHAKE（无服务）。缓存默认开（metacache=true），可选后台定期刷新（默认 0=关）。"},
             {"t": "p", "x": "Store 的对象写入是两阶段：PutStart（Master 分配空间返回副本描述符）→ 客户端经 Transfer Engine 直写目标 segment → PutEnd（确认完成，对象可见）。读侧 GetReplicaList 拿位置+租约，然后 TransferRead。Master 全程不碰数据。"},
             {"t": "note", "kind": "src", "x": "淘汰双水位：占用到 90%（eviction_high_watermark_ratio）触发后台淘汰，每轮淘 5%（eviction_ratio）。KV 对象有租约（默认 10s）防「正在读就被淘」；软钉（soft pin，默认 30min）标记热对象延后淘汰，但默认允许被淘（allow_evict_soft_pinned_objects=true）。"},
         ],
         files=[
             {"loc": R("TransferMetadata::getSegmentDescByName"), "what": "读缓存→miss 则拉取→写缓存，RWSpinlock 保护"},
             {"loc": L(SRC + "transfer_metadata.cpp", 1360, "getSegmentDesc"), "what": "P2P 模式 exchangeMetadata / 服务模式 storage_plugin_->get 的分叉点"},
             {"loc": R("TransferMetadata::encodeSegmentDesc"), "what": "SegmentDesc→JSON（devices/buffers/topology 全量）"},
             {"loc": R("MasterService::PutStart"), "what": "分配副本空间（两阶段写的第一阶段）"},
             {"loc": R("MasterService::GetReplicaList"), "what": "返回副本位置+授予租约"},
             {"loc": R("Client::Put"), "what": "客户端编排：PutStart→TransferWrite→PutEnd"},
             {"loc": ST + "include/eviction_strategy.h:43", "what": "LRUEvictionStrategy：链表尾淘汰"},
             {"loc": ST + "src/rpc_service.cpp:8", "what": "Master RPC 基于 ylt/coro_rpc（C++20 协程）"},
         ],
         params=[
             {"name": "MC_DISABLE_METACACHE", "default": "未设（缓存开）", "note": "设任意值禁用 segment 缓存，每次 open/submit 都重新拉描述符", "loc": E("MC_DISABLE_METACACHE")["loc"]},
             {"name": "MC_TE_METADATA_REFRESH_INTERVAL_SECONDS", "default": "0（关）", "note": "后台定期刷新远端 segment 缓存；对端频繁重启/扩缩容时有用", "loc": E("MC_TE_METADATA_REFRESH_INTERVAL_SECONDS")["loc"]},
             {"name": "--default_kv_lease_ttl", "default": "\"10000\"（ms）", "note": "KV 对象读租约：租约内不淘汰，防读到一半数据没了", "loc": G("default_kv_lease_ttl", "store-master")["loc"]},
             {"name": "--eviction_high_watermark_ratio", "default": "0.90", "note": "内存池占用到此比例触发后台淘汰", "loc": G("eviction_high_watermark_ratio", "store-master")["loc"]},
             {"name": "--eviction_ratio", "default": "0.05", "note": "每轮淘汰的对象比例", "loc": G("eviction_ratio", "store-master")["loc"]},
         ],
         flow=[
             "发布：registerLocalMemory → addLocalMemoryBuffer → updateLocalSegmentDesc → encodeSegmentDesc → 存储插件 set。",
             "查询：openSegment(name) → 缓存命中？→ miss：HTTP GET / etcd get / P2P exchangeMetadata → decodeSegmentDesc → 缓存 + 分配本地 SegmentID。",
             "Store 写：Client::Put → master.PutStart（分配）→ TransferWrite（数据直写）→ master.PutEnd（可见）。",
             "Store 读：Client::Get → master.GetReplicaList（位置+租约）→ 选完整副本 → TransferRead → 租约到期自动释放。",
             "淘汰：后台线程水位检查 → LRU 尾部选对象 → 跳过租约/软钉保护中的 → 释放空间。",
         ],
         why=[
             {"t": "p", "x": "为什么两阶段 Put？如果 Master 直接收数据再转发，它就成了带宽瓶颈和单点故障放大器。两阶段把「决定放哪」（控制，KB 级）与「真的放」（数据，GB 级）拆开，Master 吞吐只受 RPC 限制不受网卡带宽限制。"},
             {"t": "p", "x": "为什么租约默认才 10 秒？读一个 KV 对象是亚秒级操作，10s 足够覆盖慢读；租约越长，淘汰越滞后，内存池越容易满。软钉 30min 是给「热前缀」的第二层保护，但默认可被淘——保证池子永远能腾出空间。"},
             {"t": "note", "kind": "infer", "x": "推断：metacache 默认不刷新（refresh=0）意味着对端重启换 rkey 后，本端缓存的描述符会失效——靠传输失败路径 force_update 重拉兜底（worker_pool 里 selectPeerDevice 失败后 getSegmentDescByID(id, true)）。滚动重启场景建议显式开刷新。"},
         ],
         pitfalls=[
             {"wrong": "P2PHANDSHAKE 模式性能差", "right": "P2P 只影响元数据获取路径（首次 open 时点对点换 JSON），数据面完全一样；小规模部署反而少一个运维组件", "loc": L(SRC + "transfer_metadata.cpp", 339, "P2PHANDSHAKE")},
             {"wrong": "soft pin = 永不淘汰", "right": "默认 allow_evict_soft_pinned_objects=true，软钉只是延后；要硬保护得靠租约或显式关这个 flag", "loc": G("allow_evict_soft_pinned_objects", "store-master")["loc"] + " · " + L(ST + "include/types.h", 101, "DEFAULT_ALLOW_EVICT_SOFT_PINNED_OBJECTS = true")},
             {"wrong": "SegmentID 是全局统一编号", "right": "每个进程本地自增分配，同一 segment 在两端 ID 不同；跨进程传递要用名字", "loc": R("TransferMetadata::getSegmentID")},
         ]),
    # ---------------- m4 协议栈 ----------------
    dict(id="m4", tag="PROTOCOLS", title="对外协议栈：C++ / C / Python 三层门面与 TCP RPC",
         lead="同一引擎三个语言入口：C++ 类（全功能）、C API（transfer_engine_c.h，供 Go/Rust FFI）、pybind11（vLLM/SGLang 用）。控制面 RPC 是自研 TCP+JSON 握手协议，不是 gRPC；Store Master 才用 coro_rpc。",
         analogy="一家银行三个柜台：对公窗口（C++ API，业务最全）、ATM（C API，标准接口谁都能接）、手机银行（Python，封装好一键操作）。柜台后面是同一个金库（引擎实现）。柜台之间通话用的暗语（TCP+JSON 握手）是自家方言，不是行业标准电报（gRPC）。",
         definition="三层绑定：TransferEngine（C++）→ transfer_engine_c.h（extern \"C\"）→ TransferEnginePy（pybind11，GIL 释放后调 C++）。握手协议：HandShakeDesc JSON over TCP，携带 qp_num/gid/lid/nic_path；NotifyDesc 传应用层通知。",
         purpose=[
             {"t": "p", "x": "Python 层不是薄包装：transferSync 实现了 openSegment 句柄缓存、按网卡数重试（max_retry=numContexts+1）、总超时（30s+长度/1GiB 秒）。这些语义 C++ 裸 API 没有，是绑定层加的。"},
             {"t": "note", "kind": "src", "x": "GIL 处理：transferSync 入口 py::gil_scoped_release——传输期间其他 Python 线程可运行。这是推理框架能「一边算一边搬」的前提。"},
             {"t": "ul", "x": [
                 "C++：submitTransfer/getTransferStatus 异步原语 + submitTransferWithNotify（带通知）。",
                 "C API：createTransferEngine/submitTransfer/getTransferStatus（mooncake-p2p-store 的 Go 服务用它）。",
                 "Python TE：transfer_sync_write/read、batch_transfer_sync_*、transfer_write_on_cuda 等。",
                 "Python Store：setup/init_all、put/get/put_batch/get_batch、put_tensor/get_tensor、mount_segment。",
             ]},
         ],
         files=[
             {"loc": INC + "transfer_engine_c.h:106", "what": "C API：createTransferEngine"},
             {"loc": R("TransferEnginePy::transferSync"), "what": "Python 同步传输核心（缓存/重试/超时都在这）"},
             {"loc": PB("transfer_sync_write", "TransferEngine")["loc"], "what": "pybind 绑定表入口"},
             {"loc": PB("put", "Store")["loc"], "what": "Store put 绑定"},
             {"loc": R("TransferMetadata::sendHandshake"), "what": "握手 RPC：encode→plugin send→decode，拒绝时带 reply_msg"},
             {"loc": S("HandShakeDesc"), "what": "握手载荷：qp_num[]/gid/lid/nic_path/notify_qp_num"},
             {"loc": L(ST + "src/rpc_service.cpp", 8, "coro_rpc"), "what": "Store Master 的 RPC 框架（与 TE 握手不同栈）"},
         ],
         params=[
             {"name": "MC_HANDSHAKE_PORT", "default": "12001", "note": "server_name 不带端口时的默认 RPC 端口；显式 ip:port 时被覆盖", "loc": E("MC_HANDSHAKE_PORT")["loc"] + " · " + L(INC + "common.h", 347, "getDefaultHandshakePort")},
             {"name": "MC_MIN_RPC_PORT / MC_MAX_RPC_PORT", "default": "15000 / 17000", "note": "新式端口映射的随机选端口范围；拒绝 well-known 和 ephemeral 区间", "loc": E("MC_MIN_RPC_PORT")["loc"] + " · " + R("ValidatePortRange")},
             {"name": "MC_HANDSHAKE_CONNECT_TIMEOUT", "default": "5（秒）", "note": "握手 connect 超时；防对不可路由地址等内核 SYN 重试数分钟", "loc": E("MC_HANDSHAKE_CONNECT_TIMEOUT")["loc"]},
             {"name": "MC_USE_IPV6", "default": "未设（IPv4）", "note": "启用 IPv6 地址解析与绑定", "loc": E("MC_USE_IPV6")["loc"]},
         ],
         flow=[
             "Python: engine.initialize(local_name, metadata_server, protocol, device) → initializeExt → C++ TransferEngine::init。",
             "传输: transfer_sync_read(target, buf, peer_addr, len) → openSegment 缓存 → allocateBatchID(1) → submitTransfer → while getTransferStatus。",
             "握手: sendHandshake → getRpcMetaEntry 查对端 ip:port → TCP 送 HandShakeDesc JSON → 对端 onSetupRdmaConnections 建 QP 回参数。",
             "通知: sendNotifyByID → RDMA CtrlChannel（notify QP）优先，失败回落 TCP RPC（oob_fallback 默认开）。",
         ],
         why=[
             {"t": "p", "x": "为什么自研 TCP+JSON 而不用 gRPC？握手载荷小（几百字节）、频率低（每端点一次）、要求零依赖易嵌入。gRPC 的 HTTP/2 栈对这个场景过重。Store Master 的 RPC 量大且要流控，才用 coro_rpc 协程框架。"},
             {"t": "note", "kind": "comment", "x": "config.h 注释原话（handshake_connect_timeout）：\"A plain blocking connect() has no deadline: to an unroutable address (e.g. a torn-down pod IP) it stalls for the kernel's full SYN-retry cycle, which is minutes.\"——k8s 滚动重启场景的真实痛点。"},
         ],
         pitfalls=[
             {"wrong": "init 的 rpc_port 参数一定生效", "right": "新式端口映射下该参数被忽略（源码 (void)(rpc_port)），实际端口随机选自 15000-17000；只有 legacy/P2P 模式用固定端口", "loc": L(SRC + "transfer_engine_impl.cpp", 215, "(void)(rpc_port)")},
             {"wrong": "Python transfer_sync 的超时是 C++ 引擎的", "right": "30s+1s/GiB 是绑定层自己的轮询预算；C++ 层 slice_timeout 默认 -1（不超时），两层语义不同", "loc": L(IT + "transfer_engine/transfer_engine_py.cpp", 336, "30 * kNanosPerSecond") + " · " + L(INC + "config.h", 119, "slice_timeout = -1")},
             {"wrong": "notify 发送成功=对端已收到", "right": "RDMA 路径的成功只代表「已排进通知 QP」，完成错误异步处理；TCP 回落才是同步确认", "loc": L(INC + "transfer_engine.h", 321, "queued on the notification QP")},
         ]),
    # ---------------- m5 RDMA 执行引擎 ----------------
    dict(id="m5", tag="RDMA ENGINE", title="底层执行引擎：RdmaContext / EndPoint / WorkerPool 三件套",
         lead="每张 RNIC 一个 RdmaContext（PD/CQ/MR 管理），每个「本地卡×对端卡」一个 RdmaEndPoint（QP 组），每 context 一个 WorkerPool（2 worker + 1 monitor）。这是全部 RDMA verbs 调用的落点。",
         analogy="一个港口（RdmaContext）：有自己的泊位许可证（PD）、货单收发台（CQ）、装卸班组（WorkerPool）。每条固定航线（EndPoint = 本港×对方港）配 2 条传送带（QP）。班组长（worker）盯两条传送带：往车上装货（post_send）+ 收回签单（poll_cq）。港口监理（monitorWorker）每秒巡一圈：回收废弃航线、修复跳闸的电路（熔断恢复）。",
         definition="RDMA verbs 对象模型：ibv_context（设备句柄）→ ibv_pd（保护域）→ ibv_mr（注册内存，lkey/rkey）→ ibv_qp（RC 队列对，状态机 RESET→INIT→RTR→RTS）→ ibv_cq（完成队列）。Mooncake 的封装：RdmaContext 持 device/pd/cq_list，RdmaEndPoint 持 qp_list_[2]，WorkerPool 持线程与 slice 队列。",
         purpose=[
             {"t": "p", "x": "RdmaContext::construct 打开设备、建 PD、建 CQ（数量自动抬到 ≥ workers_per_ctx，保证每 worker 独占一个 CQ 免锁）。registerMemoryRegion 把 buffer 注册成 MR；GPU 内存走 dma-buf 导出或 nvidia-peermem 直注（自动探测 /sys/module）。"},
             {"t": "p", "x": "EndPoint 生命周期：SIEVE 缓存（默认容量 65536，MC_ENDPOINT_STORE_TYPE 可切 FIFO）→ 满时淘汰冷端点 → QP fatal 事件时销毁重建。握手有主动（setupConnectionsByActive）/被动（setupConnectionsByPassive）两侧，可能同时发起（双向首传），源码用状态机+ready_ack 处理竞态。"},
             {"t": "note", "kind": "src", "x": "worker 分派规则：postingThreadForPeer = hash(peer_nic_path) % worker_count。同一对端网卡的 slice 永远同一个 worker 处理——post 和 poll 单线程化，端点操作免锁；不同对端天然并行。"},
         ],
         files=[
             {"loc": INC + "transport/rdma_transport/rdma_context.h:140", "what": "RdmaContext：device/pd/cq/endpoint 管理"},
             {"loc": L(RD + "rdma_context.cpp", 271, "construct"), "what": "construct：open_device/alloc_pd/create_cq"},
             {"loc": R("RdmaContext::registerMemoryRegion"), "what": "MR 注册（含 relaxed ordering 标志）"},
             {"loc": INC + "transport/rdma_transport/rdma_endpoint.h:54", "what": "RdmaEndPoint：qp_list_/状态机/深度计数"},
             {"loc": R("RdmaEndPoint::setupConnectionsByActive"), "what": "主动握手：sendHandshake→doSetupConnection"},
             {"loc": L(RD + "rdma_endpoint.cpp", 1348, "submitPostSend"), "what": "WR 组装与提交（信号间隔/QP 分桶/深度控制）"},
             {"loc": INC + "transport/rdma_transport/worker_pool.h:95", "what": "WorkerPool：线程组/slice 队列/熔断状态"},
             {"loc": R("WorkerPool::transferWorker"), "what": "worker 主循环：post+poll+自旋挂起"},
             {"loc": R("WorkerPool::monitorWorker"), "what": "监理循环：端点回收/熔断恢复/CQ 超时诊断"},
             {"loc": INC + "transport/rdma_transport/endpoint_store.h:120", "what": "SIEVEEndpointStore：比 FIFO 抗扫描的淘汰算法"},
         ],
         params=[
             {"name": "MC_WORKERS_PER_CTX", "default": "2（上限 8）", "note": "每网卡 worker 线程数；CQ 数自动跟随", "loc": E("MC_WORKERS_PER_CTX")["loc"] + " · " + L(RD + "rdma_transport.cpp", 2342, "cq_per_ctx")},
             {"name": "MC_NUM_CQ_PER_CTX", "default": "1（自动抬到 worker 数）", "note": "每 context 的 CQ 数", "loc": E("MC_NUM_CQ_PER_CTX")["loc"]},
             {"name": "MC_MAX_CQE_PER_CTX", "default": "4096", "note": "CQ 深度；post 前查 cq_remaining 防溢出", "loc": E("MC_MAX_CQE_PER_CTX")["loc"]},
             {"name": "MC_MAX_EP_PER_CTX", "default": "65536", "note": "端点缓存容量，超出触发 SIEVE 淘汰；按设备 max_qp 自动收缩", "loc": E("MC_MAX_EP_PER_CTX")["loc"] + " · " + R("updateGlobalConfig")},
             {"name": "MC_ENDPOINT_STORE_TYPE", "default": "SIEVE", "note": "端点淘汰算法 SIEVE|FIFO", "loc": E("MC_ENDPOINT_STORE_TYPE")["loc"]},
             {"name": "MC_RDMA_WORKER_IDLE_SPIN_US", "default": "100000（100ms）", "note": "worker 空闲自旋时长再挂起；0=立即挂起（省 CPU 换唤醒延迟）", "loc": E("MC_RDMA_WORKER_IDLE_SPIN_US")["loc"]},
         ],
         flow=[
             "建链：worker 发现无端点 → endpoint() 创建 → setupConnectionsByActive → sendHandshake(TCP) → 对端被动建 QP → 双方 modify_qp 到 RTS → CONNECTED。",
             "发送：submitPostSend 按 QP 分桶 → 填 sge{addr,len,lkey} + wr{remote_addr,rkey} → 链式 ibv_post_send → wr_depth/cq_outstanding 原子加。",
             "完成：performPollCq 批收 64 CQE → wr_id 还原 Slice* → markSuccess/markFailed → 深度原子减。",
             "故障：QP_FATAL 异步事件 → ack → 删端点；本地连续失败 → context 熔断 5s → monitorWorker 复活。",
         ],
         why=[
             {"t": "p", "x": "为什么每 worker 独占 CQ？ibv_poll_cq 对同一 CQ 并发调用需要外部锁；分 CQ 后各 poll 各的，热路径无锁。同理端点按 peer 哈希到固定 worker，端点内状态单线程访问。"},
             {"t": "p", "x": "为什么 SIEVE 而不是 LRU/FIFO？端点访问模式是「大量冷端点 + 少量热端点」，FIFO 会被扫描流量冲掉热端点；SIEVE（NSDI'24 算法）用 visited 位近似二次机会，抗扫描且 O(1)。源码默认从 FIFO 切到了 SIEVE。"},
             {"t": "note", "kind": "infer", "x": "推断：max_ep_per_ctx=65536 × num_qp_per_ep=2 可能超设备 max_qp，所以 updateGlobalConfig 按设备实际能力收缩——大集群（对端数×网卡数巨大）时端点淘汰是常态，不是异常。"},
         ],
         pitfalls=[
             {"wrong": "worker 越多越快", "right": "上限 8；worker 忙轮询各吃一核，且同 peer 哈希到单 worker——单对端流量加 worker 无效，多对端才摊得开", "loc": E("MC_WORKERS_PER_CTX")["loc"] + " · " + R("RdmaContext::postingThreadForPeer")},
             {"wrong": "QP 建好就永远能用", "right": "对端重启/网络闪断会 QP_FATAL；端点销毁重建，slice 走 redispatch。k8s 滚动重启还有 conn_pause 熔断防反复握手死地址", "loc": L(RD + "worker_pool.cpp", 2095, "IBV_EVENT_QP_FATAL") + " · " + E("MC_CONN_PAUSE_TTL_MS")["loc"]},
             {"wrong": "GPU 内存注册和主机内存一样调 ibv_reg_mr", "right": "GPU 显存需 peermem 模块或 dma-buf；没装模块时源码自动改走 dma-buf 导出，EFAULT 是最常见的注册失败", "loc": L(SRC + "config.cpp", 141, "EFAULT") + " · " + L(RD + "rdma_context.cpp", 558, "exportDmabuf")},
         ]),
    # ---------------- m6 高性能路径 ----------------
    dict(id="m6", tag="FAST PATHS", title="高性能路径：拓扑感知、多轨聚合与 GPUDirect",
         lead="「性能高」不是空话，源码里是五个具体机制：拓扑感知选卡（preferred/avail 两档）、多网卡 striping（切片撒卡）、GPUDirect（dma-buf/peermem 直注显存）、PCIe Relaxed Ordering、免锁热路径（指针句柄/线程本地缓存/单线程端点）。",
         analogy="同城配送选仓：系统在城东城西各有仓库（NUMA），你的货在城东仓（GPU0 显存）。派单优先城东车队（preferred_hca，同 PCIe switch），城东全忙才派城西（avail_hca，跨 NUMA 慢但能到）。大单拆小件分给多个车队同时送（striping）。车队进仓不用把货卸到门口再装（GPUDirect：网卡直读显存）。",
         definition="TopologyMatrix：{storage_type → {preferred_hca[], avail_hca[]}}。storage_type 是内存位置标签（cpu:NUMA节点 / cuda:GPU序号）。选卡算法：首发在 preferred 里随机（或 MC_PATH_ROUNDROBIN 轮转），重试按 retry_count 轮换 preferred+avail 全列表。GPUDirect RDMA：网卡 DMA 直接访问 GPU 显存，绕过主机内存。",
         purpose=[
             {"t": "p", "x": "拓扑发现读 /sys：CPU 侧按 NUMA 节点归类网卡；GPU 侧按 PCI 路径距离分档。矩阵随 SegmentDesc 发布——对端 WRITE 时也用你的矩阵选「离你目标 GPU 近的网卡」。resolve() 按 storage_type 排序保证两端设备编号一致（源码注释解释了 unordered_map 迭代序不一致会静默选错卡）。"},
             {"t": "note", "kind": "src", "x": "Relaxed Ordering：构造 RdmaTransport 时 dlsym 探测 ibv_reg_mr_iova2（IBVERBS_1.8+），支持则注册 MR 加 IBV_ACCESS_RELAXED_ORDERING——允许 PCIe 写乱序完成，消除强序等待。MC_IB_PCI_RELAXED_ORDERING=0 可关。"},
             {"t": "ul", "x": [
                 "多轨聚合：64KB slice 撒到多张 RNIC；MC_RDMA_NIC_SELECTION=local 可限制 GPU 内存只注册近卡（省 MR 数量）。",
                 "轨道亲和：MC_ENABLE_HCA_PEER_AFFINITY / MC_NIC_PEER_AFFINITY 手工指定「本地卡↔对端卡」配对（rail-optimized 网络）。",
                 "ECMP 分散：MC_MLX5_QP_UDP_SPORTS 给 QP 设不同 UDP 源端口，让交换机哈希到不同物理路径（需 USE_MLX5DV 构建）。",
                 "免锁热路径：BatchID=指针、线程本地 slice 缓存、SegmentDesc 线程本地缓存（1s TTL）、同 peer 单 worker。",
                 "unsignaled WR：MC_RDMA_SIGNAL_INTERVAL>1 时每 N 个 WR 才产生一个 CQE，省 CQ 带宽（默认 1=全信号）。",
             ]},
         ],
         files=[
             {"loc": R("Topology::discover"), "what": "拓扑发现入口（CPU NUMA + GPU PCI）"},
             {"loc": R("Topology::selectDevice"), "what": "选卡算法：preferred 随机/重试轮换"},
             {"loc": L(SRC + "topology.cpp", 1064, "Sorted, not matrix_ order"), "what": "resolve 排序保证两端编号一致的注释"},
             {"loc": L(RD + "rdma_transport.cpp", 208, "ibv_reg_mr_iova2"), "what": "Relaxed Ordering 能力探测"},
             {"loc": R("RdmaTransport::selectDestinationNic"), "what": "WRITE 目的卡选择（用对端拓扑）"},
             {"loc": L(RD + "worker_pool.cpp", 829, "CONFIG_CACHE_SEGMENT_DESC"), "what": "SegmentDesc 线程本地缓存（1s TTL）"},
             {"loc": INC + "transport/transport.h:490", "what": "ThreadLocalSliceCache：slice 对象池免 malloc"},
         ],
         params=[
             {"name": "MC_PATH_ROUNDROBIN", "default": "未设（随机）", "note": "选卡从随机改线程本地轮转，流量更均匀", "loc": L(SRC + "topology.cpp", 798, "MC_PATH_ROUNDROBIN")},
             {"name": "MC_RDMA_NIC_SELECTION", "default": "all", "note": "local=GPU 内存只注册拓扑近卡；MR 少注册快，但失败切换余地小", "loc": E("MC_RDMA_NIC_SELECTION")["loc"]},
             {"name": "MC_IB_PCI_RELAXED_ORDERING", "default": "1（支持则开）", "note": "0=关；需要 IBVERBS_1.8+ 的 ibv_reg_mr_iova2", "loc": E("MC_IB_PCI_RELAXED_ORDERING")["loc"]},
             {"name": "MC_RDMA_SIGNAL_INTERVAL", "default": "1", "note": ">1 开 unsignaled WR：每 N 个 WR 一个 CQE；完成按 FIFO 前缀展开", "loc": E("MC_RDMA_SIGNAL_INTERVAL")["loc"]},
             {"name": "MC_MLX5_QP_UDP_SPORTS", "default": "空（不改）", "note": "逗号分隔 UDP 源端口列表，QP[i] 用 ports[i%size]；需 USE_MLX5DV+RoCEv2", "loc": E("MC_MLX5_QP_UDP_SPORTS")["loc"] + " · " + O("USE_MLX5DV")["loc"]},
             {"name": "MC_GID_INDEX", "default": "-1（自动）", "note": "RoCE v2 需选对 GID；自动探测失败重试上限 MC_AUTO_GID_MAX_RETRIES=2", "loc": E("MC_GID_INDEX")["loc"] + " · " + E("MC_AUTO_GID_MAX_RETRIES")["loc"]},
         ],
         flow=[
             "发现：discover → listInfiniBandDevices + discoverCpuTopology(/sys NUMA) + discoverCudaTopology(PCI 距离) → matrix_ → resolve() 排序编号。",
             "选源卡：slice 源地址 → 定位 buffer 的 location（cpu:0/cuda:3）→ 查矩阵 preferred → 随机/轮转选一张；重试轮换 avail。",
             "选目的卡：用对端 SegmentDesc.topology 同样算法；rail 亲和开启时按配对表。",
             "GPUDirect：注册时 exportDmabuf（或 peermem ibv_reg_mr）→ MR 覆盖显存 → post WR 的 sge.addr 直接是 GPU 虚拟地址。",
         ],
         why=[
             {"t": "p", "x": "为什么随机而不是固定选第一张 preferred？多进程/多线程同时传输时固定选卡会热点；随机（或轮转）天然负载均衡。重试才确定性轮换——保证遍历所有卡而不是反复撞同一张坏卡。"},
             {"t": "note", "kind": "comment", "x": "topology.cpp resolve() 注释原话：\"a peer rebuilds our matrix with parse() and then indexes the device and rkey arrays we published with the numbers *its* resolve() produced… Sorting by storage type makes the numbering a function of the matrix contents alone, so both ends agree.\"——分布式系统里「确定性编号」的教科书案例。"},
             {"t": "note", "kind": "infer", "x": "推断：GPUDirect 收益依赖 PCIe 拓扑——GPU 与 RNIC 不同 switch 下时 GPUDirect 仍要过 root complex，收益缩水。拓扑矩阵的 preferred 分档正是为了让流量优先走同 switch 路径。具体带宽数字未在源码中确认，请以 transfer_engine_bench 实测为准。"},
         ],
         pitfalls=[
             {"wrong": "MC_GID_INDEX 随便设 0", "right": "RoCE v2 的 GID 表里 v1/v2 混排，选错直接连不通；默认 -1 自动探测（含重试），排障时先 ibv_devinfo/show_gids 核对", "loc": E("MC_GID_INDEX")["loc"]},
             {"wrong": "unsignaled  interval 越大越好", "right": "省 CQE 但完成粒度变粗（按前缀批量确认），尾延迟上升；且失败 WR 也产生 CQE，深度记账不能省", "loc": L(RD + "rdma_endpoint.cpp", 1382, "A failed/flushed WR generates a")},
             {"wrong": "拓扑发现失败会自动用 TCP", "right": "auto_discover 下无 HCA 才落 TCP；有 HCA 但构造失败只是 disable 那张卡。MC_FORCE_TCP 才是显式全 TCP", "loc": L(RD + "rdma_transport.cpp", 2353, "disableDevice") + " · " + L(SRC + "transfer_engine_impl.cpp", 243, "MC_FORCE_TCP")},
         ]),
    # ---------------- m7 资源控制 ----------------
    dict(id="m7", tag="QOS & CONTROL", title="资源控制：深度限流、熔断与拥塞控制",
         lead="Mooncake 的「QoS」不是令牌桶，是一组背压与熔断机制：QP/CQ 深度硬上限、轨道暂停、context 熔断、连接暂停、可选的自适应拥塞控制（编译开关，默认关）、IB SL/TC 网络级 QoS。",
         analogy="高速公路系统：匝道信号灯（QP 深度 256/CQ 深度 4096，满了就不放行）、事故路段封闭 30 分钟（轨道暂停）、整条高速检修 5 秒后重开（context 熔断）、对方出口塌了就别再派车去老地址（连接暂停 TTL）。SL/TC 是给救护车划专用车道（交换机虚拟通道）。",
         definition="背压（backpressure）：post 前检查 wr_depth 和 cq_remaining，不足就留在队列下轮再发。熔断（circuit breaker）：连续失败达阈值→暂停该路径一段时间→半开探测恢复。自适应拥塞控制（MOONCAKE_ENABLE_ADAPTIVE_CONGESTION_CONTROL）：per-task 许可窗口，默认构建不启用。",
         purpose=[
             {"t": "p", "x": "三层熔断各有 TTL：轨道级 30s（rail_pause）、context 级 5s（必须>0，防永久锁死）、连接级默认 0=关（k8s 滚动重启建议开）。全部由 monitorWorker 周期检查恢复。"},
             {"t": "note", "kind": "src", "x": "深度记账是精确的：post 前 wr_depth_list_[qp] 和 cq_outstanding 原子加，poll 到 CQE 原子减；unsignaled 模式下失败/flush WR 也产生 CQE，所以每个 post 的 WR 都记账——注释明说「unsignaled 的收益只在成功路径少 CQE」。"},
             {"t": "ul", "x": [
                 "IB SL（MC_IB_SL，0-15）：映射交换机虚拟通道 VL，可把 KV 流量与 EP all-to-all 隔离（源码注释给的场景）。",
                 "IB TC（MC_IB_TC，0-255）：RoCEv2 的 DSCP 流量类，配合交换机 PFC/ECN。",
                 "RC 超时（MC_IB_TIMEOUT，默认 14）：ACK 超时 = 4.096µs×2^n，14≈67ms。",
                 "Store 侧：租户配额（quota）+ 双水位淘汰 + offload 队列上限（50000 对象/盘）。",
             ]},
         ],
         files=[
             {"loc": L(RD + "rdma_endpoint.cpp", 1374, "cq_remaining"), "what": "post 前 CQ 余量检查"},
             {"loc": R("WorkerPool::markLocalContextFailure"), "what": "context 熔断：连续失败计数→set_active(false)→TTL"},
             {"loc": R("WorkerPool::markRailFailed"), "what": "轨道暂停表"},
             {"loc": R("WorkerPool::monitorWorker"), "what": "熔断恢复/端点回收/暂停表清理循环"},
             {"loc": TE + "CMakeLists.txt:6", "what": "MOONCAKE_ENABLE_ADAPTIVE_CONGESTION_CONTROL 默认 OFF"},
             {"loc": ST + "include/master_service.h:89", "what": "Master 锁序注释（7 层锁顺序防死锁）"},
         ],
         params=[
             {"name": "MC_MAX_WR", "default": "256", "note": "QP 发送深度=在途 WR 上限；EFA 未显式设置时用设备深度", "loc": E("MC_MAX_WR")["loc"] + " · " + L(INC + "config.h", 64, "EFA's transmit depth")},
             {"name": "MC_RDMA_RAIL_PAUSE_SECONDS", "default": "30", "note": "失败轨道冷却时间", "loc": E("MC_RDMA_RAIL_PAUSE_SECONDS")["loc"]},
             {"name": "MC_CONTEXT_PAUSE_TTL_MS", "default": "5000", "note": "本地网卡熔断时长；必须 1-600000，防永久锁死", "loc": E("MC_CONTEXT_PAUSE_TTL_MS")["loc"]},
             {"name": "MC_CONN_PAUSE_TTL_MS", "default": "0（关）", "note": "对端地址连接暂停；k8s 滚动重启（pod IP 变化）建议开", "loc": E("MC_CONN_PAUSE_TTL_MS")["loc"] + " · " + L(INC + "config.h", 123, "rolling restart")},
             {"name": "MC_IB_SL", "default": "-1（用 0）", "note": "IB 服务级别→VL 隔离；与 MC_ENABLE_HCA_PEER_AFFINITY 等无冲突", "loc": E("MC_IB_SL")["loc"] + " · " + L(INC + "config.h", 214, "Virtual Lane")},
             {"name": "MC_IB_TIMEOUT", "default": "14（≈67ms）", "note": "RC ACK 超时指数；网络抖动大可调大，但故障发现变慢", "loc": E("MC_IB_TIMEOUT")["loc"] + " · " + L(INC + "config.h", 217, "4.096 us")},
         ],
         flow=[
             "背压：performPostSend → 端点 submitPostSend → cq_remaining≤0 或 qp_avail≤0 → slice 留队列 → 下轮 worker 循环再试。",
             "轨道熔断：CQE 失败/握手失败 → markRailFailed(peer_nic_path) → 30s 内 isRailAvailable=false → submitPostSend 换其他对端卡。",
             "context 熔断：连续 kLocalCompletionFailureThreshold 批失败 → set_active(false) → monitorWorker 5s 后复活并清零计数。",
             "网络 QoS：建 QP 时 attr.ah_attr.sl / traffic_class 带上 SL/TC → 交换机按 VL/DSCP 分队列。",
         ],
         why=[
             {"t": "p", "x": "为什么熔断而不是无限重试？坏路径上无限重试会把 worker 卡死在握手超时里，饿死健康路径的流量。暂停+换路让「多数流量走健康路径，坏路径低频探测」——故障隔离优先于单请求成功。"},
             {"t": "note", "kind": "comment", "x": "config.h 注释原话（conn_pause_ttl_ms）：\"a k8s rolling restart brings the pod back at a different podIP:port, so the old address is dead… The not-yet-posted slices fail/redispatch instead of hanging.\""},
             {"t": "note", "kind": "infer", "x": "推断：自适应拥塞控制默认 OFF、事件驱动完成（USE_EVENT_DRIVEN_COMPLETION）默认 OFF，说明当前默认形态是「轮询+固定窗口」的保守设计；新机制在灰度中。生产调优先动 slice_size/QP 数/信号间隔这些已验证参数。"},
         ],
         pitfalls=[
             {"wrong": "自适应拥塞控制是默认开的", "right": "MOONCAKE_ENABLE_ADAPTIVE_CONGESTION_CONTROL 默认 OFF，Slice 里那些 congestion 字段在默认构建里根本不编译", "loc": O("MOONCAKE_ENABLE_ADAPTIVE_CONGESTION_CONTROL")["loc"] + " · " + L(INC + "transport/transport.h", 225, "#ifdef MOONCAKE_ENABLE_ADAPTIVE_CONGESTION_CONTROL")},
             {"wrong": "MC_IB_TIMEOUT=14 是 14 毫秒", "right": "是指数：4.096µs×2^14≈67ms。设 20 就是 ~4.3s，故障发现极慢", "loc": L(INC + "config.h", 217, "4.096 us * 2^n")},
             {"wrong": "熔断期间请求会丢", "right": "slice 先换路重试（retry_cnt=9 次机会），全路径都不可用才 FAILED；上层（Python/vLLM）还能整体重试", "loc": R("WorkerPool::redispatch") + " · " + E("MC_RETRY_CNT")["loc"]},
         ]),
    # ---------------- m8 运维入口 ----------------
    dict(id="m8", tag="OPS", title="命令行与运维入口：master、元数据服务与可观测性",
         lead="要独立部署的进程只有两类：mooncake_master（Store 控制面）和元数据服务（http/etcd/redis 三选一，或 P2P 免部署）。可观测性：glog 日志 + Master 每 10s 指标日志 + 可选 Prometheus HTTP exporter。",
         analogy="开店三件套：总台账房（master，管库存索引）、114 查号台（元数据服务，查地址）、监控摄像头（metrics）。Transfer Engine 本身是每家分店自带的传送带，不用单独开店。",
         definition="mooncake_master：gflags 配置的 C++ 服务（pyproject 的 console_script 包装二进制）。mooncake_http_metadata_server：Python asyncio 版查号台（也有 Go/gin 示例版）。MC_TE_METRIC=1 + MC_TE_METRIC_HTTP_PORT 开 TE 的 Prometheus exporter。",
         purpose=[
             {"t": "p", "x": "master 关键 flag：--port=50051（RPC）、--metrics_port=9003、--eviction_*（水位淘汰）、--default_kv_lease_ttl=10000ms、--enable_ha（高可用需 HA 后端）。--rpc_thread_num=0 表示沿用 max_threads=16。"},
             {"t": "p", "x": "TE 侧排障入口：MC_LOG_LEVEL=TRACE 开 trace 日志（含选路细节）、MC_LOG_DIR 落盘日志、showLinks() 导出当前端点连接表、dumpGlobalConfig 启动打印全部生效参数。"},
             {"t": "note", "kind": "src", "x": "指标默认关：MC_TE_METRIC 未设时 exporter 不启动；文档明确 TE 指标不支持 TENT 模式，且 exporter 无鉴权，默认 host 0.0.0.0——公网机器要显式绑内网地址。"},
         ],
         files=[
             {"loc": L("pyproject.toml", 95, "mooncake_master"), "what": "console_scripts：mooncake_master / mooncake_http_metadata_server"},
             {"loc": L(ST + "src/master.cpp", 1588, "int main"), "what": "master 进程入口"},
             {"loc": L("python/mooncake/http_metadata_server.py", 310, "def main"), "what": "Python 元数据服务入口"},
             {"loc": L(TE + "example/http-metadata-server/main.go", 68, "func main"), "what": "Go 示例版：gin，GET/PUT/DELETE /metadata，默认 :8080"},
             {"loc": L(SRC + "transfer_engine_metrics.cpp", 88, "MC_TE_METRIC"), "what": "TE 指标 exporter 启动（fromEnv）"},
             {"loc": R("dumpGlobalConfig"), "what": "启动时打印全部生效配置"},
             {"loc": L(SRC + "show_links.cpp", 73, "buildShowLinksJson"), "what": "showLinks：当前连接表导出"},
             {"loc": R("installGracefulShutdownHandlers"), "what": "SIGTERM/SIGINT 优雅退出（排空在途传输）"},
         ],
         params=[
             {"name": "--port / --rpc_port", "default": "50051 / 0（沿用 port）", "note": "master RPC 端口；rpc_port 优先", "loc": G("port", "store-master")["loc"] + " · " + G("rpc_port", "store-master")["loc"]},
             {"name": "--metrics_port", "default": "9003", "note": "master 指标 HTTP 端口", "loc": G("metrics_port", "store-master")["loc"]},
             {"name": "--enable_ha", "default": "false", "note": "Master 高可用（leader 选举+standby），需配 HA 后端", "loc": G("enable_ha", "store-master")["loc"]},
             {"name": "MC_LOG_LEVEL", "default": "INFO", "note": "TRACE/INFO/WARNING/ERROR；TRACE 同时开 config.trace 选路日志", "loc": E("MC_LOG_LEVEL")["loc"] + " · " + L(SRC + "config.cpp", 515, "TRACE")},
             {"name": "MC_TE_METRIC", "default": "未设（关）", "note": "TE Prometheus 指标；配 MC_TE_METRIC_HTTP_PORT 显式开端口", "loc": L(SRC + "transfer_engine_metrics.cpp", 88, "MC_TE_METRIC")},
         ],
         flow=[
             "最小部署（TE only）：两端进程 init(P2PHANDSHAKE) → 直接传输，零外部服务。",
             "标准部署：起 http metadata server（:8080）→ 各进程 init(http://…:8080/metadata)。",
             "Store 部署：mooncake_master --port 50051 → 客户端 setup(master_addr) → mount_segment 贡献内存 → put/get。",
             "排障：MC_LOG_LEVEL=TRACE 看选路 → showLinks 看连接 → master 日志看水位/淘汰 → curl :9003/metrics。",
         ],
         why=[
             {"t": "p", "x": "为什么元数据服务提供 HTTP 版？etcd/Redis 要额外运维；HTTP 版单文件 Python/Go 就能跑，开发测试与中小集群够用。生产大集群再换 etcd（watch 机制、一致性更强）——推断，源码未给定量对比。"},
             {"t": "note", "kind": "infer", "x": "推断：Master 每 10s 的指标日志（文档 observability.md）是「零依赖可观测」设计——不装 Prometheus 也能 grep 日志看水位。TE 的 exporter 默认关同理：库不该擅自开监听端口。"},
         ],
         pitfalls=[
             {"wrong": "master 挂了数据就没了", "right": "数据在各客户端贡献的 segment 里；master 挂只影响新的分配/查询。HA 模式可 standby 接管；非 HA 重启后靠客户端 ReMountSegment 重建视图", "loc": G("enable_ha", "store-master")["loc"] + " · " + L(ST + "include/master_service.h", 216, "ReMountSegment")},
             {"wrong": "MC_TE_METRIC=1 就有指标", "right": "还要显式设 MC_TE_METRIC_HTTP_PORT；且 TENT 模式不支持。默认 host 0.0.0.0 无鉴权，注意安全", "loc": L("docs/source/getting_started/observability.md", 343, "MC_TE_METRIC_HTTP_PORT")},
         ]),
    # ---------------- m9 构建调试 ----------------
    dict(id="m9", tag="BUILD & DEBUG", title="构建、测试与调试：CMake 开关矩阵与 bench",
         lead="70 个 CMake option 决定「这个二进制里有哪些 transport/后端」。默认构建：TCP 开、HTTP 元数据开、指标开，其余（CUDA/EFA/etcd/Redis/TENT/拥塞控制…）全关。跑分用 transfer_engine_bench 双进程对打。",
         analogy="定制汉堡：面包必有（TCP+HTTP），加牛肉（USE_CUDA）、加辣（USE_EFA）、换酱（USE_ETCD）都是点单选项。没点的料厨房根本没有——环境变量再喊也变不出来。这就是「宏决定编译进什么，env 决定运行时行为」的两层配置。",
         definition="条件编译：USE_CUDA/USE_HIP/USE_EFA… 决定 transport 源码是否编译 + installTransport 分支是否存在；WITH_METRICS/USE_EVENT_DRIVEN_COMPLETION 等决定功能代码块。运行时 env 只能调「已编译进来的」行为。",
         purpose=[
             {"t": "p", "x": "关键默认值（脚本扫描 common.cmake）：USE_TCP=ON、USE_HTTP=ON、WITH_METRICS=ON；USE_CUDA/USE_EFA/USE_ETCD/USE_REDIS/USE_TENT/ENABLE_MULTI_PROTOCOL/USE_EVENT_DRIVEN_COMPLETION/USE_MLX5DV=OFF；MOONCAKE_ENABLE_ADAPTIVE_CONGESTION_CONTROL=OFF。"},
             {"t": "note", "kind": "src", "x": "宏展开示例：默认构建下 Slice 里的 #ifdef MOONCAKE_ENABLE_ADAPTIVE_CONGESTION_CONTROL 字段整块不存在；#if defined(USE_EFA)||defined(USE_CXI) 的 mr_key_t 展开为 uint32_t（verbs 32 位 key），EFA/CXI 构建才是 uint64_t。"},
             {"t": "ul", "x": [
                 "测试：mooncake-transfer-engine/tests/（config/topology/endpoint/拥塞控制等单测）+ mooncake-store/tests/（客户端集成/HA）。",
                 "bench：transfer_engine_bench --mode=target|initiator 双进程，--protocol/--block_size/--threads/--duration 可调，报告 GB/s。",
                 "调试工具：MC_LOG_LEVEL=TRACE、showLinks、dumpGlobalConfig、MC_TRACK_RDMA_POSTED_SLICES（在途 slice 跟踪）。",
             ]},
         ],
         files=[
             {"loc": O("USE_TCP")["loc"], "what": "USE_TCP 默认 ON"},
             {"loc": O("USE_CUDA")["loc"], "what": "USE_CUDA 默认 OFF（GPU 支持要显式开）"},
             {"loc": O("USE_TENT")["loc"], "what": "USE_TENT 默认 OFF"},
             {"loc": L(INC + "transport/transport.h", 212, "USE_EFA"), "what": "mr_key_t 条件编译：EFA/CXI=64位，否则 32 位"},
             {"loc": L(TE + "example/transfer_engine_bench.cpp", 103, "DEFINE_string"), "what": "bench 参数定义起点"},
             {"loc": L("docs/source/design/transfer-engine/transfer-engine-bench-tuning.md", 24, "transfer_engine_bench"), "what": "官方 bench 指南（target 先起）"},
         ],
         params=[
             {"name": "--mode", "default": "\"initiator\"", "note": "bench 角色：target 先起等连接，initiator 发起传输", "loc": G("mode", "te-bench")["loc"]},
             {"name": "--block_size", "default": "65536", "note": "bench 每请求大小（与引擎 slice_size 独立）", "loc": G("block_size", "te-bench")["loc"]},
             {"name": "--threads", "default": "12", "note": "bench 提交线程数", "loc": G("threads", "te-bench")["loc"]},
             {"name": "--batch_size", "default": "128", "note": "bench 每批请求数", "loc": G("batch_size", "te-bench")["loc"]},
             {"name": "--auto_discovery", "default": "false", "note": "自动拓扑发现；单卡测试用 --device_name=mlx5_X 替代", "loc": G("auto_discovery", "te-bench")["loc"]},
         ],
         flow=[
             "构建：cmake -DUSE_CUDA=ON [-DUSE_ETCD=ON …] → make → 产物 libtransfer_engine.so + mooncake_master + bench。",
             "跑分：target 机 ./transfer_engine_bench --mode=target --auto_discovery --metadata_server=P2PHANDSHAKE → initiator 机 --mode=initiator --segment_id=<target_ip:port>。",
             "验证配置：启动日志 dumpGlobalConfig 逐行核对生效值（env 非法值会 WARNING+保留默认）。",
             "定位坏卡：MC_LOG_LEVEL=TRACE + MC_LOG_RDMA_SLICE_AFFINITY=1 看每片走哪张卡；showLinks 看端点状态。",
         ],
         why=[
             {"t": "p", "x": "为什么开关这么多？异构硬件矩阵（NVIDIA/AMD/昇腾/沐曦/摩尔线程/EFA/CXI…）每家的 SDK 依赖都不同，默认全关保证无依赖可编译；用户按自己的硬件点菜。这也是「同一环境变量在不同构建里行为不同」的根源。"},
             {"t": "note", "kind": "infer", "x": "推断：官方 wheel 大概率开了 USE_CUDA+USE_HTTP（从 vLLM 集成默认能用 GPU 传输反推），但 wheel 具体编译参数未在源码中确认——以 pip 包构建脚本/发布说明为准。"},
         ],
         pitfalls=[
             {"wrong": "pip 装的包和自己 cmake 默认构建能力一样", "right": "wheel 与源码默认构建的宏矩阵不同；MC_USE_TENT 等开关是否有效取决于构建，先 dumpGlobalConfig/日志确认", "loc": O("USE_TENT")["loc"] + " · " + L(ST + "src/client_service.cpp", 976, "built without USE_TENT")},
             {"wrong": "bench 的 block_size 就是引擎切片大小", "right": "bench block_size 是请求大小；引擎内部仍按 MC_SLICE_SIZE 切片。两个参数两层语义", "loc": G("block_size", "te-bench")["loc"] + " · " + E("MC_SLICE_SIZE")["loc"]},
         ]),
]

# ============================================================
# 策展参数手册（影响大 I / 常调 F / 易误解 T）
# ============================================================
params = [
    # 传输路径
    envp("MC_SLICE_SIZE", "切片粒度（字节）。多网卡并行的基本单位：64KB 默认平衡 WR 开销与 striping 并行度。改大减少 WR 数但单请求可能只走一张卡；改小相反。先用 bench 实测再动。", "传输路径", 3, 2),
    envp("MC_FRAGMENT_RATIO", "尾片合并阈值分母：剩余 ≤ slice_size + slice_size/ratio 时整段发。默认 4 → fragment_limit=16384。非法值回落 4 并 WARNING。", "传输路径", 2, 1, True),
    envp("MC_NUM_QP_PER_EP", "每端点 QP 数。slice 在 QP 间均分；QP 多→硬件并行度高，但每 QP 占设备配额（max_ep×num_qp 受 device max_qp 收缩）。", "传输路径", 3, 2),
    envp("MC_MAX_WR", "每 QP 发送深度。在途 WR 上限，背压第一道闸。注意 EFA 特例：未显式设置时 EFA 用设备深度而非 256。", "传输路径", 3, 2, True),
    envp("MC_MAX_CQE_PER_CTX", "CQ 深度。所有 QP 共享的完成队列容量；post 前查余量，不足留队列。", "传输路径", 2, 1),
    envp("MC_RDMA_SIGNAL_INTERVAL", "1=每 WR 一个 CQE（默认）；>1 每 N 个 WR 信号一次+链尾必信号，省 CQ 带宽但完成确认粒度变粗。", "传输路径", 2, 2, True),
    envp("MC_RETRY_CNT", "slice 重试次数上限（默认 9）。重试时拓扑轮换网卡；耗尽才 FAILED。", "传输路径", 2, 1),
    envp("MC_SLICE_TIMEOUT", "slice 投递超时秒数，默认 -1=不超时。>0 时 getTransferStatus 叠加超时判定→TIMEOUT；与事件驱动完成互斥。", "传输路径", 2, 1, True),
    # 拓扑与选卡
    envp("MC_GID_INDEX", "RoCE GID 索引，-1=自动探测（fallback 读 NCCL_IB_GID_INDEX）。RoCEv2 环境选错 GID 直接连不通，排障高频项。", "拓扑选卡", 3, 3, True),
    envp("MC_IB_PORT", "IB 端口号（1-based），默认 1。设 0 会让 ibv_query_port 全失败——源码注释专门提过这个坑。", "拓扑选卡", 2, 1, True),
    envp("MC_PATH_ROUNDROBIN", "选卡策略：默认随机；设 1/true 改线程本地轮转。多流均匀性更好。", "拓扑选卡", 2, 1, d="未设（随机）"),
    envp("MC_RDMA_NIC_SELECTION", "all=每 buffer 注册所有卡（默认）；local=GPU 内存只注册拓扑近卡（省 MR、注册快，失败切换余地小）。host 内存恒注册所有卡。", "拓扑选卡", 3, 2, True),
    envp("MC_CUSTOM_TOPO_JSON", "自定义拓扑 JSON 文件路径，跳过自动发现。虚拟化/容器里 /sys 拓扑失真时的逃生门。", "拓扑选卡", 2, 1),
    envp("MC_ENABLE_HCA_PEER_AFFINITY", "轨道亲和：本地卡↔对端卡按配对表走（rail-optimized 网络）。与 MC_ENABLE_DEST_DEVICE_AFFINITY 互斥，同开两者都失效并 ERROR。", "拓扑选卡", 2, 1, True),
    envp("MC_NIC_PEER_AFFINITY", "手工配对表：local_hca=peer_hca[,peer_hca];… 格式。配合上一项使用。", "拓扑选卡", 2, 1),
    envp("MC_IB_PCI_RELAXED_ORDERING", "PCIe 松弛序：0 关/1 支持则开（默认）/2 自动。需 ibv_reg_mr_iova2（IBVERBS_1.8+）。", "拓扑选卡", 2, 1),
    envp("MC_MLX5_QP_UDP_SPORTS", "QP UDP 源端口列表（ECMP 路径分散）。需 mlx5+RoCEv2+USE_MLX5DV 构建；解析失败整表忽略。", "拓扑选卡", 2, 1, True),
    # 线程与 CPU
    envp("MC_WORKERS_PER_CTX", "每网卡 transfer worker 数（1-8，默认 2）。忙轮询各吃一核；同 peer 哈希单 worker，加线程只对多对端有效。", "线程CPU", 3, 2, True),
    envp("MC_RDMA_WORKER_IDLE_SPIN_US", "worker 空闲自旋微秒数（默认 100000=100ms）再挂起。0=立即挂起省 CPU；调大降唤醒延迟但空转烧核。", "线程CPU", 2, 2),
    envp("MC_NUM_CQ_PER_CTX", "每 context CQ 数（默认 1，自动抬到 ≥workers_per_ctx 保证每 worker 独占）。", "线程CPU", 2, 1),
    # 连接与容错
    envp("MC_HANDSHAKE_PORT", "server_name 无端口时的默认 RPC 端口（12001）。显式 ip:port 覆盖它。", "连接容错", 2, 2, True),
    envp("MC_MIN_RPC_PORT", "新式 RPC 随机端口范围下界（15000）。与 MC_MAX_RPC_PORT 成对；非法区间回落默认。旧拼写 MC_MIN_PRC_PORT 兼容。", "连接容错", 2, 1),
    envp("MC_HANDSHAKE_CONNECT_TIMEOUT", "握手 connect 超时秒（默认 5）。防对死地址等内核 SYN 重试数分钟。", "连接容错", 2, 1),
    envp("MC_CONN_PAUSE_TTL_MS", "对端地址连接熔断毫秒（默认 0=关）。k8s 滚动重启换 podIP 场景建议开（如 5000）。", "连接容错", 2, 2, True),
    envp("MC_RDMA_RAIL_PAUSE_SECONDS", "失败轨道冷却秒（默认 30）。期间该「本地×对端」卡路径不参与选路。", "连接容错", 2, 1),
    envp("MC_CONTEXT_PAUSE_TTL_MS", "本地网卡熔断毫秒（默认 5000，必须≥1）。monitorWorker 到期复活。", "连接容错", 2, 1),
    envp("MC_MAX_EP_PER_CTX", "端点缓存容量（默认 65536，SIEVE 淘汰）。按设备 max_qp/num_qp 自动收缩。", "连接容错", 2, 1),
    envp("MC_ENDPOINT_STORE_TYPE", "端点淘汰算法：SIEVE（默认，抗扫描）|FIFO。", "连接容错", 1, 1),
    envp("MC_AUTO_GID_MAX_RETRIES", "GID 自动探测失败重试上限（默认 2，0-16）。", "连接容错", 1, 1),
    # 元数据
    envp("MC_DISABLE_METACACHE", "设任意值禁用 segment 描述符缓存（默认开）。调试元数据一致性用，生产别关。", "元数据", 2, 1, True),
    envp("MC_TE_METADATA_REFRESH_INTERVAL_SECONDS", "后台刷新远端 segment 缓存间隔秒（默认 0=关）。对端频繁重启时建议开。", "元数据", 2, 2),
    envp("MC_USE_IPV6", "启用 IPv6（默认关）。", "元数据", 1, 1),
    # GPU 内存
    {"n": "WITH_NVIDIA_PEERMEM", "flag": "env", "d": "按 /sys/module 探测", "x": "GPU 显存注册方式：默认探测 nvidia_peermem/nv_peer_mem 模块，在则 ibv_reg_mr 直注，不在则 dma-buf 导出。显式设 0/1 覆盖探测。EFAULT 注册失败先查这个。", "c": "GPU内存", "I": 3, "F": 2, "T": True, "checks": [], "field": "with_nvidia_peermem", "loc": E("WITH_NVIDIA_PEERMEM")["loc"] + " · " + L(SRC + "config.cpp", 144, "peerMemoryModuleLoaded")},
    envp("MC_RDMA_DATA_DIRECT", "mlx5 Data Direct 注册 dma-buf MR（默认关）。新硬件特性，需配套支持。", "GPU内存", 1, 1),
    # 网络 QoS
    envp("MC_IB_SL", "IB 服务级别 0-15（默认 -1→0）。映射交换机 VL，可隔离 KV 流量与 EP all-to-all。", "网络QoS", 2, 1),
    envp("MC_IB_TC", "RoCEv2 流量类 0-255（默认 -1=不设）。配合交换机 PFC/ECN。", "网络QoS", 2, 1),
    envp("MC_IB_TIMEOUT", "RC ACK 超时指数（默认 14≈67ms，公式 4.096µs×2^n，范围 1-31）。不是毫秒数！", "网络QoS", 2, 1, True),
    # 调试
    envp("MC_LOG_LEVEL", "TRACE/INFO/WARNING/ERROR（默认 INFO）。TRACE 同时开选路 trace 日志。", "调试", 2, 3),
    envp("MC_LOG_DIR", "日志落盘目录（默认 stderr）。目录不可写时 WARNING 后仍走 stderr。", "调试", 1, 2),
    envp("MC_FORCE_TCP", "强制只装 TCP transport。无 RDMA 环境跑通流程/对照测试用。", "调试", 2, 2),
    {"n": "MC_USE_TENT", "flag": "env", "d": "未设=classic", "x": "切新一代 TENT 引擎（MC_USE_TEV1 同效）。需 USE_TENT=ON 构建（默认 OFF），否则设了也没用。本课讲 classic。", "c": "调试", "I": 3, "F": 1, "T": True, "checks": [], "field": None, "loc": L(SRC + "transfer_engine.cpp", 588, "MC_USE_TENT") + " · " + O("USE_TENT")["loc"]},
    {"n": "MC_TRANSFER_TIMEOUT", "flag": "env", "d": "30（秒，下限 5）", "x": "Python 绑定层同步传输总超时=值+每 GiB 1s。不是 C++ 引擎参数；C++ 层看 MC_SLICE_TIMEOUT。", "c": "调试", "I": 2, "F": 2, "T": True, "checks": [], "field": None, "loc": L(IT + "transfer_engine/transfer_engine_py.cpp", 333, "MC_TRANSFER_TIMEOUT")},
    # Store master gflags
    gp("port", "store-master", "Master RPC 端口（deprecated，建议 --rpc_port）。客户端 setup 连的就是它。", "Store", 3, 3),
    gp("rpc_port", "store-master", "新式 RPC 端口，0=沿用 --port。优先于 port。", "Store", 2, 2),
    gp("default_kv_lease_ttl", "store-master", "KV 读租约（默认 10000ms，支持 ms/s/m/h 后缀）。租约内对象免淘汰；读慢就调大，但池子回收变慢。", "Store", 3, 2),
    gp("default_kv_soft_pin_ttl", "store-master", "软钉 TTL（默认 1800000ms=30min）。热对象延后淘汰标记。", "Store", 2, 1),
    gp("allow_evict_soft_pinned_objects", "store-master", "默认 true：软钉对象仍可被淘。要硬保护需显式关。", "Store", 2, 1, True),
    gp("eviction_high_watermark_ratio", "store-master", "内存池高水位（默认 0.90）：到此触发后台淘汰。", "Store", 3, 2),
    gp("eviction_ratio", "store-master", "每轮淘汰比例（默认 0.05）。", "Store", 2, 1),
    gp("enable_ha", "store-master", "Master 高可用（默认 false）。开启需配 HA 后端（etcd/k8s lease 等），leader 选举 + standby 接管。", "Store", 2, 1),
    gp("eviction_worker_threads", "store-master", "淘汰线程数（默认 0=每 16M key 一线程，钳到 [1,64]）。大池子淘汰慢时调。", "Store", 2, 1),
    gp("rpc_thread_num", "store-master", "RPC IO 线程（默认 0=沿用 max_threads=16）。", "Store", 2, 1),
    # Store client
    gp("global_segment_size", "store-client", "独立 Store 客户端贡献给池子的内存大小（默认 \"4 GB\"）。", "Store", 2, 2),
    gp("master_server_address", "store-client", "Master 地址（默认 127.0.0.1:50051）。", "Store", 2, 3),
    {"n": "MC_STORE_MEMCPY", "flag": "env", "d": "自动（TCP-only 开）", "x": "Store 同进程读写是否走 memcpy 捷径：未设时自动判定——TCP-only 环境开（免 TCP 回环），有 RDMA 则关。0/1 显式覆盖。", "c": "Store", "I": 2, "F": 1, "T": True, "checks": [], "field": None, "loc": L(ST + "src/transfer_task.cpp", 1161, "isTcpOnly") + " · " + L(ST + "src/config/transfer_submitter_config.cpp", 17, "MC_STORE_MEMCPY")},
    {"n": "MC_MS_AUTO_DISC", "flag": "env", "d": "按协议默认", "x": "Store 客户端 TE 自动发现开关（0/1）。关时需显式 device_names。", "c": "Store", "I": 2, "F": 1, "loc": L(ST + "src/config/client_auto_discovery_config.cpp", 19, "MC_MS_AUTO_DISC")},
]

criteria = [
    {"k": "影响大（I=3）", "x": "直接决定数据路径形态或容量上限：切片/QP 数/发送深度/GID/worker 数/注册方式/租约/水位。改错直接不通或性能腰斩。"},
    {"k": "常调（F=3）", "x": "部署与排障高频接触：端口/地址/日志级别/协议选择。几乎每次部署都要确认。"},
    {"k": "易误解（T）", "x": "语义与直觉相反或有隐藏前提：IB_TIMEOUT 是指数不是毫秒、MC_MAX_WR 对 EFA 有特例、软钉默认可被淘、Python 超时不是引擎超时、TENT 开关依赖构建、互斥的亲和开关。"},
    {"k": "排除项", "x": "特定硬件才生效且默认已优（昇腾/沐曦/摩尔线程/CXI 系列）、纯诊断格式类、废弃兼容拼写（MC_MIN_PRC_PORT）。普通部署改了不出事也解决不了问题。"},
]

# ============================================================
# 事实表（全部脚本校验）
# ============================================================
facts_rows = [
    {"k": "切片默认 64KB", "v": "slice_size=65536；尾片 ≤64K+16K 合并", "loc": E("MC_SLICE_SIZE")["loc"] + " · " + S("SliceLengthCalculator"), "c": "源码明确"},
    {"k": "每端点 2 QP", "v": "num_qp_per_ep=2，slice 均分", "loc": L(INC + "config.h", 61, "num_qp_per_ep = 2"), "c": "源码明确"},
    {"k": "每网卡 2 worker + 1 monitor", "v": "workers_per_ctx=2；monitor 每秒回收/熔断检查", "loc": L(INC + "config.h", 91, "workers_per_ctx = 2") + " · " + L(RD + "worker_pool.cpp", 765, "transferWorker"), "c": "源码明确"},
    {"k": "BatchID 即指针", "v": "reinterpret_cast<BatchDesc*>(id)，热路径免查表", "loc": L(INC + "transport/transport.h", 179, "reinterpret_cast"), "c": "源码明确"},
    {"k": "同 peer 固定 worker", "v": "hash(peer_nic_path) % worker_count", "loc": L(RD + "rdma_context.cpp", 1193, "std::hash<std::string>"), "c": "源码明确"},
    {"k": "worker 空闲自旋 100ms", "v": "rdma_worker_idle_spin_us=100000，超时挂起条件变量", "loc": L(INC + "config.h", 110, "100000") + " · " + L(RD + "worker_pool.cpp", 2041, "MC_RDMA_WORKER_IDLE_SPIN_US"), "c": "源码明确"},
    {"k": "端点缓存 SIEVE", "v": "默认 SIEVE（可切 FIFO），容量 65536", "loc": L(INC + "config.h", 211, "SIEVE"), "c": "源码明确"},
    {"k": "GPU 注册自动选路", "v": "探测 /sys/module/nvidia_peermem → ibv_reg_mr 或 dma-buf", "loc": L(SRC + "config.cpp", 127, "nvidia_peermem"), "c": "源码明确"},
    {"k": "Relaxed Ordering 探测", "v": "dlsym(ibv_reg_mr_iova2)，支持则 MR 加 RELAXED_ORDERING", "loc": L(RD + "rdma_transport.cpp", 208, "ibv_reg_mr_iova2"), "c": "源码明确"},
    {"k": "重试 9 次换卡", "v": "retry_cnt=9；重试按拓扑轮换 preferred+avail", "loc": L(INC + "config.h", 93, "retry_cnt = 9") + " · " + R("Topology::selectDevice"), "c": "源码明确"},
    {"k": "轨道熔断 30s / context 熔断 5s", "v": "rail_pause=30s；context_pause=5000ms 必须>0", "loc": L(INC + "config.h", 104, "= 30") + " · " + L(INC + "config.h", 160, "= 5000"), "c": "源码明确"},
    {"k": "RPC 端口 15000-17000", "v": "新式随机映射；拒绝 0-1023 与 32768-60999", "loc": L(INC + "config.h", 161, "15000") + " · " + R("ValidatePortRange"), "c": "源码明确"},
    {"k": "Python 同步超时 30s+1s/GiB", "v": "绑定层轮询预算；MC_TRANSFER_TIMEOUT 下限 5s", "loc": L(IT + "transfer_engine/transfer_engine_py.cpp", 336, "30 * kNanosPerSecond") + " · " + L(IT + "transfer_engine/transfer_engine_py.cpp", 1083, "1GiB per second"), "c": "源码明确"},
    {"k": "Python 传输释放 GIL", "v": "transferSync 入口 gil_scoped_release", "loc": L(IT + "transfer_engine/transfer_engine_py.cpp", 1008, "gil_scoped_release"), "c": "源码明确"},
    {"k": "元数据四后端", "v": "http/etcd/redis/P2PHANDSHAKE；默认构建只编 HTTP", "loc": L(SRC + "transfer_metadata.cpp", 339, "P2PHANDSHAKE") + " · " + O("USE_HTTP")["loc"] + " · " + O("USE_ETCD")["loc"], "c": "源码明确"},
    {"k": "Store 两阶段写", "v": "PutStart 分配→客户端直写→PutEnd 可见；Master 不碰数据", "loc": R("Client::Put") + " · " + R("MasterService::PutStart"), "c": "源码明确"},
    {"k": "KV 租约 10s / 软钉 30min", "v": "default_kv_lease_ttl=10000ms；soft_pin=1800000ms；软钉默认可淘", "loc": L(ST + "src/master.cpp", 59, "10000") + " · " + L(ST + "src/master.cpp", 60, "1800000") + " · " + L(ST + "include/types.h", 101, "= true"), "c": "源码明确"},
    {"k": "淘汰水位 90% / 每轮 5%", "v": "eviction_high_watermark_ratio=0.90, eviction_ratio=0.05", "loc": L(ST + "include/types.h", 102, "0.05") + " · " + L(ST + "include/types.h", 103, "0.90"), "c": "源码明确"},
    {"k": "Master RPC = coro_rpc", "v": "ylt/coro_rpc（C++20 协程），默认端口 50051", "loc": L(ST + "src/rpc_service.cpp", 8, "coro_rpc") + " · " + G("port", "store-master")["loc"], "c": "源码明确"},
    {"k": "TENT/拥塞控制/事件完成默认关", "v": "USE_TENT=OFF, ADAPTIVE_CC=OFF, EVENT_DRIVEN_COMPLETION=OFF", "loc": O("USE_TENT")["loc"] + " · " + O("MOONCAKE_ENABLE_ADAPTIVE_CONGESTION_CONTROL")["loc"] + " · " + O("USE_EVENT_DRIVEN_COMPLETION")["loc"], "c": "源码明确"},
    {"k": "多协议优先级", "v": "hylink 5 > hip/maca/musa/shm 4 > cxl 3 > rdma 2 > tcp 1（需 ENABLE_MULTI_PROTOCOL）", "loc": L(SRC + "multi_transport.cpp", 1340, "hylink") + " · " + O("ENABLE_MULTI_PROTOCOL")["loc"], "c": "源码明确"},
    {"k": "IB_TIMEOUT=14≈67ms", "v": "4.096µs×2^14；注释原话 \"14 preserves the 67 ms default\"", "loc": L(INC + "config.h", 217, "4.096 us"), "c": "注释原话"},
    {"k": "SL 用于 KV/EP 流量隔离", "v": "注释原话：\"steer KV-cache traffic into a different VL than EP all-to-all\"", "loc": L(INC + "config.h", 215, "EP all-to-all"), "c": "注释原话"},
    {"k": "高负载每卡吃 ~2 核", "v": "2 worker 忙轮询各占一核（自旋期）", "loc": L(RD + "worker_pool.cpp", 2041, "MC_RDMA_WORKER_IDLE_SPIN_US"), "c": "推断"},
    {"k": "官方 wheel 编译宏矩阵", "v": "wheel 具体 USE_* 组合", "loc": O("USE_CUDA")["loc"], "c": "未确认"},
    {"k": "PG/EP/Conductor/Reshard 内部实现", "v": "本课未逐模块分析这些组件源码", "loc": L("docs/source/design/architecture.md", 3, "Mooncake"), "c": "未确认"},
]

# ============================================================
# 术语表
# ============================================================
glossary = [
    {"en": "Transfer Engine (TE)", "cn": "传输引擎", "x": "Mooncake 的进程内 C++ 通信库，Segment + BatchTransfer 两个抽象。"},
    {"en": "Segment", "cn": "段 / 可远端访问地址空间", "x": "一个名字（通常 ip:port）对应一组注册过的 buffer + 网卡列表 + 拓扑。"},
    {"en": "SegmentDesc", "cn": "段描述符", "x": "Segment 的 JSON 快照：devices/buffers(rkey)/topology/protocol。"},
    {"en": "BatchTransfer / BatchID", "cn": "批量传输 / 批句柄", "x": "一组请求的提交单位；BatchID 就是 BatchDesc 指针的整数形式。"},
    {"en": "TransferRequest", "cn": "传输请求", "x": "{opcode READ/WRITE, source 本地地址, target_id, target_offset, length}。"},
    {"en": "Slice", "cn": "切片", "x": "请求按 64KB 剁出的传输单位，一片一个 RDMA WR，独立重试。"},
    {"en": "RDMA", "cn": "远程直接内存访问", "x": "网卡直接读写远端注册内存，绕过双方内核与 CPU。"},
    {"en": "One-sided READ/WRITE", "cn": "单边读/写", "x": "对端 CPU 零参与的 RDMA 操作；对端只出网卡和内存。"},
    {"en": "QP (Queue Pair)", "cn": "队列对", "x": "RDMA 连接端点：发送队列+接收队列。RC 类型需状态机建链。"},
    {"en": "RC (Reliable Connection)", "cn": "可靠连接", "x": "QP 传输类型：有序可靠，类似 TCP 语义但硬件实现。"},
    {"en": "CQ / CQE", "cn": "完成队列 / 完成条目", "x": "网卡投递完成通知的队列；poll CQ 收割 WR 结果。"},
    {"en": "PD (Protection Domain)", "cn": "保护域", "x": "MR 与 QP 的隔离容器，同 PD 内才能互相引用。"},
    {"en": "MR / lkey / rkey", "cn": "内存注册 / 本地钥匙 / 远端钥匙", "x": "ibv_reg_mr pin 页面建翻译表；rkey 给对端授权直接访问。"},
    {"en": "GID / LID", "cn": "全局标识 / 本地标识", "x": "RDMA 寻址：RoCE 用 GID（含 IP），IB 用 LID。GID_INDEX 选表项。"},
    {"en": "GPUDirect RDMA", "cn": "GPU 直连 RDMA", "x": "网卡 DMA 直读显存；需 nvidia-peermem 或 dma-buf。"},
    {"en": "dma-buf", "cn": "DMA 缓冲区导出", "x": "Linux 内核跨设备共享内存机制；无 peermem 时注册显存的替代路径。"},
    {"en": "Topology Matrix", "cn": "拓扑矩阵", "x": "{cpu:N/cuda:N → preferred_hca/avail_hca}，近卡优先选路。"},
    {"en": "Rail / 轨道", "cn": "网卡路径对", "x": "「本地卡×对端卡」组合；rail-optimized 网络里同编号卡互联最优。"},
    {"en": "Striping", "cn": "多卡条带化", "x": "切片撒到多张网卡并行，聚合带宽。"},
    {"en": "P2PHANDSHAKE", "cn": "点对点握手模式", "x": "无元数据服务：openSegment 时直接 TCP 互换 SegmentDesc。"},
    {"en": "PD 分离", "cn": "Prefill/Decode 分离", "x": "两阶段拆到不同节点/卡；KV cache 需跨节点传输——TE 的主场景。"},
    {"en": "KV Cache", "cn": "键值缓存", "x": "Transformer 注意力中间态；长 prompt 下体积巨大，是搬运的主角。"},
    {"en": "Mooncake Store", "cn": "分布式 KV 对象池", "x": "Master（控制面）+ Client（数据面）；集群内存池化存 KV。"},
    {"en": "Lease / 租约", "cn": "读保护期", "x": "GetReplicaList 授予；租约内对象免淘汰（默认 10s）。"},
    {"en": "Soft Pin / 软钉", "cn": "热对象标记", "x": "延后淘汰（默认 30min TTL），但默认可被淘。"},
    {"en": "Eviction / 淘汰", "cn": "空间回收", "x": "水位 90% 触发，LRU 每轮淘 5%。"},
    {"en": "SIEVE", "cn": "SIEVE 淘汰算法", "x": "NSDI'24 缓存算法，visited 位近似二次机会，抗扫描；端点缓存默认。"},
    {"en": "Circuit Breaker / 熔断", "cn": "故障路径暂停", "x": "轨道 30s / context 5s / 连接 TTL 可配；暂停期走别路。"},
    {"en": "Backpressure / 背压", "cn": "深度限流", "x": "QP 256 WR / CQ 4096 CQE 上限，满了 slice 留队列。"},
    {"en": "Relaxed Ordering", "cn": "PCIe 松弛序", "x": "允许 PCIe 写乱序完成提吞吐；需 ibv_reg_mr_iova2。"},
    {"en": "ECMP", "cn": "等价多路径", "x": "交换机按五元组哈希分流；改 QP UDP 源端口可分散路径。"},
    {"en": "SL / TC / VL", "cn": "服务级别 / 流量类 / 虚拟通道", "x": "IB SL→VL、RoCE TC→DSCP，网络级 QoS 隔离。"},
    {"en": "TENT", "cn": "新一代引擎", "x": "Transfer Engine Next；USE_TENT 构建 + MC_USE_TENT 启用，默认关。"},
    {"en": "coro_rpc", "cn": "协程 RPC 框架", "x": "ylt 库的 C++20 协程 RPC；Store Master 用它，TE 握手不用。"},
    {"en": "GIL", "cn": "全局解释器锁", "x": "Python 线程锁；绑定层传输时释放，推理与搬运可并行。"},
    {"en": "Unsignaled WR", "cn": "免信号工作请求", "x": "不产生 CQE 的 WR，每 N 个信号一次省 CQ 带宽。"},
    {"en": "Watermark / 水位", "cn": "触发阈值", "x": "提交水位=max_wr×num_qp 批量 flush；淘汰水位=池占用 90%。"},
]

# ============================================================
# 自检清单
# ============================================================
checklist = [
    {"i": "TE 是进程内库，无独立传输进程", "c": "源码支撑", "loc": INC + "transfer_engine.h:92", "n": "类定义与 init 签名；master 才有 main"},
    {"i": "globalConfig 用 call_once 一次性加载 env", "c": "源码支撑", "loc": R("globalConfig"), "n": "std::call_once + loadGlobalConfig"},
    {"i": f"83 个 GlobalConfig 字段、{len(FACTS['envVars'])} 个环境变量（TE src 扫描）", "c": "源码支撑", "loc": S("GlobalConfig") + " · " + R("loadGlobalConfig"), "n": "脚本正则解析 config.h/config.cpp 及 TE src 全部 getenv 计数"},
    {"i": "切片默认 65536，尾片 ≤64K+16K 合并", "c": "源码支撑", "loc": S("SliceLengthCalculator") + " · " + L(INC + "config.h", 92, "slice_size = 65536"), "n": "calculate() 的 remaining<=block+fragment 分支"},
    {"i": "切片边界对齐两端 MR 边界", "c": "源码支撑", "loc": L(RD + "rdma_transport.cpp", 180, "bytesUntilBufferEnd"), "n": "src_rem/tgt_rem 取 min"},
    {"i": "BatchID 是 BatchDesc 指针", "c": "源码支撑", "loc": L(INC + "transport/transport.h", 179, "reinterpret_cast"), "n": "toBatchDesc 直接 cast"},
    {"i": "指针句柄为省热路径查表", "c": "注释原话", "loc": L(INC + "transport/transport.h", 169, "bypasses any map or lookup"), "n": "注释原文"},
    {"i": "每端点 2 QP、每卡 2 worker+1 monitor", "c": "源码支撑", "loc": L(INC + "config.h", 61, "= 2") + " · " + L(RD + "worker_pool.cpp", 765, "transferWorker"), "n": "默认值+线程创建"},
    {"i": "同 peer 哈希到固定 worker", "c": "源码支撑", "loc": R("RdmaContext::postingThreadForPeer"), "n": "std::hash % worker_count"},
    {"i": "worker 空闲自旋 100ms 再挂起", "c": "源码支撑", "loc": R("WorkerPool::transferWorker"), "n": "idle_spin_ns + cond_var_.wait_for"},
    {"i": "高负载每卡约吃 2 CPU 核", "c": "推断", "loc": R("WorkerPool::transferWorker"), "n": "由忙轮询循环结构推出，未实测"},
    {"i": "首次传输走 TCP 握手换 QP 参数", "c": "源码支撑", "loc": R("RdmaEndPoint::setupConnectionsByActive") + " · " + R("TransferMetadata::sendHandshake"), "n": "握手→doSetupConnection→modify_qp"},
    {"i": "QP 状态机推到 RTS 才可传", "c": "源码支撑", "loc": L(RD + "rdma_endpoint.cpp", 496, "ibv_modify_qp"), "n": "INIT/RTR/RTS 三段 modify"},
    {"i": "READ/WRITE 单边、对端不发 recv", "c": "注释原话", "loc": L(INC + "config.h", 71, "never posts a receive"), "n": "max_recv_wr 注释"},
    {"i": "wr_id 放 Slice 指针", "c": "源码支撑", "loc": L(RD + "rdma_endpoint.cpp", 1424, "wr.wr_id"), "n": "wr_id=(uint64_t)slice"},
    {"i": "WR 链一次 ibv_post_send", "c": "源码支撑", "loc": L(RD + "rdma_endpoint.cpp", 1448, "ibv_post_send"), "n": "wr.next 串链"},
    {"i": "GPU 注册按 peermem 模块探测选路", "c": "源码支撑", "loc": L(SRC + "config.cpp", 126, "peerMemoryModuleLoaded"), "n": "/sys/module 存在性检查"},
    {"i": "无 peermem 时 ibv_reg_mr 会 EFAULT", "c": "注释原话", "loc": L(SRC + "config.cpp", 141, "EFAULT"), "n": "loadGlobalConfig 注释"},
    {"i": "Relaxed Ordering 需 ibv_reg_mr_iova2", "c": "源码支撑", "loc": L(RD + "rdma_transport.cpp", 209, "dlsym"), "n": "dlsym 探测"},
    {"i": "拓扑 resolve 排序保证两端编号一致", "c": "注释原话", "loc": L(SRC + "topology.cpp", 1064, "Sorted, not matrix_ order"), "n": "注释详述 unordered_map 迭代序问题"},
    {"i": "选卡首发 preferred 随机、重试轮换", "c": "源码支撑", "loc": R("Topology::selectDevice"), "n": "retry_count==0 随机 else 取模轮换"},
    {"i": "MC_PATH_ROUNDROBIN 改轮转", "c": "源码支撑", "loc": L(SRC + "topology.cpp", 798, "MC_PATH_ROUNDROBIN"), "n": "构造函数读 env"},
    {"i": "端点缓存默认 SIEVE 容量 65536", "c": "源码支撑", "loc": L(INC + "config.h", 211, "SIEVE") + " · " + L(INC + "config.h", 60, "65536"), "n": "默认值"},
    {"i": "轨道熔断 30s、context 熔断 5s", "c": "源码支撑", "loc": L(INC + "config.h", 104, "= 30") + " · " + L(INC + "config.h", 160, "= 5000"), "n": "默认值+monitorWorker 恢复"},
    {"i": "conn_pause 默认关，k8s 滚动重启建议开", "c": "注释原话", "loc": L(INC + "config.h", 123, "rolling restart"), "n": "注释给的场景"},
    {"i": "重试 9 次耗尽才 FAILED", "c": "源码支撑", "loc": L(INC + "config.h", 93, "= 9") + " · " + R("WorkerPool::redispatch"), "n": "max_retry_cnt 判定"},
    {"i": "freeBatchID 可能延迟回收", "c": "源码支撑", "loc": R("MultiTransport::freeBatchID"), "n": "BatchCleanupDeferred + 后台线程"},
    {"i": "元数据四后端，默认构建只编 HTTP", "c": "源码支撑", "loc": O("USE_HTTP")["loc"] + " · " + O("USE_ETCD")["loc"] + " · " + O("USE_REDIS")["loc"], "n": "CMake 默认值"},
    {"i": "P2P 模式数据面不变", "c": "推断", "loc": L(SRC + "transfer_metadata.cpp", 1390, "exchangeMetadata"), "n": "P2P 只改描述符获取分支；transport 层无感知"},
    {"i": "metacache 默认开、刷新默认关", "c": "源码支撑", "loc": L(INC + "config.h", 111, "metacache = true") + " · " + L(INC + "config.h", 116, "= 0"), "n": "默认值"},
    {"i": "缓存失效靠失败路径 force_update 兜底", "c": "源码支撑", "loc": L(RD + "worker_pool.cpp", 898, "true)"), "n": "selectPeerDevice 失败后 getSegmentDescByID(id,true)"},
    {"i": "新式 RPC 端口随机 15000-17000，init 的 port 参数被忽略", "c": "源码支撑", "loc": L(SRC + "transfer_engine_impl.cpp", 215, "(void)(rpc_port)"), "n": "显式 void 掉参数"},
    {"i": "端口校验拒绝 ephemeral 区间", "c": "源码支撑", "loc": R("ValidatePortRange"), "n": "32768-60999 拒绝"},
    {"i": "Python 同步超时 30s+1s/GiB 是绑定层的", "c": "源码支撑", "loc": L(IT + "transfer_engine/transfer_engine_py.cpp", 1083, "1GiB per second"), "n": "transferSync 内联计算"},
    {"i": "Python 传输释放 GIL", "c": "源码支撑", "loc": L(IT + "transfer_engine/transfer_engine_py.cpp", 1008, "gil_scoped_release"), "n": "函数首行"},
    {"i": "Python 层按网卡数重试", "c": "源码支撑", "loc": L(IT + "transfer_engine/transfer_engine_py.cpp", 1030, "numContexts() + 1"), "n": "max_retry=numContexts+1"},
    {"i": "notify RDMA 成功≠对端收到", "c": "注释原话", "loc": L(INC + "transfer_engine.h", 321, "queued on the notification QP"), "n": "API 注释"},
    {"i": "Store 两阶段写，Master 不碰字节", "c": "源码支撑", "loc": R("Client::Put") + " · " + R("Client::TransferData"), "n": "PutStart→TransferWrite→PutEnd 链"},
    {"i": "Master RPC 用 coro_rpc", "c": "源码支撑", "loc": L(ST + "src/rpc_service.cpp", 8, "coro_rpc"), "n": "include 与 server 类型"},
    {"i": "租约 10s/软钉 30min/软钉默认可淘", "c": "源码支撑", "loc": L(ST + "src/master.cpp", 59, "10000") + " · " + L(ST + "include/types.h", 101, "= true"), "n": "常量定义"},
    {"i": "淘汰水位 90% 每轮 5%", "c": "源码支撑", "loc": L(ST + "include/types.h", 102, "0.05") + " · " + L(ST + "include/types.h", 103, "0.90"), "n": "常量定义"},
    {"i": "Store memcpy 捷径 TCP-only 自动开", "c": "源码支撑", "loc": L(ST + "src/transfer_task.cpp", 1161, "isTcpOnly"), "n": "memcpy_enabled_=engine_.isTcpOnly()"},
    {"i": "IB_TIMEOUT=14 是指数≈67ms", "c": "注释原话", "loc": L(INC + "config.h", 217, "4.096 us * 2^n"), "n": "公式注释"},
    {"i": "SL 可隔离 KV 与 EP 流量", "c": "注释原话", "loc": L(INC + "config.h", 215, "EP all-to-all"), "n": "ib_service_level 注释"},
    {"i": "TENT/自适应拥塞控制/事件完成默认全关", "c": "源码支撑", "loc": O("USE_TENT")["loc"] + " · " + O("MOONCAKE_ENABLE_ADAPTIVE_CONGESTION_CONTROL")["loc"] + " · " + O("USE_EVENT_DRIVEN_COMPLETION")["loc"], "n": "CMake OFF"},
    {"i": "默认构建 Slice 无拥塞控制字段", "c": "源码支撑", "loc": L(INC + "transport/transport.h", 225, "#ifdef"), "n": "条件编译块"},
    {"i": "EFA/CXI 构建 mr_key_t 是 64 位", "c": "源码支撑", "loc": L(INC + "transport/transport.h", 212, "USE_EFA"), "n": "#if defined 分支"},
    {"i": "MC_MAX_WR 对 EFA 有特例", "c": "注释原话", "loc": L(INC + "config.h", 64, "EFA's transmit depth"), "n": "max_wr_from_env 注释"},
    {"i": "多协议优先级 hylink>hip>shm>cxl>rdma>tcp", "c": "源码支撑", "loc": L(SRC + "multi_transport.cpp", 1340, "hylink"), "n": "protocol_priority lambda"},
    {"i": "亲和开关互斥同开双失效", "c": "源码支撑", "loc": L(SRC + "config.cpp", 679, "cannot be enabled"), "n": "loadGlobalConfig 冲突检查"},
    {"i": "TE 指标默认关且需显式端口", "c": "源码支撑", "loc": L(SRC + "transfer_engine_metrics.cpp", 88, "MC_TE_METRIC") + " · " + L("docs/source/getting_started/observability.md", 343, "MC_TE_METRIC_HTTP_PORT"), "n": "fromEnv + 文档"},
    {"i": "master 指标端口 9003", "c": "源码支撑", "loc": L(ST + "include/config/metrics_bootstrap_config.h", 11, "9003"), "n": "kDefaultPort"},
    {"i": "bench 双进程 target 先起", "c": "源码支撑", "loc": L("docs/source/design/transfer-engine/transfer-engine-bench-tuning.md", 24, "mode=target"), "n": "官方指南"},
    {"i": "官方 wheel 的编译宏组合", "c": "未确认", "loc": O("USE_CUDA")["loc"], "n": "未找到 wheel 构建参数清单，不编"},
    {"i": "PG/EP/Conductor/Reshard 内部机制", "c": "未确认", "loc": L("docs/source/design/architecture.md", 3, "Mooncake"), "n": "本课范围外，仅按架构文档概述"},
    {"i": "具体带宽/延迟数字", "c": "未确认", "loc": L("docs/source/design/transfer-engine/transfer-engine-bench-tuning.md", 12, "micro-benchmark"), "n": "源码不含性能承诺；以 bench 实测为准"},
]

# ============================================================
# 装配
# ============================================================
structs_js = []
STRUCT_NOTES = {
    "GlobalConfig": "进程级配置单例：83 个字段全部来自环境变量或默认值，call_once 定型后只读（updateGlobalConfig 按设备能力收缩个别项）。",
    "TransferRequest": "用户下的「订单」：READ/WRITE + 本地地址 + 目标 segment/offset + 长度。nic_hint/transport_hint 是可选建议。",
    "TransferStatus": "轮询结果：状态枚举 + 已传字节数。",
    "Slice": "64KB 传输单位。union 按 transport 复用同一块内存（rdma/tcp/local/nvmeof…）；markSuccess/markFailed 自删（线程本地缓存回收）。",
    "TransferTask": "每 request 一个：slice 计数器（volatile+原子操作）是终态判定的唯一依据；析构归还所有 slice。",
    "BatchDesc": "批描述符：task_list + 完成计数 + 事件通知状态。BatchID 就是它的指针；active_completion_callbacks 是防 free 竞态的 pin 计数。",
    "SegmentDesc": "segment 的「地址簿快照」：devices+buffers(rkey)+topology。发布后冻结，缓存共享 shared_ptr。",
    "BufferDesc": "一块注册内存：addr/length + 每张网卡的 lkey/rkey 数组（下标=HCA 索引）。",
    "HandShakeDesc": "QP 建链载荷：qp_num[]/gid/lid/nic_path，TCP+JSON 传输。",
    "NotifyDesc": "应用层通知：name+msg，走 RDMA CtrlChannel 或 TCP 回落。",
    "RpcMetaDesc": "「名字→ip:port」条目，元数据服务里的查号记录。",
    "DeviceDesc": "一张网卡的 RDMA 寻址信息（gid/lid/port）。",
    "TopologyEntry": "一个内存位置的选卡表：preferred（近）/avail（远）两档。",
    "SliceLengthCalculator": "切片长度计算：min(64K, 源MR剩余, 目标MR剩余)，尾片合并。",
    "Segment": "Store 客户端贡献给池子的一段内存（name+base+size）。",
    "ReplicateConfig": "Put 的副本策略：副本数/偏好 segment/软钉等。",
}
for s in FACTS["structs"]:
    structs_js.append({
        "type": s["name"], "loc": s["loc"],
        "note": STRUCT_NOTES.get(s["name"], ""),
        "fields": [{"name": f["name"], "type": f["type"],
                    "comment": (f["default"] or "") + (" // " + f["comment"] if f["comment"] else ""),
                    "line": f["line"]} for f in s["fields"]],
    })

meta = {
    "version": "main", "commit": FACTS["baseline"]["commit"],
    "date": FACTS["baseline"]["date"],
    "teFiles": FACTS["baseline"]["teFiles"], "teLoc": FACTS["baseline"]["teLoc"],
    "storeFiles": FACTS["baseline"]["storeFiles"], "storeLoc": FACTS["baseline"]["storeLoc"],
    "envCount": len(FACTS["envVars"]), "cfgCount": len(FACTS["configFields"]),
    "gflagCount": len(FACTS["gflags"]), "optCount": len(FACTS["cmakeOptions"]),
    "symbolCount": len(refs.USED), "stepCount": len(steps),
    "paramCount": len(params), "pybindCount": len(FACTS["pybind"]),
}

data = {
    "meta": meta, "steps": steps, "modules": modules, "params": params,
    "criteria": criteria, "facts": facts_rows, "structs": structs_js,
    "glossary": glossary, "checklist": checklist,
    "allEnvs": FACTS["envVars"], "allGflags": FACTS["gflags"],
    "allOptions": FACTS["cmakeOptions"], "enums": FACTS["enums"],
    "pybind": FACTS["pybind"],
}

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    f.write("window.MOONCAKE = ")
    json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    f.write(";\n")
print(f"data.js written: {len(steps)} steps, {len(modules)} modules, "
      f"{len(params)} curated params, {len(facts_rows)} facts, "
      f"{len(checklist)} checklist items, {len(refs.USED)} verified refs")