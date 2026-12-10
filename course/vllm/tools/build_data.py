#!/usr/bin/env python3
"""vLLM 课程数据装配：人工讲解 + 脚本事实 → assets/data.js
所有 loc 经 refs.R()/L()/P() 校验，行号对不上构建失败。"""
import json
import os
from refs import FACTS, R, L, P, PV, EV, CONST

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

# ============================================================
# 模块 1 · 整体架构与进程/线程模型
# ============================================================
m1 = module(
    "m1", "ARCHITECTURE", "整体架构：两个进程，三条通道",
    "vllm serve 起来后不是一个大进程，而是「API server 进程 + EngineCore 进程」两个进程，中间用 ZMQ 传消息。TP/PP>1 时 EngineCore 下面再挂 GPU worker 子进程，那一层用的是共享内存，不是 ZMQ。先分清进程边界，后面所有细节都有挂靠点。",
    "把 vLLM 想成一家餐厅：<b>API server 是前台服务员</b>——接单（HTTP）、把菜单翻译成后厨术语（tokenize）、上菜时摆盘（detokenize）；<b>EngineCore 是后厨主厨</b>——决定先炒哪桌的菜（调度）、指挥灶台（GPU）；<b>GPU worker 是灶台</b>——真正开火炒菜。前台和后厨之间靠传菜口（ZMQ Unix socket）递单子；主厨和多个灶台之间靠一块共享白板（共享内存环形队列）喊话，因为喊话频率极高，递纸条太慢。",
    "vLLM V1 采用「前端（frontend）/ 引擎（EngineCore）」进程分离架构：前端负责 HTTP、tokenize、detokenize、流式输出；引擎进程跑 busy loop（schedule → execute_model → sample_tokens → update_from_output），通过 ZMQ + msgpack 交换 EngineCoreRequest / EngineCoreOutputs。TP=1 时 GPU 执行内嵌在引擎进程里（UniProcExecutor）；TP/PP>1 时用 MultiprocExecutor 起 worker 子进程，控制面走共享内存 MessageQueue，GPU 张量通信走 NCCL。",
    [
        P_("最小拓扑（单卡、DP=1）是 <b>2 个进程</b>：API server（uvicorn/FastAPI + AsyncLLM + AsyncMPClient）和 EngineCore（Scheduler + busy loop + UniProcExecutor）。引擎进程由 <code>CoreEngineProcManager</code> 用 <code>context.Process(target=EngineCoreProc.run_engine_core)</code> spawn 出来。"),
        note("src", "EngineCore 进程内部是 <b>1 主线程 + 2 IO 线程</b>：主线程跑 busy loop（调度+驱动 GPU），输入线程 process_input_sockets 收 ZMQ 请求并做预处理（含 grammar 编译），输出线程 process_output_sockets 发结果。IO 线程与 GPU 执行重叠的依据是注释原话：<i>\"These enable us to overlap ZMQ socket IO with GPU since they release the GIL\"</i>（vllm/v1/engine/core.py:1484-1486）。"),
        P_("API server 进程是<b>单线程 asyncio 事件循环</b>（uvloop）：每个 HTTP 请求一个 coroutine，外加一个全局 output_handler 后台任务从引擎收输出、按请求分发。CPU 重的 tokenize/多模态预处理丢进 renderer 的线程池，不阻塞事件循环。"),
        P_("TP/PP>1 时：executor 在引擎进程内，worker 是独立子进程（进程名 <code>VllmWorker-{rank}</code>）。executor→worker 的 scheduler_output 广播走<b>共享内存环形缓冲区</b>（ShmRingBuffer + MessageQueue），ZMQ 只在空闲时做唤醒通知。GPU 之间的激活张量走 NCCL / custom allreduce。"),
        note("comment", "控制面/数据面分离是明确设计原则，Executor.collective_rpc 的 docstring 原话：<i>\"It is recommended to use this API to only pass control messages, and set up data-plane communication to pass data.\"</i>（vllm/v1/executor/abstract.py:267-269）"),
        P_("DP（数据并行）>1 时：每个 DP rank 一个 EngineCore 进程；MoE 模型还需要一个 DPCoordinator 进程协调「wave」（所有 rank 每步 lockstep 同步，空闲 rank 跑 dummy batch）；非 MoE 模型各 rank 完全独立。"),
    ],
    [
        f(R("vllm/entrypoints/cli/serve.py:ServeSubcommand"), "vllm serve 命令入口：按 api_server_count/headless 分发四种启动形态"),
        f(R("vllm/v1/engine/utils.py:CoreEngineProcManager"), "spawn EngineCore 子进程 + weakref.finalize 清理 + 存活监控"),
        f(R("vllm/v1/engine/core.py:EngineCoreProc"), "引擎进程本体：ZMQ 握手、IO 线程、busy loop"),
        f(R("vllm/v1/engine/core.py:run_busy_loop"), "主循环：_process_input_queue → _process_engine_step"),
        f(R("vllm/v1/engine/async_llm.py:AsyncLLM"), "前端引擎门面：add_request / generate / output_handler"),
        f(R("vllm/v1/engine/core_client.py:AsyncMPClient"), "前端侧 ZMQ 客户端（asyncio 版）"),
        f(R("vllm/v1/executor/multiproc_executor.py:MultiprocExecutor"), "多进程 executor：MessageQueue 广播 + worker 管理"),
        f(R("vllm/distributed/device_communicators/shm_broadcast.py:ShmRingBuffer"), "POSIX 共享内存环形缓冲区（控制面数据通道）"),
    ],
    [
        p("VLLM_ENABLE_V1_MULTIPROCESSING", "1", "只影响 LLM 离线类；vllm serve 无条件多进程（AsyncLLM 没有 in-proc 路径）", EV("VLLM_ENABLE_V1_MULTIPROCESSING")),
        p("--tensor-parallel-size / -tp", "1", "TP 份数；>1 时引擎下挂 worker 子进程", P("ParallelConfig", "tensor_parallel_size")),
        p("--data-parallel-size / -dp", "1", "DP 份数；每 rank 一个 EngineCore 进程", P("ParallelConfig", "data_parallel_size")),
        p("--api-server-count / -asc", "None→DP size", "多 API server 共享同一组引擎（launcher 统一 spawn）", L("vllm/entrypoints/cli/serve.py", 126, "data_parallel_size")),
        p("VLLM_RPC_BASE_PATH", "tempfile.gettempdir()", "ZMQ ipc:// socket 文件放哪", EV("VLLM_RPC_BASE_PATH")),
        p("VLLM_ENGINE_READY_TIMEOUT_S", "600", "前端等引擎 READY 的超时（大模型加载慢时调大）", EV("VLLM_ENGINE_READY_TIMEOUT_S")),
    ],
    [
        "curl 发 POST /v1/chat/completions → API server 进程的 FastAPI handler（coroutine）",
        "handler → OpenAIServingChat → renderer 线程池 tokenize → AsyncLLM.add_request",
        "AsyncLLM → AsyncMPClient：msgpack 序列化 EngineCoreRequest → ZMQ DEALER → ROUTER（Unix socket）",
        "EngineCore 输入 IO 线程收包 → 预处理 → input_queue（进程内 queue.Queue）",
        "主线程 busy loop 取出请求 → schedule() → executor.execute_model()（TP=1 同进程调用；TP>1 共享内存广播给 worker）",
        "GPU 算完 → sample_tokens → update_from_output → output_queue → 输出 IO 线程 → ZMQ PUSH → PULL",
        "API server 的 output_handler 任务收包 → OutputProcessor detokenize → 每请求队列 → generate() 协程 yield → SSE 流式返回",
    ],
    [
        P_("<b>为什么拆进程？</b>Python GIL 下，tokenize/detokenize/HTTP 这些 CPU 活和调度循环挤在一个进程里会互相拖慢。拆开后引擎进程的 GIL 只服务于调度，前端进程的 GIL 只服务于 IO；两边还能各自用线程池/asyncio 榨干多核。"),
        note("comment", "IO 线程放引擎进程里而不是主线程直接收 ZMQ，注释解释了动机：ZMQ IO 释放 GIL，可以和 GPU forward 重叠，序列化/反序列化也能和 forward 重叠（core.py:1484-1488）。"),
        P_("<b>为什么 executor→worker 不用 ZMQ？</b>scheduler_output 每个 step 都要广播给所有 worker，频率极高（decode 一步几十毫秒）。共享内存环形队列写一次全体可读，免掉 N 份 socket 拷贝；ZMQ 只在长时间空闲后做唤醒，避免 worker 空转自旋烧 CPU。"),
        P_("<b>为什么 TP 通信是 NCCL？</b>allreduce 传的是 GPU 上的激活张量（MB 级、每层两次），走 host 内存中转不可接受。NCCL 走 NVLink/PCIe P2P；小消息还有 custom allreduce（CUDA IPC）抄近路。"),
    ],
    [
        pit("「LLM 类和 vllm serve 是同一套进程模型」",
            "都默认多进程，但客户端不同：LLM → SyncMPClient（后台线程收包）；vllm serve → AsyncMPClient（asyncio task）。VLLM_ENABLE_V1_MULTIPROCESSING=0 只对 LLM 生效，AsyncLLM 直接 NotImplementedError 拒绝 in-proc。",
            R("vllm/v1/engine/core_client.py:InprocClient")),
        pit("「tokenize 在 GPU/引擎进程里跑」",
            "tokenize、chat template、多模态预处理全在 API server 进程的线程池；增量 detokenize 和 stop-string 检查也在 API server。所以 stop string 命中后前端要回发 ABORT 给引擎。",
            L("vllm/v1/engine/async_llm.py", 956, "Abort any reqs")),
        pit("「EngineCore 进程 = GPU worker 进程」",
            "TP=1 时 UniProcExecutor 在引擎进程内直接执行模型，没有额外 worker；TP/PP>1 才有 VllmWorker-{rank} 子进程。",
            R("vllm/v1/executor/uniproc_executor.py:UniProcExecutor")),
        pit("「进程间用 pickle/gRPC」",
            "控制面与数据面都是 ZMQ + msgspec msgpack，大 tensor 零拷贝多 frame；本机默认 ipc://（Unix domain socket）不是 TCP。gRPC 只是 Rust 前端的可选附加端口。",
            R("vllm/v1/serial_utils.py:MsgpackEncoder") if "vllm/v1/serial_utils.py:MsgpackEncoder" in FACTS["symbols"] else L("vllm/v1/serial_utils.py", 135, "class MsgpackEncoder")),
        pit("「api_server.py 是服务主文件」",
            "当前 commit 它只剩 59 行弃用壳（DeprecationWarning 说 v0.37.0 删除），真实现在 entrypoints/launchers/ 与 entrypoints/serve/。读旧博客对照代码时注意。",
            L("vllm/entrypoints/openai/api_server.py", 25, "deprecated")),
    ],
)

