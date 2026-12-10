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
from refs import ref, line_ref, cs, param, lparam, doc, struct, FACTS

OUT = os.path.join(os.path.dirname(__file__), "..", "assets", "data.js")


def R(symbol):
    return "nccl/" + ref(symbol)


def L(path, line, expect):
    return "nccl/" + line_ref(path, line, expect)


def C(key):
    return "nccl/" + cs(key)


def P(env, note, c, I, F, T=False, resolve=None):
    p = param(env)
    d = resolve if resolve else p["default"]
    return {"n": env, "d": d, "x": note, "c": c, "I": I, "F": F, "T": T, "loc": "nccl/" + p["loc"]}


def LP(env, note, c, I, F, T=False):
    p = lparam(env)
    return {"n": env, "d": p["default"], "x": note, "c": c, "I": I, "F": F, "T": T, "loc": "nccl/" + p["loc"]}


def DP(env, note, c, I, F, T=False, resolve=None):
    p = param(env)
    d = resolve if resolve else p["default"]
    return {"n": env, "d": d, "x": note, "c": c, "I": I, "F": F, "T": T, "loc": "nccl/" + p["loc"]}


META = FACTS["meta"]

# ============================================================
# 主流程：跨机 AllReduce 组网视角 18 步
# 前 12 步初始化铺路（每 communicator 一次），后 6 步每次通信都走。
# fast=True 进入「快速路径」（有状态变更/组网决策的关键步）
# ============================================================
STEPS = [
    dict(n=1, phase="引导", actor="rank0 进程", fast=True,
         title="ncclGetUniqueId + bootstrap：TCP 环让全员互相认识",
         io="输入: 无 → 处理: root 监听、各 rank 上报地址、建 rank i→i+1 socket 环 → 输出: bootstrapState.ring",
         why="跨机组网的第一张网是<b>普通 TCP</b>（管理网/带内网都行），不是 IB。它只干两件事：交换 peerInfo、交换拓扑与图结果。走哪块网卡由 NCCL_SOCKET_IFNAME 决定——默认算法偏好 ib 前缀接口、排除 lo 和 docker*。",
         loc=C("socketIfname") + " · " + R("bootstrapInit"),
         fastNote="这条 TCP 网与后面跑数据的 RDMA 网是两张网。机房里「管理网通、计算网不通」时，症状就是卡在这一步之后。"),
    dict(n=2, phase="引导", actor="每个 rank", fast=True,
         title="AllGather1：交换 peerInfo，hostHash 划出机器边界",
         io="输入: 本 rank 的 {busId, hostHash, gdrSupport, fabricInfo…} → 处理: TCP 环转 nranks 圈 → 输出: 全员 peerInfo[]",
         why="hostHash 相同 = 同机（后面 XML 融合、SHM 传输都以它划界）；busId 定位 PCIe 位置；gdrSupport 标记网卡能否直读显存；fabricInfo 用于 MNNVL（跨机 NVLink 域）判断。30 个字段全表见数据结构浏览器。",
         loc=C("initAllGather1") + " · " + "nccl/" + struct("ncclPeerInfo")["loc"]),
    dict(n=3, phase="拓扑", actor="每个 rank", fast=True,
         title="ncclTopoGetSystem：从 /sys 画出本机硬件地图",
         io="输入: /sys/bus/pci 树 + NVML NVLink 查询 + 网络插件上报 → 处理: 生成本 rank XML → 输出: 单机拓扑 XML",
         why="每个 rank 只探测自己的 GPU（ncclTopoFillGpu → ncclTopoGetXmlFromSys 沿 PCI 父桥一路上溯到 CPU/NUMA），NIC 由网络插件 getProperties 上报（含 speed/guid/rail 信息）。NCCL_TOPO_FILE 可直接喂 XML 跳过探测——虚拟机/容器里 /sys 不完整时的救命稻草；默认还会尝试 /var/run/nvidia-topologyd/virtualTopology.xml。",
         loc=R("ncclTopoGetSystem") + " · " + C("sysfsProbe") + " · " + C("topoFileEnv") + " · " + C("topoDefaultXml")),
    dict(n=4, phase="拓扑", actor="同机各 rank", fast=False,
         title="XML 融合：同机 8 个 rank 的局部地图拼成整机地图",
         io="输入: 8 份局部 XML → 处理: bootstrapIntraNodeAllGather + ncclTopoFuseXml 逐份合并 → 输出: 整机 XML → ncclTopoSystem",
         why="源码注释原话：“Detect only the GPU managed by this process. We'll get any others through XML fusion.”——每人只画自己那一角，靠融合拼全景。MNNVL 场景下融合范围是整个 NVLink clique（可跨机）。融合完 ncclTopoGetSystemFromXml 把 XML 变成带 10 类节点（GPU/PCI/NVS/CPU/NIC/NET/GIN/RMA/DEV/CXB）的图。",
         loc=C("topoFusion") + " · " + C("topoFuseLoop") + " · " + C("topoFromXml") + " · " + C("cpuNumaCmt"),
         fastNote="注意 CPU 节点的注释原话是 “Actually NUMA domains”——拓扑里的 CPU 是 NUMA 域，不是物理插槽数。"),
    dict(n=5, phase="拓扑", actor="每个 rank", fast=True,
         title="ComputePaths：给每对 GPU/NIC 标「距离等级」",
         io="输入: 拓扑图 → 处理: 从每个节点 BFS，路径类型取沿途最差链路 → 输出: paths[类型][对端] 矩阵",
         why="距离等级就是组网的核心语言：NVL=NVLink 直达，PIX=同一 PCIe switch，PXB=穿多级 PCIe switch 不过 CPU，PHB=过 CPU root complex，SYS=跨 NUMA（走 UPI）。判定代码：PCI→PCI 记 PXB、经 CPU 记 PHB。等级数字越大越慢，后面所有选路决策都拿它当尺子。",
         loc=R("ncclTopoComputePaths") + " · " + R("ncclTopoSetPaths") + " · " + C("pathPxb") + " · " + C("pathPhb") + " · " + L("src/include/graph.h", 120, "PATH_LOC")),
    dict(n=6, phase="拓扑", actor="每个 rank", fast=False,
         title="PXN 铺路：给「借邻居 GPU 出网」预建路径",
         io="输入: GPU→NIC 路径矩阵 → 处理: 满足 4 条件则 addInterStep 插入中间 GPU → 输出: PATH_PXN 型路径",
         why="rail-optimized 组网的软件配套：GPU0 的数据想走 rail3 的网卡？先经 NVLink 把数据搬到 GPU6（它和 NIC3 同 PCIe switch），再从 NIC3 出网。4 个条件（注释原话）：(1) 邻居到 NIC 是 PXB 级且 GDR 可用 (2) 邻居和我 NVLink 直达 (3) 同机 (4) 邻居带宽更高或能避免过 CPU。这就是「跨 rail 流量在机内消化，不占交换机」的实现。",
         loc=C("pxnComment") + " · " + C("pxnCond1") + " · " + C("pxnCond2") + " · " + C("pxnCond4") + " · " + C("pxnType")),
    dict(n=7, phase="拓扑", actor="每个 rank", fast=True,
         title="GDR 判定 + Trim：网卡直读显存的资格审查，再剪枝重算",
         io="输入: paths 矩阵 + gdrSupport → 处理: 距离≤PXB 才开 GDR；砍掉无关 GPU/NIC → 输出: 干净的图",
         why="GDR（GPUDirect RDMA）不是有卡就行：双方支持 + 距离够近（默认门槛 PATH_PXB，即 GPU 和 NIC 要在同一 PCIe switch  subtree 下）。PXN 场景按中间 GPU 到 NIC 的距离算。距离太远就绕 CPU 内存中转（addInterStep 走 CPU）。Trim 后重算一遍 paths——这就是 init 里 ComputePaths 出现两次的原因。",
         loc=R("ncclTopoCheckGdr") + " · " + C("gdrLevelDefault") + " · " + C("gdrDistance") + " · " + C("gdrPxnProxy") + " · " + C("initTrim") + " · " + C("initComputePaths2")),
    dict(n=8, phase="搜索", actor="每个 rank", fast=True,
         title="ncclTopoCompute：回溯搜索，把硬件图「编译」成 Ring/Tree",
         io="输入: 带宽度/距离的图 + 带宽档位数组 → 处理: 从最高档往低试，followPath 扣带宽、失败回溯 → 输出: ringGraph/treeGraph",
         why="搜索目标：找经过所有 GPU 的回路/树，使最窄链路尽量宽。带宽档位是硬编码数组（H100 跨机档从 48.0 GB/s 起：48/45/42/40/30/24…），不是连续优化。有预算：单次搜索 16384 步、全局 524288 步（注释原话 “Try to keep all searchs within one second”）。找不到就降档、放宽距离等级、再试 crossNic。",
         loc=R("ncclTopoCompute") + " · " + R("ncclTopoSearchRec") + " · " + C("searchTimeoutCmt") + " · " + L("src/graph/search.cc", 1194, "speedArrayInter") + " · " + C("searchBwDecrease")),
    dict(n=9, phase="搜索", actor="每个 rank", fast=True,
         title="rail 约束进搜索：CheckNet 拒绝跨 rail / 跨 plane 配对",
         io="输入: 候选 NIC 对 (本端 net, 对端 net) → 处理: planeId 必须相同；CROSS_NIC=0 时 railId 必须相同 → 输出: 合法出网口对",
         why="这是 rail-optimized 组网在源码里的落点：railId 由网卡 guid 哈希生成（同型号同位置的卡在各机器上得到相同 rail 编号），planeId 区分双口卡的两个口。注释原话 “Different hosts have the same rails.”——A 机 rail0 只和 B 机 rail0 说话，流量永远留在自己那台 leaf 交换机上。",
         loc=R("ncclTopoSearchCheckNet") + " · " + C("checkNetPlane") + " · " + C("checkNetRail") + " · " + C("railKey") + " · " + C("railKeyIndex")),
    dict(n=10, phase="搜索", actor="每个 rank", fast=False,
         title="NVLS/CollNet 图：在网归约的备选方案",
         io="输入: NVSwitch 节点/SHARP 插件能力 → 处理: 各自再搜一张图 → 输出: nvlsGraph/collNetGraph",
         why="NVLS 让 NVSwitch 芯片自己算加法（GPU 只发一份数据）；CollNet 让 IB 交换机算（SHARP）。两者都是「把归约从 GPU 搬到交换芯片」，但一个在机内 NVLink 域、一个跨机 IB 域。硬件不支持就跳过，不影响 Ring/Tree。",
         loc=C("initNvlsCompute") + " · " + R("ncclNvlsInit") + " · " + P("NCCL_COLLNET_ENABLE", "", "", 0, 0)["loc"]),
    dict(n=11, phase="建链", actor="全体 rank", fast=True,
         title="AllGather3 + Postset：各机搜索结果拼成全局环/树",
         io="输入: 每 rank 的 topoRanks（本机环序/出入口 NIC）→ 处理: TCP 环 AllGather + 奇偶机交换 channel → 输出: 全局 ring/tree 连接表",
         why="每台机器独立搜索，结果要拼起来：Postset 把各机的环按「出网口→对端入网口」缝合。注释原话 “Alternate rings to avoid crossing rails.”——奇数号机把相邻两个 channel 的收发口对调，让双向流量摊到不同 rail，避免所有机器的 channel0 都挤 rail0。",
         loc=C("initAllGather3") + " · " + R("ncclTopoPostset") + " · " + C("alternateRings") + " · " + C("exchangeRing")),
    dict(n=12, phase="建链", actor="每对相邻 rank", fast=True,
         title="selectTransport + IB QP：跨机链路用 RC QP 建起来",
         io="输入: 全局连接表 → 处理: 按 P2P→SHM→NET 顺序 canConnect，NET 走 ibv_modify_qp INIT→RTR→RTS → 输出: 每 channel 的可用连接",
         why="传输选择是硬编码优先级数组：同机 NVLink/PCIe 用 P2P，同机无 P2P 用 SHM，跨机只能 NET。IB 侧建的是 RC（可靠连接）QP，每连接默认 1 个 QP（IB_QPS_PER_CONNECTION，多 QP 用于给交换机提供路由熵）。QP 建链超时最常见的报错提示直接写着：可能是 NIC 没有跨 rail 连通，试试 NCCL_CROSS_NIC=0。",
         loc=C("transportsArray") + " · " + C("canConnectLoop") + " · " + C("ibQpRc") + " · " + C("ibRailHint") + " · " + DP("NCCL_IB_QPS_PER_CONNECTION", "", "", 0, 0)["loc"]),
    dict(n=13, phase="通信", actor="应用进程", fast=True,
         title="ncclAllReduce enqueue：选算法/协议，下发 kernel + proxy op",
         io="输入: (sendbuff, recvbuff, count, dtype, op, comm, stream) → 处理: tuning 按消息大小/拓扑选 Ring/Tree/NVLS × LL/LL128/Simple → 输出: GPU kernel 启动 + proxy 任务入队",
         why="组网成果在这里变现：初始化搜出的图决定 Ring 走哪几张卡哪几个口，tuning 决定这次通信用什么算法协议。大消息 AllReduce 通常 Ring+Simple（带宽最优），小消息 Tree+LL（延迟最优）。NCCL_ALGO/NCCL_PROTO 可强制指定。",
         loc=L("src/tuning/cost_model.cc", 366, 'ncclGetEnv("NCCL_ALGO")') + " · " + L("src/tuning/cost_model.cc", 365, 'ncclGetEnv("NCCL_PROTO")')),
    dict(n=14, phase="通信", actor="GPU kernel", fast=True,
         title="机内段：ReduceScatter 沿 NVLink 环归约",
         io="输入: 8 卡各自的梯度 → 处理: Ring 的机内段每步收一块、加一块、发一块 → 输出: 每卡持有 1/8 的「机内部分和」",
         why="Ring AllReduce = ReduceScatter + AllGather 两阶段。机内段全程 NVLink（H100 每卡 900GB/s 双向），不碰网卡。8 卡机内归约完成后，只有「边界 GPU」的数据需要出机——这就是为什么组网带宽需求远小于机内带宽。",
         loc=R("ncclTopoCompute") + " · " + L("src/graph/topo.h", 24, "SM90_NVLINK_BW"),
         fastNote="机内 NVLink 带宽（~450GB/s 单向）与跨机 IB（NDR 每口 ~50GB/s）差约一个数量级，这个落差就是所有组网设计的出发点。"),
    dict(n=15, phase="通信", actor="proxy 线程 + IB 网卡", fast=True,
         title="跨机段：沿 rail 把部分和送到下一台机器",
         io="输入: 边界 GPU 的部分和 + connFifo 槽位 → 处理: proxy ibv_post_send，GDR 时网卡直读显存 → 输出: RDMA WRITE 落入对端 buff",
         why="rail-optimized 下这一步的流量只过一台 leaf 交换机（同 rail 的 32 台机器挂同一组 leaf），一跳直达；只有跨 rail 流量才上 spine。GDR 开着时数据不经过 CPU 内存，PCIe 只走一次。QP 的 SL/TC 字段决定流量进哪条 QoS 队列（RoCE 下映射 DSCP/PFC 优先级）。",
         loc=C("ibQpRc") + " · " + DP("NCCL_IB_TC", "", "", 0, 0)["loc"] + " · " + DP("NCCL_IB_SL", "", "", 0, 0)["loc"]),
    dict(n=16, phase="通信", actor="IB 网卡 → 对端 proxy", fast=False,
         title="CQE 完成通知：tail 前进，槽位可复用",
         io="输入: 网卡 CQ 完成事件 → 处理: proxy poll CQ → 更新 connFifo tail → 输出: GPU kernel 可写下一块",
         why="发送端网卡把数据 WRITE 进对端缓冲后产生 CQE，proxy 轮询到就推进 tail。GPU kernel 与 proxy 之间靠这个 8 槽 FIFO 解耦——GPU 不等网卡，网卡不等 GPU，各自流水。IB_TIMEOUT（默认 20 ≈ 4.3s）就是等对端 ACK 的耐心上限。",
         loc=DP("NCCL_IB_TIMEOUT", "", "", 0, 0)["loc"] + " · " + DP("NCCL_IB_RETRY_CNT", "", "", 0, 0)["loc"]),
    dict(n=17, phase="通信", actor="GPU kernel", fast=True,
         title="机内段：AllGather 把完整结果广播回 8 卡",
         io="输入: 每卡 1/8 的「全局和」 → 处理: 再沿环转一圈，只复制不相加 → 输出: 8 卡各持完整归约结果",
         why="ReduceScatter 之后每卡拿到的 1/8 已经是「所有机器所有卡」的和（跨机段在环上转了 nNodes 步），AllGather 只需机内再传一圈。总通信量 2×(N-1)/N×数据量，这是 Ring 算法带宽最优的数学来源。",
         loc=R("ncclTopoCompute"),
         fastNote="Tree 算法则是另一棵树：机内二叉树 + 跨机链，延迟 O(log N)，小消息更快；大消息还是 Ring 赢。"),
    dict(n=18, phase="通信", actor="应用进程", fast=True,
         title="stream 同步返回：训练进入下一步",
         io="输入: cudaStreamSynchronize / event → 处理: kernel 完成信号 → 输出: recvbuff 里是全局平均梯度",
         why="至此一次跨机 AllReduce 完成。稳态路径上没有 syscall、没有 TCP、没有内核驱动参与——数据面是 GPU kernel 读写显存 + 网卡 RDMA，控制面（TCP/QP 管理）早在初始化就退场了。组网质量直接决定第 15 步的耗时占比。",
         loc=C("transportsArray")),
]

