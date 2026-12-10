---
title: "KubeVirt 全景源码课 · 一个 VMI 从 YAML 到 QEMU 的 13 段接力"
date: 2026-12-10 19:20:00
updated: 2026-12-10 19:20:00
categories:
  - ["源码分析", "虚拟化"]
tags:
  - "源码分析"
  - "KubeVirt"
  - "Kubernetes"
  - "虚拟化"
  - "libvirt"
  - "QEMU"
  - "virt-launcher"
comments: true
---

<p>虚拟机在 Kubernetes 里跑，这句话听起来像是把两种互相看不上的东西硬凑在一起：K8s 的世界里一切都是可随时杀掉的 Pod，虚拟机的世界里一台机器要活好几个月。KubeVirt 的解法不是改造任何一边，而是<strong>给每个 VMI 配一个专属 Pod，Pod 的寿命就是虚拟机的寿命</strong>——Pod 活着，QEMU 就活着；Pod 被杀，虚拟机跟着走。剩下所有复杂度，都是在处理「怎么让这两套生命周期严丝合缝地咬住」。</p>
<p>这份导读面向「会 C 和 Linux 命令行、用过 kubectl，但没接触过 KubeVirt」的读者。不要求改源码，只要求读完脑子里有一张图：一个写着 <code>kind: VirtualMachineInstance</code> 的 YAML 从按下回车到 QEMU 进程真正起来，中间经过了谁的手、谁在等谁、卡在哪一环该看哪里。</p>
<span id="more"></span>

<p><strong>在线课程</strong>：<a href="/course/kubevirt-internals/index.html">KubeVirt 全景源码课</a>（9 个模块 + 主流程分步动画 + 结构体浏览器 + 参数手册）</p>

<h2 id="基线"><a href="#基线" class="headerlink" title="基线"></a>基线</h2><table>
<thead>
<tr><th>项目</th><th>数值</th></tr>
</thead>
<tbody>
<tr><td>源码</td><td><code>/Users/clannad/git/kubevirt</code></td></tr>
<tr><td>commit</td><td><code>2f77bf7eb8a1</code>（2026-12-10，main）</td></tr>
<tr><td>Go 文件</td><td>2535</td></tr>
<tr><td>入口</td><td>6 个 <code>cmd/</code>（virt-api &#x2F; virt-controller &#x2F; virt-handler &#x2F; virt-launcher &#x2F; virt-operator &#x2F; virtctl）</td></tr>
</tbody></table>
<p>行号会随版本漂移。你 clone 的版本如果不同，先 <code>git log -1</code> 对比；符号名和文件路径仍然有效，这是本文引用的主要锚点。</p>

<h2 id="五个进程，各自只管一段"><a href="#五个进程，各自只管一段" class="headerlink" title="五个进程，各自只管一段"></a>五个进程，各自只管一段</h2>
<p>先把角色分清，后面所有流程才有地方挂。KubeVirt 不是一个单体，是五个 Go 二进制，各自以不同的 K8s 工作负载形态运行：</p>
<table>
<thead>
<tr><th>进程</th><th>形态</th><th>它管什么</th><th>它不管什么</th></tr>
</thead>
<tbody>
<tr><td><code>virt-operator</code></td><td>Deployment</td><td>装 KubeVirt 自己：CRD、webhook 证书、各组件 Deployment</td><td>不碰任何 VMI</td></tr>
<tr><td><code>virt-api</code></td><td>Deployment</td><td>聚合 API（<code>subresources.kubevirt.io</code>）、admission webhook、console&#x2F;VNC&#x2F;exec 代理</td><td>不做调度决策</td></tr>
<tr><td><code>virt-controller</code></td><td>Deployment</td><td>VMI &#x2F; VM &#x2F; 迁移 &#x2F; 驱逐的控制器循环，把 VMI 翻译成 Pod</td><td>不碰 libvirt，不碰 QEMU</td></tr>
<tr><td><code>virt-handler</code></td><td>DaemonSet</td><td>节点上的「眼睛」：watch 本机 Pod、维护 VMI 状态、给 launcher 下指令</td><td>不直接创建域</td></tr>
<tr><td><code>virt-launcher</code></td><td>每 VMI 一个 Pod</td><td>真正调用 libvirt、拉起 QEMU、当 QEMU 的父进程</td><td>不做集群级决策</td></tr>
</tbody></table>
<p>关键的一刀切在 <strong>virt-handler 和 virt-launcher 之间</strong>：handler 是 DaemonSet，一个节点一个，它知道本机有哪些 VMI；launcher 是每 VMI 一个，它是 QEMU 的父进程。两者通过 <strong>gRPC over unix socket</strong> 通信，不是通过 etcd。这个设计决定了：<em>launcher 挂掉等于虚拟机挂掉，handler 挂掉只是失去控制</em>。</p>
<p>另一个容易漏的点：<code>virt-handler</code> 的 DaemonSet 开了 <code>HostPID=true</code>。原因是它要靠扫 <code>&#x2F;proc&#x2F;*&#x2F;fd</code> 找出「哪个进程打开了 launcher socket」来反查 VMI 对应哪个容器（<code>pkg&#x2F;virt-handler/isolation/detector.go:getPid</code>）。cgroup 路径本身不携带 VMI 名字，这是唯一可靠的对应关系。</p>

