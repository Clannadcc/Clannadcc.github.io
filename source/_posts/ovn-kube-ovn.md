---
title: "OVS → OVN → Kube-OVN 源码课 · 一个 Pod 接到网里的 15 段接力"
date: 2026-12-25 10:30:00
updated: 2026-12-25 10:30:00
categories:
  - ["源码分析", "网络虚拟化"]
tags:
  - "源码分析"
  - "OVS"
  - "OVN"
  - "Kube-OVN"
  - "Kubernetes"
  - "OpenFlow"
  - "OVSDB"
  - "数据面"
  - "CNI"
comments: true
---

<p>云原生网络的三层经常被分开讲：讲 OVS 的文章只谈流表和 upcall，讲 OVN 的只谈逻辑流表和 northd，讲 Kube-OVN 的只谈 CRD 和 IPAM。分开看每一层都讲得通，合起来却答不了一个最基本的问题：<strong>一个 Pod 从 kubelet 调 CNI 到包真的出去，到底谁做了什么？</strong></p>
<p>这份导读的做法是<strong>九个模块，每一节都按「数据面 OVS → 控制面 OVN → 编排面 Kube-OVN」三层递进讲同一件事</strong>。不是为了凑篇幅：同一件事在三层的做法完全不同，只看一层会得出对了一半的结论。比如限速——OVS 用 policing 与 htb 队列，OVN 用 meter，而 Kube-OVN 只写 OVS 的 QoS 表、<strong>不碰 OVN 的 QoS</strong>。只看 Kube-OVN 会以为它就是在调 OVN 的接口。</p>
<span id="more"></span>

<p><strong>在线课程</strong>：<a href="/course/ovn-kube-ovn/index.html">OVS → OVN → Kube-OVN 三层源码课</a>（9 个模块 + 主流程分步动画 + 结构体浏览器 + 参数手册 + 自检清单）</p>

<h2 id="基线"><a href="#基线" class="headerlink" title="基线"></a>基线</h2>
<p>三个仓库、三个发版节奏，缺一不可——只读一个仓库必然得到残缺的图。</p>
<table>
<thead>
<tr><th>仓库</th><th>版本</th><th>commit</th><th>日期</th><th>规模</th></tr>
</thead>
<tbody>
<tr><td><code>ovs</code></td><td>4.0.90</td><td><code>e77c3bac93</code></td><td>2026-11-11</td><td>667 文件 &#x2F; 387,793 行</td></tr>
<tr><td><code>ovn</code></td><td>26.09.90</td><td><code>a88571ffad</code></td><td>2026-12-15</td><td>276 文件 &#x2F; 168,492 行</td></tr>
<tr><td><code>kube-ovn</code></td><td>v1.18.0</td><td><code>7e8e9b4154</code></td><td>2026-12-23</td><td>886 文件 &#x2F; 216,023 行</td></tr>
<tr><td>合计</td><td>—</td><td>—</td><td>—</td><td><strong>1,829 文件 &#x2F; 772,308 行</strong></td></tr>
</tbody>
</table>
<p>行号会随 commit 漂移。你 clone 的版本如果不同，先 <code>git log -1</code> 对比；符号名和文件路径仍然有效，这是本文引用的主要锚点。</p>

<h2 id="三层各管一句话"><a href="#三层各管一句话" class="headerlink" title="三层各管一句话"></a>三层各管一句话</h2>
<p>先把职责切干净，后面所有流程才有地方挂。</p>
<table>
<thead>
<tr><th>层</th><th>它管什么</th><th>它不管什么</th><th>典型进程</th></tr>
</thead>
<tbody>
<tr><td>数据面 <strong>OVS</strong></td><td>这个包怎么过——按流表转发，不思考</td><td>不决定该不该过、往哪过</td><td><code>ovs-vswitchd</code> &#x2F; <code>ovsdb-server</code> &#x2F; datapath</td></tr>
<tr><td>控制面 <strong>OVN</strong></td><td>这个包该不该过、往哪过——把意图编译成流表</td><td>不碰具体网卡，不做地址分配</td><td><code>ovn-northd</code> &#x2F; <code>ovn-controller</code></td></tr>
<tr><td>编排面 <strong>Kube-OVN</strong></td><td>谁有资格进这张网、进来拿哪个地址</td><td>不直接转发任何包</td><td><code>controller</code> &#x2F; <code>daemon</code> &#x2F; CNI 插件</td></tr>
</tbody>
</table>
<p>三层之间<strong>只通过数据库通信，没有 RPC</strong>：Kube-OVN 只连 NB，northd 只连 NB&#x2F;SB，ovn-controller 只连 SB 与本地 OVSDB。没有任何跨层的链接库。这是整份讲义里我最喜欢的一条设计——它换来的是每一层都能独立重启、独立升级：<code>ovn-northd</code> 挂了，<code>ovn-controller</code> 照样按 SB 里现有的 Logical_Flow 工作，转发一个包都不丢。</p>

