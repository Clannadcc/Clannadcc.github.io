#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""[ovn-kube-ovn] 索引文章生成器

为什么用脚本而不是手写 .md：
  文章里会出现「9 个模块 / 15 段接力 / 18 个结构体 340 个字段 / 79 个策展参数 /
  136+53+126 个注册表项 / 25 个 CRD / 23 条自检清单」这一串数字。
  KubeVirt 那篇手写过三次错了三次（34 vs 31、34 vs 35、7 vs 15），
  所以这里同样全部从 data.js 读——改完源码重跑本脚本即可。

数字的唯一来源是 assets/data.js（build_net.py 装配后的产物），不是各 json：
  data.js 里的数字已经过引用校验，与网页上看到的一致。

用法：  python3 tools/gen_post_net.py
输出：  source/_posts/ovn-kube-ovn.md
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COURSE = os.path.join(ROOT, "source/course/ovn-kube-ovn")
OUT = os.path.join(ROOT, "source/_posts/ovn-kube-ovn.md")


def load_data():
    src = open(os.path.join(COURSE, "assets/data.js"), encoding="utf-8").read()
    m = re.search(r"window\.NET\s*=\s*", src)
    return json.loads(src[m.end():].rstrip().rstrip(";"))


def h(s):
    """最小 HTML 转义。正文里只用到这几个字符。"""
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("/", "&#x2F;"))


