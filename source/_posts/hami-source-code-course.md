---
title: "HAMi 全景源码课 · 一个「半张卡」Pod 的 15 步接力"
date: 2026-12-08 11:55:00
updated: 2026-12-08 11:43:19
categories:
  - ["源码分析", "容器编排"]
tags:
  - "源码分析"
  - "Kubernetes"
  - "HAMi"
  - "GPU虚拟化"
  - "vGPU"
  - "CUDA"
comments: true
---

<p>一张 A100 80GB，怎么「分给」十个容器，每个只许用 8GB 显存、30% 算力？NVIDIA 官方 device-plugin 的答案是「不分，整卡给一个人」。HAMi 的答案是：<strong>三个 Go 进程负责记账，一个 C 动态库负责执法</strong>。</p>
<p>这份导读面向「会 C 和 Linux 命令行、用过 kubectl，但没接触过 GPU 虚拟化」的读者。不要求改源码，只要求读完脑子里有一张图：一个写着 <code>nvidia.com/gpumem: 8000</code> 的 Pod，从按下回车到容器里 CUDA 限额真正生效，中间经过了谁的手、状态存在哪、卡在哪一环该看哪里。</p>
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
<td><code>~/git/HAMi</code>（含 <code>libvgpu</code> 子模块 &#x3D; HAMi-core）</td>
</tr>
<tr>
<td>版本</td>
<td><code>v2.11.0</code></td>
</tr>
<tr>
<td>commit</td>
<td><code>57bccfc93</code>（2026-12-07）· HAMi-core <code>f0288c053</code></td>
</tr>
<tr>
<td>规模</td>
<td>Go 侧 167 个实现文件 &#x2F; 52,282 行（不含测试）；C 侧 49 文件 &#x2F; 19,437 行</td>
</tr>
<tr>
<td>厂商后端</td>
<td>15 家：nvidia &#x2F; ascend &#x2F; cambricon &#x2F; hygon &#x2F; metax &#x2F; mthreads &#x2F; iluvatar &#x2F; kunlun &#x2F; biren &#x2F; enflame &#x2F; vastai &#x2F; tecorigin &#x2F; amd &#x2F; awsneuron &#x2F; googletpu</td>
</tr>
</tbody></table>
<p><strong>在线课程</strong>：<a href="/course/hami/index.html">HAMi 全景源码课</a></p>
<h2 id="先建立心智模型：四个角色"><a href="#先建立心智模型：四个角色" class="headerlink" title="先建立心智模型：四个角色"></a>先建立心智模型：四个角色</h2><p>把一张 GPU 想成一间合租房：</p>
<ul>
<li><strong>hami-scheduler</strong>（中介）：Pod 里跑两个容器——官方 kube-scheduler + HAMi extender。官方调度器筛 CPU&#x2F;内存&#x2F;亲和性，HAMi 只回答「GPU 维度谁合适」。选中后<strong>立即把结果写进 pod annotation 占坑</strong>（extender 协议没有 Unreserve，坑必须在 Filter 就占住）。</li>
<li><strong>device-plugin</strong>（房东代理）：kubelet 的 Allocate gRPC <strong>不带 Pod 身份</strong>——这是全链路最反直觉的一点。plugin 靠读节点锁 annotation（<code>hami.io/mutex.lock</code>）反查「现在在为谁发货」，再照 pod annotation 逐容器弹单发货。</li>
<li><strong>libvgpu.so</strong>（限额 App）：经 <code>/etc/ld.so.preload</code> 只读挂载注入每个受限容器，劫持 dlsym 与全部 CUDA Driver API。<code>cuMemAlloc</code> 先查 mmap 共享账本（超限返回 OOM 错误码，不 kill 进程）；<code>cuLaunchKernel</code> 先过令牌桶。</li>
<li><strong>vGPUmonitor</strong>（物业）：算力限流默认<strong>不开</strong>——整卡只有你一个任务时限速纯亏。monitor 发现同卡有同&#x2F;高优先级的邻居，才把 enforcement 开关拨到 1。</li>
</ul>
<h2 id="三个我认为最容易被讲错的地方"><a href="#三个我认为最容易被讲错的地方" class="headerlink" title="三个我认为最容易被讲错的地方"></a>三个我认为最容易被讲错的地方</h2><ol>
<li><strong><code>gpucores: 100</code> 不是「限速到 100%」，而是不限速。</strong> <code>rate_limiter</code> 里 <code>cached_sm_limit &gt;= 100 || == 0</code> 直接 return（<code>libvgpu/src/multiprocess/multiprocess_utilization_watcher.c:53</code>）。100 的意义是账面独占，别人 Fit 不进来。</li>
<li><code>gpucores: 30</code> 也不是拿到 30% 的 SM。它是「kernel 提交速率被限到长期利用率 ≈ 30%」——一个以 NVML 实测利用率为反馈的闭环控制器（watcher 线程 120ms 一轮），瞬时仍可能用满全部 SM。要硬切分走 MIG 模式。</li>
<li><strong><code>nvidia.com/gpu: 2</code> 不是两张物理卡。</strong> 是两份 vGPU 份额，可能落在同一张卡上（每卡最多 <code>deviceSplitCount=10</code> 份）。反过来，只写 <code>gpumem: 8000</code> 不写数量，webhook 会自动补 <code>gpu: 1</code>；只写 <code>gpu: 1</code> 不要显存，webhook 自动补 <code>gpucores: 100</code>（独占语义）。</li>
</ol>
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
<td>四个角色；三条可信度怎么标</td>
</tr>
<tr>
<td>01</td>
<td>架构与进程模型</td>
<td>三个 Go 进程 + 一个 C 卧底；两组 HTTP 路由的安全边界</td>
</tr>
<tr>
<td>02</td>
<td><strong>主流程：15 步接力</strong></td>
<td>webhook 改写 → Filter 占坑 → Bind 上锁 → Allocate 发货 → CUDA 过闸，可单步&#x2F;自动&#x2F;快慢路径</td>
</tr>
<tr>
<td>03</td>
<td>存储层</td>
<td>没有数据库：注册表&#x2F;分配表&#x2F;节点锁三张 annotation「表」</td>
</tr>
<tr>
<td>04</td>
<td>协议栈</td>
<td>Admission HTTPS &#x2F; Extender HTTP &#x2F; Device Plugin gRPC，各管一段</td>
</tr>
<tr>
<td>05</td>
<td>执行引擎</td>
<td>libvgpu：ld.so.preload 注入、dlsym 劫持、共享账本、令牌桶</td>
</tr>
<tr>
<td>06</td>
<td>高性能路径</td>
<td>informer 零 RTT、节点并行打分、CAS 无锁、写去重</td>
</tr>
<tr>
<td>07</td>
<td>资源控制</td>
<td>显存双闸、算力反馈闭环、「独占不限速」的动态开关</td>
</tr>
<tr>
<td>08</td>
<td>CLI 与运维</td>
<td>Pending&#x2F;ContainerCreating 两条排查路线，看哪层查哪个对象</td>
</tr>
<tr>
<td>09</td>
<td>构建与测试</td>
<td>Go+C 双栈流水线；测试文件比实现还多的底气</td>
</tr>
</tbody></table>
<p>另有工具页：8 个结构体浏览器、35 个策展参数 + 28 个 flag 全量表 + 91 条 Helm values 默认值（可搜索&#x2F;筛选&#x2F;排序）、30 个 annotation 总表、26 条术语表、35 条自检清单。</p>
<h2 id="行号是脚本读出来的，不是手抄的"><a href="#行号是脚本读出来的，不是手抄的" class="headerlink" title="行号是脚本读出来的，不是手抄的"></a>行号是脚本读出来的，不是手抄的</h2><p><code>tools/scan.py</code> 扫源码生成 <code>facts.json</code>（126 个符号行号、flag 注册、values 默认值、annotation 常量、结构体字段、C 侧 getenv&#x2F;宏）；<code>tools/refs.py</code> 在装配时逐条校验——每个 <code>line_ref()</code> 都去读真实文件确认那一行包含预期文本，对不上直接构建失败。每条结论标注「源码明确 &#x2F; 注释原话 &#x2F; 推断 &#x2F; 未确认」，未确认的（如 <code>CUDA_OVERSUBSCRIBE</code> 在 HAMi-core 当前 commit 的消费点）明确写出来，不编。</p>
<h2 id="安全视角的两个彩蛋"><a href="#安全视角的两个彩蛋" class="headerlink" title="安全视角的两个彩蛋"></a>安全视角的两个彩蛋</h2><ul>
<li><code>/filter</code> <code>/bind</code> <strong>不做调用方认证</strong>（源码注释原话：<em>the pod in the request body is input, not evidence</em>），所以默认只绑 127.0.0.1，且 Filter&#x2F;Bind 都拿 informer 活对象核对 Pod UID——把 extender 当不可信输入处理。</li>
<li>用户自己往 Pod 上贴 <code>hami.io/vgpu-devices-to-allocate</code> 想「钦点」GPU？创建时 webhook 直接 Denied；UPDATE 改这些 key 要过 SubjectAccessReview（须有 node patch 权限）。合法通道是 <code>nvidia.com/use-gpuuuid</code>。</li>
</ul>
<p>读完这份，再去看 <a href="/course/kubernetes-internals/index.html">Kubernetes 内部机制</a> 的 17 步接力，你会发现 HAMi 就是在那条主干上长出来的一根精密侧枝。</p>