# ============================================================
# 模块 2 · 主流程：一个 Prompt 的 15 步接力
# ============================================================
STEPS = [
    step(1, "前端·接单", "API server", "HTTP 请求进门",
         "POST /v1/chat/completions {messages, stream:true} → FastAPI 路由 → create_chat_completion 协程",
         "路由按模型 supported_tasks 条件注册（generate 模型才有 chat/completions）。handler 从 app.state 拿 OpenAIServingChat 实例。",
         L("vllm/entrypoints/openai/chat_completion/api_router.py", 41, "/v1/chat/completions"), fast=True,
         fastNote="前端进程 = uvicorn 事件循环。每请求一个协程，互不阻塞。"),
    step(2, "前端·接单", "renderer 线程池", "chat template + tokenize",
         "messages 列表 → 套 chat template 拼成 prompt 字符串 → tokenizer → prompt_token_ids: list[int]",
         "CPU 重活丢线程池，不阻塞事件循环。多模态（图片/音频）也在这一步预处理成 features。产出 EngineInput。",
         L("vllm/entrypoints/openai/chat_completion/serving.py", 251, "render_chat_request"), fast=True,
         fastNote="这一步在 API server 进程，不在引擎进程——常见误区。"),
    step(3, "前端·接单", "InputProcessor", "组装 EngineCoreRequest",
         "EngineInput + SamplingParams（temperature/top_p/max_tokens…）→ 校验长度 → clone 参数 → EngineCoreRequest",
         "参数在这里定型：max_tokens 缺省补到 max_model_len，generation_config/tokenizer 的默认值也在这里合并。",
         R("vllm/v1/engine/input_processor.py:process_inputs"), fast=False),
    step(4, "前端·接单", "AsyncLLM", "本地注册 + 发往引擎",
         "output_processor.add_request（建每请求队列/detokenizer）→ engine_core.add_request_async → ZMQ",
         "先本地注册再发消息（注释：Register locally before the first await），保证输出回来时本地状态已就绪。序列化用 msgspec msgpack，本机走 ipc:// Unix socket。",
         L("vllm/v1/engine/async_llm.py", 616, "Register locally"), fast=True,
         fastNote="ZMQ 帧格式：(engine_identity, 请求类型单字节, msgpack 载荷)。ADD=\\x00。"),
    step(5, "引擎·调度", "输入 IO 线程", "收包 + 预处理入队",
         "ZMQ ROUTER→DEALER 收包 → msgpack 解码 → preprocess_add_request（block hash 计算/grammar 编译）→ input_queue",
         "IO 线程做预处理是为了和 GPU forward 重叠（释放 GIL）。主线程从 queue.Queue 取请求加入 scheduler.waiting。",
         L("vllm/v1/engine/core.py", 1484, "Background Threads"), fast=False),
    step(6, "引擎·调度", "Scheduler.schedule", "查前缀缓存 + 分配 KV 块",
         "waiting 队首请求 → get_computed_blocks（hash 链查命中）→ allocate_slots（touch 命中块 + 分配新块）→ 进 running",
         "命中前缀的块只加引用计数（touch），零拷贝共享。全命中也要留最后一个 token 重算拿 logits（注释原话在 KVCacheManager）。分配失败→本步停止准入。",
         R("vllm/v1/core/kv_cache_manager.py:allocate_slots"), fast=True,
         fastNote="「分页」发生在元数据层：block_id 只是编号，显存早在启动时一次性分配好。"),
    step(7, "引擎·调度", "Scheduler.schedule", "token 预算 + chunked prefill",
         "token_budget = max_num_batched_tokens；num_new_tokens = min(待算 token, 预算)；先 running 后 waiting",
         "没有 prefill/decode 阶段之分：每个请求只有 num_computed_tokens 追赶 num_tokens 的模型。长 prompt 被截断成 chunk，和 decode 请求混在同一批。",
         L("vllm/v1/core/sched/scheduler.py", 747, "no \"decoding phase\""), fast=True,
         fastNote="这是 vLLM V1 调度器最核心的抽象，注释原话直接写在 schedule() 开头。"),
    step(8, "引擎·调度", "SchedulerOutput", "调度结果打包下发",
         "新请求 NewRequestData（全量 block table）+ 老请求 CachedRequestData（增量）→ executor.execute_model",
         "TP=1：同进程函数调用。TP>1：pickle 进共享内存环形队列广播，worker 各自 dequeue。输出只从最后一个 PP stage 的 TP rank 0 收一份。",
         R("vllm/v1/core/sched/output.py:SchedulerOutput") if "vllm/v1/core/sched/output.py:SchedulerOutput" in FACTS["symbols"] else L("vllm/v1/core/sched/output.py", 245, "class SchedulerOutput"), fast=False),
    step(9, "GPU·执行", "GPUModelRunner", "prepare_inputs：GPU 上拼批次",
         "RequestState 槽位 + idx_mapping → Triton kernel gather input_ids/positions/block_table → 固定地址持久 buffer",
         "decode 的输入 token 直接由 GPU kernel 从上一步采样结果读取，CPU 不再逐 token 拼 list。持久 buffer 地址不变是 CUDA graph 回放的前提。",
         R("vllm/v1/worker/gpu/model_runner.py:prepare_inputs"), fast=True,
         fastNote="persistent batch 的本质：请求状态常驻槽位，批次是每步 gather 出来的视图。"),
    step(10, "GPU·执行", "slot_mapping kernel", "逻辑位置 → 物理 slot",
         "block_indices = positions // block_size → block_numbers = block_table[...] → slot = block_numbers*block_size + offset",
         "这就是「页表寻址」：每个 token 的 KV 该写到显存哪个位置，由 block table 查表决定。Triton kernel 在 GPU 上批量完成。",
         L("vllm/v1/worker/gpu/block_table.py", 427, "slot_ids = block_numbers * kv_block_size"), fast=True,
         fastNote="对照 OS：positions=虚拟地址，block_table=页表，slot=物理地址。"),
    step(11, "GPU·执行", "model forward", "CUDA graph 回放 / eager 前向",
         "decode 均匀批 → FULL graph replay；混合批 → PIECEWISE（attention 在图外）；enforce_eager → 裸 eager",
         "FULL 图回放前输入已写进捕获时的持久 buffer（注释：don't need to pass the input tensors）。attention 拿 block_table 走 FlashAttention varlen，kernel 内部完成分页寻址。",
         L("vllm/v1/worker/gpu/cudagraph_utils.py", 613, ".replay()"), fast=True,
         fastNote="默认 -O2 = FULL_AND_PIECEWISE：decode 全图、prefill 分段图。"),
    step(12, "GPU·执行", "sample_tokens", "采样出下一个 token",
         "hidden_states → logits → penalties/temperature/top_k/top_p → greedy/random 采样 → sampled_token_ids",
         "执行与采样拆成两个 RPC，中间可插结构化输出的 grammar bitmask。D2H 拷贝用独立 stream 异步化，与投机解码 proposal 重叠。",
         R("vllm/v1/worker/gpu/model_runner.py:sample_tokens"), fast=True,
         fastNote="采样在 GPU 上做（flashinfer 融合 kernel 可选），不是 CPU。"),
    step(13, "引擎·调度", "update_from_output", "记账 + 判停 + 释放",
         "sampled_token_ids → request.append_output_token_ids → 检查 EOS/max_tokens → 完成的请求 free KV 块",
         "被抢占的请求在这里回退 num_computed_tokens；async scheduling 预支的占位 token 在这里被真实结果替换。EngineCoreOutputs 经 ZMQ 发回前端。",
         R("vllm/v1/core/sched/scheduler.py:update_from_output"), fast=False),
    step(14, "前端·上菜", "OutputProcessor", "增量 detokenize + stop 检查",
         "new_token_ids → IncrementalDetokenizer.update → 增量文本 + stop string 检查 → RequestOutput → 每请求队列",
         "detokenize 在 API server 进程增量做（不是攒完再解码）。stop string 命中要裁剪多余 token 并回发 ABORT 给引擎。",
         L("vllm/v1/engine/output_processor.py", 861, "detokenizer.update"), fast=True,
         fastNote="output_handler 按 128 个请求一块处理，块间 await sleep(0) 让出事件循环。"),
    step(15, "前端·上菜", "generate 协程", "SSE 流式返回",
         "每请求队列 → RequestOutput → chat_completion_stream_generator → data: {...}\\n\\n → curl 逐 token 显示",
         "客户端断连触发 CancelledError → abort 请求，引擎侧释放 KV 块。一个 token 的完整旅程结束，下一步 decode 从第 6 步循环。",
         L("vllm/v1/engine/async_llm.py", 831, "q.get_nowait()"), fast=True,
         fastNote="首 token 走完整 15 步（TTFT）；后续 token 循环 6→15（ITL）。"),
]

m2 = module(
    "m2", "MAIN FLOW", "主流程：一个 Prompt 的 15 步接力",
    "从 curl 发出请求到第一个 token 出现在屏幕上，中间经过两个进程、三次序列化、一次 GPU 前向。这一节用可单步回放的动画把每一步走一遍——先建立「谁先后」的时间感，再回头看代码。",
    "点一份外卖：<b>1-4 步</b>是下单（App 把「宫保鸡丁」翻译成订单编号=tokenize，发到商家=ZMQ）；<b>5-8 步</b>是商家排单（后厨看哪些菜能共用备料=前缀缓存，决定这一锅炒几份=token 预算）；<b>9-12 步</b>是开火炒菜（备菜=prepare_inputs，下锅=forward，试味=采样）；<b>13-15 步</b>是出餐（记账、装盒=detokenize、骑手送到你手上=SSE）。首单要备全套料（prefill），后续每加一道菜只需一小勺（decode）。",
    "vLLM V1 的请求生命周期：前端进程完成 HTTP→tokenize→EngineCoreRequest，经 ZMQ 送入引擎进程；引擎 busy loop 每步执行 schedule()（前缀缓存查询+KV 块分配+token 预算分配）→ execute_model()（GPU 前向）→ sample_tokens()（采样）→ update_from_output()（记账判停）；结果经 ZMQ 回前端，OutputProcessor 增量 detokenize 后由 generate() 协程流式返回。首 token 延迟（TTFT）走全链路，后续 token（ITL）在引擎侧循环。",
    [
        P_("整条链路只有<b>两次跨进程</b>（请求进引擎、输出回前端），都是 ZMQ + msgpack。GPU 数据从不跨进程搬运——KV cache 显存只在 worker 侧，前端拿到的只有 token id 列表。"),
        P_("引擎 busy loop 的一步（step）= schedule → execute_model → sample_tokens → update_from_output 四连。这是理解 vLLM 的「心跳」：所有吞吐/延迟指标都以 step 为单位。"),
        note("src", "step() 里 execute_model 是 non_block=True 发起的，等待 GPU 期间主线程去算 grammar bitmask（结构化输出约束），然后 sample_tokens——CPU 和 GPU 在一步内部也在重叠。"),
        P_("流式输出的节奏由前端控制：output_handler 从 ZMQ 收 EngineCoreOutputs（可能含多个请求的输出），按请求分发到各自队列；generate() 协程从队列取出 yield。stream_interval 参数可以攒 N 个 token 再发。"),
    ],
    [
        f(R("vllm/v1/engine/core.py:step"), "引擎一步：schedule → execute_model → sample_tokens → update_from_output"),
        f(R("vllm/v1/engine/async_llm.py:generate"), "前端每请求输出循环（含断连 abort）"),
        f(R("vllm/v1/engine/async_llm.py:output_handler") if "vllm/v1/engine/async_llm.py:output_handler" in FACTS["symbols"] and FACTS["symbols"]["vllm/v1/engine/async_llm.py:output_handler"] else L("vllm/v1/engine/async_llm.py", 892, "_run_output_handler"), "全局输出分发任务"),
        f(R("vllm/v1/engine/output_processor.py:process_outputs"), "detokenize + stop 检查 + RequestOutput 组装"),
        f(R("vllm/v1/core/sched/scheduler.py:schedule"), "调度主函数（4326 行文件的核心）"),
        f(R("vllm/v1/worker/gpu/model_runner.py:execute_model"), "GPU 前向入口"),
    ],
    [
        p("max_num_batched_tokens", "2048~16384 按硬件", "每步 token 预算：直接决定 prefill chunk 大小和混批容量", P("SchedulerConfig", "max_num_batched_tokens")),
        p("max_num_seqs", "128(测试)→256/1024(运行)", "running 队列上限=最大并发请求数", P("SchedulerConfig", "max_num_seqs")),
        p("enable_chunked_prefill", "true", "长 prompt 切块与 decode 混批；关掉则长 prompt 独占批次", P("SchedulerConfig", "enable_chunked_prefill")),
        p("stream_interval", "1", "攒 N 个 token 再流式发送；调大省 host 开销", L("vllm/config/scheduler.py", 313, "stream_interval")),
        p("VLLM_V1_OUTPUT_PROC_CHUNK_SIZE", "128", "output_handler 每块处理的请求数，块间让出事件循环", EV("VLLM_V1_OUTPUT_PROC_CHUNK_SIZE")),
    ],
    [
        "输入：HTTP JSON（messages + 采样参数）",
        "前端：tokenize → EngineCoreRequest → ZMQ ADD 消息",
        "引擎：waiting → schedule（前缀命中 + 块分配 + 预算）→ SchedulerOutput",
        "GPU：prepare_inputs → slot_mapping → forward（CUDA graph）→ sample_tokens",
        "引擎：update_from_output（append token / 判停 / free 块）→ EngineCoreOutputs → ZMQ",
        "前端：detokenize → RequestOutput → SSE data 帧",
        "输出：客户端逐 token 收到文本；未完成请求下一步继续（decode 循环）",
    ],
    [
        P_("<b>为什么执行和采样拆开？</b>结构化输出（JSON schema 约束）需要在 logits 上套 grammar bitmask，这个 mask 由 CPU 算。拆开后 GPU 前向和 CPU 算 mask 并行，采样时 mask 已就绪。"),
        P_("<b>为什么 detokenize 放前端？</b>它是纯 CPU 字符串操作且每请求独立，放引擎进程会抢调度循环的 GIL。代价是 stop string 命中需要回发 ABORT——一次额外消息换主循环干净。"),
        P_("<b>为什么输出按请求分发而不是直接回 HTTP？</b>引擎一步产出几十个请求的 token，但 HTTP 连接是每请求独立的。中间的每请求队列解耦了「引擎节奏」和「客户端消费速度」——慢客户端不会拖住引擎。"),
    ],
    [
        pit("「prefill 和 decode 是两种批次」",
            "V1 调度器没有阶段之分，只有 num_computed_tokens 追赶 num_tokens。一个批次可以同时含 A 请求的 prefill chunk 和 B 请求的 decode token。",
            L("vllm/v1/core/sched/scheduler.py", 747, "no \"decoding phase\"")),
        pit("「execute_model 返回采样结果」",
            "当前版本执行/采样是两个 RPC：execute_model 返回 hidden states 状态，sample_tokens 才出 token。中间插 grammar bitmask 计算。",
            R("vllm/v1/engine/core.py:step")),
        pit("「流式输出是引擎推给 HTTP」",
            "引擎只发给前端进程；前端 output_handler 分发到每请求队列，generate 协程再 yield 给 HTTP。两层解耦。",
            R("vllm/v1/engine/async_llm.py:generate")),
    ],
)

