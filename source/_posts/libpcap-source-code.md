---
title: "libpcap 源码学习报告 · 从一个 pcap_t 到内核环形缓冲"
date: 2026-12-01 17:20:00
updated: 2026-12-02 16:42:52
categories:
  - ["源码分析", "网络抓包"]
tags:
  - "源码分析"
  - "libpcap"
  - "BPF"
  - "抓包"
  - "AF_PACKET"
  - "tcpdump"
comments: false
---

<p>libpcap 的 API 看起来简单到没什么可读的：一堆 <code>pcap_set_xxx</code> 加一个回调循环。但它的设计全压在<strong>一个对象</strong>上——<code>struct pcap</code> 的 65 个字段里有 27 个是函数指针，用一张手写的函数指针表模拟虚函数，让 Linux 的 <code>AF_PACKET</code>、BPF、DPDK、netmap、rpcap 远程抓包、Windows 的 NPF 共用同一套接口。</p>
<p>这份报告的目标不是”读完 6 万行”，而是先建心智模型：<code>pcap_create</code> 只填默认值，一个系统调用都不发；<code>pcap_activate</code> 才真正打开设备、<code>mmap</code> 一块环形缓冲；之后每次 <code>pcap_dispatch</code> 基本只是从环里搬指针。看懂这条线，很多”为什么设了 timeout 却还是立刻返回”的问题自己就有答案了。</p>
<span id="more"></span>