# ============================================================
# 模块页（9 个）
# ============================================================
MODULES = []

MODULES.append(dict(
    id="m1", tag="整体架构", title="全景：一台机器到一万张卡，中间隔着什么",
    lead="智算集群不是「很多台服务器插上网线」。它是三层带宽差一个数量级的互联体系（NVLink 域 → rail 计算网 → spine），加三张职责分离的网络（计算/存储/管理），再加一套把硬件拓扑「编译」成通信方案的软件（NCCL 图搜索）。",
    analogy="把一个智算集群想成一座<b>物流园区</b>：每台 8 卡服务器是一栋厂房，厂房内部 8 个车间之间有高速传送带（NVLink，900GB/s）；厂房之间有 8 条专属货运通道（8 张 IB 网卡，各 50GB/s），同号通道直连同一个分拣中心（rail leaf 交换机）；分拣中心之间才有高速公路（spine）。仓库（存储网）和物业办公（管理网）走另外的路，不和货运抢道。",
    def_="智算中心（AI Computing Center）：以 GPU/NPU 集群为核心、以 RDMA 无损网络为互联底座、面向大模型训练/推理的数据中心。核心矛盾：<b>集合通信（AllReduce 等）要求所有卡同步交换数据，网络最窄处决定整体速度</b>。",
    purpose=[
        {"t": "p", "x": "三个数字先记住（H100 世代）：机内 NVLink 每卡 <b>900GB/s 双向</b>；跨机 IB NDR 每口 <b>400Gb/s = 50GB/s</b>；8 口合计 400GB/s。机内:机外 ≈ 9:1（单向口径）。这个落差决定了：能不出机的流量绝不出机，必须出机的流量走最短路。"},
        {"t": "p", "x": "NCCL 源码里这个落差直接可见：SM90_NVLINK_BW = 20.6（GB/s，单链路单方向建模值）× 18 条链路，而 NET_BW 注释写着 “100Gbit” = 12.0 GB/s。搜索算法的带宽档位数组跨机最高档 48.0，机内（SM90）最高档 60.0。"},
        {"t": "note", "kind": "src", "x": "带宽常量与档位数组全部脚本抓取自 " + L("src/graph/topo.h", 24, "SM90_NVLINK_BW") + " 与 " + L("src/graph/search.cc", 1199, "sm90SpeedArrayIntra") + "，见 12 节全量表。"},
    ],
    files=[
        {"loc": R("ncclTopoGetSystem"), "what": "拓扑探测总入口：/sys + NVML + 插件 → XML → 图"},
        {"loc": R("ncclTopoComputePaths"), "what": "距离等级矩阵：所有选路决策的尺子"},
        {"loc": R("ncclTopoCompute"), "what": "图搜索：硬件图 → Ring/Tree/NVLS 通信图"},
        {"loc": C("transportsArray"), "what": "传输优先级：P2P → SHM → NET（跨机唯一选择）"},
        {"loc": L("src/include/graph.h", 113, "NCCL_TOPO_MAX_NODES"), "what": "容量上限 640 节点/576 GPU（注释：NVLD144 留余量）"},
    ],
    params=[
        {"name": "NCCL_TOPO_FILE", "default": "未设=自动探测", "note": "喂一份 XML 跳过探测，容器/VM 救急", "loc": C("topoFileEnv")},
        {"name": "NCCL_SOCKET_IFNAME", "default": "自动（偏好 ib*，排除 lo/docker*）", "note": "bootstrap TCP 走哪块网卡", "loc": C("socketIfname")},
        {"name": "NCCL_CROSS_NIC", "default": "2（尽量同 rail，允许例外）", "note": "rail-optimized 组网的核心开关", "loc": C("crossNicParam")},
    ],
    flow=[
        "应用（PyTorch DDP）调 ncclAllReduce → NCCL 查初始化时搜好的图",
        "图说：机内走 NVLink Ring，出机走 rail_k 的 NIC → GPU kernel + proxy 执行",
        "数据路径：HBM → NVLink → 边界 GPU → (PXN 时再借道邻居) → PCIe → IB 网卡 → 同 rail leaf → 对端网卡 → 对端 HBM",
    ],
    why=[
        {"t": "p", "x": "为什么不让所有卡随便通信？因为交换机端口是花钱的：1:1 无收敛的全互联胖树，交换机数量随规模平方增长。rail-optimized 用「通信模式先验」（DP 的 AllReduce 天然同号卡配对）换掉一半交换机，NCCL 的 CheckNet/Postset 代码就是这个先验的执行者。"},
        {"t": "note", "kind": "infer", "x": "「省一半交换机」是行业通行说法（8 rail 各自独立 vs 全互联），具体省多少取决于收敛比设计，未在本仓库源码中确认。"},
    ],
    pitfalls=[
        {"wrong": "「智算网络 = 更快的以太网」", "right": "核心是 RDMA（绕过内核协议栈）+ 无损（PFC/ECN 或 IB 信用流控）+ 拓扑先验（rail）。三者缺一，带宽再大也跑不满。", "loc": C("ibQpRc")},
        {"wrong": "「8 张网卡是为了冗余」", "right": "是为了带宽聚合 + rail 对齐：每卡 50GB/s×8 并行，且同号卡走同号 rail 一跳直达。NCCL 按 railId 配对，不是按负载随便挑。", "loc": C("checkNetRail")},
        {"wrong": "「NCCL 会自己发现交换机拓扑」", "right": "NCCL 只看得到本机 PCIe/NVLink 和网卡属性；交换机层面它靠 railId/planeId 约定 + CROSS_NIC 策略，看不到 leaf/spine 布线。机房布线错了它只会报 QP 超时。", "loc": C("ibRailHint")},
    ],
))