# ============================================================
# 模块 3 · KV Cache：显存里的「虚拟内存」
# ============================================================
m3 = module(
    "m3", "KV CACHE", "KV Cache 分页：显存里的虚拟内存",
    "vLLM 的招牌创新 PagedAttention，本质是把 OS 分页搬到显存管理上：KV cache 按固定大小的 block 分配，逻辑连续、物理离散，用 block table 寻址。调度器全程只操作 block_id 元数据，一个字节的 KV 数据都不搬。",
    "传统做法像<b>包年租仓库</b>：每个请求按 max_model_len 预租一整条连续货架，用不满也占着（内部碎片），别人挤不进来（外部碎片）。vLLM 像<b>快递柜</b>：柜子（显存）启动时一次性装好，每个格子（block）存 64 个 token 的 KV；请求按需领格子，领哪格记在小本子（block table）上；两个请求内容前缀相同就<b>共用格子</b>（引用计数+1），谁都不用复制一份。格子不够时把最久没用的清空回收（LRU），但格子里的东西不搬——只是撕掉标签。",
    "KV cache 显存在启动时按 profiling 结果一次性分配为 num_gpu_blocks 个 block；KVCacheManager/BlockPool 管理 block 元数据（block_id、ref_cnt、block_hash）。前缀缓存用链式 hash（父块 hash + 本块 token + extra keys）标识内容，命中即 touch 加引用零拷贝共享。free 队列是手写 O(1) 双向链表，驱逐=清 hash 元数据。attention kernel 通过 block table 把逻辑 token 位置翻译成物理 slot。",
    [
        P_("<b>显存怎么定</b>：启动时 worker 跑一次 dummy forward（profile_run）测「权重+峰值激活」占多少，可用 KV 显存 = 总显存×util − 非 KV 占用 − cudagraph 预估。再除以每块字节数得 num_gpu_blocks。"),
        note("src", "计算公式在 gpu_worker.py:819-823：available_kv_cache_memory = requested_memory − non_kv_cache_memory − cudagraph_memory_estimate。requested_memory = ceil(总显存 × gpu_memory_utilization)。"),
        P_("<b>KVCacheBlock 只是元数据</b>：block_id / ref_cnt / block_hash / free 链表指针，共 8 个字段，不含显存指针。真实 KV 张量在 worker 侧按 block_id 索引。这是「调度器不碰显存」的关键。"),
        P_("<b>前缀缓存 hash 链</b>：每块 hash = hash(父块hash, 本块token_ids, extra_keys)。extra keys 拼入 LoRA 名、多模态 item 标识、cache_salt——保证不同 LoRA/图片/租户不误共享。链式结构意味着块 hash 编码了从序列开头到该块的完整前缀。"),
        note("comment", "全命中也要重算最后一个 token，注释原话：<i>\"When all tokens hit the cache, we must recompute the last token to obtain logits.\"</i>（kv_cache_manager.py:345-346）"),
        P_("<b>驱逐是惰性的</b>：free 队列 LRU 排序，get_new_blocks 从队首拿块时才清掉旧 hash。同批释放的块尾块先驱逐（链式 hash 下尾块不可能脱离前缀被命中）。无 hash 的块 prepend 队首（LIFO，GPU 局部性），有 hash 的 append 队尾。"),
        P_("<b>混合注意力</b>：full attention / sliding window / mamba 各有 manager，但共享同一个 BlockPool。sliding window 只保留窗口内块（O(window) 显存），窗口外块用 null block 占位并释放。hybrid 命中查询用迭代不动点算法收敛。"),
        P_("<b>CPU offload</b>（默认关）：--kv-offloading-size 开启后，GPU 块驱逐前按 hash 存到 CPU；新请求 miss 时 connector 报告外部命中，调度器分配 GPU 块异步拉回。走 KV connector 框架，不是抢占机制。"),
    ],
    [
        f(R("vllm/v1/core/kv_cache_utils.py:KVCacheBlock") if "vllm/v1/core/kv_cache_utils.py:KVCacheBlock" in FACTS["symbols"] else L("vllm/v1/core/kv_cache_utils.py", 160, "class KVCacheBlock"), "block 元数据结构体（8 字段）"),
        f(R("vllm/v1/core/kv_cache_manager.py:KVCacheManager"), "对外门面：get_computed_blocks / allocate_slots"),
        f(R("vllm/v1/core/block_pool.py:BlockPool"), "块池：哈希表 + free 队列 + touch/free"),
        f(R("vllm/v1/core/kv_cache_utils.py:FreeKVCacheBlockQueue"), "O(1) 双向链表 free 队列（LRU）"),
        f(R("vllm/v1/core/kv_cache_utils.py:hash_block_tokens"), "链式 hash：父hash+token+extra keys"),
        f(R("vllm/v1/core/kv_cache_coordinator.py:get_kv_cache_coordinator"), "按类型选协调器：单组/hybrid/无前缀缓存"),
        f(R("vllm/v1/core/single_type_kv_cache_manager.py:SlidingWindowManager"), "滑窗 manager：从右向左找命中，窗口外释放"),
        f(R("vllm/v1/worker/gpu_worker.py:determine_available_memory"), "启动 profiling：测可用 KV 显存"),
        f(R("vllm/v1/kv_offload/cpu/manager.py:CPUOffloadingManager"), "CPU offload：LRU/ARC 可插拔策略"),
    ],
    [
        p("block_size", "None→64", "每块 token 数。旧博客说 16，当前默认 64；attention 后端可再调整", P("CacheConfig", "block_size")),
        p("gpu_memory_utilization", "None→0.92/1.0", "按总显存计。extensible KV cache（CUDA 默认开）时为 1.0；调低=从 KV cache 嘴里抢显存", P("CacheConfig", "gpu_memory_utilization")),
        p("enable_prefix_caching", "true", "默认开！共享系统提示词场景收益巨大", P("CacheConfig", "enable_prefix_caching")),
        p("prefix_caching_hash_algo", "sha256", "可选 xxhash 更快但碰撞风险语义不同", P("CacheConfig", "prefix_caching_hash_algo")),
        p("num_gpu_blocks_override", "None", "注释说用于测试抢占；生产别乱设", P("CacheConfig", "num_gpu_blocks_override")),
        p("kv_offloading_size", "None(关)", "CPU offload GiB 数；设了才创建 KVTransferConfig", P("CacheConfig", "kv_offloading_size")),
        p("swap_space", "已删除", "V0 概念，全库 grep 无此参数。V1 抢占=重算，不换出", L("vllm/v1/core/sched/scheduler.py", 1979, "num_computed_tokens = 0")),
    ],
    [
        "启动：profile_run 测非 KV 占用 → available = total×util − 非KV − cudagraph → num_blocks = available // bytes_per_block",
        "worker initialize_from_config：一次性分配 num_blocks 份 KV 张量（此后不再分配）",
        "请求到达：token 按 block_size 切块 → 逐块算链式 hash → get_computed_blocks 查哈希表",
        "命中：touch（ref_cnt+1，从 free 队列 O(1) 摘除）；未命中：get_new_blocks 从 free 队首拿（惰性驱逐旧 hash）",
        "GPU 写入：slot_mapping kernel 按 block table 算物理 slot → attention kernel 写 KV",
        "请求结束：free_blocks（ref_cnt-1，归零回 free 队列，hash 保留待复用）",
    ],
    [
        P_("<b>为什么分页？</b>连续预分配按 max_model_len 留显存，实际生成长度远小于上限，浪费可达 60-80%（PagedAttention 论文动机）。分页后按需分配，浪费只剩最后一块的块内碎片（<block_size 个 token）。"),
        P_("<b>为什么手写双向链表不用 deque？</b>前缀命中要把块从 free 队列<b>中间</b>摘除（touch），Python deque 中间删除 O(n)。手写链表带 fake head/tail，O(1) 摘除。注释明说这是动机。"),
        note("comment", "BlockHashToBlockMap 允许同 hash 重复块而不查重，注释原话：<i>\"we want to make sure the allocated block IDs won't change so that block tables are append-only.\"</i>（block_pool.py:47-51）——块表只追加不修改，worker 侧才能增量更新。"),
        P_("<b>为什么尾块先驱逐？</b>链式 hash 下，命中必须从第一块连续命中到第 k 块。尾块（长序列独有的部分）被复用概率最低，先丢它保留公共前缀，命中率最高。"),
        P_("<b>为什么 block_id=0 被征用？</b>null block 给 sliding window 窗口外位置占位——kernel 读到 slot 0 就知道跳过，不用分支判断。"),
    ],
    [
        pit("「block 分配/驱逐是显存搬家」",
            "KV 显存启动时一次性分配，调度器全程只操作 block_id 元数据。驱逐=清 hash+删哈希表条目，分配=free 链表 popleft。没有任何 KV 数据搬动。",
            R("vllm/v1/core/block_pool.py:get_new_blocks")),
        pit("「prefix caching 会复制 KV」",
            "命中即 touch 加引用，多请求共享同一物理块，零拷贝。唯一复制是 sub-block 部分命中的 CoW 特例（hash 粒度<物理块粒度时）。",
            R("vllm/v1/core/block_pool.py:touch")),
        pit("「默认 block_size=16、util=0.9」",
            "当前 commit：DEFAULT_BLOCK_SIZE=64，util 默认 0.92（extensible KV cache 下 1.0）。读旧博客调参容易踩坑。",
            L("vllm/config/cache.py", 185, "DEFAULT_BLOCK_SIZE")),
        pit("「V1 抢占会把 KV 换出到 CPU」",
            "V1 无 swap 路径：num_computed_tokens=0 + 释放块 + 回 waiting 队首 = 重算。CPU offload 是独立的前缀缓存扩展层，不是抢占机制。",
            L("vllm/v1/core/sched/scheduler.py", 2001, "prepend_request")),
    ],
)

# ============================================================
# 模块 4 · 对外协议栈
# ============================================================
m4 = module(
    "m4", "API STACK", "协议栈：OpenAI 方言 + 内部 ZMQ 协议",
    "对外，vLLM 说 OpenAI 的方言（/v1/chat/completions 等），还兼容 Anthropic/Cohere 格式；对内，前端和引擎说自己的 ZMQ+msgpack 协议。两层协议之间隔着一次「翻译」：HTTP JSON → EngineCoreRequest。",
    "vLLM 像个<b>涉外酒店</b>：对外前台说英语（OpenAI API 格式）、法语（Anthropic）、西班牙语（Cohere），谁来都能办入住；但前台和后厨之间用的是<b>内部工单系统</b>（ZMQ 二进制协议）——工单上只有房间号（request_id）、菜单编号（token_ids）、口味要求（SamplingParams），不关心客人说的是哪国话。",
    "对外协议层由 FastAPI 路由 + OpenAIServing* 类实现，按模型 supported_tasks 条件注册；chat template 渲染与 tokenize 在 renderer 层完成。内部协议是 ZMQ（ROUTER/DEALER 请求通道 + PULL/PUSH 输出通道）承载 msgspec msgpack 编码的 EngineCoreRequest/EngineCoreOutputs，请求类型单字节枚举（ADD/ABORT/UTILITY 等），启动有两阶段握手（HELLO→地址交换→READY）。",
    [
        P_("路由注册是<b>条件化</b>的：generate 模型注册 chat/completions/responses/anthropic/cohere；embedding 模型注册 pooling/embed/score；dev 端点（sleep/rpc/reset_prefix_cache）仅 VLLM_SERVER_DEV_MODE=1 时注册并打印安全警告。"),
        P_("内部协议帧格式：<code>(engine_identity, request_type_byte, *msgpack_frames)</code>。identity 是 2 字节 rank 号；≥256B 的 tensor 走零拷贝独立 frame。RPC 类调用（如 collective_rpc）走 UTILITY 类型 + call_id + Future 匹配。"),
        note("src", "两阶段握手：引擎先发 HELLO（含 num_gpu_blocks 等），前端回发 EngineHandshakeMetadata（inputs/outputs/coordinator 地址 + parallel_config），模型加载完引擎再发 READY。握手超时 5 分钟（HANDSHAKE_TIMEOUT_MINS）。"),
        P_("本机地址是 <code>ipc://{tempdir}/{uuid4}</code>（Unix domain socket），跨节点才用 tcp://。DP 时另有 XPUB/XSUB 通道给 coordinator 广播 wave 事件和收集 stats。"),
        P_("SageMaker 兼容：/ping 和 /invocations 端点；Rust 前端可选替代 Python API server（VLLM_USE_RUST_FRONTEND），gRPC 端口是其附加能力。"),
    ],
    [
        f(L("vllm/entrypoints/launchers/api_server/routers.py", 12, "def register_api_routers"), "路由聚合注册（按 supported_tasks 条件化）"),
        f(L("vllm/entrypoints/openai/chat_completion/api_router.py", 41, "/v1/chat/completions"), "chat completions 路由"),
        f(R("vllm/entrypoints/openai/chat_completion/serving.py:OpenAIServingChat"), "chat 请求处理：渲染→参数→generate→流式/全量"),
        f(L("vllm/v1/engine/__init__.py", 203, "class EngineCoreRequest"), "内部请求结构（msgspec.Struct, array_like）"),
        f(L("vllm/v1/engine/__init__.py", 411, "class EngineCoreRequestType"), "请求类型单字节枚举 ADD/ABORT/UTILITY"),
        f(L("vllm/v1/serial_utils.py", 135, "class MsgpackEncoder"), "msgpack 编码器（大 tensor 零拷贝）"),
        f(L("vllm/utils/network_utils.py", 175, "def get_open_zmq_ipc_path"), "ipc:// 地址生成"),
        f(L("vllm/entrypoints/serve/instrumentator/health.py", 20, "/health"), "健康检查端点"),
    ],
    [
        p("VLLM_SERVER_DEV_MODE", "0", "开了才注册 /sleep /collective_rpc 等 dev 端点；生产别开", EV("VLLM_SERVER_DEV_MODE")),
        p("--served-model-name", "None→model 路径", "对外模型名，也是 Prometheus 的 model_name 标签", P("ModelConfig", "served_model_name")),
        p("VLLM_USE_RUST_FRONTEND", "0", "Rust 前端替代 Python API server（实验性）", EV("VLLM_USE_RUST_FRONTEND")),
        p("--enable-sleep-mode", "false", "sleep/wake_up 的前提之一（还需 dev mode）", P("ModelConfig", "enable_sleep_mode")),
    ],
    [
        "HTTP JSON → FastAPI 路由 → OpenAIServingChat.create_chat_completion",
        "render_chat_request：chat template + tokenize（线程池）→ EngineInput",
        "request.to_sampling_params：HTTP 参数 → SamplingParams（合并 generation_config 默认值）",
        "InputProcessor.process_inputs → EngineCoreRequest（msgspec.Struct）",
        "MsgpackEncoder → ZMQ 帧 (identity, ADD, payload) → 引擎",
        "回程：EngineCoreOutputs → msgpack → ZMQ PULL → OutputProcessor → RequestOutput → OpenAI JSON/SSE",
    ],
    [
        P_("<b>为什么用 msgspec msgpack 不用 pickle？</b>msgspec.Struct(array_like=True, omit_defaults=True) 编码成紧凑数组，比 pickle 快且小；类型声明即 schema，解码直接构造类型化对象。大 tensor 零拷贝多 frame 避免复制。"),
        P_("<b>为什么 ROUTER/DEALER 而不是 REQ/REP？</b>REQ/REP 严格一问一答会锁死流水线；ROUTER/DEALER 异步多路复用，前端可以同时挂几十个在飞请求，引擎按自己节奏批量回。输出用 PULL/PUSH 单向流更简单。"),
        P_("<b>为什么前端 bind、引擎 connect？</b>前端是长驻锚点（地址要先写进握手元数据），引擎可能重启/多个（DP），connect 方重连成本低。多 API server 时 launcher 先 bind 再把 socket 移交子进程。"),
    ],
    [
        pit("「内部协议是 gRPC」",
            "是 ZMQ + msgspec msgpack。gRPC 只是 Rust 前端的可选附加端口。",
            L("vllm/v1/serial_utils.py", 135, "class MsgpackEncoder")),
        pit("「/sleep /wake_up 默认可用」",
            "需要 VLLM_SERVER_DEV_MODE=1 + --enable-sleep-mode 双重开关，且注册时打印安全警告。",
            L("vllm/entrypoints/launchers/api_server/routers.py", 46, "VLLM_SERVER_DEV_MODE")),
        pit("「本机通信走 TCP localhost」",
            "默认 ipc://（Unix domain socket），路径在 tempfile.gettempdir() 下。跨节点才 tcp://。",
            L("vllm/utils/network_utils.py", 175, "def get_open_zmq_ipc_path")),
    ],
)

