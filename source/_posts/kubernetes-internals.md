---
title: "Kubernetes 内部机制 · 一个 Pod 的 17 步接力"
date: 2026-12-02 17:10:00
updated: 2026-12-02 17:19:59
categories:
  - ["源码分析", "容器编排"]
tags:
  - "源码分析"
  - "Kubernetes"
  - "etcd"
  - "调度器"
  - "kubelet"
  - "CRI"
comments: true
---

<p>读完 K8s 源码的人常说”太大了”。但真相可能相反：它是<strong>把一件小事拆成了 17 个环节</strong>，每个环节都小到可以单独读完。这件小事叫”让一个 Pod 跑起来”。</p>
<p>这份导读不追求覆盖全仓库，只做一件事：让你在脑子里放一张图 —— 一个 YAML 从按下回车，到容器真正 running，中间经过了谁的手、谁在等谁、卡在哪一环该看哪里。</p>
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
<td><code>/Users/cooldercoolder/git/kubernetes</code></td>
</tr>
<tr>
<td>版本</td>
<td><code>v1.38.0-beta.0</code></td>
</tr>
<tr>
<td>commit</td>
<td><code>4738781fff52b9985c3bbf68e3a745a6e974a414</code>（2026-12-01）</td>
</tr>
<tr>
<td>规模</td>
<td>13,981 个 Go 文件 &#x2F; 4,225,855 行（不含 vendor）</td>
</tr>
<tr>
<td>体量分布</td>
<td>staging 2.04M 行 · pkg 1.45M 行 · test 0.57M 行</td>
</tr>
</tbody></table>
<p><strong>在线课程</strong>：<a href="/course/kubernetes-internals/index.html">读懂 Kubernetes 内部机制</a></p>
<h2 id="这一版和网上文章不一样的两处"><a href="#这一版和网上文章不一样的两处" class="headerlink" title="这一版和网上文章不一样的两处"></a>这一版和网上文章不一样的两处</h2><p>如果你照着一篇 2023 年的博客去找函数，很可能会扑空。这版有两处重构：</p>
<ol>
<li><strong>调度主流程搬家了</strong>。<code>schedule_one.go</code> 现在只剩编排（<code>ScheduleOne</code> → <code>scheduleOnePod</code> → <code>schedulingCycle</code> &#x2F; <code>bindingCycle</code>），真正的过滤打分在 <code>pkg/scheduler/algorithm.go:162 SchedulePod</code>。而 <code>ScheduleOne</code> 已按实体类型分派，除了 Pod 还能处理 <code>QueuedPodGroupInfo</code> —— Gang 调度进了主流程。</li>
<li><strong>etcd 写入换了门面</strong>。<code>etcd3/store.go:336</code> 调的是 <code>client.Kubernetes.OptimisticPut</code>，不是裸 <code>clientv3.Txn</code>。实现在 <code>vendor/go.etcd.io/etcd/client/v3/kubernetes/client.go:83</code>，展开就是一句 <code>If(ModRevision(key) == expectedRevision).Then(Put)</code>。</li>
</ol>
<p>第二点特别值得说：<strong>K8s 的乐观并发没有任何锁</strong>。<code>resourceVersion</code> 就是 etcd 的 <code>ModRevision</code>，更新冲突只是这个比较失败了。理解这一点，”为什么改 CRD 会 409”就不再是玄学。</p>
<h2 id="课程的九个模块"><a href="#课程的九个模块" class="headerlink" title="课程的九个模块"></a>课程的九个模块</h2><table>
<thead>
<tr>
<th>节</th>
<th>主题</th>
<th>一句话</th>
</tr>
</thead>
<tbody><tr>
<td>00</td>
<td>全景与读法</td>
<td>六个进程，六种活法；三条可信度怎么标</td>
</tr>
<tr>
<td>01</td>
<td>架构与进程模型</td>
<td>一切经过 apiserver；无状态与有状态的边界在哪</td>
</tr>
<tr>
<td>02</td>
<td><strong>主流程：一次 apply</strong></td>
<td>17 步动画，可单步、可自动、可切快慢路径</td>
</tr>
<tr>
<td>03</td>
<td>存储层</td>
<td>etcd 只存 key→字节，读的人却从不直接找它</td>
</tr>
<tr>
<td>04</td>
<td>协议栈</td>
<td>对外只有带 watch 的 REST；gRPC 只在内部</td>
</tr>
<tr>
<td>05</td>
<td>执行引擎</td>
<td>kubelet 不认识 Docker，只认识 CRI；靠反复对账</td>
</tr>
<tr>
<td>06</td>
<td>高性能路径</td>
<td>四个机制：缓存、抽样、排队、批量复用</td>
</tr>
<tr>
<td>07</td>
<td>资源控制</td>
<td>requests 决定去哪，limits 决定怎么死</td>
</tr>
<tr>
<td>08</td>
<td>CLI 与运维</td>
<td>describe &#x2F; events &#x2F; 日志级别，各自看的是哪一层</td>
</tr>
<tr>
<td>09</td>
<td>构建与测试</td>
<td><code>make all WHAT=cmd/kubelet</code>，不编全部</td>
</tr>
</tbody></table>
<h2 id="三个我认为最容易被讲错的地方"><a href="#三个我认为最容易被讲错的地方" class="headerlink" title="三个我认为最容易被讲错的地方"></a>三个我认为最容易被讲错的地方</h2><p><strong>其一，过滤器链不是”14 层”。</strong> 脚本统计 <code>DefaultBuildHandlerChain</code> 里有 38 次 <code>handler = </code> 赋值：11 次是纯延迟埋点，27 次是真正的过滤器包裹；再叠加 3 组二选一（APF vs max-inflight、两种 impersonation、两种 authorization）和 5 处按配置启用，<strong>运行时实际是 19–24 层</strong>，浮动的。</p>
<p><strong>其二，调度不会遍历所有节点。</strong> 默认 <code>percentageOfNodesToScore=0</code> 不是”不打分”，而是走自适应公式：</p>
<figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br></pre></td><td class="code"><pre><span class="line">percentage = max(50 - numAllNodes/125, 5)</span><br></pre></td></tr></table></figure>