<h2 id="主流程-15-段接力"><a href="#主流程-15-段接力" class="headerlink" title="主流程 15 段接力"></a>主流程：15 段接力</h2>
<p>这条链是整份课的重心。从 kubelet 调 CNI 开始，到包真的从对端主机的网卡出去为止，15 段里三层各做了一步：</p>
<table>
<thead>
<tr><th>#</th><th>阶段</th><th>执行者</th><th>这一步做什么</th></tr>
</thead>
<tbody>
<tr><td>01</td><td>触发</td><td>kubelet</td><td>调 CNI 插件</td></tr>
<tr><td>02</td><td>触发</td><td>CNI 插件</td><td>LockOSThread 后发 Add 请求（PrepareOnly=true）</td></tr>
<tr><td>03</td><td>规划</td><td>kube-ovn-cni daemon</td><td>handleAdd：等 controller 把 annotation 写好</td></tr>
<tr><td>04</td><td>规划</td><td>CNI 插件</td><td>拿到 CNIPlan，挂上心跳与 Pod watch</td></tr>
<tr><td>05</td><td>执行</td><td>CNI 插件</td><td>按 plan 配网卡：veth &#x2F; netns &#x2F; OVS 端口</td></tr>
<tr><td>06</td><td>编排</td><td>kube-ovn-controller</td><td>reconcile Pod：选 Subnet、IPAM 取地址、写 annotation</td></tr>
<tr><td>07</td><td>编排</td><td>kube-ovn-controller</td><td>写 OVN NB 的 Logical_Switch_Port</td></tr>
<tr><td>08</td><td>编译</td><td>ovn-northd</td><td>把 NB 对象编译成 SB 的 Logical_Flow</td></tr>
<tr><td>09</td><td>翻译</td><td>ovn-controller</td><td>lflow_run：把本机相关的 Logical_Flow 翻成 OpenFlow</td></tr>
<tr><td>10</td><td>翻译</td><td>ovn-controller</td><td>ofctrl_put：把差异推成 FlowMod 写给 OVS</td></tr>
<tr><td>11</td><td>安装</td><td>ovs-vswitchd</td><td>handle_flow_mod：装进 ofproto 软件表（datapath 还没有）</td></tr>
<tr><td>12</td><td>慢路径</td><td>数据面 → ovs-vswitchd</td><td>首包不命中 → upcall → handle_upcalls</td></tr>
<tr><td>13</td><td>慢路径</td><td>ovs-vswitchd</td><td>xlate_actions：走完 OpenFlow 表，算动作 + 装流</td></tr>
<tr><td>14</td><td>快路径</td><td>datapath</td><td>后续包直接命中 datapath 流（不再上送）</td></tr>
<tr><td>15</td><td>快路径</td><td>对端主机 OVS</td><td>Geneve 出隧道 → 对端解封装 → 再查本机流表</td></tr>
</tbody>
</table>
<p>其中最后 2 段标了「快路径」（后续包直接命中 datapath 流（不再上送）、Geneve 出隧道 → 对端解封装 → 再查本机流表）：前 13 段是「Pod 刚创建」的一次性流程，而这两段是<strong>包已经在跑</strong>时的稳态。日常排障看的其实是后 2 段——「流表装没装上」比「Pod 怎么起来的」更常出问题。课程页的动画可以对这两条路径做切换对比。</p>