# ============================================================
# 模块 5 · GPU 执行引擎
# ============================================================
m5 = module(
    "m5", "GPU ENGINE", "执行引擎：从 SchedulerOutput 到 token",
    "GPU 侧的工作：把调度器给的「谁算多少 token、用哪些块」翻译成 kernel 能吃的张量，跑前向，采样。这一层的关键词是持久 buffer、Triton 拼批、block table 寻址、CUDA graph 回放。",
    "灶台接到工单后不是现找锅：<b>锅碗瓢盆都固定摆在灶台上</b>（持久 GPU buffer，地址不变），每步只是把新食材放进固定的盘子（写 buffer 内容）；<b>备菜用机器臂</b>（Triton kernel 在 GPU 上拼 input_ids，CPU 不动手）；<b>炒菜按录像回放</b>（CUDA graph：把一次完整操作录下来，以后按播放键，省掉每个动作的口头指令=kernel launch 开销）。",
    "GPUModelRunner 维护常驻 RequestState 槽位与固定地址 InputBuffers；每步 prepare_inputs 用 Triton kernel 按 idx_mapping gather 出本批 input_ids/positions/block_table/slot_mapping；attention metadata 交给后端 builder；前向按批次形状分派 FULL cudagraph replay / PIECEWISE 编译图 / eager；sample_tokens 独立 RPC 完成采样，D2H 用独立 stream 异步化。",
    [
        P_("<b>Executor 分派</b>：world_size=1 → UniProcExecutor（同进程）；>1 单机 → MultiprocExecutor（默认 mp）；Ray placement group 内 → ray。execute_model 统一走 collective_rpc。"),
        P_("<b>worker busy loop</b>：每个 VllmWorker 进程循环 dequeue 共享内存 MessageQueue → 反射调用 worker 方法 → 结果经 response MQ 回传。输出只从最后一个 PP stage 的 TP rank 0 收一份。"),
        note("comment", "MessageQueue 的 ZMQ 只做空闲唤醒，注释原话：<i>\"For optimal performance under load we don't want the readers to need to poll the zmq socket for every read... will only enter 'idle mode' and await a notification... after a period of inactivity.\"</i>（shm_broadcast.py SpinCondition）"),
        P_("<b>prepare_inputs 在 GPU 上拼批</b>：decode 输入 token 由 Triton kernel 直接读上一步 last_sampled_tokens；prefill token 从 req_states.all_token_ids gather；positions=num_computed_tokens+偏移。CPU 只发 idx_mapping 小张量。"),
        P_("<b>slot_mapping 计算</b>（Triton kernel）：block_indices = positions // block_size → block_numbers = block_table[req, block_indices] → slot = block_numbers*block_size + offset。这就是分页写入的物理地址。"),
        P_("<b>attention 后端</b>：CUDA 默认优先级 FLASH_ATTN → FLASHINFER → TRITON_ATTN（SM100 非 MLA 时 FLASHINFER 优先）。prefill+decode 统一走 FA varlen + block_table 参数，kernel 内部完成逻辑块→物理块翻译。"),
        note("warn", "当前 commit 的 csrc/attention/attention_kernels.cu（经典自研 paged attention CUDA kernel）已删除；CUDA decode 由 FA/FlashInfer/Triton 承担。经典 kernel 仅存 ROCm 移植版 csrc/rocm/attention_kernels.cuh——本课程用它讲寻址逻辑。"),
        P_("<b>采样</b>：Sampler 按 penalties → temperature → top_k/top_p → greedy/random 流水线；可选 flashinfer 融合 kernel。投机解码时走 RejectionSampler 验证 draft token。"),
    ],
    [
        f(R("vllm/v1/executor/abstract.py:Executor"), "executor 抽象：get_class 分派 + collective_rpc"),
        f(R("vllm/v1/executor/multiproc_executor.py:WorkerProc"), "worker 进程：busy loop + MQ attach"),
        f(R("vllm/v1/worker/gpu_worker.py:Worker"), "GPU worker：init_device / load_model / execute_model"),
        f(R("vllm/v1/worker/gpu/model_runner.py:GPUModelRunner"), "模型运行器本体（2692 行）"),
        f(R("vllm/v1/worker/gpu/block_table.py:compute_slot_mappings"), "slot 计算 Triton kernel"),
        f(R("vllm/v1/attention/backends/flash_attn.py:FlashAttentionImpl"), "FA 后端：varlen + block_table"),
        f(R("vllm/v1/worker/gpu/sample/sampler.py:Sampler"), "采样流水线"),
        f(R("vllm/platforms/cuda.py:get_attn_backend_cls"), "attention 后端选择逻辑"),
        f(L("csrc/rocm/attention_kernels.cuh", 1161, "physical_block_number"), "经典 paged kernel 的物理块查表（ROCm 版）"),
    ],
    [
        p("--attention-backend", "None(auto)", "显式指定 FA/FLASHINFER/TRITON 等；旧 VLLM_ATTENTION_BACKEND 环境变量已删除", P("AttentionConfig", "backend")),
        p("--distributed-executor-backend", "None→uni/mp/ray", "world_size=1→uni；>1 单机→mp；Ray 环境→ray", P("ParallelConfig", "distributed_executor_backend")),
        p("VLLM_MQ_MAX_CHUNK_BYTES_MB", "16", "共享内存 MQ 每 chunk 大小", EV("VLLM_MQ_MAX_CHUNK_BYTES_MB")),
        p("--kv-cache-dtype", "auto", "KV 用 fp8 可省一半显存（精度换容量）", P("CacheConfig", "cache_dtype")),
    ],
    [
        "SchedulerOutput → collective_rpc('execute_model') → shm MQ 广播（TP>1）或同进程调用（TP=1）",
        "worker.execute_model → model_runner.execute_model：更新 RequestState → apply_staged_writes（block table 落 GPU）",
        "prepare_inputs：Triton gather input_ids/positions → prepare_attn：gather block_table + compute slot_mapping",
        "dispatch_cg_and_sync_dp 选 cg_mode → FULL replay / PIECEWISE / eager forward",
        "每层 attention：FA varlen(query, kv_cache, block_table) → kernel 查表读物理块",
        "sample_tokens RPC：logits → Sampler → sampled_token_ids → 独立 stream D2H → ModelRunnerOutput",
    ],
    [
        P_("<b>为什么持久 buffer？</b>CUDA graph 捕获时记录了所有张量的<b>地址</b>。回放时地址必须不变，只能重填内容。所以 input_ids/block_table/attention metadata 全部预分配固定地址，每步 gather 进去。"),
        note("comment", "block_table gather 的注释原话：<i>\"The output may be used for CUDA graph capture. Therefore, this method must return the persistent tensor with the same memory address as that used during the model's forward pass\"</i>（gpu/block_table.py:227-230）"),
        P_("<b>为什么 Triton 拼批？</b>decode 一步几十毫秒，CPU 逐 token 拼 list 再 H2D 的开销占比可观。GPU kernel 直接从上一步采样结果（已在 GPU）gather，省掉 D2H→CPU拼→H2D 往返。"),
        P_("<b>为什么输出只收一份？</b>TP 各 rank 的 logits 经 allgather 后相同，采样结果一致；PP 只有最后 stage 有最终 hidden states。收 N 份是浪费。"),
        P_("<b>经典 kernel 寻址逻辑</b>（ROCm 版保留）：block_table = block_tables + seq_idx*max_blocks → block_idx = token_idx/BLOCK_SIZE → physical_block_number = block_table[block_idx]（int64 防溢出，注释明说）→ k_ptr = k_cache + physical_block_number*kv_block_stride。"),
    ],
    [
        pit("「TP 通信用 ZMQ」",
            "三条通道各司其职：scheduler_output 走共享内存 MQ；TP 激活 allreduce 走 NCCL/custom allreduce；ZMQ 只是 MQ 的空闲唤醒。",
            R("vllm/distributed/device_communicators/shm_broadcast.py:MessageQueue")),
        pit("「vLLM decode 用自研 paged_attention CUDA kernel」",
            "当前 commit CUDA 路径已删除该 kernel，decode 走 FA varlen(block_table)/FlashInfer/Triton。经典 kernel 仅存 ROCm 版。分析旧文章须对齐版本。",
            L("csrc/rocm/attention_kernels.cuh", 1161, "physical_block_number")),
        pit("「CUDA graph 内固化了数据」",
            "图固化的是操作序列和buffer地址，不是数据。每步在图外重填持久 buffer 内容再 replay。",
            L("vllm/v1/worker/gpu/cudagraph_utils.py", 613, ".replay()")),
        pit("「persistent batch 是常驻 InputBatch 对象」",
            "新版持久化的是 InputBuffers + RequestState 槽位 + 固定地址 block_table；InputBatch 每步重建为轻量视图。",
            R("vllm/v1/worker/gpu/model_runner.py:prepare_inputs")),
    ],
)