<h2 id="主流程-13-段接力"><a href="#主流程-13-段接力" class="headerlink" title="主流程-13-段接力"></a>主流程：13 段接力</h2>
<p>这条链是整份课的重心，也是篇幅最厚的一块。按角色分四个阶段：<strong>请求（API server 侧）→ 决策（virt-controller 侧）→ 编排（virt-handler 侧）→ 执行（virt-launcher 侧）</strong>，最后一段收尾回写状态。</p>
<table>
<thead>
<tr><th>#</th><th>阶段</th><th>这一步做什么</th></tr>
</thead>
<tbody>
<tr><td>01</td><td>请求</td><td>提交资源</td></tr>
<tr><td>02</td><td>请求</td><td>准入校验</td></tr>
<tr><td>03</td><td>请求</td><td>落盘 etcd</td></tr>
<tr><td>04</td><td>决策</td><td>进入工作队列</td></tr>
<tr><td>05</td><td>决策</td><td>工作循环取出</td></tr>
<tr><td>06</td><td>决策</td><td>Pod 创建前的 15 个闸门</td></tr>
<tr><td>07</td><td>决策</td><td>生成 Pod 模板</td></tr>
<tr><td>08</td><td>编排</td><td>virt-handler 认领</td></tr>
<tr><td>09</td><td>编排</td><td>跨进程下发</td></tr>
<tr><td>10</td><td>执行</td><td>VMI → libvirt XML</td></tr>
<tr><td>11</td><td>执行</td><td>定义并启动域</td></tr>
<tr><td>12</td><td>执行</td><td>QEMU 起来</td></tr>
<tr><td>13</td><td>收尾</td><td>状态回写</td></tr>
</tbody></table>
<p>其中 3 段标了「快路径」（工作循环取出、Pod 创建前的 15 个闸门、状态回写）：这些环节在稳态下不产生新的 API 写入，也不重启任何东西，是高频重复执行的路径。课程页里可以对快慢路径做切换对比——慢路径是首次创建，快路径是 reconcile 时的行为，两者走的代码常常不是同一个分支。</p>

