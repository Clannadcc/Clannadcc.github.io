---
title: "知识库"
date: 2026-12-01 15:20:00
permalink: page/wiki/
---

<p>源码研读与故障排查的沉淀地。三块内容，各走各的路子：</p>
<p><strong>源码研读</strong>是长篇图文，一篇讲透一个模块；<strong>故障排查</strong>是操作手册，出问题时按步骤抄。</p>
<h2 id="源码研读"><a href="#源码研读" class="headerlink" title="源码研读"></a>源码研读</h2><h3 id="AI-基础设施"><a href="#AI-基础设施" class="headerlink" title="AI 基础设施"></a>AI 基础设施</h3><ul>
<li><strong><a href="/course/zhisuan-network/index.html">智算组网全景课</a></strong> —— 9 个模块 + 5 个工具页。数据中心组网视角：DGX SuperPOD &#x2F; GB200 NVL72 &#x2F; 华为 CloudMatrix384 三种硬件方案对比，计算&#x2F;存储&#x2F;管理三网分离，IB vs RoCE，胖树与 Rail-optimized 拓扑浏览器（5 种形态可点切换）、跨机 AllReduce 的 <strong>18 步动画</strong>（单步 &#x2F; 自动播放 &#x2F; 快慢路径）、NCCL 图搜索源码（railId&#x2F;PXN&#x2F;GDR）、39 个策展参数 + 240 个全量参数手册、8 个结构体浏览器、12 条硬件事实（官方出处）、42 条自检清单。基于 NCCL <code>2.32.7</code>（<code>351f33f</code>），175 条引用脚本扫描 + 构建期校验。</li>
<li><strong><a href="/course/nvidia-stack/index.html">NVIDIA 全栈源码课</a></strong> —— 9 个模块。单机 8 卡视角：H100&#x2F;B200 硬件与 NVLink、open-gpu-kernel-modules 驱动（RM&#x2F;GSP&#x2F;UVM&#x2F;peermem）、gdrcopy 与 NCCL（bootstrap&#x2F;拓扑搜索&#x2F;Ring&#x2F;Tree&#x2F;NVLS&#x2F;LL 协议&#x2F;proxy），一次 AllReduce 的 <strong>20 步动画</strong>、15 个结构体浏览器、52 个策展参数。与智算组网课在图搜索处接壤：一个往机内深挖，一个往机房铺开。</li>
<li><strong><a href="/course/vllm/index.html">vLLM 源码课</a></strong> —— 一个 Prompt 的 15 步接力：推理引擎主流程。</li>
<li><strong><a href="/course/sglang/index.html">SGLang 源码课</a></strong> —— 一条请求从 HTTP 到 GPU 的全景之旅：三进程流水线。</li>
<li><strong><a href="/course/llama-cpp/index.html">llama.cpp 源码课</a></strong> —— 一个 token 的 16 步诞生记：单进程 while(true) 扛起全部调度。</li>
<li><strong><a href="/course/mooncake/index.html">Mooncake 源码课</a></strong> —— 一块 KV cache 从 Prefill 显存到 Decode 显存的 18 步之旅：分离式推理的传输引擎。</li>
</ul>
<h3 id="容器与调度"><a href="#容器与调度" class="headerlink" title="容器与调度"></a>容器与调度</h3><ul>
<li><strong><a href="/course/hami/index.html">HAMi 全景源码课</a></strong> —— 9 个模块。K8s GPU 虚拟化：三进程 + libvgpu「卧底」全景图（节点可点）、一个 vGPU Pod 从 apply 到 CUDA 限额生效的 <strong>15 步动画</strong>（单步 &#x2F; 自动播放 &#x2F; 快慢路径）、annotation 存储层、dlsym 劫持与令牌桶算力限流、35 个策展参数 + 28 个 flag + 91 条 values 手册、30 个 annotation 总表、8 个结构体浏览器。基于 <code>v2.11.0</code>（HAMi-core <code>f0288c0</code>），126 个符号行号脚本扫描 + 构建期校验，每条结论标注「源码明确 &#x2F; 注释原话 &#x2F; 推断 &#x2F; 未确认」。</li>
<li><strong><a href="/course/nvidia-device-plugin/index.html">NVIDIA device-plugin 全景源码课</a></strong> —— 一个 GPU Pod 的 14 步接力：整卡分配的设备插件链路。</li>
<li><strong><a href="/course/kubernetes-internals/index.html">读懂 Kubernetes 内部机制</a></strong> —— 9 个模块。全景架构图（节点可点）、一次 <code>kubectl apply</code> 到容器 running 的 <strong>17 步动画</strong>（单步 &#x2F; 自动播放 &#x2F; 快慢路径切换）、etcd 与 watch cache、kubelet 与 CRI、APF 公平排队、212 个 flag 参数手册、234 个 feature gate、7 个结构体浏览器。基于 <code>v1.38.0-beta.0</code>，行号由脚本扫描 + 构建期校验生成，每条结论标注「源码明确 &#x2F; 注释原话 &#x2F; 推断 &#x2F; 未确认」。</li>
</ul>
<h3 id="内核与网络"><a href="#内核与网络" class="headerlink" title="内核与网络"></a>内核与网络</h3><ul>
<li><strong><a href="/course/ebpf-cilium/index.html">eBPF + Cilium 源码课</a></strong> —— 一个包从网卡到 Pod 的内核旁路之旅。</li>
<li><strong><a href="/course/dpdk/index.html">DPDK 源码学习报告</a></strong> —— 收发包全链路，从网线到网线。</li>
<li><strong><a href="/course/ovs/index.html">Open vSwitch 源码学习报告</a></strong> —— 8 个页面。三进程 + 内核模块模型、数据包生命周期动画（8 步慢路径 &#x2F; 4 步快路径）、OVSDB schema 浏览器、OpenFlow 栈、datapath 接口层。每条结论标 <code>文件:行号</code>。</li>
<li><strong><a href="/course/libpcap/index.html">libpcap 源码学习报告</a></strong> —— 14 个页面。四层架构（API &#x2F; ops 函数表 &#x2F; 25 个后端 &#x2F; 内核）、<code>create → activate → mmap 环 → 回调</code> 的 15 步慢路径与 6 步快路径动画、BPF 编译与虚拟机、savefile 与 rpcap 协议、19 项参数手册、6 个结构体浏览器。每条结论标 <code>文件:行号</code>，并区分「源码明确 &#x2F; 注释说明 &#x2F; 推断 &#x2F; 未确认」。</li>
<li><strong><a href="/course/centos7-kernel/index.html">CentOS 7 内核源码导读</a></strong> —— 从一次 read() 走到底。</li>
<li><strong><a href="/course/linux1/index.html">Linux 1.0 源码漫游 · 十课</a></strong> —— 10 课。从 <code>bootsect.S</code> 到 Minix 文件系统，506 个源文件、170,581 行代码，走完主干。</li>
</ul>
<h3 id="语言运行时"><a href="#语言运行时" class="headerlink" title="语言运行时"></a>语言运行时</h3><ul>
<li><strong><a href="/course/cpython/index.html">CPython 源码课</a></strong> —— 一行 print 的 16 步诞生记。</li>
</ul>
<h2 id="故障排查"><a href="#故障排查" class="headerlink" title="故障排查"></a>故障排查</h2><ul>
<li><strong><a href="/page/kubevirt/">KubeVirt 虚拟机卡死排查</a></strong> —— 排查手册 + 故障报告 + PromQL + 6 个脚本。2026-11-06 一次生产故障的完整链路：现象、定位、取证、根因、修复。</li>
<li><strong><a href="/page/kubevirt-triage/">排查手册</a></strong> —— 从现象到根因的排查路径，每一步给判断依据。</li>
<li><strong><a href="/page/kubevirt-report/">故障报告</a></strong> —— 时间线、影响面、根因分析、修复措施。</li>
<li><strong><a href="/page/kubevirt-promql/">PromQL 查询语句</a></strong> —— 按「节点 &#x2F; 虚拟机 &#x2F; 存储 &#x2F; 网络」分组的查询表达式。</li>
</ul>
<h2 id="写作约定"><a href="#写作约定" class="headerlink" title="写作约定"></a>写作约定</h2><table>
<thead>
<tr>
<th>约定</th>
<th>说明</th>
</tr>
</thead>
<tbody><tr>
<td>引用格式</td>
<td>每条结论后标 <code>路径:行号</code> 或 <code>路径:函数名</code></td>
</tr>
<tr>
<td>可信度三态</td>
<td>源码实现 &#x2F; 注释说明（引原话）&#x2F; 推断，三者必须区分</td>
</tr>
<tr>
<td>不编造</td>
<td>查不到就写「未在源码中确认」，不猜函数名和默认值</td>
</tr>
<tr>
<td>结构事实</td>
<td>字段表、行号映射、参数默认值一律脚本生成，不手抄</td>
</tr>
</tbody></table>
<h2 id="其他入口"><a href="#其他入口" class="headerlink" title="其他入口"></a>其他入口</h2><ul>
<li><a href="/">全部文章</a>　按时间倒序</li>
<li><a href="/tags/">标签</a>　按主题聚类</li>
<li><a href="/archives/">归档</a>　按年月</li>
</ul>