# ============================================================
# 模块 6 · 高性能路径
# ============================================================
m6 = module(
    "m6", "FAST PATH", "高性能路径：CUDA Graph、torch.compile 与投机解码",
    "「性能高」不是空话，vLLM 的快来自四个可指认的机制：CUDA graph 消灭 kernel launch 开销、torch.compile 融合算子、async scheduling 藏住 CPU 调度延迟、投机解码一次验证多个 token。这一节逐个落到源码。",
    "餐厅提速四招：<b>录像回放</b>（CUDA graph：把炒菜动作录下来按播放键，不用每步喊口令）；<b>合并工序</b>（torch.compile fusion：切菜+腌肉+下锅合成一个动作）；<b>边炒边排下一单</b>（async scheduling：不等这锅出菜就排下一锅的料）；<b>学徒先试炒</b>（投机解码：小模型先猜 5 个 token，大模型一口锅同时验证，猜对就白赚）。",
    "CUDA graph 分 FULL（整图，decode 均匀批）与 PIECEWISE（attention 切出去的分段图，混合批）；默认 -O2 = FULL_AND_PIECEWISE。torch.compile 经 VllmBackend 抓图后按 splitting_ops（attention 算子）切分，非 attention 子图交 Inductor 编译并做 fusion pass（RMSNorm+量化、allreduce+RMSNorm、RoPE+KV写入等）。async scheduling 用占位 token 预支下一步调度。投机解码支持 ngram（GPU Triton 匹配）/eagle/MTP，RejectionSampler 验证。",
    [
        P_("<b>CUDA graph 模式</b>：CUDAGraphMode 枚举 NONE/PIECEWISE/FULL/FULL_DECODE_ONLY/FULL_AND_PIECEWISE。默认优化等级 -O2 设 FULL_AND_PIECEWISE：decode 批全图回放，混合批分段图。"),
        note("comment", "默认模式的注释原话：<i>\"FULL_AND_PIECEWISE mode: Capture full cudagraph for decode batches and piecewise cudagraph for the rest... This is the most performant mode for most models and is the default.\"</i>（config/compilation.py:773-775）"),
        P_("<b>捕获顺序</b>：先 PIECEWISE 后 FULL——FULL 图复用 PIECEWISE 已分配的 graph pool buffer。捕获前 warmup eager 一遍。回放按 (num_tokens, uniform_token_count, lora) 找最小覆盖图。"),
        P_("<b>torch.compile 集成</b>：TorchCompileWithNoGuardsWrapper 丢掉所有 guard（不会重新 trace）；VllmBackend 算四因子 hash 做编译缓存；split_graph 按 attention 算子切图；非 attention 子图 Inductor 编译。"),
        P_("<b>fusion pass 实有哪些</b>：rms_quant_fusion（RMSNorm+FP8量化）、act_quant_fusion（SiLU-Mul+量化）、allreduce_rms_fusion（TP allreduce+RMSNorm，含序列并行）、rope_kvcache_fusion（RoPE+KV写入）等。attention 本身不被改写——它是切分点。"),
        P_("<b>async scheduling</b>（默认开）：AsyncScheduler 重写 _update_after_schedule，为 decode 请求预支 num_output_placeholders 占位 token，不等 GPU 采样结果就调度下一步。在飞深度默认 2。抢占时把在飞输出标记 stale 防重复交付。"),
        P_("<b>投机解码</b>（默认关）：ngram 用 GPU Triton kernel 在请求自身历史里匹配最长后缀 n-gram，零额外权重；eagle 加载 draft head 消费 target hidden states 自回归提案；验证走 RejectionSampler。draft proposal 与输出 D2H 拷贝重叠。"),
        P_("<b>量化 kernel</b>：csrc/quantization/ 有 awq/gptq/marlin/machete/w8a8(fp8)/fp4 等；自定义算子经 csrc/torch_bindings.cpp 注册为 torch.ops._C.*（STABLE_TORCH_LIBRARY 稳定 ABI）。"),
    ],
    [
        f(L("vllm/config/compilation.py", 163, "class CUDAGraphMode"), "CUDA graph 模式枚举"),
        f(R("vllm/v1/worker/gpu/cudagraph_utils.py:CudaGraphManager"), "捕获/分派/回放管理器"),
        f(R("vllm/compilation/backends.py:VllmBackend"), "torch.compile 自定义 backend"),
        f(R("vllm/compilation/backends.py:split_graph"), "按 attention 算子切图"),
        f(L("vllm/compilation/wrapper.py", 76, "class TorchCompileWithNoGuardsWrapper"), "丢 guard 的 compile 包装"),
        f(R("vllm/v1/core/sched/async_scheduler.py:AsyncScheduler"), "异步调度：占位 token 预支"),
        f(R("vllm/v1/worker/gpu/spec_decode/rejection_sampler.py:RejectionSampler"), "投机解码拒绝采样"),
        f(L("vllm/compilation/passes/pass_manager.py", 96, "class PostGradPassManager"), "fusion pass 装配"),
    ],
    [
        p("-O / --optimization-level", "O2", "O0 无编译；O1 PIECEWISE；O2 FULL_AND_PIECEWISE；O3 更激进", L("vllm/config/vllm.py", 541, "optimization_level")),
        p("cudagraph_mode", "None→按 -O 填充", "可显式覆盖；attention 后端不支持时自动降级", P("CompilationConfig", "cudagraph_mode")),
        p("--enforce-eager", "false", "关编译+关图，调试用；性能显著下降", P("ModelConfig", "enforce_eager")),
        p("async_scheduling", "None→true(有条件)", "pooling/不支持的 executor 时自动关", P("SchedulerConfig", "async_scheduling")),
        p("speculative_config", "None(关)", '{"method":"ngram","num_speculative_tokens":5} 即开', L("vllm/config/vllm.py", 486, "speculative_config")),
    ],
    [
        "启动：torch.compile 抓图 → split_graph 切掉 attention → Inductor 编译子图 + fusion pass → 编译缓存（四因子 hash）",
        "warmup：eager 跑一遍 → PIECEWISE 捕获 → FULL 捕获（复用 graph pool）",
        "运行：dispatch 按批次形状选图 → 重填持久 buffer → replay（FULL）或 run_pw_graph（PIECEWISE）",
        "async sched：本步 GPU 在跑时，CPU 已用占位 token 排好下一步 → 采样结果回来替换占位",
        "投机：上一步采样后 speculator.propose 出 K 个 draft → 本步 target 一次前向验证 K+1 个位置 → RejectionSampler 接受前缀",
    ],
    [
        P_("<b>CUDA graph 省的是什么？</b>每次 kernel launch 有 ~5-10μs CPU 开销，decode 一步几百个 kernel，launch 开销可占 step 时间大头。graph 把整步录成一次 launch。decode 批形状规整（每请求 1 token）才能用有限档位覆盖。"),
        P_("<b>为什么 attention 切出图外？</b>attention kernel 的内部调度依赖实际 seqlen（varlen），且 FA/FlashInfer 自己管理 workspace；Inductor 不认识这些自定义 op。切出去后其余部分（GEMM/norm/activation）形状规整可编译。"),
        P_("<b>async scheduling 藏的是什么？</b>一步的 host 侧工作（输出处理+调度+输入准备）若串行等 GPU 完成再做，GPU 就有空隙。预支占位 token 让 host 提前干活，GPU 步与步之间无缝。代价：抢占时要处理 stale 输出。"),
        P_("<b>投机解码为什么赚？</b>decode 是 memory-bound：前向一次读全部权重，算 1 个 token 和算 5 个 token 耗时接近。draft 猜对 k 个就白赚 k 步。ngram 在重复性文本（代码/JSON）命中率高且零成本。"),
    ],
    [
        pit("「CUDA graph 能加速 prefill」",
            "FULL 图主要收益在形状规整的 decode；prefill/混合批走 PIECEWISE（attention 在图外）。「开 FULL 全面加速」是误区。",
            L("vllm/config/compilation.py", 173, "FULL_AND_PIECEWISE")),
        pit("「torch.compile 会替换 attention 实现」",
            "attention 是切分点，被排除在编译区外；fusion pass 做的是 norm/量化/通信融合，不是换 attention。",
            R("vllm/compilation/backends.py:split_graph")),
        pit("「enforce_eager 只是关 CUDA graph」",
            "它同时关 torch.compile（mode=NONE）和 cudagraph（NONE），是完整的 eager 回退。",
            L("vllm/config/vllm.py", 1974, "enforce_eager")),
    ],
)

# ============================================================
# 模块 7 · 资源控制：调度、预算与抢占
# ============================================================
m7 = module(
    "m7", "QOS", "资源控制：token 预算、准入与抢占",
    "GPU 显存和算力有限，请求无限。调度器的工作就是配给制：每步多少 token 预算、多少请求能进 running、显存不够时牺牲谁。V1 的答案：统一 token 追赶模型 + 贪心预算 + 重算式抢占。",
    "食堂打饭：<b>每锅容量固定</b>（max_num_batched_tokens=每步 token 预算）；<b>先给排队中正在吃的人续饭</b>（running 优先），<b>再放新人进来</b>（waiting 准入）；<b>长队伍的人先打半勺</b>（chunked prefill），别一个人占满整锅；<b>饭不够时请最后进来的人先出去等</b>（FCFS 抢占队尾），他的饭票作废重新排（重算），但公共汤底还在锅里（前缀缓存块未驱逐就能命中）。",
    "Scheduler 每步以 token_budget 贪心分配：先 running（decode+未完 prefill）后 waiting（新请求）；waiting 准入需过前缀查询+块分配+watermark 检查；块不足时抢占 running 队尾（FCFS）或优先级最低者（PRIORITY），被抢占请求 num_computed_tokens 清零回 waiting 队首重算。准入控制参数 scheduler_reserve_full_isl/watermark 用「先检查放得下」换掉频繁抢占。",
    [
        P_("<b>两个预算</b>：max_num_scheduled_tokens（默认回退到 max_num_batched_tokens）是硬上限；input_budget 为投机解码 draft token 留余量。running 请求按列表顺序逐个扣减，没有公平配额。"),
        P_("<b>chunked prefill = 截断</b>：num_new_tokens = min(待算 token, 预算)。被截断的请求下一步接着算。long_prefill_token_threshold 可限制单请求 prefill  chunk 上限（0=禁用；系统里只有一个请求时不生效——注释：没人会饿着）。"),
        note("comment", "准入控制的动机注释原话：<i>\"Prevents over-admission and KV cache thrashing with chunked prefill.\"</i>（scheduler_reserve_full_isl，config/scheduler.py:231-235）"),
        P_("<b>抢占流程</b>：allocate_slots 返回 None → 选牺牲者（FCFS=running[-1]，PRIORITY=max(priority, arrival_time)）→ 释放全部块 → num_computed_tokens=0 → prepend 回 waiting 队首。本步有抢占则不再准入新请求。"),
        P_("<b>三个 waiting 队列</b>：普通 waiting、kv_holding_waiting（持块请求优先排空）、async_kv_waiting（可异步拉远端 KV）。FCFS 用 deque，PRIORITY 用 heapq 最小堆 (priority, arrival_time)。"),
        P_("<b>近似 FCFS</b>：running 阶段某请求无法调度时 continue 跳过而非 break——注释明说不严格遵循 FCFS，允许后面的请求先走。"),
        P_("<b>DP 负载均衡</b>：internal LB 时 DPLBAsyncMPClient 给各引擎打分：max(client_count×inflight, waiting+running) + KV 压力惩罚，选最低分引擎。"),
    ],
    [
        f(R("vllm/v1/core/sched/scheduler.py:Scheduler"), "调度器本体（4326 行）"),
        f(R("vllm/v1/core/sched/scheduler.py:_preempt_request"), "抢占：释放块+清零+回队首"),
        f(R("vllm/v1/core/sched/request_queue.py:FCFSRequestQueue"), "FCFS deque 队列"),
        f(R("vllm/v1/core/sched/request_queue.py:PriorityRequestQueue"), "PRIORITY heapq 队列"),
        f(R("vllm/v1/core/kv_cache_manager.py:allocate_slots"), "块分配（返回 None 触发抢占）"),
        f(L("vllm/v1/engine/core_client.py", 1887, "score"), "DP 负载均衡打分（DPLBAsyncMPClient）"),
    ],
    [
        p("max_num_batched_tokens", "2048~16384", "每步 token 预算：调大吞吐高但 TTFT 抖动大", P("SchedulerConfig", "max_num_batched_tokens")),
        p("max_num_seqs", "256/1024 按硬件", "最大并发请求数", P("SchedulerConfig", "max_num_seqs")),
        p("--scheduling-policy", "fcfs", "可选 priority（请求带 priority 字段）", P("SchedulerConfig", "policy")),
        p("long_prefill_token_threshold", "0(禁用)", "限制单请求 prefill chunk，防长 prompt 饿死 decode", P("SchedulerConfig", "long_prefill_token_threshold")),
        p("watermark", "0.0", "准入时保留的空闲块比例，防抢占抖动", L("vllm/config/scheduler.py", 237, "watermark")),
        p("scheduler_reserve_full_isl", "true", "准入前检查整个输入序列放得下", L("vllm/config/scheduler.py", 231, "scheduler_reserve_full_isl")),
    ],
    [
        "schedule() 开始：token_budget = max_num_scheduled_tokens",
        "遍历 running：算 num_new_tokens → 各种截断 → allocate_slots → 失败则抢占循环 → 成功扣预算",
        "无抢占时遍历 waiting：前缀查询 → 准入检查（watermark/full_isl）→ chunked 截断 → allocate_slots → 失败 break",
        "构造 SchedulerOutput（新请求全量块表/老请求增量）→ _update_after_schedule 立即推进 num_computed_tokens",
        "GPU 执行后 update_from_output：真实 token 替换占位、判停、free 块、抢占回退",
    ],
    [
        P_("<b>为什么 running 优先？</b>decode 请求已投入 KV 显存，让它尽快完成才能释放块；新请求晚一步进入只是排队延迟。先服务在飞请求=最小化平均完成时间+最大化块周转。"),
        P_("<b>为什么抢占=重算而不是换出？</b>V0 的 swap 要 D2H 拷贝 KV（GB 级、PCIe 带宽瓶颈）再 H2H 换回。V1 赌的是：重算 prefill 有前缀缓存兜底（块未驱逐就命中），且 chunked prefill 让重算可以分批。省掉 swap 路径=代码 simpler、无 PCIe 抖动。"),
        P_("<b>为什么调度后立即推进 num_computed_tokens？</b>注释明说：让 prefill 请求下一步能立即再被调度（不等 GPU 结果）。被拒绝的 spec token 在 update_from_output 回退。这是 async scheduling 的基础。"),
        P_("<b>为什么 watermark 默认 0？</b>准入控制已交给 scheduler_reserve_full_isl（检查整序列放得下）；watermark 是额外保险，调大减少抢占但降低利用率。"),
    ],
    [
        pit("「抢占会把 KV 换出到 CPU」",
            "V1 抢占=释放块+清零+重算。swap_space 参数已删除。CPU offload 是前缀缓存扩展，不是抢占。",
            R("vllm/v1/core/sched/scheduler.py:_preempt_request")),
        pit("「FCFS 严格先到先服务」",
            "running 阶段跳过无法调度的请求继续看后面的（continue 不是 break），注释明说是近似 FCFS。",
            L("vllm/v1/core/sched/scheduler.py", 922, "FCFS")),
        pit("「max_num_seqs 默认 128」",
            "dataclass 默认 128 仅供测试（注释明说）；运行时按显存/设备/场景定 256 或 1024。",
            L("vllm/config/scheduler.py", 64, "mainly for convenience when testing")),
    ],
)

