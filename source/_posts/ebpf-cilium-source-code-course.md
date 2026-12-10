---
title: "eBPF + Cilium 源码课 · 一个包从网卡到 Pod 的内核旁路之旅"
date: 2026-12-08 14:00:00
updated: 2026-12-08 14:18:11
categories:
  - ["源码分析", "内核网络"]
tags:
  - "源码分析"
  - "Kubernetes"
  - "内核网络"
  - "eBPF"
  - "Cilium"
  - "libbpf"
  - "XDP"
comments: true
---

<p>一个发往 ClusterIP 的包，怎么绕过 iptables 和 kube-proxy，直接在内核里被改写、转发、送进 Pod？答案横跨三层：<strong>内核 eBPF</strong>（verifier 安检 + JIT 编译 + map 共享状态）提供「安全的内核内可编程」，<strong>libbpf</strong>（C 生态标准加载器）把 ELF 装进内核，<strong>Cilium</strong>（Go agent + BPF C 程序）把这套机制用成 K8s 的网络数据面。</p>
<p>这份导读面向「会 C 和 Linux 命令行，但没接触过 eBPF 与 Cilium」的读者。不要求改源码，只要求读完脑子里有一张图：一个包从 connect() 到进 Pod，中间经过了谁的手、状态存在哪、卡在哪一环该看哪里。三层各占约三分之一。</p>
<span id="more"></span>

