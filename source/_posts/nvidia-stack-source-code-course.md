---
title: "NVIDIA 全栈源码课 · 一次 AllReduce 从 GPU 硬件到 NCCL 的 20 步接力"
date: 2026-12-08 13:10:00
updated: 2026-12-08 12:49:39
categories:
  - ["源码分析", "AI 基础设施"]
tags:
  - "源码分析"
  - "NVIDIA"
  - "NCCL"
  - "CUDA驱动"
  - "NVLink"
  - "GPUDirect"
  - "RDMA"
comments: true
---

<p>8 张 H100 各拿着一份梯度，怎么让每张卡都拿到 8 份之和，而且快到不拖训练的后腿？答案横跨三层：<strong>硬件层</strong>（HBM&#x2F;NVLink&#x2F;NVSwitch&#x2F;PCIe&#x2F;IB 网卡）负责「路有多宽」，<strong>驱动层</strong>（RM&#x2F;GSP&#x2F;UVM&#x2F;peermem&#x2F;gdrcopy）负责「谁有权摸显存」，<strong>NCCL 层</strong>（bootstrap&#x2F;拓扑搜索&#x2F;Ring&#x2F;Tree&#x2F;NVLS&#x2F;LL 协议&#x2F;proxy）负责「8 个人怎么协作」。</p>
<p>这份导读面向「会 C 和 Linux 命令行，但没接触过 GPU 互联与集合通信」的读者。不要求改源码，只要求读完脑子里有一张图：一行 <code>ncclAllReduce(...)</code>，从 CPU 下发到 GPU kernel 搬数据、再到网卡出机房，中间经过了谁的手、状态存在哪、卡在哪一环该看哪里。三层各占约三分之一，应用层（PyTorch 怎么调）不讲。</p>
<span id="more"></span>