# ============================================================
# 模块 8 · CLI 与运维入口
# ============================================================
m8 = module(
    "m8", "OPS", "CLI 与运维：参数从哪来，指标往哪看",
    "vllm serve 的几百个参数不是手写 argparse，而是从 config dataclass 反射生成的——dataclass 是单一事实来源。运维三件套：Prometheus 指标、健康检查端点、profiler。这一节讲清「参数怎么流进引擎」「监控看什么」。",
    "参数体系像<b>宜家说明书</b>：每个零件（config dataclass 字段）自带规格书（类型注解+docstring），CLI 参数是说明书的<b>自动翻译版</b>（get_kwargs 反射生成 --flag），不用人工维护两份。监控像<b>汽车仪表盘</b>：转速表（num_requests_running）、油表（kv_cache_usage_perc）、里程表（prompt/generation_tokens counter）、百公里油耗（TTFT/ITL histogram）。",
    "EngineArgs 是扁平参数层，字段默认值直接引用 config 类属性；add_cli_args 用 dataclasses.fields 反射生成 argparse 参数（bool→BooleanOptionalAction 自动 --no-xxx，嵌套 dataclass→JSON 解析，Literal→choices）。envs.py 用 lambda 惰性求值 + 服务初始化后缓存（运行期改环境变量无效）。指标经 PrometheusStatLogger 暴露为 vllm:* 系列，/metrics 端点挂载。",
    [
        P_("<b>参数流水线</b>：CLI --flag → EngineArgs（扁平）→ create_engine_config → 各 config dataclass → VllmConfig 聚合 → 引擎/worker。dataclass 字段 docstring 就是 --help 文本。"),
        P_("<b>真实默认值在哪</b>：max_num_seqs/max_num_batched_tokens 的 dataclass 默认仅供测试，真实默认在 create_engine_config 按显存/设备名/usage context 决定（≥160GB→16384/1024；H100 级 serve 8192/1024；其他 serve 2048/256）。"),
        note("comment", "A100 特意排除大 batch 默认，注释原话：<i>\"Setting large max_num_batched_tokens for A100 reduces throughput, see PR #17885\"</i>（arg_utils.py:3064-3066）"),
        P_("<b>环境变量机制</b>：environment_variables dict 全是 lambda，模块 __getattr__ 按名求值；服务初始化后 enable_envs_cache() 缓存——之后 export 改环境变量无效。"),
        P_("<b>关键指标</b>：vllm:num_requests_running/waiting（gauge）、vllm:kv_cache_usage_perc（KV 使用率）、vllm:num_preemptions（抢占计数）、vllm:prefix_cache_queries/hits（命中率）、vllm:time_to_first_token_seconds / inter_token_latency_seconds（histogram）。"),
        note("warn", "旧指标名 vllm:gpu_cache_usage_perc 已改为 vllm:kv_cache_usage_perc——Grafana 面板照旧名写 PromQL 会拿到空数据。"),
        P_("<b>运维端点</b>：/health（引擎死→503）、/health_generate（生成探活）、/load、/version；dev 端点 /sleep /wake_up /reset_prefix_cache /collective_rpc 需 VLLM_SERVER_DEV_MODE=1。"),
        P_("<b>graceful shutdown</b>：SIGTERM/SIGINT → shutdown_timeout（默认 0）给在途请求留时间 → 依次关 API server/引擎/coordinator。"),
    ],
    [
        f(L("pyproject.toml", 43, "vllm ="), "CLI 入口注册"),
        f(R("vllm/engine/arg_utils.py:EngineArgs"), "扁平参数层（默认值引用 config 类属性）"),
        f(R("vllm/engine/arg_utils.py:get_kwargs"), "dataclass→argparse 反射生成"),
        f(R("vllm/engine/arg_utils.py:create_engine_config"), "组装 VllmConfig + 真实默认值决策"),
        f(L("vllm/envs.py", 2544, "def enable_envs_cache"), "环境变量缓存（运行期不可改）"),
        f(R("vllm/v1/metrics/loggers.py:PrometheusStatLogger"), "Prometheus 指标定义"),
        f(L("vllm/entrypoints/serve/instrumentator/metrics.py", 78, "/metrics"), "/metrics 挂载"),
        f(L("vllm/entrypoints/serve/instrumentator/health.py", 20, "/health"), "健康检查"),
    ],
    [
        p("--gpu-memory-utilization", "None→0.92/1.0", "最常调的显存参数；注意当前默认不是 0.9", P("CacheConfig", "gpu_memory_utilization")),
        p("--max-model-len", "None→模型 config", "支持 8k/2m 人类可读和 auto（按显存适配）", P("ModelConfig", "max_model_len")),
        p("--dtype", "auto", "auto 不总是 bf16：fp32/fp16 模型→fp16，bf16 模型→bf16", P("ModelConfig", "dtype")),
        p("--disable-log-stats", "false", "LLM 离线类强制 true", L("vllm/engine/arg_utils.py", 615, "disable_log_stats")),
        p("VLLM_LOGGING_LEVEL", "INFO", "DEBUG 看调度细节", EV("VLLM_LOGGING_LEVEL")),
        p("VLLM_TRACE_FUNCTION", "0", "sys.settrace 记录每个函数调用，专治 hang/崩溃（极慢）", EV("VLLM_TRACE_FUNCTION")),
    ],
    [
        "vllm serve model → FlexibleArgumentParser → EngineArgs.from_cli_args",
        "create_engine_config：按硬件定真实默认 → 各 config dataclass → VllmConfig",
        "VllmConfig 下发：前端持 model/scheduler 视图，引擎持全量，worker 持 parallel/cache 视图",
        "运行：SchedulerStats/IterationStats 每步产出 → StatLoggerManager → LoggingStatLogger（控制台）+ PrometheusStatLogger（/metrics）",
        "排障：/health 探活 → VLLM_LOGGING_LEVEL=DEBUG → --profiler-config 开 torch profiler → /start_profile /stop_profile",
    ],
    [
        P_("<b>为什么反射生成 CLI？</b>几百个参数手写 argparse 必然和 config 漂移。dataclass 字段类型+docstring 是唯一事实来源，--help、默认值、类型校验全自动同步。bool 字段自动生成 --no-xxx 反向开关。"),
        P_("<b>为什么环境变量初始化后缓存？</b>运行期改环境变量会让编译缓存 key、平台检测等失效，产生不一致。注释明说：服务初始化后不应再改。要改就重启。"),
        P_("<b>为什么指标名带 vllm: 前缀？</b>Prometheus 命名空间隔离，多实例用 model_name+engine 标签区分。DP 多 API server 时自动建 multiprocess collector 目录聚合。"),
    ],
    [
        pit("「--dtype auto 总是 bf16」",
            "fp32 模型 downcast 到平台首选（通常 fp16），fp16 保持 fp16，bf16 保持 bf16。注释原话写在 ModelConfig.dtype docstring。",
            L("vllm/config/model.py", 2708, "_resolve_auto_dtype")),
        pit("「服务起来后 export 环境变量能调行为」",
            "enable_envs_cache() 后全部缓存，运行期改无效。",
            L("vllm/envs.py", 2544, "def enable_envs_cache")),
        pit("「指标叫 vllm:gpu_cache_usage_perc」",
            "当前名 vllm:kv_cache_usage_perc。旧名 grep 无匹配。",
            L("vllm/v1/metrics/loggers.py", 634, "vllm:kv_cache_usage_perc")),
        pit("「VLLM_TORCH_PROFILER_DIR 开 profiler」",
            "该环境变量已删除。用 --profiler-config '{\"profiler\":\"torch\",\"torch_profiler_dir\":\"/path\"}'，否则 /start_profile 路由不注册。",
            L("vllm/config/profiler.py", 66, "class ProfilerConfig")),
    ],
)

# ============================================================
# 模块 9 · 构建、测试与调试
# ============================================================
m9 = module(
    "m9", "BUILD & DEBUG", "构建、测试与调试手段",
    "不改源码也要懂构建：知道 wheel 里的 .so 怎么来的、CUDA arch 怎么定的、测试怎么跑、hang 了怎么查。这一节是「出问题时该看哪里」的地图。",
    "构建像<b>预制菜工厂</b>：C++/CUDA kernel 是中央厨房预制好的料理包（预编译 wheel 的 .so），Python 代码是门店现炒的部分。只改 Python 时用 VLLM_USE_PRECOMPILED 直接拿料理包，不用自己开火编译 CUDA（省 30-60 分钟）。调试像<b>行车记录仪</b>：VLLM_TRACE_FUNCTION 记录每个函数调用（治 hang），torch profiler 记录每个 kernel 耗时（治慢）。",
    "setup.py 驱动 CMake 编译 CUDA/C++ 扩展；CUDA arch 按 nvcc 版本分档（12.8+ 支持 Blackwell sm100/120）；VLLM_USE_PRECOMPILED 从 wheels.vllm.ai 下载 nightly wheel 抽取 .so 跳过编译。测试用 pytest 按域拆分（tests/v1、tests/kernels、tests/distributed 等），标记 slow_test/core_model/optional。调试三件套：VLLM_LOGGING_LEVEL、VLLM_TRACE_FUNCTION（sys.settrace）、ProfilerConfig（torch/cuda/proton）。",
    [
        P_("<b>构建入口</b>：setup.py cmake_build_ext → CMakeLists.txt。VLLM_TARGET_DEVICE 默认 cuda；MAX_JOBS 控制并行度，且除以 nvcc_threads 防内存爆。"),
        P_("<b>CUDA arch 分档</b>：nvcc≥13.4 → 7.5~12.0 全档；≥12.8 → 含 sm100/120（Blackwell）；更旧 → 7.0~9.0。用户 TORCH_CUDA_ARCH_LIST 与支持集求交，交集为空直接 FATAL_ERROR。"),
        P_("<b>预编译 wheel</b>：VLLM_USE_PRECOMPILED=1（或设 VLLM_PRECOMPILED_WHEEL_LOCATION）→ 找 main 分支基点 commit → 从 wheels.vllm.ai/{commit}/ 下载 wheel 抽 .so。只改 Python 时免编译 CUDA。"),
        P_("<b>测试组织</b>：tests/ 按域拆分；pytest 标记 core_model（每 PR 跑）、slow_test、optional（需 --optional）、distributed。CI 用 .buildkite 流水线。"),
        P_("<b>调试三件套</b>：VLLM_LOGGING_LEVEL=DEBUG 看调度日志；VLLM_TRACE_FUNCTION=1 在 /tmp 按 pid/thread 写函数调用 trace（注释：专治 hang/crash，会极慢）；--profiler-config 开 torch profiler + /start_profile /stop_profile 端点。"),
        P_("<b>collect-env</b>：vllm collect-env 收集 torch/CUDA/driver/GPU 型号 + 全部 VLLM_* 环境变量——提 issue 标配。另有 stack-dump watchdog（WatchdogConfig）自动 dump 卡死线程栈。"),
    ],
    [
        f(L("setup.py", 208, "class cmake_build_ext"), "CMake 构建驱动"),
        f(L("CMakeLists.txt", 123, "CUDA_SUPPORTED_ARCHS"), "CUDA arch 分档"),
        f(L("setup.py", 478, "precompiled"), "预编译 wheel 跳过编译"),
        f(L("vllm/envs.py", 697, "VLLM_USE_PRECOMPILED"), "预编译开关定义"),
        f(L("vllm/logger.py", 421, "settrace"), "函数级 trace（治 hang）"),
        f(L("vllm/profiler/wrapper.py", 228, "class TorchProfilerWrapper"), "torch profiler 包装"),
        f(L("vllm/collect_env.py", 1062, "def main"), "环境收集"),
        f(L("pyproject.toml", 171, "markers"), "pytest 标记"),
    ],
    [
        p("VLLM_USE_PRECOMPILED", "None(关)", "只改 Python 时设 1 免编译 CUDA", EV("VLLM_USE_PRECOMPILED")),
        p("MAX_JOBS", "自动", "编译并行度；内存小就调低", L("setup.py", 215, "def compute_num_jobs")),
        p("TORCH_CUDA_ARCH_LIST", "自动按 nvcc", "指定目标 arch；与支持集求交", L("CMakeLists.txt", 241, "TORCH_CUDA_ARCH_LIST")),
        p("VLLM_TRACE_FUNCTION", "0", "函数级 trace，专治 hang（极慢，别在生产开）", EV("VLLM_TRACE_FUNCTION")),
        p("--profiler-config", "None", "torch/cuda/proton 三种 profiler", P("ProfilerConfig", "profiler")),
    ],
    [
        "pip install -e . → setup.py → CMake 配置（arch 求交）→ nvcc 编译 csrc → .so 装入 vllm/",
        "或 VLLM_USE_PRECOMPILED=1 → 下载 nightly wheel → 抽 .so → 跳过编译",
        "测试：pytest tests/v1/core -m core_model → conftest fixtures 起引擎 → 断言",
        "hang 排障：VLLM_TRACE_FUNCTION=1 复现 → /tmp 下 trace 日志看最后调用 → 定位卡点",
        "慢排障：--profiler-config torch → /start_profile → 跑负载 → /stop_profile → tensorboard 看 kernel 耗时",
    ],
    [
        P_("<b>为什么预编译 wheel 按 commit 找？</b>C++ ABI 随代码变，nightly wheel 与 main 分支 commit 一一对应。找基点 commit 保证 .so 与 Python 代码匹配；找不到就报错让你指定 VLLM_PRECOMPILED_WHEEL_COMMIT。"),
        P_("<b>为什么 arch 求交而不是直接用用户的？</b>用户可能写了源码不支持的 arch（如 sm_121 但 nvcc 12.4），直接编会失败。求交+明确报错比编到一半失败友好。"),
        P_("<b>为什么 trace 用 sys.settrace 不用 profiler？</b>hang 时进程卡死，profiler 采不到「正在执行什么」；settrace 逐函数写日志，崩溃后看最后几行就知道卡在哪。两者互补。"),
    ],
    [
        pit("「改 Python 也要重编 CUDA」",
            "VLLM_USE_PRECOMPILED=1 直接拿 nightly .so，只装 Python 部分。",
            L("setup.py", 478, "precompiled")),
        pit("「VLLM_TORCH_PROFILER_DIR 还能用」",
            "已删除，改用 --profiler-config。",
            L("vllm/config/profiler.py", 66, "class ProfilerConfig")),
    ],
)

MODULES = [m1, m2, m3, m4, m5, m6, m7, m8, m9]

# ============================================================
# 参数手册：策展 + 筛选标准
# ============================================================
CRITERIA = [
    dict(k="影响大（I=3）", x="改错直接 OOM / 吞吐腰斩 / 结果错误：显存预算、批容量、并行度、精度类"),
    dict(k="常调（F=3）", x="部署调优高频旋钮：max_model_len、max_num_seqs、gpu_memory_utilization、tp、prefix caching"),
    dict(k="易误解（T）", x="语义和直觉/旧博客不一致：默认值已变、参数已删除、名字相似含义不同、开关有隐藏前提"),
]

def cp(n, d, x, c, I, F, T, loc):
    return dict(n=n, d=d, x=x, c=c, I=I, F=F, T=T, loc=loc)