<h2 id="基线"><a href="#基线" class="headerlink" title="基线"></a>基线</h2><table>
<thead>
<tr>
<th>项目</th>
<th>数值</th>
</tr>
</thead>
<tbody><tr>
<td>源码</td>
<td><code>/Users/cooldercoolder/git/libpcap</code></td>
</tr>
<tr>
<td>commit</td>
<td><code>15021c44</code>（2024-10-14，<em>Remove DAG card support on Windows</em>）</td>
</tr>
<tr>
<td>版本</td>
<td>1.11.0-PRE-GIT（<code>git describe</code> 为 <code>libpcap-1.10-bp-1294-g15021c44</code>）</td>
</tr>
<tr>
<td>规模</td>
<td>46 个 <code>.c</code> + 44 个 <code>.h</code>，64,684 行</td>
</tr>
<tr>
<td>后端</td>
<td>25 个 <code>pcap-*.c</code>：Linux &#x2F; BPF &#x2F; DPDK &#x2F; netmap &#x2F; rpcap &#x2F; NPF &#x2F; DAG &#x2F; USB &#x2F; Bluetooth …</td>
</tr>
<tr>
<td>核心文件</td>
<td><code>gencode.c</code> 10,642 行 · <code>pcap-linux.c</code> 5,898 行 · <code>pcap.c</code> 5,076 行 · <code>optimize.c</code> 3,080 行 · <code>sf-pcapng.c</code> 1,516 行 · <code>savefile.c</code> 690 行</td>
</tr>
<tr>
<td>关键结构体</td>
<td><code>struct pcap</code> 65 字段（<code>pcap-int.h:220-367</code>）、<code>struct pcap_linux</code> 23 字段（<code>pcap-linux.c:186</code>）</td>
</tr>
<tr>
<td>硬上限</td>
<td><code>MAXIMUM_SNAPLEN</code> &#x3D; 262144（<code>pcap-int.h:151</code>）</td>
</tr>
</tbody></table>
<h2 id="已产出模块"><a href="#已产出模块" class="headerlink" title="已产出模块"></a>已产出模块</h2><table>
<thead>
<tr>
<th>#</th>
<th>模块</th>
<th>一句话重点</th>
<th>页面</th>
</tr>
</thead>
<tbody><tr>
<td>01</td>
<td>整体架构与进程&#x2F;线程模型</td>
<td>一个巨型结构体 + 27 个函数指针当 vtable；全仓没有 <code>pthread_create</code>，libpcap 不替你起线程</td>
<td><a href="/course/libpcap/arch.html">进入</a></td>
</tr>
<tr>
<td>02</td>
<td>创建与抓包主流程</td>
<td>可播放动画：15 步慢路径 &#x2F; 6 步快路径；<code>create</code> 不碰内核，<code>activate</code> 才 <code>mmap</code> 环</td>
<td><a href="/course/libpcap/flow.html">进入</a></td>
</tr>
<tr>
<td>03</td>
<td>存储与文件格式</td>
<td>savefile 靠一张魔数分发表认格式；<strong>libpcap 1.11 只读 pcapng，不写</strong></td>
<td><a href="/course/libpcap/format.html">进入</a></td>
</tr>
<tr>
<td>04</td>
<td>对外协议栈</td>
<td>过滤 DSL 三层限定词（pqual&#x2F;dqual&#x2F;aqual）；rpcap 8 字节头，默认端口 2002</td>
<td><a href="/course/libpcap/proto.html">进入</a></td>
</tr>
<tr>
<td>05</td>
<td>底层执行引擎</td>
<td><code>pcap_compile</code> 六步主干；BPF 虚拟机两个寄存器 + 一个数组，<strong>越界读即拒</strong></td>
<td><a href="/course/libpcap/engine.html">进入</a></td>
</tr>
<tr>
<td>06</td>
<td>高性能路径</td>
<td>逐层算开销账：Linux 是”一次拷贝 + 零系统调用”，DPDK 反而<strong>不是</strong>零拷贝</td>
<td><a href="/course/libpcap/fastpath.html">进入</a></td>
</tr>
<tr>
<td>07</td>
<td>资源控制</td>
<td>没有 QoS、没有限流、没有调度器；真正能控的只有 4 个旋钮</td>
<td><a href="/course/libpcap/resource.html">进入</a></td>
</tr>
<tr>
<td>08</td>
<td>命令行与运维入口</td>
<td>12 个 testprog 各自能干什么；rpcapd 的服务化与开关</td>
<td><a href="/course/libpcap/cli.html">进入</a></td>
</tr>
<tr>
<td>09</td>
<td>构建测试与调试</td>
<td>21 个 CMake 选项，其中<strong>只有 4 个会改变运行时行为</strong></td>
<td><a href="/course/libpcap/build.html">进入</a></td>
</tr>
</tbody></table>
<p>行前提醒：本站<a href="/course/libpcap/index.html">全景架构图</a>的节点可以点，四层（API &#x2F; ops 表 &#x2F; 后端 &#x2F; 内核）一次看全，是理解全局最快的方式。</p>
<h2 id="手册"><a href="#手册" class="headerlink" title="手册"></a>手册</h2><table>
<thead>
<tr>
<th>页面</th>
<th>内容</th>
</tr>
</thead>
<tbody><tr>
<td><a href="/course/libpcap/params.html">参数手册</a></td>
<td>19 项公开 API 调参项，按”影响大 &#x2F; 常调 &#x2F; 易误解”筛选，支持搜索、标签筛选、排序、展开</td>
</tr>
<tr>
<td><a href="/course/libpcap/structs.html">结构体浏览器</a></td>
<td>6 个结构体共 102 个字段，带行号、原样类型、是否指针、条件编译归属</td>
</tr>
<tr>
<td><a href="/course/libpcap/glossary.html">术语表</a></td>
<td>20 条术语中英对照，附源码位置；末尾三组易混淆概念对照</td>
</tr>
<tr>
<td><a href="/course/libpcap/check.html">自检清单</a></td>
<td>61 条结论逐条标注可信度与依据，方法学局限也写在上面</td>
</tr>
</tbody></table>
<h2 id="四个最容易误判的点"><a href="#四个最容易误判的点" class="headerlink" title="四个最容易误判的点"></a>四个最容易误判的点</h2><p><strong>① timeout 不是循环周期。</strong></p>
<p>很多人以为 <code>pcap_set_timeout(100)</code> 能让 <code>pcap_dispatch</code> 每 100 ms 返回一次。看 <code>pcap.c:2937-2939</code>：</p>
<figure class="highlight c"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br></pre></td><td class="code"><pre><span class="line"><span class="keyword">do</span> &#123;</span><br><span class="line">    n = p-&gt;read_op(p, cnt, callback, user);</span><br><span class="line">&#125; <span class="keyword">while</span> (n == <span class="number">0</span>);</span><br></pre></td></tr></table></figure>

