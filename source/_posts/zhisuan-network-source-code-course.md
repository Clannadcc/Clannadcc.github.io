---
title: "智算组网全景课 · 从 8 卡服务器到万卡集群的硬件方案与 NCCL 选路源码"
date: 2026-12-09 11:00:00
updated: 2026-12-09 10:47:28
categories:
  - ["源码分析", "AI 基础设施"]
tags:
  - "源码分析"
  - "NCCL"
  - "RDMA"
  - "智算中心"
  - "组网"
  - "InfiniBand"
  - "RoCE"
  - "Rail-optimized"
comments: true
---

<p>市面上智算方案到底有哪些？硬件怎么分布、网怎么组？一句话版本：<strong>NVIDIA 走「单机 8 卡 + IB rail 胖树」的 scale-out 路线（DGX SuperPOD），GB200 NVL72 把 scale-up 域扩到整机柜 72 卡，华为 CloudMatrix384 用 16 柜全光互联把 384 颗昇腾拼成「一台大计算机」</strong>。而无论哪家硬件，NCCL 都要在初始化时把机房布线「编译」成 Ring&#x2F;Tree——这份导读带你把这条编译链读穿。</p>
<p>这份报告面向「会 C 和 Linux 命令行，但没接触过智算组网、RDMA、集合通信拓扑」的读者。不要求改源码，只要求读完脑子里有一张图：一台 DGX 的 8 张卡怎么经 NVLink 抱成团，8 张 IB 网卡怎么按 rail 对齐接上 leaf 交换机，NCCL 怎么探测拓扑、算距离、搜环树，以及卡在哪一环该看哪里。</p>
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
<td><code>~/git/nccl</code> · <code>2.32.7</code> · commit <code>351f33f</code>（2026-11-23）· src 556 文件 &#x2F; 177,870 行</td>
</tr>
<tr>
<td>组网核心</td>
<td><code>src/graph/</code> 10 文件 &#x2F; 8,349 行（topo&#x2F;paths&#x2F;search&#x2F;connect&#x2F;xml）</td>
</tr>
<tr>
<td>硬件规格</td>
<td>DGX SuperPOD H100 参考架构、GB200 NVL72 公开资料、华为昇腾硬件彩页，逐条标出处</td>
</tr>
<tr>
<td>第三方测算</td>
<td>CloudMatrix384 光模块&#x2F;功耗（SemiAnalysis），单独标注不与官方规格混排</td>
</tr>
</tbody></table>
<p><strong>在线课程</strong>：<a href="/course/zhisuan-network/index.html">智算组网全景课</a>（交互式：可点击全景架构图、18 步跨机 AllReduce 动画、5 种拓扑形态浏览器、8 个结构体浏览器、39 个策展参数 + 240 个全量参数、25 条术语、42 条自检清单）</p>
<h2 id="先建立心智模型：物流园区"><a href="#先建立心智模型：物流园区" class="headerlink" title="先建立心智模型：物流园区"></a>先建立心智模型：物流园区</h2><p>把一个智算集群想成一座物流园区：</p>
<ul>
<li><strong>每台 8 卡服务器是一栋厂房</strong>：厂房内部 8 个车间之间有高速传送带（NVLink，每卡 900GB&#x2F;s 双向），这是 scale-up 域。</li>
<li><strong>厂房之间有 8 条专属货运通道</strong>（8 张 IB 网卡，NDR 各 50GB&#x2F;s）：同号通道直连同一个分拣中心（rail leaf 交换机），A 厂 3 号窗只对接 B 厂 3 号窗——这就是 <strong>rail-optimized</strong>。分拣中心之间才有高速公路（spine），跨 rail 流量才上去。</li>
<li><strong>仓库和物业走另外的路</strong>：存储网（独立 IB，checkpoint&#x2F;数据集）和管理网（以太网，SSH&#x2F;监控&#x2F;BMC）与计算网物理分离，三种流量互不抢道。</li>
</ul>
<p>机内与机外带宽差约一个数量级（900 vs 8×50 GB&#x2F;s），这个落差就是所有组网设计的出发点：<strong>能不出机的流量绝不出机，必须出机的流量走最短路</strong>。</p>
<h2 id="三种硬件方案，一句话分工"><a href="#三种硬件方案，一句话分工" class="headerlink" title="三种硬件方案，一句话分工"></a>三种硬件方案，一句话分工</h2><table>
<thead>
<tr>
<th>方案</th>
<th>路线</th>
<th>关键数字（出处见课程 12 节）</th>
</tr>
</thead>
<tbody><tr>
<td>DGX SuperPOD (H100)</td>
<td>scale-out · IB rail 胖树</td>
<td>SU&#x3D;32 节点挂 8 leaf；4 SU&#x3D;127 节点 1016 GPU；计算&#x2F;存储&#x2F;带内&#x2F;带外四网分离</td>
</tr>
<tr>
<td>GB200 NVL72</td>
<td>scale-up 优先 · 机柜即机器</td>
<td>72 B200+36 Grace 单柜 NVLink5 全互联，铜缆背板，每卡 1.8TB&#x2F;s 双向</td>
</tr>
<tr>
<td>华为 CloudMatrix384</td>
<td>系统工程 · 全光超节点</td>
<td>384 昇腾+192 鲲鹏 16 柜；灵衢 D2D 784GB&#x2F;s；48TB 统一编址；307.2 PFLOPS@FP16</td>
</tr>
</tbody></table>
<p>华为路线的本质是<strong>拿系统工程（光互联+液冷+电力）换单芯片代差</strong>：单卡落后就拼互联规模，代价是约 6912 个 400G 光模块与约 560kW 功耗（SemiAnalysis 测算，非官方口径）。</p>
<h2 id="三个我认为最容易被讲错的地方"><a href="#三个我认为最容易被讲错的地方" class="headerlink" title="三个我认为最容易被讲错的地方"></a>三个我认为最容易被讲错的地方</h2><ol>
<li><strong>「8 张网卡是为了冗余」——错。</strong> 是为了带宽聚合 + rail 对齐。NCCL 源码里 <code>railId</code> 由网卡 guid 哈希生成（<code>topo.cc</code> ncclTopoGetNetDevKey），搜索时 <code>CROSS_NIC=0</code> 强制同号 rail 配对（<code>search.cc</code> ncclTopoSearchCheckNet），Postset 还把奇偶机的 channel 对调摊平双向流量——注释原话 “Alternate rings to avoid crossing rails.”。</li>
<li><strong>「NCCL 能自动发现交换机拓扑」——错。</strong> 它只看得到本机 PCIe&#x2F;NVLink 和网卡属性；交换机世界靠 railId&#x2F;planeId 约定。机房布线错了它只会报 QP 超时——但源码里内置了提示：”the NICs are not cross-rail connected”，让你设 <code>NCCL_CROSS_NIC=0</code> 验证（<code>ibvwrap.cc</code> printIbModifyQpHint）。</li>
<li><strong>「GDR 有卡就能开」——错。</strong> 还要距离够近：<code>ncclTopoCheckGdr</code> 默认门槛 <code>PATH_PXB</code>（GPU 与 NIC 同 PCIe switch subtree）。DGX 机型把 NIC 和 GPU 放同一 PCIe switch 下就是为这个；距离超了就自动降级走 CPU 内存中转。</li>
</ol>
<h2 id="课程的九个模块"><a href="#课程的九个模块" class="headerlink" title="课程的九个模块"></a>课程的九个模块</h2><ol>
<li><strong>整体架构</strong>——三层带宽（NVLink 域&#x2F;rail 计算网&#x2F;spine）与三网分离，一次画清</li>
<li><strong>主流程：18 步接力</strong>——前 12 步铺路（TCP 引导&#x2F;拓扑融合&#x2F;距离矩阵&#x2F;图搜索&#x2F;QP 建链），后 6 步跑车（机内 ReduceScatter→跨机 rail RDMA→机内 AllGather），可单步动画、切快慢路径</li>
<li><strong>拓扑与配置存储层</strong>——没有数据库：&#x2F;sys 是事实来源，XML 是运行时状态，环境变量是干预入口；NIC 估速 <code>mbps/8000</code> 一行值得盯</li>
<li><strong>协议栈</strong>——TCP 引导、IB verbs 数据、以太网管理三张网；IB vs RoCE 的差异被 GID&#x2F;SL&#x2F;TC 参数吸收</li>
<li><strong>执行引擎：图搜索</strong>——followPath 扣带宽、回溯找环树；预算 524288 步（注释：约一秒）；带宽档位是硬编码数组不是连续优化</li>
<li><strong>高性能路径四件套</strong>——rail 对齐、PXN（借邻居 GPU 出网，4 条件缺一不可）、GDR、NVLS&#x2F;SHARP 在网归约，每个都有源码落点</li>
<li><strong>资源控制</strong>——channel 数×带宽档×缓冲配额；BUFFSIZE&#x3D;-2 是哨兵，实际 4MiB</li>
<li><strong>运维与排障</strong>——NCCL_DEBUG 决策日志→拓扑 dump→ib_write_bw→交换机计数器的证据链</li>
<li><strong>构建与验证</strong>——nccl-tests 的 busbw 怎么和 rail 物理带宽对账</li>
</ol>
<h2 id="行号是脚本读出来的，不是手抄的"><a href="#行号是脚本读出来的，不是手抄的" class="headerlink" title="行号是脚本读出来的，不是手抄的"></a>行号是脚本读出来的，不是手抄的</h2><p><code>tools/scan.py</code> 扫描 <code>~/git/nccl</code> 生成 <code>facts.json</code>（219 个 NCCL_PARAM + 21 个 DEFINE_NCCL_PARAM + 38 个 getenv 直读 + 332 个符号行号 + 8 个结构体字段表 + 67 个证据行 + 126 节官方 env 文档 + PATH&#x2F;LINK 宏 + 带宽常量与搜索档位数组）；<code>tools/build_data.py</code> 装配讲解时经 <code>refs.py</code> 逐条校验——行号对不上直接构建失败，本次构建校验 175 条引用。每条结论标三种可信度（源码明确&#x2F;注释原话&#x2F;推断），查不到的写「未在源码中确认」，硬件数字一律标官方出处、第三方测算单独标。42 条结论级说法在自检清单里可逐条去核。</p>
<h2 id="与已有文章的边界"><a href="#与已有文章的边界" class="headerlink" title="与已有文章的边界"></a>与已有文章的边界</h2><p>本站已有 <a href="/course/nvidia-stack/index.html">NVIDIA 全栈源码课</a>（一次 AllReduce 从 GPU 硬件到 NCCL 的 20 步，<strong>单机 8 卡视角</strong>：硬件&#x2F;驱动&#x2F;NCCL 三层怎么协作）。本课是<strong>数据中心组网视角</strong>：不讲驱动产权，讲「几百台机器怎么拼成一个集群」——硬件方案对比、三网分离、rail&#x2F;胖树拓扑、跨机选路源码。两课在 NCCL 图搜索处接壤，但一个往机内深挖（kernel&#x2F;proxy&#x2F;协议），一个往机房铺开（布线&#x2F;QoS&#x2F;排障）。</p>