<h3 id="最值得单独讲的三段"><a href="#最值得单独讲的三段" class="headerlink" title="最值得单独讲的三段"></a>最值得单独讲的三段</h3>
<p><strong>第 3 段：daemon 要等 controller 把 annotation 写好。</strong>为什么 CNI 插件不能自己去读 Subnet CRD 随手挑一个 IP？因为分配地址要保证不冲突、要记账。两个 Pod 同时起来就可能挑到同一个。Kube-OVN v1.18 还把这件事往前推了一步：CNI 插件<strong>不再自己算</strong>，只发 <code>PrepareOnly=true</code> 的请求，daemon 算好一份 <code>CNIPlan</code> 返回给它执行。旧调用方式直接被拒——<code>handler.go:209</code> 里 <code>if !podRequest.PrepareOnly</code> 就回 <code>415 StatusUpgradeRequired</code>。</p>
<p><strong>第 8 段：northd 是全局单写者。</strong>它靠 SB 上一把叫 <code>ovn_northd</code> 的锁选出来（<code>ovn-northd.c:1054</code>），只有持锁的 northd 才写 SB。排障时如果怀疑 northd 没工作，第一件事是看锁有没有被抢——而不是看它有没有报错。</p>
<p><strong>第 12 段：首包不命中就 upcall。</strong>这是 OVS 全部性能秘密的入口：首包上送用户态算一次，算完把结果写成一条 datapath 流表放进内核，后续同样的包在内核里直接命中、不再打扰用户态。<strong>一次上送、长期命中</strong>——内核里查一次是纳秒级，用户态算一次是微秒到毫秒级，差三个数量级，所以绝不能每个包都去用户态问。</p>

<h2 id="三层三套数据库"><a href="#三层三套数据库" class="headerlink" title="三层三套数据库"></a>三层三套数据库</h2>
<p>「配置存在哪」这件事，三层给了三个不同答案，而它们的规模差得很远：</p>
<table>
<thead>
<tr><th>库</th><th>版本</th><th>表</th><th>列</th><th>谁写</th></tr>
</thead>
<tbody>
<tr><td>OVN NB</td><td>7</td><td>39</td><td>252</td><td>用户意图：逻辑交换机、ACL、NAT</td></tr>
<tr><td>OVN SB</td><td>21</td><td>39</td><td>223</td><td>northd 编译结果：Logical_Flow</td></tr>
<tr><td>OVS vswitch</td><td>8</td><td>19</td><td>190</td><td>本机配置：bridge、port、interface</td></tr>
</tbody>
</table>
<p>光看这张表就能理解分层：<strong>NB 和 SB 的表数一样、列数差 29</strong>——NB 的意图经 northd 编译后落到 SB，中间那 29 列的差额就是「编译产物」多出来的东西（pipeline、stage、match、actions 这些流表专用字段）。</p>
<p>这里有个容易被绕进去的坑：<code>--ovnsb-db</code> 只配一个地址，northd 会连不上另一个吗？<strong>不会</strong>。源码在 <code>ovn-northd.c:765&#x2F;769</code> 回落到 <code>default_sb_db()</code> &#x2F; <code>default_nb_db()</code>，也就是本机 socket。所以「配错了地址」的典型表现<strong>不是启动失败</strong>，而是它连上了本机的空库、一直不去抢 SB 上的 <code>ovn_northd</code> 锁，看起来像「northd 没工作」。</p>

<h2 id="五条快路"><a href="#五条快路" class="headerlink" title="五条快路"></a>五条快路</h2>
<p>「性能怎么样」这种问题没有答案，得问「哪条路径上有什么机制」。源码里能指到实处的有五条：</p>
<ul>
<li><strong>内核流表</strong>（OVS）：首包 upcall 后装进 datapath，后续直接命中。</li>
<li><strong>用户态三级查表</strong>（OVS DPDK）：EMC → dpcls → megaflow，精确匹配到元组分类逐级放宽。</li>
<li><strong>硬件卸载</strong>（OVS）：<code>hw-offload</code> 把流表卸到网卡 TC。</li>
<li><strong>lflow-cache</strong>（OVN）：控制面自己的缓存，<strong>默认开启</strong>（<code>ovn-controller.c:812</code>）。它有两级：带 port group &#x2F; address set 引用的流只能存「未展开的表达式树」，因为那些对象一变缓存就失效；只有引用稳定的流才能存展开后的 matches。六个参数全在 Chassis 的 <code>external_ids</code> 里，不是命令行。</li>
<li><strong>fastpath 内核模块</strong>（Kube-OVN）：绕掉容器 netns 里的 netfilter hook，README 说跨节点延迟能降约 20%。</li>
</ul>
<p>最后一条有个值得单独讲的<strong>安全阀</strong>：<code>fastpath&#x2F;4.x-6.x&#x2F;kube_ovn_fastpath.c:84</code> 有一句 <code>if (IPV4_DEVCONF_ALL(state-&gt;net, FORWARDING)) return NF_ACCEPT;</code>——只要这个 netns 开了 IP 转发，就<strong>不走 fastpath</strong>。原因写在源码注释里：跳过 netfilter 会绕过 conntrack &#x2F; NAT &#x2F; filter &#x2F; mangle，而 <code>vpc-nat-gw</code> 这类网关 Pod 恰恰要靠这些做 DNAT&#x2F;SNAT。3.x 版本没有这个检查，它是靠 <code>in-&gt;ifalias[13] == 'c'</code> 猜容器网卡——两个内核系列的写法完全不一样。</p>

