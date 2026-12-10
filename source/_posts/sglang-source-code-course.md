---
title: "SGLang 源码课 · 一条请求从 HTTP 到 GPU 的全景之旅"
date: 2026-12-08 16:00:00
updated: 2026-12-08 15:51:00
categories:
  - ["源码分析", "AI 基础设施"]
tags:
  - "源码分析"
  - "CUDA"
  - "SGLang"
  - "LLM 推理"
  - "RadixAttention"
  - "KV Cache"
  - "投机解码"
  - "AI 基础设施"
comments: true
---

<p>一条 <code>POST /generate</code> 请求，从进 HTTP 到第一个 token 流出去，中间经过了谁的手？答案横跨三个进程：<strong>主进程</strong>（FastAPI + TokenizerManager，async 协程世界）接单翻译，<strong>Scheduler 子进程</strong>（内嵌 ModelRunner，管 GPU）匹配前缀、组 batch、forward、采样，<strong>Detokenizer 子进程</strong>把 token 变回文字送回主进程——ZMQ over ipc:&#x2F;&#x2F; 串成一条流水线，HTTP 进程绝不被 GPU 阻塞。</p>
<p>这份导读面向「会 C 和 Linux 命令行，但没接触过 LLM 推理引擎」的读者，覆盖<strong>源码、原理、运维、优化</strong>四项。基线是 <strong>v1.0.0</strong>——这一版参数体系、缓存实现、投机 worker 都刚经历大重构，旧博客里一半的函数名已经对不上了，本课全部按新源码核对。</p>
<span id="more"></span>