<h3>最容易被忽略的一段：Pod 创建前的 15 个闸门</h3>
<p>第 6 段「Pod 创建前的 15 个闸门」是很多人第一遍读会直接跳过的地方。事实是 <code>sync()</code> 在真正生成 Pod 之前，有 15 个提前返回点，每个都在等一个条件：DataVolume 就绪、PVC 绑定、节点可调度、迁移中、被驱逐中……其中 <strong>4 个是显式延迟</strong>（重新入队等着，而不是报错）。</p>
<p>为什么要这么写？因为控制器是 level-triggered：它必须能在任意时刻被唤醒、重算一遍、发现「还是不行」、安静地退回去等下一次。报错会让 VMI 进入 Failed 状态，而「PVC 还没创建好」根本不是失败。整个 <code>sync()</code> 的结构就是一堆这样的判断。</p>
<p>这里有个具体的坑值得单独讲：<strong>WaitForFirstConsumer 死锁</strong>。如果 PVC 的 storageClass 是 WFFC，那么 PVC 要等 Pod 调度才绑定，而 Pod 又要等 PVC 就绪才创建——互相等，永远不动。KubeVirt 的规避方式在 <code>pkg&#x2F;virt-controller/watch/vmi/datavolumes.go</code>：<code>areDataVolumesReady</code> 把 <code>ready</code> 和 <code>wffc</code> 分成两个返回值，调用方对 wffc 的卷不阻塞 Pod 创建。源码注释原话是 <em>「Ready only becomes false if WFFC is also false.」</em>——一句话点明了为什么第二个返回值必须存在。</p>

<h2 id="翻译层-31-个-configurator"><a href="#翻译层-31-个-configurator" class="headerlink" title="翻译层-31-个-configurator"></a>翻译层：31 个 Configurator 串成一次翻译</h2>
<p>VMI 是 Kubernetes 对象，libvirt 要的是 XML。中间这一层是本项目最「工程化」的部分：不是一个大函数从头拼到尾，而是一个 <code>[]Configurator</code> 切片顺序执行，每个 Configurator 只负责域定义的一小块（磁盘、网卡、内存后端、iothread、CPU 拓扑……）。</p>
<p>主入口是 <code>Convert_v1_VirtualMachineInstance_To_api_Domain</code>，它构造切片后交给 <code>DomainBuilder.Build</code> 跑一个 for 循环。切片里是 30 个字面量元素，外加一个互斥的 append 分支（KVM 或 MSHV，二选一），所以运行时长度是 <code>31</code>。</p>
<p><strong>这个数字我手写过一次「34」，脚本数出来是 31。</strong>准确口径是：切片字面量里 30 个顶层元素，外加末尾一个<em>互斥</em> append 分支（KVM 或 MSHV，二选一），所以运行时长度是 31。手写会数多，是因为容易把条件追加里的两个分支都算上，又漏掉了嵌套结构里并不属于顶层切片的东西。</p>
<p>同样被抓出来的还有两处：virtctl 子命令我写的是 34，脚本数出 35（收尾的 <code>)</code> 被误当成一个子命令）；Pod 创建前的闸门我写的是 7，逐行解析 <code>sync()</code> 后数出 15。三处都是同一个病根：<strong>靠眼睛数代码</strong>。所以现在所有结构性数字都由 <code>tools/</code> 下的脚本扫出来，改完源码重跑一遍即可。</p>

<h2 id="性能不是调参调出来的"><a href="#性能不是调参调出来的" class="headerlink" title="性能不是调参调出来的"></a>性能不是「调参调出来的」</h2>
<p>「KubeVirt 性能怎么样」这种问题没有答案，得问「哪条路径上有什么机制」。源码里能指到实处的，主要是四类：</p>
<ul>
<li><strong>CPU 绑核</strong>：Pod 必须是 Guaranteed QoS（requests == limits 且为整数）→ kubelet CPU Manager 走 static 策略 → handler 把 cpuset 通过 <code>ConverterContext.CPUSet</code> 传给转换层 → <code>AdjustDomainForTopologyAndCPUSet</code> 写进 libvirt 的 <code>cputune</code>。四段缺一不可，缺了就静默退化成共享核。</li>
<li><strong>多队列 virtio</strong>：队列数不是随便给的，<code>NetworkQueuesCapacity</code> 由 vCPU 数算出，上限 <code>MultiQueueMaxQueues = 256</code>。</li>
<li><strong>iothread</strong>：磁盘 IO 从主线程摘出来。<code>AutoThreadPoolMax = 8</code>，自动池大小取 <code>min(autoThreads, vcpus, 8)</code>——注意这个 <code>min</code> 里同时有 vCPU 数，因为线程数超过核数只会互相抢。</li>
<li><strong>大页</strong>：<code>WithHugePages</code> 改的是 Pod 的 resources 和域的内存后端两处，两边不一致会导致启动失败。</li>
</ul>
<p>这四条都能在源码里指到具体函数和常量。除此之外的「优化」说法，在本项目里我找不到证据，就不写。</p>