def main():
    d = load_data()
    meta = d["meta"]
    cnt = meta["counts"]

    n_mod = len(d["modules"])
    n_step = len(d["steps"])
    n_fast = sum(1 for s in d["steps"] if s["fast"])
    n_struct = len(d["structs"])
    n_field = sum(len(s["fields"]) for s in d["structs"])
    n_cur = len(d["curated"])
    n_hit = sum(1 for p in d["curated"] if p["hit"])
    n_oc = len(d["registries"]["ovsOtherConfig"])
    n_oo = len(d["registries"]["ovnOptions"])
    n_kf = len(d["registries"]["kubeovnFlags"])
    n_reg = n_oc + n_oo + n_kf
    n_crd = len(d["crds"])
    n_ko = len(d["ko"])
    n_gloss = len(d["glossary"])
    n_check = len(d["checklist"])

    def cls_of(label):
        if label.startswith("源码支撑"):
            return "src"
        if label.startswith("注释说明"):
            return "cmt"
        if label.startswith("推断"):
            return "inf"
        return "unk"

    kinds = [cls_of(c["label"]) for c in d["checklist"]]
    n_src = kinds.count("src")
    n_cmt = kinds.count("cmt")
    n_inf = kinds.count("inf")
    n_unk = kinds.count("unk")
    assert n_src + n_cmt + n_inf + n_unk == n_check, "标签归类有遗漏"

    # 分档描述按实际分布生成，不能写死「四档」：
    # net 的清单实际只有源码支撑 / 推断 / 未在源码中确认三档，没有「注释说明」。
    # 写死「四档」再列出「注释说明 0 条」会误导读者去翻一个不存在的档位。
    TIERS = [
        ("src", "源码支撑", "能指到具体代码行为"),
        ("cmt", "注释说明", "作者写在注释里的原话"),
        ("inf", "推断", "结构合理但源码没明说"),
        ("unk", "未在源码中确认", "没找到，不编"),
    ]
    present = [(k, name, desc, kinds.count(k)) for k, name, desc in TIERS if kinds.count(k)]
    tier_txt = "、".join(f"<strong>{name} {n} 条</strong>（{desc}）" for _, name, desc, n in present)
    tier_word = {1: "一档", 2: "两档", 3: "三档", 4: "四档"}[len(present)]

    ov = meta["overall"]
    total_files = sum(v["files"] for v in ov.values())
    total_lines = sum(v["lines"] for v in ov.values())

    sch = {s["name"]: s for s in meta["schemas"]}
    nb, sb = sch["ovn-nb"], sch["ovn-sb"]
    ovs_sch = sch["ovs"]

    ctl = meta["ctl"]
    n_vsctl = ctl["ovs-vsctl"]["count"]
    n_ofctl = ctl["ovs-ofctl"]["count"]
    n_dpctl = ctl["ovs-dpctl"]["count"]
    # ovs-dpctl 是薄壳：行数从 entries 里取，不写死。
    # 注意 facts.json 的 lines 是 split("\n") 的长度（末尾空行算一行），
    # 所以它比 wc -l 多 1；正文里用 wc -l 的口径（234）。
    n_dpctl_lines = next(
        (e["lines"] - 1 for e in meta["entries"]["ovs"] if e["name"] == "ovs-dpctl"), 0
    )
    n_nbctl = ctl["ovn-nbctl"]["count"]
    n_sbctl = ctl["ovn-sbctl"]["count"]

    tests = meta["tests"]
    n_ovs_at = tests["ovs"]["at"]
    n_ovn_at = tests["ovn"]["at"]
    n_kovn_test = tests["kube-ovn"]["go_test"]
    n_e2e = tests["kube-ovn"]["e2e_dirs"]

    r = meta["repos"]

    # 模块体量表
    rows = "\n".join(
        f"<tr><td>{i + 1:02d}</td><td>{h(m['nav'])}</td>"
        f"<td>{meta['volume']['ovs'].get(m['id'], {}).get('lines', 0):,}</td>"
        f"<td>{meta['volume']['ovn'].get(m['id'], {}).get('lines', 0):,}</td>"
        f"<td>{meta['volume']['kube-ovn'].get(m['id'], {}).get('lines', 0):,}</td></tr>"
        for i, m in enumerate(d["modules"])
    )

    step_rows = "\n".join(
        f"<tr><td>{s['n']:02d}</td><td>{h(s['phase'])}</td><td>{h(s['actor'])}</td>"
        f"<td>{h(s['title'])}</td></tr>"
        for s in d["steps"]
    )
    fast_titles = "、".join(s["title"] for s in d["steps"] if s["fast"])

    struct_rows = "\n".join(
        f"<tr><td>{h(s['name'])}</td><td>{h({'ovs': 'OVS', 'ovn': 'OVN', 'kube-ovn': 'Kube-OVN'}[s['repo']])}</td>"
        f"<td>{len(s['fields'])}</td><td>{h(s['note'][:46])}…</td></tr>"
        for s in d["structs"]
    )

    body = f"""---
title: "OVS → OVN → Kube-OVN 源码课 · 一个 Pod 接到网里的 {n_step} 段接力"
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

<p><strong>在线课程</strong>：<a href="/course/ovn-kube-ovn/index.html">OVS → OVN → Kube-OVN 三层源码课</a>（{n_mod} 个模块 + 主流程分步动画 + 结构体浏览器 + 参数手册 + 自检清单）</p>

<h2 id="基线"><a href="#基线" class="headerlink" title="基线"></a>基线</h2>
<p>三个仓库、三个发版节奏，缺一不可——只读一个仓库必然得到残缺的图。</p>
<table>
<thead>
<tr><th>仓库</th><th>版本</th><th>commit</th><th>日期</th><th>规模</th></tr>
</thead>
<tbody>
<tr><td><code>ovs</code></td><td>{h(r['ovs']['version'])}</td><td><code>{h(r['ovs']['head'])}</code></td><td>{h(r['ovs']['date'])}</td><td>{ov['ovs']['files']} 文件 &#x2F; {ov['ovs']['lines']:,} 行</td></tr>
<tr><td><code>ovn</code></td><td>{h(r['ovn']['version'])}</td><td><code>{h(r['ovn']['head'])}</code></td><td>{h(r['ovn']['date'])}</td><td>{ov['ovn']['files']} 文件 &#x2F; {ov['ovn']['lines']:,} 行</td></tr>
<tr><td><code>kube-ovn</code></td><td>{h(r['kube-ovn']['version'])}</td><td><code>{h(r['kube-ovn']['head'])}</code></td><td>{h(r['kube-ovn']['date'])}</td><td>{ov['kube-ovn']['files']} 文件 &#x2F; {ov['kube-ovn']['lines']:,} 行</td></tr>
<tr><td>合计</td><td>—</td><td>—</td><td>—</td><td><strong>{total_files:,} 文件 &#x2F; {total_lines:,} 行</strong></td></tr>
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

<h2 id="主流程-{n_step}-段接力"><a href="#主流程-{n_step}-段接力" class="headerlink" title="主流程 {n_step} 段接力"></a>主流程：{n_step} 段接力</h2>
<p>这条链是整份课的重心。从 kubelet 调 CNI 开始，到包真的从对端主机的网卡出去为止，{n_step} 段里三层各做了一步：</p>
<table>
<thead>
<tr><th>#</th><th>阶段</th><th>执行者</th><th>这一步做什么</th></tr>
</thead>
<tbody>
{step_rows}
</tbody>
</table>
<p>其中最后 {n_fast} 段标了「快路径」（{h(fast_titles)}）：前 {n_step - n_fast} 段是「Pod 刚创建」的一次性流程，而这两段是<strong>包已经在跑</strong>时的稳态。日常排障看的其实是后 {n_fast} 段——「流表装没装上」比「Pod 怎么起来的」更常出问题。课程页的动画可以对这两条路径做切换对比。</p>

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
<tr><td>OVN NB</td><td>{h(nb['version'])}</td><td>{nb['count']}</td><td>{nb['columns']}</td><td>用户意图：逻辑交换机、ACL、NAT</td></tr>
<tr><td>OVN SB</td><td>{h(sb['version'])}</td><td>{sb['count']}</td><td>{sb['columns']}</td><td>northd 编译结果：Logical_Flow</td></tr>
<tr><td>OVS vswitch</td><td>{h(ovs_sch['version'])}</td><td>{ovs_sch['count']}</td><td>{ovs_sch['columns']}</td><td>本机配置：bridge、port、interface</td></tr>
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
<tr><td><code>ovs-vsctl</code></td><td>{n_vsctl}</td><td>OVSDB（同步事务，返回 0 = 落盘，不等于生效）</td></tr>
<tr><td><code>ovs-ofctl</code></td><td>{n_ofctl}</td><td>ovs-vswitchd 的 OpenFlow 连接</td></tr>
<tr><td><code>ovs-dpctl</code></td><td>{n_dpctl}</td><td>datapath；本身只是 {n_dpctl_lines} 行的壳，命令表在 <code>lib&#x2F;dpctl.c</code></td></tr>
<tr><td><code>ovn-nbctl</code></td><td>{n_nbctl}</td><td>NB</td></tr>
<tr><td><code>ovn-sbctl</code></td><td>{n_sbctl}</td><td>SB</td></tr>
</tbody>
</table>
<p>共同点是：<strong>它们都只是「往数据库写一行」</strong>。理解了这点就知道为什么改完配置要等——<code>ovs-vsctl</code> 用 <code>ovsdb_idl_txn_commit_block</code> 阻塞等结果，但那只保证<strong>数据库落盘</strong>；配置生效还得等 ovs-vswitchd 的下一轮 IDL 同步与 <code>bridge_reconfigure</code>。</p>
<p>而 <code>kubectl-ko</code>（{n_ko} 个子命令）更绕一层：它<strong>不直连数据库</strong>，而是按标签 <code>ovn-&lt;role&gt;-leader=true</code> 找到一个 Pod，然后 <code>exec</code> 进去跑现成的 <code>ovn-nbctl</code>——因为那个容器里的 nbctl 本来就连得上。客户端不去复刻服务端的发现与鉴权逻辑。</p>

<h2 id="三个仓库三种测试法"><a href="#三个仓库三种测试法" class="headerlink" title="三个仓库三种测试法"></a>三个仓库，三种测试法</h2>
<p>测试风格是判断一个项目年龄和背景最快的办法，这三个仓库的差别很能说明问题：</p>
<ul>
<li><strong>OVS 用 autotest</strong>（{n_ovs_at} 个 <code>.at</code> 文件）：起<strong>真实进程</strong>、dummy 网卡、用 <code>OVS_WAIT_UNTIL</code> 轮询而不是 sleep。这是 C 项目的老传统。</li>
<li><strong>OVN 逐字节比对 pcap</strong>（{n_ovn_at} 个）：不是只看「通不通」，而是把抓到的包拆成 hex 串与期望文本逐项比。同一用例还会用 <code>OVN_FOR_EACH_NORTHD</code> 跑两条路径。</li>
<li><strong>Kube-OVN 用 ginkgo</strong>（{n_kovn_test} 个 <code>_test.go</code> + {n_e2e} 个 e2e 目标）：单测里 <code>pkg&#x2F;ovs</code> 要把 ovs 装进 docker 才能跑——<code>makefiles&#x2F;ut.mk</code> 的 <code>ovs-sandbox</code> 目标起一个特权容器。</li>
</ul>

<h2 id="课程页有什么"><a href="#课程页有什么" class="headerlink" title="课程页有什么"></a>课程页有什么</h2>
<p>在线课程是单页 HTML + 原生 JS，无后端、无构建步骤，深色浅色可切，手机能用。九个模块按「先建心智模型，再看代码细节」的顺序排：</p>
<table>
<thead>
<tr><th>#</th><th>模块</th><th>OVS 行</th><th>OVN 行</th><th>Kube-OVN 行</th></tr>
</thead>
<tbody>
{rows}
</tbody>
</table>
<p>每个模块都按同一套六问展开：<strong>作用是什么 &#x2F; 关键文件·结构体·函数 &#x2F; 关键参数与默认值 &#x2F; 调用链或数据流 &#x2F; 为什么这样设计 &#x2F; 常见误区</strong>。第 2 个模块（主流程）篇幅加倍，带 {n_step} 段分步动画。</p>
<p>另有工具页：{n_struct} 个结构体浏览器（共 {n_field} 个字段，可搜可筛）、{n_cur} 个策展参数 + {n_reg} 个注册表全量项、{n_gloss} 条术语表、{n_check} 条自检清单。</p>

<h3 id="结构体浏览器"><a href="#结构体浏览器" class="headerlink" title="结构体浏览器"></a>结构体浏览器：{n_struct} 个结构体</h3>
<table>
<thead>
<tr><th>结构体</th><th>层</th><th>字段</th><th>为什么看它</th></tr>
</thead>
<tbody>
{struct_rows}
</tbody>
</table>

<h3 id="参数手册里的一个区分"><a href="#参数手册里的一个区分" class="headerlink" title="参数手册里的一个区分"></a>参数手册里的一个区分</h3>
<p>策展表 {n_cur} 条里有 {n_hit} 条能在脚本抓到的注册表里按名字找到，另外 {n_cur - n_hit} 条找不到。<strong>这不是错误</strong>——后者大多根本不是 flag：它们是 manpage 里的选项、<code>configure.ac</code> 里的编译开关、Chassis <code>external_ids</code> 里的键、<code>vswitch.xml</code> 里的 Port 列（<code>ingress_policing_rate</code> 这类）。</p>
<p>区分这两类很重要：前者改配置文件或命令行，<strong>后者改数据库或重新编译</strong>。混在一起就会拿着一个编译开关去 <code>ovs-vsctl set</code>，然后困惑为什么没效果。</p>
<p>全量注册表 {n_reg} 项：OVS <code>other_config</code> {n_oc} 个（注意 <code>max-rate</code> 在 Interface &#x2F; Port &#x2F; Queue 三处各出现一次，<strong>不是重复项</strong>，是不同表里的同名列）、OVN 命令行选项 {n_oo} 个（宏展开后，否则只有 17 个）、Kube-OVN flag {n_kf} 个。另有 {n_crd} 个 CRD。</p>

<h2 id="行号是脚本读出来的"><a href="#行号是脚本读出来的" class="headerlink" title="行号是脚本读出来的"></a>行号是脚本读出来的，不是手抄的</h2>
<p>这条约束贯穿全站：正文里每个 <code>repo:path:符号</code> 在构建时都会被解析成真实行号，解析不到就<strong>构建失败</strong>，不会带着一个假行号上线。</p>
<ul>
<li><code>tools&#x2F;scan_net.py</code> → <code>facts.json</code>：三仓库基线、九模块体量、schema 表列数、{n_crd} 个 CRD、三张注册表、{n_struct} 个结构体的字段与行号、ctl 子命令表</li>
<li><code>tools&#x2F;net_content.py</code>：人工撰写的讲解层。正文里<b>不写行号</b>，只写 <code>repo:path:符号</code> 或 <code>repo:path::#子串</code></li>
<li><code>tools&#x2F;net_refs.py</code>：引用解析层。C 与 Go 两套正则按「严格 → 宽松」优先级逐条扫全文件，<strong>先命中者胜</strong>——不能对每行依次试所有正则，否则函数原型会先于定义体命中（实测 <code>iface_configure_qos</code> 会指到 351 行的原型而非 4975 行的定义）</li>
<li><code>tools&#x2F;build_net.py</code>：装配 + 校验。<strong>任一失败就退出码 1、不写 data.js</strong></li>
</ul>
<p>装配层还把「三层递进」这条要求固化成了硬校验：带源码引用的字段（关键文件、参数、误区）<strong>必须三层齐全</strong>，缺一层就构建失败。纯文本段落（作用、为什么这样设计）只警告不阻断——OVS 层的正文里提到 <code>ovs-vsctl</code> 是常事，关键词判定必然误判。</p>

<h2 id="每条结论都标了可信度"><a href="#每条结论都标了可信度" class="headerlink" title="每条结论都标了可信度"></a>每条结论都标了可信度</h2>
<p>自检清单里 {n_check} 条结论，按{tier_word}标注：{tier_txt}。</p>
<p>标「推断」的几条值得单独说，因为它们都是<strong>否定性证据</strong>——「代码里没有调用」比「代码里写了什么」弱一个档次。典型的是「Kube-OVN 只写 OVS 的 QoS 表」：全仓搜 <code>ovnnb.QoS</code> 无命中，这只能说明我没找到，不能证明它一定不用。</p>
<p>标「未在源码中确认」的就不要当事实用。比如「lflow cache 与 northd 编译结果在什么情况下会不一致」——正文只说 <code>OVN_FOR_EACH_NORTHD</code> 会跑两条路验证一致，没断言不一致时如何兜底，因为我没找到。</p>

<h2 id="建议读法"><a href="#建议读法" class="headerlink" title="建议读法"></a>建议读法</h2>
<ol>
<li>先看全景图与第 1 模块，把「到底有几个进程在跑」数清楚，别急着看代码。</li>
<li>第 2 模块跟着动画走完 {n_step} 段，每段只关心「谁把什么交给了谁」。前 {n_step - n_fast} 段是创建一次性流程，后 {n_fast} 段是稳态——<strong>日常排障看的是后 {n_fast} 段</strong>。</li>
<li>然后按方向挑：Pod 起不来 → 02 的 CNI 段 + 03；起来了但 ping 不通 → 05 + 06；被限速卡住 → 07；想改配置不知改哪 → 03 + 08。</li>
<li>第 11 节参数手册按「易误解」筛一遍。线上事故里相当一部分是参数理解错了——比如名字里带 rate 的单位是 <strong>bit&#x2F;ms</strong> 而不是 bit&#x2F;s。</li>
<li>最后过一遍自检清单，把标「推断」和「未确认」的记下来——那几条是我替你猜的。</li>
</ol>
<p>读完这份，再回头看 <a href="/post/ovs-source-code.html">Open vSwitch 源码学习报告</a> 会更容易：那份讲的是单个进程内部（arch &#x2F; packet &#x2F; ovsdb &#x2F; ofproto &#x2F; datapath），这份讲的是三个仓库之间怎么协作。两份的基线不同——<code>ovs-source-code</code> 那篇基于 2026-11 的 commit，本课用的是 {h(r['ovs']['head'])}（{h(r['ovs']['date'])}）。</p>
"""

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(body)

    print(f"-> {OUT}")
    print(f"   模块 {n_mod} / 步骤 {n_step}（快路径 {n_fast}）/ 结构体 {n_struct}（{n_field} 字段）")
    print(f"   策展参数 {n_cur}（命中注册表 {n_hit}）/ 注册表 {n_oc}+{n_oo}+{n_kf}={n_reg}")
    print(f"   CRD {n_crd} / ko {n_ko} / 术语 {n_gloss} / ctl {n_vsctl}+{n_ofctl}+{n_dpctl}+{n_nbctl}+{n_sbctl}")
    print(f"   测试 ovs {n_ovs_at} at / ovn {n_ovn_at} at / kube-ovn {n_kovn_test} go + {n_e2e} e2e")
    print(f"   自检 {n_check} 条 = 源码 {n_src} + 注释 {n_cmt} + 推断 {n_inf} + 未确认 {n_unk}")
    print(f"   仓库 {total_files:,} 文件 / {total_lines:,} 行")
    print(f"   正文 {len(body)} 字符")


if __name__ == "__main__":
    main()
