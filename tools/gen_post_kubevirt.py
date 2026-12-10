#!/usr/bin/env python3
"""[kubevirt-internals] 索引文章生成器

为什么用脚本而不是手写 .md：
  文章里会出现「9 个模块 / 13 段接力 / 52 个策展参数 / 87 个 flag / 93 个 gate /
  31 个 Configurator / 35 个子命令 / 48 条路由 / 564 个结构体字段」这一串数字。
  手写过三次，错了三次（34 vs 31、34 vs 35、7 vs 15）。全部从 data.js 与
  facts.json 读，改完源码重跑本脚本即可。

用法：  python3 tools/gen_post_kubevirt.py
输出：  source/_posts/kubevirt-internals.md
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COURSE = os.path.join(ROOT, "source/course/kubevirt-internals")
OUT = os.path.join(ROOT, "source/_posts/kubevirt-internals.md")


def load_data():
    """从生成的 data.js 里取前端实际渲染的数字。

    不直接读各 json：data.js 是 build_data.py 装配后的最终产物，
    里面的 numbers 已经过引用校验，与网页上看到的一致。
    """
    src = open(os.path.join(COURSE, "assets/data.js"), encoding="utf-8").read()
    m = re.search(r"window\.KV\s*=\s*", src)
    return json.loads(src[m.end():].rstrip().rstrip(";"))


def load_facts():
    return json.load(open(os.path.join(COURSE, "data/facts.json"), encoding="utf-8"))


def load_params():
    """全量字段扫描结果（964 个），与页面策展的 11 个结构体是两回事。"""
    return json.load(open(os.path.join(COURSE, "data/params.json"), encoding="utf-8"))


def load_cfg():
    return json.load(open(os.path.join(COURSE, "data/configurators.json"), encoding="utf-8"))


def h(s):
    """最小 HTML 转义。正文里只用到这几个字符。"""
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace("/", "&#x2F;"))


def main():
    d = load_data()
    facts = load_facts()
    params = load_params()
    cfg = load_cfg()

    meta = d["meta"]
    n_mod = len(d["modules"])
    n_step = len(d["steps"])
    n_struct = len(d["structs"])
    n_cur = len(d["params"])
    n_flag = len(d["allFlags"])
    n_gate = len(d["gates"])
    n_gloss = len(d["glossary"])
    # 结构体字段：页面策展的 11 个结构体字段和，以及全量扫描命中的字段总数
    n_field = sum(len(s["fields"]) for s in d["structs"])
    n_field_all = len(params["fields"])
    n_cfg = cfg["runtimeLength"]
    n_cmd = cfg["virtctl"]["count"]
    n_route = cfg["counts"]["subresourceRoutes"]["count"]
    n_tf = cfg["counts"]["testFiles"]["count"]
    n_fast = sum(1 for s in d["steps"] if s["fast"])

    # 自检清单：从 app.js 的 items 数组里数（唯一源，避免两处维护）。
    # 数组形如  ["结论", "标签", "依据", "说明"], 每条占四行。
    # 逐行解析：只有「整行就是一个引号串 + 逗号」的行才算字段行，
    # 这样不会被结论文字里的引号或长句干扰（用正则跨行匹配会吃进整段）。
    app = open(os.path.join(COURSE, "assets/app.js"), encoding="utf-8").read()
    i = app.find("const items = [")
    # 收尾的 ]; 前面有缩进，用正则找第一个独立成行的 ];
    m_end = re.search(r"\n\s*\];", app[i:])
    seg = app[i: i + m_end.start()]
    KINDS = ("源码支撑", "注释说明", "推断", "未在源码中确认")
    labels = []
    for line in seg.splitlines():
        t = line.strip()
        m = re.fullmatch(r'"((?:[^"\\]|\\.)*)",', t)
        if m and m.group(1).startswith(KINDS):
            labels.append(m.group(1))
    n_check = len(labels)
    n_src = sum(1 for x in labels if x.startswith("源码支撑"))
    n_cmt = sum(1 for x in labels if x.startswith("注释说明"))
    n_inf = sum(1 for x in labels if x.startswith("推断"))
    n_unk = sum(1 for x in labels if x.startswith("未在源码中确认"))
    assert n_src + n_cmt + n_inf + n_unk == n_check, "标签归类有遗漏"

    # 模块体量表
    rows = "\n".join(
        f"<tr><td>{k + 1:02d}</td><td>{m['title']}</td>"
        f"<td>{fm['files']}</td><td>{fm['lines']}</td></tr>"
        for k, (m, fm) in enumerate(zip(d["modules"], facts["modules"]))
    )

    fast_steps = "、".join(s["title"] for s in d["steps"] if s["fast"])

    body = f"""---