MODULES.append(dict(
    id="m2", tag="主流程（最重要）", title="跨机 AllReduce 的 18 步：从 TCP 握手到 rail 上的 RDMA",
    lead="把一次 16 卡（2 机×8 卡）AllReduce 拆成 18 步：前 12 步是初始化铺路（认识彼此→画地图→算距离→搜环树→建 QP），后 6 步是每次通信都走的数据面。组网的所有设计，都能在这条链上找到落点。",
    analogy="像<b>两家公司合并报表</b>：先打电话互相认识（TCP bootstrap），各自画办公室平面图（拓扑 XML），拼成整层楼的图（融合），量清楚每个工位到货运口的距离（paths），规划传送路线（图搜索），约定「A 公司 3 号窗口只对接 B 公司 3 号窗口」（rail 配对），最后报表数据沿路线跑（ReduceScatter→跨机→AllGather）。",
    def_="Ring AllReduce：N 个 rank 组成环，ReduceScatter 阶段每步「收一块+加一块+发一块」转 N-1 步，AllGather 阶段只复制转 N-1 步；总传输量 2(N-1)/N·S，带宽最优。跨机时环被切成「机内 NVLink 段 + 跨机 IB 段」，段边界就是出网 GPU。",
    purpose=[
        {"t": "p", "x": "下面动画可单步/自动播放，「快速路径」只看有组网决策的关键步。每步标了源码位置，点击可复制路径。"},
        {"t": "note", "kind": "src", "x": "初始化顺序铁证：" + C("initGetSystem") + " → ComputePaths → Trim → ComputePaths → SearchInit → Ring/Tree 搜索 → Postset。注意 ComputePaths 调了两次（Trim 前后各一次）。"},
    ],
    files=[
        {"loc": C("initAllGather1"), "what": "peerInfo 交换（TCP 环）"},
        {"loc": C("topoFusion"), "what": "同机 XML 融合（bootstrapIntraNodeAllGather）"},
        {"loc": R("ncclTopoSearchRec"), "what": "回溯搜索递归主体"},
        {"loc": R("ncclTopoSearchCheckNet"), "what": "rail/plane 配对合法性检查"},
        {"loc": R("ncclTopoPostset"), "what": "全局环/树缝合 + 奇偶机 channel 对调"},
        {"loc": C("canConnectLoop"), "what": "传输选择：P2P/SHM/NET 依次问 canConnect"},
    ],
    params=[
        {"name": "NCCL_IB_TIMEOUT", "default": "20（≈4.3s）", "note": "QP 等 ACK 上限，注释给了公式 4.096µs×2^t", "loc": DP("NCCL_IB_TIMEOUT", "", "", 0, 0)["loc"]},
        {"name": "NCCL_IB_RETRY_CNT", "default": "7", "note": "超时重传次数，0-7", "loc": DP("NCCL_IB_RETRY_CNT", "", "", 0, 0)["loc"]},
        {"name": "NCCL_IB_QPS_PER_CONNECTION", "default": "1", "note": "多 QP 提供路由熵，注释原话 routing entropy", "loc": DP("NCCL_IB_QPS_PER_CONNECTION", "", "", 0, 0)["loc"]},
    ],
    flow=[
        "输入：16 个进程各持一份梯度 S 字节",
        "处理：初始化 12 步铺路（一次性）→ 每次通信 6 步：enqueue → 机内 ReduceScatter → 跨机 rail 传输 → CQE → 机内 AllGather → 返回",
        "输出：16 卡各持完整梯度和；跨机段每 rail 只传 S/8 量级的数据",
    ],
    why=[
        {"t": "p", "x": "为什么初始化这么重（12 步）？因为搜索是 NP 难的路径规划，宁可开机多花一秒，也要让之后百万次通信每次走最优路。源码给搜索设了硬预算（单次 16384 步/全局 524288 步），注释原话 “Try to keep all searchs within one second”。"},
        {"t": "p", "x": "为什么奇偶机要对调 channel？（Postset 注释 “Alternate rings to avoid crossing rails.”）环是双向跑的，若所有机器 channel0 都从 rail0 出，rail0 就挤了双倍流量；奇数机对调后，流量在 rail 间摊平。"},
    ],
    pitfalls=[
        {"wrong": "「AllReduce 的数据要过 CPU 内存」", "right": "GDR 开启且距离≤PXB 时网卡直读显存，CPU 内存全程不碰。距离超门槛才走 CPU 中转（addInterStep 显式插入 CPU 节点）。", "loc": C("gdrDistance")},
        {"wrong": "「NCCL_IB_TIMEOUT 是连接超时」", "right": "是 RC QP 等对端 ACK 的超时（4.096µs×2^20≈4.3s），配合 RETRY_CNT=7。机房丢包/拥塞时表现为通信巨慢而非报错断开。", "loc": DP("NCCL_IB_TIMEOUT", "", "", 0, 0)["loc"]},
        {"wrong": "「跨机通信走管理网」", "right": "管理网只走 bootstrap TCP 与运维；数据面走 IB/RoCE 计算网。SOCKET_IFNAME 配错会让初始化走错网，但数据面仍由 IB_HCA 决定。", "loc": C("socketIfname")},
    ],
))

MODULES.append(dict(
    id="m3", tag="拓扑与配置存储层", title="拓扑从哪来、存在哪：/sys、XML 与环境变量",
    lead="NCCL 没有数据库、没有配置文件守护进程。它的「持久化」只有三种形态：内核暴露的 /sys 文件系统（事实来源）、进程内存里的 XML/图（运行时状态）、环境变量与两个可选 XML 文件（人工干预入口）。",
    analogy="像<b>城市规划局</b>：地籍档案在国土局（/sys 是内核登记的设备树），规划局自己画一份规划图（XML），画完存在办公室墙上（进程内存）；市长可以塞一张手绘图进来（NCCL_TOPO_FILE），也可以把最终规划导出公示（NCCL_TOPO_DUMP_FILE）。没有任何「中央数据库」。",
    def_="拓扑 XML：树形结构，system → cpu(NUMA) → pci(桥) → gpu/nic，属性含 busid/class/speed/guid/rail 等。ncclXmlNode 只有 7 个字段：name/attrs/nAttrs/type/parent/subs/nSubs——一棵朴素的 DOM 树。",
    purpose=[
        {"t": "p", "x": "探测路径：ncclTopoFillGpu → ncclTopoGetXmlFromSys 读 PCI class、沿父桥上溯，直到 CPU 节点（NUMA 域）。NIC 信息来自网络插件 getProperties（speed 单位 Mb/s）。GPU 的 NVLink 远端靠 NVML 查询。"},
        {"t": "p", "x": "NIC 带宽换算有一行值得盯：<code>net->net.bw = mbps / 8000.0</code>——400000Mb/s ÷ 8000 = 50GB/s。除以 8000 而不是 8000/1024，说明 NCCL 的 GB 是 10^9 字节口径。speed 读不到时兜底 10000Mb/s（注释：Some NICs define speed = -1）。"},
        {"t": "note", "kind": "comment", "x": "“Some NICs define speed = -1” —— " + C("netBwFallback") + " 注释原话。这就是为什么某些虚拟网卡环境 NCCL 估速只有 1.25GB/s。"},
    ],
    files=[
        {"loc": C("sysfsProbe"), "what": "ncclTopoGetXmlFromSys：/sys PCI 树探测"},
        {"loc": C("fillGpuDef"), "what": "ncclTopoFillGpu：单 GPU 子树"},
        {"loc": C("fillNetDef"), "what": "ncclTopoFillNet：NIC 挂到 PCI 父节点"},
        {"loc": "nccl/" + struct("ncclXmlNode")["loc"], "what": "XML 节点结构（7 字段）"},
        {"loc": C("netBw"), "what": "NIC 速率换算 mbps/8000"},
        {"loc": C("topoDump"), "what": "NCCL_TOPO_DUMP_FILE 导出点"},
    ],
    params=[
        {"name": "NCCL_TOPO_FILE", "default": "未设=探测 /sys", "note": "导入 XML；默认还会试 nvidia-topologyd 的 virtualTopology.xml", "loc": C("topoFileEnv")},
        {"name": "NCCL_TOPO_DUMP_FILE", "default": "未设=不导出", "note": "把融合后的整机 XML 写盘，排障第一招", "loc": L("src/init.cc", 1445, 'ncclGetEnv("NCCL_TOPO_DUMP_FILE")')},
        {"name": "NCCL_GRAPH_FILE", "default": "未设=搜索", "note": "直接导入搜好的图，跳过搜索", "loc": C("graphFileEnv")},
    ],
    flow=[
        "输入：/sys/bus/pci/devices/*（class、父桥链）+ NVML + 插件 props",
        "处理：FillGpu/FillNet 生成子树 → 同机 AllGather 融合 → GetSystemFromXml 建图",
        "输出：ncclTopoSystem（10 类节点集合 + maxBw/totalBw），只活在进程内存",
    ],
    why=[
        {"t": "p", "x": "为什么用 /sys 而不是 lspci 或驱动 ioctl？/sys 是内核维护的设备树权威视图，容器里挂载即可读，不需要额外权限；而且 PCI 父桥链天然就是「距离」信息。虚拟机里 /sys 不完整时，XML 文件接口就是为此留的后门。"},
        {"t": "note", "kind": "infer", "x": "「容器挂载 /sys 即可读」是从探测代码只读文件推断的部署实践，源码未讨论容器场景。"},
    ],
    pitfalls=[
        {"wrong": "「NCCL_TOPO_FILE 能描述交换机拓扑」", "right": "XML 只到本机 PCI/NVLink/NIC 层级；交换机世界靠 railId/planeId 属性间接表达（IB_HCA 可显式指定 rail:plane）。", "loc": C("topoFileEnv")},
        {"wrong": "「拓扑探测要 root」", "right": "读 /sys 与 NVML 查询都不需要 root；GDR 需要的是 peermem 模块与显存注册权限，不是探测权限。", "loc": C("sysfsProbe")},
    ],
))

MODULES.append(dict(
    id="m4", tag="对外协议栈", title="三张网各司其职：TCP 引导、IB verbs 数据、以太网管理",
    lead="智算集群的协议栈是「三张网」：bootstrap TCP（认识彼此，KB 级）、RDMA 计算网（梯度数据，GB 级）、管理以太网（SSH/监控/存储）。NCCL 源码里对应 socket.cc、net_ib/、以及根本不管的第三张。",
    analogy="TCP 是<b>电话</b>（先打给谁、约好怎么见面），RDMA 是<b>货运专线</b>（见面后搬货），管理网是<b>物业通道</b>（抄水表、修电梯）。三种流量物理分离，货运高峰不会堵死物业电话。",
    def_="RDMA（Remote Direct Memory Access，远程直接内存访问）：网卡直接读写对端注册过的内存，绕过双方内核协议栈。IB verbs 是编程接口：QP（队列对）+ CQ（完成队列）+ MR（内存注册）。RC（Reliable Connection）QP 提供可靠有序传输，NCCL 跨机全用它。",
    purpose=[
        {"t": "p", "x": "IB 与 RoCE 的关系：同一套 verbs API，底下两种链路层。IB 自带信用流控（天然无损）；RoCEv2 把 IB 传输层塞进 UDP/IP，需要以太网侧 PFC+ECN 配出无损。NCCL 源码不区分二者——区分体现在 GID 选择：RoCE 要选对 GID index（RoCEv2 默认，NCCL_IB_ROCE_VERSION_NUM=2）。"},
        {"t": "p", "x": "QoS 落点：IB 头里的 SL（Service Level）与 TC（Traffic Class）字段由 NCCL_IB_SL/NCCL_IB_TC 设置（默认 AUTO=0 或跟随 comm 配置）。RoCE 下 TC 映射 DSCP，交换机按 DSCP 分队列做 PFC。控制消息（credit 返还的短 WRITE）有独立的 NCCL_IB_FIFO_TC，注释明说为了「高优先级低延迟、不被大流量拖延」。"},
        {"t": "note", "kind": "comment", "x": "“This setting allows those messages to use a high priority, low-latency traffic class and avoid being delayed by the rest of the traffic.” —— docs env.rst NCCL_IB_FIFO_TC 节原话。"},
    ],
    files=[
        {"loc": C("socketIfname"), "what": "bootstrap 网卡选择（TCP 网）"},
        {"loc": C("ibQpRc"), "what": "RC QP 创建（数据网）"},
        {"loc": R("ncclIbConnectImpl"), "what": "IB 发送端建链：QP INIT→RTR→RTS"},
        {"loc": C("ibGidHint"), "what": "GID 配错的官方提示（RoCE 常见坑）"},
        {"loc": C("ibRailPolicyEnv"), "what": "CX9 SuperNIC 自动 rail 分配"},
    ],
    params=[
        {"name": "NCCL_IB_HCA", "default": "全部可用", "note": "选卡+端口+rail+plane：=mlx5_0:1:0:0", "loc": P("NCCL_IB_HCA", "", "", 0, 0)["loc"]},
        {"name": "NCCL_IB_GID_INDEX", "default": "AUTO", "note": "RoCE 选 GID；配错直接 QP 建链失败", "loc": DP("NCCL_IB_GID_INDEX", "", "", 0, 0, resolve="AUTO")["loc"]},
        {"name": "NCCL_IB_TC", "default": "AUTO（0 或 comm TC）", "note": "Traffic Class → RoCE DSCP → PFC 队列", "loc": DP("NCCL_IB_TC", "", "", 0, 0, resolve="AUTO")["loc"]},
    ],
    flow=[
        "输入：peerInfo 里的对端地址 + 本端网卡列表",
        "处理：TCP 交换 QP 元数据（qpn/gid/lid）→ ibv_modify_qp 三步迁移 → RTS 可收发",
        "输出：每 channel 一对 RC QP；数据面 ibv_post_send/poll_cq，零 syscall",
    ],
    why=[
        {"t": "p", "x": "为什么数据面不用 TCP？内核协议栈每包要过 softirq、拷贝、锁，100GB/s 级流量 CPU 根本喂不动。RDMA 把「搬数据」整个 offload 给网卡，CPU 只在初始化注册内存、建 QP 时出场。这是「高性能」的机制解释，不是形容词。"},
        {"t": "p", "x": "为什么 RoCE 需要 PFC？以太网默认允许丢包（靠上层重传），但 RC QP 的重传代价极高（go-back-N）。PFC 按优先级反压让缓冲区永不溢出，ECN+DCQCN 在拥塞早期降速——两者配合才配得上「无损」。NCCL 管不到交换机，这些要在网络侧配。"},
        {"t": "note", "kind": "infer", "x": "PFC/ECN/DCQCN 的机制描述属行业通识（IBTA/RoCE 规范），本仓库源码只设置 SL/TC 字段，未实现拥塞控制本身。"},
    ],
    pitfalls=[
        {"wrong": "「RoCE 就是普通以太网跑 RDMA，不用特殊配置」", "right": "必须配 PFC/ECN（或厂商等价方案），否则丢包触发 RC 重传，性能雪崩。NCCL 侧只能设 TC/SL 标记流量，队列与反压在交换机上。", "loc": DP("NCCL_IB_TC", "", "", 0, 0)["loc"]},
        {"wrong": "「GID index 随便选一个能通的」", "right": "RoCEv1/v2、IPv4/IPv6 各占不同 GID 槽位，选错版本跨子网不通。源码报错提示直接让你设 -1 开自动检测并查 dmesg。", "loc": C("ibGidHint")},
        {"wrong": "「IB 和 RoCE 在 NCCL 里是两套代码」", "right": "同一套 net_ib 传输 + verbs；差异被 GID/地址族参数吸收（IB_ADDR_FAMILY/ROCE_VERSION_NUM）。", "loc": DP("NCCL_IB_ROCE_VERSION_NUM", "", "", 0, 0)["loc"]},
    ],
))