<h2 id="基线"><a href="#基线" class="headerlink" title="基线"></a>基线</h2><table>
<thead>
<tr>
<th>项目</th>
<th>数值</th>
</tr>
</thead>
<tbody><tr>
<td>Cilium</td>
<td><code>~/git/cilium-tar</code> · <code>v1.20.5</code> · commit <code>a5d08be2</code>（2026-11-16）· BPF 93,711 行 &#x2F; Go 123,276 行</td>
</tr>
<tr>
<td>libbpf</td>
<td><code>~/git/libbpf</code> · <code>1.9.0</code> · commit <code>4f05fb0</code>（2026-11-18）· 53,802 行</td>
</tr>
<tr>
<td>内核 eBPF</td>
<td><code>~/git/linux-bpf-tar</code> · master <code>36727e33d</code>（7.4.0-rc6，2026-12-07）· kernel&#x2F;bpf 等 130,314 行</td>
</tr>
<tr>
<td>Cilium eBPF 库</td>
<td><code>github.com/cilium/ebpf v0.22.0</code>（Go，<strong>不是</strong> libbpf）</td>
</tr>
</tbody></table>
<p><strong>在线课程</strong>：<a href="/course/ebpf-cilium/index.html">eBPF + Cilium 源码课</a>（交互式：三层可点击架构图、20 步动画、21 个结构体浏览器、22 个策展参数 + 442 个 agent flag + 90 个 map 全量表、49 条自检清单）</p>
<h2 id="先建立心智模型：三层分工"><a href="#先建立心智模型：三层分工" class="headerlink" title="先建立心智模型：三层分工"></a>先建立心智模型：三层分工</h2><p>把内核想成一栋大楼：</p>
<ul>
<li><strong>内核 eBPF 是许可制度</strong>：verifier 是安检（逐指令走所有分支，证明无越界&#x2F;死循环&#x2F;未初始化），JIT 是把审批通过的图纸施工成真正的门，map 是楼内共享储物柜（用户态和 BPF 程序都能读写），helper 是你能按的电梯按钮（白名单内的内核功能）。<strong>BPF 程序不能随便调内核函数，只能调 helper。</strong></li>
<li><strong>libbpf 是 C 施工队</strong>：把 clang 编出的 ELF 拆开（找 SEC 段、BTF 类型、重定位记录），创建 map、做 CO-RE 字段重定位、调 bpf() 加载、attach 到钩子。<strong>注意：Cilium 不用 libbpf，用的是 Go 的 cilium&#x2F;ebpf——两条生态，机制同源。</strong></li>
<li><strong>Cilium 是物业公司</strong>：Go agent watch K8s，把 Service&#x2F;Policy&#x2F;identity 写进 map；clang 把 bpf_lxc.c&#x2F;bpf_host.c&#x2F;bpf_sock.c 按需编成程序挂到 tc&#x2F;XDP&#x2F;cgroup 钩子。包在内核里被 BPF 程序直接转发&#x2F;改写&#x2F;丢弃，<strong>绕过 iptables 和 kube-proxy</strong>。</li>
</ul>
<h2 id="三个我认为最容易被讲错的地方"><a href="#三个我认为最容易被讲错的地方" class="headerlink" title="三个我认为最容易被讲错的地方"></a>三个我认为最容易被讲错的地方</h2><ol>
<li><strong>「Cilium 用 libbpf」——错。</strong> Cilium 用 Go 的 <code>github.com/cilium/ebpf v0.22.0</code>（go.mod:21），不链接 C 的 libbpf。两者都调 bpf() syscall，机制同源但实现独立。</li>
<li><strong>「kube-proxy-replacement 默认开启」——错。</strong> v1.20.5 默认 <strong>false</strong>（pkg&#x2F;kpr&#x2F;kpr.go:25）。开启才用 BPF 替代 kube-proxy，且开启时自动带 socket LB（kpr.go:47-49）。</li>
<li><strong>「netkit 是默认 datapath」——错。</strong> 默认 <code>datapath-mode=veth</code>（defaults.go:245）。netkit 是可选新模式，需显式开启。</li>
</ol>
<h2 id="课程的九个模块"><a href="#课程的九个模块" class="headerlink" title="课程的九个模块"></a>课程的九个模块</h2><ol>
<li><strong>三层全景</strong>——内核 eBPF &#x2F; libbpf &#x2F; Cilium 的边界与进程模型</li>
<li><strong>主流程：20 步</strong>——加载期铺路（1-10）+ 运行期跑车（11-20），可单步动画</li>
<li><strong>状态层：map 即数据库</strong>——CT&#x2F;LB&#x2F;ipcache&#x2F;policy 全在内核 map，Go 写 BPF 读</li>
<li><strong>协议栈</strong>——bpf() syscall（42 cmd）、netlink attach、cgroup 钩子</li>
<li><strong>执行引擎</strong>——verifier 逐指令安检（1M 上限）→ JIT 翻译 x86</li>
<li><strong>高性能路径</strong>——XDP（免 skb）、socket LB（connect 时改写）、tail call（33 次）、redirect（跳协议栈）</li>
<li><strong>资源控制</strong>——硬上限 + 配额：verifier 1M、tail call 33、map 按内存比例、CT LRU</li>
<li><strong>运维排障</strong>——trace&#x2F;drop 事件、cilium monitor、bpftool、verifier 日志</li>
<li><strong>构建测试</strong>——Cilium 运行时 clang 按需编译、cilium&#x2F;ebpf 加载、原子替换</li>
</ol>
<h2 id="行号是脚本读出来的，不是手抄的"><a href="#行号是脚本读出来的，不是手抄的" class="headerlink" title="行号是脚本读出来的，不是手抄的"></a>行号是脚本读出来的，不是手抄的</h2><p><code>tools/scan.py</code> 扫描三个仓库生成 <code>facts.json</code>（符号行号、442 个 agent flag、90 个 BTF map、116 个 libbpf SEC 定义、内核 uapi 枚举与 map_ops 注册表、21 个结构体字段表）；<code>tools/build_data.py</code> 装配讲解时经 <code>refs.py</code> 逐条校验——行号对不上直接构建失败。全文 207 条引用全部过了这道闸。每条结论标三种可信度（源码明确&#x2F;注释原话&#x2F;推断），查不到的写「未在源码中确认」。49 条结论级说法在自检清单里可逐条去核。</p>
<h2 id="与已有文章的边界"><a href="#与已有文章的边界" class="headerlink" title="与已有文章的边界"></a>与已有文章的边界</h2><p>本站已有 <a href="/course/ovs/index.html">OVS 源码课</a>（内核 OVS 转发）与 <a href="/course/libpcap/index.html">libpcap 源码课</a>（抓包），均未覆盖 eBPF verifier&#x2F;JIT&#x2F;map 与 Cilium 的 kube-proxy 替换路径。本课是<strong>内核可编程网络视角</strong>：讲 eBPF 怎么让内核「安全地可编程」，Cilium 怎么用它替代 iptables&#x2F;kube-proxy 做 K8s 网络数据面。与 <a href="/course/kubernetes-internals/index.html">Kubernetes 内部机制</a>、<a href="/course/hami/index.html">HAMi</a> 的容器编排视角互补。</p>

