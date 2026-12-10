---
title: "llama.cpp 源码课 · 一个 token 的 16 步诞生记"
date: 2026-12-08 18:00:00
updated: 2026-12-08 16:46:31
categories:
  - ["源码分析", "AI 基础设施"]
tags:
  - "源码分析"
  - "LLM 推理"
  - "KV Cache"
  - "AI 基础设施"
  - "llama.cpp"
  - "GGML"
  - "GGUF"
  - "量化"
  - "SIMD"
comments: true
---

<p>一条 <code>POST /completion</code> 请求，从进 HTTP 到第一个 token 流出去，中间经过了谁的手？和 SGLang 的三进程流水线不同，llama.cpp 的答案是<strong>一个进程、三层世界</strong>：httplib 线程池接单排队，<strong>1 条推理 worker 线程</strong>跑 <code>update_slots</code> 大循环（选槽→组 batch→找 KV 格子→建图→执行→采样），最底下 ggml 的<strong>两个线程池</strong>（生成&#x2F;批处理）把算子图分给 CPU 核心或 GPU。没有 ZMQ、没有子进程，一个 <code>while(true)</code> 扛起所有调度——这就是「能在笔记本上跑大模型」的引擎的全部秘密。</p>
<p>这份导读面向「会 C 和 Linux 命令行，但没接触过 LLM 推理引擎」的读者，覆盖<strong>源码、原理、运维、优化</strong>四项。基线是 <strong>master（commit <code>422534b</code>，2026-12-08）</strong>——这一版 API 刚经历大改：<code>llama_decode</code> 已标 DEPRECATED、<code>--no-mmap</code> 换成了 <code>--load-mode</code>、<code>--fit</code> 显存自适应默认开启，旧博客里一半的说法已经对不上了，本课全部按新源码核对。</p>
<span id="more"></span>

