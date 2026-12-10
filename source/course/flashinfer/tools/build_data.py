#!/usr/bin/env python3
"""FlashInfer × FlashAttention 课程数据装配：人工讲解 + 脚本事实 → assets/data.js
所有 loc 经 refs.R()/L()/P() 校验，行号对不上构建失败。
双仓库前缀：fi = ~/git/flashinfer，fa = ~/git/flash-attention。"""
import json
import os
from refs import FACTS, R, L, P, PV, EV, EVV, CONST, MACRO

OUT = os.path.join(os.path.dirname(__file__), "..", "assets", "data.js")
M = FACTS["meta"]

# ---------- 小工具 ----------
def module(id, tag, title, lead, analogy, definition, purpose, files, params, flow, why, pitfalls):
    return dict(id=id, tag=tag, title=title, lead=lead, analogy=analogy,
                **{"def": definition}, purpose=purpose, files=files,
                params=params, flow=flow, why=why, pitfalls=pitfalls)

def f(loc, what): return dict(loc=loc, what=what)
def p(name, default, note, loc): return dict(name=name, default=default, note=note, loc=loc)
def pit(wrong, right, loc=None): return dict(wrong=wrong, right=right, loc=loc)
def P_(x): return dict(t="p", x=x)
def H(x): return dict(t="h", x=x)
def UL(x): return dict(t="ul", x=x)
def note(kind, x): return dict(t="note", kind=kind, x=x)
def TBL(head, rows): return dict(t="tbl", head=head, rows=rows)

def step(n, phase, actor, title, io, why, loc, fast=False, fastNote=None):
    return dict(n=n, phase=phase, actor=actor, title=title, io=io, why=why,
                loc=loc, fast=fast, fastNote=fastNote)

DEC = "BatchDecodeWithPagedKVCacheWrapper"
PRE = "BatchPrefillWithPagedKVCacheWrapper"

# ============================================================
# 模块 1 · 整体架构：三层结构与线程模型
# ============================================================
m1 = module(
    "m1", "ARCHITECTURE", "整体架构：Python 门面 → JIT 内核工厂 → GPU 线程网格",
    "这不是一个「服务进程」，而是一个<b>算子库</b>：没有自己的进程模型，寄生在宿主（PyTorch/vLLM/SGLang）进程里。它的分层是「Python Wrapper（规划）→ JIT 编译出的 .so（发射）→ CUDA kernel（执行）」。GPU 侧的并行单位不是线程池，而是 grid/block/warp 三级网格——prefill 和 decode 用完全不同的网格形状与 warp 分工。",
    "把它想成一家<b>刀具定制店</b>：Python Wrapper 是柜台（收订单：batch 多大、KV 多长、什么精度）；JIT 工厂是后厂（按订单参数现场打造一把专用刀——编译一个只含这组模板参数的 .so）；CUDA kernel 是刀本身（真正切菜）。柜台先「量尺寸」（plan），之后每次「切菜」（run）都用同一把刀。GPU 上干活的工人按「车间（block/CTA）→ 班组（warp，32 人）→ 个人（thread）」组织；FA3 更进一步把班组分成<b>搬运组</b>和<b>计算组</b>，各干各的。",
    "FlashInfer 是面向 LLM 推理的 attention 算子库：Python 侧提供 plan/run 分离的 Wrapper API；C++/CUDA 侧以模板 + DISPATCH 宏生成特化 kernel，经 Jinja 模板渲染 .cu、ninja/nvcc 编译、tvm_ffi 加载，缓存于 ~/.cache/flashinfer/。FlashAttention 仓库提供 FA2（Ampere 风格）与 FA3（Hopper：TMA + WGMMA + warp specialization）参考实现，FlashInfer 的 fa2/fa3 后端与之同源。GPU 线程模型：FA2 风格 block = NUM_WARPS_Q × NUM_WARPS_KV × 32 线程；FA3 block = 1 个 producer warpgroup + 1~3 个 consumer warpgroup（每组 128 线程）。",
    [
        P_("三层职责：<b>Python Wrapper</b> 管「批次形状」（indptr/indices/长度表 → 调度计划），<b>C++ Dispatched 函数</b> 管「选哪把刀」（运行时值 → 编译期模板常量的 DISPATCH 分支 + kernel launch），<b>kernel</b> 管「怎么算」（tile 循环 + online softmax）。层与层之间只传 POD 参数结构体（如 BatchDecodeParams，21 个字段）和裸指针。"),
        note("src", "JIT 产物按 URI 缓存：get_batch_decode_uri 把 dtype/head_dim/pos_encoding/滑窗/softcap 拼成唯一键，同一组参数第二次调用直接命中缓存的 .so，不重新编译。目录：FLASHINFER_JIT_DIR = workspace/cached_ops，生成源码在 workspace/generated。"),
        P_("FA2 风格（FlashInfer prefill.cuh）线程组织：一个 CTA 内 <code>NUM_THREADS = NUM_WARPS_Q × NUM_WARPS_KV × 32</code>；Q 方向 warp 数由 CTA_TILE_Q 决定（tile>16 → 4 个 Q warp），KV 方向 = 4/Q warp 数。多个 KV warp 各算一段 KV，最后 threadblock_sync_mdo_states 经共享内存合并。"),
        P_("FA3（Hopper）线程组织：<code>NumLoadWarpGroups = 1</code>（producer，只管 TMA 搬数据），NumMmaWarpGroups = 1~3（consumer，只管 WGMMA 矩阵乘 + softmax）。producer 用 warpgroup_reg_dealloc 把寄存器让给 consumer（如 2 个 consumer 时 producer 只留 24 个寄存器/线程，consumer 拿 240）。"),
        note("comment", "寄存器重分配的动机有注释：producer 若用 cp.async 搬 KV（PagedKVNonTMA 路径）需要更多寄存器，所以 LoadRegisterRequirement 在 Use_TMA_KV 时是 24、否则 40（flash_fwd_kernel_sm90.h:81-83 上方注释：<i>\"If we use cp.async to load K and V, we need more registers for the producer WG.\"</i>）。"),
    ],
    [
        f(R("fi:BatchDecodeWrapper"), "Python 侧 decode 门面：plan/run 分离"),
        f(R("fi:BatchPrefillPagedWrapper"), "Python 侧 prefill/append 门面"),
        f(R("fi:gen_jit_spec"), "JIT 规格组装：源文件 + 编译 flags → JitSpec"),
        f(R("fi:JitSpec.build_and_load"), "缓存命中直接 load；miss 则 ninja 编译"),
        f(R("fi:KernelTraits"), "FA2 风格 kernel 的全部编译期特征（tile/warp/线程数）"),
        f(R("fi:KernelTraits.NUM_THREADS"), "NUM_THREADS = NUM_WARPS_Q × NUM_WARPS_KV × 32"),
        f(R("fa:FlashAttnFwdSm90"), "FA3 kernel 顶层：producer/consumer 分叉"),
        f(R("fa:NumLoadWarpGroups"), "producer warpgroup 恒为 1"),
        f(R("fa:LoadRegisterRequirement"), "producer 寄存器预算（24/40/32/56）"),
    ],
    [
        p("use_tensor_cores", "False", "decode 默认走 CUDA core 路径；True 时借用 prefill kernel 走 Tensor Core（GQA 大 group 收益大）", P(DEC + ".__init__", "use_tensor_cores")),
        p("backend", "'auto'", "auto 在 SM90 上选 fa3，否则 fa2；可显式 'fa2'/'fa3'/'trtllm-gen' 等", P(DEC + ".__init__", "backend")),
        p("kv_layout", "'NHD'", "页内布局 [page, token, head, dim]；HND 是 [page, head, token, dim]", P(DEC + ".__init__", "kv_layout")),
        p("use_cuda_graph", "False", "开启后 plan 生成固定 padded_batch_size + block_valid_mask，run 可被 graph capture", P(DEC + ".__init__", "use_cuda_graph")),
        p("FLASHINFER_WORKSPACE_BASE", "$HOME/.cache/flashinfer", "JIT 缓存根目录；cached_ops 放 .so，generated 放渲染出的 .cu", EV("FLASHINFER_WORKSPACE_BASE")),
        p("FLASHINFER_DISABLE_JIT", "未设(允许 JIT)", "设 1 后缓存 miss 直接抛 MissingJITCacheError——离线环境用预编译 wheel 时防意外编译", EV("FLASHINFER_DISABLE_JIT")),
    ],
    [
        "输入：宿主框架（vLLM/SGLang/裸 PyTorch）在自己的进程里 import flashinfer",
        "Python：Wrapper.__init__ 绑定 workspace buffer → plan() 把批次形状交给 C++ planner",
        "JIT：get_batch_decode_module(uri) → 缓存命中返回 .so；miss 则 Jinja 渲染 .cu → ninja/nvcc → tvm_ffi.load_module",
        "C++：BatchDecodeDispatched 用 DISPATCH 宏把 head_dim/group_size 等变成模板常量 → cudaLaunchKernel",
        "GPU：grid（chunk × kv_head × batch）→ CTA（warp 分工）→ 每线程向量加载 + online softmax",
        "输出：o（attention 结果）+ lse（log-sum-exp，供 split 合并/级联复用）写回宿主显存",
    ],
    [
        P_("<b>为什么 plan/run 分离？</b>decode 每步批次形状变化很小但 kernel launch 频繁。把「算调度计划」（CPU 二分搜索、算 indptr）从「发射 kernel」中拆出来，plan 一次、run 多次；配合 CUDA Graph 时 plan 产物地址固定，run 才能被录进图里回放。"),
        P_("<b>为什么 JIT 而不是预编译全部组合？</b>模板参数组合爆炸：dtype_q × dtype_kv × head_dim × pos_encoding × 滑窗 × softcap × GQA group……全编译产物按 GB 计。JIT 只编译实际用到的组合，URI 缓存保证同组合零重复编译。"),
        P_("<b>为什么 FA3 要拆 producer/consumer？</b>Hopper 的 TMA 是异步 DMA 引擎，一个线程发起就能搬整块 tile；让专职 warp 组发 TMA、其余 warp 组全力做 WGMMA，搬运和计算在时间上重叠，而不是像 FA2 那样所有 warp 轮流「搬完再算」。"),
        note("infer", "「刀具定制店」类比是教学推断；源码没有这种说法。分层职责本身（plan/run/JIT/kernel）是源码明确实现。"),
    ],
    [
        pit("「FlashInfer 是一个推理引擎/服务」",
            "它是算子库，没有进程/线程池/请求队列。进程模型属于宿主（vLLM 的 EngineCore 等）。本课程的「架构」指库的分层与 GPU 线程网格。",
            R("fi:BatchDecodeWrapper")),
        pit("「prefill 和 decode 是同一个 kernel 换个参数」",
            "两套独立 kernel：prefill.cuh（5436 行，Q tile × KV tile 的 GEMM 循环）与 decode.cuh（1224 行，Q 只有 1 行，向量化点积 + warp reduce）。数据通路、warp 分工、调度策略都不同。",
            R("fi:SingleDecodeKernel")),
        pit("「use_tensor_cores=True 会走 decode kernel 的 Tensor Core 版」",
            "decode.cuh 的 CUDA core kernel 不用 mma 指令；True 时 Python 侧直接改拿 get_batch_prefill_module，把 decode 当 q_len=1 的 prefill 跑（is_causal = q_len_per_req > 1）。",
            L("fi", "flashinfer/decode.py", 2157, "module = get_batch_prefill_module(")),
        pit("「FA3 的 producer warp 也在算 attention」",
            "warp_group_idx == 0 的 producer 分支只跑 mainloop.load（TMA/cp.async），不碰 WGMMA；寄存器都被 dealloc 让给 consumer 了。",
            L("fa", "hopper/flash_fwd_kernel_sm90.h", 308, "Producer")),
    ],
)

