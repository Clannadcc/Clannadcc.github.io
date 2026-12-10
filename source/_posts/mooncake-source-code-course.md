---
title: "Mooncake 源码课 · 一块 KV cache 从 Prefill 显存到 Decode 显存的 18 步之旅"
date: 2026-12-09 11:00:00
updated: 2026-12-09 10:34:26
categories:
  - ["源码分析", "AI 基础设施"]
tags:
  - "源码分析"
  - "GPUDirect"
  - "RDMA"
  - "KV Cache"
  - "AI 基础设施"
  - "Mooncake"
  - "Transfer Engine"
  - "PD 分离"
  - "智算网络"
comments: true
---

<p>Prefill 节点算完的 KV cache，怎么「飞」进 Decode 节点的显存？答案不是 socket，也不是把数据交给某个传输服务进程——而是嵌在推理进程里的一个 C++ 库 <strong>Mooncake Transfer Engine</strong>：把 KV 池注册成网卡能直接读的内存（拿 rkey 钥匙）、按名字查到对端的「地址簿」（SegmentDesc）、把大请求剁成 64KB 的片撒到多张 RNIC 上（多轨聚合）、用 RDMA 单边 READ 直接拉数据——<strong>对端 CPU 全程不知情</strong>。这就是 Kimi 在用的 KVCache 中心式 PD 分离架构的传输底座。</p>
<p>这份导读面向「会 C 和 Linux 命令行，但没接触过 RDMA 和推理分离架构」的读者，覆盖<strong>源码、原理、运维、优化</strong>四项。基线是 main 分支 commit <code>90368da</code>（2026-12-08），全部行号按这份源码逐条校验——论文（FAST’25）讲的是设计思想，多协议栈、SIEVE 端点缓存、三层熔断这些是论文之后的实现演进，本课以源码为准。</p>
<span id="more"></span>