<h2 id="基线"><a href="#基线" class="headerlink" title="基线"></a>基线</h2><table>
<thead>
<tr>
<th>项目</th>
<th>数值</th>
</tr>
</thead>
<tbody><tr>
<td>NCCL</td>
<td><code>~/git/nccl</code> · <code>2.32.7</code> · commit <code>351f33f</code>（2026-11-23）· 544 文件 &#x2F; 173,573 行</td>
</tr>
<tr>
<td>驱动</td>
<td><code>~/git/open-gpu-kernel-modules</code> · <code>620.85.02</code> · commit <code>f691356</code>（2026-12-01）· RM 1,589,625 行 &#x2F; UVM 155,618 行 &#x2F; kernel-open 53,079 行</td>
</tr>
<tr>
<td>gdrcopy</td>
<td><code>~/git/gdrcopy</code> · commit <code>0d85ee3</code>（2026-11-17）</td>
</tr>
<tr>
<td>硬件规格</td>
<td>H100&#x2F;H200&#x2F;B200&#x2F;NVLink4&#x2F;NVSwitch&#x2F;PCIe&#x2F;IB 官方 datasheet，逐条标注出处</td>
</tr>
</tbody></table>
<p><strong>在线课程</strong>：<a href="/course/nvidia-stack/index.html">NVIDIA 全栈源码课</a>（交互式：三层可点击架构图、20 步动画、15 个结构体浏览器、52 个策展参数 + 331 个全量参数、42 条自检清单）</p>
<h2 id="先建立心智模型：三层政府"><a href="#先建立心智模型：三层政府" class="headerlink" title="先建立心智模型：三层政府"></a>先建立心智模型：三层政府</h2><p>把一台 8 卡服务器想成一座城市：</p>
<ul>
<li><strong>硬件是道路系统</strong>：HBM 是每栋楼里的仓库（H100 约 3.35TB&#x2F;s），NVLink+NVSwitch 是楼间高速电梯（每 GPU 900GB&#x2F;s 双向），PCIe 是通往 CPU 城区的公路（Gen5 x16 约 64GB&#x2F;s 单向），IB 网卡是跨城货运站（NDR 400Gb&#x2F;s）。<strong>带宽差一个数量级，路径选错性能就差一个数量级。</strong></li>
<li><strong>驱动是产权局</strong>：<code>nvidia.ko</code> 里的 RM 管「谁能用哪块显存」——而且新版本里 RM 的大部分逻辑跑在 GPU 上的 GSP 固件里，CPU 侧只是发 RPC 的代理人；<code>nvidia-uvm.ko</code> 管缺页搬运（2MB 一个 block）；<code>nvidia-peermem</code> 和 <code>gdrdrv</code> 给网卡&#x2F;CPU 发「直接摸显存」的通行证。</li>
<li><strong>NCCL 是协作协议</strong>：纯用户态库，没有守护进程。先靠 TCP「婚介所」（bootstrap root）让 8 个进程互相认识，再探测拓扑 XML、回溯搜索环&#x2F;树，最后把通信编译成 GPU kernel（SM 上的收发归约流水线）+ proxy 线程（CPU 上的网卡代理）的组合。<strong>它不在内核里，也不改驱动。</strong></li>
</ul>
<h2 id="三个我认为最容易被讲错的地方"><a href="#三个我认为最容易被讲错的地方" class="headerlink" title="三个我认为最容易被讲错的地方"></a>三个我认为最容易被讲错的地方</h2><ol>
<li><strong>「NCCL 走内核」——错。</strong> NCCL 的数据面是 GPU kernel 直接读写显存 + 用户态 verbs 直接 post 给网卡；内核驱动只在初始化（分配&#x2F;注册&#x2F;映射）时出场。一次 AllReduce 的稳态路径上不发生 ioctl。</li>
<li><strong>「开源 NVIDIA 驱动 &#x3D; 全部开源」——错。</strong> 开源的是内核模块；libcuda 用户态与 GSP 固件仍是二进制，README 明确要求配套同版本闭源组件。</li>
<li><strong>「LL 协议低延迟是因为包小」——不准确。</strong> LL 的本质是把 8B flag 和 8B 数据打包成 16B 行，用 flag 内联替代显式同步原语，省掉的是 fence&#x2F;flush 的往返，不是包头。</li>
</ol>
<h2 id="课程的九个模块"><a href="#课程的九个模块" class="headerlink" title="课程的九个模块"></a>课程的九个模块</h2><ol>
<li><strong>三层政府：全景架构</strong>——三层边界、进程线程模型一次画清</li>
<li><strong>主流程：20 步接力</strong>——前 13 步铺路（引导&#x2F;拓扑&#x2F;建链），后 7 步跑车（下发&#x2F;执行），可单步动画</li>
<li><strong>状态与配置层</strong>——没有数据库：RM 对象树、&#x2F;sys、模块参数、进程内存与共享内存</li>
<li><strong>协议栈</strong>——ioctl（含 GSP RPC）、TCP bootstrap、IB verbs 三张网各司其职</li>
<li><strong>执行引擎</strong>——device&#x2F; 目录的 CUDA 模板：Primitives 原语、Ring&#x2F;Tree 编排、connFifo 8 槽流水</li>
<li><strong>高性能路径四把刀</strong>——LL&#x2F;LL128（flag 内联）、NVLS（NVSwitch 在网归约）、PXN（借邻居 GPU 出网）、GDR（网卡直读显存）</li>
<li><strong>资源控制</strong>——channel&#x2F;线程&#x2F;缓冲&#x2F;协议配额全由 tuning 按消息大小和拓扑算出</li>
<li><strong>运维与排障</strong>——NCCL_DEBUG 决策日志、拓扑&#x2F;图 XML dump、RAS、&#x2F;proc&#x2F;driver&#x2F;nvidia</li>
<li><strong>构建与测试</strong>——NCCL 的 kernel 代码生成、驱动对着内核头编、gdrcopy 两截式构建</li>
</ol>
<h2 id="行号是脚本读出来的，不是手抄的"><a href="#行号是脚本读出来的，不是手抄的" class="headerlink" title="行号是脚本读出来的，不是手抄的"></a>行号是脚本读出来的，不是手抄的</h2><p><code>tools/scan.py</code> 扫描三个仓库生成 <code>facts.json</code>（符号行号、NCCL_PARAM 219 个 + DEFINE_NCCL_PARAM 21 个、getenv 直读 38 个、NVreg 52 个、UVM 参数 39 个、15 个结构体字段表）；<code>tools/build_data.py</code> 装配讲解时经 <code>refs.py</code> 逐条校验——行号对不上直接构建失败。全文 259 条引用全部过了这道闸。每条结论标三种可信度（源码明确&#x2F;注释原话&#x2F;推断），查不到的写「未在源码中确认」，硬件数字一律标官方出处。42 条结论级说法在自检清单里可逐条去核。</p>
<h2 id="与已有文章的边界"><a href="#与已有文章的边界" class="headerlink" title="与已有文章的边界"></a>与已有文章的边界</h2><p>本站已有 <a href="/course/hami/index.html">HAMi 全景源码课</a>（K8s GPU 虚拟化，「一张卡分给十个人」）与 NVIDIA device-plugin 源码课（容器编排视角）。本课是<strong>数据中心多卡互联视角</strong>：不讲容器、不讲虚拟化，讲「8 张卡怎么变成 1 张卡」，从硬件带宽到驱动产权再到 NCCL 协作协议，三层贯通。</p>