# ============================================================
# 模块 2 · 主流程：一次 Prefill + 一步 Decode 的 16 步接力
# ============================================================
STEPS = [
    step(1, "Host·规划", "Python Wrapper", "plan()：交出批次形状",
         "indptr/indices/last_page_len（CPU int32）+ num_qo_heads/num_kv_heads/head_dim/page_size → C++ plan 函数",
         "plan 的输入是「哪些请求、各多长、KV 页在哪」，不含任何 Q/K/V 数据本身。张量数据只在 run 时进场。",
         L("fi", "flashinfer/decode.py", 2236, "def plan("), fast=True,
         fastNote="plan/run 分离是全库最重要的抽象：CPU 规划一次，GPU 执行多次。"),
    step(2, "Host·规划", "DecodeWorkEstimation", "算占用率：这块卡能同时跑几个 CTA",
         "cudaOccupancyMaxActiveBlocksPerMultiprocessor(kernel) × num_sm → max_grid_size",
         "split-KV 的目标是把 grid 填满 SM。batch × kv_heads 已经 ≥ max_grid_size 就不 split——GPU 已经吃饱了。",
         L("fi", "include/flashinfer/attention/scheduler.cuh", 187, "max_grid_size = num_blocks_per_sm * num_sm"), fast=False),
    step(3, "Host·规划", "二分搜索", "决定 kv_chunk_size：每段 KV 切多大",
         "PartitionPagedKVCacheBinarySearchMinNumPagePerBatch(max_grid_size, gdy, num_pages, min=128/page_size) → (chunk_pages, new_batch_size)",
         "在「段数不超 grid 容量」约束下最大化每段页数；每段至少 128 个 token，防止切太碎、merge 开销盖过收益。",
         L("fi", "include/flashinfer/attention/scheduler.cuh", 205, "128 / (unsigned int)page_size"), fast=True,
         fastNote="CUDA Graph 模式下即使短序列也强制 split（注释原话：when using CUDAGraph, we always use partition-kv kernel），保证 grid 形状固定。"),
    step(4, "Host·规划", "DecodePlanImpl", "物化调度表：request_indices / kv_tile_indices / o_indptr",
         "DecodeSplitKVIndptr 把 (batch, chunk) 展开成 CTA 任务列表 → 写入 page-locked buffer → cudaMemcpyAsync 到 int_workspace",
         "GPU kernel 的 blockIdx.x 不再等于 batch_idx，而是查 request_indices[bx] 得到真实请求号——一个请求可能占多个 CTA。",
         L("fi", "include/flashinfer/attention/scheduler.cuh", 516, "cudaMemcpyAsync(int_buffer, page_locked_int_buffer"), fast=False),
    step(5, "Host·规划", "CUDA Graph 兼容层", "padded_batch_size + block_valid_mask",
         "graph 模式：padded_batch_size = max_grid_size/gdy（固定）；block_valid_mask[i] = i < 真实批次数",
         "CUDA Graph 录制后 grid 尺寸不能变。批次变小时多发射的 CTA 查 mask 后直接 return，用「空转 CTA」换「形状固定」。",
         L("fi", "include/flashinfer/attention/scheduler.cuh", 508, "block_valid_mask_h[i] = i < new_batch_size"), fast=True,
         fastNote="kernel 侧对应 decode.cuh:436 的 if (block_valid_mask && !block_valid_mask[bx]) return;"),
    step(6, "Host·发射", "JIT 模块", "URI → 缓存 .so → 导出函数",
         "get_batch_decode_module(dtype_q, dtype_kv, head_dim, ...) → tvm_ffi 模块的 plan/run 函数指针",
         ".so 里由 TVM_FFI_DLL_EXPORT_TYPED_FUNC 导出 plan/workspace_size/ragged_run/paged_run 四个 C 符号，Python 经 tvm_ffi 调用。",
         L("fi", "csrc/batch_prefill_jit_binding.cu", 56, "TVM_FFI_DLL_EXPORT_TYPED_FUNC(plan"), fast=False),
    step(7, "Host·发射", "DISPATCH 宏", "运行时值 → 编译期常量",
         "DISPATCH_GQA_GROUP_SIZE(group_size) / DISPATCH_NUM_MMA_KV(max_mma_kv) → 选中一个模板实例 → cudaLaunchKernel",
         "宏展开成 if/else 链，每个分支里 GROUP_SIZE 是 constexpr。kernel 内的除法、循环边界全部编译期定死，寄存器分配最优。",
         R("fi:BatchDecodeDispatched"), fast=True,
         fastNote="这就是「为什么组合要 JIT」的另一面：每个 DISPATCH 分支都是一份独立机器码。"),
    step(8, "Prefill·装载", "load_q_global_smem", "Q tile 进共享内存",
         "全局内存 Q（qo_len × group_size 行打包）→ cp.async → swizzle 后的 q_smem",
         "GQA 把 group_size 个 Q head 打包进同一 tile 的行：packed_qo_len = qo_len × group_size，一次 KV 读取服务整组 head。",
         R("fi:prefill.load_q_global_smem"), fast=True,
         fastNote="PackGQA 是 prefill/decode 统一省 KV 带宽的关键：KV 只读一遍，组内 head 共享。"),
    step(9, "Prefill·流水", "produce_kv", "KV tile 双缓冲预取",
         "cp.async 异步拷 K(iter+1)/V(iter+1) → commit_group；主循环 wait_group<1> 只等 K(iter)/V(iter)",
         "计算 iter 的同时搬运 iter+1：共享内存开两份 KV buffer，wait_group<1> 表示「允许最近 1 组还在飞」。",
         R("fi:prefill.produce_kv"), fast=True,
         fastNote="SM80+ 才有 cp.async；DISPATCH_COMPUTE_CAP_DECODE_NUM_STAGES_SMEM 在老架构上把流水级数降为 1。"),
    step(10, "Prefill·计算", "compute_qk", "S = Q·Kᵀ（Tensor Core）",
         "ldmatrix.m8n8.x4 从 swizzle smem 取 Q/K 片段 → mma.sync.m16n8k16 → s_frag[NUM_MMA_Q][NUM_MMA_KV][8]",
         "每 warp 一次 mma 算 16×8×16 的小矩阵乘；s_frag 常驻寄存器，整个 KV 循环不落显存——这就是 FlashAttention 省 IO 的本质。",
         R("fi:prefill.compute_qk"), fast=True,
         fastNote="S 矩阵（qo_len × kv_len）从不完整存在于任何存储层级，只以 tile 形式活在寄存器里。"),
    step(11, "Prefill·计算", "logits_mask", "因果掩码 + GQA 还原",
         "group_size.divmod(packed_idx) 还原 (q_idx, head_idx) → 越界/causal/滑窗位置填 -inf",
         "uint_fastdiv 用乘法+移位替代整数除法（GPU 上除法极慢）。掩码填的是 IEEE -inf 而非 -5e4 哨兵值（math.cuh 注释明确说过旧值会误伤合法 logit）。",
         R("fi:prefill.logits_mask"), fast=False),
    step(12, "Prefill·计算", "update_mdo_states", "online softmax：更新 m 和 d",
         "m_new = max(m_old, rowmax(S))；d = d·exp2(m_old−m_new) + rowsum(exp2(S−m_new))",
         "不存整行 S 也能算 softmax：维护「当前最大值 m + 指数和 d」两个标量，每来一个 KV tile 就递归修正。全程用 exp2（ex2.approx.ftz）替代 exp，sm_scale 预乘 log2e。",
         R("fi:prefill.update_mdo_states"), fast=True,
         fastNote="log2 域是刻意的：GPU 硬件只有 2^x 的快速指令（ex2.approx），e^x 要软件展开。"),
    step(13, "Prefill·计算", "compute_sfm_v", "O += P·V，并回缩旧 O",
         "o_frag = o_frag·exp2(m_old−m_new) + (exp2(S−m_new) 转 fp16) · V_tile",
         "m 变大时旧的累积 O 权重过期，乘一个修正因子即可——不用重算。P 转 fp16 进 mma，O 用 fp32 寄存器累积。",
         R("fi:prefill.compute_sfm_v"), fast=True,
         fastNote="「回缩旧结果」是 online softmax 能流式处理的核心技巧，state_t.merge 是它的跨 CTA 版本。"),
    step(14, "Prefill·收尾", "sync + write_o", "跨 warp 合并 → 归一化 → 写回",
         "threadblock_sync_mdo_states（NUM_WARPS_KV>1 时经 smem 合并 m/d/o）→ normalize（除 d）→ write_o_reg_gmem",
         "KV 方向的多个 warp 各持有部分和，用与 split-KV 相同的 merge 数学在 CTA 内合并；最后 o/d 得到真正 softmax 加权结果。",
         R("fi:prefill.threadblock_sync_mdo_states"), fast=False),
    step(15, "Decode·执行", "BatchDecodeDevice", "每 CTA 认领一段 KV，CUDA core 点积",
         "bx → request_indices[bx]/kv_tile_indices[bx]；页表 divmod 翻译地址 → K 向量与 q_vec 点积 → update_local_state → sync_state",
         "decode 的 Q 只有 1 行，GEMM 退化成一堆点积，Tensor Core 喂不饱；改用 CUDA core + 128bit 向量加载，瓶颈在把 KV 从 HBM 读进来。",
         R("fi:BatchDecodeDevice"), fast=True,
         fastNote="memory-bound 的对策不是更强的算力，而是 split-KV 提高并行度 + 向量加载榨干带宽。"),
    step(16, "Decode·合并", "VariableLengthMergeStates", "把各段部分结果合成最终 O",
         "tmp_v/tmp_s（每段的 o 和 lse）+ o_indptr → 按 state_t.merge 数学逐请求合并 → 最终 o/lse",
         "每段输出的是「未归一化的部分 attention + LSE」，合并时按 max(m) 重加权——和第 12-13 步的 online softmax 是同一套数学，只是跨 CTA 执行。",
         R("fi:VariableLengthMergeStates"), fast=True,
         fastNote="lse = m + log2(d)。有 LSE 就能无损合并任意两段 attention——这也是级联/共享前缀复用的基础。"),
]

m2 = module(
    "m2", "MAIN FLOW", "主流程：一次 Prefill + 一步 Decode 的 16 步接力",
    "从 wrapper.plan() 到最终 O 写回显存，中间经过 CPU 二分搜索、JIT 缓存、DISPATCH 宏展开、GPU 上的双缓冲流水与 online softmax。这一节用可单步回放的动画把每一步走一遍——先建立「谁先后」的时间感，再回头看代码。第 1-7 步 prefill/decode 共享（规划+发射），8-14 是 prefill 专属，15-16 是 decode 专属。",
    "一条<b>寿司流水线</b>：plan 是店长排班（今天几桌客人、每桌多长的单子 → 决定切几个工位、每个工位负责哪一段）；JIT 是按菜单定制刀具（第一次做这道菜才打刀，之后直接用）；prefill 是大宴会备菜——整筐鱼（Q tile）一次进场，传送带不停送配料（KV 双缓冲），厨师边尝边调味（online softmax：记住目前最咸的一口 m，之前的调味按比例回调）；decode 是单点寿司——只有一位客人（Q=1 行），活全在从冷库搬鱼（读 KV），所以把冷库分段包给多个搬运工（split-KV），最后把各段的半成品拼成一盘（MergeStates）。",
    "推理引擎每层 attention 调用一次算子。prefill 阶段：qo_len = prompt 长度，compute-bound，走 GEMM 密集的 prefill kernel（Q tile × KV tile 循环 + online softmax）；decode 阶段：qo_len = 1，memory-bound，走 decode kernel（向量化点积 + split-KV + merge）。两阶段共享同一套 host 侧机制：plan（CPU 调度规划）→ JIT 模块（模板特化）→ DISPATCH（编译期常量）→ launch → （split 时）MergeStates 合并。TTFT 由 prefill 路径决定，ITL 由 decode 路径决定。",
    [
        P_("整条链路<b>只有一次 H2D 拷贝</b>（plan 物化的调度表，cudaMemcpyAsync），Q/K/V/O 全程在 GPU 显存。run() 不再做任何 CPU 侧形状计算——这是 decode 每步几十微秒级 launch 开销的前提。"),
        note("src", "prefill 主循环的流水线协议：USE_KV_SHARED_SMEM 时 wait_group<0>（K/V 共用 buffer，必须全等），否则 wait_group<1>（K/V 独立双缓冲，允许下一组还在飞）。注释原话：<i>\"Shared K/V serializes loads (no K/V prefetch overlap) -> drain fully.\"</i>"),
        P_("decode kernel 内部还有一层<b>三级流水</b>：bdz 个 warp 组沿 KV 方向分工，num_stages_smem 份共享内存缓冲，cp.async.wait_group<2*num_stages_smem-1> 控制飞行中的加载组数；页表地址翻译（divmod + protective_get_kv_offset）与计算交错进行。"),
        P_("merge 不是 decode 专属：prefill 的 split-KV（PrefillBinarySearchKVChunkSize）、CTA 内跨 warp 合并（threadblock_sync_mdo_states）、级联注意力（MultiLevelCascadeAttentionWrapper）用的都是 state_t 的 (o, m, d) 合并数学。<b>一套数学，四处复用</b>。"),
        note("comment", "FA3 把流水做到 warp 组之间：fwd_step 注释原话 <i>\"Each step does gemm0 for iter n_block, gemm1 for iter n_block + 1, and softmax for iter n_block.\"</i>——第 n 块的 QK、第 n+1 块的 PV、第 n 块的 softmax 三件事交错，隐藏 softmax 的非矩阵乘延迟。"),
    ],
    [
        f(R("fi:DecodePlan"), "decode plan 入口（C++）"),
        f(R("fi:DecodeWorkEstimation"), "占用率估计 + split 决策"),
        f(R("fi:PartitionBinarySearch"), "KV 分段二分搜索"),
        f(L("fi", "include/flashinfer/attention/scheduler.cuh", 361, "DecodeSplitKVIndptr"), "(batch, chunk) → CTA 任务表"),
        f(R("fi:SinglePrefillKernel"), "prefill kernel 顶层"),
        f(R("fi:prefill.update_mdo_states"), "online softmax 核心"),
        f(R("fi:BatchDecodeDevice"), "decode kernel 主体"),
        f(R("fi:VariableLengthMergeStates"), "split-KV 合并"),
        f(R("fa:fwd_step"), "FA3 的三步交错（对照阅读）"),
    ],
    [
        p("q_len_per_req", "1", "每请求 Q 行数；>1 即投机解码/多 token decode，自动转 prefill kernel 且 is_causal=True", P(DEC + "._plan_impl", "q_len_per_req")),
        p("disable_split_kv", "False", "关掉 split-KV（fa2 后端）；调试或批次极大时用", P(DEC + "._plan_impl", "disable_split_kv")),
        p("fixed_split_size", "None", "固定每段 KV 大小（token 数），跳过二分搜索；CUDA Graph 场景可保证确定分段", P(DEC + "._plan_impl", "fixed_split_size")),
        p("non_blocking", "True", "plan 的 H2D 拷贝走异步；调用方需保证 page-locked buffer 生命周期", P(DEC + "._plan_impl", "non_blocking")),
        p("float_workspace_buffer", "必填", "split-KV 中间结果（tmp_v/tmp_s）的显存池，文档推荐 128MB", P(DEC + ".__init__", "float_workspace_buffer")),
    ],
    [
        "输入：indptr/indices/last_page_len + 形状参数（plan）；q + paged KV（run）",
        "CPU：占用率估计 → 二分搜索 kv_chunk_size → 物化 request_indices/kv_tile_indices/o_indptr → H2D",
        "发射：JIT 缓存 .so → DISPATCH 模板特化 → cudaLaunchKernel（graph 模式固定 grid + valid mask）",
        "GPU prefill：Q 进 smem → KV 双缓冲循环 [compute_qk → logits_mask → update_mdo → compute_sfm_v] → 跨 warp 合并 → 写 O",
        "GPU decode：认领 (request, chunk) → 页表翻译 → 点积 + update_local_state → sync_state → 写 tmp_v/tmp_s",
        "合并：MergeStates 按 (o, m, d) 数学逐请求归并 → 最终 o + lse",
        "输出：o 写回宿主 tensor；lse 可选返回（投机解码验证/级联复用需要）",
    ],
    [
        P_("<b>为什么 prefill 用 Tensor Core、decode 默认不用？</b>mma 指令一次算 16×8×16，Q 只有 1 行时 15/16 的算力浪费；decode 的瓶颈根本不在算力而在 KV 读取带宽。CUDA core + vec8 加载能把带宽吃满，还省下 mma 的寄存器开销。GQA group≥4 时打包后行数够多，Tensor Core 才重新划算（use_tensor_cores=True 转 prefill kernel）。"),
        P_("<b>为什么 online softmax 能省显存？</b>朴素 attention 要物化 S=QKᵀ（qo_len×kv_len，长序列时按 GB 计）再 softmax。online 版本把「求 max、求 sum、加权 V」折叠进 KV tile 循环，S 只以寄存器 tile 存在，显存占用从 O(L²) 降到 O(L)。"),
        P_("<b>为什么 split-KV 能提速 decode？</b>batch=1、kv_heads=8 时只有 8 个 CTA，132 个 SM 的 H100 大部分闲着。把 KV 沿长度切成 chunk，每 chunk 一个 CTA，SM 占用率上去，HBM 带宽才能被并行读满。代价是一次 merge kernel——所以有 128/256 token 的最小段长下限。"),
        note("comment", "FA3 的 num_splits_heuristic 注释解释了权衡：<i>\"we also don't want too many splits as that would incur more HBM reads/writes. So we find the best efficiency, then find the smallest number of splits that gets 85% of the best efficiency.\"</i>"),
    ],
    [
        pit("「decode 慢是因为算力不够」",
            "decode 是 memory-bound：每步要把整个 KV cache 从 HBM 读一遍，算术强度极低。换更强的卡不如减少 KV 读取量（GQA/量化/分页复用）或提高带宽利用率（split-KV/向量加载）。",
            R("fi:BatchDecodeDevice")),
        pit("「split-KV 段数越多越快」",
            "段数受 max_grid_size 约束，且每段至少 128（batch decode）/256（single decode）token；merge 本身要再读一遍中间结果。FA3 启发式取「达到最优波效率 85% 的最小段数」而不是最大段数。",
            L("fa", "hopper/heuristics.h", 53, "0.85 * max_efficiency")),
        pit("「plan 每次 run 前都要调」",
            "plan 只在批次形状（请求数/长度分布/页表）变化时调。run 之间 KV 追加若不改页表结构，可复用计划；CUDA Graph 场景 plan 一次、graph replay 多次。",
            L("fi", "flashinfer/decode.py", 2236, "def plan(")),
        pit("「prefill 的 S 矩阵存在共享内存里」",
            "S 只以 s_frag 寄存器 tile 存在（每 warp NUM_MMA_Q×NUM_MMA_KV×8 个累加器）；共享内存放的是 Q/K/V tile 和跨 warp 合并用的少量 m/d/o。",
            L("fi", "include/flashinfer/attention/prefill.cuh", 2709, "s_frag[NUM_MMA_Q][NUM_MMA_KV][8]")),
    ],
)