title: "KubeVirt 全景源码课 · 一个 VMI 从 YAML 到 QEMU 的 {n_step} 段接力"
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

<p><strong>在线课程</strong>：<a href="/course/kubevirt-internals/index.html">KubeVirt 全景源码课</a>（{n_mod} 个模块 + 主流程分步动画 + 结构体浏览器 + 参数手册）</p>

<h2 id="基线"><a href="#基线" class="headerlink" title="基线"></a>基线</h2><table>
<thead>
<tr><th>项目</th><th>数值</th></tr>
</thead>
<tbody>
<tr><td>源码</td><td><code>/Users/clannad/git/kubevirt</code></td></tr>
<tr><td>commit</td><td><code>{meta['commit'][:12]}</code>（{meta['date']}，main）</td></tr>
<tr><td>Go 文件</td><td>{meta['goFiles']}</td></tr>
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

<h2 id="主流程-13-段接力"><a href="#主流程-13-段接力" class="headerlink" title="主流程-13-段接力"></a>主流程：{n_step} 段接力</h2>
<p>这条链是整份课的重心，也是篇幅最厚的一块。按角色分四个阶段：<strong>请求（API server 侧）→ 决策（virt-controller 侧）→ 编排（virt-handler 侧）→ 执行（virt-launcher 侧）</strong>，最后一段收尾回写状态。</p>
<table>
<thead>
<tr><th>#</th><th>阶段</th><th>这一步做什么</th></tr>
</thead>
<tbody>
{chr(10).join(f"<tr><td>{s['n']:02d}</td><td>{s['phase']}</td><td>{s['title']}</td></tr>" for s in d['steps'])}
</tbody></table>
<p>其中 {n_fast} 段标了「快路径」（{fast_steps}）：这些环节在稳态下不产生新的 API 写入，也不重启任何东西，是高频重复执行的路径。课程页里可以对快慢路径做切换对比——慢路径是首次创建，快路径是 reconcile 时的行为，两者走的代码常常不是同一个分支。</p>

<h3>最容易被忽略的一段：Pod 创建前的 15 个闸门</h3>
<p>第 6 段「Pod 创建前的 15 个闸门」是很多人第一遍读会直接跳过的地方。事实是 <code>sync()</code> 在真正生成 Pod 之前，有 15 个提前返回点，每个都在等一个条件：DataVolume 就绪、PVC 绑定、节点可调度、迁移中、被驱逐中……其中 <strong>4 个是显式延迟</strong>（重新入队等着，而不是报错）。</p>
<p>为什么要这么写？因为控制器是 level-triggered：它必须能在任意时刻被唤醒、重算一遍、发现「还是不行」、安静地退回去等下一次。报错会让 VMI 进入 Failed 状态，而「PVC 还没创建好」根本不是失败。整个 <code>sync()</code> 的结构就是一堆这样的判断。</p>
<p>这里有个具体的坑值得单独讲：<strong>WaitForFirstConsumer 死锁</strong>。如果 PVC 的 storageClass 是 WFFC，那么 PVC 要等 Pod 调度才绑定，而 Pod 又要等 PVC 就绪才创建——互相等，永远不动。KubeVirt 的规避方式在 <code>pkg&#x2F;virt-controller/watch/vmi/datavolumes.go</code>：<code>areDataVolumesReady</code> 把 <code>ready</code> 和 <code>wffc</code> 分成两个返回值，调用方对 wffc 的卷不阻塞 Pod 创建。源码注释原话是 <em>「Ready only becomes false if WFFC is also false.」</em>——一句话点明了为什么第二个返回值必须存在。</p>