PARAMS = [
    cp("--gpu-memory-utilization", "None→0.92/1.0", "按<b>总显存</b>计的非 KV 预算比例。当前默认不是 0.9：extensible KV cache（CUDA/ROCm 默认开）时为 1.0，否则 0.92。调低=从 KV cache 嘴里抢显存，并发能力直接下降。", "CacheConfig", 3, 3, True, P("CacheConfig", "gpu_memory_utilization")),
    cp("--block-size", "None→64", "KV block 的 token 数。旧博客说 16，当前 DEFAULT_BLOCK_SIZE=64。attention 后端可再调整（FA 支持 16 的倍数）。影响碎片率与 hash 粒度。", "CacheConfig", 3, 2, True, P("CacheConfig", "block_size")),
    cp("--max-model-len", "None→模型 config", "上下文上限。支持 8k/2m 人类可读写法和 auto（按显存适配）。设太大→KV 块不够→抢占频繁；设太小→长请求被拒。", "ModelConfig", 3, 3, False, P("ModelConfig", "max_model_len")),
    cp("--max-num-seqs", "128(测试)→256/1024", "running 队列上限=最大并发请求。dataclass 默认 128 仅供测试（注释明说）；运行时按显存/设备定：≥70GB 非 A100→1024，其他 256。", "SchedulerConfig", 3, 3, True, P("SchedulerConfig", "max_num_seqs")),
    cp("--max-num-batched-tokens", "2048(测试)→2048~16384", "每步 token 预算。运行默认：≥160GB→16384；H100/H200 serve 8192；其他 serve 2048。调大吞吐高但 TTFT 抖动大；A100 特意排除大默认（PR #17885）。", "SchedulerConfig", 3, 3, True, P("SchedulerConfig", "max_num_batched_tokens")),
    cp("--enable-prefix-caching / --no-...", "true", "默认开！共享系统提示词/多轮对话收益巨大。命中=引用计数+1 零拷贝。encoder-decoder 等模型自动关。", "CacheConfig", 3, 2, True, P("CacheConfig", "enable_prefix_caching")),
    cp("--enable-chunked-prefill", "true", "长 prompt 切块与 decode 混批。关掉则长 prompt 独占批次，decode 请求 TTFT 抖动。encoder-decoder 强制关。", "SchedulerConfig", 3, 2, False, P("SchedulerConfig", "enable_chunked_prefill")),
    cp("--tensor-parallel-size / -tp", "1", "TP 份数。>1 时起 worker 子进程，NCCL allreduce。单机 NVLink 内收益好；跨机 PCIe 慎用。", "ParallelConfig", 3, 3, False, P("ParallelConfig", "tensor_parallel_size")),
    cp("--pipeline-parallel-size", "1", "PP 份数。跨机扩显存用；引入 bubble，需要 micro-batch 填充。", "ParallelConfig", 3, 2, False, P("ParallelConfig", "pipeline_parallel_size")),
    cp("--data-parallel-size / -dp", "1", "DP 份数=独立引擎数。MoE 模型 DP 是 lockstep（每步 allreduce 同步）；非 MoE 完全独立。", "ParallelConfig", 3, 2, True, P("ParallelConfig", "data_parallel_size")),
    cp("--dtype", "auto", "auto 不总是 bf16：fp32/fp16 模型→fp16，bf16 模型→bf16。显式 fp16/bf16/fp32 覆盖。", "ModelConfig", 3, 2, True, P("ModelConfig", "dtype")),
    cp("--kv-cache-dtype", "auto", "KV 精度。fp8 省一半 KV 显存=并发翻倍，精度略降。auto=跟模型 dtype。", "CacheConfig", 3, 2, False, P("CacheConfig", "cache_dtype")),
    cp("--enforce-eager", "false", "关 torch.compile + 关 CUDA graph，完整 eager 回退。调试用；性能显著下降，不是「只关图」。", "ModelConfig", 3, 2, True, P("ModelConfig", "enforce_eager")),
    cp("-O / --optimization-level", "O2", "O0 无编译；O1 PIECEWISE；O2 FULL_AND_PIECEWISE（默认）；O3 更激进融合。", "VllmConfig", 3, 2, False, L("vllm/config/vllm.py", 541, "optimization_level")),
    cp("--scheduling-policy", "fcfs", "可选 priority：请求带 priority 字段（数值小优先），抢占牺牲者优先级最低者。", "SchedulerConfig", 2, 2, False, P("SchedulerConfig", "policy")),
    cp("--long-prefill-token-threshold", "0(禁用)", "单请求 prefill chunk 上限，防长 prompt 饿死 decode。系统只有一个请求时不生效。", "SchedulerConfig", 2, 2, False, P("SchedulerConfig", "long_prefill_token_threshold")),
    cp("--async-scheduling", "None→true(有条件)", "默认开：占位 token 预支下一步调度，藏住 host 延迟。pooling/不支持 executor 自动关。", "SchedulerConfig", 3, 1, True, P("SchedulerConfig", "async_scheduling")),
    cp("--speculative-config", "None(关)", "投机解码。{\"method\":\"ngram\",\"num_speculative_tokens\":5} 零成本开启；eagle 需 draft 模型。", "VllmConfig", 3, 2, False, L("vllm/config/vllm.py", 486, "speculative_config")),
    cp("--kv-offloading-size", "None(关)", "CPU offload GiB 数。设了才创建 KVTransferConfig；走 connector 框架，不是抢占 swap。", "CacheConfig", 2, 1, True, P("CacheConfig", "kv_offloading_size")),
    cp("--swap-space", "已删除", "V0 概念，当前源码 grep 无此参数。V1 抢占=重算。还在传这个参数的启动脚本该清理了。", "已移除", 2, 1, True, L("vllm/v1/core/sched/scheduler.py", 1979, "num_computed_tokens = 0")),
    cp("--attention-backend", "None(auto)", "显式指定 FA/FLASHINFER/TRITON 等。旧 VLLM_ATTENTION_BACKEND 环境变量已删除。", "AttentionConfig", 2, 2, True, P("AttentionConfig", "backend")),
    cp("--distributed-executor-backend", "None→uni/mp/ray", "world_size=1→uni；>1 单机→mp；Ray placement group 内→ray。不是「默认 ray」。", "ParallelConfig", 2, 1, True, P("ParallelConfig", "distributed_executor_backend")),
    cp("--api-server-count / -asc", "None→DP size", "多 API server 共享同一组引擎（launcher 统一 spawn），不是每 server 一份引擎。", "CLI", 2, 1, True, L("vllm/entrypoints/cli/serve.py", 126, "data_parallel_size")),
    cp("--served-model-name", "None→model 路径", "对外模型名，也是 Prometheus model_name 标签。多别名逗号分隔。", "ModelConfig", 1, 3, False, P("ModelConfig", "served_model_name")),
    cp("--seed", "0", "采样随机种子。0 不是「随机」，是固定种子 0；要真随机设 None。", "ModelConfig", 2, 2, True, P("ModelConfig", "seed")),
    cp("--cpu-offload-gb", "0", "权重 CPU offload（UVA），不是 KV offload。显存不够放权重时的降级手段，慢。", "UVAOffloadConfig", 2, 1, True, P("UVAOffloadConfig", "cpu_offload_gb")),
    cp("--enable-sleep-mode", "false", "sleep/wake_up 前提之一，还需 VLLM_SERVER_DEV_MODE=1。RLHF 场景用。", "ModelConfig", 2, 1, True, P("ModelConfig", "enable_sleep_mode")),
    cp("--num-gpu-blocks-override", "None", "注释说用于测试抢占。生产设错→KV 容量与真实显存不符→OOM 或浪费。", "CacheConfig", 2, 1, True, P("CacheConfig", "num_gpu_blocks_override")),
    cp("--stream-interval", "1", "攒 N 个 token 再流式发送。调大省 host 开销但流式变「顿」。", "SchedulerConfig", 1, 2, False, L("vllm/config/scheduler.py", 313, "stream_interval")),
    cp("--disable-log-stats", "false", "关周期统计日志。LLM 离线类强制 true。", "EngineArgs", 1, 2, False, L("vllm/engine/arg_utils.py", 615, "disable_log_stats")),
]

# ============================================================
# 术语表
# ============================================================
GLOSSARY = [
    dict(en="KV Cache", cn="键值缓存", x="Transformer 注意力层为已算 token 缓存的 Key/Value 张量，避免重复计算。vLLM 管理的核心显存资源。"),
    dict(en="PagedAttention", cn="分页注意力", x="把 KV cache 按固定大小 block 分页管理，逻辑连续物理离散，block table 寻址。vLLM 的招牌创新。"),
    dict(en="Block / Page", cn="KV 块", x="KV cache 分配单位，默认 64 个 token 的 KV。block_id 只是元数据编号，显存启动时一次性分配。"),
    dict(en="Block Table", cn="块表", x="每请求的逻辑块号→物理块号映射表，相当于 OS 页表。GPU kernel 靠它寻址。"),
    dict(en="Prefix Caching", cn="前缀缓存", x="相同前缀（系统提示词/多轮历史）的 KV 块跨请求共享：链式 hash 标识内容，命中加引用计数，零拷贝。"),
    dict(en="Continuous Batching", cn="连续批处理", x="每步动态组批：完成的请求立即离开，新请求立即加入，不等整批结束。V1 统一为 token 追赶模型。"),
    dict(en="Chunked Prefill", cn="分块预填充", x="长 prompt 的 prefill 切成多步，与 decode 混批，避免长请求独占 GPU 饿死 others。"),
    dict(en="Prefill", cn="预填充", x="处理输入 prompt 的阶段：一次算所有 prompt token 的 KV。compute-bound。"),
    dict(en="Decode", cn="解码", x="逐 token 生成阶段：每步每请求算 1 个新 token。memory-bound。"),
    dict(en="TTFT", cn="首 token 延迟", x="Time To First Token：请求到达到第一个 token 返回。主要受 prefill 长度与排队影响。"),
    dict(en="ITL / TPOT", cn="token 间延迟", x="Inter-Token Latency / Time Per Output Token：相邻 token 的间隔。decode 步时间决定。"),
    dict(en="EngineCore", cn="引擎核心进程", x="V1 的引擎进程：Scheduler + busy loop + executor。与 API server 进程经 ZMQ 通信。"),
    dict(en="Scheduler", cn="调度器", x="每步决定谁算多少 token、分配哪些 KV 块、显存不够抢占谁。FCFS/PRIORITY 策略。"),
    dict(en="Preemption", cn="抢占", x="KV 块不足时牺牲 running 请求：释放块、清零进度、回 waiting 队首重算。V1 无 swap。"),
    dict(en="Token Budget", cn="token 预算", x="max_num_batched_tokens：每步最多算多少 token。running 优先贪心分配。"),
    dict(en="CUDA Graph", cn="CUDA 图", x="把一次完整 GPU 操作序列录下来回放，省掉逐 kernel launch 的 CPU 开销。decode 均匀批收益大。"),
    dict(en="PIECEWISE Graph", cn="分段图", x="attention 切出图外、其余部分编译成图的模式。混合批（prefill+decode）用。"),
    dict(en="torch.compile / Inductor", cn="图编译", x="Dynamo 抓 FX 图 → vLLM 自定义 backend 切图 → Inductor 编译子图 + fusion pass。"),
    dict(en="Async Scheduling", cn="异步调度", x="不等 GPU 采样结果就用占位 token 调度下一步，host 工作与 GPU 执行重叠。默认开。"),
    dict(en="Speculative Decoding", cn="投机解码", x="小 draft 模型/ngram 先猜 K 个 token，大模型一次前向验证，猜对白赚。默认关。"),
    dict(en="Tensor Parallel (TP)", cn="张量并行", x="单层权重切到多卡，每层 allreduce 聚合。通信频繁，适合 NVLink 单机。"),
    dict(en="Pipeline Parallel (PP)", cn="流水线并行", x="按层切到多卡，激活逐 stage 传递。有 bubble，跨机扩显存用。"),
    dict(en="Data Parallel (DP)", cn="数据并行", x="多个独立引擎各服务不同请求。MoE 模型 DP 需 lockstep 同步。"),
    dict(en="ZMQ / ZeroMQ", cn="消息队列库", x="前端↔引擎的 IPC：ROUTER/DEALER 请求 + PULL/PUSH 输出，本机 ipc:// Unix socket。"),
    dict(en="msgspec / msgpack", cn="序列化", x="内部协议编码：Struct(array_like) 紧凑数组，大 tensor 零拷贝多 frame。"),
    dict(en="MessageQueue / ShmRingBuffer", cn="共享内存环形队列", x="executor→worker 的控制面广播通道。POSIX shm，忙时自旋闲时 ZMQ 唤醒。"),
    dict(en="NCCL", cn="GPU 集合通信库", x="TP allreduce/allgather 的数据面。NVLink/PCIe P2P，小消息有 custom allreduce 抄近路。"),
    dict(en="FlashAttention", cn="闪存注意力", x="IO-aware attention kernel：tiling 减少 HBM 读写。vLLM 用其 varlen 接口 + block_table 支持分页 KV。"),
    dict(en="slot_mapping", cn="槽位映射", x="每个 token 的 KV 写入物理位置 = block_number*block_size+offset。Triton kernel 批量计算。"),
    dict(en="Watermark", cn="水位线", x="准入时保留的空闲块比例，防抢占抖动。默认 0。"),
    dict(en="gpu_memory_utilization", cn="显存利用率", x="非 KV 预算占总显存比例。当前默认 0.92/1.0（不是 0.9）。"),
    dict(en="Extensible KV Cache", cn="可扩展 KV 缓存", x="CUDA/ROCm 默认开的 KV 显存管理模式，util 解析为 1.0，用 cumem allocator 动态扩展。"),
    dict(en="KV Offloading", cn="KV 卸载", x="GPU 块驱逐前存 CPU，miss 时异步拉回。connector 框架，默认关，不是抢占 swap。"),
    dict(en="Sliding Window Attention", cn="滑动窗口注意力", x="只保留窗口内 KV 块，O(window) 显存。窗口外块用 null block 占位并释放。"),
    dict(en="null block", cn="空块", x="block_id=0 永久征用，给窗口外位置占位，kernel 读到即跳过。"),
    dict(en="CoW (Copy-on-Write)", cn="写时复制", x="sub-block 部分命中的共享尾块要继续写入时，重定向私有块+一次块拷贝。前缀缓存唯一复制场景。"),
    dict(en="SSE", cn="服务器推送事件", x="Server-Sent Events：stream=true 时的 HTTP 流式格式 data: {...}\\n\\n。"),
    dict(en="Prometheus", cn="监控系统", x="/metrics 端点暴露 vllm:* 指标：running/waiting、kv_cache_usage_perc、TTFT/ITL histogram。"),
    dict(en="VLLM_USE_PRECOMPILED", cn="预编译开关", x="设 1 从 wheels.vllm.ai 下载 nightly .so，只改 Python 时免编译 CUDA。"),
]

