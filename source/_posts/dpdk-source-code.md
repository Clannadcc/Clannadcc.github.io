---
title: "DPDK 源码学习报告 · 收发包全链路，从网线到网线"
date: 2026-12-08 13:40:00
updated: 2026-12-08 13:44:55
categories:
  - ["源码分析", "高性能网络"]
tags:
  - "源码分析"
  - "DPDK"
  - "PMD"
  - "mbuf"
  - "无锁队列"
  - "零拷贝"
  - "大页内存"
comments: false
---

<p>DPDK 的核心就一句话：<strong>内核不再碰网卡，用户态程序用独占的 CPU 核死循环轮询网卡队列，数据包通过 DMA 直接写进用户态大页内存里的 mbuf，全程零系统调用、零中断、零拷贝。</strong>但围绕这一句话，它长出了一套环境抽象层（EAL）、一个两 cacheline 布局的包描述符（mbuf）、一个三层借还的对象池（mempool）、一个四指针无锁环（rte_ring）、一层薄如纸的函数指针抽象（ethdev）和六十多个轮询驱动（PMD）。</p>
<p>这份报告以 <code>examples/l2fwd</code> 为主线，把”一个包从网线进、从网线出”的每一环拆到源码级。目标不是读完 300 万行，而是<strong>建立心智模型</strong>：先看全景，再看包的旅程，最后才进各模块。每条结论标 <code>文件:行号</code>，区分<strong>源码实现 &#x2F; 注释说明 &#x2F; 推断 &#x2F; 未确认</strong>四种可信度；结构性事实（字段表、行号映射、参数默认值）全部由脚本从源码解析生成，不手抄。</p>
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
<td><code>/Users/cooldercoolder/git/dpdk</code></td>
</tr>
<tr>
<td>commit</td>
<td><code>80ecef6d1f71fcebc0a51d7cabc51f73ee142ff2</code></td>
</tr>
<tr>
<td>版本</td>
<td>v24.03.0-rc3</td>
</tr>
<tr>
<td>主线</td>
<td><code>examples/l2fwd/main.c</code> 932 行（二层转发骨架）</td>
</tr>
<tr>
<td>驱动样本</td>
<td><code>drivers/net/ixgbe/ixgbe_rxtx.c</code>（Intel 10G 标量+向量路径）</td>
</tr>
<tr>
<td>关键文件</td>
<td><code>lib/eal/linux/eal.c</code> 1443 行 · <code>lib/mbuf/rte_mbuf_core.h</code> 771 行 · <code>lib/mempool/rte_mempool.h</code> 1995 行 · <code>lib/ethdev/rte_ethdev.h</code> 6924 行</td>
</tr>
<tr>
<td>事实生成</td>
<td><code>gen_facts.py</code> 解析出 27 个 mbuf 字段、37 个 EAL 长选项、23 个宏默认值、45 个函数行号映射</td>
</tr>
</tbody></table>
<h2 id="模块导览"><a href="#模块导览" class="headerlink" title="模块导览"></a>模块导览</h2><table>
<thead>
<tr>
<th>#</th>
<th>模块</th>
<th>一句话重点</th>
<th>页面</th>
</tr>
</thead>
<tbody><tr>
<td>00</td>
<td>收发包主流程</td>
<td>可播放动画：8 步标量路径 &#x2F; 向量路径切换，DMA→DD 位→mbuf 换血→攒批→门铃</td>
<td><a href="/course/dpdk/packet.html">进入</a></td>
</tr>
<tr>
<td>01</td>
<td>EAL 与线程模型</td>
<td><code>rte_eal_init</code> 20 余步流水；lcore&#x3D;绑死物理核的 pthread；VFIO 让用户态安全 DMA</td>
<td><a href="/course/dpdk/eal.html">进入</a></td>
</tr>
<tr>
<td>02</td>
<td>mbuf &#x2F; mempool</td>
<td>128B 描述符两条 cacheline；per-lcore 缓存让借还<strong>零原子操作</strong></td>
<td><a href="/course/dpdk/memory.html">进入</a></td>
</tr>
<tr>
<td>03</td>
<td>无锁 ring</td>
<td>CAS 只保护”预约”，搬运并行，tail 按序发布——附 8 步竞争动画</td>
<td><a href="/course/dpdk/ring.html">进入</a></td>
</tr>
<tr>
<td>04</td>
<td>ethdev 与 PMD</td>
<td>通用层只有函数指针一跳；ixgbe 收包五件事逐段拆解</td>
<td><a href="/course/dpdk/pmd.html">进入</a></td>
</tr>
<tr>
<td>05</td>
<td>高性能路径</td>
<td>SSE 一条指令处理 4 描述符；FAST_FREE 契约；RSS；LPM 查表</td>
<td><a href="/course/dpdk/fastpath.html">进入</a></td>
</tr>
<tr>
<td>06</td>
<td>运维与构建</td>
<td>testpmd、devbind&#x2F;hugepages 工具、meson 构建、无网卡 vdev 实验</td>
<td><a href="/course/dpdk/ops.html">进入</a></td>
</tr>
</tbody></table>
<p>行前提醒：<a href="/course/dpdk/index.html">全景架构图</a>节点可点击跳转，是建立全局印象最快的方式。</p>
<h2 id="工具页"><a href="#工具页" class="headerlink" title="工具页"></a>工具页</h2><table>
<thead>
<tr>
<th>页面</th>
<th>内容</th>
</tr>
</thead>
<tbody><tr>
<td><a href="/course/dpdk/structs.html">结构体浏览器</a></td>
<td>rte_mbuf &#x2F; rte_ring &#x2F; rte_mempool_cache 逐字段表格，含行号、条件编译分支、源码注释原文，<strong>脚本生成</strong></td>
</tr>
<tr>
<td><a href="/course/dpdk/params.html">参数手册</a></td>
<td>28 条精选参数按”影响大 &#x2F; 常调 &#x2F; 易误解”筛选 + 37 个 EAL 选项全量表 + 宏默认值表，可搜索&#x2F;筛选&#x2F;排序</td>
</tr>
<tr>
<td><a href="/course/dpdk/glossary.html">术语表</a></td>
<td>35 个术语中英对照，每条附源码位置</td>
</tr>
<tr>
<td><a href="/course/dpdk/check.html">自检清单</a></td>
<td>56 条关键结论逐条标注可信度，含已知局限的诚实声明</td>
</tr>
</tbody></table>
<h2 id="五个最值得记住的源码细节"><a href="#五个最值得记住的源码细节" class="headerlink" title="五个最值得记住的源码细节"></a>五个最值得记住的源码细节</h2><p><strong>① 收包的本质是”mbuf 换血”，不是拷贝。</strong><br><code>ixgbe_recv_pkts</code>（<code>ixgbe_rxtx.c:1784</code>）里，旧 mbuf 装着网卡 DMA 好的数据交给应用，同时从 mempool 拿一个新 mbuf 把它的 IOVA 填回描述符（<code>:1899-1905</code>）。交接的是指针，数据一直躺在大页里没动过——这就是零拷贝的实现形态。分配失败时<strong>不丢包</strong>：rx_tail 不推进，下轮重收（<code>:1846-1860</code> 注释原话 “This policy do not drop the packet”）。</p>
<p><strong>② DD 位是软硬件之间唯一的同步协议。</strong><br>网卡 DMA 完数据最后置 DD（Descriptor Done）位；CPU 见 DD 才读其它字段。源码用 volatile + acquire fence 双保险防乱序（<code>ixgbe_rxtx.c:1813-1836</code>），注释明确解释了为什么 “the DD status bit must not be read after any other descriptor fields”。没有中断、没有锁，就靠这一个 bit。</p>
<p><strong>③ 门铃寄存器要攒着按。</strong><br>每写一次 RDT&#x2F;TDT 都是一次几百 ns 的 PCIe 事务。ixgbe 攒够 <code>rx_free_thresh=32</code> 个空描述符才写一次 RDT（<code>ixgbe_rxtx.c:1971-1981</code>），而且写的是 <code>rx_id-1</code>——注释说这是防止 RDT&#x3D;&#x3D;RDH 被硬件误判为环满。应用侧同理：<code>tx_buffer</code> 攒 32 个包或超 100µs 才真正 <code>tx_burst</code>（<code>l2fwd/main.c:52,244-251</code>）。</p>
<p><strong>④ 无锁 ring 的 CAS 只保护”预约”。</strong><br><code>__rte_ring_move_prod_head</code>（<code>rte_ring_c11_pvt.h:55</code>）用 CAS 抢 head 区间，抢到后各线程<strong>并行</strong> memcpy 自己的槽位，最后 tail 必须等前序完成才能按序 release（<code>:15-29</code>）。临界区被压缩到一条指令，这是它比自旋锁队列快的根本原因。注意 SP&#x2F;SC 标志是<strong>正确性约束</strong>：设了 SP 再多线程入队，head 普通写直接互相覆盖。</p>
<p><strong>⑤ 热路径薄到只剩一次间接跳转。</strong><br><code>rte_eth_rx_burst</code>（<code>rte_ethdev.h:6079</code>）展开后就是 <code>rte_eth_fp_ops[port_id].rx_pkt_burst(qd, …)</code> 一跳。参数校验全包在 <code>#ifdef RTE_ETHDEV_DEBUG_RX</code> 里，默认构建不定义。fp_ops 表 RX&#x2F;TX 各占一条 cacheline（<code>rte_ethdev_core.h:87</code>），收包核只拉自己那 64 字节。</p>
<h2 id="三个最容易踩的坑"><a href="#三个最容易踩的坑" class="headerlink" title="三个最容易踩的坑"></a>三个最容易踩的坑</h2><p><strong>① <code>--no-huge</code> 不是”只是不用大页”。</strong><br>它连内存都缩到 64MB（<code>MEMSIZE_IF_NO_HUGE_PAGE</code>，<code>eal.c:58</code>），物理地址不稳定，物理网卡 DMA 基本不可用。只配 vdev 做功能冒烟。</p>
<p><strong>② ring 请求 1024 实际只能放 1023。</strong><br>默认 <code>capacity = size - 1</code>（留一格分辨满&#x2F;空，<code>rte_ring_core.h:126-128</code>）。要精确容量加 <code>RING_F_EXACT_SZ</code>，代价是内部向上取 2 的幂。</p>
<p><strong>③ 开了 MBUF_FAST_FREE 就不能发 clone 包。</strong><br>契约写在注释里（<code>rte_ethdev.h:1591-1595</code>）：同队列所有 mbuf 必须同池且 refcnt&#x3D;1。违约后果是驱动把不该还的对象还进池——池污染，随后随机崩溃。这是<strong>用契约换性能</strong>的设计，机制不校验，全靠应用自觉。</p>
<h2 id="与站内其它课程的关系"><a href="#与站内其它课程的关系" class="headerlink" title="与站内其它课程的关系"></a>与站内其它课程的关系</h2><p><a href="/course/libpcap/index.html">libpcap 课程</a>讲”包如何从内核拷到用户态”（慢），<a href="/course/ovs/index.html">OVS 课程</a>讲”内核流表缓存转发”（快），DPDK 则是”根本不让内核参与数据面”（更快）。三者对照读，Linux 网络栈的性能取舍就通了。</p>
<h2 id="方法与局限"><a href="#方法与局限" class="headerlink" title="方法与局限"></a>方法与局限</h2><ul>
<li>全部结构性事实由 <code>gen_facts.py</code> 从源码解析（字段表带条件编译分支标注，函数行号 45&#x2F;45 命中）。</li>
<li>驱动只逐行核验了 ixgbe；RTS&#x2F;HTS ring 变体、meter&#x2F;sched 库仅确认存在，未逐行核验。</li>
<li>无网卡 vdev 实验命令为组合推断，未实测（分析环境为 macOS）。</li>
<li>性能数量级（14.88Mpps@10G 等）为算术推断，非实测。</li>
<li>详见<a href="/course/dpdk/check.html">自检清单</a>：56 条结论逐条标注。</li>
</ul>