<h2 id="基线"><a href="#基线" class="headerlink" title="基线"></a>基线</h2><table>
<thead>
<tr>
<th>项目</th>
<th>数值</th>
</tr>
</thead>
<tbody><tr>
<td>Mooncake</td>
<td><code>~/git/Mooncake</code> · <code>main</code> · commit <code>90368da</code>（2026-12-08）</td>
</tr>
<tr>
<td>Transfer Engine</td>
<td>738 个文件 &#x2F; 331,893 行（C++ 为主）</td>
</tr>
<tr>
<td>Mooncake Store</td>
<td>817 个文件 &#x2F; 352,155 行</td>
</tr>
<tr>
<td>参数体系</td>
<td>GlobalConfig <strong>83 字段</strong> · 环境变量 <strong>157 个</strong> · gflags <strong>145 个</strong> · CMake 选项 <strong>70 个</strong></td>
</tr>
<tr>
<td>Python 绑定</td>
<td>TransferEngine + Store 两个 pybind 类共 <strong>182 个方法</strong></td>
</tr>
</tbody></table>
<p><strong>在线课程</strong>：<a href="/course/mooncake/index.html">Mooncake 源码课</a>（交互式：双节点可点击架构图、18 步主流程动画、16 个结构体浏览器、56 个策展参数 + 157 env&#x2F;145 gflags&#x2F;70 CMake 全量表、37 条术语表、56 条自检清单）</p>
<h2 id="先建立心智模型：跨省搬家"><a href="#先建立心智模型：跨省搬家" class="headerlink" title="先建立心智模型：跨省搬家"></a>先建立心智模型：跨省搬家</h2><ul>
<li><strong>注册内存 &#x3D; 给搬家公司配钥匙</strong>：<code>registerLocalMemory</code> 把 KV 池交给网卡（<code>ibv_reg_mr</code>），拿到 lkey&#x2F;rkey。没有钥匙，网卡碰不了这块内存——GPUDirect 场景还得先探测 <code>nvidia_peermem</code> 模块，不在就走 dma-buf 导出。</li>
<li><strong>SegmentDesc &#x3D; 地址簿</strong>：每个节点把「名字 → 网卡列表 + 每块注册内存的 addr&#x2F;rkey + 拓扑矩阵」发布到元数据服务（HTTP 默认&#x2F;etcd&#x2F;Redis&#x2F;P2P 四后端）。对端 <code>openSegment(name)</code> 拉一份快照缓存住。数据面流量一个字节都不经过元数据服务。</li>
<li><strong>切片发车 &#x3D; 大货拆箱走多条高速</strong>：大请求按 64KB 剁成 Slice，每片按拓扑选一张「离这块内存近的」源网卡，撒到多轨上聚合带宽；坏一片重试一片，不用重传整个请求。</li>
<li><strong>单边 RDMA &#x3D; 自助提货</strong>：Decode 侧网卡发 READ，Prefill 侧网卡直接从显存 DMA 数据回去，Prefill 的 CPU 不参与、不感知。TCP 只在首次建链换 QP 号（握手）时用。</li>
<li><strong>Store &#x3D; 小区共享仓库</strong>：Master 只管账本（谁有哪个 key、放哪、租约多久），数据客户端直写直读。两阶段写（PutStart→直写→PutEnd）保证读方永远看不到半个对象；租约（默认 10s）保证正在读的对象不被淘汰。</li>
</ul>
<h2 id="最容易踩的六个认知陷阱"><a href="#最容易踩的六个认知陷阱" class="headerlink" title="最容易踩的六个认知陷阱"></a>最容易踩的六个认知陷阱</h2><ol>
<li><strong>「Transfer Engine 是个服务，要单独部署」——错。</strong> 它是进程内库，<code>init</code> 后在 vLLM&#x2F;SGLang 进程里起 worker 线程（每卡 2 个 transferWorker + 1 个 monitorWorker），没有独立的传输进程。</li>
<li><strong>「MC_IB_TIMEOUT&#x3D;14 是 14 毫秒」——错。</strong> 它是 RC ACK 超时<strong>指数</strong>：4.096µs × 2^14 ≈ 67ms，合法范围 1-31。按毫秒理解会把重传超时调得面目全非。</li>
<li><strong>「init 传的 rpc_port 一定生效」——错。</strong> 新式端口映射下该参数被显式忽略（源码 <code>(void)(rpc_port)</code>，transfer_engine_impl.cpp:215），实际端口从 15000-17000 随机选；只有 legacy&#x2F;P2P 模式用固定端口。</li>
<li><strong>「软钉（soft pin）的对象不会被淘汰」——错。</strong> Store 的 <code>allow_evict_soft_pinned_objects</code> 默认 <strong>true</strong>：软钉只是延长 TTL（默认 30min），水位 90% 触发淘汰时照样可淘。要硬保护得显式关这个 flag。</li>
<li><strong>「MC_TRANSFER_TIMEOUT 是引擎超时」——错。</strong> 它是 <strong>Python 绑定层</strong>的同步等待超时（默认 30s + 每 GiB 加 1s，下限 5s），C++ 引擎自己的 slice 超时是 MC_SLICE_TIMEOUT（默认 -1 不超时）。两层语义不同。</li>
<li><strong>「设 MC_USE_TENT&#x3D;1 就能用新引擎」——错。</strong> TENT 需要构建时 <code>USE_TENT=ON</code>（默认 OFF）；没编译进去时环境变量无效，源码注释专门写了这一点（client_service.cpp:976）。</li>
</ol>
<h2 id="课程的九个模块"><a href="#课程的九个模块" class="headerlink" title="课程的九个模块"></a>课程的九个模块</h2><ol>
<li><strong>整体架构</strong>——进程内库模型、控制面&#x2F;数据面分离、Segment + BatchTransfer 两个核心抽象</li>
<li><strong>主流程：18 步</strong>——准备期铺路（1-8：globalConfig 定型→init→拓扑发现→装 transport→建 context&#x2F;worker→握手守护→注册内存→发布地址簿）+ 传输期跑车（9-18：openSegment→下订单→路由→切片→建链→post→单边 READ→poll CQ→重试熔断→轮询终态），可单步动画</li>
<li><strong>元数据与 Store</strong>——四种元数据后端与 metacache、SegmentDesc 编解码、两阶段写、租约 10s&#x2F;软钉 30min&#x2F;水位 90% 每轮淘 5%</li>
<li><strong>协议栈</strong>——C++&#x2F;C&#x2F;Python 三层门面、TCP RPC 握手、Python 层 GIL 释放与按 numContexts+1 重试</li>
<li><strong>RDMA 三件套</strong>——RdmaContext（每卡 PD&#x2F;CQ&#x2F;MR）、RdmaEndPoint（每本地卡×对端卡 2 QP，SIEVE 缓存 65536）、WorkerPool（忙轮询 + 空闲 100ms 自旋后挂起、同 peer 哈希固定 worker）</li>
<li><strong>高性能路径</strong>——TopologyMatrix 拓扑感知选卡（首发随机&#x2F;重试轮换）、多轨聚合、GPUDirect 双路径（peermem&#x2F;dma-buf）、Relaxed Ordering（dlsym 探测 ibv_reg_mr_iova2）</li>
<li><strong>资源控制</strong>——max_wr&#x3D;256&#x2F;QP + max_cqe&#x3D;4096&#x2F;CQ 双深度背压、三层熔断（轨道 30s&#x2F;context 5s&#x2F;连接 TTL 默认 0）、k8s 滚动重启建议开 conn_pause</li>
<li><strong>命令行与运维</strong>——mooncake_master（coro_rpc :50051）、元数据服务、transfer_engine_bench、日志与 metrics</li>
<li><strong>构建测试调试</strong>——CMake 开关矩阵（USE_TCP&#x2F;USE_HTTP&#x2F;WITH_METRICS 默认 ON；USE_CUDA&#x2F;USE_TENT&#x2F;USE_ETCD 默认 OFF）、宏展开的实际含义、无硬件测试</li>
</ol>
<h2 id="行号是脚本读出来的，不是手抄的"><a href="#行号是脚本读出来的，不是手抄的" class="headerlink" title="行号是脚本读出来的，不是手抄的"></a>行号是脚本读出来的，不是手抄的</h2><p><code>tools/scan.py</code> 用正则+括号配平解析源码生成 <code>facts.json</code>（83 个配置字段含默认值与前置注释、157 个环境变量的 getenv→字段映射与校验区间、145 个 gflags、70 个 CMake 选项、1192 个符号行号、16 个结构体字段表、7 个枚举、182 个 pybind 方法）；<code>tools/build_data.py</code> 装配讲解时经 <code>refs.py</code> 逐条读真实文件校验——行号对不上直接构建失败。全文 <strong>389 条引用</strong>全部过了这道闸。每条结论标三种可信度（源码明确&#x2F;注释原话&#x2F;推断），查不到的标「未确认」不编。<strong>56 条结论级说法</strong>在自检清单里可逐条去核。</p>
<h2 id="与已有文章的边界"><a href="#与已有文章的边界" class="headerlink" title="与已有文章的边界"></a>与已有文章的边界</h2><p>本站已有 <a href="/course/sglang/index.html">SGLang 源码课</a> 与 <a href="/course/vllm/index.html">vLLM 源码课</a>（推理引擎内部：请求怎么被调度、KV 怎么被缓存复用），以及 <a href="/course/nvidia-stack/index.html">NVIDIA 全栈源码课</a>（GPU→驱动→NCCL）。它们都停在「单机进程内」或「集合通信」这一层；本课往下钻一层：<strong>PD 分离之后，KV 在节点之间怎么搬</strong>——RDMA verbs 编程模型、注册内存与 rkey、QP 建链、CQ 收割、多轨拓扑，这些是 NCCL 课不展开的点对点传输视角。与 <a href="/course/dpdk/index.html">DPDK 源码课</a> 的「内核旁路」哲学同源：RDMA 旁路的是对端 CPU，DPDK 旁路的是本端内核。</p>