MODULES.append(dict(
    id="m5", tag="底层执行引擎", title="图搜索内核：followPath 扣带宽，回溯找环树",
    lead="把「硬件图」变成「通信方案」的引擎在 search.cc（1653 行）。本质是带资源约束的回溯搜索：每走一条路扣掉带宽预算，走不通就回退恢复，档位从高往低试，预算用完就认输降档。",
    analogy="像<b>规划快递路线</b>：先假设每条路都能跑 48 吨（最高带宽档），试着画一条经过所有站点的环线；某段路只剩 30 吨额度就画不过去，橡皮擦掉重画（回溯）；实在画不出就把全线标准降到 30 吨再试。规划限时一秒（步数预算），超时就交当前最好的方案。",
    def_="ncclTopoGraph：搜索的输入输出载体。输入 pattern（RING/BALANCED_TREE/NVLS…）、minChannels/maxChannels；输出 nChannels、bwIntra/bwInter（每 channel 带宽）、intra[]（每 channel 的 GPU 序列）、inter[]（每 channel 的出入口 NIC 对）。",
    purpose=[
        {"t": "p", "x": "搜索主循环：ncclTopoCompute 选带宽档 → ncclTopoSearchRec 递归 → SearchRecGpu 在机内延伸 → step==backToNet 时 SearchRecNet 找出口 NIC（CheckNet 过滤 rail/plane）→ 对端机器继续。followPath 沿 paths 矩阵逐链路扣带宽，-bw 参数就是回溯恢复。"},
        {"t": "p", "x": "回退顺序（pass 1）：sameChannels 放宽 → Tree 简化 → typeIntra 距离放宽 → typeInter 放宽 → crossNic=2 重试 → 带宽降档。每一步都是「牺牲一点最优性换可行性」，注释原话 “Decrease bw until we find a solution”。"},
        {"t": "note", "kind": "src", "x": "预算常量：" + L("src/graph/search.cc", 335, "NCCL_SEARCH_GLOBAL_TIMEOUT") + " = 524288 步；单次 " + L("src/graph/search.cc", 336, "NCCL_SEARCH_TIMEOUT") + " = 16384 步；sameChannels 重试只有 256 步。"},
    ],
    files=[
        {"loc": R("ncclTopoCompute"), "what": "搜索入口：档位循环 + 回退策略"},
        {"loc": R("ncclTopoSearchRec"), "what": "递归主体（声明）"},
        {"loc": R("ncclTopoSearchRecGpu"), "what": "机内延伸 + 出网时机判断"},
        {"loc": R("ncclTopoSearchRecNet"), "what": "出口 NIC 选择（rail 约束在此生效）"},
        {"loc": R("followPath"), "what": "沿路径扣/还带宽（回溯的物理基础）"},
        {"loc": "nccl/" + struct("ncclTopoGraph")["loc"], "what": "搜索输入输出结构（17 字段）"},
    ],
    params=[
        {"name": "NCCL_MIN_NCHANNELS", "default": "-2（自动）", "note": "channel 数下限，影响并行度", "loc": P("NCCL_MIN_NCHANNELS", "", "", 0, 0)["loc"]},
        {"name": "NCCL_MAX_NCHANNELS", "default": "-2（自动）", "note": "channel 数上限，SM 占用与带宽的权衡", "loc": P("NCCL_MAX_NCHANNELS", "", "", 0, 0)["loc"]},
        {"name": "NCCL_GRAPH_FILE", "default": "未设=搜索", "note": "导入图 XML 完全跳过搜索", "loc": C("graphFileEnv")},
    ],
    flow=[
        "输入：ncclTopoSystem（节点+链路带宽+paths 矩阵）",
        "处理：档位数组从高到低 × 距离等级从紧到松 × crossNic 从 0 到 2，回溯搜索",
        "输出：ringGraph/treeGraph/nvlsGraph，每个含 nChannels 份「GPU 序列 + NIC 对 + 带宽」",
    ],
    why=[
        {"t": "p", "x": "为什么用硬编码档位数组而不是连续优化？搜索空间是排列级的（N 卡环有 (N-1)! 种），离散档位把「试多少次」钉死在可控范围；48/45/42/40 这些数字对应真实硬件的链路组合（如 400G 网卡的协议开销折算），不是数学美感。"},
        {"t": "note", "kind": "infer", "x": "「档位对应真实链路组合」是从数值与硬件规格对照推断的；源码未解释每个档位的来历。"},
        {"t": "p", "x": "为什么 NVLS 搜索要求 ccMin≥90 且有 NVS 节点？在网归约需要 NVSwitch 硬件支持（Hopper 起），老硬件直接返回空图，Ring/Tree 兜底。"},
    ],
    pitfalls=[
        {"wrong": "「NCCL 搜索保证全局最优」", "right": "预算内找到可行解就停（time==-1 或 nChannels×bwInter≥totalBw 即 done），是「限时满意解」不是最优解。", "loc": C("searchRecCall")},
        {"wrong": "「channel 越多越快」", "right": "channel 复制会摊薄每 channel 带宽（dupChannels 后 bwIntra/=倍数），且占更多 SM。搜索里 maxGpuLoad 检查就是防止单卡 NVLink 过载。", "loc": L("src/graph/search.cc", 1184, "dupChannels")},
    ],
))

MODULES.append(dict(
    id="m6", tag="高性能路径", title="组网加速四件套：rail 对齐、PXN、GDR、在网归约",
    lead="「性能高」不是形容词，是四个可指认的机制：rail 对齐让跨机流量一跳直达；PXN 让跨 rail 流量在机内 NVLink 消化；GDR 让网卡跳过 CPU 内存；NVLS/SHARP 让交换芯片替 GPU 算加法。每个都有源码落点。",
    analogy="rail 对齐 = <b>同号窗口对接</b>（A 公司 3 号窗只找 B 公司 3 号窗，不用穿过整个大厅）；PXN = <b>借同事的窗口</b>（我的窗口排队，把文件从内部传送带给隔壁同事，用他的窗口寄出）；GDR = <b>快递员直接进仓库取货</b>（不用先搬到前台）；在网归约 = <b>分拣中心顺手把包裹合并</b>（不用每个仓库都算一遍）。",
    def_="rail-optimized：每机第 k 张网卡接第 k 台 leaf 交换机，所有机器的同号网卡同属一个 rail。DP 场景 GPU_k↔GPU_k 的通信天然同 rail，一跳直达；跨 rail 才上 spine。NCCL 用 railId（网卡 guid 哈希）+ planeId（双口序号）表达这个布线约定。",
    purpose=[
        {"t": "p", "x": "<b>rail 对齐</b>：CheckNet 里 CROSS_NIC=0 时 railId 不等直接拒绝；默认 2 则「尽量同 rail，搜不到再放宽」。Postset 奇偶机对调 channel 摊平双向流量。CX9 SuperNIC 还支持自动 rail 分配（IB_RAIL_POLICY=CX9:FLIP/ALT/BLOCK 三种布线布局）。"},
        {"t": "p", "x": "<b>PXN</b>：paths.cc 给 GPU→NIC 预建「借道邻居」路径（PATH_PXN=7），4 条件缺一不可。效果：GPU0 的数据可以走 NIC3 出网而不跨 NUMA——机内 NVLink 搬运替代机外跨 rail 流量。注释原话 “Used to enable rail-local, aggregated network send/recv operations.”"},
        {"t": "p", "x": "<b>GDR</b>：CheckGdr 三重审查——双方 gdrSupport、读方向额外条件（老架构要有 NVLink 才开读）、距离≤PXB。PXN 场景按中间 GPU 的距离算。不达标就 addInterStep 走 CPU 中转，性能差一截但能跑。"},
        {"t": "p", "x": "<b>在网归约</b>：NVLS（机内 NVSwitch 归约，ccMin≥90）与 CollNet/SHARP（跨机 IB 交换机归约，需插件+交换机支持）。搜索阶段各建一张图，运行时 tuning 按消息大小选用。"},
    ],
    files=[
        {"loc": C("checkNetRail"), "what": "rail 配对硬约束"},
        {"loc": C("alternateRings"), "what": "奇偶机 channel 对调"},
        {"loc": C("pxnComment"), "what": "PXN 4 条件判定"},
        {"loc": R("ncclTopoCheckGdr"), "what": "GDR 资格审查"},
        {"loc": C("ibCx9Rail"), "what": "CX9 自动 rail 布局"},
        {"loc": R("ncclNvlsInit"), "what": "NVLS 初始化"},
    ],
    params=[
        {"name": "NCCL_CROSS_NIC", "default": "2", "note": "0=严格同 rail（rail 组网必配）；1=允许跨（单 switch 组网）", "loc": C("crossNicParam")},
        {"name": "NCCL_PXN_DISABLE", "default": "0（启用）", "note": "插件 v4 时强制禁用（ncclPxnDisable）", "loc": P("NCCL_PXN_DISABLE", "", "", 0, 0)["loc"]},
        {"name": "NCCL_NET_GDR_LEVEL", "default": "自动（代码门槛 PXB）", "note": "GDR 距离门槛，可放宽到 PHB/SYS", "loc": LP("NCCL_NET_GDR_LEVEL", "", "", 0, 0)["loc"]},
        {"name": "NCCL_IB_RAIL_POLICY", "default": "CX9（FLIP 布局）", "note": "SuperNIC 自动 rail/plane 分配", "loc": C("ibRailPolicyEnv")},
    ],
    flow=[
        "输入：布线事实（哪张卡接哪台交换机）+ 通信模式（DP 同号配对）",
        "处理：railId 配对 → 同 rail 一跳；必须跨 rail 时 PXN 机内借道 → GDR 直读显存出网",
        "输出：spine 上几乎没有 DP 流量；交换机预算省在 rail 间互联上",
    ],
    why=[
        {"t": "p", "x": "为什么 rail-optimized 敢省交换机？因为 DP 的 AllReduce 通信对是「可预测的同号配对」，不是任意 all-to-all。把先验编码进布线，再用 NCCL_CROSS_NIC=0 强制软件遵守，两边配合才成立。MoE 的 EP all-to-all 打破这个先验——所以 newer 集群开始给 EP 单独配全互联胖树。"},
        {"t": "note", "kind": "infer", "x": "「EP 需要全互联」是行业实践推断；本仓库源码只体现 CROSS_NIC 与 rail 约束，未讨论 MoE。"},
    ],
    pitfalls=[
        {"wrong": "「CROSS_NIC=0 一定更快」", "right": "只在 rail-optimized 布线下成立。所有网卡接同一台交换机的机房，设 0 反而限制搜索找不到解。文档原话：suitable for networks with per NIC switches。", "loc": C("crossNicParam")},
        {"wrong": "「PXN 是跨机 NVLink」", "right": "PXN 全程机内：借的是同机邻居 GPU 的 PCIe 位置。跨机 NVLink 是 MNNVL（GB200 NVL72），另一套机制（fabricInfo/clique）。", "loc": C("pxnCond2")},
        {"wrong": "「GDR 开了就一定走显存直读」", "right": "还要距离≤PXB。GPU 和 NIC 隔了 CPU（PHB/SYS）时自动降级走内存中转——DGX 机型 NIC 与 GPU 同 PCIe switch 就是为这个。", "loc": C("gdrLevelDefault")},
    ],
))