# ============================================================
# 模块 3 · 持久化/配置存储层：KV 分页与 JIT 磁盘缓存
# ============================================================
m3 = module(
    "m3", "STORAGE", "存储层：GPU 上的 KV 页表 + 磁盘上的 JIT 缓存",
    "算子库没有数据库，它的「持久化」有两处：<b>GPU 显存里的分页 KV cache</b>（paged_kv_t：indptr/indices/last_page_len 三件套做页表）和<b>磁盘上的 JIT 产物缓存</b>（~/.cache/flashinfer/ 下 cached_ops 与 generated）。前者决定 kernel 怎么寻址，后者决定冷启动要不要等编译。",
    "KV 页表就是操作系统的<b>虚拟内存</b>：请求的 token 序列是「虚拟地址空间」，page 是「物理页框」，indices 数组是「页表」，indptr 是每进程页表的边界，last_page_len 记录最后一页用了几个字节。JIT 缓存则像 <b>ccache</b>：按「配方哈希」（URI）存编译产物，配方没变就直接取现成的。",
    "paged_kv_t<DType, IdType> 描述分页 KV：k_data/v_data 指向大池子，indices[page_iter] 把逻辑页号翻译成物理页号，get_elem_offset 用 stride_page/stride_h/stride_n 计算元素偏移；HND 布局 [page, head, token, dim]、NHD 布局 [page, token, head, dim]。JIT 侧：FLASHINFER_WORKSPACE_DIR（默认 $HOME/.cache/flashinfer/<version>）下 cached_ops 存 .so、generated 存渲染的 .cu；URI 由全部影响代码生成的参数拼成。",
    [
        P_("<b>页表三件套</b>：indptr[batch+1]（每请求的页号区间，前缀和）、indices[总页数]（逻辑页 → 物理页）、last_page_len[batch]（末页有效 token 数）。序列长度 = (页数−1)×page_size + last_page_len，get_length 就是这么算的。"),
        note("src", "地址翻译链：packed_page_iter → page_size.divmod 得 (page_iter, entry_idx) → __ldg(indices + page_iter) 读物理页号 → get_elem_offset = page_idx*stride_page + head_idx*stride_h + entry_idx*stride_n + feat_idx。protective_get_kv_offset 对越界 page_iter 返回 0 偏移，防 graph 模式空转 CTA 读非法地址。"),
        P_("<b>HND vs NHD</b>：HND 把 head 维放页内最外层（同 head 的 token 连续，利于 decode 按 head 读）；NHD 把 token 维放外层（同 token 的各 head 连续，利于 append 写入）。stride 三元组由布局决定，kernel 代码同一份。"),
        P_("<b>JIT 缓存键</b>：get_batch_decode_uri 把 dtype_q/dtype_kv/dtype_o/dtype_idx/head_dim_qk/head_dim_vo/pos_encoding_mode/use_sliding_window/use_logits_soft_cap 拼成字符串。任何一项变了就是新 URI、新 .so——这也是「参数组合爆炸」在磁盘上的样子。"),
        note("src", "缓存目录布局（jit/env.py:453-455）：FLASHINFER_JIT_DIR = workspace/cached_ops（.so），FLASHINFER_GEN_SRC_DIR = workspace/generated（.cu 源）。workspace 默认在 $HOME/.cache/flashinfer 下按版本分目录；FLASHINFER_CACHE_DIR 可整体改址。"),
        P_("csrc/ 下还有大量 <b>AOT 生成的 instantiations</b>（4724 个文件/563 万行，绝大多数在 generated/ 目录）——那是预编译 wheel 用的模板实例化，与 JIT 渲染的 .cu 是同一套模板的两种投产方式。读源码时排除 generated/ 才是手写核心。"),
    ],
    [
        f(R("fi:paged_kv_t"), "分页 KV 描述符（16 字段）"),
        f(R("fi:paged_kv_t.get_length"), "序列长度 = (页数−1)×page_size + last_page_len"),
        f(R("fi:paged_kv_t.get_elem_offset"), "stride 三元组地址计算"),
        f(R("fi:paged_kv_t.protective_get_kv_offset"), "越界保护（CUDA Graph 空转 CTA）"),
        f(R("fi:uint_fastdiv"), "page_size 快速除法"),
        f(R("fi:FLASHINFER_JIT_DIR"), "cached_ops 目录定义"),
        f(R("fi:FLASHINFER_CACHE_DIR"), "缓存根目录定义"),
        f(R("fi:get_batch_decode_uri"), "缓存键生成"),
    ],
    [
        p("page_size", "必填(plan)", "每页 token 数。影响 divmod 粒度与最小 split 段长（128/page_size 页）", P(DEC + "._plan_impl", "page_size")),
        p("kv_layout", "'NHD'", "HND=[page,head,token,dim]，NHD=[page,token,head,dim]；stride 由布局定", P(DEC + ".__init__", "kv_layout")),
        p("FLASHINFER_CACHE_DIR", "$HOME/.cache/flashinfer", "整体改址 JIT/cubin 缓存；多用户共享机器可指到大盘", EV("FLASHINFER_CACHE_DIR")),
        p("FLASHINFER_JIT_DIR", "workspace/cached_ops", ".so 缓存目录（派生值，一般不单独设）", R("fi:FLASHINFER_JIT_DIR")),
        p("FLASHINFER_DISABLE_VERSION_CHECK", "未设", "跳过缓存版本校验；升级库后旧缓存可能不兼容，慎用", EV("FLASHINFER_DISABLE_VERSION_CHECK")),
    ],
    [
        "写入：宿主引擎（vLLM 等）分配 KV 池并维护页表；flashinfer 只读页表，不管分配",
        "读取：kernel 内 packed_page_iter → divmod(page_size) → indices 查物理页 → stride 偏移 → cp.async/向量加载",
        "JIT 写：Jinja 渲染 .cu → generated/ → nvcc → cached_ops/<uri>/<name>.so",
        "JIT 读：build_and_load 先 try_load 缓存；命中零编译，miss 走 ninja",
        "输出：KV 数据进 smem/寄存器；.so 进 tvm_ffi 模块表",
    ],
    [
        P_("<b>为什么分页？</b>连续 KV 要求按 max_len 预留显存，碎片率极高。分页后按需分配、页粒度共享（前缀缓存/beam search），显存利用率大幅提升。这与 vLLM PagedAttention 是同一思想，页表格式也兼容（block_tables 可直接转 indptr/indices）。"),
        P_("<b>为什么 uint_fastdiv？</b>GPU 整数除法是几十周期的多指令序列；page_size 在 kernel 生命周期内不变，预计算魔数后 divmod 变成乘法+移位。页表翻译每 token 一次，这是热路径。"),
        P_("<b>为什么 JIT 缓存按版本分目录？</b>模板源码随库版本变化，同 URI 不同版本的 .so 二进制不兼容。版本入路径天然隔离，升级不炸旧环境。"),
        note("infer", "「ccache」类比是教学推断。缓存键包含哪些参数、目录布局是源码明确实现。"),
    ],
    [
        pit("「flashinfer 管理 KV 显存分配」",
            "它只消费页表（indptr/indices/last_page_len），分配/驱逐/前缀复用是宿主引擎的事。flashinfer 的 wrapper 甚至提供 block_tables/seq_lens 兼容入口帮你转换。",
            R("fi:paged_kv_t")),
        pit("「HND 和 NHD 只是名字不同，性能一样」",
            "布局决定 stride，进而决定合并访存模式：decode 按 head 读长序列时 HND 的同 head token 连续更友好；append 按 token 写时 NHD 更友好。选错布局带宽利用率下降。",
            L("fi", "include/flashinfer/page.cuh", 51, "HND")),
        pit("「删了 ~/.cache/flashinfer 会丢数据」",
            "里面只有编译产物与下载的 cubin，全部可再生；代价是下次调用重新 JIT（分钟级）。CLI 有 clear-cache 命令做这件事。",
            L("fi", "flashinfer/__main__.py", 779, "clear-cache")),
        pit("「indices 里存的是显存地址」",
            "存的是物理页号（整数），地址 = 页号 × stride_page + 偏移。和 OS 页表存页框号而非字节地址同构。",
            R("fi:paged_kv_t.get_elem_offset")),
    ],
)

# ============================================================
# 模块 4 · 对外协议栈：Python API 与 C ABI
# ============================================================
m4 = module(
    "m4", "API", "对外协议栈：Python API → tvm_ffi C ABI → kernel 参数结构体",
    "库的「协议」是三层方言：用户说 <b>Python</b>（Wrapper.plan/run，torch.Tensor 进出），Python 和 .so 之间说 <b>tvm_ffi C ABI</b>（TVM_FFI_DLL_EXPORT_TYPED_FUNC 导出的 plan/run 符号，DLTensor 传张量），.so 和 kernel 之间说 <b>POD 结构体</b>（BatchDecodeParams 等，裸指针 + 标量）。FA3 走的是另一条路：TORCH_LIBRARY 注册成 PyTorch 自定义算子。",
    "像<b>跨国贸易</b>：客户（用户代码）讲中文（Python），报关行（tvm_ffi / torch library）把货物翻译成国际通用单据（C ABI / DLTensor），工厂车间（kernel）只认工单（Params 结构体）。每层翻译都有固定格式，格式对不上就报错——所以 head_dim 不支持、dtype 组合没实例化时，错误在「报关」层就拦下，不会进车间。",
    "FlashInfer：Python Wrapper → get_batch_*_module(uri) 返回 tvm_ffi 模块 → 调用导出的 plan/workspace_size/ragged_run/paged_run。参数以位置列表传递（args list），C 侧解析成 Params 结构体。FlashAttention：flash_attn_interface.py 的 _flash_attn_forward → torch.ops.flash_attn_3.fwd（TORCH_LIBRARY 注册，schema 字符串声明全部参数）→ flash_api.cpp mha_fwd → run_mha_fwd。两条路线的 kernel 参数分别是 BatchPrefillPagedParams（39 字段）与 Flash_fwd_params（82 字段）。",
    [
        P_("<b>FlashInfer 的四个导出符号</b>：plan（调度规划）、workspace_size（算中间缓冲需求）、ragged_run（连续 KV 版执行）、paged_run（分页 KV 版执行）。batch prefill 的 .so 就这四个 C 函数，Python 侧按 backend 分发调用。"),
        note("src", "tvm_ffi.load_module(so_path) 加载 .so 并解析导出符号（jit/core.py:646）；JitSpec.build_and_load 先 try_load 缓存，miss 且 FLASHINFER_DISABLE_JIT 未设才编译。"),
        P_("<b>FA3 的 torch 算子 schema</b>：TORCH_LIBRARY(flash_attn_3, m) 用字符串声明 fwd 的完整签名（Tensor q/k/v、可变 k_new/v_new、cu_seqlens、page_table、num_splits、pack_gqa、sm_margin……）。Python 侧 torch.ops.flash_attn_3.fwd 调用，autograd 由 flash_attn_interface.py 的 autograd.Function 包装。"),
        P_("<b>参数结构体是「宽接口」</b>：Flash_fwd_params 82 个字段覆盖所有特性开关（指针为空即特性关闭），kernel 模板参数只保留影响代码生成的少数维度。运行时开关（如 window_left）走结构体字段，编译期开关（如 Is_causal）走模板——这是「组合爆炸控制」的关键分界。"),
        note("src", "FlashInfer 的 backend 选择函数 determine_attention_backend：SM90a 且特性组合被 FA3 支持（无自定义 mask/无 fp16 QK  reduction 等）且 head_dim 对 ∈ {64,128,256} 或 (192,128) → 'fa3'，否则 'fa2'。head_dim 检查是后来加的，防止选到没有实例化的 FA3 kernel。"),
    ],
    [
        f(R("fi:ffi_export_prefill"), "四个 TVM_FFI 导出符号"),
        f(R("fi:get_batch_prefill_module"), "Python → JIT 模块分发（含 trtllm-gen 等 backend）"),
        f(R("fi:BatchPrefillPagedParams"), "batch prefill 参数结构体（39 字段）"),
        f(R("fi:BatchDecodeParams"), "batch decode 参数结构体（21 字段）"),
        f(R("fa:TORCH_LIBRARY"), "FA3 torch 算子注册"),
        f(R("fa:mha_fwd"), "FA3 C++ 入口"),
        f(R("fa:Flash_fwd_params"), "FA3 参数结构体（82 字段）"),
        f(R("fi:determine_attention_backend"), "fa2/fa3 自动选择"),
        f(R("fi:is_fa3_prefill_head_dim_supported"), "FA3 head_dim 白名单"),
    ],
    [
        p("backend", "'auto'", "auto→fa3(SM90)/fa2；显式指定可绕过自动选择", P(DEC + ".__init__", "backend")),
        p("q_data_type", "'float16'", "Q 精度；与 kv_data_type 可不同（如 fp8 KV + bf16 Q）", P(DEC + "._plan_impl", "q_data_type")),
        p("kv_data_type", "None→同 q", "KV 精度；None 时跟 q_data_type", P(DEC + "._plan_impl", "kv_data_type")),
        p("pos_encoding_mode", "'NONE'", "NONE/ROPE_LLAMA/ALIBI；RoPE 融合进 kernel 省一次读写", P(DEC + "._plan_impl", "pos_encoding_mode")),
        p("window_left", "-1", "滑窗左界；-1 = 全注意力。≠-1 会改变 JIT URI（新 .so）", P(DEC + "._plan_impl", "window_left")),
        p("logits_soft_cap", "None", "Gemma 系 softcap；>0 同样改变 URI", P(DEC + "._plan_impl", "logits_soft_cap")),
    ],
    [
        "用户：wrapper.plan(indptr, indices, ...) / wrapper.run(q, paged_kv_cache)",
        "Python：组装 args 列表（buffer + 张量 + 标量）→ tvm_ffi 模块函数",
        "C ABI：TVM_FFI_DLL_EXPORT_TYPED_FUNC 包装层解析 DLTensor/标量 → 填 Params 结构体",
        "C++：Dispatched 函数 DISPATCH 模板维度 → 填 kernel 实参 → launch",
        "FA3 对照：torch.ops.flash_attn_3.fwd → mha_fwd 校验/填 Flash_fwd_params → run_mha_fwd",
        "输出：o/lse 张量（FlashInfer 可 out= 预分配；FA3 返回 tuple）",
    ],
    [
        P_("<b>为什么 FlashInfer 用 tvm_ffi 而 FA3 用 TORCH_LIBRARY？</b>FlashInfer 的 .so 是 JIT 产物，需要在运行时动态加载任意多个模块，tvm_ffi 的轻量 C ABI 适合；FA3 是 AOT 编译进 Python 包的单一扩展，注册成 torch 算子能直接享受 dispatcher/autograd/fake tensor 生态。"),
        P_("<b>为什么参数结构体这么宽？</b>kernel 是模板特化的，但「特性开关」若全走模板会组合爆炸。把不影响指令选择的开关（mask 指针、window、scale、stride）放进运行时结构体，模板只留 dtype/head_dim/tile 形状等真正改变代码的维度。"),
        note("infer", "「报关行」类比与两条路线的设计动机对比是教学推断；导出符号、schema、结构体字段是源码明确实现。"),
    ],
    [
        pit("「FlashInfer 的 run 返回新分配的 tensor」",
            "支持 out= 预分配输出（CUDA Graph 必需：地址固定）。不传 out 才内部分配。lse 同理。",
            L("fi", "flashinfer/decode.py", 3441, "def run(")),
        pit("「fa3 backend 支持任意 head_dim」",
            "FA3 prefill 只实例化了 head_dim ∈ {64,128,256} 与 (192,128) 组合；其它值 auto 会落到 fa2。这是 determine_attention_backend 里显式白名单。",
            R("fi:is_fa3_prefill_head_dim_supported")),
        pit("「改 window_left 只是运行时行为变化」",
            "use_sliding_window 进 JIT URI：-1 → 63 会触发编译一个新 .so。首次调用有明显的编译延迟，不是 bug。",
            R("fi:get_batch_decode_uri")),
        pit("「Flash_fwd_params 的 82 个字段都要填」",
            "mha_fwd 里 memset 清零后按需填；指针为 NULL 即特性关闭（如 page_table=nullptr → 连续 KV）。kernel 模板分支才决定代码路径。",
            R("fa:Flash_fwd_params")),
    ],
)