<h2 id="翻译层-31-个-configurator"><a href="#翻译层-31-个-configurator" class="headerlink" title="翻译层-31-个-configurator"></a>翻译层：{n_cfg} 个 Configurator 串成一次翻译</h2>
<p>VMI 是 Kubernetes 对象，libvirt 要的是 XML。中间这一层是本项目最「工程化」的部分：不是一个大函数从头拼到尾，而是一个 <code>[]Configurator</code> 切片顺序执行，每个 Configurator 只负责域定义的一小块（磁盘、网卡、内存后端、iothread、CPU 拓扑……）。</p>
<p>主入口是 <code>Convert_v1_VirtualMachineInstance_To_api_Domain</code>，它构造切片后交给 <code>DomainBuilder.Build</code> 跑一个 for 循环。切片里是 {n_cfg - 1} 个字面量元素，外加一个互斥的 append 分支（KVM 或 MSHV，二选一），所以运行时长度是 <code>{n_cfg}</code>。</p>
<p><strong>这个数字我手写过一次「34」，脚本数出来是 {n_cfg}。</strong>准确口径是：切片字面量里 {n_cfg - 1} 个顶层元素，外加末尾一个<em>互斥</em> append 分支（KVM 或 MSHV，二选一），所以运行时长度是 {n_cfg}。手写会数多，是因为容易把条件追加里的两个分支都算上，又漏掉了嵌套结构里并不属于顶层切片的东西。</p>
<p>同样被抓出来的还有两处：virtctl 子命令我写的是 34，脚本数出 {n_cmd}（收尾的 <code>)</code> 被误当成一个子命令）；Pod 创建前的闸门我写的是 7，逐行解析 <code>sync()</code> 后数出 15。三处都是同一个病根：<strong>靠眼睛数代码</strong>。所以现在所有结构性数字都由 <code>tools/</code> 下的脚本扫出来，改完源码重跑一遍即可。</p>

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
{rows}
</tbody></table>
<p>每个模块都按同一套六问展开：<strong>作用是什么 &#x2F; 关键文件·结构体·函数 &#x2F; 关键参数与默认值 &#x2F; 调用链或数据流 &#x2F; 为什么这样设计 &#x2F; 常见误区</strong>。第 2 个模块（主流程）篇幅加倍，带分步动画。</p>
<p>另有工具页：{n_struct} 个结构体浏览器（这 {n_struct} 个共 {n_field} 个字段，可搜可筛；扫描器在 <code>types.go</code> 与 <code>schema.go</code> 里累计命中 {n_field_all} 个字段，页面只策展了最需要读的那 {n_struct} 个）、{n_cur} 个策展参数 + {n_flag} 个 flag 全量表（可搜索&#x2F;筛选&#x2F;排序）、{n_gate} 个 feature gate 总表、{n_gloss} 条术语表、{n_check} 条自检清单。</p>