MODULES.append(dict(
    id="m7", tag="资源控制", title="配额与调度：channel、带宽档位、搜索预算",
    lead="NCCL 的「QoS」不在交换机上，而在搜索与调优里：channel 数量决定并行流水线条数，带宽档位决定每条流水线多宽，搜索预算决定规划耗时上限，BUFFSIZE 决定每槽缓冲。交换机侧的 QoS（SL/TC/PFC）只是给这些流量贴标签。",
    analogy="像<b>高速公路管理局</b>：车道数（channel）× 每车道限速（带宽档）= 总运力；规划新路限时一秒（搜索预算）；每个服务区仓库大小固定（BUFFSIZE 4MiB）；货车贴危险品/普货标签（SL/TC）决定走哪条收费通道。",
    def_="channel：一条独立的通信流水线（一份环/树序列 + 一份缓冲 + 一组 SM 线程块）。多 channel 并行摊带宽，但每条的带宽 = 总带宽/channel 数，且占 SM。搜索在 maxChannels 内找「条数×宽度」最优组合。",
    purpose=[
        {"t": "p", "x": "channel 复制逻辑：搜到 nChannels 后尝试翻倍（dupChannels = min(nChannels×2, maxChannels)），每 channel 带宽相应减半；maxGpuLoad 检查防止单卡 NVLink 总负载超 totalBw。Ring 的 maxChannels 是 MAXCHANNELS/2，Tree 与 Ring 同数。"},
        {"t": "p", "x": "缓冲配额：DEFAULT_BUFFSIZE = 1<<22（4MiB，注释原话 /* 4MiB */），这是 Simple 协议每槽大小；LL/LL128 另有更小的默认。BUFFSIZE=-2 是「自动」哨兵，真实值运行时定。"},
        {"t": "note", "kind": "src", "x": "搜索预算三档：全局 524288 / 单次 16384 / sameChannels 重试 256（步数，非毫秒）。注释目标是「所有搜索加起来约一秒」。"},
    ],
    files=[
        {"loc": L("src/graph/search.cc", 1184, "dupChannels"), "what": "channel 翻倍与带宽摊薄"},
        {"loc": C("buffSizeDefault"), "what": "DEFAULT_BUFFSIZE 4MiB"},
        {"loc": L("src/graph/search.cc", 335, "NCCL_SEARCH_GLOBAL_TIMEOUT"), "what": "搜索总预算"},
        {"loc": C("initRingCompute"), "what": "Ring maxChannels=MAXCHANNELS/2 的设定处"},
    ],
    params=[
        {"name": "NCCL_BUFFSIZE", "default": "-2（自动，Simple 实际 4MiB）", "note": "每 channel 缓冲，影响流水深度", "loc": C("buffSizeParam")},
        {"name": "NCCL_MIN_NCHANNELS", "default": "-2", "note": "强制更多 channel（小消息延迟场景）", "loc": P("NCCL_MIN_NCHANNELS", "", "", 0, 0)["loc"]},
        {"name": "NCCL_MAX_NCHANNELS", "default": "-2", "note": "限制 SM 占用（与计算抢资源时）", "loc": P("NCCL_MAX_NCHANNELS", "", "", 0, 0)["loc"]},
        {"name": "NCCL_IB_SL", "default": "AUTO", "note": "IB Service Level → 交换机 QoS 队列", "loc": DP("NCCL_IB_SL", "", "", 0, 0, resolve="AUTO")["loc"]},
    ],
    flow=[
        "输入：硬件总带宽 + SM 数量 + 消息大小分布",
        "处理：搜索定 channel 数与宽度 → tuning 按消息选协议 → 缓冲按协议配额",
        "输出：每条流水线「宽度×深度×条数」确定，交换机按 SL/TC 分队列",
    ],
    why=[
        {"t": "p", "x": "为什么 channel 不无限多？每条 channel 要占 SM 线程块跑收发归约 kernel——通信和计算抢同一块 GPU。NCCL_MAX_NCHANNELS 就是这个权衡的旋钮；搜索的 maxGpuLoad 检查是自动侧的护栏。"},
    ],
    pitfalls=[
        {"wrong": "「BUFFSIZE 默认值就是 -2」", "right": "-2 是哨兵（未设=自动）。Simple 协议实际默认 4MiB（DEFAULT_BUFFSIZE），LL/LL128 另算。全量参数表里大量 -2 同理。", "loc": C("buffSizeDefault")},
        {"wrong": "「NCCL 的 QoS 能替代交换机 QoS」", "right": "NCCL 只设 SL/TC 标签；队列调度、PFC 反压、ECN 标记全在交换机。两边要配套：NCCL_IB_TC=106 需要交换机把 DSCP 26 映射进无损队列。", "loc": DP("NCCL_IB_TC", "", "", 0, 0)["loc"]},
    ],
))

MODULES.append(dict(
    id="m8", tag="运维与排障", title="组网排障：从 NCCL_DEBUG 到 ibstat 的证据链",
    lead="组网问题的症状高度雷同（初始化卡住/AllReduce 巨慢/QP 超时），但证据链清晰：NCCL_DEBUG=INFO 看决策日志，TOPO_DUMP_FILE 看地图，GRAPH dump 看搜索结果，ibstat/ib_write_bw 看链路，交换机计数器看拥塞。",
    analogy="像<b>医生看病</b>：先问病史（DEBUG 日志：NCCL 自己说它选了什么路），再拍片（拓扑 XML：硬件长什么样），再看心电图（ib_write_bw：链路实际能跑多快），最后查交通监控（交换机 PFC/ECN 计数器：哪里堵了）。",
    def_="NCCL 的可观测性三件套：决策日志（NCCL_DEBUG=INFO + NCCL_DEBUG_SUBSYS=INIT,GRAPH,NET）、拓扑/图 XML dump（TOPO_DUMP_FILE/GRAPH_DUMP_FILE）、环境变量回显（每个被设置的参数都打一行 “set by environment to”）。",
    purpose=[
        {"t": "p", "x": "源码里内置了两条「组网专属」报错提示：QP 迁移 ETIMEDOUT → “In many cases this error indicates that the NICs are not cross-rail connected.”（建议 CROSS_NIC=0 验证）；EINVAL → GID index 配错或运行中 GID 变化（建议 GID_INDEX=-1 + 查 dmesg）。这两条覆盖了 rail 组网 80% 的建链失败。"},
        {"t": "p", "x": "排障顺序建议：① DEBUG=INFO 确认选了哪些 NIC/rail（看 NET/IB 与 GRAPH 行）② TOPO_DUMP_FILE 确认 PCIe 距离（GDR 是否被距离卡掉）③ ib_write_bw 单链路测速（排除物理层）④ 交换机侧看 PFC pause 帧与 ECN 标记（RoCE 拥塞）。"},
        {"t": "note", "kind": "src", "x": "提示原文位置：" + C("ibRailHint") + " 与 " + C("ibGidHint") + "。这是 NCCL 作者亲手写的排障路标。"},
    ],
    files=[
        {"loc": C("ibRailHint"), "what": "跨 rail 不通的官方提示"},
        {"loc": C("ibGidHint"), "what": "GID 配错的官方提示"},
        {"loc": C("topoDump"), "what": "拓扑 XML 导出"},
        {"loc": R("ncclTopoDumpGraphs"), "what": "搜索结果图导出"},
        {"loc": R("ncclTopoPrint"), "what": "拓扑打印（DEBUG 日志里的 ASCII 图）"},
    ],
    params=[
        {"name": "NCCL_DEBUG", "default": "未设=静默", "note": "INFO 看决策，TRACE 看每步", "loc": P("NCCL_DEBUG", "", "", 0, 0)["loc"]},
        {"name": "NCCL_DEBUG_SUBSYS", "default": "全部", "note": "INIT,GRAPH,NET 聚焦组网", "loc": P("NCCL_DEBUG_SUBSYS", "", "", 0, 0)["loc"]},
        {"name": "NCCL_TOPO_DUMP_FILE", "default": "未设", "note": "导出融合后 XML", "loc": L("src/init.cc", 1445, 'ncclGetEnv("NCCL_TOPO_DUMP_FILE")')},
    ],
    flow=[
        "输入：症状（卡住/慢/报错）",
        "处理：日志定位阶段 → XML 核对拓扑 → 单链路测速 → 交换机计数器",
        "输出：结论落到「布线/参数/硬件」三类之一，各有对应修法",
    ],
    why=[
        {"t": "p", "x": "为什么 NCCL 把排障提示写进源码而不是文档？因为 QP 失败的 verbs 错误码（ETIMEDOUT/EINVAL）完全不指向组网根因，作者把「错误码→常见根因→验证手段」的映射硬编码在报错路径上，这是对运维最友好的设计。"},
    ],
    pitfalls=[
        {"wrong": "「AllReduce 慢就是带宽不够」", "right": "先查 GDR 是否被距离卡掉（走 CPU 中转）、CROSS_NIC 是否让流量跨 rail 上 spine、PFC 是否反压过度。带宽不够是最后才怀疑的。", "loc": C("gdrDistance")},
        {"wrong": "「初始化卡住是 NCCL bug」", "right": "大概率 bootstrap TCP 走错网卡（SOCKET_IFNAME）或 QP 建链跨 rail 不通。日志里最后一条 INFO 停在哪个阶段就是答案。", "loc": C("socketIfname")},
    ],
))

MODULES.append(dict(
    id="m9", tag="构建与验证", title="怎么自己验证：nccl-tests、拓扑 dump 与带宽对账",
    lead="不打算改源码，但要能验证结论。三件事：跑 nccl-tests 拿实测带宽、dump 拓扑/图核对 NCCL 的「世界观」、用 ib_write_bw 拿单链路上限做对账。本课所有结构性事实由脚本从源码解析，你也可以重跑。",
    analogy="像<b>验收新房</b>：样板间宣传（官方规格）≠ 实测面积（nccl-tests）；户型图（拓扑 XML）要和你看到的一致；水管口径（ib_write_bw）决定流量上限。三样对上，房子才算验收通过。",
    def_="nccl-tests：NVIDIA 官方集合通信基准（all_reduce_perf 等），输出 algbw（算法带宽=数据量/时间）与 busbw（总线带宽=algbw×2(N-1)/N，可与链路物理带宽直接对比）。",
    purpose=[
        {"t": "p", "x": "对账公式：16 卡 Ring AllReduce 的 busbw 上限 ≈ 跨机段瓶颈 = 每 rail 网卡带宽（NDR ~50GB/s）。实测 busbw 接近 45-48GB/s 说明组网健康；只有 10-20GB/s 先查 GDR 与 rail 配对；只有 1-2GB/s 大概率走了 TCP socket 传输（IB 没起来）。"},
        {"t": "p", "x": "本课数据管线：tools/scan.py 扫 ~/git/nccl 生成 facts.json（219 个 NCCL_PARAM + 21 个 DEFINE + 38 个 getenv + 230 个符号 + 8 个结构体字段表 + 67 个证据行 + 126 节官方文档）；tools/build_data.py 装配讲解时经 refs.py 逐条校验行号——对不上直接构建失败。"},
        {"t": "note", "kind": "infer", "x": "「45-48GB/s 健康」是从 NDR 400Gb/s 理论值与协议开销推断的经验区间，未在本仓库源码中确认；请以自己集群实测为准。"},
    ],
    files=[
        {"loc": R("ncclTopoDumpGraphs"), "what": "图 dump（NCCL_GRAPH_DUMP_FILE）"},
        {"loc": C("topoDump"), "what": "拓扑 dump"},
        {"loc": L("src/graph/search.cc", 1194, "speedArrayInter"), "what": "跨机带宽档位（对账参考）"},
        {"loc": C("netBw"), "what": "NIC 估速公式 mbps/8000"},
    ],
    params=[
        {"name": "NCCL_GRAPH_DUMP_FILE", "default": "未设", "note": "导出搜索出的环/树", "loc": P("NCCL_GRAPH_DUMP_FILE", "", "", 0, 0)["loc"]},
        {"name": "NCCL_TOPO_DUMP_FILE", "default": "未设", "note": "导出拓扑 XML", "loc": L("src/init.cc", 1445, 'ncclGetEnv("NCCL_TOPO_DUMP_FILE")')},
    ],
    flow=[
        "输入：编译好的 nccl-tests + mpirun 两机 16 卡",
        "处理：all_reduce_perf -b 8 -e 1G -f 2 -g 1 → 看 busbw 列",
        "输出：与 rail 带宽对账；不符则按 m8 证据链排查",
    ],
    why=[
        {"t": "p", "x": "为什么 busbw 而不是 algbw 对账？algbw 含算法冗余（Ring 要传 2(N-1)/N 倍数据），busbw 折算掉冗余后才是「链路上实际跑的字节速率」，能和 50GB/s 物理上限直接比。"},
    ],
    pitfalls=[
        {"wrong": "「nccl-tests 跑满 = 训练跑满」", "right": "基准是纯通信；训练还有计算/通信重叠、梯度桶大小、DP/TP 混合等因素。busbw 健康只是必要条件。", "loc": None},
        {"wrong": "「行号可以照抄博客」", "right": "本课行号绑定 commit 351f33f（2.32.7）。你 clone 的版本不同行号会漂移，用符号名+文件路径定位才稳。", "loc": None},
    ],
))