# ============================================================
# 模块 5 · 底层执行引擎：两条 kernel 数据通路
# ============================================================
m5 = module(
    "m5", "KERNEL", "执行引擎：prefill 的 GEMM 流水 vs decode 的向量点积",
    "同一个数学公式 softmax(QKᵀ/√d)V，两种完全不同的机器实现。prefill：Q tile（最多 128 行打包）× KV tile 的 mma 矩阵乘循环，寄存器里养着 s_frag/o_frag/m/d；decode：Q 只有 1 行，每线程拿 8 个元素做向量点积，warp 内 shuffle 归约。这一节把两条数据通路拆到指令级。",
    "prefill 像<b>中央厨房的炒菜机器人</b>：一整锅（16×8 小块）一起翻，传送带（cp.async）不停送料，机器人手臂（Tensor Core）一次动作顶人工十六次；decode 像<b>便利店关东煮</b>：一次只服务一位客人，活全在从冷库（HBM）搬货，店员（线程）每人搬一整箱（128bit 向量），搬完顺手算一下账（点积），最后全班组合账（warp reduce）。",
    "prefill kernel（SinglePrefillWithKVCacheDevice / BatchPrefill*Kernel）：CTA_TILE_Q 行打包 Q × CTA_TILE_KV = NUM_MMA_KV×NUM_WARPS_KV×16 列 KV 的 tile 循环；每 iter 执行 compute_qk（ldmatrix + mma.sync.m16n8k16）→ logits_mask → update_mdo_states（online softmax）→ compute_sfm_v（P·V + 旧 O 回缩）。decode kernel（BatchDecodeDevice）：bdx×bdy×bdz 线程网格，每线程 vec_size=16/sizeof(dtype) 个元素，compute_qk 点积 + update_local_state 累积 + sync_state 跨 warp 合并，state_t{o,m,d} 是统一的状态抽象。",
    [
        P_("<b>prefill 的寄存器账本</b>：s_frag[NUM_MMA_Q][NUM_MMA_KV][8]（QK 累加器）、o_frag[NUM_MMA_Q][NUM_MMA_D_VO][8]（输出累加器）、m[NUM_MMA_Q][2] / d[NUM_MMA_Q][2]（每行 softmax 状态）。NUM_MMA_KV 越大 KV tile 越宽、循环越少，但寄存器压力越大——max_num_mma_kv_reg 按 head_dim/NUM_MMA_Q/RoPE 组合限制到 2 或 8/NUM_MMA_Q。"),
        note("src", "tile 尺寸公式：CTA_TILE_KV = NUM_MMA_KV × NUM_WARPS_KV × 16；NUM_THREADS = NUM_WARPS_Q × NUM_WARPS_KV × 32。CTA_TILE_Q>16 → 4 个 Q warp（get_num_warps_q），KV warp 数 = 4/Q warp 数。共享内存上限 kMaxSmemPerBlockOptin = SM80+ 101376 字节 / 老架构 65536。"),
        P_("<b>decode 的线程几何</b>：bdx = head_dim/vec_size（一线程管 8/16 个连续元素），bdy = 每 warp 服务的 Q head 数（GQA 组内），bdz = KV 方向 warp 数。get_heuristic_num_threads：group_size=8 时 512 线程（fp8 时 256，寄存器不够），否则 128。"),
        P_("<b>state_t：全库统一的状态货币</b>。o = exp(logit−m)·v 的加权和（未除 d），m = 已见最大 logit，d = exp(logit−m) 之和。init 时 m=-inf、d=1；merge(other) 用 max(m) 重加权两边；get_lse = m + log2(d)。CTA 内合并、split-KV 合并、级联复用，全是这一个结构体。"),
        note("comment", "math.cuh 的 inf 定义注释原话：<i>\"IEEE -inf (not a finite sentinel like the historical -5e4, which misclassified valid logits below it); softmax consumers clamp their exponent subtrahends to keep (-inf) - (-inf) from producing NaN.\"</i>——掩码哨兵值从 -5e4 改成真 -inf，并配套 clamp 防 NaN。"),
        P_("<b>PTX 指令清单</b>（都在源码里可指认）：ex2.approx.ftz.f32（2^x，softmax 指数）、shfl.sync.bfly.b32（warp 蝶式归约）、ldmatrix.sync.aligned.m8n8.x4（smem→寄存器矩阵装载）、mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32（Tensor Core）、cp.async.commit_group/wait_group（异步拷贝流水）。"),
    ],
    [
        f(R("fi:SinglePrefillKernel"), "prefill kernel 入口"),
        f(R("fi:prefill.compute_qk"), "ldmatrix + mma 的 QK 通路"),
        f(R("fi:prefill.compute_sfm_v"), "P·V + 旧 O 回缩"),
        f(R("fi:prefill.threadblock_sync_mdo_states"), "CTA 内跨 KV warp 合并"),
        f(R("fi:KernelTraits.CTA_TILE_KV"), "KV tile 宽度公式"),
        f(R("fi:decode.compute_qk"), "decode 点积通路"),
        f(R("fi:decode.update_local_state"), "o += s[j]·v_vec"),
        f(R("fi:decode.sync_state"), "decode 跨 warp 合并"),
        f(R("fi:state_t"), "(o, m, d) 状态结构体"),
        f(R("fi:state_t.merge"), "跨段合并数学"),
        f(R("fi:math.ptx_exp2"), "ex2.approx.ftz.f32"),
        f(R("fi:mma.mma_sync_m16n16k16"), "mma.sync.m16n8k16 封装"),
        f(R("fi:get_heuristic_num_threads"), "decode 线程数启发式"),
    ],
    [
        p("NUM_MMA_KV", "DISPATCH 1/2/4/8", "KV tile 的 mma 次数；寄存器/共享内存/占用率三方权衡后由 host 侧选", MACRO("DISPATCH_NUM_MMA_KV")["loc"]),
        p("CTA_TILE_Q", "16/32/64/128", "Q tile 行数（含 GQA 打包）；FA2DetermineCtaTileQ 按平均 packed qo_len 选", R("fi:FA2DetermineCtaTileQ")),
        p("vec_size(decode)", "16/sizeof(dtype)", "每线程向量宽度：fp16→8 元素=128bit，fp8→16 元素", L("fi", "include/flashinfer/attention/decode.cuh", 429, "head_dim = bdx * vec_size")),
        p("num_stages_smem", "SM80+ 2 / 老架构 1", "decode 共享内存流水级数（DISPATCH_COMPUTE_CAP_DECODE_NUM_STAGES_SMEM）", MACRO("DISPATCH_COMPUTE_CAP_DECODE_NUM_STAGES_SMEM")["loc"]),
        p("sm_scale", "None→1/√head_dim", "softmax 缩放；kernel 内预乘 log2e 转 log2 域", P(DEC + "._plan_impl", "sm_scale")),
    ],
    [
        "prefill 输入：q_smem（swizzle 后）+ k_smem/v_smem（双缓冲）",
        "每 iter：ldmatrix 取片段 → mma 得 s_frag → mask 填 -inf → m/d 更新（exp2）→ s_frag 转 fp16 → mma 累积 o_frag（旧 o 先乘修正因子）",
        "循环结束：跨 KV warp 经 smem 合并 (o,m,d) → o/d 归一化 → 经 o_smem 写回 gmem",
        "decode 输入：q_vec（寄存器）+ K/V smem（多级缓冲）",
        "每 iter：页表翻译 → K 向量点积（含融合 RoPE）→ st.m/d 更新 → V 向量累积 st.o → warp shuffle + smem 合并",
        "输出：prefill 直接写 o；decode split 时写 tmp_v/tmp_s 等 merge",
    ],
    [
        P_("<b>为什么 s_frag 用 fp32、P 转 fp16？</b>QK 累加和 softmax 统计量需要 fp32 精度防溢出/下溢；而 P∈[0,1] 转 fp16 进 mma 几乎无损，却让 PV 乘加吞吐翻倍。这是「精度放在刀刃上」的典型分配。"),
        P_("<b>为什么 decode 不用 mma？</b>mma 的最小 M 维是 16，Q=1 行时要么补零浪费 15/16 算力，要么 PackGQA 凑行（group 小时凑不满）。向量化点积 + shuffle 归约对小 M 反而高效，且寄存器占用低、可以开更多 CTA。"),
        P_("<b>为什么共享内存要 swizzle？</b>32 个 bank 的 smem 在矩阵转置式访问下会 bank conflict；k128B/k64B swizzle 把地址异或重排，让 ldmatrix 的 8×8 块访问落满 32 个 bank 无冲突。"),
        note("infer", "「炒菜机器人/关东煮」类比是教学推断；指令、寄存器布局、tile 公式全部源码明确。"),
    ],
    [
        pit("「FlashAttention 快是因为用了 Tensor Core」",
            "FA2 论文的核心是 IO-aware tiling + online softmax（省 HBM 读写），Tensor Core 只是执行手段。decode kernel 不用 Tensor Core 照样是最优路径——瓶颈不同，武器不同。",
            R("fi:decode.compute_qk")),
        pit("「m 初始化为 0」",
            "m 初始 = -inf（math::inf 取负），d 初始 = 1。若 m=0，所有负 logit 的 exp 会被错误放大。state_t::init 写得明明白白。",
            L("fi", "include/flashinfer/attention/state.cuh", 39, "m = -math::inf")),
        pit("「exp 就是 exp」",
            "kernel 里全是 exp2：sm_scale 预乘 log2e（variants.cuh: sm_scale_log2 = params.sm_scale * math::log2e），指数用 ex2.approx.ftz 单指令。读代码时看到 exp2 不要以为是另一种算法。",
            L("fi", "include/flashinfer/attention/variants.cuh", 54, "sm_scale_log2 = params.sm_scale * math::log2e")),
        pit("「NUM_MMA_KV 越大越好」",
            "受寄存器（max_num_mma_kv_reg）与共享内存（kMaxSmemPerBlockOptin）双重约束；host 侧还会按 num_ctas_per_sm 占用率目标反推上限。超限的 tile 配置直接 launch 失败或掉占用率。",
            L("fi", "include/flashinfer/attention/prefill.cuh", 5080, "max_num_mma_kv_reg")),
    ],
)

