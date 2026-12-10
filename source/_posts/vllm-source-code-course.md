---
title: "vLLM 源码课 · 一个 Prompt 的 15 步接力"
date: 2026-12-08 19:00:00
updated: 2026-12-08 17:59:54
categories:
  - ["源码分析", "AI 基础设施"]
tags:
  - "源码分析"
  - "LLM 推理"
  - "KV Cache"
  - "AI 基础设施"
  - "vLLM"
  - "PagedAttention"
  - "CUDA Graph"
  - "torch.compile"
  - "连续批处理"
comments: true
---

<p>一条 <code>POST /v1/chat/completions</code> 请求，从 curl 到第一个 token 流回来，中间经过了谁的手？vLLM V1 的答案是<strong>两个进程、三条通道</strong>：<strong>API server 进程</strong>（AsyncLLM + AsyncMPClient，asyncio 世界）做 chat template、tokenize、增量 detokenize；<strong>EngineCore 进程</strong>跑 busy loop（收请求→查前缀缓存→分 KV 块→token 预算调度→GPU 前向→采样）；两进程之间 <strong>ZMQ + msgspec msgpack</strong> 传请求与结果，TP worker 之间 scheduler_output 走<strong>共享内存 MessageQueue</strong>、激活 allreduce 走 <strong>NCCL</strong>——三条通道各司其职，谁也不串谁的线。</p>
<p>这份导读面向「会 C 和 Linux 命令行，但没接触过 LLM 推理引擎」的读者，覆盖<strong>源码、原理、运维、优化</strong>四项。基线是 <strong>main（commit <code>f07ca06</code>，2026-12-08）</strong>——V1 架构下旧博客里的一半说法已经失效：自研 paged_attention CUDA kernel 已删、swap_space 参数已移除、执行与采样拆成两个 RPC，本课全部按新源码核对。</p>
<span id="more"></span>

