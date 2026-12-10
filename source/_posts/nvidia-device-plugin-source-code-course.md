---
title: "NVIDIA device-plugin 全景源码课 · 一个 GPU Pod 的 14 步接力"
date: 2026-12-08 12:30:00
updated: 2026-12-08 12:07:55
categories:
  - ["源码分析", "容器编排"]
tags:
  - "源码分析"
  - "Kubernetes"
  - "NVIDIA"
  - "device-plugin"
  - "GPU调度"
  - "MIG"
  - "MPS"
comments: true
---

<p>一张 A100 插在节点上，<code>kubectl describe node</code> 里的 <code>nvidia.com/gpu: 8</code> 是谁写上去的？一个写着 <code>nvidia.com/gpu: 1</code> 的 Pod，从调度到容器里 <code>cudaGetDeviceCount()</code> 返回 1，中间经过了谁的手？答案全在这个不到 1.3 万行的仓库里：<strong>四个 Go 二进制 + 一套 kubelet gRPC 协议</strong>。</p>
<p>这份导读面向「会 C 和 Linux 命令行、用过 kubectl，但没接触过 K8s 设备插件机制」的读者。不要求改源码，只要求读完脑子里有一张图：设备怎么被发现、资源怎么被上报、Pod 怎么拿到卡、共享模式的「限额」到底限了什么。它是 <a href="/course/hami/index.html">HAMi 课</a>的前传——先看官方怎么做，再看 HAMi 怎么加「半张卡」。</p>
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
<td><code>~/git/k8s-device-plugin</code></td>
</tr>
<tr>
<td>版本</td>
<td><code>v0.20.0-134-gdf9a2c9</code></td>
</tr>
<tr>
<td>commit</td>
<td><code>df9a2c9</code>（2026-12-03）</td>
</tr>
<tr>
<td>规模</td>
<td>93 个 Go 实现文件 &#x2F; 12,952 行（不含 vendor 与测试）；32 个测试文件</td>
</tr>
<tr>
<td>二进制</td>
<td>nvidia-device-plugin &#x2F; gpu-feature-discovery &#x2F; mps-control-daemon &#x2F; config-manager</td>
</tr>
</tbody></table>
<p><strong>在线课程</strong>：<a href="/course/nvidia-device-plugin/index.html">NVIDIA device-plugin 全景源码课</a></p>
<h2 id="先建立心智模型：房管员与物业"><a href="#先建立心智模型：房管员与物业" class="headerlink" title="先建立心智模型：房管员与物业"></a>先建立心智模型：房管员与物业</h2><p>把 GPU 节点想成一栋公寓楼，kubelet 是物业总部：</p>
<ul>
<li><strong>nvidia-device-plugin</strong>（房管员）：上班先向前台报到（<code>Register</code>），把房间清单交上去（<code>ListAndWatch</code> 长连接流），有租客来了按订单发钥匙（<code>Allocate</code>）。它<strong>不参与任何 GPU 计算数据通路</strong>——容器跑起来后插件死掉都不影响 CUDA 程序。</li>
<li><strong>gpu-feature-discovery</strong>（资料员）：把每间房的户型写成宣传页（<code>nvidia.com/gpu.product</code> 等节点标签），让调度器按型号挑卡。</li>
<li><strong>mps-control-daemon</strong>（合租管理员）：只在 MPS 共享模式上班，给每个租客设显存和线程配额。</li>
<li><strong>config-manager</strong>（传达室）：盯着节点 label，换房管员的规章手册（symlink 切配置文件），拍肩膀（SIGHUP）让他重读。</li>
</ul>
<p>最反直觉的一点：<strong>kubelet 的 Allocate 请求里没有 Pod 名字</strong>，只有设备 ID 列表。官方插件不需要 Pod 身份——同一资源每个容器的发货逻辑完全一样，无状态。HAMi 需要靠节点锁反查 Pod 的困境，根源就在这条协议。</p>
<h2 id="四种共享模式，一张表看懂"><a href="#四种共享模式，一张表看懂" class="headerlink" title="四种共享模式，一张表看懂"></a>四种共享模式，一张表看懂</h2><table>
<thead>
<tr>
<th>模式</th>
<th>显存隔离</th>
<th>算力隔离</th>
<th>本质</th>
</tr>
</thead>
<tbody><tr>
<td>整卡（默认）</td>
<td>独占</td>
<td>独占</td>
<td>kubelet 账本按卡计数</td>
</tr>
<tr>
<td>time-slicing</td>
<td><strong>无</strong></td>
<td><strong>无</strong></td>
<td>同一张卡上报 N 个副本（<code>GPU-uuid::0..N-1</code>），数字游戏</td>
</tr>
<tr>
<td>MPS</td>
<td>有</td>
<td>有</td>
<td>control daemon 设显存均分（TotalMemory&#x2F;N）+ 线程百分比（100&#x2F;N）</td>
</tr>
<tr>
<td>MIG</td>
<td>硬件级</td>
<td>硬件级</td>
<td>驱动&#x2F;硬件分区，插件只负责发现，不做切分</td>
</tr>
</tbody></table>
<p>三个最容易踩的坑，都有源码坐标：</p>
<ol>
<li><strong><code>replicas: 10</code> 不切显存。</strong> <code>updateDeviceMapWithReplicas</code>（<code>internal/rm/device_map.go:286</code>）只改 ID 和 Replicas 字段，Paths&#x2F;Memory 全继承原卡。10 个容器都能把整卡显存吃光。</li>
<li><strong><code>failRequestsGreaterThanOne</code> 两侧默认不对称。</strong> <code>NewConfig</code>（<code>api/config/v1/config.go:73</code>）只给 MPS 补默认 true，timeSlicing 保持 nil（允许单容器拿多副本）。</li>
<li><strong>设备标 Unhealthy 后不会自己恢复。</strong> <code>ListAndWatch</code> 里的 FIXME 原话：<em>there is no way to recover from the Unhealthy state</em>（<code>internal/plugin/server.go:328</code>）。重启插件是唯一手段。</li>
</ol>
<h2 id="多卡训练为什么快：选卡不是随便选"><a href="#多卡训练为什么快：选卡不是随便选" class="headerlink" title="多卡训练为什么快：选卡不是随便选"></a>多卡训练为什么快：选卡不是随便选</h2><p><code>GetPreferredAllocation</code> 是 kubelet 发货前的「建议征询」。整卡路径走 go-gpuallocator 的 BestEffortPolicy——注释原话说它不是单次贪心，而是<strong>把全节点 GPU 枚举成所有可能的 size 分组，选总分最高的分区方案里最好的那组</strong>（NVLink&#x2F;PCIe 链路打分）。共享&#x2F;MIG 路径走自研贪心堆：distributed（摊开）&#x2F; packed（装箱）&#x2F; spread（跨卡）三策略共用一个 O(n log m) 循环，只换比较器（<code>internal/rm/allocate.go:45</code>）。</p>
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
<td>四个二进制；三种可信度怎么标</td>
</tr>
<tr>
<td>01</td>
<td>架构与进程模型</td>
<td>主循环 select 三事件源；goto restart 状态机</td>
</tr>
<tr>
<td>02</td>
<td><strong>主流程：14 步接力</strong></td>
<td>注册 → ListAndWatch → 偏好选卡 → Allocate 发货 → CUDA 看到卡，可单步&#x2F;自动&#x2F;快慢路径</td>
</tr>
<tr>
<td>03</td>
<td>配置存储层</td>
<td>没有数据库：flag&gt;env&gt;文件三级合并；label→symlink→SIGHUP 热切换</td>
</tr>
<tr>
<td>04</td>
<td>协议栈</td>
<td>envvar &#x2F; volume-mounts &#x2F; CDI-annotations &#x2F; CDI-CRI 四种「发货方言」</td>
</tr>
<tr>
<td>05</td>
<td>设备发现与 MIG</td>
<td>NVML 枚举；MIG 三路径（父卡+GI&#x2F;CI capability）；single&#x2F;mixed 约束</td>
</tr>
<tr>
<td>06</td>
<td>高性能路径</td>
<td>拓扑对齐全局分区最优；三策略贪心堆</td>
</tr>
<tr>
<td>07</td>
<td>资源控制</td>
<td>MPS 均分限额；7 个应用级 Xid 硬编码忽略；健康事件流</td>
</tr>
<tr>
<td>08</td>
<td>CLI 与运维</td>
<td>GFD 标签链路；故障定位速查</td>
</tr>
<tr>
<td>09</td>
<td>构建与测试</td>
<td>moq mock 无需真 GPU；几乎不用条件编译的 Go 惯例</td>
</tr>
</tbody></table>
<p>另有工具页：18 个结构体浏览器、16 个策展参数 + 46 个 flag 全量表（四个二进制，含环境变量等价物，可搜索&#x2F;筛选&#x2F;排序）、环境变量与关键路径总表、24 条术语表、30 条自检清单。</p>
<h2 id="行号是脚本读出来的，不是手抄的"><a href="#行号是脚本读出来的，不是手抄的" class="headerlink" title="行号是脚本读出来的，不是手抄的"></a>行号是脚本读出来的，不是手抄的</h2><p><code>tools/scan.py</code> 扫源码生成 <code>data/*.json</code>（51 个符号锚点、46 个 flag 注册含默认值表达式求值、18 个结构体字段表、常量表）；<code>tools/build_data.py</code> 装配时每个行级引用都读真实文件确认该行包含预期文本，对不上直接构建失败。每条结论标「源码明确 &#x2F; 注释原话 &#x2F; 推断 &#x2F; 未确认」——未确认的（如 MPS 每副本差异化配额、time-slicing 算力公平性保证）明确写出来，不编。</p>
<p>读完这份，再去看 <a href="/course/hami/index.html">HAMi 全景源码课</a>：HAMi 的 scheduler extender 正是在这条官方链路的「资源数字」上做文章，把整卡计数换成显存&#x2F;算力记账，再用一个 C 动态库在容器内执法。两篇对照，GPU 虚拟化的「记账」与「执法」就都齐了。</p>

