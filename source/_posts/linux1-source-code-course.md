---
title: "Linux 1.0 源码漫游 · 十课"
date: 2026-11-17 14:10:00
updated: 2026-11-17 13:59:38
categories:
  - ["源码分析", "Linux 1.0"]
tags:
  - "Linux内核"
  - "源码分析"
  - "x86汇编"
  - "保护模式"
  - "进程调度"
  - "文件系统"
comments: true
---

<p>1994 年 3 月 14 日发布的 Linux 1.0.0，506 个源文件、170,581 行代码。它没有 <code>arch/</code> 目录，没有 <code>goodness()</code>，没有 bdflush 守护进程，甚至注释里都有写错的段选择子编号——但它是现代 Linux 全部机制的<strong>原点</strong>。</p>
<p>这套课的目标不是”读完”，而是<strong>读懂</strong>：十节课走完主干，每一处结论都标 <code>文件:行号</code>，你可以打开编辑器一行行对。</p>
<span id="more"></span>

<h2 id="课程数据"><a href="#课程数据" class="headerlink" title="课程数据"></a>课程数据</h2><table>
<thead>
<tr>
<th>项目</th>
<th>数值</th>
</tr>
</thead>
<tbody><tr>
<td>源码版本</td>
<td>Linux 1.0.0（1994-03-14）</td>
</tr>
<tr>
<td>源文件 &#x2F; 代码行</td>
<td>506 个 &#x2F; 170,581 行</td>
</tr>
<tr>
<td>课程数</td>
<td>10 课</td>
</tr>
<tr>
<td>总时长</td>
<td>约 8.3 小时（500 分钟）</td>
</tr>
<tr>
<td>每课结构</td>
<td>直觉类比 → 逐行代码 → 动手题 → 自测</td>
</tr>
</tbody></table>
<h2 id="十课目录"><a href="#十课目录" class="headerlink" title="十课目录"></a>十课目录</h2><table>
<thead>
<tr>
<th>#</th>
<th>标题</th>
<th>时长</th>
<th>难度</th>
<th>核心文件</th>
</tr>
</thead>
<tbody><tr>
<td>01</td>
<td><a href="/course/linux1/lesson01.html">仓库全景与构建</a></td>
<td>35′</td>
<td>★★</td>
<td><code>Makefile</code> <code>tools/build.c</code> <code>zBoot/</code></td>
</tr>
<tr>
<td>02</td>
<td><a href="/course/linux1/lesson02.html">启动（上）· 切保护模式</a></td>
<td>45′</td>
<td>★★☆</td>
<td><code>boot/bootsect.S</code> <code>boot/setup.S</code></td>
</tr>
<tr>
<td>03</td>
<td><a href="/course/linux1/lesson03.html">启动（下）· 走到 main</a></td>
<td>50′</td>
<td>★★★</td>
<td><code>boot/head.S</code> <code>zBoot/head.S</code> <code>init/main.c</code></td>
</tr>
<tr>
<td>04</td>
<td><a href="/course/linux1/lesson04.html">中断与异常</a></td>
<td>50′</td>
<td>★★★</td>
<td><code>kernel/traps.c</code> <code>irq.c</code> <code>sys_call.S</code></td>
</tr>
<tr>
<td>05</td>
<td><a href="/course/linux1/lesson05.html">进程与调度</a></td>
<td>50′</td>
<td>★★★</td>
<td><code>kernel/sched.c</code> <code>fork.c</code> <code>exit.c</code></td>
</tr>
<tr>
<td>06</td>
<td><a href="/course/linux1/lesson06.html">内存管理</a></td>
<td>55′</td>
<td>★★★★</td>
<td><code>mm/memory.c</code> <code>mm/swap.c</code></td>
</tr>
<tr>
<td>07</td>
<td><a href="/course/linux1/lesson07.html">文件系统（上）· VFS</a></td>
<td>50′</td>
<td>★★★</td>
<td><code>fs/open.c</code> <code>fs/namei.c</code> <code>fs/inode.c</code></td>
</tr>
<tr>
<td>08</td>
<td><a href="/course/linux1/lesson08.html">文件系统（下）· Minix</a></td>
<td>50′</td>
<td>★★★</td>
<td><code>fs/minix/*</code> <code>fs/super.c</code></td>
</tr>
<tr>
<td>09</td>
<td><a href="/course/linux1/lesson09.html">驱动与系统调用</a></td>
<td>55′</td>
<td>★★★★</td>
<td><code>fs/read_write.c</code> <code>drivers/block/hd.c</code></td>
</tr>
<tr>
<td>10</td>
<td><a href="/course/linux1/lesson10.html">综合复盘</a></td>
<td>60′</td>
<td>★★</td>
<td>启动时间轴 · 进程生命周期 · 术语表</td>
</tr>
</tbody></table>
<p>也可以从<a href="/course/linux1/index.html">课程首页</a>进入，那里有学习地图和目录结构总览。</p>
<h2 id="课程按什么顺序排"><a href="#课程按什么顺序排" class="headerlink" title="课程按什么顺序排"></a>课程按什么顺序排</h2><p>不是十个平行话题，是一条依赖链——后一课用前一课的东西当工具：</p>
<ul>
<li><strong>先能开机</strong>，才有中断（02 → 04）</li>
<li><strong>先有中断</strong>，才有进程（04 → 05）</li>
<li><strong>先有进程</strong>，才有内存管理和文件系统（05 → 06 → 07）</li>
<li><strong>最后</strong>才轮到一个 <code>write()</code> 从用户态走到硬盘（08 → 09）</li>
</ul>
<p>如果只有一小时复习，就倒着读：从第 9 课往上追，每追一格问一句”它凭什么能这么做”。追到第 2 课你会发现，所有答案都收敛到两张表——<strong>GDT</strong> 和 <strong>IDT</strong>。</p>
<h2 id="三条阅读原则"><a href="#三条阅读原则" class="headerlink" title="三条阅读原则"></a>三条阅读原则</h2><ol>
<li><strong>先直觉，后代码。</strong> 每课都从生活类比开始，类比讲不通的地方才是代码该出场的地方。</li>
<li><strong>每行结论带坐标。</strong> 所有结论标 <code>文件:行号</code>，不用信我，去对源码。</li>
<li><strong>一课一停。</strong> 每课末尾有三道动手题和自测题，答完再往下，贪多必忘。</li>
</ol>
<h2 id="几个容易记错的点"><a href="#几个容易记错的点" class="headerlink" title="几个容易记错的点"></a>几个容易记错的点</h2><p>备课过程中真实踩过的坑，提前说，省你时间：</p>
<ul>
<li><code>-Ttext 100000</code> 是<strong>十六进制</strong>，等于 1048576 &#x3D; 1MB，不是 10 万字节。</li>
<li>代码里有<strong>两个</strong> <code>startup_32</code>：<code>zBoot/head.S:23</code>（0x1000，负责解压）和 <code>boot/head.S:31</code>（0x100000，负责开分页）。</li>
<li><code>sched.h:326-338</code> 那段注释把内核代码段的 GDT 项号写错了（说第 1 项，实际第 2 项）。<strong>注释可以错，代码不会。</strong></li>
<li>1.0 里<strong>没有</strong> <code>goodness()</code> 函数，那是 2.x 才有的；也<strong>没有</strong> bdflush 守护进程，<code>sys_bdflush</code> 直接指向 <code>sys_ni_syscall</code>。</li>
<li>Minix 文件系统单文件上限算术上是 256MB，真实天花板是 <strong>64MB</strong>——<code>unsigned short i_zone[]</code> 装不下更大的块号。这就是 ext2 出现的直接原因。</li>
</ul>
<hr>
<p>源码路径：<code>~/git/linux/linux1_0</code>。全部页面为自包含 HTML，可离线阅读。</p>

