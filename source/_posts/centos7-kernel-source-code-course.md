---
title: "CentOS 7 内核源码导读 · 从一次 read() 走到底"
date: 2026-12-01 16:45:00
updated: 2026-12-01 16:45:47
categories:
  - ["源码分析", "Linux 内核"]
tags:
  - "CentOS7"
  - "Linux内核"
  - "源码分析"
  - "页缓存"
  - "CFS调度"
  - "TCP/IP"
  - "cgroup"
comments: true
---

<p>CentOS 7 用的是 <code>3.10.0-862</code>，一个被 RHEL 打了五年补丁的 3.10。1,908 万行 C 与 H 代码，38,198 个文件，其中 63% 在 <code>drivers/</code>——真正决定”系统怎么运转”的 <code>kernel/ + mm/ + fs/ + net/</code> 加起来不到 13%。</p>
<p>所以这份报告不按目录讲，按<strong>一条路径</strong>讲：一个字节从磁盘到你的 <code>buf</code>，中间经过了谁的锁、谁的队列、谁在什么时候被唤醒。看懂这条线，<code>write</code>、<code>mmap</code>、<code>recv</code> 都是它的变体。</p>
<span id="more"></span>

<h2 id="报告数据"><a href="#报告数据" class="headerlink" title="报告数据"></a>报告数据</h2><table>
<thead>
<tr>
<th>项目</th>
<th>数值</th>
</tr>
</thead>
<tbody><tr>
<td>源码版本</td>
<td>3.10.0-862.2.3.el7（RHEL 7.5）</td>
</tr>
<tr>
<td>文件与代码行</td>
<td>38,198 个 <code>.c</code> <code>.h</code>，19,083,101 行</td>
</tr>
<tr>
<td>已定位符号</td>
<td>153 个（函数 &#x2F; 结构体 &#x2F; 表）</td>
</tr>
<tr>
<td>解析结构体</td>
<td>19 个 &#x2F; 611 个字段</td>
</tr>
<tr>
<td>可查参数</td>
<td>276 个运行期 sysctl + 27 个编译期 Kconfig</td>
</tr>
<tr>
<td>默认值可溯源</td>
<td>247 个（其余 29 个显示”未确认”）</td>
</tr>
<tr>
<td>系统调用表</td>
<td>357 条（含 ABI 与表行号）</td>
</tr>
<tr>
<td>页面源码引用</td>
<td>148 处，全部由脚本解析，零手抄</td>
</tr>
</tbody></table>
<h2 id="十四个分节"><a href="#十四个分节" class="headerlink" title="十四个分节"></a>十四个分节</h2><table>
<thead>
<tr>
<th>#</th>
<th>内容</th>
<th>看点</th>
</tr>
</thead>
<tbody><tr>
<td>00</td>
<td><a href="/course/centos7-kernel/#p0">全景与读法</a></td>
<td>可点击架构图 · 仓库体量分布 · 可信度约定</td>
</tr>
<tr>
<td>01</td>
<td><a href="/course/centos7-kernel/#p1">架构与进程模型</a></td>
<td><code>task_struct</code> 195 字段 · 进程与线程只是 clone 标志不同</td>
</tr>
<tr>
<td>02</td>
<td><a href="/course/centos7-kernel/#p2">主流程：一次 read()</a></td>
<td><strong>分步动画，快&#x2F;慢路径可切换</strong> · 系统调用表浏览器</td>
</tr>
<tr>
<td>03</td>
<td><a href="/course/centos7-kernel/#p3">持久化：VFS &#x2F; ext4</a></td>
<td>四对象生命周期 · 延迟分配 · 回写时间线</td>
</tr>
<tr>
<td>04</td>
<td><a href="/course/centos7-kernel/#p4">协议栈：TCP&#x2F;IP</a></td>
<td>收包时序 · 头部预测快慢路径 · <code>sk_buff</code> 指针移动</td>
</tr>
<tr>
<td>05</td>
<td><a href="/course/centos7-kernel/#p5">执行引擎：调度 &#x2F; 内存</a></td>
<td>CFS 记账 · 伙伴系统与 SLUB · 水位</td>
</tr>
<tr>
<td>06</td>
<td><a href="/course/centos7-kernel/#p6">高性能：软中断 &#x2F; NAPI</a></td>
<td>10 轮上限 · per-CPU · GRO</td>
</tr>
<tr>
<td>07</td>
<td><a href="/course/centos7-kernel/#p7">资源控制：cgroup</a></td>
<td>组即调度实体 · shares 与 quota 的区别</td>
</tr>
<tr>
<td>08</td>
<td><a href="/course/centos7-kernel/#p8">运维入口：proc &#x2F; sysctl</a></td>
<td><code>ctl_table</code> 表驱动 · 写入路径</td>
</tr>
<tr>
<td>09</td>
<td><a href="/course/centos7-kernel/#p9">构建、测试与调试</a></td>
<td>Kbuild 三步 · ftrace &#x2F; kprobe &#x2F; kdump</td>
</tr>
<tr>
<td>10</td>
<td><a href="/course/centos7-kernel/#p10">数据结构浏览器</a></td>
<td>19 个结构体 611 字段，带行号，可搜</td>
</tr>
<tr>
<td>11</td>
<td><a href="/course/centos7-kernel/#p11">参数手册</a></td>
<td>可搜索&#x2F;筛选&#x2F;排序，按重要性排序</td>
</tr>
<tr>
<td>12</td>
<td><a href="/course/centos7-kernel/#p12">术语表</a></td>
<td>36 条中英对照</td>
</tr>
<tr>
<td>13</td>
<td><a href="/course/centos7-kernel/#p13">自检清单</a></td>
<td>20 条结论逐条标可信度 + 脚本校验表</td>
</tr>
</tbody></table>
<h2 id="怎么读"><a href="#怎么读" class="headerlink" title="怎么读"></a>怎么读</h2><p><strong>先看图，再看路，最后查表。</strong> 第 00 章那张架构图记住两条纵线（文件 &#x2F; 网络）和两层底座（内存 &#x2F; 调度中断），后面每一章都挂在这张图上。第 02 章是重心，动画走一遍比读十页文字管用。第 10–12 章是查表用的，不必一次读完。</p>
<h2 id="几个容易记错的点"><a href="#几个容易记错的点" class="headerlink" title="几个容易记错的点"></a>几个容易记错的点</h2><p>备课过程中真实踩过的坑，提前说，省你时间：</p>
<ul>
<li><strong>这个仓库没有汇编。</strong> <code>git ls-files &#39;*.S&#39;</code> 输出为空，<code>arch/x86/kernel/entry_64.S</code> 根本不存在。所以”用户态怎么掉进内核”那几条指令、中断入口的寄存器保存，一律标”未确认”，只用 <code>Documentation/x86/entry_64.txt</code> 的文档描述补位。</li>
<li><strong>3.10 的符号名和 4.x 不一样。</strong> 是 <code>do_fork</code> 不是 <code>_do_fork</code>，是 <code>do_sync_read</code> 不是 <code>new_sync_read</code>，是 <code>ext4_file_write</code> 不是 <code>ext4_file_write_iter</code>，是 <code>wb_writeback</code> 不是 <code>wb_workfn</code>，是 <code>run_ksoftirqd</code> 不是 <code>ksoftirqd()</code>。照着新书读老内核，会一路找不到函数。</li>
<li><strong><code>sched_latency_ns</code> 不是时间片。</strong> CFS 没有固定时间片，片长由 <code>sched_slice()</code> 按当前负载现算；这个 6ms 只是”目标调度周期”。</li>
<li><strong><code>somaxconn</code> 不是 SYN 队列。</strong> 它是 accept 队列（已完成三次握手的），半连接队列看 <code>tcp_max_syn_backlog</code>。</li>
<li><strong><code>dirty_expire_centisecs</code> 不决定何时开始写。</strong> 它只决定”最晚多久必须写”，什么时候开始写由 <code>dirty_background_ratio</code> 决定。</li>
<li><strong><code>swappiness</code> 不控制是否用 swap。</strong> 它只调”回收匿名页 vs 丢页缓存”的倾向，60 是默认值不是阈值。</li>
</ul>
<h2 id="数据是怎么来的"><a href="#数据是怎么来的" class="headerlink" title="数据是怎么来的"></a>数据是怎么来的</h2><p>页面里所有 <code>文件:行号</code> 都不是手打的。三个脚本：<code>scan_repo.py</code> 扫仓库出 <code>baseline.json</code>，<code>gen_data.py</code> 转成站点消费的 <code>data.js</code>，<code>verify.py</code> 在构建后校验”页面里每个引用是否真存在于数据中”——148 处引用、102 个唯一符号，0 处悬空。</p>
<p>如果某处条目在数据里查不到，页面会显示 **”未在源码中确认”**，而不是显示一个编出来的行号。</p>
<hr>
<p>全部页面为自包含 HTML（一个文件 + 三个静态资源），离线可开，支持深色模式和手机浏览。源码路径：<code>~/git/linux/centos7-kernel</code>。</p>