# ============================================================
# 模块 6 · 高性能路径：FA3 Hopper 与加速技术清单
# ============================================================
m6 = module(
    "m6", "FAST PATH", "高性能路径：FA3 的 warp specialization、TMA、PackGQA 与 split 启发式",
    "FA2 风格已经把 tiling + online softmax 做对了，FA3 在 Hopper 上再叠四件事：<b>warp specialization</b>（搬运/计算分组）、<b>TMA</b>（硬件 DMA 搬 tile）、<b>IntraWGOverlap</b>（GEMM 与 softmax 三步交错）、<b>persistent scheduler</b>（CTA 常驻领任务）。再加上两家共有的 PackGQA 与 split-KV 启发式，构成 decode/prefill 优化的完整武器库。",
    "FA2 像<b>一个厨师又搬又炒</b>：搬完一筐菜才能开火，锅（Tensor Core）经常空着等菜。FA3 改成<b>米其林后厨</b>：专职传菜员（producer WG + TMA 传送带）只管把菜放到窗口（smem），大厨（consumer WG + WGMMA）只管炒；两个大厨还错开工序（你炒上一锅时我调味这一锅，IntraWGOverlap）；餐厅座位固定（persistent CTA），服务员拿着任务单轮流领（tile scheduler），不让灶台空转。",
    "FA3 kernel = FlashAttnFwdSm90<CollectiveMainloop, CollectiveEpilogue, TileScheduler>。Mainloop：Use_TMA_Q = !PackGQA、Use_TMA_KV = !PagedKVNonTMA；producer 发 TMA，consumer 跑 WGMMA（GMMA::ss/rs_op_selector）；UseSchedulerBarrier 时两个 consumer WG 用 named barrier 做 softmax/GEMM pingpong。tile 尺寸由 tile_size_fwd_sm90 按 (headdim, headdim_v, causal, local, dtype, paged, softcap) 查表；split 数由 num_splits_heuristic 按波效率选；PackGQA 由 should_pack_gqa 按 tile 利用率选。",
    [
        P_("<b>warp specialization 的寄存器经济学</b>：每 SM 寄存器总量固定。producer 只发 TMA 不需要寄存器（24/线程），consumer 拿 240/线程养大 tile 累加器。warpgroup_reg_dealloc/alloc 在 kernel 开头动态重分配——这是 Hopper 独有指令，FA2 做不到。"),
        note("src", "TMA 使用条件（mainloop:56-57）：Use_TMA_Q = !PackGQA（打包后的 Q 行不连续，TMA 描述符做不了，退回 cp.async，PackGQAManager 注释原话 <i>\"We use CpAsync for Q, since TMA doesn't work there\"</i>）；Use_TMA_KV = !PagedKVNonTMA（非 TMA 分页路径用 cp.async 逐页搬）。"),
        P_("<b>IntraWGOverlap</b>：fwd_step 把第 n 块的 gemm0（QK）、第 n+1 块的 gemm1（PV）、第 n 块的 softmax 交错发射。softmax 的 exp2/归约是非矩阵乘指令，正好填进 WGMMA 的异步等待窗口。RescaleOBeforeGemm 在 head_dim>128 时把 O 回缩挪到 GEMM 前进一步藏延迟。"),
        P_("<b>tile 尺寸查表</b>：tile_size_fwd_sm90 返回 (kBlockM, kBlockN, IntraWGOverlap 相关 bool, RS bool)。例如 16-bit headdim≤128 → {128, 176 或 128, true, true}；headdim≤64 且 headdim_v=512（MLA 形）→ {64,64,false,false}。12 条分支全部脚本解析进 12 节的表。"),
        P_("<b>split 启发式（FA3）</b>：total_mblocks ≥ 0.8×SM 数 → 基本不 split（除非单 head KV > 50MB L2 且非 causal）；num_n_blocks ≤ 4 → 不 split；否则枚举 split 数算波效率 n_waves/ceil(n_waves)，取达到最优 85% 的最小值。"),
        P_("<b>PackGQA 决策</b>：should_pack_gqa 比较打包前后的 tile 利用率 seqlen/round_up(seqlen, kBlockM)，打包收益 >10% 才开；varlen 一律开；SM8x/非 TMA 分页/Split 强制开（减少编译组合）。PackGQA 把 group 个 Q head 塞进 tile 行，KV 每页只读一遍。"),
        note("src", "FlashInfer 侧对应物：prefill kernel 的 qo_packed_idx_base + group_size.divmod 还原 (q_idx, head_idx)；FA2DetermineCtaTileQ 按 avg_packed_qo_len（= qo_len×group_size）选 CTA_TILE_Q。两家 PackGQA 思想一致。"),
    ],
    [
        f(R("fa:FlashAttnFwdSm90"), "FA3 kernel 顶层"),
        f(R("fa:LoadRegisterRequirement"), "producer/consumer 寄存器预算"),
        f(R("fa:CollectiveMainloopFwdSm90"), "主循环：TMA + WGMMA + 交错"),
        f(R("fa:TiledMmaQK"), "WGMMA tiled mma 选择（ss/rs）"),
        f(R("fa:UseSchedulerBarrier"), "双 WG pingpong 开关"),
        f(R("fa:fwd_step"), "三步交错 lambda"),
        f(R("fa:Softmax.online_softmax"), "FA3 softmax（row_sum 延迟归约）"),
        f(R("fa:tile_size_fwd_sm90"), "tile 尺寸查表"),
        f(R("fa:num_splits_heuristic"), "split 数波效率启发式"),
        f(R("fa:should_pack_gqa"), "PackGQA 决策"),
        f(R("fa:PackGQAManager"), "打包 Q 的 cp.async 装载"),
        f(R("fa:StaticPersistentTileScheduler"), "persistent scheduler 之一"),
        f(R("fi:device_support_pdl"), "PDL：SM90+ 默认开"),
    ],
    [
        p("num_splits (FA3)", "kvcache 接口 0=启发式", "0 → get_num_splits 自动；1 → 强制不 split；>1 → 手动指定", P("flash_attn_with_kvcache", "num_splits")),
        p("pack_gqa (FA3)", "None=启发式", "None → should_pack_gqa 按 tile 利用率决定；True/False 强制", P("flash_attn_with_kvcache", "pack_gqa")),
        p("sm_margin (FA3)", "0", "从 SM 总数里扣掉几个给别的 kernel（共置场景）；影响 split/persistent 决策", P("flash_attn_with_kvcache", "sm_margin")),
        p("enable_pdl (FI)", "None→SM90+ 开", "Programmatic Dependent Launch：前一 kernel 收尾时下一 kernel 提前启动", R("fi:device_support_pdl")),
        p("use_tensor_cores (FI)", "False", "GQA group 大时开：decode 转 prefill kernel 吃 Tensor Core", P(DEC + ".__init__", "use_tensor_cores")),
    ],
    [
        "FA3 输入：Q/K/V（+page_table 可选）→ mha_fwd 填 params → get_num_splits/get_pack_gqa 决策",
        "launch：run_flash_fwd<Arch, kHeadDim, ClusterM, ..., PackGQA, Split, ...> 模板实例",
        "producer WG：TMA 描述符搬 Q/K/V tile → smem pipeline（kStages=2）",
        "consumer WG：WGMMA QK → softmax（exp2 + 延迟 row_sum 归约）→ WGMMA PV，三步交错",
        "Split 时：各 split 写 O_partial/LSE_partial → FlashAttnFwdCombine kernel 合并",
        "输出：O（+LSE）；persistent scheduler 让 CTA 循环领下一个 tile 直到任务耗尽",
    ],
    [
        P_("<b>为什么 TMA 比 cp.async 好？</b>cp.async 每线程发一条 16B 拷贝指令，占发射槽和寄存器；TMA 一个线程发起整块多维 tile 的 DMA，硬件算地址、越界填充，producer 只需 24 个寄存器。省下的发射带宽和寄存器全给计算。"),
        P_("<b>为什么 persistent scheduler？</b>普通 grid 一个 CTA 一个 tile，launch 开销 + 尾部波浪费；persistent 让固定数量 CTA（≈SM 数）循环领任务，varlen 场景还能避免大量「领到空任务立即退出」的 CTA。注释原话：<i>\"if Varlen ... using PersistentScheduler is better since we'll avoid launching a bunch of thread blocks that immediately exit.\"</i>"),
        P_("<b>为什么 FA3 softmax 不做跨线程 row_sum 归约？</b>注释原话：<i>\"We don't do the reduce across threads here since we don't need to use the row_sum. We do that reduce at the end when we need to normalize the softmax.\"</i>——中间迭代只需要行 max（决定 rescale），行 sum 攒到最后一次归约，省每 iter 一次 shuffle。"),
        note("infer", "「米其林后厨」类比是教学推断。寄存器数字、TMA 条件、启发式阈值全部源码明确。"),
    ],
    [
        pit("「FA3 一定比 FA2 快」",
            "FA3 只在 SM90 且特性组合被支持时可用；head_dim 不在白名单、自定义 mask、fp16 QK reduction 等场景 auto 落回 fa2。且小 seqlen/特殊布局下 FA2 风格 kernel 未必输。",
            R("fi:determine_attention_backend")),
        pit("「PackGQA 总是开着」",
            "FA3 里是启发式：MHA（h==h_k）直接关；打包收益不足 10% 也关。FlashInfer FA2 风格 prefill 则始终按 group_size 打包（group=1 时退化）。",
            L("fa", "hopper/flash_api.cpp", 434, "params.h == params.h_k")),
        pit("「num_splits=0 是不 split」",
            "FA3 kvcache 接口 0 = 启发式自动；1 才是强制不 split。flash_attn_func（纯 prefill）默认 1，flash_attn_with_kvcache 默认 0——两个接口默认值不同。",
            P("flash_attn_func", "num_splits")),
        pit("「TMA 什么都能搬」",
            "PackGQA 的 Q 行在显存里不连续（跨 head 跳跃），TMA 描述符表达不了，退回 cp.async；非 TMA 分页 KV 同理。Use_TMA_Q/Use_TMA_KV 两个 constexpr 就是这两个例外。",
            L("fa", "hopper/mainloop_fwd_sm90_tma_gmma_ws.hpp", 56, "Use_TMA_Q = !PackGQA")),
    ],
)

# ============================================================
# 模块 7 · 资源控制：占用率、split 调度与 QoS
# ============================================================
m7 = module(
    "m7", "SCHEDULING", "资源控制：把 SM 填满的艺术——占用率估计、二分搜索与固定 grid",
    "算子库没有 QoS 队列，它的「资源控制」是<b>每次 launch 把 GPU 恰好填满</b>：占用率 API 算出能驻留多少 CTA，二分搜索决定 KV 切几段，CUDA Graph 模式用 padded grid + valid mask 固定形状，sm_margin/num_colocated_ctas 给共置 kernel 让位。这一节全是 host 侧 scheduler.cuh 的决策逻辑。",
    "像<b>机场安检排班</b>：先数清开了几条通道（max_grid_size = 每 SM 驻留 CTA × SM 数）；旅客太多（batch×heads ≥ 通道数）就不必拆分行李（不 split）；旅客少而行李多（长 KV）就把每件行李分段过机（split-KV），但每段不能小于 128 件（最小段长）；航班时刻表固定（CUDA Graph）时，哪怕旅客少也按满员开通道，空通道挂「暂停服务」牌（block_valid_mask）。",
    "DecodeWorkEstimation / PrefillPlanImpl 用 cudaOccupancyMaxActiveBlocksPerMultiprocessor 估计每 SM 可驻留 CTA 数，乘 SM 数得 max_grid_size；PartitionPagedKVCacheBinarySearchMinNumPagePerBatch / PrefillBinarySearchKVChunkSize 在 grid 容量约束下二分搜索最大可行段长（下限 128 token）；DecodePlanInfo.padded_batch_size 在 graph 模式固定为 max_grid_size/gdy；prefill 侧 num_colocated_ctas 参数从 available_ctas 里扣除共置占用（POD attention 场景）。",
    [
        P_("<b>split 决策的第一道闸</b>：batch_size × gdy（kv_heads 或 group 相关维度）≥ max_grid_size → split_kv=false。GPU 已经填满，再切只增加 merge 开销。这是 DecodeWorkEstimation 里一个 if 的事，却是最重要的性能决策。"),
        note("comment", "CUDA Graph 与 split 的关系有注释原话：<i>\"do not use partition-kv kernel for short sequence, when not using CUDAGraph\"</i> / <i>\"when using CUDAGraph, we always use partition-kv kernel\"</i>——graph 要固定 grid，split 路径的 grid 由 max_grid_size 决定而非批次，天然固定。"),
        P_("<b>prefill 的占用率假设</b>：PrefillPlanImpl 写死 num_blocks_per_sm = 2（每 SM 驻留 2 个 CTA 的预算），available_ctas = 2×num_sm − num_colocated_ctas。kernel 侧 PagedDispatched 再按共享内存实际算 num_ctas_per_sm（≥2 份最小 smem 才给 2）。"),
        P_("<b>最小段长下限</b>：batch decode 每段 ≥ max(128/page_size, 1) 页；single decode 每段 ≥ 256 token；prefill 每段 ≥ max(128/page_size,1) 页。下限防「切太碎」：每段固定开销（Q 加载、状态初始化、merge 读写）摊不薄。"),
        note("src", "FA3 的对应逻辑在 num_splits_heuristic：0.8×SM 阈值、L2=50MB 假设、num_n_blocks≤4 不 split、85% 最优波效率取最小 split。两家思路一致：先判断「要不要 split」，再求「split 几段」，都偏向少切。"),
        P_("<b>共置让位</b>：FlashInfer plan 接口有 num_colocated_ctas（注释：for POD attention, limit prefill）；FA3 有 sm_margin（params.num_sm = SM 总数 − sm_margin）。prefill/decode 分离部署（PD 分离）时两类 kernel 共卡，靠这两个旋钮划地盘。"),
    ],
    [
        f(R("fi:DecodeWorkEstimation"), "decode 占用率估计 + split 闸门"),
        f(R("fi:PartitionBinarySearch"), "decode KV 段长二分"),
        f(R("fi:PrefillBinarySearchKVChunkSize"), "prefill KV 段长二分"),
        f(R("fi:PrefillSplitQOKVIndptr"), "prefill (batch, chunk) 展开"),
        f(R("fi:DecodePlanInfo"), "decode 计划（padded_batch_size/各 offset）"),
        f(R("fi:PrefillPlanInfo"), "prefill 计划（cta_tile_q/各 offset）"),
        f(R("fi:PrefillPlanImpl"), "prefill plan 主体（num_blocks_per_sm=2）"),
        f(R("fa:num_splits_heuristic"), "FA3 split 启发式"),
        f(R("fa:get_num_splits"), "FA3 split 决策入口"),
    ],
    [
        p("disable_split_kv", "False", "强制不 split；批次极大或调试用", P(DEC + "._plan_impl", "disable_split_kv")),
        p("fixed_split_size", "None", "固定段长跳过二分；确定性分段（graph/复现实验）", P(DEC + "._plan_impl", "fixed_split_size")),
        p("use_cuda_graph", "False", "固定 padded grid + valid mask；plan 产物可录图", P(DEC + ".__init__", "use_cuda_graph")),
        p("sm_margin (FA3)", "0", "给共置 kernel 留 SM；影响 split/persistent 判断", P("flash_attn_with_kvcache", "sm_margin")),
        p("num_colocated_ctas (FI plan)", "0", "从 prefill 可用 CTA 里扣除共置占用（POD 场景）", L("fi", "include/flashinfer/attention/scheduler.cuh", 791, "num_colocated_ctas")),
    ],
    [
        "输入：批次形状（indptr/长度）+ 设备属性（SM 数/占用率）",
        "估计：cudaOccupancyMaxActiveBlocksPerMultiprocessor → max_grid_size",
        "闸门：batch×gdy ≥ max_grid → 不 split；否则二分搜索段长（下限 128/256 token）",
        "展开：DecodeSplitKVIndptr / PrefillSplitQOKVIndptr → request_indices/kv_tile_indices/o_indptr",
        "graph：padded_batch_size 固定 + block_valid_mask；非 graph：new_batch_size 紧凑",
        "输出：PlanInfo（各 buffer offset）+ 调度表 H2D → run 按表发射",
    ],
    [
        P_("<b>为什么用二分搜索而不是解析公式？</b>段长约束是「sum(ceil(len_i/chunk)) ≤ 容量」，对 chunk 单调但带取整，解析解难写；二分 20 次以内收敛，CPU 上微秒级。简单、正确、够快。"),
        P_("<b>为什么 graph 模式强制 split？</b>不 split 的 grid = f(batch_size)，批次一变 graph 作废。split 路径 grid = max_grid_size（设备常数），批次变化只改 valid mask 内容（地址不变）——用恒定的空转换取可录图。"),
        P_("<b>为什么 prefill 假设 2 CTA/SM？</b>prefill kernel 寄存器/smem 重，1 CTA/SM 时延迟藏不住；2 是保守预算。kernel 侧再按实际 smem 校验（num_ctas_per_sm），超了就缩 NUM_MMA_KV。host 预算与 device 校验双保险。"),
        note("infer", "「安检排班」类比是教学推断；阈值、公式、注释原话全部源码明确。"),
    ],
    [
        pit("「split-KV 是 decode 专属」",
            "prefill 也有 split-KV（PrefillBinarySearchKVChunkSize + PrefillSplitQOKVIndptr）：batch 小、序列长时同样填不满 SM。FA3 的 num_splits 对 prefill/decode 都生效。",
            R("fi:PrefillBinarySearchKVChunkSize")),
        pit("「CUDA Graph 只是录 kernel launch」",
            "对变长批次，光录 launch 不够：grid 形状、调度表地址、中间 buffer 地址都要固定。padded_batch_size + block_valid_mask + 预分配 workspace 三件套缺一不可。",
            L("fi", "include/flashinfer/attention/scheduler.cuh", 455, "padded_batch_size =")),
        pit("「占用率越高越好」",
            "占用率是手段不是目的：decode 要的是 HBM 带宽饱和，prefill 要的是 Tensor Core 忙碌。2 CTA/SM 的 prefill 预算刻意不满占用，换大 tile 的寄存器空间。",
            L("fi", "include/flashinfer/attention/scheduler.cuh", 808, "num_blocks_per_sm = 2")),
        pit("「sm_margin 越大越安全」",
            "它直接从可用 SM 里扣：sm_margin=20 在 132 SM 的 H100 上砍掉 15% 算力。只在真有共置 kernel 时设，且按对方实际占用设。",
            L("fa", "hopper/flash_api.cpp", 163, "multiProcessorCount - sm_margin")),
    ],
)