<p>500 节点只评估 46%，但无论百分比多小，至少找 100 个可行节点。所以小集群等于全量、大集群不线性变慢。这就是”调度器为什么扛得住大集群”的机制级答案。</p>
<p><strong>其三，feature gate 不是编译开关。</strong> Go 没有 <code>#ifdef</code>。关掉一个 gate 只是让 <code>Enabled()</code> 返回 false，二进制里两份代码都在 —— 这也解释了为什么你能给编好的二进制传 <code>--feature-gates</code> 改变行为。</p>
<h2 id="关于行号"><a href="#关于行号" class="headerlink" title="关于行号"></a>关于行号</h2><p>页面里每条结论后面都有 <code>文件:行号</code>，点一下可复制路径。这些行号不是我手抄的：</p>
<ul>
<li><code>tools/scan.py</code> 扫源码，产出 139 个符号行号、212 个 flag、89 条默认值赋值、234 个 feature gate、7 个结构体字段；</li>
<li><code>tools/refs.py</code> 做引用校验，<code>line_ref()</code> 会真去读那一行、确认包含预期文本；</li>
<li><code>tools/build_data.py</code> 装配数据，任一引用失效就构建失败。</li>
</ul>
<p>开发过程中这套机制抓出了我 6 个手误（行号偏一行、符号名记错），也提前暴露了 21 个在 1.38 里已不存在的函数名。<strong>所以页面上的行号是构建时从源码读出来的，不是写文章时抄的。</strong></p>
<p>自检清单在课程第 14 节：15 条”源码支撑”、2 条”注释说明”、2 条”推断”、2 条”未确认”。标”未确认”的两条（Events 默认 TTL、apiserver 是否有内置 6443）我没有找到证据，就照实写了，没有编。</p>

