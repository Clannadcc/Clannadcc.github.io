---
title: "FlashInfer × FlashAttention 源码课 · Prefill/Decode 为什么要两套 Kernel"
date: 2026-12-09 14:30:00
updated: 2026-12-09 14:31:45
categories:
  - ["源码分析", "AI 基础设施"]
tags:
  - "源码分析"
  - "CUDA"
  - "LLM 推理"
  - "AI 基础设施"
  - "Attention"
  - "FlashInfer"
  - "FlashAttention"
  - "Prefill"
  - "Decode"
  - "Kernel 优化"
  - "online softmax"
  - "split-KV"
  - "TMA"
comments: true
---

<p>同一个数学公式 softmax(QKᵀ&#x2F;√d)V，为什么 prefill 和 decode 要用<strong>两套完全不同的 kernel</strong>？prefill 是 compute-bound：Q 有几百上千行，GEMM 密集，Tensor Core 一次 16×8×16 小块翻得飞起；decode 是 memory-bound：Q 只有 1 行，全部时间花在把整个 KV cache 从 HBM 读进来——换更强的算力没用，要的是 split-KV 把 SM 填满、128bit 向量加载榨干带宽。这一课把两条数据通路拆到指令级：online softmax 的 (o, m, d) 状态货币、cp.async 双缓冲、FA3 的 warp specialization + TMA + WGMMA 三步交错、KV 页表的 divmod 地址翻译、JIT 的 URI 缓存与 DISPATCH 宏展开。</p>
<p>这份导读面向「会 C 和 Linux 命令行，但没接触过 GPU attention kernel」的读者。基线是 <strong>flashinfer <code>8b002849</code>（v0.7.8）+ flash-attention <code>c3d14b2</code>（FA2 2.8.4 &#x2F; FA3 3.0.1）</strong>，全部行号由脚本静态解析并构建期逐条校验。</p>
<span id="more"></span>

<h2 id="基线"><a href="#基线" class="headerlink" title="基线"></a>基线</h2><table>
<thead>
<tr>
<th>项目</th>
<th>数值</th>
</tr>
</thead>
<tbody><tr>
<td>flashinfer</td>
<td><code>~/git/flashinfer</code> · commit <code>8b002849</code> · v0.7.8</td>
</tr>
<tr>
<td>flash-attention</td>
<td><code>~/git/flash-attention</code> · commit <code>c3d14b2</code> · FA2 2.8.4 &#x2F; FA3 3.0.1</td>
</tr>
<tr>
<td>FlashInfer 手写 CUDA 头文件</td>
<td><strong>406 个文件 &#x2F; 186,885 行</strong>（include&#x2F;flashinfer&#x2F;）</td>
</tr>
<tr>
<td>FlashInfer csrc（排除 generated）</td>
<td>4,724 个文件（绝大多数是 AOT 模板实例化）</td>
</tr>
<tr>
<td>FA hopper 手写核心</td>
<td><strong>37 个文件 &#x2F; 16,663 行</strong> + 451 个 instantiations</td>
</tr>
<tr>
<td>已校验符号</td>
<td>148 个（双仓库，fi:&#x2F;fa: 前缀区分）</td>
</tr>
</tbody></table>
<p><strong>在线课程</strong>：<a href="/course/flashinfer/index.html">FlashInfer × FlashAttention 源码课</a>（交互式：双仓库可点击全景架构图、prefill+decode 16 步分步动画（完整&#x2F;快速路径切换）、页表地址翻译与 FA3 warp 乒乓时序图、10 个结构体字段浏览器、26 个策展参数 + 237 个 API 参数全量表、FA3 tile 尺寸 12 分支查表、4 个 DISPATCH 宏完整展开体、40 条术语表、46 条自检清单）</p>
<h2 id="为什么选这个题"><a href="#为什么选这个题" class="headerlink" title="为什么选这个题"></a>为什么选这个题</h2><p>本站已有 <a href="/course/vllm/index.html">vLLM</a>、<a href="/course/sglang/index.html">SGLang</a>、<a href="/course/mooncake/index.html">Mooncake</a>、<a href="/course/llama-cpp/index.html">llama.cpp</a> 四门推理引擎课——它们讲「请求怎么走到 attention 门口」，prefill&#x2F;decode 只是调度器眼里的两种 token 进度。本课讲「<strong>门里面 kernel 怎么算</strong>」：为什么 prefill 喂 Tensor Core、decode 喂 HBM 带宽；为什么 online softmax 能把显存从 O(L²) 降到 O(L)；为什么 FA3 要把 warp 分成搬运组和计算组。引擎课与 kernel 课正好衔接。</p>
<h2 id="课程的九个模块"><a href="#课程的九个模块" class="headerlink" title="课程的九个模块"></a>课程的九个模块</h2><ol>
<li><strong>整体架构与线程模型</strong>——算子库不是服务：Python Wrapper → JIT 内核工厂 → GPU 网格三层；FA2 风格 CTA &#x3D; NUM_WARPS_Q×NUM_WARPS_KV×32 线程 vs FA3 的 1 producer + 1~3 consumer warpgroup</li>
<li><strong>主流程：16 步接力</strong>——plan 占用率估计 → 二分搜索 kv_chunk_size → 调度表物化 H2D → CUDA Graph 的 padded grid + valid mask → JIT URI → DISPATCH 宏 → prefill 的 [compute_qk → mask → update_mdo → compute_sfm_v] 流水 &#x2F; decode 的点积 + MergeStates。可单步动画、切快慢路径</li>
<li><strong>KV 页表与 JIT 缓存</strong>——indptr&#x2F;indices&#x2F;last_page_len 三件套就是 OS 页表；uint_fastdiv 魔数除法；HND&#x2F;NHD 布局决定 stride；~&#x2F;.cache&#x2F;flashinfer 的 cached_ops&#x2F;generated 就是 ccache</li>
<li><strong>API 协议栈</strong>——Python → tvm_ffi C ABI（plan&#x2F;workspace_size&#x2F;ragged_run&#x2F;paged_run 四导出符号）→ POD 参数结构体；FA3 走 TORCH_LIBRARY 另一条路；82 字段的 Flash_fwd_params 为什么这么宽</li>
<li><strong>两条 kernel 数据通路</strong>——s_frag&#x2F;o_frag&#x2F;m&#x2F;d 寄存器账本、ldmatrix + mma.sync.m16n8k16、exp2 单指令 softmax（scale 预乘 log2e）、IEEE -inf 掩码（-5e4 哨兵已被注释点名弃用）、decode 的 vec8 点积 + warp shuffle 归约</li>
<li><strong>FA3 高性能路径</strong>——warp specialization 的寄存器经济学（producer 24 &#x2F; consumer 240）、Use_TMA_Q&#x3D;!PackGQA 的两个例外、IntraWGOverlap 三步交错（注释原话）、tile_size_fwd_sm90 查表、split 的 0.8×SM &#x2F; L2&#x3D;50MB &#x2F; 85% 波效率启发式</li>
<li><strong>split 调度与资源控制</strong>——batch×heads ≥ max_grid 就不 split；每段至少 128&#x2F;256 token；CUDA Graph 强制 split 的注释原话；prefill 2 CTA&#x2F;SM 预算；sm_margin&#x2F;num_colocated_ctas 给 PD 共置让位</li>
<li><strong>CLI 与运维</strong>——python -m flashinfer 的 14 个子命令：module-status 查 JIT 状态、clear-cache 清产物、download-cubin 离线预装、export-compile-commands 喂 clangd</li>
<li><strong>构建与调试</strong>——Jinja 模板 → nvcc flags（sm_90a 的 ‘a’ 是什么）→ ninja → tvm_ffi；DISPATCH_GQA_GROUP_SIZE 展开成 1&#x2F;2&#x2F;3&#x2F;4&#x2F;6&#x2F;8&#x2F;16 的 constexpr if-else 链；FLASHINFER_CUDA_CALL 在 NDEBUG 下静默返回的坑</li>
</ol>
<h2 id="这一课最容易踩的六个认知陷阱"><a href="#这一课最容易踩的六个认知陷阱" class="headerlink" title="这一课最容易踩的六个认知陷阱"></a>这一课最容易踩的六个认知陷阱</h2><ol>
<li><strong>「decode 慢是因为算力不够」——错。</strong> decode 是 memory-bound：每步读整个 KV cache，算术强度极低。对策是 split-KV 提高并行度 + GQA&#x2F;量化减少读取量，不是换更强的卡。</li>
<li><strong>「use_tensor_cores&#x3D;True 是 decode kernel 的 Tensor Core 版」——错。</strong> decode.cuh 根本不用 mma 指令；True 时 Python 侧直接改拿 prefill kernel，把 decode 当 q_len&#x3D;1 的 prefill 跑（decode.py:2157）。</li>
<li><strong>「num_splits&#x3D;0 是不 split」——错。</strong> FA3 kvcache 接口 0&#x3D;启发式自动，1 才是强制不切；而 flash_attn_func 默认 1、flash_attn_with_kvcache 默认 0——两个接口默认值不同。</li>
<li><strong>「causal 默认开」——错。</strong> FA3 两个接口 causal 默认都是 <strong>False</strong>，LLM 推理必须显式 True。FlashInfer 侧由 q_len_per_req 自动推导。</li>
<li><strong>「改 window_left 只是运行时行为」——错。</strong> use_sliding_window 进 JIT URI：-1 → 63 会触发编译一个新 .so，首次调用分钟级延迟不是 bug。</li>
<li><strong>「split-KV 段数越多越快」——错。</strong> 段数受 max_grid 约束、每段有 128&#x2F;256 token 下限，merge 还要再读一遍中间结果。FA3 启发式取「达到最优波效率 85% 的<strong>最小</strong>段数」。</li>
</ol>
<h2 id="行号是脚本读出来的，不是手抄的"><a href="#行号是脚本读出来的，不是手抄的" class="headerlink" title="行号是脚本读出来的，不是手抄的"></a>行号是脚本读出来的，不是手抄的</h2><p><code>tools/scan.py</code> 静态解析两个仓库生成 <code>facts.json</code>（148 个符号行号、237 个 API 参数的 AST 签名默认值&#x2F;docstring、10 个结构体字段表、41 个环境变量、14 个 CLI 命令、tile_size_fwd_sm90 的 12 条 return 分支、4 个宏的完整宏体、11 条关键常量行）；<code>tools/build_data.py</code> 装配讲解时经 <code>refs.py</code> 逐条校验——读真实文件确认该行包含预期文本，对不上直接构建失败。每条结论标三种可信度（源码明确&#x2F;注释原话&#x2F;推断），查不到的写「未在源码中确认」（如：trtllm-gen&#x2F;cudnn backend 内部、FA4 CuTe-DSL 细节、FP8 scale 布局）。46 条结论级说法在自检清单里可逐条去核。</p>
<h2 id="与已有文章的边界"><a href="#与已有文章的边界" class="headerlink" title="与已有文章的边界"></a>与已有文章的边界</h2><p><a href="/course/vllm/index.html">vLLM</a> &#x2F; <a href="/course/sglang/index.html">SGLang</a> 讲调度与 KV 管理（attention 的「客户」），<a href="/course/nanogpt/index.html">nanoGPT</a> 讲模型结构（attention 的「数学」），本课讲 kernel 实现（attention 的「机器」）。三层各管一段：模型定义公式 → 引擎决定何时算多少 → kernel 决定怎么算得快。建议顺序：nanoGPT 建立数学心智 → 本课建立机器心智 → 引擎课看系统集成。</p>