# ============================================================
# 模块 8 · 命令行与运维入口
# ============================================================
m8 = module(
    "m8", "OPS", "命令行与运维：python -m flashinfer 的 14 个子命令",
    "库没有服务端口，运维入口是 <code>python -m flashinfer</code> CLI：环境收集（collect-env）、缓存管理（clear-cache/clear-cubin）、cubin 下载（download-cubin/list-cubins）、JIT 模块状态（module-status/list-modules）、编译数据库导出（export-compile-commands）。加上 benchmarks/ 与 tests/ 目录，构成「不读源码也能排查问题」的工具面。",
    "像<b>相机包的保养工具</b>：collect-env 是「导出相机配置单」（报 issue 用）；clear-cache 是「清存储卡」（缓存坏了重来）；download-cubin 是「预装镜头固件」（离线环境先把二进制下好）；module-status 是「检查每颗镜头的装配状态」（哪些 JIT 模块已缓存/缺失）。",
    "flashinfer/__main__.py 用 click 注册子命令：collect-env（环境信息）、show-config（配置）、list-cubins/download-cubin/install-cubin-wheel（cubin 管理）、clear-cache/clear-cubin（缓存清理）、install-jit-cache-wheel/download-kernels（预编译产物）、module-status/list-modules（JIT 状态）、export-compile-commands（compile_commands.json 供 clangd）、generate-tactics-blocklist（autotuner）。benchmarks/bench_batch_decode.py 等脚本做性能回归；tests/attention/ 下 pytest 做数值正确性（含 CUDA Graph 专项）。",
    [
        P_("<b>缓存三问</b>：module-status 看哪些模块已编译；list-modules 列全部可用模块；clear-cache 清 JIT 产物。冷启动慢、升级后行为异常、磁盘爆了——先查这三条。"),
        note("src", "cubin 与 JIT 是两条产物线：cubin 是预编译的 SASS 二进制（download-cubin 从远端拉，FLASHINFER_CUBIN_DIR 存），JIT .so 是本地 nvcc 编的。FLASHINFER_NO_DOWNLOAD 可禁网，FLASHINFER_DISABLE_JIT 可禁编——两个都设就是纯离线模式，缺产物直接报错。"),
        P_("<b>export-compile-commands</b>：导出 compile_commands.json，clangd/IDE 能跳转 JIT 模板源码。读 include/flashinfer/ 的 .cuh 时没有它基本靠 grep。"),
        P_("<b>测试即文档</b>：tests/attention/test_batch_decode_kernels.py 的 test_cuda_graph_batch_decode_with_paged_kv_cache 是 CUDA Graph 用法的可运行样例（buffer 预分配 + plan 一次 + capture run）；benchmarks/bench_batch_decode.py 是性能对照基线。"),
        note("src", "环境变量运维面：FLASHINFER_LOGGING_LEVEL/FLASHINFER_JIT_VERBOSE 调日志；FLASHINFER_JIT_DEBUG/FLASHINFER_JIT_LINEINFO 给 JIT 产物加调试信息/行号（配合 cuda-gdb/compute-sanitizer）；FLASHINFER_CUDA_ARCH_LIST 控制编译目标架构。"),
    ],
    [
        f(L("fi", "flashinfer/__main__.py", 576, "collect-env"), "环境收集（报 issue 标配）"),
        f(L("fi", "flashinfer/__main__.py", 779, "clear-cache"), "清 JIT 缓存"),
        f(L("fi", "flashinfer/__main__.py", 695, "download-cubin"), "预下载 cubin"),
        f(L("fi", "flashinfer/__main__.py", 877, "module-status"), "JIT 模块状态"),
        f(L("fi", "flashinfer/__main__.py", 992, "export-compile-commands"), "导出编译数据库"),
        f(R("fi:test_cuda_graph_decode"), "CUDA Graph 正确性测试（可运行样例）"),
        f(R("fi:test_batch_decode"), "batch decode 数值测试"),
        f(R("fi:bench_batch_decode"), "decode 性能基准"),
    ],
    [
        p("FLASHINFER_JIT_VERBOSE", "未设", "打印 JIT 编译过程；排查编译失败第一开关", EV("FLASHINFER_JIT_VERBOSE")),
        p("FLASHINFER_JIT_LINEINFO", "未设", "nvcc -lineinfo：profiler/调试器能对上源码行", EV("FLASHINFER_JIT_LINEINFO")),
        p("FLASHINFER_NO_DOWNLOAD", "未设", "禁 cubin 下载；离线/内网环境", EV("FLASHINFER_NO_DOWNLOAD")),
        p("FLASHINFER_CUDA_ARCH_LIST", "按设备", "指定编译架构（如 9.0a）；交叉编译/多架构 wheel 用", EV("FLASHINFER_CUDA_ARCH_LIST")),
        p("FLASHINFER_LOGGING_LEVEL", "默认级别", "库日志级别", EV("FLASHINFER_LOGGING_LEVEL")),
    ],
    [
        "问题：首次调用卡几分钟 → module-status 看是否在 JIT → FLASHINFER_JIT_VERBOSE 看 nvcc 输出",
        "问题：升级后结果异常 → clear-cache 清旧版本产物 → 重跑",
        "问题：离线部署 → download-kernels/install-jit-cache-wheel 预装 → FLASHINFER_NO_DOWNLOAD=1 + FLASHINFER_DISABLE_JIT=1",
        "问题：数值不对 → pytest tests/attention/test_batch_decode_kernels.py -k 你的形状 → 对照 benchmarks 复现",
        "问题：读源码 IDE 不跳转 → export-compile-commands → clangd",
    ],
    [
        P_("<b>为什么 cubin 和 JIT 两条线？</b>JIT 灵活但依赖 nvcc 与分钟级编译；cubin 预编译秒级可用但只覆盖常见组合。生产用 cubin/wheel 打底，长尾组合 JIT 兜底——冷启动与覆盖率的折中。"),
        P_("<b>为什么 CLI 做缓存管理而不是自动清理？</b>缓存可再生但重建昂贵（分钟级编译/下载）。自动清理可能误删热缓存；显式 clear-cache 把决定权交给运维。"),
        note("infer", "「相机保养工具」类比是教学推断；子命令与变量名全部脚本扫描自源码。"),
    ],
    [
        pit("「pip install flashinfer 后就没有编译了」",
            "默认 wheel 只带部分 AOT/cubin；你的 dtype/head_dim/特性组合不在其中时仍会 JIT。想完全免编译要装 jit-cache wheel 或设 FLASHINFER_DISABLE_JIT 提前暴露缺失。",
            R("fi:JitSpec.build_and_load")),
        pit("「clear-cache 会删 KV cache」",
            "清的是磁盘 JIT 产物（~/.cache/flashinfer），与 GPU 显存里的 KV cache 毫无关系。",
            L("fi", "flashinfer/__main__.py", 779, "clear-cache")),
        pit("「测试要 GPU 才能读」",
            "测试代码本身是最好的 API 用法文档：buffer 怎么分配、plan/run 怎么配、graph 怎么 capture，读 test_cuda_graph_* 比读 docstring 更完整。",
            R("fi:test_cuda_graph_decode")),
    ],
)

# ============================================================
# 模块 9 · 构建、测试与调试
# ============================================================
m9 = module(
    "m9", "BUILD", "构建体系：Jinja 模板 → DISPATCH 宏 → nvcc flags 的完整链路",
    "读懂这个库的构建体系，才能解释「为什么第一次调用慢」「为什么换个 head_dim 就重新编译」「宏到底展开成什么」。链路：Python 参数 → URI → Jinja 渲染 .cu（模板实例化）→ gen_jit_spec（nvcc flags）→ ninja 编译 → tvm_ffi 加载。DISPATCH 宏则在 C++ 内部做第二层「运行时 → 编译期」分发。",
    "像<b>3D 打印工厂</b>：订单参数（dtype/head_dim/特性）是图纸变量；Jinja 模板是参数化模型（渲染出具体 .cu）；nvcc 是打印机（按 sm_90a 等架构出件）；URI 缓存是成品仓库（同图纸直接取件）。DISPATCH 宏是车间里的<b>多格工具柜</b>：工件（运行时值）来了，按尺寸放进对应格子（constexpr 分支），每格配好专用夹具（编译期优化）。",
    "JIT 链路：gen_customize_batch_decode_module 读 csrc/*.jinja（batch_decode_customize_config.jinja + batch_decode_kernel_inst.jinja）渲染参数结构与实例化 → gen_jit_spec(name, sources, extra_cuda_cflags) → JitSpec.build_and_load（try_load 缓存 → ninja → tvm_ffi.load_module）。nvcc flags：sm90a_nvcc_flags = -gencode=arch=compute_90a,code=sm_90a + -DCUTE_SM90_EXTENDED_MMA_SHAPES_ENABLED + FP8/FP4 宏。DISPATCH 宏：DISPATCH_GQA_GROUP_SIZE 展开为 1/2/3/4/6/8/16 的 if-else 链（每分支 constexpr GROUP_SIZE）；DISPATCH_NUM_MMA_KV 展开为 8/4/2/1；DISPATCH_COMPUTE_CAP_DECODE_NUM_STAGES_SMEM 按 compute_cap≥8 展开为 2 否则 1。",
    [
        P_("<b>两层特化</b>：Jinja 层决定「编译哪些实例」（dtype/head_dim/pos_encoding 进 URI）；DISPATCH 层决定「运行时选哪个已编译实例」（group_size/num_mma_kv/compute_cap）。前者控制 .so 数量，后者控制 .so 内分支。"),
        note("src", "DISPATCH_GQA_GROUP_SIZE 实际展开（utils.cuh:142）：if (group_size==1) { constexpr size_t GROUP_SIZE=1; __VA_ARGS__ } else if (group_size==2) {...} … 支持 1/2/3/4/6/8/16，其它值走 FLASHINFER_ERROR。__VA_ARGS__ 就是调用点包裹的 kernel launch 代码——每个分支各编译一份。"),
        note("src", "FLASHINFER_CUDA_CALL 宏有条件编译：非 NDEBUG 时打印 CUDA 错误详情（文件/行/函数名）再 return e；NDEBUG 时静默 return e。调试 build 与 release build 的错误行为不同——「为什么没报错信息」先看是不是 NDEBUG。"),
        P_("<b>sm90a 的 'a' 后缀</b>：architecture-specific 特性（WGMMA/TMA 扩展 shape）只在 compute_90a 可用，sm_90 通用码不含。-DCUTE_SM90_EXTENDED_MMA_SHAPES_ENABLED 打开 CUTLASS 的扩展 MMA shape。这解释了「为什么 FA3 要 90a 而不是 90」。"),
        P_("<b>测试与基准</b>：tests/attention/ 按 kernel 分文件（test_batch_decode_kernels.py / test_batch_prefill_kernels.py），pytest 参数化覆盖 dtype×head_dim×page_size×GQA；benchmarks/ 有对应的 bench_batch_decode.py 等。数值对照用 torch 参考实现，容差按 dtype 定。"),
        note("src", "条件编译实例：mma.cuh 的 ldmatrix 封装在 FLASHINFER_LDMATRIX_M8N8X4_ENABLED 未定义时编译为 FLASHINFER_RUNTIME_ASSERT(\"Unsupported CUDA architecture...\")——老架构不是静默降级而是运行时报错。cp_async 同理（FLASHINFER_CP_ASYNC_ENABLED）。"),
    ],
    [
        f(R("fi:gen_customize_batch_decode_module"), "Jinja 渲染 decode 模块"),
        f(L("fi", "flashinfer/jit/attention/modules.py", 2042, "batch_decode_customize_config.jinja"), "模板文件读取点"),
        f(R("fi:gen_jit_spec"), "JitSpec 组装"),
        f(R("fi:JitSpec.build_and_load"), "缓存/编译/加载"),
        f(R("fi:common_nvcc_flags"), "FP8/FP4 编译宏"),
        f(R("fi:sm90a_nvcc_flags"), "sm_90a + 扩展 MMA shape"),
        f(R("fi:FLASHINFER_JIT_DIR"), "产物目录"),
        f(R("fi:test_batch_prefill"), "prefill 数值测试"),
        f(R("fi:bench_batch_decode"), "decode 基准"),
    ],
    [
        p("FLASHINFER_DISABLE_JIT", "未设", "禁 JIT：缓存 miss 抛 MissingJITCacheError", EV("FLASHINFER_DISABLE_JIT")),
        p("FLASHINFER_JIT_DEBUG", "未设", "JIT 产物带调试信息（-G），cuda-gdb 可用；编译更慢", EV("FLASHINFER_JIT_DEBUG")),
        p("FLASHINFER_JIT_LINEINFO", "未设", "-lineinfo：nsight/compute-sanitizer 对行号", EV("FLASHINFER_JIT_LINEINFO")),
        p("FLASHINFER_NVCC", "$cuda_home/bin/nvcc", "指定 nvcc 路径；多 CUDA 版本共存时关键", EV("FLASHINFER_NVCC")),
        p("FLASHINFER_CUDA_ARCH_LIST", "按设备", "目标架构列表；决定 -gencode", EV("FLASHINFER_CUDA_ARCH_LIST")),
    ],
    [
        "输入：Python 调用参数（dtype/head_dim/特性开关）",
        "URI：get_batch_decode_uri 拼缓存键 → 查 cached_ops",
        "miss：Jinja 渲染 config + kernel_inst .cu → generated/<uri>/",
        "编译：gen_jit_spec 附 nvcc flags → ninja 并行编译 → .so",
        "加载：tvm_ffi.load_module → 导出符号表 → Python 调用",
        "运行时：DISPATCH 宏在 .so 内选 constexpr 分支 → launch",
    ],
    [
        P_("<b>为什么 Jinja 而不是纯 C++ 模板？</b>纯模板要把所有实例编进一个 .so（组合爆炸）；Jinja 按 URI 只渲染需要的实例，.so 小而专。代价是首次编译延迟——用缓存和预编译 wheel 摊平。"),
        P_("<b>为什么 DISPATCH 用宏而不是 switch+函数指针？</b>constexpr 分支里循环边界/数组维度全编译期已知，nvcc 能完全展开循环、分配寄存器；函数指针会阻止内联与展开。宏丑但快——kernel 库的典型取舍。"),
        note("infer", "「3D 打印工厂」类比是教学推断；模板文件名、flags、宏展开内容全部脚本抓取。"),
    ],
    [
        pit("「宏只是代码简写」",
            "DISPATCH 宏是性能机制：每个分支的 constexpr 让 nvcc 生成完全不同的机器码（展开循环/寄存器分配）。12 节有四个宏的真实展开体（脚本抓取）。",
            MACRO("DISPATCH_GQA_GROUP_SIZE")["loc"]),
        pit("「sm_90 和 sm_90a 一样」",
            "90a 含 architecture-specific 指令（WGMMA 扩展 shape 等），编出的码不向后兼容其它 90 设备。FA3 必须 90a；FlashInfer 的 is_sm90a_supported 检查的就是这个。",
            R("fi:sm90a_nvcc_flags")),
        pit("「JIT 编译失败是库的 bug」",
            "先看 FLASHINFER_NVCC 指向的 CUDA 版本（nvcc 太老不支持 sm_90a/FP8）、FLASHINFER_JIT_VERBOSE 的完整输出、磁盘空间（generated/ 可膨胀）。多数「bug」是工具链问题。",
            EV("FLASHINFER_NVCC")),
        pit("「NDEBUG 只影响 assert」",
            "FLASHINFER_CUDA_CALL 在 NDEBUG 下不打印错误详情。release 包里 CUDA 错误静默返回，上层看到的可能是莫名其妙的数值错误——调试时换 debug build 或自己 cudaGetLastError。",
            MACRO("FLASHINFER_CUDA_CALL")["loc"]),
    ],
)

MODULES = [m1, m2, m3, m4, m5, m6, m7, m8, m9]

# ============================================================
# 参数手册：策展 + 筛选标准
# ============================================================
CRITERIA = [
    dict(k="影响大（I=3）", x="改错直接结果错误 / 性能腰斩 / launch 失败：精度、workspace、split 策略、backend、Tensor Core 路径"),
    dict(k="常调（F=3）", x="部署调优高频旋钮：use_tensor_cores、backend、num_splits、pack_gqa、use_cuda_graph、page_size、kv_layout"),
    dict(k="易误解（T）", x="语义和直觉/旧博客不一致：默认值两个接口不同、0 不是关、开关有隐藏前提、参数会触发重新编译"),
]