# ============================================================
# 硬件事实表（官方出处，非源码）
# ============================================================
HW_FACTS = [
    {"k": "DGX H100 单机", "v": "8×H100 80GB；NVLink4 每卡 900GB/s 双向；8×ConnectX-7 NDR 400Gb/s（4 个 OSFP 双口）+ 2×双口 QSFP112（存储/带内管理）；2×Xeon 8480C，2TB DDR5", "src": "NVIDIA DGX SuperPOD H100 参考架构（docs.nvidia.com）", "c": "官方文档"},
    {"k": "DGX SuperPOD 计算网", "v": "Quantum QM9700 NDR InfiniBand，rail-optimized 全胖树，每机 8×NDR400；SU=32 节点（1 台让位 UFM），4 SU=127 节点 1016 GPU；同 rail 32 节点一跳，跨 rail/跨 SU 过 spine", "src": "DGX SuperPOD H100 RA · network-fabrics 节", "c": "官方文档"},
    {"k": "SuperPOD 交换机/线缆数", "v": "1 SU：8 leaf+4 spine，252 线；4 SU：32 leaf+16 spine，1020 线；IB 电缆总行程 ≤50m", "src": "DGX SuperPOD H100 RA 表 4 / data-center-design planning 节", "c": "官方文档"},
    {"k": "SuperPOD 存储网", "v": "独立 InfiniBand 网（MQM9700-NS2F），每节点 I/O 需 >40GB/s；存储侧 1:1 无收敛，节点侧约 4:3 超额认购", "src": "DGX SuperPOD H100 RA · storage fabric 节", "c": "官方文档"},
    {"k": "SuperPOD 管理网", "v": "带内：SN4600C 100GbE（Slurm/BCM/存储挂载）；带外：SN2201 1GbE 铜口（BMC/PDU/交换机管理口）", "src": "DGX SuperPOD H100 RA 表 1", "c": "官方文档"},
    {"k": "SuperPOD 机架密度", "v": "推荐每机架 4 台 DGX H100（40.8kW/架）；每 SU 另需 2 个网络/管理机架", "src": "DGX SuperPOD data-center-design H100 · planning 节", "c": "官方文档"},
    {"k": "IB 世代带宽", "v": "HDR 200Gb/s（A100 世代）→ NDR 400Gb/s（H100）→ XDR 800Gb/s（B200 世代）；每口单向 25/50/100 GB/s", "src": "NVIDIA Quantum 产品线公开规格 / IBTA", "c": "官方文档"},
    {"k": "GB200 NVL72", "v": "单机柜 72×B200 + 36×Grace，NVLink5 域跨整机柜（每卡 1.8TB/s 双向），机柜内铜缆背板；跨机柜仍走 IB/RoCE", "src": "NVIDIA GB200 NVL72 公开资料", "c": "官方文档"},
    {"k": "华为 Atlas 900 A3 SuperPoD（CloudMatrix384）", "v": "12 计算柜+4 总线柜；384×昇腾 910 + 192×鲲鹏 920；灵衢 UnifiedBus 全光互联，D2D 双向 784GB/s，48TB 片上内存统一编址，总线 1:1 无收敛；307.2 PFLOPS@FP16；计算柜液冷+总线柜风冷，双路 380V AC", "src": "华为企业业务《昇腾 AI 基础硬件彩页合集》Atlas 900 A3 SuperPoD 规格页（e.huawei.com）", "c": "官方文档"},
    {"k": "CloudMatrix384 互联结构", "v": "每计算节点 7 颗一级交换芯片；4 通信柜 7 个二级交换平面×16 颗交换芯片（48 口）；每颗昇腾 7 条纵向高速通道+1 条横向扩展通道；约 6912 个 400G 光模块（SemiAnalysis 测算）", "src": "华为全连接大会公开要点 + SemiAnalysis 测算（转引自公开报道）", "c": "第三方测算"},
    {"k": "NCCL 建模带宽（源码）", "v": "SM90_NVLINK_BW=20.6 GB/s/链路；PCI_BW=12.0（Gen3 x16）；NET_BW=12.0（注释 100Gbit）；NIC 实际估速=speed(Mb/s)/8000", "src": "nccl/src/graph/topo.h:19-40 · topo.cc:487", "c": "源码明确"},
    {"k": "NCCL 容量上限（源码）", "v": "NCCL_TOPO_MAX_NODES=640（注释：576 GPU/NVLD144 留余量）；NCCL_TOPO_MAX_LINKS=576（注释：GB200-NVL72 每节点 32 NIC）", "src": "nccl/src/include/graph.h:113 · topo.h:82", "c": "源码明确"},
]

# ============================================================
# 策展参数（影响大 I / 常调 F / 易误解 T，各 0-3）
# ============================================================
PARAMS = [
    P("NCCL_CROSS_NIC", "rail 组网核心开关：0=同 ring/tree 必须同 rail（rail-optimized 布线必配）；1=允许跨（所有 NIC 同 switch 时）；2=默认，尽量同 rail 但允许更优解。文档明说取决于 fabric 是否 rail-optimized。", "组网拓扑", 3, 3, True),
    P("NCCL_IB_HCA", "选哪些 RDMA 卡/端口，还能显式指定 rail:plane（=mlx5_0:1:0:0）。前缀匹配是坑：mlx5_1 会连带选中 mlx5_10~19，务必加 = 精确匹配。上限 32 个 HCA。", "网卡选择", 3, 3, True),
    P("NCCL_SOCKET_IFNAME", "bootstrap TCP 走哪块网卡。默认偏好 ib* 排除 lo/docker*；多网卡机器不指定可能走错网导致初始化卡住。=eth0 精确匹配，^docker 排除。", "引导网络", 3, 3, True),
    LP("NCCL_P2P_LEVEL", "GPU 间 P2P 传输的距离上限（LOC/NVL/PIX/PXB/PHB/SYS）。旧式数字 0-4 与新字符串含义不同（数字 1=PIX 不是 NVL），文档明确劝退数字写法。", "距离门槛", 3, 2, True),
    LP("NCCL_NET_GDR_LEVEL", "GDR 距离门槛，代码默认 PXB（GPU 与 NIC 同 PCIe switch  subtree）。放宽到 PHB 可让跨 CPU 的卡也走 GDR，但带宽可能更差；设 LOC 等于关 GDR。", "GDR", 3, 2, True),
    P("NCCL_NET_GDR_READ", "GDR 读方向（发送侧网卡读显存）开关。-2 自动：Ampere 前无 NVLink 时禁用读（防 PCIe 拥塞）。写方向不受此参数控制。", "GDR", 2, 1, True),
    P("NCCL_PXN_DISABLE", "禁用「借邻居 GPU 出网」。注意 ncclPxnDisable：网络插件 v4 时强制禁用，与环境变量无关；非 Linux 平台恒禁用。", "PXN", 2, 1, True),
    P("NCCL_IB_RAIL_POLICY", "CX9 SuperNIC 自动 rail/plane 分配策略：CX9:FLIP（默认，[0 1|1 0]）/ALT（[0 1 0 1]）/BLOCK（[0 0 1 1]）/NONE。仅 aarch64+CX9 生效；不覆盖 IB_HCA 显式指定。", "组网拓扑", 2, 1, True),
    DP("NCCL_IB_GID_INDEX", "RoCE GID 槽位选择。AUTO=自动挑 RoCEv2 GID；配错版本/地址族直接 QP 建链 EINVAL。源码提示：设 -1 开自动检测并查 dmesg。", "RoCE", 3, 3, True, resolve="AUTO"),
    DP("NCCL_IB_ROCE_VERSION_NUM", "自动选 GID 时认定的 RoCE 版本，默认 2（RoCEv2，可路由）。非法值回落 2。", "RoCE", 2, 1, False),
    DP("NCCL_IB_TC", "IB Traffic Class（0-255），RoCE 下映射 DSCP→交换机队列。AUTO=0 或跟随 comm 配置。必须与交换机 PFC/ECN 配置配套，单边设了没用。", "QoS", 3, 2, True, resolve="AUTO"),
    DP("NCCL_IB_SL", "IB Service Level。AUTO=0，若 comm 配了 TC 则用 TC 值。IB fabric 里 SL→VL 映射由 SM（子网管理器）决定。", "QoS", 2, 1, False, resolve="AUTO"),
    DP("NCCL_IB_FIFO_TC", "控制消息（credit 返还短 WRITE）专用 TC，默认跟随 IB_TC。文档原话：让控制消息走高优先级低延迟队列，不被大流量拖延。", "QoS", 2, 1, False, resolve="AUTO"),
    DP("NCCL_IB_TIMEOUT", "RC QP 等 ACK 超时：4.096µs×2^t，默认 20≈4.3s。0 或 ≥32=无限。调大掩盖丢包问题，调小误杀长距离链路——先查网络再动它。", "可靠性", 2, 2, True),
    DP("NCCL_IB_RETRY_CNT", "QP 超时重传次数，0-7，默认 7。与 TIMEOUT 相乘就是单次通信的最坏等待。", "可靠性", 2, 1, False),
    DP("NCCL_IB_QPS_PER_CONNECTION", "每连接 QP 数（1-128），默认 1。注释原话：多级 fabric 上提供 routing entropy——多 QP 让自适应路由把流量摊到多条路径。", "路由", 2, 2, True),
    P("NCCL_IB_ADAPTIVE_ROUTING", "IB 自适应路由开关（-2 自动）。需要交换机支持 AR；RoCE 下对应厂商的动态负载均衡。与 QPS_PER_CONNECTION 配合才有熵可摊。", "路由", 2, 1, False),
    P("NCCL_IB_DISABLE", "禁用 IB 传输回落 TCP socket。性能差一个数量级，仅排障对照用。跑分只有 1-2GB/s 时先查是不是它被设了 1。", "网卡选择", 3, 1, True),
    P("NCCL_TOPO_FILE", "导入拓扑 XML 跳过 /sys 探测。VM/容器里 /sys 不完整时的救命参数；默认还会尝试 nvidia-topologyd 的 virtualTopology.xml。", "拓扑", 2, 2, False),
    P("NCCL_TOPO_DUMP_FILE", "导出融合后的整机拓扑 XML。排障第一招：确认 NCCL 眼中的 PCIe 距离与 GDR 资格。", "排障", 2, 3, False),
    P("NCCL_GRAPH_FILE", "导入搜好的通信图 XML，完全跳过搜索。异构集群统一方案/复现问题时用。注意 crossnic 属性仍受 CROSS_NIC=0 约束。", "搜索", 1, 1, False),
    P("NCCL_GRAPH_DUMP_FILE", "导出搜索出的环/树/NVLS 图。与 TOPO_DUMP 配合可完整还原 NCCL 的选路决策。", "排障", 2, 2, False),
    P("NCCL_DEBUG", "日志级别：VERSION/WARN/INFO/TRACE。INFO 看组网决策（选了哪些 NIC/rail/GDR），TRACE 看搜索每步。", "排障", 2, 3, False),
    P("NCCL_DEBUG_SUBSYS", "日志子系统过滤：INIT,GRAPH,NET 聚焦组网，避免 ALL 刷屏。", "排障", 1, 2, False),
    P("NCCL_MIN_NCHANNELS", "channel 数下限（-2 自动）。小消息多 channel 降延迟；但每 channel 占 SM，与计算抢资源。", "资源配额", 2, 2, False),
    P("NCCL_MAX_NCHANNELS", "channel 数上限（-2 自动）。通信抢占计算 SM 时调小；也限制搜索的复制倍数。", "资源配额", 2, 2, False),
    P("NCCL_BUFFSIZE", "Simple 协议每 channel 缓冲（-2 自动，实际 DEFAULT_BUFFSIZE=4MiB）。加大提升大消息流水深度，代价是显存。", "资源配额", 2, 1, True),
    P("NCCL_COLLNET_ENABLE", "启用 CollNet（IB 交换机 SHARP 在网归约）。需要交换机+插件支持；默认 UNDEF=自动探测。", "在网归约", 2, 1, False),
    P("NCCL_COLLNET_NODE_THRESHOLD", "节点数达到该值才考虑 CollNet，默认 2。小集群 SHARP 收益不抵建链开销。", "在网归约", 1, 0, False),
    P("NCCL_NVLS_ENABLE", "NVLS（NVSwitch 在网归约）：2=默认自动，1=强制（多 rank 同 GPU 时初始化失败），0=关。需要 ccMin≥90+NVSwitch。", "在网归约", 2, 1, True),
    P("NCCL_MNNVL_SCATTER_NETS_ENABLE", "MNNVL（跨机 NVLink 域）多机时按 GPU 优先摊网卡；默认 1。CROSS_NIC=0 时退回 channel 优先以保证 rail 约束。", "组网拓扑", 1, 0, False),
    P("NCCL_MNNVL_RAIL_PER_HOST", "MNNVL 下 rail 是否按主机独立编号（-1 自动：Rubin 及以后=1）。影响跨机 NVLink 域的 rail 配对语义。", "组网拓扑", 1, 0, True),
    P("NCCL_NETDEVS_POLICY", "每 GPU 可用网卡数策略：默认按 comm 内其他 GPU 协调分配；MAX:N 限 N 张；ALL 全用。多 comm 共享网卡互相干扰时用。", "网卡选择", 2, 1, False),
    P("NCCL_IB_SPLIT_DATA_ON_QPS", "把一份数据拆到多个 QP 上发（默认 0=轮询整消息）。与 QPS_PER_CONNECTION>1 配合影响路由熵粒度。", "路由", 1, 0, False),
    P("NCCL_IB_PCI_RELAXED_ORDERING", "PCIe Relaxed Ordering（默认 2=自动）。允许网卡 DMA 乱序完成提升 PCIe 利用率；平台不支持时自动关。", "PCIe", 1, 0, False),
    P("NCCL_PXN_C2C", "PXN 借道判定是否接受 C2C 路径（默认 1）。Grace 机型 GPU-CPU 走 C2C 而非 PCIe 时影响 PXN 门槛。", "PXN", 1, 0, False),
    P("NCCL_NET_GDR_C2C", "C2C 系统上 GDR 门槛放宽到 P2C（默认 1）。MloPart 场景还要求 cuMem GDR + CUDA 13.4+。", "GDR", 1, 0, False),
    P("NCCL_SOCKET_FAMILY", "bootstrap TCP 地址族 AF_INET/AF_INET6。IPv6 机房初始化失败时查它。", "引导网络", 1, 1, False),
    P("NCCL_IB_MERGE_NICS", "把同 PCI 设备的多口/多卡融合成虚拟 NIC（默认 1）。影响 rail 编号与可用带宽聚合。", "网卡选择", 1, 0, True),
]