<h2 id="四层限流-四个旋钮"><a href="#四层限流-四个旋钮" class="headerlink" title="四层限流-四个旋钮"></a>四层限流，四个不同的旋钮</h2>
<p>资源控制这块，KubeVirt 叠了四层，每层的失败表现完全不同：</p>
<table>
<thead>
<tr><th>层</th><th>谁在限</th><th>超了会怎样</th></tr>
</thead>
<tbody>
<tr><td>QoS</td><td>kubelet</td><td>Burstable 被驱逐时优先死；Guaranteed 才能绑核</td></tr>
<tr><td>控制器并发</td><td>workqueue 的 rate limiter</td><td>5ms 起指数退避，上限 1000s；表现为「变慢」不是「报错」</td></tr>
<tr><td>迁移并发</td><td><code>parallelLimit</code>（集群级 + 节点级两个闸）</td><td>不是失败，是 <code>AddWithOpts</code> 延迟重入队——队列里堆着，日志里安静</td></tr>
<tr><td>迁移带宽</td><td><code>BandwidthPerMigration</code></td><td>写进迁移参数，影响的是迁移时长不是成败</td></tr>
</tbody></table>
<p>「迁移被限流」是最难排查的一个：既不报错也不进 Failed，只是 Migrating 状态停着不动。知道它走的是延迟重入队，就知道该去看 workqueue 深度而不是看事件。</p>

<h2 id="课程页有什么"><a href="#课程页有什么" class="headerlink" title="课程页有什么"></a>课程页有什么</h2>
<p>在线课程是单页 HTML + 原生 JS，无后端、无构建步骤，深色浅色可切，手机能用。九个模块按「先建心智模型，再看代码细节」的顺序排：</p>
<table>
<thead>
<tr><th>#</th><th>模块</th><th>文件数</th><th>代码行</th></tr>
</thead>
<tbody>
<tr><td>01</td><td>五个进程，各自只管一段</td><td>754</td><td>302587</td></tr>
<tr><td>02</td><td>从 kubectl apply 到 QEMU 起来，13 段接力</td><td>516</td><td>172847</td></tr>
<tr><td>03</td><td>三种状态，三种寿命，三套存法</td><td>245</td><td>90474</td></tr>
<tr><td>04</td><td>CRD 只能 CRUD，其余 48 条路由都归 virt-api</td><td>90</td><td>34515</td></tr>
<tr><td>05</td><td>31 个 Configurator 串成一次翻译</td><td>254</td><td>72237</td></tr>
<tr><td>06</td><td>性能不是「调参调出来的」，是几种机制的组合</td><td>35</td><td>5350</td></tr>
<tr><td>07</td><td>四层限流，四个不同的旋钮</td><td>19</td><td>3540</td></tr>
<tr><td>08</td><td>35 个子命令，两条完全不同的实现路径</td><td>133</td><td>25526</td></tr>
<tr><td>09</td><td>从源码到可调试的集群，四步</td><td>314</td><td>92454</td></tr>
</tbody></table>
<p>每个模块都按同一套六问展开：<strong>作用是什么 &#x2F; 关键文件·结构体·函数 &#x2F; 关键参数与默认值 &#x2F; 调用链或数据流 &#x2F; 为什么这样设计 &#x2F; 常见误区</strong>。第 2 个模块（主流程）篇幅加倍，带分步动画。</p>
<p>另有工具页：11 个结构体浏览器（这 11 个共 223 个字段，可搜可筛；扫描器在 <code>types.go</code> 与 <code>schema.go</code> 里累计命中 964 个字段，页面只策展了最需要读的那 11 个）、52 个策展参数 + 87 个 flag 全量表（可搜索&#x2F;筛选&#x2F;排序）、93 个 feature gate 总表、30 条术语表、54 条自检清单。</p>