<h2 id="基线"><a href="#基线" class="headerlink" title="基线"></a>基线</h2><table>
<thead>
<tr>
<th>项目</th>
<th>数值</th>
</tr>
</thead>
<tbody><tr>
<td>vLLM</td>
<td><code>~/git/vllm</code> · main · commit <code>f07ca06</code> · <strong>3,872 个 .py &#x2F; 1,532,591 行</strong> + 352 个 .cu &#x2F; 148,173 行</td>
</tr>
<tr>
<td>配置体系</td>
<td><strong>446 个 config 字段</strong> + <strong>350 个环境变量</strong>（脚本 ast 解析，含默认值与 docstring）</td>
</tr>
<tr>
<td>server 路由</td>
<td><strong>39 条</strong> · Prometheus 指标 <strong>43 个</strong></td>
</tr>
<tr>
<td>关键符号</td>
<td><strong>96 个函数&#x2F;类行号</strong>，8 个核心结构体字段表，全部脚本定位、构建期逐条校验</td>
</tr>
</tbody></table>
<p><strong>在线课程</strong>：<a href="/course/vllm/index.html">vLLM 源码课</a>（交互式：两进程三通道可点击架构图、15 步主流程动画（含快慢路径切换）、8 个结构体浏览器、30 个策展参数 + 446 个配置字段 + 350 个环境变量全量表 + 39 条路由 + 43 个指标、39 条术语表、50 条自检清单）</p>
<h2 id="先建立心智模型：一家有中央厨房的连锁店"><a href="#先建立心智模型：一家有中央厨房的连锁店" class="headerlink" title="先建立心智模型：一家有中央厨房的连锁店"></a>先建立心智模型：一家有中央厨房的连锁店</h2><ul>
<li><strong>API server 是门店前台</strong>：接单（HTTP）、把客人的话翻译成标准菜单（chat template + tokenize）、菜好了逐勺端给客人（增量 detokenize + SSE）。客人说「不要了」（stop string 命中），前台要主动打电话给后厨叫停（回发 ABORT）——因为<strong>判停逻辑在前台，不在后厨</strong>。</li>
<li><strong>EngineCore 是中央厨房</strong>：一个 busy loop 管所有订单。V1 调度器眼里<strong>没有 prefill&#x2F;decode 之分</strong>，只有「每个请求算到第几个 token 了」（num_computed_tokens 追赶 num_tokens），一个批次可以同时炒 A 的新菜（prefill chunk）和 B 的续勺（decode token）。</li>
<li><strong>KV block pool 是立体仓库</strong>：显存启动时一次性划分成固定大小的块，之后调度器<strong>只搬卡片不动货</strong>——分配是 free 链表 popleft，驱逐是清 hash 删条目，前缀命中是 touch 加引用多请求共享同一物理块，全程零拷贝。</li>
<li><strong>三条通道是三种物流</strong>：ZMQ msgpack 是门店↔厨房的电话线；共享内存 MQ 是厨房给各灶台（TP worker）发工单的内部传送带；NCCL 是灶台之间传半成品（激活 allreduce）的专用管道。</li>
</ul>
<h2 id="V1-最容易踩的六个旧认知陷阱"><a href="#V1-最容易踩的六个旧认知陷阱" class="headerlink" title="V1 最容易踩的六个旧认知陷阱"></a>V1 最容易踩的六个旧认知陷阱</h2><ol>
<li><strong>「decode 用自研 paged_attention CUDA kernel」——过时。</strong> 当前 commit CUDA 路径已删除该 kernel，decode 走 FA varlen(block_table)&#x2F;FlashInfer&#x2F;Triton，经典 kernel 仅存 ROCm 版（csrc&#x2F;rocm&#x2F;attention_kernels.cuh:1161）。读旧文章必须对齐版本。</li>
<li><strong>「抢占会把 KV 换出到 CPU」——V0 的事。</strong> V1 抢占 &#x3D; 释放块 + 清零 + 重算（vllm&#x2F;v1&#x2F;core&#x2F;sched&#x2F;scheduler.py:1956），<strong>swap_space 参数已删除</strong>。CPU offload 是前缀缓存的扩展，不是抢占路径。</li>
<li><strong>「prefill 和 decode 是两种批次」——错。</strong> V1 调度器无阶段之分，混合批是常态（scheduler.py:747）；「FCFS 严格先到先服务」也不对——running 阶段跳过无法调度的请求继续看后面的，注释明说是<strong>近似 FCFS</strong>（scheduler.py:922）。</li>
<li><strong>「execute_model 返回采样结果」——过时。</strong> 执行&#x2F;采样已拆成两个 RPC：execute_model 返回 hidden states，sample_tokens 才出 token，中间插 grammar bitmask 计算（vllm&#x2F;v1&#x2F;engine&#x2F;core.py:728 执行、:733 采样）。</li>
<li><strong>「内部协议是 gRPC」——错。</strong> 是 ZMQ + msgspec msgpack（vllm&#x2F;v1&#x2F;serial_utils.py:135）；gRPC 只是 Rust 前端的可选附加端口。TP 通信更不走 ZMQ——scheduler_output 走共享内存 MQ，ZMQ 只是空闲唤醒。</li>
<li><strong>「CUDA graph 开 FULL 全面加速」——误区。</strong> FULL 图收益主要在形状规整的 decode；prefill&#x2F;混合批走 PIECEWISE（attention 在图外，vllm&#x2F;config&#x2F;compilation.py:173）。torch.compile 也不替换 attention——attention 是切分点被排除在编译区外，fusion pass 做的是 norm&#x2F;量化&#x2F;通信融合。</li>
</ol>
<h2 id="课程的九个模块"><a href="#课程的九个模块" class="headerlink" title="课程的九个模块"></a>课程的九个模块</h2><ol>
<li><strong>整体架构</strong>——两进程三通道；LLM 类走 SyncMPClient（core_client.py:1010）、vllm serve 走 AsyncMPClient（:1206），VLLM_ENABLE_V1_MULTIPROCESSING&#x3D;0 只对前者生效</li>
<li><strong>主流程：15 步</strong>——HTTP 进门→chat template+tokenize→组装 EngineCoreRequest→注册+发引擎→收包入队→前缀缓存+分块→token 预算+chunked prefill→调度下发→GPU 拼批→逻辑位置→物理 slot→graph 回放&#x2F;eager→采样→记账判停释放→增量 detokenize→SSE，可单步动画、可切快慢路径</li>
<li><strong>KV Cache 分页</strong>——显存里的虚拟内存：block_pool 只操作元数据、hash 链前缀匹配、touch 引用共享、CoW 特例</li>
<li><strong>协议栈</strong>——OpenAI 方言 39 条路由 + 内部 ZMQ msgpack 协议；&#x2F;sleep &#x2F;wake_up 需要双重开关</li>
<li><strong>执行引擎</strong>——SchedulerOutput 到 token：prepare_inputs 在 GPU 上拼批、slot mapping、attention 后端选择</li>
<li><strong>高性能路径</strong>——CUDA graph FULL&#x2F;PIECEWISE 分档、torch.compile 切分点与 fusion pass、投机解码</li>
<li><strong>资源控制</strong>——token 预算准入、chunked prefill、抢占重算、近似 FCFS</li>
<li><strong>CLI 与运维</strong>——446 config 字段 + 350 环境变量的推导管线；enable_envs_cache() 后运行期改环境变量无效（vllm&#x2F;envs.py:2544）；43 个 Prometheus 指标</li>
<li><strong>构建测试调试</strong>——CUDA 扩展编译、VLLM_LOGGING_LEVEL、profile 与 torch profiler 入口</li>
</ol>
<h2 id="行号是脚本读出来的，不是手抄的"><a href="#行号是脚本读出来的，不是手抄的" class="headerlink" title="行号是脚本读出来的，不是手抄的"></a>行号是脚本读出来的，不是手抄的</h2><p><code>tools/scan.py</code> 用 ast 解析源码生成 <code>facts.json</code>（446 个 config 字段、350 个环境变量、96 个符号行号、8 个结构体字段表、39 条路由、43 个指标）；<code>tools/build_data.py</code> 装配讲解时经 <code>refs.py</code> 逐条校验——行号对不上<strong>直接构建失败</strong>。每条结论标四种可信度：<strong>源码支撑 36 条 &#x2F; 注释说明 6 条 &#x2F; 推断 4 条 &#x2F; 未确认 4 条</strong>（共 50 条自检清单），推断注明推理依据，查不到的明写「未在源码中确认」，不编。</p>
<h2 id="与已有文章的边界"><a href="#与已有文章的边界" class="headerlink" title="与已有文章的边界"></a>与已有文章的边界</h2><p>本站已有 <a href="/course/sglang/index.html">SGLang 源码课</a>（三进程 + RadixAttention + 投机解码）与 <a href="/course/llama-cpp/index.html">llama.cpp 源码课</a>（单进程 C&#x2F;C++ 引擎层）。本课补上 <strong>vLLM V1 视角</strong>：两进程分工、KV 分页的「只搬卡片不动货」、执行&#x2F;采样分离的 RPC 设计。三课在「KV 复用」「连续批处理」「CUDA graph」处互为镜像——同一个问题，SGLang 用 radix tree、vLLM 用 hash 链 block pool、llama.cpp 用格子柜环形搜索，对照读最能看清设计取舍。与 <a href="/course/nvidia-stack/index.html">NVIDIA 全栈源码课</a> 在 NCCL&#x2F;CUDA graph 处衔接。</p>