<h2 id="基线"><a href="#基线" class="headerlink" title="基线"></a>基线</h2><table>
<thead>
<tr>
<th>项目</th>
<th>数值</th>
</tr>
</thead>
<tbody><tr>
<td>SGLang</td>
<td><code>~/git/sglang-tar</code> · <code>v1.0.0</code> · commit <code>168f85b3a</code> · srt 2,436 个 .py &#x2F; 1,063,838 行</td>
</tr>
<tr>
<td>参数体系</td>
<td><code>arg_groups/fields/</code> 12 个 namespace · <strong>563 个字段</strong>（CLI 542）· 28 个推导 hook · 8 个移除 flag</td>
</tr>
<tr>
<td>attention 后端</td>
<td><strong>24 个</strong>（fa3&#x2F;fa4&#x2F;flashinfer&#x2F;triton&#x2F;trtllm_mha&#x2F;aiter…），按 GPU 架构自动选</td>
</tr>
<tr>
<td>关键依赖</td>
<td><code>torch==2.14.1</code> · <code>flashinfer_python[cu13]==0.7.4</code> · setuptools-rust（<strong>无 sgl-kernel 独立包</strong>，kernel 已内置）</td>
</tr>
</tbody></table>
<p><strong>在线课程</strong>：<a href="/course/sglang/index.html">SGLang 源码课</a>（交互式：三进程可点击架构图、20 步动画、45 个类结构体浏览器、41 个策展参数 + 563 个字段全量表 + 80 条路由、50 条自检清单）</p>
<h2 id="先建立心智模型：一家餐厅"><a href="#先建立心智模型：一家餐厅" class="headerlink" title="先建立心智模型：一家餐厅"></a>先建立心智模型：一家餐厅</h2><ul>
<li><strong>主进程是前台</strong>：FastAPI 接单，tokenize 把菜单翻译成后厨术语，给每条请求建一个 ReqState（里面有个 <code>asyncio.Event</code>）。发完 ZMQ 就去接待下一位，绝不等菜。菜好了批量 <code>event.set()</code> 唤醒等待的协程，SSE 推给客户端。</li>
<li><strong>Scheduler 是后厨</strong>：死循环「收请求→radix tree 匹配前缀→准入组 batch→GPU forward→采样→回传」。RadixAttention 缓存、两级显存池、准入预算、retract 回收都在这。TP&gt;1 时每 rank 一个进程，rank0 收请求后 broadcast 保证决策一致。</li>
<li><strong>Detokenizer 是传菜员</strong>：token id 增量解码回文本（处理多字节字符边界），独立进程避免 CPU 开销拖累调度循环。</li>
</ul>
<h2 id="v1-0-最容易踩的六个旧认知陷阱"><a href="#v1-0-最容易踩的六个旧认知陷阱" class="headerlink" title="v1.0 最容易踩的六个旧认知陷阱"></a>v1.0 最容易踩的六个旧认知陷阱</h2><ol>
<li><strong>「schedule_policy 默认 lpm」——过时。</strong> v1.0 默认 <strong>fcfs</strong>（fields&#x2F;schedule.py:92），lpm 要显式开。</li>
<li><strong>「默认缓存是 RadixCache」——过时。</strong> 默认工厂走 <strong>UnifiedRadixCache</strong>（registry.py:85→179），树核心默认 <strong>Rust</strong>（environ.py:825）。<code>cache_finished_req</code>&#x2F;<code>cache_unfinished_req</code> 已删除，统一为 <code>checkpoint</code> + <code>release_kv_cache</code>（common.py:235&#x2F;385）。</li>
<li><strong>「mem_fraction_static 默认 0.9」——错。</strong> 默认 <strong>None</strong>，启动时按显存公式推导（memory_hook.py:49），探测失败才兜底 0.95。chunked_prefill_size、cuda_graph_max_bs、attention_backend、投机参数同理——<strong>查实际值用 &#x2F;get_server_info，别背文档</strong>。</li>
<li><strong>「–disable-cuda-graph 还能用」——错。</strong> 在 REMOVED_FLAGS 里（server_args.py:223），启动直接报错提示改用 <code>--disable-decode-cuda-graph</code> &#x2F; <code>--disable-prefill-cuda-graph</code>。共 8 个旧 flag 如此。</li>
<li><strong>「host 默认可对外访问」——错。</strong> 默认 <code>127.0.0.1</code> 只监听本机，容器&#x2F;远程部署必须 <code>--host 0.0.0.0</code>。最常见的「服务起了连不上」。</li>
<li><strong>「ForwardMode 在 forward_batch_info.py &#x2F; Req 有 prefix_indices 字段」——过时。</strong> ForwardMode 搬到独立 forward_mode.py:20；Req 的 KV 状态拆进 ReqKvInfo 子结构，<code>extend_len</code> 是 property（extend_end - prefix_len），没有 extend_input_len&#x2F;prefix_indices 字段。</li>
</ol>
<h2 id="课程的九个模块"><a href="#课程的九个模块" class="headerlink" title="课程的九个模块"></a>课程的九个模块</h2><ol>
<li><strong>进程模型</strong>——三进程流水线，ZMQ ipc:&#x2F;&#x2F; 通道，TP rank0 收+broadcast</li>
<li><strong>主流程：20 步</strong>——加载期铺路（1-10：参数推导→起进程→load_model→算 KV 容量→建池建树→capture graph→warmup）+ 运行期跑车（11-20：HTTP→tokenize→dispatch→排队→准入→forward→sample→detokenize→SSE），可单步动画</li>
<li><strong>RadixAttention 与显存池</strong>——radix tree 前缀复用、lock_ref 保护、heapq LRU 级联淘汰；req_to_token（+1 padding 行给 CUDA graph dummy）+ token_to_kv 两级池</li>
<li><strong>HTTP 与 OpenAI 协议栈</strong>——&#x2F;generate 全功能、&#x2F;v1&#x2F;chat&#x2F;completions 生态兼容、&#x2F;metrics 是 Mount 不是路由</li>
<li><strong>ModelRunner 与 attention</strong>——forward 三级分派（decode graph replay→prefill piecewise→eager）、24 个后端注册表、LogitsProcessor 只取需要的位置</li>
<li><strong>高性能路径</strong>——overlap 调度（FutureMap 免 D2H 等待）、CUDA graph 按 bs 档、EAGLE 投机（V2，参数按模型族推导）、TBO 双批重叠</li>
<li><strong>调度与资源控制</strong>——PrefillAdder 双预算准入、new_token_ratio 预留（0.7 起 600 步衰减）、retract 回收不丢请求</li>
<li><strong>server_args 与运维</strong>——563 字段 + 28 hook 推导管线、REMOVED_FLAGS、watchdog 300s、&#x2F;metrics、benchmark 三件套（已搬家到 python&#x2F;sglang&#x2F;benchmark&#x2F;）</li>
<li><strong>构建测试调试</strong>——torch 钉死 2.14.1、内置 kernels + 9 个 Rust crate、Rust 树核心可回退、&#x2F;start_profile</li>
</ol>
<h2 id="行号是脚本读出来的，不是手抄的"><a href="#行号是脚本读出来的，不是手抄的" class="headerlink" title="行号是脚本读出来的，不是手抄的"></a>行号是脚本读出来的，不是手抄的</h2><p><code>tools/scan.py</code> 用 ast 解析源码生成 <code>facts.json</code>（563 个参数字段含 help&#x2F;choices&#x2F;默认值、130 个符号行号、51 个类的字段表、80 条路由、24 个 attention 后端、8 个 ForwardMode、8 个移除 flag）；<code>tools/build_data.py</code> 装配讲解时经 <code>refs.py</code> 逐条校验——行号对不上直接构建失败。全文 <strong>299 条引用</strong>全部过了这道闸。每条结论标三种可信度（源码明确&#x2F;注释原话&#x2F;推断），查不到的不编。<strong>50 条结论级说法</strong>在自检清单里可逐条去核。</p>
<h2 id="与已有文章的边界"><a href="#与已有文章的边界" class="headerlink" title="与已有文章的边界"></a>与已有文章的边界</h2><p>本站已有 <a href="/course/nvidia-stack/index.html">NVIDIA 全栈源码课</a>（GPU→驱动→NCCL，硬件与通信视角）与 <a href="/course/hami/index.html">HAMi 源码课</a>（GPU 虚拟化调度），均未覆盖 LLM 推理引擎内部。本课是<strong>推理引擎视角</strong>：讲一条请求怎么被调度、KV 怎么被缓存复用、GPU 时间怎么被 overlap&#x2F;graph&#x2F;投机榨干。与 NVIDIA 课在 CUDA graph&#x2F;NCCL 处衔接，与 <a href="/course/ebpf-cilium/index.html">eBPF + Cilium</a> 的「数据面绕过慢路径」设计哲学异曲同工。</p>