<h2 id="限速这件事三层各管一段"><a href="#限速这件事三层各管一段" class="headerlink" title="限速这件事三层各管一段"></a>限速这件事，三层各管一段</h2>
<p>同一个「限速」需求，三层的实现完全不重叠，这是最能说明「为什么要分层」的例子：</p>
<table>
<thead>
<tr><th>层</th><th>机制</th><th>管哪一侧</th></tr>
</thead>
<tbody>
<tr><td>OVS</td><td><code>ingress_policing_rate</code> &#x2F; <code>burst</code></td><td>入向，丢包式</td></tr>
<tr><td>OVS</td><td>QoS + Queue（htb）</td><td>出向，排队式</td></tr>
<tr><td>OVN</td><td>Meter</td><td>逻辑流表里的 match，动作是 <code>set_meter()</code></td></tr>
<tr><td>Kube-OVN</td><td>只写 OVS 的 QoS&#x2F;Queue 表</td><td>不写 OVN NB 的 QoS</td></tr>
</tbody>
</table>
<p>最后一行值得多说一句：全仓搜 <code>ovnnb.QoS</code> 在非测试代码里<strong>无命中</strong>。Kube-OVN 的限速是直接下到 OVS 的，绕过了 OVN 的 Meter——这条我在自检清单里标的是「推断」，因为它是「代码里没有调用」的否定性证据，不是读到了一行明确写着「不用 Meter」的代码。</p>
<p>还有个文档里的坑：<code>ingress_policing_burst</code> 的文档写明「数值上不小于 rate 的 80% 时 TCP 才能接近跑满」。这正是 Kube-OVN「burst 留空就按 rate 的 80% 算」的出处——不是拍脑袋定的数。</p>

<h2 id="三条命令线一个共同点"><a href="#三条命令线一个共同点" class="headerlink" title="三条命令线一个共同点"></a>三条命令线，一个共同点</h2>
<p>运维时真正敲的就是这些命令，脚本从源码里把子命令表抓了出来：</p>
<table>
<thead>
<tr><th>命令</th><th>子命令数</th><th>它跟谁说话</th></tr>
</thead>
<tbody>
<tr><td><code>ovs-vsctl</code></td><td>41</td><td>OVSDB（同步事务，返回 0 = 落盘，不等于生效）</td></tr>
<tr><td><code>ovs-ofctl</code></td><td>75</td><td>ovs-vswitchd 的 OpenFlow 连接</td></tr>
<tr><td><code>ovs-dpctl</code></td><td>43</td><td>datapath；本身只是 234 行的壳，命令表在 <code>lib&#x2F;dpctl.c</code></td></tr>
<tr><td><code>ovn-nbctl</code></td><td>121</td><td>NB</td></tr>
<tr><td><code>ovn-sbctl</code></td><td>15</td><td>SB</td></tr>
</tbody>
</table>
<p>共同点是：<strong>它们都只是「往数据库写一行」</strong>。理解了这点就知道为什么改完配置要等——<code>ovs-vsctl</code> 用 <code>ovsdb_idl_txn_commit_block</code> 阻塞等结果，但那只保证<strong>数据库落盘</strong>；配置生效还得等 ovs-vswitchd 的下一轮 IDL 同步与 <code>bridge_reconfigure</code>。</p>
<p>而 <code>kubectl-ko</code>（24 个子命令）更绕一层：它<strong>不直连数据库</strong>，而是按标签 <code>ovn-&lt;role&gt;-leader=true</code> 找到一个 Pod，然后 <code>exec</code> 进去跑现成的 <code>ovn-nbctl</code>——因为那个容器里的 nbctl 本来就连得上。客户端不去复刻服务端的发现与鉴权逻辑。</p>