<h2 id="行号是脚本读出来的"><a href="#行号是脚本读出来的" class="headerlink" title="行号是脚本读出来的"></a>行号是脚本读出来的，不是手抄的</h2>
<p>这条约束贯穿全站：正文里每个 <code>路径:符号</code> 在构建时都会被解析成真实行号，解析不到就<strong>构建失败</strong>，不会带着一个假行号上线。</p>
<ul>
<li><code>tools/scan_kubevirt.py</code> → <code>facts.json</code>：入口行数、九模块体量、核心类型、默认值、主流程符号是否存在</li>
<li><code>tools/scan_flow.py</code> → <code>flow.json</code>：{n_step} 段主流程，每段校验文件存在 + 符号真实 + 行号指向</li>
<li><code>tools/scan_pod_gates.py</code> → <code>pod_gates.json</code>：逐行解析 <code>sync()</code> 的每个提前返回点</li>
<li><code>tools/scan_params.py</code> → <code>params.json</code>：两种 flag 注册器都抓，把 <code>3 * time.Minute</code> 换算成 <code>180s</code></li>
<li><code>tools/scan_gates.py</code> → <code>gates.json</code>：gate 的状态、引入版本、注释摘要</li>
<li><code>tools/scan_configurators.py</code> → <code>configurators.json</code>：缩进 + 括号配对解析切片，区分字面量与互斥 append</li>
<li><code>tools&#x2F;kv_refs.py</code> + <code>tools&#x2F;build_data.py</code>：引用校验层，构建前逐条解析</li>
</ul>
<p><code>tools&#x2F;build_all.sh</code> 把这七步固定成一个顺序，因为 <code>build_data.py</code> 只能校验「引用能不能解析」，校验不了「这个数字是不是最新扫出来的」——顺序错了会拿旧数字通过校验。</p>

<h2 id="每条结论都标了可信度"><a href="#每条结论都标了可信度" class="headerlink" title="每条结论都标了可信度"></a>每条结论都标了可信度</h2>
<p>自检清单里 {n_check} 条结论，按四档标注：<strong>源码支撑 {n_src} 条</strong>（能指到具体代码行为）、<strong>注释说明 {n_cmt} 条</strong>（作者写在注释里的原话，逐字摘录可 grep 复核）、<strong>推断 {n_inf} 条</strong>（结构合理但源码没明说）、<strong>未在源码中确认 {n_unk} 条</strong>（没找到，不编）。</p>
<p>「注释说明」这一档比「源码支撑」更硬：它不是我从行为反推的，是作者自己写下了意图。比如 <code>schema.go</code> 里那句 <em>「Only one of its members may be specified.」</em> 出现了 12 次，说明「互斥联合体」是 KubeVirt API 的通用建模惯例，不是某个类型的特例。</p>
<p>反过来，标「未在源码中确认」的就是没找到证据的，请不要当事实用。</p>

<h2 id="建议读法"><a href="#建议读法" class="headerlink" title="建议读法"></a>建议读法</h2>
<ol>
<li>先看第 1 模块建立五进程的心智模型，别急着看代码。</li>
<li>第 2 模块跟着动画一步步走完 {n_step} 段，每段只关心「谁把什么交给了谁」。</li>
<li>然后按自己关心的方向挑：想调性能看第 6，想排查卡住看第 7，想扩 API 看第 4。</li>
<li>第 3、5 模块是「回头查」的，不适合通读。</li>
<li>最后过一遍自检清单，把标「推断」和「未确认」的记下来——那几条是我替你猜的。</li>
</ol>
<p>读完这份，再去看 <a href="/course/kubernetes-internals/index.html">Kubernetes 内部机制</a> 的 17 步接力，你会发现 KubeVirt 干的活就是在那条主干的第 7 步（Pod 创建）和第 8 步（kubelet 认领）之间，塞进了一整套虚拟机的生命周期管理。</p>
"""

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(body)

    print(f"-> {OUT}")
    print(f"   模块 {n_mod} / 步骤 {n_step} / 结构体 {n_struct}({n_field} 字段) / "
          f"参数 {n_cur}+{n_flag} / gate {n_gate} / 术语 {n_gloss}")
    print(f"   Configurator {n_cfg} / virtctl {n_cmd} / 路由 {n_route} / 测试文件 {n_tf}")
    print(f"   自检 {n_check} 条 = 源码 {n_src} + 注释 {n_cmt} + 推断 {n_inf} + 未确认 {n_unk}")
    print(f"   正文 {len(body)} 字符")


if __name__ == "__main__":
    main()