<h2 id="行号是脚本读出来的"><a href="#行号是脚本读出来的" class="headerlink" title="行号是脚本读出来的"></a>行号是脚本读出来的，不是手抄的</h2>
<p>这条约束贯穿全站：正文里每个 <code>路径:符号</code> 在构建时都会被解析成真实行号，解析不到就<strong>构建失败</strong>，不会带着一个假行号上线。</p>
<ul>
<li><code>tools/scan_kubevirt.py</code> → <code>facts.json</code>：入口行数、九模块体量、核心类型、默认值、主流程符号是否存在</li>
<li><code>tools/scan_flow.py</code> → <code>flow.json</code>：13 段主流程，每段校验文件存在 + 符号真实 + 行号指向</li>
<li><code>tools/scan_pod_gates.py</code> → <code>pod_gates.json</code>：逐行解析 <code>sync()</code> 的每个提前返回点</li>
<li><code>tools/scan_params.py</code> → <code>params.json</code>：两种 flag 注册器都抓，把 <code>3 * time.Minute</code> 换算成 <code>180s</code></li>
<li><code>tools/scan_gates.py</code> → <code>gates.json</code>：gate 的状态、引入版本、注释摘要</li>
<li><code>tools/scan_configurators.py</code> → <code>configurators.json</code>：缩进 + 括号配对解析切片，区分字面量与互斥 append</li>
<li><code>tools&#x2F;kv_refs.py</code> + <code>tools&#x2F;build_data.py</code>：引用校验层，构建前逐条解析</li>
</ul>
<p><code>tools&#x2F;build_all.sh</code> 把这七步固定成一个顺序，因为 <code>build_data.py</code> 只能校验「引用能不能解析」，校验不了「这个数字是不是最新扫出来的」——顺序错了会拿旧数字通过校验。</p>

<h2 id="每条结论都标了可信度"><a href="#每条结论都标了可信度" class="headerlink" title="每条结论都标了可信度"></a>每条结论都标了可信度</h2>
<p>自检清单里 54 条结论，按四档标注：<strong>源码支撑 43 条</strong>（能指到具体代码行为）、<strong>注释说明 4 条</strong>（作者写在注释里的原话，逐字摘录可 grep 复核）、<strong>推断 6 条</strong>（结构合理但源码没明说）、<strong>未在源码中确认 1 条</strong>（没找到，不编）。</p>
<p>「注释说明」这一档比「源码支撑」更硬：它不是我从行为反推的，是作者自己写下了意图。比如 <code>schema.go</code> 里那句 <em>「Only one of its members may be specified.」</em> 出现了 12 次，说明「互斥联合体」是 KubeVirt API 的通用建模惯例，不是某个类型的特例。</p>
<p>反过来，标「未在源码中确认」的就是没找到证据的，请不要当事实用。</p>

<h2 id="建议读法"><a href="#建议读法" class="headerlink" title="建议读法"></a>建议读法</h2>
<ol>
<li>先看第 1 模块建立五进程的心智模型，别急着看代码。</li>
<li>第 2 模块跟着动画一步步走完 13 段，每段只关心「谁把什么交给了谁」。</li>
<li>然后按自己关心的方向挑：想调性能看第 6，想排查卡住看第 7，想扩 API 看第 4。</li>
<li>第 3、5 模块是「回头查」的，不适合通读。</li>
<li>最后过一遍自检清单，把标「推断」和「未确认」的记下来——那几条是我替你猜的。</li>
</ol>
<p>读完这份，再去看 <a href="/course/kubernetes-internals/index.html">Kubernetes 内部机制</a> 的 17 步接力，你会发现 KubeVirt 干的活就是在那条主干的第 7 步（Pod 创建）和第 8 步（kubelet 认领）之间，塞进了一整套虚拟机的生命周期管理。</p>