<h2 id="三个仓库三种测试法"><a href="#三个仓库三种测试法" class="headerlink" title="三个仓库三种测试法"></a>三个仓库，三种测试法</h2>
<p>测试风格是判断一个项目年龄和背景最快的办法，这三个仓库的差别很能说明问题：</p>
<ul>
<li><strong>OVS 用 autotest</strong>（115 个 <code>.at</code> 文件）：起<strong>真实进程</strong>、dummy 网卡、用 <code>OVS_WAIT_UNTIL</code> 轮询而不是 sleep。这是 C 项目的老传统。</li>
<li><strong>OVN 逐字节比对 pcap</strong>（46 个）：不是只看「通不通」，而是把抓到的包拆成 hex 串与期望文本逐项比。同一用例还会用 <code>OVN_FOR_EACH_NORTHD</code> 跑两条路径。</li>
<li><strong>Kube-OVN 用 ginkgo</strong>（450 个 <code>_test.go</code> + 25 个 e2e 目标）：单测里 <code>pkg&#x2F;ovs</code> 要把 ovs 装进 docker 才能跑——<code>makefiles&#x2F;ut.mk</code> 的 <code>ovs-sandbox</code> 目标起一个特权容器。</li>
</ul>

<h2 id="课程页有什么"><a href="#课程页有什么" class="headerlink" title="课程页有什么"></a>课程页有什么</h2>
<p>在线课程是单页 HTML + 原生 JS，无后端、无构建步骤，深色浅色可切，手机能用。九个模块按「先建心智模型，再看代码细节」的顺序排：</p>
<table>
<thead>
<tr><th>#</th><th>模块</th><th>OVS 行</th><th>OVN 行</th><th>Kube-OVN 行</th></tr>
</thead>
<tbody>
<tr><td>01</td><td>架构与进程模型</td><td>331,228</td><td>126,352</td><td>81,862</td></tr>
<tr><td>02</td><td>主流程：一个 Pod 接到网里</td><td>292,621</td><td>102,825</td><td>84,923</td></tr>
<tr><td>03</td><td>持久化与配置存储</td><td>281,605</td><td>70,034</td><td>43,548</td></tr>
<tr><td>04</td><td>对外协议栈</td><td>292,621</td><td>79,845</td><td>73,846</td></tr>
<tr><td>05</td><td>底层执行引擎</td><td>292,621</td><td>56,318</td><td>34,347</td></tr>
<tr><td>06</td><td>高性能与加速</td><td>242,998</td><td>79,845</td><td>16,069</td></tr>
<tr><td>07</td><td>资源控制与 QoS</td><td>249,168</td><td>102,825</td><td>79,498</td></tr>
<tr><td>08</td><td>命令行与运维入口</td><td>15,844</td><td>76,787</td><td>8,324</td></tr>
<tr><td>09</td><td>构建、测试与调试</td><td>32,623</td><td>24,861</td><td>24,854</td></tr>
</tbody>
</table>
<p>每个模块都按同一套六问展开：<strong>作用是什么 &#x2F; 关键文件·结构体·函数 &#x2F; 关键参数与默认值 &#x2F; 调用链或数据流 &#x2F; 为什么这样设计 &#x2F; 常见误区</strong>。第 2 个模块（主流程）篇幅加倍，带 15 段分步动画。</p>
<p>另有工具页：18 个结构体浏览器（共 340 个字段，可搜可筛）、79 个策展参数 + 315 个注册表全量项、39 条术语表、23 条自检清单。</p>