CRITERIA = [
    {"k": "影响大（I=3）", "x": "改错直接通信失败或性能差一个数量级：CROSS_NIC/IB_HCA/SOCKET_IFNAME/GID_INDEX/IB_DISABLE/P2P_LEVEL/GDR_LEVEL/IB_TC。"},
    {"k": "常调（F≥2）", "x": "真实集群部署/排障高频出现：网卡与接口选择、GDR 门槛、超时重传、channel/缓冲、DEBUG 与 dump 三件套。"},
    {"k": "易误解（T）", "x": "默认值是哨兵（-2/AUTO/UNDEF）≠ 表面值；前缀匹配连带选中；数字与字符串语义不同；参数间有隐含依赖（TC 需交换机配套、PXN 受插件版本制约）。"},
    {"k": "被排除的", "x": "纯日志格式类、特定新硬件默认已最优类（RMA/GIN/resiliency 系列）、开发调试专用类——普通集群改了不出事也解决不了问题。全量表仍可查（12 节）。"},
]

# ============================================================
# 术语表
# ============================================================
GLOSSARY = [
    {"en": "AI Computing Center / 智算中心", "cn": "智算中心", "x": "以 GPU/NPU 集群 + RDMA 无损网络为底座、面向大模型训练推理的数据中心。"},
    {"en": "Scale-up vs Scale-out", "cn": "纵向扩展 vs 横向扩展", "x": "Scale-up=机内/机柜内 NVLink 域（900GB/s 级）；Scale-out=跨机 IB/RoCE 网（50GB/s/口级）。两者带宽差一个数量级。"},
    {"en": "NVLink / NVSwitch", "cn": "NVLink / NVSwitch 交换芯片", "x": "NVIDIA GPU 间直连高速总线；NVSwitch 让 8 卡（或 NVL72 的 72 卡）全互联，Hopper 起支持在网归约（NVLS）。"},
    {"en": "InfiniBand (IB)", "cn": "InfiniBand", "x": "原生 RDMA 网络，信用流控天然无损。世代：HDR 200G→NDR 400G→XDR 800G。需子网管理器（SM/UFM）。"},
    {"en": "RoCEv2", "cn": "RDMA over Converged Ethernet v2", "x": "把 IB 传输层塞进 UDP/IP 的以太网 RDMA。需 PFC+ECN 配出无损；GID 选择决定版本与地址族。"},
    {"en": "Rail / Rail-optimized", "cn": "轨道 / 轨道优化组网", "x": "每机第 k 张网卡接第 k 台 leaf；同号卡跨机通信同 rail 一跳直达。NCCL 用 railId（guid 哈希）表达。"},
    {"en": "Fat-tree / Clos", "cn": "胖树 / Clos 拓扑", "x": "leaf-spine(-core) 多级无阻塞拓扑；1:1 无收敛=上行带宽等于下行带宽，任意通信对不抢路。"},
    {"en": "Oversubscription", "cn": "超额认购 / 收敛比", "x": "下行:上行带宽比。计算网通常 1:1（AllReduce 无局部性）；存储网可 4:3（SuperPOD 节点侧）。"},
    {"en": "Leaf / Spine", "cn": "叶交换机 / 脊交换机", "x": "leaf 接服务器，spine 连 leaf。同 rail 流量只过 leaf；跨 rail 才上 spine。"},
    {"en": "Compute / Storage / Management fabric", "cn": "计算网 / 存储网 / 管理网", "x": "三网分离：梯度走计算网（IB），checkpoint/数据走存储网（独立 IB），SSH/监控/BMC 走管理以太网（带内+带外）。"},
    {"en": "SU (Scalable Unit)", "cn": "可扩展单元", "x": "SuperPOD 的积木：32 台 DGX + 8 leaf；4 SU 经 spine 互联=127 节点（1 台让位 UFM）。"},
    {"en": "PFC / ECN / DCQCN", "cn": "优先级流控 / 显式拥塞通知 / 数据中心 QCN", "x": "RoCE 无损三件套：PFC 按优先级反压防丢包，ECN 标记拥塞，DCQCN 发送端降速。都在交换机/网卡配，NCCL 只设 TC/SL 标签。"},
    {"en": "GDR (GPUDirect RDMA)", "cn": "GPU 直连 RDMA", "x": "网卡直接 DMA 读写 GPU 显存，跳过 CPU 内存。NCCL 门槛：双方支持+距离≤PXB。"},
    {"en": "PXN", "cn": "PCI × NVLink 借道", "x": "GPU 经 NVLink 把数据搬到邻居 GPU，借邻居的 PCIe 位置出网。让跨 rail 流量在机内消化。PATH_PXN=7。"},
    {"en": "NVLS / SHARP (CollNet)", "cn": "NVLink SHARP / IB 在网归约", "x": "交换芯片替 GPU 算加法：NVLS 在机内 NVSwitch，SHARP 在跨机 IB 交换机（需插件）。"},
    {"en": "QP / CQ / MR", "cn": "队列对 / 完成队列 / 内存注册", "x": "verbs 三件套：QP 收发队列（NCCL 用 RC 可靠连接），CQ 完成事件，MR 注册过的可 RDMA 内存。"},
    {"en": "GID / SL / TC", "cn": "全局标识 / 服务级别 / 流量类别", "x": "GID=RDMA 地址（RoCE 含版本/地址族信息）；SL/TC=QoS 标签，映射交换机队列与 PFC 优先级。"},
    {"en": "railId / planeId", "cn": "轨道号 / 平面号", "x": "NCCL 内部：railId 由网卡 guid 哈希（跨机同号卡同 rail），planeId 区分同 PCI 设备的多口。CheckNet 强制 plane 相同。"},
    {"en": "PATH_NVL/PIX/PXB/PHB/SYS", "cn": "路径距离等级", "x": "NCCL 的「距离尺」：NVLink 直达 / 单 PCIe 桥 / 多 PCIe 桥 / 过 CPU / 跨 NUMA。数字越大越慢，选路全看它。"},
    {"en": "channel", "cn": "通信流水线", "x": "一份环/树序列+缓冲+SM 线程块。多 channel 并行摊带宽；注意与 GPU 硬件通道无关。"},
    {"en": "Ring / Tree AllReduce", "cn": "环 / 树归约", "x": "Ring 带宽最优（2(N-1)/N·S），大消息赢；Tree 延迟 O(log N)，小消息赢。跨机时环=机内 NVLink 段+跨机 IB 段。"},
    {"en": "MNNVL / NVL72", "cn": "多机 NVLink 域", "x": "GB200 NVL72：72 GPU 跨机柜内 NVLink 全互联（铜缆背板），逻辑上像一台大机器；NCCL 用 fabricInfo/clique 识别。"},
    {"en": "CloudMatrix384 / 灵衢 UnifiedBus", "cn": "华为超节点 / 灵衢总线", "x": "384 昇腾跨 16 柜全光互联，内存统一编址，D2D 784GB/s；用系统工程（光互联+液冷+电力）换单芯片代差。"},
    {"en": "busbw / algbw", "cn": "总线带宽 / 算法带宽", "x": "nccl-tests 两列：algbw=数据量/时间；busbw=algbw×2(N-1)/N，折算算法冗余后可与物理链路带宽对账。"},
    {"en": "bootstrap", "cn": "引导网络", "x": "NCCL 初始化的 TCP 环：交换 peerInfo/拓扑/图结果。与数据面 RDMA 是两张网；SOCKET_IFNAME 控制走哪块卡。"},
]