# ============================================================
# 自检清单
# ============================================================
def ck(i, c, loc, n): return dict(i=i, c=c, loc=loc, n=n)

CHECKLIST = [
    ck("最小拓扑 = API server + EngineCore 两进程", "源码支撑", R("vllm/v1/engine/utils.py:CoreEngineProcManager"), "context.Process spawn EngineCoreProc"),
    ck("引擎进程 = 1 主线程 + 2 ZMQ IO 线程", "源码支撑", L("vllm/v1/engine/core.py", 1484, "Background Threads"), "IO 线程与 GPU 重叠的动机有注释原话"),
    ck("前端↔引擎 = ZMQ + msgspec msgpack，本机 ipc://", "源码支撑", L("vllm/utils/network_utils.py", 175, "def get_open_zmq_ipc_path"), "ROUTER/DEALER + PULL/PUSH 配对已核对"),
    ck("TP=1 无独立 worker 进程（UniProcExecutor 内嵌）", "源码支撑", R("vllm/v1/executor/uniproc_executor.py:UniProcExecutor"), "同进程函数调用"),
    ck("executor→worker 控制面 = 共享内存 MessageQueue", "源码支撑", L("vllm/v1/executor/multiproc_executor.py", 204, "rpc_broadcast_mq"), "ZMQ 仅空闲唤醒有注释原话"),
    ck("TP 张量通信 = NCCL/custom allreduce", "源码支撑", L("vllm/distributed/device_communicators/cuda_communicator.py", 399, "all_reduce"), "dispatch 顺序已核对"),
    ck("tokenize/detokenize 都在 API server 进程", "源码支撑", L("vllm/v1/engine/output_processor.py", 861, "detokenizer.update"), "stop string 命中回发 ABORT 佐证"),
    ck("调度器无 prefill/decode 阶段之分", "注释说明", L("vllm/v1/core/sched/scheduler.py", 747, "no \"decoding phase\""), "schedule() 开头注释原话"),
    ck("chunked prefill = num_new_tokens 截断", "源码支撑", R("vllm/v1/core/sched/scheduler.py:schedule"), "min(待算, 预算) 逻辑已核对"),
    ck("V1 抢占 = 释放块+清零+回 waiting 队首重算", "源码支撑", R("vllm/v1/core/sched/scheduler.py:_preempt_request"), "num_computed_tokens=0 在 scheduler.py:1979"),
    ck("swap_space 参数已从源码删除", "源码支撑", "全库 grep", "vllm/ 下无匹配，仅 docs/recipes 残留"),
    ck("KV 显存启动时一次性分配，调度只操作元数据", "源码支撑", R("vllm/v1/core/block_pool.py:BlockPool"), "initialize_from_config 分配；驱逐=清 hash"),
    ck("前缀缓存命中 = touch 加引用零拷贝", "源码支撑", R("vllm/v1/core/block_pool.py:touch"), "ref_cnt+1 + O(1) 摘除 free 队列"),
    ck("块 hash = 链式（父hash+token+extra keys）", "源码支撑", R("vllm/v1/core/kv_cache_utils.py:hash_block_tokens"), "extra keys 含 LoRA/多模态/cache_salt"),
    ck("全命中也要重算最后一个 token", "注释说明", L("vllm/v1/core/kv_cache_manager.py", 345, "recompute the last token"), "注释原话"),
    ck("block_size 默认 64（非 16）", "源码支撑", L("vllm/config/cache.py", 185, "DEFAULT_BLOCK_SIZE"), "ClassVar 常量"),
    ck("gpu_memory_utilization 默认 0.92/1.0（非 0.9）", "源码支撑", L("vllm/config/cache.py", 494, "resolved_gpu_memory_utilization"), "extensible KV cache 时 1.0"),
    ck("KV 显存公式 = total×util − 非KV − cudagraph", "源码支撑", L("vllm/v1/worker/gpu_worker.py", 819, "available_kv_cache_memory"), "三行减法已核对"),
    ck("num_blocks = available // bytes_per_block", "源码支撑", L("vllm/v1/core/kv_cache_planning.py", 1459, "num_blocks"), "多 rank 取 min"),
    ck("free 队列 = 手写 O(1) 双向链表 LRU", "源码支撑", R("vllm/v1/core/kv_cache_utils.py:FreeKVCacheBlockQueue"), "中间摘除 O(1) 有注释"),
    ck("尾块先驱逐（同批释放）", "注释说明", L("vllm/v1/core/kv_cache_utils.py", 259, "LRU"), "驱逐序注释 + reversed() 调用佐证"),
    ck("slot = block_number*block_size + offset", "源码支撑", L("vllm/v1/worker/gpu/block_table.py", 427, "slot_ids"), "Triton kernel 行"),
    ck("CUDA decode 走 FA varlen + block_table", "源码支撑", L("vllm/v1/attention/backends/flash_attn.py", 1560, "block_table=block_table"), "FA4 调用点"),
    ck("csrc/attention/attention_kernels.cu 已删除", "源码支撑", "find 全仓", "经典 kernel 仅存 csrc/rocm/attention_kernels.cuh"),
    ck("默认 cudagraph = FULL_AND_PIECEWISE（-O2）", "源码支撑", L("vllm/config/vllm.py", 366, "FULL_AND_PIECEWISE"), "OPTIMIZATION_LEVEL_02 字典"),
    ck("CUDA graph 回放靠地址不变+内容重填", "注释说明", L("vllm/v1/worker/gpu/block_table.py", 228, "persistent tensor"), "注释原话"),
    ck("torch.compile 按 attention 算子切图", "源码支撑", R("vllm/compilation/backends.py:split_graph"), "splitting_ops 默认 _attention_ops"),
    ck("fusion pass = norm/量化/通信融合，非替换 attention", "源码支撑", L("vllm/compilation/passes/pass_manager.py", 96, "class PostGradPassManager"), "passes/fusion/ 目录实有文件"),
    ck("async scheduling 默认开（有条件）", "源码支撑", L("vllm/config/vllm.py", 1914, "async_scheduling = True"), "占位 token 机制在 AsyncScheduler"),
    ck("执行/采样拆两个 RPC", "源码支撑", R("vllm/v1/engine/core.py:step"), "execute_model non_block + sample_tokens"),
    ck("投机解码默认关", "源码支撑", L("vllm/config/vllm.py", 486, "speculative_config"), "None 默认"),
    ck("max_num_seqs/batched_tokens 运行默认按硬件定", "源码支撑", L("vllm/engine/arg_utils.py", 3067, "160 * GiB_bytes"), "dataclass 默认仅测试有注释"),
    ck("CLI 参数从 config dataclass 反射生成", "源码支撑", R("vllm/engine/arg_utils.py:get_kwargs"), "dataclasses.fields + 类型注解"),
    ck("环境变量初始化后缓存，运行期改无效", "注释说明", L("vllm/envs.py", 2544, "def enable_envs_cache"), "注释原话"),
    ck("指标名 vllm:kv_cache_usage_perc（旧 gpu_cache 名已删）", "源码支撑", L("vllm/v1/metrics/loggers.py", 634, "vllm:kv_cache_usage_perc"), "全目录 grep 旧名无匹配"),
    ck("dev 端点需 VLLM_SERVER_DEV_MODE=1", "源码支撑", L("vllm/entrypoints/launchers/api_server/routers.py", 46, "VLLM_SERVER_DEV_MODE"), "注册时打印安全警告"),
    ck("VLLM_TORCH_PROFILER_DIR 已删除，改 --profiler-config", "源码支撑", "全仓 grep", "ProfilerConfig 取代"),
    ck("VLLM_ATTENTION_BACKEND 已删除，改 --attention-backend", "源码支撑", "envs.py grep", "AttentionConfig.backend 取代"),
    ck("api_server.py 是弃用壳", "注释说明", L("vllm/entrypoints/openai/api_server.py", 25, "deprecated"), "v0.37.0 删除警告"),
    ck("VLLM_USE_PRECOMPILED 从 wheels.vllm.ai 抽 .so", "源码支撑", L("setup.py", 544, "wheels.vllm.ai"), "按基点 commit 找 nightly"),
    ck("MoE DP lockstep：空闲 rank 跑 dummy batch", "源码支撑", L("vllm/v1/engine/core.py", 2949, "execute_dummy_batch"), "DPEngineCoreProc busy loop"),
    ck("DP 负载均衡打分 = max(inflight, waiting+running)+KV 惩罚", "源码支撑", L("vllm/v1/engine/core_client.py", 1887, "score"), "DPLBAsyncMPClient"),
    ck("「分页」类比 OS 页表的准确性", "推断", R("vllm/v1/worker/gpu/block_table.py:compute_slot_mappings"), "源码无 OS 类比字样，由寻址结构推出"),
    ck("尾块先驱逐是为保留公共前缀命中率", "推断", L("vllm/v1/core/kv_cache_utils.py", 259, "LRU"), "驱逐序有注释，动机由链式 hash 性质推出"),
    ck("拆进程是为避开 GIL 争抢", "推断", L("vllm/v1/engine/core.py", 1485, "GIL"), "IO 线程动机有注释；进程级拆分动机源码未明说"),
    ck("V1 抢占选重算是赌前缀缓存兜底", "推断", R("vllm/v1/core/sched/scheduler.py:_preempt_request"), "重算路径明确；「赌前缀命中」动机源码未明说"),
    ck("Rust 前端的性能收益数据", "未确认", "vllm/entrypoints/cli/serve.py", "本课程未 benchmark，不引用任何性能数字"),
    ck("extensible KV cache 的 cumem allocator 内部细节", "未确认", "vllm/device_allocator/", "本课程只确认其影响 util 默认值，分配器内部未逐行核对"),
    ck("DP coordinator wave 协议的完整消息序列", "未确认", "vllm/v1/engine/coordinator.py", "只确认 XPUB/XSUB 与 START_DP_WAVE，完整时序未展开"),
    ck("FlashInfer 后端内部 kernel 实现", "未确认", "flashinfer 外部包", "vLLM 侧调用点已核对，kernel 在外部仓库"),
]

# ============================================================
# 装配
# ============================================================
STRUCT_NOTES = {
    "KVCacheBlock": "block 元数据：只是编号+引用计数+hash+free 链表指针，不含显存指针。真实 KV 张量在 worker 侧按 block_id 索引。",
    "EngineCoreRequest": "前端→引擎的请求载荷（msgspec.Struct, array_like=True）：token ids + 采样参数 + 多模态 + 块 hash。",
    "EngineCoreOutputs": "引擎→前端的输出载荷：每请求的新 token + 完成原因 + 统计。",
    "NewRequestData": "调度输出里的新请求：全量 block table + token ids（worker 首次见到该请求）。",
    "CachedRequestData": "调度输出里的老请求：只发增量（新块 + 新 token 数），worker 已有状态。",
    "SchedulerOutput": "调度器一步的完整产出：新/老请求数据 + token 数 + spec tokens + encoder 输入 + connector 元数据。",
    "Request": "引擎侧请求状态机：status/num_computed_tokens/block_hashes/输出 token。字段来自 __init__ 签名。",
    "ModelRunnerOutput": "GPU 一步的产出：sampled_token_ids + logprobs + spec 结果 + KV connector 输出。",
}

DATA = dict(
    meta=dict(
        repo="~/git/vllm", commit=M["commit"].split()[0], date=M["commit"].split()[1],
        pyFiles=M["pyFiles"], pyLines=M["pyLines"], cuFiles=M["cuFiles"], cuLines=M["cuLines"],
        symbolCount=sum(1 for v in FACTS["symbols"].values() if v),
        paramCount=len(PARAMS), stepCount=len(STEPS),
        structCount=len(FACTS["structs"]), configCount=len(FACTS["configParams"]),
        envCount=len(FACTS["envVars"]), metricCount=len(FACTS["metrics"]),
        routeCount=len(FACTS["routes"]),
    ),
    modules=MODULES,
    steps=STEPS,
    structs=[dict(cls=s["cls"], loc=s["loc"], doc=s.get("doc", ""),
                  note=STRUCT_NOTES.get(s["cls"], ""), fields=s["fields"]) for s in FACTS["structs"]],
    params=PARAMS,
    criteria=CRITERIA,
    configParams=FACTS["configParams"],
    envVars=FACTS["envVars"],
    metrics=FACTS["metrics"],
    routes=FACTS["routes"],
    kernelLines=FACTS["kernelLines"],
    glossary=GLOSSARY,
    checklist=CHECKLIST,
)

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as fp:
    fp.write("window.VLLM = ")
    json.dump(DATA, fp, ensure_ascii=False, separators=(",", ":"))
    fp.write(";\n")
print(f"data.js written: {len(MODULES)} modules, {len(STEPS)} steps, "
      f"{len(PARAMS)} curated params, {len(DATA['configParams'])} config fields, "
      f"{len(DATA['structs'])} structs, {len(GLOSSARY)} glossary, {len(CHECKLIST)} checklist")