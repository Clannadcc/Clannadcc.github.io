---
title: "Open vSwitch 源码学习报告 · 从进程模型到数据面"
date: 2026-11-17 14:45:00
updated: 2026-11-17 14:46:48
categories:
  - ["源码分析", "网络虚拟化"]
tags:
  - "源码分析"
  - "OVS"
  - "OpenFlow"
  - "OVSDB"
  - "数据面"
  - "内核网络"
comments: true
---

<p>Open vSwitch 是一个”看着简单、读起来吓人”的项目：核心就一句话——<strong>第一次见到的包走慢路径问用户态，再见到的包在内核里直接转发</strong>。但围绕这一句话，它长出了三个进程、一套数据库、四层 OpenFlow 栈、一套 netlink 方言和三套缓存。</p>
<p>这份报告的目标不是”读完”，而是<strong>建立心智模型</strong>：先看全景，再看数据包怎么走，最后才进各个模块的源码。每一处结论都标 <code>文件:行号</code>，并且区分<strong>源码实现</strong>、<strong>注释说明</strong>与<strong>推断</strong>；本仓库里确实查不到的，直接写”未在源码中确认”。</p>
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
<td><code>/Users/cooldercoolder/git/ovs</code></td>
</tr>
<tr>
<td>commit</td>
<td><code>e77c3bac93f5f62234e5e586b6b02488a43e4557</code></td>
</tr>
<tr>
<td>版本</td>
<td>v4.0.90（分支 main）</td>
</tr>
<tr>
<td>关键前提</td>
<td><strong>仓库已无 <code>datapath/</code> 目录</strong>，2022 年由 <code>422e90437</code>「make: Remove the Linux datapath」移除，内核模块随内核树维护</td>
</tr>
<tr>
<td>核心文件</td>
<td><code>ofproto/ofproto.c</code> 9543 行 · <code>ofproto/ofproto-dpif.c</code> 7572 行 · <code>ofproto/ofproto-dpif-upcall.c</code> 3825 行 · <code>ofproto/ofproto-dpif-xlate.c</code> 8931 行 · <code>lib/dpif-netlink.c</code> 4472 行 · <code>lib/dpif-netdev.c</code> 9442 行</td>
</tr>
<tr>
<td>OVSDB</td>
<td><code>vswitchd/vswitch.ovsschema</code> 749 行，19 张表</td>
</tr>
</tbody></table>
<h2 id="已产出模块"><a href="#已产出模块" class="headerlink" title="已产出模块"></a>已产出模块</h2><table>
<thead>
<tr>
<th>#</th>
<th>模块</th>
<th>一句话重点</th>
<th>页面</th>
</tr>
</thead>
<tbody><tr>
<td>01</td>
<td>整体架构与进程模型</td>
<td>三个进程 + 内核模块；<code>datapath_type</code> 空串归一化为 <code>system</code></td>
<td><a href="/course/ovs/arch.html">进入</a></td>
</tr>
<tr>
<td>02</td>
<td>数据包处理全流程</td>
<td>可播放动画：8 步慢路径 &#x2F; 4 步快路径，<code>xlate</code> 一次翻译同时算 mask</td>
<td><a href="/course/ovs/packet.html">进入</a></td>
</tr>
<tr>
<td>03</td>
<td>OVSDB</td>
<td>19 张表树状浏览器；precommit 八步；IDL 的 <code>wait</code> 乐观并发</td>
<td><a href="/course/ovs/ovsdb.html">进入</a></td>
</tr>
<tr>
<td>04</td>
<td>OpenFlow 协议栈</td>
<td><strong>FlowMod 不写内核流表</strong>，只改用户态 classifier，失效靠 <code>tables_version</code></td>
<td><a href="/course/ovs/ofproto.html">进入</a></td>
</tr>
<tr>
<td>05</td>
<td>Datapath 接口层</td>
<td><strong>一套编码两个消费者</strong>：同一串 nlattr 既下内核也自己执行</td>
<td><a href="/course/ovs/datapath.html">进入</a></td>
</tr>
</tbody></table>
<p>行前提醒：本站首页的<a href="/course/ovs/index.html">全景架构图</a>节点可以点击跳转，是理解全局最快的方式。</p>
<h2 id="手册"><a href="#手册" class="headerlink" title="手册"></a>手册</h2><table>
<thead>
<tr>
<th>页面</th>
<th>内容</th>
</tr>
</thead>
<tbody><tr>
<td><a href="/course/ovs/params.html">参数手册</a></td>
<td>20 条高频&#x2F;易误解配置，按”影响大 &#x2F; 常调 &#x2F; 易误解”筛选，支持搜索、模块筛选、排序、展开</td>
</tr>
<tr>
<td><a href="/course/ovs/glossary.html">术语表</a></td>
<td>29 个术语中英对照，每条附源码位置与常见坑</td>
</tr>
</tbody></table>
<h2 id="三个最容易踩的坑"><a href="#三个最容易踩的坑" class="headerlink" title="三个最容易踩的坑"></a>三个最容易踩的坑</h2><p><strong>① <code>ovs-dpctl dump-flows</code> 行数 ≠ 下发的规则数。</strong><br><code>rule_construct()</code>（<code>ofproto-dpif.c:4931-4951</code>）里**没有 <code>dpif_flow_put</code>**，只做校验和统计初始化。内核流表是第一个包触发 upcall 时才生成的，所以下 10 万条规则，内核里可能只有几百条。</p>
<p><strong>② 下标 254 是隐藏表，不是 255。</strong><br>可用表 0–253，<code>TBL_INTERNAL = 254</code>（<code>ofproto-dpif.h:68</code>）。写 255 会直接被拒。</p>
<p><strong>③ 用户态流表和内核流表不是同一份东西。</strong><br><code>OVS_KEY_ATTR_PACKET_TYPE</code>（29 号）是用户态”抢占”的号段，uAPI 注释写着 <em>should not be sent to the kernel</em>，下发前会被 <code>put_exclude_packet_type()</code>（<code>dpif-netlink.c:4248</code>）剥掉。所以 <code>dump-flows</code> 里看到的字段，内核流表里不一定有。</p>
<h2 id="源码引用约定"><a href="#源码引用约定" class="headerlink" title="源码引用约定"></a>源码引用约定</h2><ul>
<li>每个结论后标 <code>路径:行号</code> 或 <code>路径:函数名</code>；</li>
<li>标注区分：<strong>源码实现</strong>（有代码）&#x2F; <strong>注释说明</strong>（作者原话）&#x2F; <strong>推断</strong>（我的判断）；</li>
<li>涉及内核内部实现的地方一律写”未在源码中确认”——因为本仓库不含内核模块代码，只含 uAPI 契约（<code>include/linux/openvswitch.h</code>，1238 行）与用户态侧实现。</li>
</ul>
<h2 id="后续"><a href="#后续" class="headerlink" title="后续"></a>后续</h2><p>还差四个模块：DPDK 与高性能转发、QoS &#x2F; 流控、命令行工具与运维入口、构建测试与调试，以及最后的自检清单页（逐条标注哪些结论有源码支撑）。</p>