# ============================================================
# 自检清单（结论级说法逐条标可信度）
# ============================================================
CHECKLIST = [
    {"i": "NCCL 初始化顺序：GetSystem→ComputePaths→Trim→ComputePaths→SearchInit→Ring/Tree 搜索→Postset", "c": "源码支撑", "loc": C("initGetSystem") + " 等", "n": "init.cc 1440-1805 逐行可核；ComputePaths 确实调两次。"},
    {"i": "每个 rank 只探测自己的 GPU，整机视图靠同机 XML 融合", "c": "注释说明", "loc": C("topoFillGpuCall"), "n": "注释原话 “Detect only the GPU managed by this process. We'll get any others through XML fusion.”"},
    {"i": "拓扑里的 CPU 节点实为 NUMA 域", "c": "注释说明", "loc": C("cpuNumaCmt"), "n": "topo.h 注释 “Actually NUMA domains”。"},
    {"i": "路径等级判定：PCI→PCI=PXB，经 CPU=PHB，NVLink 借中间 GPU=NVB", "c": "源码支撑", "loc": C("pathPxb") + " · " + C("pathPhb") + " · " + C("pathNvb"), "n": "ncclTopoSetPaths 内联判定。"},
    {"i": "PXN 四条件：邻居到 NIC≤PXB 且 GDR 可用、与我 NVLink 直达、同机、带宽更高或避免过 CPU", "c": "注释说明", "loc": C("pxnCond1") + " · " + C("pxnCond2") + " · " + C("pxnCond4"), "n": "paths.cc 837-849 注释 (1)(2)(3)(4) 原话。"},
    {"i": "GDR 默认距离门槛 PATH_PXB；PXN 场景按中间 GPU 距离算", "c": "源码支撑", "loc": C("gdrLevelDefault") + " · " + C("gdrPxnProxy"), "n": "ncclTopoCheckGdr 显式赋值与注释。"},
    {"i": "NIC 估速 = speed(Mb/s)/8000；读不到兜底 10000Mb/s", "c": "源码支撑", "loc": C("netBw") + " · " + C("netBwFallback"), "n": "400G 卡→50GB/s；兜底注释 “Some NICs define speed = -1”。"},
    {"i": "railId 由网卡 guid 哈希生成，跨机同位置卡得到相同 rail 编号", "c": "源码支撑", "loc": C("railKey") + " · " + C("railKeyIndex"), "n": "ncclTopoGetNetDevKey 注释 “unique key per device to be used for rail logic”。"},
    {"i": "CROSS_NIC=0 时搜索强制 railId 相同；plane 永远强制相同", "c": "源码支撑", "loc": C("checkNetRail") + " · " + C("checkNetPlane"), "n": "ncclTopoSearchCheckNet 两个 early return。"},
    {"i": "Postset 奇偶机对调相邻 channel 收发口以摊平 rail 流量", "c": "注释说明", "loc": C("alternateRings"), "n": "注释原话 “Alternate rings to avoid crossing rails.”"},
    {"i": "传输选择硬编码顺序 P2P→SHM→NET→CollNet，首个 canConnect 通过者胜", "c": "源码支撑", "loc": C("transportsArray") + " · " + C("canConnectLoop"), "n": "ncclTransports 数组 + selectTransport 循环。"},
    {"i": "跨机 QP 全部 RC 类型；每连接默认 1 QP，多 QP 用于路由熵", "c": "源码支撑", "loc": C("ibQpRc") + " · " + DP("NCCL_IB_QPS_PER_CONNECTION", "", "", 0, 0)["loc"], "n": "IBV_QPT_RC；参数描述原话 “routing entropy”。"},
    {"i": "搜索预算：全局 524288 步、单次 16384 步、sameChannels 重试 256 步；目标约一秒", "c": "注释说明", "loc": C("searchTimeoutCmt"), "n": "注释 “Try to keep all searchs within one second”；步数非毫秒。"},
    {"i": "跨机带宽档位是硬编码数组（SM90 从 48.0 起），非连续优化", "c": "源码支撑", "loc": L("src/graph/search.cc", 1199, "sm90SpeedArrayIntra"), "n": "sm90SpeedArrayInter 等 8 个数组全量见 12 节。"},
    {"i": "搜索回退顺序：sameChannels→Tree 简化→距离放宽→crossNic 重试→带宽降档", "c": "源码支撑", "loc": C("searchCrossNicRetry") + " · " + C("searchBwDecrease"), "n": "ncclTopoCompute pass 1 分支顺序。"},
    {"i": "channel 翻倍时每 channel 带宽相应摊薄", "c": "源码支撑", "loc": L("src/graph/search.cc", 1184, "dupChannels"), "n": "bwIntra/=DIVUP(dupChannels,nChannels)。"},
    {"i": "Simple 协议默认缓冲 4MiB（BUFFSIZE=-2 是自动哨兵）", "c": "源码支撑", "loc": C("buffSizeDefault") + " · " + C("buffSizeParam"), "n": "DEFAULT_BUFFSIZE (1<<22) 注释 /* 4MiB */。"},
    {"i": "IB_TIMEOUT=20 ≈ 4.3s（4.096µs×2^20）；RETRY_CNT 默认 7", "c": "注释说明", "loc": DP("NCCL_IB_TIMEOUT", "", "", 0, 0)["loc"], "n": "DEFINE_NCCL_PARAM 描述原话给了公式与数值。"},
    {"i": "QP ETIMEDOUT 提示「可能 NIC 未跨 rail 连通」；EINVAL 提示 GID 配错", "c": "源码支撑", "loc": C("ibRailHint") + " · " + C("ibGidHint"), "n": "printIbModifyQpHint 两个 case 的 INFO 原文。"},
    {"i": "IB_FIFO_TC 让控制消息走高优先级队列不被大流量拖延", "c": "注释说明", "loc": DP("NCCL_IB_FIFO_TC", "", "", 0, 0)["loc"], "n": "docs env.rst 原话 “avoid being delayed by the rest of the traffic”。"},
    {"i": "RoCE 自动 GID 默认按 RoCEv2 选；IB_SL/IB_TC 默认 AUTO", "c": "源码支撑", "loc": DP("NCCL_IB_ROCE_VERSION_NUM", "", "", 0, 0)["loc"] + " · " + DP("NCCL_IB_TC", "", "", 0, 0)["loc"], "n": "connect.cc DEFINE 默认值 2 / NCCL_PARAM_VAL_AUTO。"},
    {"i": "插件 v4 时 PXN 被强制禁用（与环境变量无关）；非 Linux 恒禁用", "c": "源码支撑", "loc": L("src/graph/paths.cc", 685, "ncclPxnDisable"), "n": "ncclPxnDisable 条件编译与 INFO “PXN Disabled as plugin is v4”。"},
    {"i": "CX9 SuperNIC 自动 rail 布局 FLIP/ALT/BLOCK 三种，仅 aarch64+CX9", "c": "源码支撑", "loc": C("ibCx9Rail") + " · " + C("ibRailPolicyEnv"), "n": "ncclIbCx9RailId 三分支；文档限定 aarch64。"},
    {"i": "NVLS 搜索要求 ccMin≥90 且存在 NVS 节点，否则返回空图", "c": "源码支撑", "loc": L("src/graph/search.cc", 1308, "NCCL_TOPO_PATTERN_NVLS"), "n": "ncclTopoCompute 早退分支。"},
    {"i": "MNNVL 融合范围是 NVLink clique（可跨机），普通场景按 hostHash 同机融合", "c": "源码支撑", "loc": L("src/graph/topo.cc", 2125, "comm->MNNVL"), "n": "XML fusion 的 if/else 分支。"},
    {"i": "容量上限 640 节点（576 GPU 留余量）、每节点 576 链路（NVL72 32 NIC）", "c": "注释说明", "loc": C("maxNodesCmt") + " · " + C("maxLinksCmt"), "n": "两处注释原话点名 NVLD144 与 GB200-NVL72。"},
    {"i": "DGX SuperPOD 计算网 rail-optimized 全胖树、SU=32 节点、4SU=127 节点", "c": "源码支撑", "loc": "NVIDIA DGX SuperPOD H100 RA（官方 PDF）", "n": "此处「源码支撑」指官方文档明确给出，非 NCCL 源码；见 12 节出处列。"},
    {"i": "SuperPOD 存储网独立 IB、节点侧约 4:3 超额认购；管理网带内 100GbE+带外 1GbE", "c": "源码支撑", "loc": "DGX SuperPOD H100 RA storage/management 节", "n": "官方文档明确；交换机型号 SN4600C/SN2201。"},
    {"i": "CloudMatrix384：384 昇腾+192 鲲鹏、16 柜、D2D 784GB/s、48TB 统一编址、307.2PFLOPS@FP16", "c": "源码支撑", "loc": "华为昇腾 AI 基础硬件彩页（e.huawei.com）", "n": "官方规格页明确；功耗约 560kW 为 SemiAnalysis 第三方测算，单独标注。"},
    {"i": "CloudMatrix384 每节点 7 颗一级交换芯片、7 个二级交换平面、约 6912 个 400G 光模块", "c": "推断", "loc": "华为公开要点 + SemiAnalysis 测算（公开报道转引）", "n": "非一手官方规格页，按第三方测算对待；采购决策请核对华为最新彩页。"},
    {"i": "rail-optimized 比全互联胖树「省一半交换机」", "c": "推断", "loc": "行业通行说法", "n": "具体比例取决于收敛比与规模，未在 NCCL 源码或官方 RA 中确认精确数字。"},
    {"i": "MoE/EP all-to-all 打破 rail 先验，需要全互联胖树或独立网络", "c": "推断", "loc": "行业实践", "n": "NCCL 源码只体现 CROSS_NIC/rail 约束，未讨论 MoE 流量模式。"},
    {"i": "16 卡 NDR 集群 busbw 健康区间约 45-48GB/s", "c": "推断", "loc": "理论值+协议开销估算", "n": "经验区间，未在本仓库源码中确认；以自己集群 nccl-tests 实测为准。"},
    {"i": "PFC/ECN/DCQCN 的具体机制（反压/标记/降速）", "c": "推断", "loc": "IBTA/RoCE 规范通识", "n": "NCCL 源码只设 SL/TC 字段，拥塞控制实现在网卡与交换机，不在本仓库。"},
    {"i": "「容器挂载 /sys 即可读拓扑」的部署实践", "c": "推断", "loc": "探测代码只读文件", "n": "源码未讨论容器场景；从 ncclTopoGetXmlFromSys 只读 /sys 推断。"},
    {"i": "GB200 NVL72 每卡 NVLink5 1.8TB/s 双向、机柜内铜缆背板", "c": "源码支撑", "loc": "NVIDIA GB200 NVL72 公开资料", "n": "官方公开规格；NCCL 源码侧证：MAX_LINKS 注释点名 NVL72 32 NIC。"},
    {"i": "NCCL 数据面稳态路径无 syscall（GPU kernel+verbs 用户态）", "c": "推断", "loc": "transport 代码结构", "n": "从 post_send/poll_cq 用户态路径推断；与 nvidia-stack 课结论一致，未逐指令验证。"},
    {"i": "IB 电缆总行程 ≤50m 约束", "c": "源码支撑", "loc": "DGX SuperPOD data-center-design planning 节", "n": "官方设计指南明确（铜缆/光模块混合布线约束）。"},
    {"i": "NCCL_IB_HCA 上限 32 个 HCA、前缀匹配需 = 精确", "c": "注释说明", "loc": "docs env.rst NCCL_IB_HCA 节", "n": "文档原话 “fixed upper limit of 32” 与 mlx5_1 连带示例。"},
    {"i": "NETDEVS_POLICY=MAX:N/ALL 控制每 GPU 网卡分配", "c": "注释说明", "loc": "docs env.rst NCCL_NETDEVS_POLICY 节", "n": "文档原话；since 2.28。"},
    {"i": "华为 Atlas 950/960 SuperPoD（8192/4096 卡）与灵衢路标", "c": "未确认", "loc": "公开报道（研报转引）", "n": "未找到一手官方规格页核对，本课不展开；仅提及存在该路标。"},
    {"i": "「NCCL 能自动发现 leaf/spine 布线」", "c": "未确认", "loc": "—", "n": "源码中未见交换机层探测；rail 信息来自网卡属性/IB_HCA 指定/插件上报。按「不能」理解。"},
]

# ============================================================
# 装配
# ============================================================
def main():
    # 结构体注记（人工）+ 字段表（脚本）
    struct_notes = {
        "ncclTopoNode": "拓扑图的一个节点：GPU/PCI/NVS/CPU(NUMA)/NIC/NET 等 10 类共用此结构，类型特定数据放匿名 union（gpu/net/cpu/pci/dev 五个成员）。links 是直连边，paths 是预计算的全对路径矩阵。",
        "ncclTopoSystem": "整机（或 MNNVL 域）拓扑：10 类节点各一个集合，maxBw/totalBw 是搜索的带宽上限依据，inter 标记是否有跨机流量。hostHashes 记录域内各机。",
        "ncclTopoLink": "一条直连边：类型（LINK_NVL/LINK_PCI/LINK_NET…）+ 带宽 + 对端节点。576 条上限对应 NVL72 每节点 32 NIC。",
        "ncclTopoLinkList": "一条预计算路径：沿途链路指针序列 + 总带宽（取最窄）+ 路径类型（取最差）。搜索 followPath 就沿它扣带宽。",
        "ncclTopoGraph": "搜索的输入输出：pattern 定形状，intra[] 是每 channel 的 GPU 序列，inter[] 是每 channel 的出入口 NIC 对，bwIntra/bwInter 是每 channel 带宽。",
        "ncclTopoRanks": "每 rank 上报给 Postset 的「本机方案」：环的前后邻/收发出网口、树的父子、NVLS 头节点。AllGather3 收齐后缝合全局。",
        "ncclXmlNode": "拓扑 XML 的 DOM 节点：name + 属性数组 + 父子指针。整棵 XML 就是一块连续内存里的节点数组（指针转偏移实现可 AllGather）。",
        "ncclPeerInfo": "AllGather1 交换的「名片」：hostHash 划机器边界、busId 定 PCIe 位置、gdrSupport 标 GDR 资格、fabricInfo 供 MNNVL 判断。30 字段全量如下。",
    }
    structs = []
    for s in FACTS["structs"]:
        structs.append({"type": s["type"], "loc": s["loc"], "note": struct_notes[s["type"]], "fields": s["fields"]})

    # 全量参数表
    all_params = []
    for p in FACTS["ncclParams"]:
        all_params.append({"n": p["env"], "d": p["default"], "kind": "NCCL_PARAM", "loc": p["loc"]})
    for p in FACTS["ncclDefineParams"]:
        all_params.append({"n": p["env"], "d": p["default"], "kind": "DEFINE_NCCL_PARAM", "loc": p["loc"]})
    all_params.sort(key=lambda x: x["n"])
    getenv = [{"n": g["env"], "loc": g["loc"]} for g in sorted(FACTS["ncclGetenv"], key=lambda x: x["env"])]

    # PATH/LINK 宏表（含注释原文）
    path_macros = FACTS["macros"]["paths"]
    link_macros = FACTS["macros"]["links"]
    bw_consts = FACTS["macros"]["bw"]
    speed_arrays = FACTS["macros"]["speedArrays"]
    timeouts = FACTS["macros"]["timeouts"]

    # 模块 params 里 loc=None 的清理
    for m in MODULES:
        m["def"] = m.pop("def_")
        m["pitfalls"] = [p for p in m["pitfalls"]]
        for p in m["pitfalls"]:
            if p.get("loc") is None:
                p["loc"] = ""

    data = {
        "meta": {
            "title": "智算组网全景课",
            "version": META["version"], "head": META["head"],
            "srcFiles": META["srcFiles"], "srcLoc": META["srcLoc"],
            "graphFiles": META["graphFiles"], "graphLoc": META["graphLoc"],
            "stepCount": len(STEPS), "symbolCount": len(refs.USED),
            "paramCount": len(PARAMS), "allParamCount": len(all_params),
            "getenvCount": len(getenv), "structCount": len(structs),
            "checkCount": len(CHECKLIST), "hwCount": len(HW_FACTS),
            "docCount": len(FACTS["envDoc"]),
        },
        "steps": STEPS,
        "modules": MODULES,
        "hwFacts": HW_FACTS,
        "params": PARAMS,
        "criteria": CRITERIA,
        "glossary": GLOSSARY,
        "checklist": CHECKLIST,
        "structs": structs,
        "allNcclParams": all_params,
        "getenv": getenv,
        "pathMacros": path_macros,
        "linkMacros": link_macros,
        "bwConsts": bw_consts,
        "speedArrays": speed_arrays,
        "timeouts": timeouts,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("window.ZSNET = ")
        json.dump(data, f, ensure_ascii=False)
        f.write(";\n")
    print(f"data.js written: {len(STEPS)} steps, {len(MODULES)} modules, {len(PARAMS)} curated params, "
          f"{len(all_params)} all params, {len(structs)} structs, {len(CHECKLIST)} checklist items, "
          f"{len(refs.USED)} refs verified")


if __name__ == "__main__":
    main()