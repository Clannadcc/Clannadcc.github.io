---
title: "源码分析 · 栏目路线图"
date: 2026-11-17 14:00:00
updated: 2026-12-02 17:20:29
categories:
  - ["源码分析"]
tags:
  - "源码分析"
  - "Kubernetes"
  - "OVS"
  - "路线图"
comments: true
---

<p>这个栏目只做一件事：<strong>把一份真实工程的源码读薄</strong>。不是 API 用法，不是调优技巧，是”这段代码为什么必须这么写”。</p>
<p>记录一下栏目怎么组织、已完成的进度、以及后面 OVS 和 Kubernetes 打算怎么做，免得下次开工先花半小时想格式。</p>
<span id="more"></span>

<h2 id="分类结构"><a href="#分类结构" class="headerlink" title="分类结构"></a>分类结构</h2><p>站点按「领域 → 项目」两级分类，不搞更多层级（再深一层在列表页就看不清了）：</p>
<figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br><span class="line">4</span><br></pre></td><td class="code"><pre><span class="line">源码分析</span><br><span class="line">├── Linux 1.0          ← 已完结，10 课</span><br><span class="line">├── Open vSwitch       ← 进行中</span><br><span class="line">└── Kubernetes         ← 已发布（v1.38 控制面）</span><br></pre></td></tr></table></figure>

<p>新开一个项目就在 <code>源码分析</code> 下加一个二级分类，不要另起一级。一级分类留给”内容类型”（源码分析 &#x2F; 工具 &#x2F; 方法论），二级才是项目名。这样「整个站点有哪几类内容」永远是一眼能看完的。</p>
<h2 id="进度"><a href="#进度" class="headerlink" title="进度"></a>进度</h2><table>
<thead>
<tr>
<th>项目</th>
<th>版本 &#x2F; 规模</th>
<th>状态</th>
<th>产出</th>
</tr>
</thead>
<tbody><tr>
<td>Linux 1.0</td>
<td>1.0.0 · 506 文件 &#x2F; 17 万行</td>
<td>✅ 完结</td>
<td><a href="/post/linux1-source-code-course.html">十课课程</a></td>
</tr>
<tr>
<td>Open vSwitch</td>
<td>待定 · 数据平面核心</td>
<td>🚧 进行中</td>
<td>—</td>
</tr>
<tr>
<td>Kubernetes</td>
<td>v1.38.0-beta.0 · 1.4 万文件 &#x2F; 422 万行</td>
<td>✅ 已发布</td>
<td><a href="/post/kubernetes-internals.html">内部机制导读</a></td>
</tr>
</tbody></table>
<h2 id="OVS-打算怎么切"><a href="#OVS-打算怎么切" class="headerlink" title="OVS 打算怎么切"></a>OVS 打算怎么切</h2><p>OVS 的坑在于它有三层完全不同的世界，混着读一定读不下去：</p>
<ol>
<li><strong>用户态守护进程</strong>（<code>ovs-vswitchd</code>）——流表、OpenFlow、ofproto 抽象层。逻辑最重，但和内核无关。</li>
<li><strong>datapath 内核模块</strong>（<code>openvswitch.ko</code>）——收包、查 flow key、执行 actions。这是性能的真正来源。</li>
<li><strong>两者之间的 netlink 通道</strong>——<code>dpif-netlink</code>，也是”为什么改一条流表要几百微秒”的答案。</li>
</ol>
<p>按 1 → 3 → 2 的顺序读：先搞清楚”想要什么行为”，再看”怎么下发给内核”，最后看”内核怎么执行”。反过来读会卡在 megaflow 掩码上。</p>
<h2 id="Kubernetes-打算怎么切"><a href="#Kubernetes-打算怎么切" class="headerlink" title="Kubernetes 打算怎么切"></a>Kubernetes 打算怎么切</h2><p>K8s 代码量比 Linux 1.0 大两个数量级，只能挑主链路：</p>
<ul>
<li><strong>apiserver 的请求生命周期</strong>：一个 <code>create pod</code> 从 HTTP handler 到 etcd 到 watch 事件广播</li>
<li><strong>controller 的 reconcile 循环</strong>：为什么”事件驱动 + 定时全量”要同时存在</li>
<li><strong>kubelet 的 Pod 同步</strong>：从 <code>syncLoop</code> 到一个容器真的被 runtime 拉起来</li>
</ul>
<p>每个主题独立成篇，不追求覆盖全，追求”这条链路能自己讲清楚”。</p>
<h2 id="文章体例（给自己定的规矩）"><a href="#文章体例（给自己定的规矩）" class="headerlink" title="文章体例（给自己定的规矩）"></a>文章体例（给自己定的规矩）</h2><p>每篇源码分析都按这个骨架写，读者的预期才稳定：</p>
<ol>
<li><strong>直觉先行</strong>——先给一个生活类比或一张图，让人知道这东西在解决什么问题。</li>
<li><strong>带坐标</strong>——所有结论标 <code>文件:行号</code>（或 <code>函数名</code>），可核对，不许含糊说”大概在某处”。</li>
<li><strong>不套现代概念</strong>——读 1.0 就说 1.0 的话；现代内核的术语回填进去会掩盖真实的设计动机。</li>
<li><strong>一课一练</strong>——每篇末尾给 2–3 个能动手验证的任务，加几道自测题。</li>
<li><strong>写明版本</strong>——老代码必须有明确 commit &#x2F; 版本号，否则半年后自己都对不上。</li>
</ol>
<h2 id="目录约定"><a href="#目录约定" class="headerlink" title="目录约定"></a>目录约定</h2><ul>
<li>课程类长内容（多页、带自定义排版）放 <code>source/course/&lt;project&gt;/</code>，配 <code>skip_render</code>，按原样输出。</li>
<li>单篇分析放 <code>_posts/</code>，进分类、进搜索、进归档。</li>
<li>长课程在 <code>_posts/</code> 里只留<strong>一篇总览</strong>，指向课程页，不重复正文。</li>
</ul>
<p>这样站点首页和分类页不会被十篇同质文章刷屏，而深度内容仍然是完整的。</p>