<h3 id="结构体浏览器"><a href="#结构体浏览器" class="headerlink" title="结构体浏览器"></a>结构体浏览器：18 个结构体</h3>
<table>
<thead>
<tr><th>结构体</th><th>层</th><th>字段</th><th>为什么看它</th></tr>
</thead>
<tbody>
<tr><td>udpif</td><td>OVS</td><td>29</td><td>一个 datapath 的 upcall&#x2F;重验证上下文：线程数组（handlers &#x2F; re…</td></tr>
<tr><td>upcall</td><td>OVS</td><td>26</td><td>一次「包上送」的载荷：从 datapath 读上来的 flow&#x2F;mask&#x2F;ufid、对应包、…</td></tr>
<tr><td>udpif_key</td><td>OVS</td><td>30</td><td>用户态记的一条流：ufid 是主键，key&#x2F;mask 是 datapath 的匹配键，sta…</td></tr>
<tr><td>xlate_ctx</td><td>OVS</td><td>39</td><td>翻译一趟的上下文：输入 xin、输出 xout、当前深度、当前表号、递归&#x2F;隧道&#x2F;CT 的标志…</td></tr>
<tr><td>bridge</td><td>OVS</td><td>16</td><td>ovs-vswitchd 里「一个桥」的运行时对象：cfg 是 OVSDB 那一行的镜像、o…</td></tr>
<tr><td>dp_netdev_pmd_thread</td><td>OVS</td><td>41</td><td>用户态数据面（netdev）的一个 PMD 线程：绑在哪个核、掩码是什么、流缓存（flow_…</td></tr>
<tr><td>dp_netdev_flow</td><td>OVS</td><td>16</td><td>用户态数据面里的一条流：原始 flow、ufid、pmd_id（是否独占某个核）、dpcls…</td></tr>
<tr><td>dpcls_subtable</td><td>OVS</td><td>7</td><td>dpcls 的一个子表：一组掩码相同的规则 + 一个 lookup_func（可能是编译出来…</td></tr>
<tr><td>dfc_cache</td><td>OVS</td><td>2</td><td>用户态数据面的两级缓存：EMC（整包精确）与 SMC（按掩码的少量条目）。都在这一个结构里。…</td></tr>
<tr><td>ovn_flow</td><td>OVN</td><td>8</td><td>ovn-controller 看的「一条 OpenFlow」：table_id &#x2F; prio…</td></tr>
<tr><td>lflow_ctx_in</td><td>OVN</td><td>34</td><td>ovn-controller 翻译一趟的输入：各种 SB 表索引、本机 Chassis &#x2F; …</td></tr>
<tr><td>lflow_table</td><td>OVN</td><td>2</td><td>northd 内存里的逻辑流表：entries（按 hash 索引）与 max_seen_l…</td></tr>
<tr><td>engine_node</td><td>OVN</td><td>8</td><td>增量引擎的一个节点：name &#x2F; 输入数组 &#x2F; 三个回调（run &#x2F; needs_input…</td></tr>
<tr><td>worker_pool</td><td>OVN</td><td>4</td><td>并行编译的工作池：size、线程控制数组、完成的信号量。northd --n-threads…</td></tr>
<tr><td>CniRequest</td><td>Kube-OVN</td><td>18</td><td>CNI 插件发给 daemon 的请求：谁（Pod 名&#x2F;ns&#x2F;UID&#x2F;容器 ID）、在哪个 …</td></tr>
<tr><td>CNIPlan</td><td>Kube-OVN</td><td>47</td><td>daemon 算给插件执行的一份完整计划：IP&#x2F;MAC&#x2F;路由&#x2F;网关&#x2F;MTU&#x2F;网卡类型（vet…</td></tr>
<tr><td>CniResponse</td><td>Kube-OVN</td><td>8</td><td>daemon 回给插件的响应外壳：Plan + 执行结果 + 错误信息。…</td></tr>
<tr><td>CNIExecutionResult</td><td>Kube-OVN</td><td>5</td><td>插件执行完回传给 daemon 的结果（宿主机侧网卡名、容器侧网卡名、生成的接口 UUID）…</td></tr>
</tbody>
</table>

<h3 id="参数手册里的一个区分"><a href="#参数手册里的一个区分" class="headerlink" title="参数手册里的一个区分"></a>参数手册里的一个区分</h3>
<p>策展表 79 条里有 46 条能在脚本抓到的注册表里按名字找到，另外 33 条找不到。<strong>这不是错误</strong>——后者大多根本不是 flag：它们是 manpage 里的选项、<code>configure.ac</code> 里的编译开关、Chassis <code>external_ids</code> 里的键、<code>vswitch.xml</code> 里的 Port 列（<code>ingress_policing_rate</code> 这类）。</p>
<p>区分这两类很重要：前者改配置文件或命令行，<strong>后者改数据库或重新编译</strong>。混在一起就会拿着一个编译开关去 <code>ovs-vsctl set</code>，然后困惑为什么没效果。</p>
<p>全量注册表 315 项：OVS <code>other_config</code> 136 个（注意 <code>max-rate</code> 在 Interface &#x2F; Port &#x2F; Queue 三处各出现一次，<strong>不是重复项</strong>，是不同表里的同名列）、OVN 命令行选项 53 个（宏展开后，否则只有 17 个）、Kube-OVN flag 126 个。另有 25 个 CRD。</p>