def cp(n, d, x, c, I, F, T, loc):
    return dict(n=n, d=d, x=x, c=c, I=I, F=F, T=T, loc=loc)

PARAMS = [
    cp("use_tensor_cores", "False", "decode 默认 CUDA core 路径。True 时<b>改走 prefill kernel</b>（不是 decode kernel 的 TC 版）：GQA group≥4 时打包行数够喂 mma，收益大；MHA（group=1）开了反而慢。", "FI decode", 3, 3, True, P(DEC + ".__init__", "use_tensor_cores")),
    cp("backend", "'auto'", "auto：SM90a + 特性支持 + head_dim 白名单 → fa3，否则 fa2。显式 'fa2'/'fa3'/'trtllm-gen'/'cudnn' 可绕过。fa3 不支持自定义 mask 与 fp16 QK reduction。", "FI decode", 3, 3, True, P(DEC + ".__init__", "backend")),
    cp("float_workspace_buffer", "必填", "split-KV 中间结果显存池，文档推荐 <b>128MB</b>、16 字节对齐。太小 → split 计划退化或报错；多 wrapper 可共享同一块。", "FI decode/prefill", 3, 2, True, P(DEC + ".__init__", "float_workspace_buffer")),
    cp("use_cuda_graph", "False", "开启后 plan 生成固定 padded_batch_size + block_valid_mask，且需要预分配 indptr/indices/last_page_len buffer。不预分配就开 graph = capture 失败。", "FI decode", 3, 3, True, P(DEC + ".__init__", "use_cuda_graph")),
    cp("q_len_per_req", "1", ">1 即多 token decode（投机解码验证）：自动转 prefill kernel 且 is_causal=True；fa3 不支持 >1（NotImplementedError），只能 fa2。", "FI decode", 3, 2, True, P(DEC + "._plan_impl", "q_len_per_req")),
    cp("disable_split_kv", "False", "关 split-KV（fa2）。批次×heads 已填满 SM 时 plan 本来就不 split；手动关主要用于调试与确定性复现。", "FI decode", 2, 2, False, P(DEC + "._plan_impl", "disable_split_kv")),
    cp("fixed_split_size", "None", "固定每段 KV token 数，跳过二分搜索。CUDA Graph 下保证分段确定；设太小（<128）会被最小段长约束顶回。", "FI decode", 2, 2, True, P(DEC + "._plan_impl", "fixed_split_size")),
    cp("kv_layout", "'NHD'", "NHD=[page,token,head,dim]，HND=[page,head,token,dim]。decode 按 head 读长序列 HND 友好；append 按 token 写 NHD 友好。与宿主引擎布局必须一致，错了结果全错。", "FI decode", 3, 2, True, P(DEC + ".__init__", "kv_layout")),
    cp("page_size", "必填", "每页 token 数。影响最小 split 段长（128/page_size 页）与页表翻译粒度。vLLM block_size 对应此值。", "FI plan", 2, 3, False, P(DEC + "._plan_impl", "page_size")),
    cp("pos_encoding_mode", "'NONE'", "ROPE_LLAMA 把 RoPE 融合进 kernel（K 加载时顺手旋转），省一次 KV 读写。进 JIT URI：改模式 = 编译新 .so。", "FI plan", 2, 2, True, P(DEC + "._plan_impl", "pos_encoding_mode")),
    cp("window_left", "-1", "滑窗左界，-1=全注意力。≠-1 改变 JIT URI（use_sliding_window 进缓存键），首次调用触发编译。", "FI plan", 2, 2, True, P(DEC + "._plan_impl", "window_left")),
    cp("logits_soft_cap", "None", "Gemma 系 tanh softcap。>0 同样进 URI。注意 FA3 的 softcap 默认 0.0（关），语义一致但参数名不同。", "FI plan", 2, 1, False, P(DEC + "._plan_impl", "logits_soft_cap")),
    cp("q_data_type / kv_data_type", "'float16' / None→同q", "Q 与 KV 精度可不同（fp8 KV + bf16 Q 省一半 KV 带宽）。组合进 URI；不是所有组合都有实例化。", "FI plan", 3, 2, False, P(DEC + "._plan_impl", "q_data_type")),
    cp("non_blocking", "True", "plan 的调度表 H2D 走异步拷贝。调用方必须保证 page-locked buffer 存活到拷贝完成；改成 False 排查竞态用。", "FI plan", 2, 1, True, P(DEC + "._plan_impl", "non_blocking")),
    cp("num_splits (flash_attn_with_kvcache)", "0", "<b>0=启发式自动，1=强制不 split</b>，>1 手动。与 flash_attn_func 默认 1 不同——decode 接口默认自动，prefill 接口默认不切。", "FA3", 3, 3, True, P("flash_attn_with_kvcache", "num_splits")),
    cp("num_splits (flash_attn_func)", "1", "纯 prefill 接口默认不 split（batch×heads 通常已填满 SM）。长序列小 batch 时设 0 启用启发式。", "FA3", 2, 2, True, P("flash_attn_func", "num_splits")),
    cp("pack_gqa", "None", "None=启发式（tile 利用率收益>10% 才开）；varlen/SM8x/非TMA分页/Split 强制开。MHA 恒关。显式 True 可强制打包。", "FA3", 2, 3, True, P("flash_attn_with_kvcache", "pack_gqa")),
    cp("sm_margin", "0", "从 SM 总数扣除给共置 kernel 的数量，直接影响 split/persistent 决策。PD 分离共卡时按对方占用设，别拍脑袋。", "FA3", 2, 2, True, P("flash_attn_with_kvcache", "sm_margin")),
    cp("causal", "False", "注意 FA3 两个接口默认都是 False（非因果）！LLM 推理要显式 True。FlashInfer 侧由 q_len_per_req 推导 is_causal，不用手设。", "FA3", 3, 3, True, P("flash_attn_func", "causal")),
    cp("window_size", "(-1,-1)", "FA3 滑窗（左,右），-1=无界。对应 FlashInfer window_left/window_right。局部注意力模型（Mistral 系）必设。", "FA3", 2, 2, False, P("flash_attn_func", "window_size")),
    cp("softmax_scale", "None→1/√d", "None 时按 head_dim 自动。MQA/GQA 不影响 scale（按 head_dim 不按 head 数）。", "FA3", 2, 1, False, P("flash_attn_func", "softmax_scale")),
    cp("deterministic", "False", "True 时 split 合并用固定顺序原子加，结果可复现（略慢）。调试数值差异用。", "FA3", 2, 1, False, P("flash_attn_func", "deterministic")),
    cp("FLASHINFER_DISABLE_JIT", "未设", "设 1 禁 JIT：缓存 miss 直接抛错。离线部署防意外编译；配合预编译 wheel 用。", "FI env", 2, 2, True, EV("FLASHINFER_DISABLE_JIT")),
    cp("FLASHINFER_CACHE_DIR", "$HOME/.cache/flashinfer", "JIT/cubin 缓存根。多用户/小系统盘场景改到大盘；删目录=下次重新编译。", "FI env", 2, 2, False, EV("FLASHINFER_CACHE_DIR")),
    cp("FLASHINFER_JIT_VERBOSE", "未设", "打印 JIT 编译全过程。首次调用慢/编译失败的第一排查开关。", "FI env", 1, 3, False, EV("FLASHINFER_JIT_VERBOSE")),
    cp("FLASHINFER_CUDA_ARCH_LIST", "按设备", "指定 -gencode 目标。交叉编译/多架构 wheel 用；设错架构 = 运行时 no kernel image。", "FI env", 2, 1, True, EV("FLASHINFER_CUDA_ARCH_LIST")),
]

# ============================================================
# 术语表
# ============================================================
GLOSSARY = [
    dict(en="Prefill", cn="预填充", x="处理输入 prompt 的阶段：一次算所有 prompt token 的 attention。Q 行数多，GEMM 密集，compute-bound。决定 TTFT。"),
    dict(en="Decode", cn="解码", x="逐 token 生成阶段：每步每请求 Q 只有 1 行。瓶颈是把整个 KV cache 从 HBM 读一遍，memory-bound。决定 ITL。"),
    dict(en="KV Cache", cn="键值缓存", x="已算 token 的 Key/Value 张量缓存，避免重复计算。分页管理时由页表（indptr/indices/last_page_len）寻址。"),
    dict(en="Online Softmax", cn="在线 softmax", x="不物化整行分数矩阵，维护 (m=当前最大值, d=指数和) 两个标量，每来一个 KV tile 递归修正。FlashAttention 的数学核心。"),
    dict(en="state_t (o, m, d)", cn="注意力状态三元组", x="o=未归一化加权和，m=已见最大 logit，d=exp(logit−m) 之和。merge() 可无损合并任意两段 attention；lse=m+log2(d)。"),
    dict(en="LSE", cn="log-sum-exp", x="softmax 分母的对数。有 LSE 就能把两段部分 attention 按 max(m) 重加权合并——split-KV/级联/共享前缀复用的基础。"),
    dict(en="Split-KV / FlashDecoding", cn="KV 分段并行", x="把 KV 沿长度切成 chunk，每 chunk 一个 CTA 并行算部分 attention，再 MergeStates 合并。解决 decode 小 batch 填不满 SM 的问题。"),
    dict(en="MergeStates", cn="状态合并 kernel", x="把各 split 的 (o, lse) 按 online softmax 数学归并成最终结果。FlashInfer 有定长/变长/persistent 三个版本。"),
    dict(en="GQA", cn="分组查询注意力", x="group_size 个 Q head 共享 1 组 KV head（num_qo_heads/num_kv_heads）。KV 读取量除以 group_size，是 decode 带宽优化的模型侧前提。"),
    dict(en="PackGQA", cn="GQA 打包", x="把 group 个 Q head 打包进 Q tile 的行，KV 每页只读一遍服务整组。FA3 启发式开关；FlashInfer prefill 始终打包。"),
    dict(en="PagedAttention", cn="分页注意力", x="KV 按固定大小 page 管理，逻辑连续物理离散，页表寻址。paged_kv_t 是 FlashInfer 的页表描述符。"),
    dict(en="HND / NHD", cn="页内布局", x="HND=[page,head,token,dim]（同 head token 连续）；NHD=[page,token,head,dim]（同 token 各 head 连续）。决定 stride 与访存模式。"),
    dict(en="Tile / CTA_TILE", cn="分块", x="一次装进共享内存/寄存器的子矩阵。CTA_TILE_Q 行 Q × CTA_TILE_KV 列 KV；tile 尺寸是寄存器/smem/占用率三方权衡的结果。"),
    dict(en="CTA / Thread Block", cn="线程块", x="GPU 调度单位，一组共享 smem 的线程。FlashInfer prefill 一个 CTA = NUM_WARPS_Q×NUM_WARPS_KV 个 warp。"),
    dict(en="Warp / Warpgroup", cn="线程束/线程束组", x="warp=32 线程（SIMT 执行单位）；warpgroup=4 个连续 warp=128 线程（Hopper WGMMA 的操作单位）。"),
    dict(en="Warp Specialization", cn="warp 特化", x="FA3 把 warpgroup 分成 producer（搬数据）与 consumer（计算），寄存器按需重分配（dealloc/alloc），搬运与计算重叠。"),
    dict(en="TMA", cn="张量内存加速器", x="Tensor Memory Accelerator：Hopper 的异步 DMA 引擎，单线程发起整块多维 tile 拷贝，硬件算地址/越界填充。"),
    dict(en="WGMMA / GMMA", cn="warpgroup 矩阵乘", x="Hopper 的异步 Tensor Core 指令（wgmma.mma_async），以 warpgroup 为单位操作，比 warp 级 mma 吞吐更高。"),
    dict(en="mma.sync / ldmatrix", cn="warp 级矩阵指令", x="m16n8k16 矩阵乘加 / 8×8 矩阵 smem 装载。FA2 风格 kernel 的基本指令，PTX 内联汇编可见。"),
    dict(en="cp.async", cn="异步拷贝", x="Ampere+ 的全局→共享内存异步拷贝指令，commit_group/wait_group 组织流水。FA2 双缓冲的基础。"),
    dict(en="Swizzle", cn="地址重排", x="共享内存地址异或重排（k128B/k64B），消除 ldmatrix 访问的 bank conflict。"),
    dict(en="IntraWGOverlap", cn="组内重叠", x="FA3 的三步交错：gemm0(n) → gemm1(n+1) → softmax(n)，用 WGMMA 异步窗口藏 softmax 延迟。"),
    dict(en="Persistent Scheduler", cn="常驻调度器", x="固定数量 CTA 循环领 tile 任务，省 launch 开销与尾部波浪费；varlen 场景避免空任务 CTA。FA3 有 Single/Static/Dynamic/VarlenDynamic 四种。"),
    dict(en="Plan / Run 分离", cn="规划/执行分离", x="FlashInfer 核心 API 抽象：plan 在 CPU 算调度计划（可缓存/录图），run 只发射 kernel。decode 低 launch 开销的前提。"),
    dict(en="JIT / URI", cn="即时编译/缓存键", x="按参数组合现场编译 kernel .so；URI 是全部影响代码生成参数拼成的缓存键，命中免编译。"),
    dict(en="DISPATCH 宏", cn="编译期分发宏", x="运行时值→constexpr 模板常量的 if-else 链宏（GROUP_SIZE/NUM_MMA_KV 等），每分支独立机器码，循环全展开。"),
    dict(en="CUDA Graph", cn="CUDA 图", x="录制 kernel 序列回放省 launch 开销。要求 grid/地址固定：padded_batch_size + block_valid_mask + 预分配 buffer 三件套。"),
    dict(en="block_valid_mask", cn="块有效掩码", x="graph 模式多发射的空转 CTA 查此 mask 直接 return，用恒定空转换固定 grid 形状。"),
    dict(en="PDL", cn="程序化依赖启动", x="Programmatic Dependent Launch：griddepcontrol.wait/launch_dependents 让下一 kernel 在前一 kernel 收尾时提前启动。SM90+ 默认开。"),
    dict(en="uint_fastdiv", cn="快速除法", x="预计算魔数把整数除法变乘法+移位。page_size/group_size 的 divmod 是页表翻译/GQA 还原的热路径。"),
    dict(en="log2 域 softmax", cn="以 2 为底的 softmax", x="sm_scale 预乘 log2e，指数用 ex2.approx.ftz 单指令（硬件只有 2^x 快速指令）。lse 也是 log2 域。"),
    dict(en="Occupancy", cn="占用率", x="每 SM 实际驻留 CTA/warp 数与上限之比。decode split 决策用 cudaOccupancyMaxActiveBlocksPerMultiprocessor 估计。"),
    dict(en="TTFT / ITL", cn="首 token 延迟 / token 间延迟", x="Time To First Token 由 prefill 路径决定；Inter-Token Latency 由 decode 路径决定。两个阶段优化目标不同。"),
    dict(en="compute-bound / memory-bound", cn="算力受限 / 带宽受限", x="算术强度（FLOP/字节）高于/低于硬件平衡点。prefill 前者（喂 Tensor Core），decode 后者（喂 HBM 带宽）。"),
    dict(en="tvm_ffi", cn="FFI 加载器", x="FlashInfer JIT .so 的 C ABI 加载/调用层；TVM_FFI_DLL_EXPORT_TYPED_FUNC 导出 plan/run 符号。"),
    dict(en="cubin", cn="CUDA 二进制", x="预编译 SASS 二进制，与 JIT .so 并行的产物线；download-cubin 预拉取，离线部署用。"),
    dict(en="sm_90a", cn="Hopper 架构特定目标", x="'a'=architecture-specific：WGMMA/TMA 扩展指令只在 90a 可用，不向后兼容。FA3 必须 90a。"),
    dict(en="Speculative Decoding", cn="投机解码", x="小模型先猜 K 个 token，大模型一次前向验证。验证阶段 q_len_per_req=K>1，FlashInfer 自动转 prefill kernel。"),
    dict(en="Cascade Attention", cn="级联注意力", x="共享前缀与独有 KV 分级计算再 merge_state 合并，省重复前缀的 KV 读取。MultiLevelCascadeAttentionWrapper。"),
    dict(en="POD Attention", cn="PD 共置注意力", x="Prefill/Decode 分离部署共卡时的资源划分：num_colocated_ctas（FI）/sm_margin（FA3）给对让位。"),
]