<p>底层返回 0 就立刻重试，压根不给你返回的机会。<code>timeout</code> 只是交给内核的”等多久算超时”，真正能周期返回的是 <code>pcap_setnonblock</code> + 自己轮询，或者用 <code>pcap_breakloop</code> 打断。</p>
<p><strong>② 设内核过滤器，会丢掉已经排队的包。</strong></p>
<p><code>pcap-linux.c:5744-5747</code> 的注释原话：*”We therefore discard all packets queued up on the socket when setting a kernel filter.”* 所以”先开抓、再 <code>pcap_setfilter</code>、然后发现开头几个包凭空消失”是设计如此，不是 bug。想一个不丢，就得在 <code>pcap_activate</code> 之前把过滤器编好。</p>
<p><strong>③ DPDK 后端不是零拷贝。</strong></p>
<p>直觉上 DPDK 该最快，但 <code>pcap-dpdk.c:278</code> 用 <code>rte_memcpy</code> 把 mbuf 链线化成连续内存——因为 libpcap 的交付契约是”一段连续 buffer + 一个 <code>pcap_pkthdr</code>“，scattered mbuf 交不出去。真正的零拷贝在 netmap 后端那边。</p>
<p><strong>④ libpcap 1.11 不写 pcapng。</strong></p>
<p><code>sf-pcapng.c</code> 里只有读路径，没有任何 <code>pcap_dump</code> 系列实现。写出来的永远是 classic pcap（24 字节全局头 + 16 字节包记录头 + 裸字节）。要 pcapng 的注释、多接口、纳秒时间戳，得换库或自己写。</p>
<h2 id="源码引用约定"><a href="#源码引用约定" class="headerlink" title="源码引用约定"></a>源码引用约定</h2><ul>
<li>每条结论后标 <code>路径:行号</code>，能定位到函数就标 <code>路径:函数名</code>；</li>
<li>标注区分三类：<strong>源码明确</strong>（有代码可指）&#x2F; <strong>注释说明</strong>（引作者原话）&#x2F; <strong>推断</strong>（我的判断，附推理依据）；</li>
<li>涉及内核内部实现的一律写”未在源码中确认”——<code>tpacket_rcv</code>、<code>SO_ATTACH_FILTER</code> 的内核侧行为都不在这个仓库里，本仓库只有调用方和 uAPI；</li>
<li>结构体字段表、函数行号、参数默认值<strong>全部由脚本从源码解析生成</strong>，不手抄。</li>
</ul>
<h2 id="建议的读法"><a href="#建议的读法" class="headerlink" title="建议的读法"></a>建议的读法</h2><p>如果你只想解决手上的问题：先看<a href="/course/libpcap/flow.html">主流程</a>那 15 步，再翻<a href="/course/libpcap/params.html">参数手册</a>里带”易误解”标签的几条，八成够了。</p>
<p>如果要改代码或者给别人讲清楚：按 <code>架构 → 主流程 → 执行引擎 → 高性能路径</code> 的顺序走，中间不要跳。<code>ops</code> 表那一节（<a href="/course/libpcap/arch.html">模块 01</a>）是后面所有内容的地基——不理解”激活时后端覆盖函数指针”这件事，看 <code>pcap-linux.c</code> 会觉得到处都是莫名其妙的空函数。</p>