<h2 id="行号是脚本读出来的"><a href="#行号是脚本读出来的" class="headerlink" title="行号是脚本读出来的"></a>行号是脚本读出来的，不是手抄的</h2>
<p>这条约束贯穿全站：正文里每个 <code>repo:path:符号</code> 在构建时都会被解析成真实行号，解析不到就<strong>构建失败</strong>，不会带着一个假行号上线。</p>
<ul>
<li><code>tools&#x2F;scan_net.py</code> → <code>facts.json</code>：三仓库基线、九模块体量、schema 表列数、25 个 CRD、三张注册表、18 个结构体的字段与行号、ctl 子命令表</li>
<li><code>tools&#x2F;net_content.py</code>：人工撰写的讲解层。正文里<b>不写行号</b>，只写 <code>repo:path:符号</code> 或 <code>repo:path::#子串</code></li>
<li><code>tools&#x2F;net_refs.py</code>：引用解析层。C 与 Go 两套正则按「严格 → 宽松」优先级逐条扫全文件，<strong>先命中者胜</strong>——不能对每行依次试所有正则，否则函数原型会先于定义体命中（实测 <code>iface_configure_qos</code> 会指到 351 行的原型而非 4975 行的定义）</li>
<li><code>tools&#x2F;build_net.py</code>：装配 + 校验。<strong>任一失败就退出码 1、不写 data.js</strong></li>
</ul>
<p>装配层还把「三层递进」这条要求固化成了硬校验：带源码引用的字段（关键文件、参数、误区）<strong>必须三层齐全</strong>，缺一层就构建失败。纯文本段落（作用、为什么这样设计）只警告不阻断——OVS 层的正文里提到 <code>ovs-vsctl</code> 是常事，关键词判定必然误判。</p>

<h2 id="每条结论都标了可信度"><a href="#每条结论都标了可信度" class="headerlink" title="每条结论都标了可信度"></a>每条结论都标了可信度</h2>
<p>自检清单里 23 条结论，按三档标注：<strong>源码支撑 18 条</strong>（能指到具体代码行为）、<strong>推断 3 条</strong>（结构合理但源码没明说）、<strong>未在源码中确认 2 条</strong>（没找到，不编）。</p>
<p>标「推断」的几条值得单独说，因为它们都是<strong>否定性证据</strong>——「代码里没有调用」比「代码里写了什么」弱一个档次。典型的是「Kube-OVN 只写 OVS 的 QoS 表」：全仓搜 <code>ovnnb.QoS</code> 无命中，这只能说明我没找到，不能证明它一定不用。</p>
<p>标「未在源码中确认」的就不要当事实用。比如「lflow cache 与 northd 编译结果在什么情况下会不一致」——正文只说 <code>OVN_FOR_EACH_NORTHD</code> 会跑两条路验证一致，没断言不一致时如何兜底，因为我没找到。</p>

<h2 id="建议读法"><a href="#建议读法" class="headerlink" title="建议读法"></a>建议读法</h2>
<ol>
<li>先看全景图与第 1 模块，把「到底有几个进程在跑」数清楚，别急着看代码。</li>
<li>第 2 模块跟着动画走完 15 段，每段只关心「谁把什么交给了谁」。前 13 段是创建一次性流程，后 2 段是稳态——<strong>日常排障看的是后 2 段</strong>。</li>
<li>然后按方向挑：Pod 起不来 → 02 的 CNI 段 + 03；起来了但 ping 不通 → 05 + 06；被限速卡住 → 07；想改配置不知改哪 → 03 + 08。</li>
<li>第 11 节参数手册按「易误解」筛一遍。线上事故里相当一部分是参数理解错了——比如名字里带 rate 的单位是 <strong>bit&#x2F;ms</strong> 而不是 bit&#x2F;s。</li>
<li>最后过一遍自检清单，把标「推断」和「未确认」的记下来——那几条是我替你猜的。</li>
</ol>
<p>读完这份，再回头看 <a href="/post/ovs-source-code.html">Open vSwitch 源码学习报告</a> 会更容易：那份讲的是单个进程内部（arch &#x2F; packet &#x2F; ovsdb &#x2F; ofproto &#x2F; datapath），这份讲的是三个仓库之间怎么协作。两份的基线不同——<code>ovs-source-code</code> 那篇基于 2026-11 的 commit，本课用的是 e77c3bac93（2026-11-11）。</p>