<h2 id="基线"><a href="#基线" class="headerlink" title="基线"></a>基线</h2><table>
<thead>
<tr>
<th>项目</th>
<th>数值</th>
</tr>
</thead>
<tbody><tr>
<td>llama.cpp</td>
<td><code>~/git/llama.cpp</code> · master · commit <code>422534b</code> · <strong>1,691 个 C&#x2F;C++ 文件 &#x2F; 821,089 行</strong></td>
</tr>
<tr>
<td>CLI 参数</td>
<td><code>common/arg.cpp</code> · <strong>368 个参数定义</strong>（含 help 原文与 env 名，脚本括号配平解析）</td>
</tr>
<tr>
<td>server 路由</td>
<td><strong>42 条</strong>（OpenAI 兼容 + 原生 + 运维）</td>
</tr>
<tr>
<td>ggml 后端</td>
<td><strong>19 个</strong>（CPU&#x2F;CUDA&#x2F;Metal&#x2F;Vulkan&#x2F;SYCL&#x2F;CANN…）· <strong>36 种数据类型</strong> · <strong>27 个量化块布局</strong></td>
</tr>
<tr>
<td>关键符号</td>
<td><strong>270 个函数&#x2F;结构体行号</strong>，全部脚本定位，构建期逐条校验</td>
</tr>
</tbody></table>
<p><strong>在线课程</strong>：<a href="/course/llama-cpp/index.html">llama.cpp 源码课</a>（交互式：单进程三层可点击架构图、16 步主流程动画（含快慢路径切换）、6 个核心结构体 + 27 个量化块浏览器、36 个策展参数 + 368 个参数全量表 + 42 条路由、40 条术语表、72 条自检清单）</p>
<h2 id="先建立心智模型：一家小面馆"><a href="#先建立心智模型：一家小面馆" class="headerlink" title="先建立心智模型：一家小面馆"></a>先建立心智模型：一家小面馆</h2><ul>
<li><strong>httplib 线程池是服务员</strong>：接单（parse HTTP）、翻译成后厨术语（tokenize）、把单子放进队列就去接待下一位。绝不进后厨。</li>
<li><strong>update_slots 循环是唯一的厨师</strong>：一个人管所有灶眼（slot）。每轮巡视：谁的单子该下锅（prefill）、谁的菜该续一勺（decode）、灶眼不够就把最闲的客人挪到打包区（context shift）。单线程意味着<strong>不需要锁来协调推理决策</strong>——这是 llama.cpp 和 vLLM&#x2F;SGLang 最大的架构分野。</li>
<li><strong>ggml 线程池是帮厨团伙</strong>：厨师把「菜谱」（算子图）递给帮厨头（backend scheduler），帮厨头看每个工序谁擅长（supports_op）就分给 CPU 帮厨或 GPU 帮厨，CPU 帮厨之间用 barrier 对齐工序。</li>
<li><strong>KV cache 是一排格子柜</strong>：每个客人的对话历史占一排格子。新客人来了先问「你前几位点的菜和柜里哪排一样？」（前缀匹配），一样就直接复用，只补做不同的部分。</li>
</ul>
<h2 id="这一版最容易踩的六个旧认知陷阱"><a href="#这一版最容易踩的六个旧认知陷阱" class="headerlink" title="这一版最容易踩的六个旧认知陷阱"></a>这一版最容易踩的六个旧认知陷阱</h2><ol>
<li><strong>「server 默认端口 8080」——过时。</strong> 默认 <strong>9931</strong>（common&#x2F;common.h:653）。老教程的 <code>curl localhost:8080</code> 会连不上。host 默认仍是 <code>127.0.0.1</code>，容器&#x2F;远程部署必须 <code>--host 0.0.0.0</code>（common&#x2F;arg.cpp:3339）。</li>
<li><strong>「llama_decode 是主入口」——过时。</strong> <code>llama_decode</code> 已标 <strong>DEPRECATED</strong>（include&#x2F;llama.h:1014），新入口是 <code>llama_process</code>（include&#x2F;llama.h:1110），用 <code>LLAMA_PROCESS_TYPE_DECODE/ENCODE</code> 区分模式。context 内部走 <code>process_ubatch</code>（src&#x2F;llama-context.cpp:1822）。</li>
<li><strong>「–no-mmap 关内存映射」——过时。</strong> 换成了 <code>--load-mode</code>（common&#x2F;arg.cpp:2678），可选 auto&#x2F;none&#x2F;mmap&#x2F;mlock&#x2F;mmap+mlock&#x2F;dio，默认 <strong>auto</strong>（设备支持就 mmap）。GGUF 数据区 32 字节对齐，映射后张量指针直接指进页缓存，<strong>加载零拷贝</strong>。</li>
<li><strong>「ngl&#x2F;n_ctx 不设置就是默认值」——不完全对。</strong> <code>--fit</code> 显存自适应<strong>默认开</strong>：未显式设置的 ngl、n_ctx 会按你的显存现场推导，不同机器结果不同。查实际值看启动日志或 <code>/props</code>，别背文档。</li>
<li><strong>「swa_full 有个统一的默认值」——错，两层默认值在打架。</strong> common 层默认 <strong>false</strong>（common&#x2F;common.h:601），libllama 层默认 <strong>true</strong>（src&#x2F;llama-context.cpp:4495）。走 llama-server 用前者，直接调 C API 用后者——同一模型两种 KV 内存占用。本课把这类「两层默认值」全部列成了对照表。</li>
<li><strong>「Q4 量化要先解压再算矩阵乘」——错。</strong> 量化直算：Q4_K 权重块（144 字节装 256 个权重，4.5 bit&#x2F;权重，ggml&#x2F;src&#x2F;ggml-common.h:337）不解压，激活现场量化成 Q8_K，SIMD 整数点积直接出结果。省的不只是内存，还有<strong>解压这一步的带宽</strong>。</li>
</ol>
<h2 id="课程的九个模块"><a href="#课程的九个模块" class="headerlink" title="课程的九个模块"></a>课程的九个模块</h2><ol>
<li><strong>整体架构</strong>——单进程三层世界，httplib 线程池 + 1 条 queue worker + 2 个 ggml 线程池，三种线程各自的世界观</li>
<li><strong>主流程：16 步</strong>——启动期铺路（1-5：参数与显存适配→mmap 加载 GGUF→建 context&#x2F;KV 池&#x2F;双线程池→装配采样链→worker 线程 + warmup）+ 请求期跑车（6-16：收请求→选槽与前缀匹配→batch 切分→find_slot 找格子→建图或复用→分片执行→采样→detokenize→SSE→accept→回环），可单步动画、可切快慢路径</li>
<li><strong>GGUF 与 mmap 加载</strong>——魔数 + 元数据 KV + 张量目录 + 对齐数据区；零拷贝的代价与 mlock 的取舍</li>
<li><strong>HTTP 协议栈与采样链</strong>——42 条路由；采样责任链 penalties→dry→top_n_sigma→top_k→typical_p→top_p→min_p→xtc→temperature→dist，sample&#x2F;accept 分离设计</li>
<li><strong>GGML 执行引擎</strong>——惰性建图、supports_op 切 split、gallocr 内存复用、CPU worker 逐节点 + barrier（OpenMP 与原子自旋两种条件编译展开都讲了）</li>
<li><strong>高性能路径</strong>——量化直算 SIMD 点积、16×16 block tiling、llamafile_sgemm、图复用 can_reuse、CUDA graph 捕获、CACHE_LINE_SIZE padding 防 false sharing</li>
<li><strong>资源控制</strong>——KV 格子 find_slot 环形搜索（src&#x2F;llama-kv-cache.cpp:935）、prepare 预演回滚、碎片整理重试、K-shift（RoPE 重旋转建小图）、context shift、连续批处理</li>
<li><strong>命令行与运维</strong>——工具矩阵（server&#x2F;cli&#x2F;bench&#x2F;quantize&#x2F;perplexity…）、368 个参数全量表、&#x2F;props &#x2F;slots &#x2F;metrics 可观测性</li>
<li><strong>构建测试调试</strong>——CMake 后端开关、GGML_DEBUG、test-backend-ops 逐算子对拍、常见编译坑</li>
</ol>
<h2 id="行号是脚本读出来的，不是手抄的"><a href="#行号是脚本读出来的，不是手抄的" class="headerlink" title="行号是脚本读出来的，不是手抄的"></a>行号是脚本读出来的，不是手抄的</h2><p><code>tools/scan.py</code> 用正则 + 括号配平静态解析 C&#x2F;C++ 源码生成 <code>facts.json</code>（368 个 CLI 参数含 help&#x2F;env&#x2F;默认值、270 个符号行号、6 个结构体字段表、27 个量化块布局、42 条路由、19 个后端、36 种数据类型、三组默认值初始化列表）；<code>tools/build_data.py</code> 装配讲解时经 <code>refs.py</code> 逐条校验——<code>R()</code> 要求符号在扫描结果里，<code>L()</code> 打开真实源码文件确认该行包含预期文本，行号对不上<strong>直接构建失败</strong>。全课 <strong>140 条带行号引用</strong>全部过了这道闸。每条结论标三种可信度：<strong>源码支撑 54 条 &#x2F; 注释原话 10 条 &#x2F; 推断 8 条</strong>（共 72 条自检清单），推断都注明了推理依据，查不到的写「未在源码中确认」，不编。</p>
<h2 id="与已有文章的边界"><a href="#与已有文章的边界" class="headerlink" title="与已有文章的边界"></a>与已有文章的边界</h2><p>本站已有 <a href="/course/sglang/index.html">SGLang 源码课</a>（Python 服务层：三进程调度、RadixAttention、投机解码），本课是 <strong>C&#x2F;C++ 引擎层视角</strong>：讲一个进程内线程怎么分工、张量图怎么在 CPU&#x2F;GPU 上被切分执行、4.5 bit 的权重怎么不解压直接算。两课在「KV cache 复用」「连续批处理」「CUDA graph」处互为镜像——同一个问题，Python 世界用多进程 + 显存池解决，C 世界用单线程循环 + 格子柜解决。与 <a href="/course/linux1/index.html">Linux 1.0 源码课</a> 的「读 C 代码的方法论」一脉相承，与 <a href="/course/dpdk/index.html">DPDK 源码课</a> 的 SIMD&#x2F;缓存行优化哲学异曲同工。</p>