# ============================================================
# 自检清单
# ============================================================
def ck(i, c, loc, n): return dict(i=i, c=c, loc=loc, n=n)

CHECKLIST = [
    ck("FlashInfer 是算子库，无自有进程模型", "源码支撑", R("fi:BatchDecodeWrapper"), "Wrapper 寄生宿主进程；分层=Python/JIT/kernel"),
    ck("plan/run 分离，plan 物化调度表后 H2D", "源码支撑", L("fi", "include/flashinfer/attention/scheduler.cuh", 516, "cudaMemcpyAsync"), "DecodePlanImpl 末尾异步拷贝"),
    ck("decode split 闸门：batch×gdy ≥ max_grid 不 split", "源码支撑", L("fi", "include/flashinfer/attention/scheduler.cuh", 188, "batch_size * gdy >= max_grid_size"), "DecodeWorkEstimation"),
    ck("decode 最小段长 128 token（换算页）", "源码支撑", L("fi", "include/flashinfer/attention/scheduler.cuh", 205, "128 / (unsigned int)page_size"), "二分搜索下限参数"),
    ck("single decode 最小段长 256 token", "源码支撑", L("fi", "include/flashinfer/attention/decode.cuh", 734, "max(ceil_div(seq_len, max_num_kv_chunks), 256)"), "SingleDecodeDispatched"),
    ck("CUDA Graph 模式强制 split + padded grid + valid mask", "注释说明", L("fi", "include/flashinfer/attention/scheduler.cuh", 210, "when using CUDAGraph, we always use partition-kv kernel"), "注释原话 + 455/508 行实现"),
    ck("kernel 侧空转 CTA 查 mask 返回", "源码支撑", L("fi", "include/flashinfer/attention/decode.cuh", 436, "block_valid_mask[bx]) return"), "BatchDecodeDevice"),
    ck("use_tensor_cores=True 转 prefill kernel", "源码支撑", L("fi", "flashinfer/decode.py", 2157, "get_batch_prefill_module("), "decode.py 两处调用点 2157/3113"),
    ck("q_len_per_req>1 → is_causal=True", "源码支撑", L("fi", "flashinfer/decode.py", 2719, "is_causal = q_len_per_req > 1"), "fa3 不支持 >1（2152 NotImplementedError）"),
    ck("prefill CTA_TILE_KV = NUM_MMA_KV×NUM_WARPS_KV×16", "源码支撑", R("fi:KernelTraits.CTA_TILE_KV"), "KernelTraits 编译期常量"),
    ck("NUM_THREADS = NUM_WARPS_Q×NUM_WARPS_KV×32", "源码支撑", R("fi:KernelTraits.NUM_THREADS"), "同上"),
    ck("kMaxSmemPerBlockOptin = SM80+ 101376 / 65536", "源码支撑", CONST("kMaxSmemPerBlockOptin")["loc"], "条件编译 __CUDA_ARCH__>=800"),
    ck("prefill 双缓冲 wait_group<1>；共享 K/V 时 wait_group<0>", "注释说明", L("fi", "include/flashinfer/attention/prefill.cuh", 2886, "wait_group<1>"), "注释原话：Shared K/V serializes loads"),
    ck("state_t：m=-inf、d=1 初始化；lse=m+log2(d)", "源码支撑", L("fi", "include/flashinfer/attention/state.cuh", 39, "m = -math::inf"), "init/get_lse 逐行核对"),
    ck("掩码用 IEEE -inf 而非 -5e4 哨兵", "注释说明", L("fi", "include/flashinfer/math.cuh", 41, "-5e4"), "注释原话说明旧值误伤合法 logit"),
    ck("softmax 全程 exp2（ex2.approx.ftz），scale 预乘 log2e", "源码支撑", L("fi", "include/flashinfer/attention/variants.cuh", 54, "sm_scale_log2 = params.sm_scale * math::log2e"), "ptx_exp2 内联汇编"),
    ck("GQA 打包：packed_qo_len = qo_len×group_size", "源码支撑", L("fi", "include/flashinfer/attention/prefill.cuh", 3124, "packed_qo_len = qo_len * group_size"), "divmod 还原 (q_idx, head_idx)"),
    ck("页表翻译：divmod → indices → stride 偏移", "源码支撑", R("fi:paged_kv_t.get_elem_offset"), "protective_get_kv_offset 越界返回 0"),
    ck("decode 线程数启发式：group8→512（fp8→256），否则 128", "源码支撑", R("fi:get_heuristic_num_threads"), "decode.cuh:640"),
    ck("FA3 producer/consumer 寄存器重分配 24/240 等", "源码支撑", R("fa:LoadRegisterRequirement"), "warpgroup_reg_dealloc/alloc 309/361"),
    ck("Use_TMA_Q=!PackGQA；Use_TMA_KV=!PagedKVNonTMA", "源码支撑", L("fa", "hopper/mainloop_fwd_sm90_tma_gmma_ws.hpp", 56, "Use_TMA_Q = !PackGQA"), "PackGQAManager 注释：TMA doesn't work there"),
    ck("FA3 三步交错 gemm0(n)/gemm1(n+1)/softmax(n)", "注释说明", L("fa", "hopper/mainloop_fwd_sm90_tma_gmma_ws.hpp", 1199, "Each step does gemm0"), "注释原话"),
    ck("FA3 softmax 中间不做跨线程 row_sum 归约", "注释说明", L("fa", "hopper/softmax.h", 132, "don't need to use the row_sum"), "注释原话：最后归一化时才归约"),
    ck("FA3 split：0.8×SM 阈值 / L2=50MB / n_blocks≤4 / 85% 波效率", "源码支撑", R("fa:num_splits_heuristic"), "四个阈值逐行核对"),
    ck("PackGQA 启发式：打包收益>10% 才开；varlen 强制开", "源码支撑", R("fa:should_pack_gqa"), "0.9 系数 + varlen 分支"),
    ck("FA3 kStages=2（Arch≥90 固定）", "源码支撑", L("fa", "hopper/flash_fwd_launch_template.h", 47, "kStages = Arch >= 90 ? 2"), "smem pipeline 级数"),
    ck("FA3 persistent scheduler 条件与 varlen 动机", "注释说明", L("fa", "hopper/flash_fwd_launch_template.h", 75, "UsePersistentScheduler"), "注释：avoid thread blocks that immediately exit"),
    ck("num_splits 默认：kvcache 0（启发式）/ func 1（不切）", "源码支撑", P("flash_attn_with_kvcache", "num_splits"), "AST 解析签名默认值"),
    ck("causal 默认 False（FA3 两接口）", "源码支撑", P("flash_attn_func", "causal"), "LLM 推理需显式 True"),
    ck("fa3 head_dim 白名单 {64,128,256}+(192,128)", "源码支撑", R("fi:is_fa3_prefill_head_dim_supported"), "determine_attention_backend 引用"),
    ck("JIT 缓存目录 cached_ops/generated；URI 缓存键", "源码支撑", R("fi:FLASHINFER_JIT_DIR"), "get_batch_decode_uri 参数列表"),
    ck("sm90a flags：compute_90a + 扩展 MMA shape 宏", "源码支撑", R("fi:sm90a_nvcc_flags"), "jit/core.py:194"),
    ck("DISPATCH_GQA_GROUP_SIZE 展开 1/2/3/4/6/8/16 constexpr 分支", "源码支撑", MACRO("DISPATCH_GQA_GROUP_SIZE")["loc"], "宏体脚本抓取，12 节展示"),
    ck("FLASHINFER_CUDA_CALL 在 NDEBUG 下静默返回", "源码支撑", MACRO("FLASHINFER_CUDA_CALL")["loc"], "条件编译两分支"),
    ck("PDL SM90+ 默认开（device_support_pdl major>=9）", "源码支撑", R("fi:device_support_pdl"), "griddepcontrol PTX 在 activation.cuh 等"),
    ck("prefill plan 假设 2 CTA/SM；num_colocated_ctas 让位", "源码支撑", L("fi", "include/flashinfer/attention/scheduler.cuh", 808, "num_blocks_per_sm = 2"), "注释：for POD attention"),
    ck("tile_size_fwd_sm90 12 条分支（16-bit 7 + fp8 5）", "源码支撑", R("fa:tile_size_fwd_sm90"), "脚本解析 if/return 链，12 节全表"),
    ck("FlashInfer 手写核心规模（排除 generated）", "源码支撑", "tools/scan.py count_tree", "include 406 文件/18.7 万行；csrc 排除 generated 后 4724 文件"),
    ck("「decode 换更强卡不如省 KV 读取」", "推断", R("fi:BatchDecodeDevice"), "memory-bound 判断由数据通路结构推出，无 benchmark 数字"),
    ck("「plan/run 分离是为 CUDA Graph 与低 launch 开销」", "推断", L("fi", "include/flashinfer/attention/scheduler.cuh", 210, "CUDAGraph"), "graph 关联有注释；总体动机源码未明说"),
    ck("「JIT 是为控制组合爆炸」", "推断", R("fi:get_batch_decode_uri"), "URI 参数维度可数；动机源码未明说"),
    ck("「2 CTA/SM 是延迟藏匿的保守预算」", "推断", L("fi", "include/flashinfer/attention/scheduler.cuh", 808, "num_blocks_per_sm = 2"), "数值明确；动机由占用率权衡推出"),
    ck("具体加速比/延迟数字", "未确认", "本课程无 benchmark", "不引用任何性能数字；benchmarks/ 脚本可自行跑"),
    ck("trtllm-gen / cudnn / Blackwell kernel 内部", "未确认", "flashinfer/jit/attention/modules.py 分发点", "只确认 backend 分发存在，内部实现未逐行核对"),
    ck("FA4 CuTe-DSL 路径细节", "未确认", R("fa:cute_flash_fwd"), "只确认 flash_attn/cute/ 存在与入口，未展开"),
    ck("FP8/FP4 量化 scale 布局细节", "未确认", "include/flashinfer/attention/prefill.cuh REPACK 相关", "只确认 repack/scale 分支存在，数值格式未逐行核对"),
]

# ============================================================
# 装配
# ============================================================
STRUCT_NOTES = {
    "paged_kv_t": "分页 KV 描述符：页表三件套（indptr/indices/last_page_len）+ K/V 各自的 stride 三元组。kernel 寻址的全部输入。",
    "state_t": "online softmax 状态货币：o（未归一化加权和）、m（已见最大 logit）、d（指数和）。merge 数学贯穿 CTA 内/split/级联。",
    "DecodePlanInfo": "decode plan 产物：padded_batch_size + 各调度表在 int workspace 里的 offset。run 按 offset 取表。",
    "PrefillPlanInfo": "prefill plan 产物：cta_tile_q（host 选的 Q tile）+ total_num_rows + 各 offset。",
    "SingleDecodeParams": "单请求 decode kernel 参数：q/k/v 指针 + 长度 + scale + RoPE + 输出。",
    "BatchDecodeParams": "batch decode kernel 参数：paged_kv + 调度表指针（request_indices/kv_tile_indices/block_valid_mask/kv_chunk_size_ptr）+ partition_kv 开关。",
    "SinglePrefillParams": "单请求 prefill kernel 参数：q/k/v/o + qo_len/kv_len + mask_mode + scale。",
    "BatchPrefillPagedParams": "batch prefill kernel 参数（39 字段）：qo_indptr + paged_kv + 调度表 + mask/滑窗/softcap 全家桶。",
    "Qkv_params": "FA3 参数基类：Q/K/V/O/LSE 指针 + batch/head/seqlen/head_dim + stride。",
    "Flash_fwd_params": "FA3 全量参数（82 字段）：继承 Qkv_params，加 page_table/split/pack_gqa/scheduler/softcap/window/FP8 descale 等全部特性开关。",
}

DATA = dict(
    meta=dict(
        fiRepo="~/git/flashinfer", faRepo="~/git/flash-attention",
        fiCommit=M["fiCommit"], fiDate=M["fiDate"], fiVersion=M["fiVersion"],
        faCommit=M["faCommit"], faDate=M["faDate"], fa2Version=M["fa2Version"], fa3Version=M["fa3Version"],
        fiIncludeFiles=M["fiIncludeFiles"], fiIncludeLines=M["fiIncludeLines"],
        fiCsrcFiles=M["fiCsrcFiles"], fiCsrcLines=M["fiCsrcLines"],
        fiPyFiles=M["fiPyFiles"], fiPyLines=M["fiPyLines"],
        faHopperFiles=M["faHopperFiles"], faHopperLines=M["faHopperLines"],
        faInstFiles=M["faInstFiles"], faPyFiles=M["faPyFiles"], faPyLines=M["faPyLines"],
        symbolCount=len(FACTS["symbols"]), paramCount=len(PARAMS), stepCount=len(STEPS),
        structCount=len(FACTS["structs"]), pyParamCount=len(FACTS["pyParams"]),
        envCount=len(FACTS["envVars"]), cliCount=len(FACTS["cli"]),
        tileCount=len(FACTS["tileTable"]), constCount=len(FACTS["constants"]), macroCount=len(FACTS["macros"]),
    ),
    modules=MODULES,
    steps=STEPS,
    structs=[dict(cls=s["cls"], loc=s["loc"], note=STRUCT_NOTES.get(s["cls"], ""), fields=s["fields"]) for s in FACTS["structs"]],
    params=PARAMS,
    criteria=CRITERIA,
    pyParams=FACTS["pyParams"],
    envVars=FACTS["envVars"],
    cli=FACTS["cli"],
    tileTable=FACTS["tileTable"],
    constants=FACTS["constants"],
    macros=FACTS["macros"],
    glossary=GLOSSARY,
    checklist=CHECKLIST,
)

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as fp:
    fp.write("window.FI = ")
    json.dump(DATA, fp, ensure_ascii=False, separators=(",", ":"))
    fp.write(";\n")
print(f"data.js written: {len(MODULES)} modules, {len(STEPS)} steps, "
      f"{len(PARAMS)} curated params, {len(DATA['pyParams'])} py params, "
      f"{len(DATA['structs'])} structs, {len(DATA['envVars'])} envs, {len(DATA['cli'])} cli, "
      f"{len(DATA['tileTable'])} tile rows, {len(DATA['macros'])} macros, "
      f"{len(GLOSSARY)} glossary, {len(CHECKLIST)} checklist")