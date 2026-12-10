#!/usr/bin/env python3
"""HAMi 课程数据装配：人工讲解 + 脚本事实 → assets/data.js
所有 loc 字段经过 refs.ref()/line_ref() 校验，行号对不上构建失败。"""
import json
import os
from refs import FACTS, ref, sym, line_ref, values_at

OUT = os.path.join(os.path.dirname(__file__), "..", "assets", "data.js")

M = FACTS["meta"]

# ---------- 小工具 ----------
def R(s):
    return ref(s)

def badge(loc):
    return loc  # 前端负责渲染徽标


def module(id, tag, title, lead, analogy, definition, purpose, files, params, flow, why, pitfalls):
    return dict(id=id, tag=tag, title=title, lead=lead, analogy=analogy,
                **{"def": definition}, purpose=purpose, files=files,
                params=params, flow=flow, why=why, pitfalls=pitfalls)


def f(loc, what):
    return dict(loc=loc, what=what)


def p(name, default, note, loc):
    return dict(name=name, default=default, note=note, loc=loc)


def pit(wrong, right, loc=None):
    return dict(wrong=wrong, right=right, loc=loc)


def P(x):
    return dict(t="p", x=x)


def H(x):
    return dict(t="h", x=x)


def UL(x):
    return dict(t="ul", x=x)


def note(kind, x):
    return dict(t="note", kind=kind, x=x)


# ============================================================
# 模块 1 · 整体架构与进程/线程模型
# ============================================================
m1 = module(
    "m1", "ARCHITECTURE", "整体架构：三个进程加一个「卧底」",
    "HAMi 不是一个进程，而是三个 Go 进程加一个 C 动态库。Go 侧管「谁用哪张卡、用多少」，C 侧管「说好的量不许超」。先分清这四个角色，后面所有细节都有挂靠点。",
    "把一张 GPU 想成一间合租房。hami-scheduler 是<b>中介</b>：决定哪个租客住哪间、押金多少；device-plugin 是<b>房东代理</b>：交钥匙时在门上贴条「你只能用 8GB 显存」；libvgpu.so 是装在租客手机里的<b>限额 App</b>：每次花钱（调 CUDA）先查余额；vGPUmonitor 是<b>查房的物业</b>：看谁在偷偷开派对（独占 GPU 时不限流，有人来合租才启动限流）。",
    "HAMi（Heterogeneous AI Computing Virtualization Middleware，异构 AI 算力虚拟化中间件）以 Kubernetes scheduler extender + mutating webhook + device plugin 三件套扩展 K8s，把「整卡分配」改造成「按显存 MiB / 算力百分比分配」，并用 LD_PRELOAD 注入的 CUDA 拦截库在容器内做硬限制。",
    [
        P("四个角色的可执行文件都在 <code>cmd/</code> 下：<code>cmd/scheduler</code>（hami-scheduler）、<code>cmd/device-plugin</code>（hami-device-plugin）、<code>cmd/vGPUmonitor</code>、<code>cmd/remoteGPUmonitor</code>。C 库在 <code>libvgpu/</code>（独立仓库 HAMi-core 的 git 子模块）。"),
        note("src", "hami-scheduler Pod 里其实跑两个容器：kube-scheduler 官方镜像 + HAMi extender。证据是 <code>--extender-bind</code> 的 flag 说明原文：<i>\"called by the kube-scheduler container in this pod\"</i>（cmd/scheduler/main.go:78）。两者共享网络命名空间，extender 端口默认只绑 127.0.0.1。"),
        P("hami-scheduler 进程内部再分两组 HTTP 服务：<b>extender 组</b>（/filter、/bind、/preempt，只给同 Pod 的 kube-scheduler 调）和<b>集群组</b>（/webhook 给 apiserver 调、/refit 给 device-plugin 调、/healthz /readyz 给 kubelet 探活）。另有 metrics(:9395) 与可选 pprof(:6060) 独立监听。"),
        P("线程/协程模型：Go 侧靠 informer 事件回调 + 两个常驻 goroutine（<code>RegisterFromNodeAnnotations</code> 15 秒对账、<code>WatchAllocateTimeouts</code> 15 秒查超时）；HTTP 每请求一个 goroutine；打分阶段<b>每个候选节点一个 goroutine</b> 并行算分。C 侧 libvgpu 每个受限容器起一个 <code>utilization_watcher</code> pthread。"),
        note("src", "多副本 HA：--leader-elect 开启后只有 leader 做注册与记账，follower 的 overviewstatus 清空、synced 置 false（scheduler.go onStoppedLeading）。"),
    ],
    [
        f(R("scheduler_main_start"), "scheduler 进程装配：起 informer、两个循环、四个 HTTP 监听"),
        f(R("extenderRouter"), "/filter /bind /preempt 路由（回环）"),
        f(R("clusterRouter"), "/webhook /refit /healthz /readyz 路由（集群可达）"),
        f(R("NewScheduler"), "Scheduler 结构体装配：nodeManager/podManager/quotaManager/leaderManager"),
        f(R("SchedulerStart"), "informer 注册 pod/node/resourcequota 事件回调"),
        f(R("RegisterFromNodeAnnotations"), "15s ticker + nodeNotify 触发的注册对账循环"),
        f(R("init_utilization_watcher"), "C 侧：有限额才创建 watcher 线程"),
        f(R("MakefileBuild"), "make build 产出全部 cmd 二进制"),
    ],
    [
        p("--http_bind", '"127.0.0.1:8080"', "集群组监听地址；生产 chart 会改成可达地址", line_ref("cmd/scheduler/main.go", 77, "http_bind")),
        p("--extender-bind", '"127.0.0.1:9444"', "extender 组监听地址，默认回环，改地址=扩大攻击面", line_ref("cmd/scheduler/main.go", 78, "extender-bind")),
        p("--metrics-bind-address", '":9395"', "scheduler Prometheus 指标端口", line_ref("cmd/scheduler/main.go", 86, "metrics-bind-address")),
        p("--leader-elect", "false", "多副本部署时开启，否则每个副本都自认 leader", line_ref("cmd/scheduler/main.go", 103, "leader-elect")),
        p("--profiling", "false", "pprof 开关，默认地址 127.0.0.1:6060", line_ref("cmd/scheduler/main.go", 95, "profiling")),
    ],
    [
        "进程启动：<code>main → rootCmd.Execute → start(ctx)</code>，先校验 options，再初始化 kube client（QPS/Burst/Timeout）",
        "<code>config.InitDevices()</code> 读 /config/config.json，把启用的厂商后端注册进全局 <code>device.DevicesMap</code>",
        "<code>scheduler.NewScheduler()</code> → <code>sher.Start()</code> 起 informer，等缓存同步",
        "两个 goroutine 常驻：<code>RegisterFromNodeAnnotations</code>（从 node annotation 重建 GPU 库存）、<code>WatchAllocateTimeouts</code>",
        "同步抢占四个 TCP 端口（extender/cluster/metrics/pprof），任何一个失败立刻退出——注释原话：<i>\"a port already in use fails startup instead of surfacing from inside a goroutine once the scheduler looks healthy\"</i>",
        "收到 SIGTERM 或任一 server 报错 → sher.Stop → 5 秒优雅关闭",
    ],
    [
        P("<b>为什么不改 kube-scheduler 源码？</b>extender 是 K8s 官方扩展点，HAMi 只需实现 HTTP 回调，官方调度器负责节点预筛（亲和性/污点/资源），HAMi 只回答「GPU 维度谁合适」。升级 K8s 不用重新编译 HAMi。"),
        P("<b>为什么库存放 node annotation 而不是 CRD？</b>device-plugin 与 scheduler 之间不建私有信道，全部状态经 apiserver 持久化（node/pod annotation），任何组件重启都能从 annotation 重建视图——这是「无共享内存的分布式对账」设计。"),
        note("infer", "推断：两组路由拆开监听是安全边界设计——/filter /bind 不做调用方认证（源码注释明说 authenticate no caller），所以默认只绑回环，集群里其他 Pod 摸不到。"),
    ],
    [
        pit("HAMi 是替换 kube-scheduler 的另一个调度器", "hami-scheduler Pod = 官方 kube-scheduler 容器 + HAMi extender 容器。真正选节点的是两者的接力：官方筛 CPU/内存/亲和性，HAMi 筛 GPU。", R("extenderRouter")),
        pit("device-plugin 直接把 GPU 分给容器", "device-plugin 只是执行者：分哪张卡、给多少，全由 scheduler 写在 pod annotation 里，plugin 照单发货并校验不超量。", R("Allocate")),
        pit("libvgpu 是个内核模块", "它是纯用户态 LD_PRELOAD 动态库，通过 /etc/ld.so.preload 挂载进容器，不涉及内核。", R("mountPreload")),
    ],
)

# ============================================================
# 模块 2 · 主流程（重点，双倍篇幅）
# ============================================================
m2 = module(
    "m2", "MAIN FLOW", "主流程：一个「半张卡」Pod 的 15 步接力",
    "你写下 nvidia.com/gpu: 1 + nvidia.com/gpumem: 8000，按下回车。这个 Pod 要经过 webhook 改写、extender 选卡、annotation 记账、节点锁、kubelet 发货、CUDA 限额生效共 15 步才能跑起来。下面每一步都能单步回放。",
    "像网购一台「定制配置」的电脑：下单时客服（webhook）先把你的订单规范化——你说「要 8G 显存」但没写数量，客服帮你补上「1 台」；仓库调度系统（extender Filter）看哪个仓库有货，选中后<b>先把货锁进你的购物车</b>（写 annotation 预留）；付款环节（Bind）给仓库上锁防止别人同时提货；快递员（kubelet+device-plugin）按订单发货，并在箱子里塞一张「使用说明」（环境变量+libvgpu）；你开机后，预装的管控软件（libvgpu）保证你只能用 8G。",
    "主流程 = MutatingWebhook（准入改写）→ kube-scheduler 预筛 → HAMi extender /filter（选节点+选卡+预留）→ /bind（节点锁+Binding API）→ kubelet 调 device-plugin Allocate（照 annotation 发货+注入限额）→ 容器内 libvgpu 按环境变量硬限。全程状态只存 pod/node annotation，无数据库。",
    [
        P("<b>阶段一 · 准入</b>：apiserver 把 CREATE Pod 请求发给 /webhook。HAMi 逐容器调各厂商 <code>MutateAdmission</code>：只写了 gpumem 没写 gpu 数量的补 <code>defaultGPUNum=1</code>；只要 GPU 不要显存的自动补 <code>gpucores: 100</code>（独占语义）；把 <code>schedulerName</code> 改成 hami-scheduler；校验 ResourceQuota；拒绝特权容器。"),
        note("src", "安全闸门：创建时带任何 scheduler-owned annotation（如 hami.io/vgpu-devices-to-allocate）直接 Denied——防止用户自己「钦点」GPU 绕过记账。UPDATE 改这些 key 要通过 SubjectAccessReview 验明正身（须有 node patch 权限）。"),
        P("<b>阶段二 · 过滤打分</b>：kube-scheduler 先跑自己的插件筛出候选节点，再 POST /filter 给 HAMi。HAMi 解析请求 → 从缓存重建各节点 GPU 占用 → 每节点一个 goroutine 并行 <code>scoreNode</code>（init 容器按峰值、sidecar 按并发算占用）→ 按策略排序取<b>一个</b>节点 → 把选中 UUID+显存+算力写进 pod annotation 完成预留。"),
        note("src", "Filter 只返回一个节点（NodeNames 长度为 1），kube-scheduler 的其他打分插件对 HAMi Pod 实际失效——flag 说明原文承认这一点：<i>\"HAMi still returns a single node from Filter, so other kube-scheduler score plugins remain ignored\"</i>。"),
        P("<b>阶段三 · 绑定</b>：kube-scheduler POST /bind。HAMi 验明 Pod UID/未分配/节点一致 → 给节点上锁（node annotation <code>hami.io/mutex.lock</code>，带 resourceVersion 乐观并发）→ patch <code>bind-phase=allocating</code> → 调 Binding API 把 Pod 绑到节点。失败路径统一走 fail()：放锁+计数+事件。"),
        P("<b>阶段四 · 发货</b>：kubelet 看到新 Pod，向 device-plugin 要设备。注意 kubelet 的 Allocate 请求里<b>没有 Pod 身份</b>——plugin 读节点锁 annotation 反查「现在在为谁发货」（GetPendingPod），再逐容器从 pod annotation 弹出（pop）预定的卡，注入 CUDA_DEVICE_MEMORY_LIMIT_*、CUDA_DEVICE_SM_LIMIT 环境变量，挂载 libvgpu.so 与 /etc/ld.so.preload，最后把 bind-phase 改成 success 并放锁。"),
        P("<b>阶段五 · 生效</b>：容器进程启动，ld.so 按 preload 先加载 libvgpu.so。它劫持 dlsym 与全部 CUDA API：cuMemAlloc 先查共享内存里的余额（超限返回 CUDA_ERROR_OUT_OF_MEMORY），cuLaunchKernel 先过令牌桶（算力限额）。"),
    ],
    [
        f(R("webhookHandle"), "webhook 入口：解码 → 注解防护 → 逐容器 Mutate → 配额 → patch 响应"),
        f(R("MutateAdmission"), "NVIDIA 准入改写：补数量/补独占核/注环境变量/设 runtimeClass"),
        f(R("defaultExclusiveCoreIfNeeded"), "只要卡不要显存 → 自动补 gpucores:100"),
        f(R("PredicateRoute"), "/filter HTTP 层：限 1MB body、等缓存同步"),
        f(R("Filter"), "调度核心：解析请求 → 建占用视图 → calcScore → 写预留 annotation"),
        f(R("authoritativePod"), "以 informer/apiserver 的活对象为准，拒绝伪造 Pod spec"),
        f(R("calcScoreWithOptions"), "每节点一 goroutine 并行打分 + 拓扑过滤 + 污点罚分"),
        f(R("scoreNode"), "单节点：init 峰值/sidecar 并发占用 → 应用容器 Fit → OverrideScore"),
        f(R("fitInDevices"), "逐设备类型调厂商 Fit，成功即 AddResourceUsage 记账"),
        f(R("Bind"), "绑定：verifyBindTarget → 节点锁 → patch allocating → Binding API"),
        f(R("setNodeLockLocked"), "节点锁 = node annotation + resourceVersion 乐观并发"),
        f(R("GetPendingPod"), "kubelet 不报 Pod 身份，从节点锁反查待分配 Pod"),
        f(R("Allocate"), "device-plugin 发货主函数：弹 annotation → 注入 env/mount → 置 success"),
        f(R("popNextContainerDevices"), "按容器序弹出预定设备并从 annotation 擦除"),
        f(R("PodAllocationTrySuccess"), "所有厂商都发完货才置 success + 放锁"),
    ],
    [
        p("nvidia.com/gpu", "无默认（用户必填或由 webhook 补 1）", "vGPU 数量。注意它数的是「份额」不是物理卡", line_ref("charts/hami/values.yaml", 793, "nvidia.com/gpu")),
        p("nvidia.com/gpumem", "0（=整卡显存）", "每张卡要的显存 MiB，×memoryFactor", line_ref("charts/hami/values.yaml", 795, "nvidia.com/gpumem")),
        p("nvidia.com/gpucores", "0（=不限算力）", "每张卡算力百分比 0-100；100=独占", line_ref("charts/hami/values.yaml", 801, "nvidia.com/gpucores")),
        p("hami.io/vgpu-node", "由 Filter 写入", "预留节点名，device-plugin 校验它", R("PatchAnnotations")),
        p("hami.io/bind-phase", "allocating→success/failed", "发货状态机，watchdog 按它统计超时", line_ref("pkg/util/types.go", 23, "bind-phase")),
        p("hami.io/mutex.lock", "由 Bind 写入", "节点锁，值含时间戳+ns+pod 名", R("NodeLockKey")),
    ],
    [
        "输入：Pod YAML（limits: nvidia.com/gpu:1, nvidia.com/gpumem:8000, nvidia.com/gpucores:30）",
        "apiserver → POST /webhook → MutateAdmission 补齐/校验 → schedulerName=hami-scheduler → JSONPatch 返回",
        "Pod 入 etcd → hami-scheduler Pod 里的 kube-scheduler 拾起 → 自身插件预筛 → POST /filter（ExtenderArgs：Pod+候选 NodeNames）",
        "Filter：Resourcereqs 解析 → authoritativePod 验身 → allocLock 串行 → nodesUsageFrom 重建占用（含已预留）→ calcScore 并行打分 → sort 取最高分节点",
        "选中 → PatchAnnotations 写 hami.io/vgpu-node / vgpu-time / vgpu-devices-to-allocate / vgpu-devices-allocated → 内存记账 podManager+quotaManager → 返回 {NodeNames:[选中节点]}",
        "kube-scheduler POST /bind → verifyBindTarget → acquireNodeLocks（写 hami.io/mutex.lock）→ patch bind-phase=allocating + bind-time → Pods().Bind()",
        "kubelet watch 到 Pod 绑定本节点 → gRPC Allocate → plugin 读节点锁 GetPendingPod → decodePodSingleDevice → 逐容器 popNextContainerDevices",
        "validateContainerAllocation 防超发（#3041）→ 注入 CUDA_DEVICE_MEMORY_LIMIT_0=8000m、CUDA_DEVICE_SM_LIMIT=30 → 挂 libvgpu.so + ld.so.preload + usage.cache → patchErasedAnnotation 回写 → bind-phase=success + 放锁",
        "输出：容器 running。进程内 libvgpu 读 env 初始化共享内存限额；cuMemAlloc/cuLaunchKernel 全部走拦截路径",
    ],
    [
        P("<b>为什么用 annotation 当「数据库」？</b>K8s 的 etcd 本身就是强一致存储，annotation 免费获得持久化、watch、RBAC、乐观并发。HAMi 崩溃重启后从 annotation 全量重建（onAddPod → DecodePodDevices），不需要自己的 WAL。"),
        P("<b>为什么 Filter 阶段就写预留？</b>extender 协议没有 Unreserve 回调。若不预留，两个并发 Pod 会看到同一份空闲显存双双通过。HAMi 用 allocLock 串行化 + 立即 patch annotation，把「占坑」提前到 Filter；调度失败再由 onUpdatePod 检测释放（#3484）。"),
        P("<b>为什么 Bind 要节点锁？</b>kubelet 的 Allocate gRPC 不带 Pod 身份，plugin 只能靠「这个节点当前锁定给谁」来对号入座。锁必须一节点一把、串行发放，否则发货会张冠李戴。锁值里带 resourceVersion 做 CAS，5 分钟超时防死锁。"),
        note("comment", "注释原话（scheduler.go authoritativePod）：<i>\"/filter and /bind authenticate no caller, so the pod in the request body is input, not evidence\"</i>——请求体里的 Pod 是输入不是证据，必须用活对象核对 UID。这是把 extender 当不可信输入处理的纵深防御。"),
    ],
    [
        pit("gpu: 2 就是两张物理卡", "是 2 份 vGPU 份额，可能落在同一张物理卡上（每卡最多 deviceSplitCount=10 份）。要独占写 gpucores:100 或用 nvidia.com/vgpu-mode 等约束。", line_ref("charts/hami/values.yaml", 810, "deviceSplitCount: 10")),
        pit("只写 gpumem: 8000 不写 gpu 数量会报错", "webhook 会自动补 nvidia.com/gpu=DefaultGPUNum(1)。反过来只写 gpu:1 不写显存=整卡显存+自动补 gpucores:100 独占。", R("mutateContainerResource")),
        pit("Filter 返回的节点列表会再被 kube-scheduler 打分", "HAMi 只返回一个节点，kube-scheduler 的 Score 插件没有选择余地。nodeAffinity/taint 想参与排序要开 HAMi 自己的两个 weight flag。", line_ref("cmd/scheduler/main.go", 84, "node-affinity-score-weight")),
        pit("Pod 删了显存立刻释放", "记账以 informer 事件为准：Terminating 但未删净的 Pod 仍占额度（源码注释：a terminating pod still holds its devices）。", line_ref("pkg/scheduler/scheduler.go", 345, "terminating pod still holds")),
        pit("自己往 Pod 上贴 hami.io/vgpu-devices-to-allocate 可以指定卡", "创建时被 webhook 直接 Denied；更新时要求 node patch 权限（SubjectAccessReview）。指定卡请用 nvidia.com/use-gpuuuid。", R("schedulerOwnedAnnotation")),
    ],
)

# ---------- 15 步动画 ----------
def step(n, phase, actor, title, io, why, loc, fast=False, fastNote=None):
    d = dict(n=n, phase=phase, actor=actor, title=title, io=io, why=why, loc=loc, fast=fast)
    if fastNote:
        d["fastNote"] = fastNote
    return d


STEPS = [
    step(1, "准入", "kubectl → apiserver", "提交 Pod",
         "输入：YAML（gpu:1 / gpumem:8000 / gpucores:30）→ 处理：认证鉴权、schema 校验 → 输出：进入 admission 链",
         "此时 Pod 还没进 etcd，任何 webhook 都可以改写或拒绝它。",
         R("webhookHandle"), fast=True),
    step(2, "准入", "apiserver → HAMi /webhook", "MutatingWebhook 改写",
         "输入：AdmissionReview(Pod) → 处理：scheduler-owned annotation 防护、MutateAdmission 补默认、配额校验、schedulerName 改写 → 输出：JSONPatch",
         "只写 gpumem 会被补上 gpu:1；带伪造分配 annotation 直接 Denied。特权容器 + 受限设备 = 拒绝。",
         R("MutateAdmission"), fast=True,
         fastNote="快速路径：无 GPU 资源的 Pod 在这里直接放行，后面 13 步全不走。"),
    step(3, "预筛", "kube-scheduler", "官方插件先筛一轮",
         "输入：全部节点 → 处理：NodeResourcesFit / 亲和性 / 污点等官方插件 → 输出：候选 NodeNames",
         "HAMi 不重复造轮子：CPU/内存/节点亲和性由官方调度器负责，GPU 维度才轮到 extender。",
         R("PredicateRoute"), fast=True),
    step(4, "过滤打分", "kube-scheduler → HAMi /filter", "Extender 收到 ExtenderArgs",
         "输入：POST /filter {Pod, NodeNames} → 处理：限 1MB body、WaitForCacheSync → 输出：进入 Filter()",
         "缓存没同步完就拒绝服务，防止拿旧库存做决策。body 上限防深嵌套 JSON 攻击。",
         R("maxRequestSize")),
    step(5, "过滤打分", "HAMi Filter", "验明正身 + 解析请求",
         "输入：请求体里的 Pod → 处理：authoritativePod 以 informer 活对象核对 UID；Resourcereqs 逐容器解析 → 输出：PodDeviceRequests",
         "请求体是输入不是证据：UID 不符/已绑定节点直接拒。非法请求（cores>100）fail-closed。",
         R("authoritativePod")),
    step(6, "过滤打分", "HAMi Filter", "重建全集群 GPU 占用视图",
         "输入：候选节点 + podManager 缓存 → 处理：allocLock 串行；nodesUsageFrom 把每个已分配 Pod 的显存/算力加回节点 → 输出：map[node]*NodeUsage",
         "占用是「重建」不是「递减」——核掩码/MIG 布局没法做减法。预留（nominated）也计入已占。",
         R("Filter")),
    step(7, "过滤打分", "HAMi calcScore", "每节点一个 goroutine 并行打分",
         "输入：NodeUsage 快照 → 处理：scoreNode：init 容器取峰值、sidecar 计并发、应用容器逐个 Fit → 输出：NodeScoreList",
         "init 容器串行执行所以取 max，sidecar 与应用共存所以累加——峰值语义直接影响能不能塞进节点。",
         R("calcScoreWithOptions"),
         fastNote="并行度=候选节点数，节点间无共享写，锁只护结果合并。"),
    step(8, "过滤打分", "厂商 Fit + 打分", "选卡：Fit 过滤 + ComputeScore 排序",
         "输入：单节点设备列表 + 请求 → 处理：按 use/core/mem 三维占比打分（×Weight=10），binpack 取分高、spread 取分低 → 输出：选中 UUID 列表",
         "打分公式把「请求也放进去」算占比：请求越能填满这张卡，binpack 分越高。",
         R("ComputeScore")),
    step(9, "过滤打分", "HAMi Filter", "写预留 annotation（占坑）",
         "输入：最高分节点+设备 → 处理：PatchAnnotations 写 hami.io/vgpu-node、vgpu-devices-to-allocate 等；podManager/quotaManager 记账 → 输出：{NodeNames:[一个节点]}",
         "extender 没有 Unreserve，坑必须在 Filter 就占住；patch 失败会回滚内存记账。",
         R("PatchAnnotations"), fast=True),
    step(10, "绑定", "kube-scheduler → HAMi /bind", "验证绑定目标",
         "输入：ExtenderBindingArgs{PodName,PodUID,Node} → 处理：verifyBindTarget：UID 匹配、未分配、与预留节点一致 → 输出：放行或拒绝",
         "把 Pod 绑到别的节点会造成「预留在 A、消费在 B」的裂脑，这里硬性拒绝。",
         R("verifyBindTarget")),
    step(11, "绑定", "HAMi Bind", "上节点锁 + 置 allocating",
         "输入：目标节点 → 处理：setNodeLockLocked 以 resourceVersion 乐观并发写 hami.io/mutex.lock；patch bind-phase=allocating、bind-time → 输出：锁定的节点",
         "锁是 device-plugin 识别「为谁发货」的唯一凭据。PodGroup 成员抢锁失败可重试 28s。",
         R("setNodeLockLocked"), fast=True),
    step(12, "绑定", "HAMi Bind → apiserver", "Binding API 落锤",
         "输入：Binding{Pod→Node} → 处理：Pods().Bind() 写 pod.spec.nodeName → 输出：Pod 正式归属节点；失败走 fail() 放锁",
         "Bind 之后 kube-scheduler 的工作结束，接力棒交给目标节点的 kubelet。",
         R("Bind"), fast=True),
    step(13, "发货", "kubelet → device-plugin", "Allocate：反查身份 + 弹单发货",
         "输入：gRPC AllocateRequest（只有设备 ID，无 Pod 身份）→ 处理：GetPendingPod 读节点锁找到 Pod；popNextContainerDevices 逐容器弹出预定卡；validateContainerAllocation 防超发 → 输出：ContainerAllocateResponse",
         "kubelet 协议不带 Pod 身份是历史设计，HAMi 用节点锁补上这个缺口——这就是锁必须串行的根因。",
         R("Allocate"), fast=True),
    step(14, "发货", "device-plugin", "注入限额与「卧底」",
         "输入：选中设备+限额 → 处理：Envs 写 CUDA_DEVICE_MEMORY_LIMIT_0=8000m、CUDA_DEVICE_SM_LIMIT=30；Mounts 挂 libvgpu.so、/etc/ld.so.preload、usage.cache；整卡分配自动注 CUDA_DISABLE_CONTROL=true → 输出：bind-phase=success + 放节点锁",
         "整卡 Pod 不挂 preload（无邻居无需限）；file 模式另把限额写 /overrideEnv 只读文件，防 SSH/su 绕过环境变量。",
         R("envMemLimit"), fast=True),
    step(15, "生效", "容器进程 + libvgpu", "CUDA 调用全部过闸",
         "输入：进程 dlopen/dlsym CUDA → 处理：libvgpu 劫持符号；cuMemAlloc 查共享内存余额、cuLaunchKernel 过令牌桶 → 输出：受限的 CUDA 运行时",
         "同容器多进程共享一份 mmap 的 usage.cache，限额是容器级不是进程级。超限分配返回 OOM，超限算力被纳秒级挂起。",
         R("cuMemAlloc_v2"), fast=True),
]

# ============================================================
# 模块 3 · 配置/状态存储层
# ============================================================
m3 = module(
    "m3", "STATE", "存储层：没有数据库，annotation 就是数据库",
    "HAMi 不部署 etcd、不用 CRD、不写本地文件。所有跨进程状态——节点 GPU 库存、Pod 分配结果、节点锁——全部是 K8s 对象上的 annotation。理解了三张「表」，就理解了 HAMi 的全部持久化。",
    "像快递柜系统：柜子（node）门上贴一张库存单（node-nvidia-register），每个包裹（pod）贴一张提货单（vgpu-devices-to-allocate），柜门上还有一把写着「正在给张三投件」的占用牌（mutex.lock）。管理员（scheduler）换班了没关系，看单子就能接手——因为单子贴在柜子上，不在管理员脑子里。",
    "持久化层 = apiserver/etcd 上的三类 annotation：①节点注册表（device-plugin 写、scheduler 读）②Pod 分配表（scheduler 写、device-plugin 读+擦除）③节点互斥锁（Bind 写、Allocate 读、成功/失败释放）。内存缓存（nodeManager/podManager/quotaManager）全部可从 annotation 重建。",
    [
        P("<b>节点注册表</b>：device-plugin 启动/变化时把 GPU 清单编码写进 <code>hami.io/node-nvidia-register</code>。新格式是 JSON 数组（MarshalNodeDevices），每张卡含 ID/Count/Devmem/Devcore/Type/Numa/Mode/MIGProfiles。旧格式是逗号分隔字符串（EncodeNodeDevices），解码器两种都认。"),
        P("<b>Pod 分配表</b>：Filter 选中后写 <code>hami.io/vgpu-devices-to-allocate</code>（待发货）与 <code>hami.io/vgpu-devices-allocated</code>（已分配）。编码：<code>UUID,Usedmem,Usedcores:UUID2,...;容器2...</code>——冒号分隔同容器多卡，分号分隔多容器。Allocate 每发一个容器就擦掉一段（patchErasedAnnotation），全部发完 to-allocate 为空。"),
        P("<b>节点锁</b>：<code>hami.io/mutex.lock</code> 值 = 时间戳+ns+pod 名。上锁走 MergePatch 且带 resourceVersion（乐观并发，冲突重试）；超时 5 分钟（HAMI_NODELOCK_EXPIRE 可改）自动视为过期。"),
        note("src", "握手 annotation <code>hami.io/node-handshake</code> 记录 device-plugin 与 scheduler 的存活心跳，CheckHealth 据此判断插件是否失联并清理库存。"),
        P("<b>内存缓存</b>：Scheduler 结构体内 nodeManager（库存）、podManager（已分配 Pod）、quotaManager（配额用量）三本账，informer 事件驱动增删改。重启后 onAddPod 从 annotation 解码重建，无需任何本地持久化。"),
    ],
    [
        f(R("RegisterInAnnotation"), "device-plugin 写节点注册 annotation（内容不变则跳过）"),
        f(R("MarshalNodeDevices"), "JSON 编码设备清单（含 MIGProfiles）"),
        f(R("EncodeNodeDevices"), "旧版逗号编码：ID,Count,Devmem,Devcore,Type,Numa,Health,Index,Mode"),
        f(R("UnMarshalNodeDevices"), "解码器：兼容 JSON 与旧格式"),
        f(R("GetNodeDevices"), "scheduler 侧读注册表 → DeviceInfo 列表"),
        f(R("EncodePodDevices"), "Pod 分配编码入口"),
        f(R("DecodeContainerDevices"), "分配解码：至少 4 字段，UUID 必填"),
        f(R("SplitSymbolContainer"), '同容器多卡分隔符 ":"'),
        f(R("SplitSymbolPod"), '多容器分隔符 ";"'),
        f(R("NodeLockKey"), "节点锁 key：hami.io/mutex.lock"),
        f(R("setupNodeLockTimeout"), "HAMI_NODELOCK_EXPIRE 环境变量覆盖 5m 默认"),
        f(R("patchErasedAnnotation"), "发货后擦除已消费容器的分配段"),
    ],
    [
        p("hami.io/node-nvidia-register", "由 device-plugin 写", "节点 GPU 库存（JSON），scheduler 15s 对账读取", line_ref("pkg/device/nvidia/device.go", 45, "node-nvidia-register")),
        p("hami.io/vgpu-devices-to-allocate", "由 Filter 写", "待发货清单，Allocate 逐容器消费", line_ref("pkg/device/nvidia/device.go", 219, "vgpu-devices-to-allocate")),
        p("hami.io/vgpu-devices-allocated", "由 Filter 写", "已分配记录（记账/重建用），不随发货擦除", line_ref("pkg/device/nvidia/device.go", 61, "vgpu-devices-allocated")),
        p("HAMI_NODELOCK_EXPIRE", "5m", "节点锁过期时间，进程环境变量", R("NodeLockTimeout")),
        p("hami.io/node-handshake", "时间戳_状态", "插件↔调度器心跳，失联触发 NodeCleanUp", line_ref("pkg/device/nvidia/device.go", 44, "node-handshake")),
    ],
    [
        "device-plugin 启动 → NVML 枚举 GPU → RegisterInAnnotation 编码 → PatchNodeAnnotations 写注册表",
        "scheduler register 循环（15s/事件触发）→ nodeLister.List → 各厂商 GetNodeDevices 解码 → addNode 更新 nodeManager",
        "Filter 选中 → EncodePodDevices → PatchPodAnnotations 写 to-allocate/allocated",
        "Allocate → DecodePodDevices → pop 消费 → patchErasedAnnotation 回写剩余",
        "Pod 删除 → informer onDelPod → podManager/quotaManager 减账（以缓存 UID 为准，不信删除事件里的残缺对象）",
    ],
    [
        P("<b>为什么敢把高频状态放 annotation？</b>写频率其实不高：注册只在设备变化时写（deviceCache 比对去重）；分配每 Pod 只写两次。读全部走 informer 本地缓存，不打 apiserver。真正的热路径（打分）完全在内存。"),
        P("<b>为什么锁用乐观并发而不是 Lease？</b>锁的生命周期跟一次 Bind→Allocate 往返（秒级），MergePatch+resourceVersion 冲突即重试足够；Lease 适合分钟级 leader 选举（HAMi 的 leader-elect 确实用 Lease）。"),
        note("infer", "推断：to-allocate 与 allocated 拆两个 key 是为了「发货进度」与「记账事实」分离：前者可被消费擦除，后者保留到 Pod 生命周期结束，重启重建只看后者。"),
    ],
    [
        pit("kubectl edit 改 annotation 就能给 Pod 换卡", "webhook UPDATE 钩子守着这些 key：改动者必须有 node patch 权限（HAMi 组件才有）。普通用户改了直接 Denied。", R("handleUpdate")),
        pit("注册表是 protobuf/CRD", "就是一个 node annotation 字符串，kubectl get node -o yaml 直接能看到 JSON 设备清单。", R("RegisterInAnnotation")),
        pit("节点锁死锁了要人工删", "锁带时间戳，超过 NodeLockTimeout（默认 5m）自动过期可抢占；正常失败路径也会主动放锁。", R("LockNode")),
    ],
)

# ============================================================
# 模块 4 · 对外协议栈
# ============================================================
m4 = module(
    "m4", "PROTOCOLS", "协议栈：三种协议各管一段",
    "HAMi 说三种「方言」：对 apiserver 说 Admission webhook（HTTPS+JSON），对 kube-scheduler 说 Extender（HTTP+JSON），对 kubelet 说 Device Plugin（gRPC+Unix socket）。分清谁对谁说哪种话，排障时才知道抓哪个端口。",
    "像外交场合：对联合国（apiserver）用正式外交文书（AdmissionReview，带 TLS 证书）；对隔壁办公室同事（同 Pod 的 kube-scheduler）用内部便签（extender JSON，走回环不用加密）；对楼下仓库（kubelet）用对讲机（gRPC over unix socket，出了这栋楼就听不见）。",
    "协议栈 = ①MutatingAdmissionWebhook：apiserver 按 webhook 配置回调 /webhook，AdmissionReview 请求/JSONPatch 响应；②Scheduler Extender v1：kube-scheduler 按 KubeSchedulerConfiguration 的 extenders 配置调 /filter /bind /preempt；③Device Plugin v1beta1 gRPC：kubelet 经 /var/lib/kubelet/device-plugins/ socket 调 ListAndWatch/Allocate/GetPreferredAllocation。",
    [
        P("<b>Extender 协议</b>：请求 ExtenderArgs{Pod, NodeNames/Nodes}，响应 ExtenderFilterResult{NodeNames, FailedNodes, Error}。HAMi 支持两种形态：真实调度（NodeNames）与<b>模拟调度</b>（Nodes，cluster-autoscaler 用）——模拟路径不预留任何资源。"),
        note("src", "HTTP 层防御：body 限 1MB（maxRequestSize，注释：<i>\"prevent deep nesting/resource exhaustion attacks\"</i>）；ReadHeaderTimeout 15s / ReadTimeout 60s；/filter /bind 无调用方认证，靠回环绑定+请求体身份核验兜底。"),
        P("<b>Webhook 协议</b>：controller-runtime 的 admission.Webhook 包装，解码 AdmissionReview → 处理 → PatchResponseFromRaw 生成 JSONPatch。证书用 certwatcher 热加载。UPDATE 与 CREATE 走不同分支：UPDATE 只守 annotation，不做 mutate（apiserver 不允许改已存在 Pod 的 schedulerName）。"),
        P("<b>Device Plugin 协议</b>：ListAndWatch 流式上报 deviceSplitCount 份虚拟设备与健康态；GetPreferredAllocation 告诉 kubelet 优先选 annotation 里的 UUID；Allocate 返回 Envs/Mounts/DeviceSpecs。注册经 kubelet 的 Registration socket。"),
        P("<b>监控协议</b>：scheduler :9395、vGPUmonitor :9394 暴露 Prometheus 文本格式；vGPUmonitor 同时经共享内存读容器用量（不走网络）。"),
    ],
    [
        f(R("PredicateRoute"), "extender /filter：解码/限额/缓存同步/错误包装"),
        f(R("BindRoute"), "extender /bind"),
        f(R("webhookHandle"), "AdmissionReview 处理主函数"),
        f(R("NewWebHook" if "NewWebHook" in FACTS["symbols"] else "webhookHandle"), "webhook 装配（decoder+tracing）"),
        f(R("ListAndWatch"), "gRPC 流：首发全量，之后健康变化才推送"),
        f(R("Register"), "向 kubelet 注册 socket 与资源名"),
        f(R("canWriteNodes"), "SubjectAccessReview：问 apiserver 调用者能否 patch node"),
        f(R("monitorMetricsBind"), "vGPUmonitor 指标端口 :9394"),
    ],
    [
        p("--cert_file / --key_file", '""（空=纯 HTTP）', "webhook TLS 证书；chart 默认自签+caBundle", line_ref("cmd/scheduler/main.go", 79, "cert_file")),
        p("maxRequestSize", "1MB", "extender 请求体上限（常量，非 flag）", R("maxRequestSize")),
        p("ReadHeaderTimeout", "15s", "全部 HTTP server 统一防慢速攻击", line_ref("cmd/scheduler/main.go", 328, "ReadHeaderTimeout")),
        p("--metrics-bind-address (monitor)", '":9394"', "vGPUmonitor Prometheus 端口", R("monitorMetricsBind")),
    ],
    [
        "apiserver --(HTTPS AdmissionReview)--> /webhook → JSONPatch 响应",
        "kube-scheduler --(HTTP ExtenderArgs)--> 127.0.0.1:9444/filter → ExtenderFilterResult",
        "kube-scheduler --(HTTP ExtenderBindingArgs)--> /bind → ExtenderBindingResult",
        "kubelet --(gRPC unix socket)--> ListAndWatch 流 / Allocate 请求 → AllocateResponse{Envs,Mounts}",
        "Prometheus --(HTTP scrape)--> :9395 / :9394 → 文本指标",
    ],
    [
        P("<b>为什么 extender 不上 TLS？</b>调用方是同 Pod 共享 netns 的 kube-scheduler，流量不出回环网卡，加密没有收益；反而 webhook 必须 TLS——apiserver 强制校验 caBundle。安全投入花在真实边界上。"),
        P("<b>为什么 GetPreferredAllocation 很重要？</b>kubelet 默认按自己的拓扑策略选设备 ID，可能与 scheduler 选的 UUID 不一致。HAMi 实现该接口把 annotation 里的 UUID 排到最前，保证「调度决策」与「实际发货」同一张卡。"),
        note("infer", "推断：模拟路径（args.Nodes != nil）与真实路径分离，是为了 cluster-autoscaler 的 scale-up 模拟不污染真实库存——源码里模拟分支不写任何 annotation、不动 podManager。"),
    ],
    [
        pit("extender 端口可以随便暴露给集群", "/filter /bind 不做调用方认证，暴露=任何 Pod 可伪造调度请求。默认回环是刻意设计，flag 帮助文本专门警告。", line_ref("cmd/scheduler/main.go", 78, "Point it at a routable address only")),
        pit("ListAndWatch 每秒推设备列表", "首发全量后只在健康变化时推送（maps.Equal 比对去重）；MPS 模式才有 5s ticker。", R("ListAndWatch")),
        pit("webhook 拒绝=K8s 集群坏了", "先分清 Denied（业务规则拒绝，如特权容器/配额超限）与 Errored（内部错误）。前者 kubectl 直接看到原因文本。", R("webhookHandle")),
    ],
)

# ============================================================
# 模块 5 · 底层执行引擎（libvgpu）
# ============================================================
m5 = module(
    "m5", "CUDA INTERCEPTION", "执行引擎：libvgpu 如何「劫持」CUDA",
    "限额写在环境变量里只是「贴条」，真正 enforcement 靠 libvgpu.so：一个用 LD_PRELOAD 塞进每个受限容器的 C 动态库。它抢在 libcuda.so 之前接管所有 CUDA API——显存分配先查账，kernel 启动先领令牌。这一节是二进制视角的重头戏。",
    "像给租客的水表动手脚：房东不改水管（不动 NVIDIA 驱动/库），只在水表前串一个智能阀（libvgpu）。你要开水（cuMemAlloc），阀先看本月额度（共享内存账本）；你要大流量（cuLaunchKernel），阀按流速配额放行。水表本身（真实 libcuda）完全不知道阀的存在。",
    "libvgpu.so 经 /etc/ld.so.preload 注入（比 LD_PRELOAD 环境变量更强：su/sudo/cron 也逃不掉）。它导出与 libcuda 同名的符号（cuMemAlloc_v2 等）实现符号抢占；同时劫持 dlsym/dlvsym 本身，防止应用绕过 PLT 直接查真库。内部维护 mmap 共享内存账本（usage.cache）做容器级显存记账，watcher 线程做算力令牌桶。",
    [
        P("<b>注入</b>：device-plugin 把宿主机 <code>{HOOK_PATH}/vgpu/ld.so.preload</code>（内容一行：libvgpu.so 路径）挂到容器 <code>/etc/ld.so.preload</code>。glibc 的 ld.so 对每个新进程先加载该文件列出的库——优先级高于应用自身链接的任何库。"),
        P("<b>符号劫持两条路</b>：①静态导出：libvgpu 直接定义 cuMemAlloc_v2 等强符号，动态链接器按加载序命中它；②dlsym 劫持：很多框架（PyTorch/TF）用 dlsym 拿函数指针，libvgpu 用 <code>dlvsym(RTLD_NEXT, \"dlsym\", \"GLIBC_2.2.5\")</code> 找到真 dlsym，再用自己的实现替换——查任何 cu* 符号都返回 hook 表里的函数。"),
        note("src", "真函数指针存在 <code>cuda_library_entry[]</code> 大表（hook.c），初始化时逐个 real_dlsym 填充；hook 函数内部用 CUDA_OVERRIDE_CALL 宏转调真库。这就是「拦截但不重写」：记账逻辑在 HAMi，GPU 操作仍由 NVIDIA 闭源库完成。"),
        P("<b>显存账本</b>：<code>try_create_shrreg</code> 把 CUDA_DEVICE_MEMORY_SHARED_CACHE 指向的文件 mmap 成 shared_region_t，同容器所有进程映射同一份。cuMemAlloc_v2 → allocate_raw → add_chunk 记账；oom_check 比对 <code>已用+本次 &gt; 限额</code> 则拒绝并返回 CUDA_ERROR_OUT_OF_MEMORY。限额来自环境变量 CUDA_DEVICE_MEMORY_LIMIT[_i]（do_init_device_memory_limits 解析，支持 8000m 这类带单位写法）。"),
        P("<b>算力令牌桶</b>：cuLaunchKernel hook 先调 rate_limiter(grids, blocks)：以 grid×block 线程数计价，从 g_cur_cuda_cores 桶里 CAS 扣减；桶负了就 nanosleep(10ms) 自旋等补。补币方是 watcher 线程：每 120ms 读 NVML 实际利用率，与限额比较后按 delta() 增减 share——一个以真实利用率为反馈的闭环控制器，不是静态时间片。"),
        note("comment", "注释原话（rate_limiter）：<i>\"Charge by thread count: grid count alone barely charges kernels with few, long-running blocks (large GEMMs), so the bucket never runs dry.\"</i>——按线程数计费是为了让大 GEMM 这类「块少但每块很重」的 kernel 也能被限住。"),
        P("<b>开关</b>：GPU_CORE_UTILIZATION_POLICY=force 恒限 / disable 恒不限 / 默认由 vGPUmonitor 动态开关（见模块 7）。CUDA_DISABLE_CONTROL=true（整卡 Pod 自动注入）时干脆不挂 preload。"),
    ],
    [
        f(R("vgpuInitPreload"), "init 容器生成 ld.so.preload 文件（指向实际挂载路径）"),
        f(R("mountPreload"), "Allocate 挂载 /etc/ld.so.preload（只读）"),
        f(R("initialize_dlsym"), "dlvsym 多版本探测真 dlsym（amd64/arm64 glibc 版本表）"),
        f(R("cudaLibraryEntry"), "真 CUDA 函数指针表"),
        f(R("dlsymHookSection"), "dlsym 劫持分发：cu* 符号返回 hook"),
        f(R("cuMemAlloc_v2"), "显存分配 hook：ENSURE_RUNNING → allocate_raw"),
        f(R("oom_check"), "配额检查：graph_reclaim 回收后再查一次"),
        f(R("reserve_device_memory"), "原子预留：lock_shrreg → oom_check_impl → 记账"),
        f(R("cuLaunchKernel"), "kernel 启动 hook：pre_launch_kernel + rate_limiter"),
        f(R("rate_limiter"), "令牌桶扣减：CAS 循环 + 负值自旋等待"),
        f(R("utilization_watcher"), "watcher 线程主循环：NVML 利用率 → delta → change_token"),
        f(R("try_create_shrreg"), "共享内存账本创建/继承（fork 子进程重映射）"),
        f(R("do_init_device_memory_limits"), "从 CUDA_DEVICE_MEMORY_LIMIT[_i] 解析限额"),
        f(R("set_env_utilization_switch"), "GPU_CORE_UTILIZATION_POLICY 三态解析"),
    ],
    [
        p("CUDA_DEVICE_MEMORY_LIMIT[_i]", "由 plugin 注入（如 8000m）", "第 i 张卡显存限额；无 _i 后缀为全卡兜底", R("macroMemLimit")),
        p("CUDA_DEVICE_SM_LIMIT", "由 plugin 注入（0-100）", "算力百分比；0 或 100 都不限", R("macroSmLimit")),
        p("CUDA_DEVICE_MEMORY_SHARED_CACHE", "{HOOK_PATH}/vgpu/usage.cache", "共享账本文件路径", R("shrregCacheEnv")),
        p("GPU_CORE_UTILIZATION_POLICY", "default（monitor 动态开关）", "force/disable/default 三态", R("set_env_utilization_switch")),
        p("CUDA_DISABLE_CONTROL", "整卡分配自动 true", "true 时不挂 preload，完全绕过 HAMi-core", R("envDisableControl")),
        p("LIBCUDA_LOG_LEVEL", "chart 默认 1", "0/1 错误，2 警告，3 info，4 debug", line_ref("charts/hami/values.yaml", 841, "libCudaLogLevel: 1")),
        p("g_wait / g_cycle / g_idle_wait", "120ms / 10ms / 1s", "watcher 轮询 / 等令牌自旋 / 空闲轮询周期（编译期常量）", R("g_wait")),
    ],
    [
        "进程 exec → ld.so 读 /etc/ld.so.preload → 先加载 libvgpu.so → 构造函数/preInit 初始化",
        "首次 CUDA 调用 → ENSURE_RUNNING 宏 → ensure_initialized（读 env 建账本）+ ensure_hostpid（找容器进程的宿主 PID）",
        "cuMemAlloc_v2 → allocate_raw/add_chunk → oom_check：已用+新分配 > 限额？→ 拒绝返回 OOM / 放行转调真 cuMemAlloc_v2",
        "cuLaunchKernel → pre_launch_kernel 刷新活跃时间戳 → kernel_charged 判断（graph capture 中的 launch 不计费）→ rate_limiter CAS 扣桶 → 转调真 launch",
        "watcher 线程（120ms）：NVML GetProcessUtilization → userutil 与 sm_limit 比较 → delta() 算增减 → change_token 补/收桶",
        "进程退出 → atexit exit_handler 清账本槽位",
    ],
    [
        P("<b>为什么劫持 dlsym 而不只导出符号？</b>PyTorch 等框架经 dlopen+dlsym 拿 CUDA 函数指针，绕过 PLT 符号抢占。只导出同名符号会漏掉这条主路径——劫持 dlsym 才是全覆盖。这也是很多「GPU 隔离方案」在真实框架上失效的原因。"),
        P("<b>为什么用 /etc/ld.so.preload 而不是 LD_PRELOAD 环境变量？</b>环境变量会被 su -、sudo、cron、ssh 登录清掉；ld.so.preload 是文件级配置，任何新进程都生效。配合 limitDelivery=file 把限额也写进 /overrideEnv 只读文件，双保险。"),
        P("<b>为什么算力用反馈闭环而不是硬时间片？</b>NVML 只能观测利用率不能暂停 kernel。HAMi 的选择：在 launch 入口节流（还没上 GPU 的 kernel 可以等），用实际利用率做反馈修正令牌供给——限制的是「提交速率」，效果逼近利用率上限。"),
        note("infer", "推断：账本用文件 mmap 而非 SysV shm，是为了让 device-plugin 能在宿主机侧直接读同一文件（vGPUmonitor 的用量来源），且容器销毁即文件删除，无 IPC 残留。"),
    ],
    [
        pit("显存超限时进程被 kill", "不 kill。cuMemAlloc 返回 CUDA_ERROR_OUT_OF_MEMORY，框架自己抛 OOM 异常——表现和真显存不够一模一样。", R("oom_check")),
        pit("gpucores:30 = 拿到 30% 的 SM", "不是物理切分 SM。是「提交速率被限到长期利用率≈30%」，瞬时仍可能用满全部 SM。要硬切分用 MIG 模式。", R("rate_limiter")),
        pit("nvidia-smi 在容器里显示限额后的显存", "HAMi-core 同时劫持 NVML（nvml 目录），nvidia-smi/框架查询到的总量也是限额值——但这层与 CUDA 层是两套 hook。", R("macroSmLimit")),
        pit("CUDA_VISIBLE_DEVICES 能绕过限额", "限额按物理 UUID 记账（cuda_to_nvml_map 映射），重排序号不改变账本归属。", R("utilization_watcher")),
        pit("LD_PRELOAD  unset 掉就自由了", "注入走的是 /etc/ld.so.preload 文件（只读挂载），不是环境变量；容器内 root 也改不了只读挂载。", R("mountPreload")),
    ],
)

# ============================================================
# 模块 6 · 高性能路径
# ============================================================
m6 = module(
    "m6", "FAST PATHS", "高性能路径：四个「不做重复功」的机制",
    "「调度快」不是形容词，是四个可指认的机制：informer 本地缓存让读零 RTT；节点级并行打分吃满多核；热路径 CAS 无锁；注册/推送全量比对去重。每一个都能在源码里指出「省掉了哪次开销」。",
    "像餐厅后厨：菜单（库存）贴在墙上不用每次问仓库（informer 缓存）；多个厨师同时炒不同桌的菜（节点并行打分）；传菜口用抢单牌而不是排队叫号（CAS 无锁）；只有菜变了才重新打印菜单（注册去重）。",
    "热路径优化 = ①读路径：SharedInformerFactory 本地缓存 + 按需快照（只建候选节点的占用视图）；②算路径：calcScoreWithOptions 每节点一 goroutine；③C 侧：rate_limiter 缓存限额免共享内存访问、CAS 扣桶无互斥锁、pre_launch_kernel 双检锁跳过区间内重复记录；④写路径：deviceCache/lastHealth 比对，内容不变不写 apiserver。",
    [
        P("<b>读零 RTT</b>：Filter 全程读 informer 缓存（podLister/nodeLister），不 GET apiserver。唯一例外是 authoritativePod 缓存 miss 时兜底一次 GET（刚创建的 Pod 可能还没进 informer）。"),
        P("<b>按需快照</b>：nodesUsageFrom 只为候选节点构建 NodeUsage——注释明说全量深拷贝是 wasted work；PodInfos 字段留 nil（每个消费者都是 range/append），省掉每设备每节点的 slice 分配。"),
        P("<b>节点并行</b>：calcScoreWithOptions 为每个候选节点起 goroutine，scoreNode 内部 DeepCopy 隔离写集，锁只护结果合并（fitNodesMutex/failedNodesMutex）。"),
        P("<b>C 热路径三板斧</b>：rate_limiter 用 init 时缓存的 cached_sm_limit 快速出口（100/0 直接 return，不碰共享内存）；扣桶用 __sync_bool_compare_and_swap 循环而非 pthread_mutex；pre_launch_kernel 用 CLOCK_REALTIME_COARSE + 双检锁，记录间隔内直接返回。"),
        note("src", "宏展开说明：CAS(ptr,old,new) 展开为 <code>__sync_bool_compare_and_swap((ptr),(old),(new))</code>（GCC 内建原子指令，x86 上是 lock cmpxchg）；ENSURE_RUNNING() 展开为 ensure_initialized()+ensure_hostpid()+条件 while 等待——不是编译开关，每次调用都执行。"),
        P("<b>写去重</b>：RegisterInAnnotation 比对 deviceCache 字符串，不变不 patch；ListAndWatch 比对 lastHealth map，不变不推送。apiserver 写放大被压到「真实变化」频率。"),
    ],
    [
        f(R("calcScoreWithOptions"), "节点级 goroutine 并行 + 结果锁合并"),
        f(R("Filter"), "nodesUsageFrom 只快照候选节点"),
        f(R("scoreNode"), "DeepCopy 隔离 + resolvePreferredNodeAffinity 每请求解析一次"),
        f(R("rate_limiter"), "cached_sm_limit 快速出口 + CAS 扣桶"),
        f(R("pre_launch_kernel"), "COARSE 时钟 + 双检锁 + 区间去重"),
        f(R("kernel_charged"), "graph capture 中的 launch 跳过计费"),
        f(R("RegisterInAnnotation"), "deviceCache 内容比对去重"),
        f(R("ListAndWatch"), "lastHealth maps.Equal 去重"),
    ],
    [
        p("RECORD_KERNEL_INTERVAL", "见源码默认（getenv 可覆盖）", "活跃时间戳记录间隔，越大锁越少", R("recordKernelInterval")),
        p("g_wait", "120ms", "watcher 有限额时的轮询周期", R("g_wait")),
        p("g_idle_wait", "1s", "全部设备 unlimited 时 watcher 降频", R("g_idle_wait")),
        p("g_cycle", "10ms", "令牌不足时 rate_limiter 自旋间隔", R("g_cycle")),
        p("--kube-qps / --kube-burst", "client 默认 5 / 10", "scheduler 对 apiserver 的限流，大集群要调大", line_ref("cmd/scheduler/main.go", 92, "kube-qps")),
    ],
    [
        "Filter 请求 → 本地缓存读（0 网络）→ 候选节点快照（O(候选×设备)）",
        "N 个 goroutine 并行 scoreNode → 各自 DeepCopy 上模拟分配 → 锁内合并",
        "容器内每次 launch：COARSE 时钟读（vDSO，无系统调用）→ 区间内直接放行 → CAS 扣桶（无锁）→ 真 launch",
        "watcher 120ms 一轮 NVML 采样 → 只在有限额设备上算 delta",
        "注册/健康推送：内容 hash/Equal 比对 → 变化才走网络",
    ],
    [
        P("<b>为什么 CAS 而不是 mutex？</b>扣桶是「读-改-写」单字操作，CAS 一条指令完成；mutex 要进出内核（竞争时）。launch 是每秒万次的热路径，锁开销会被放大成吞吐损失。"),
        P("<b>为什么 COARSE 时钟？</b>CLOCK_REALTIME_COARSE 读 vDSO 缓存值，精度 ~1ms 但零系统调用；活跃时间戳只需要秒级精度，用精确时钟纯属浪费。"),
        P("<b>为什么打分要 DeepCopy？</b>Fit 是「模拟分配」：在副本上把请求加进去看装不装得下。不拷贝就会污染真实缓存，下一个 Pod 看到假占用。拷贝成本换来无锁并行，值。"),
    ],
    [
        pit("并行打分=线程池", "是每节点一个 goroutine（Go 运行时调度到 OS 线程），没有固定池；候选 1000 节点就是 1000 个 goroutine。", R("calcScoreWithOptions")),
        pit("缓存读永远不碰 apiserver", "authoritativePod 在 informer miss 时会兜底 GET 一次——刚创建的 Pod 走这条慢路径。", R("authoritativePod")),
        pit("watcher 120ms 恒定", "只有存在 0<limit<100 的设备才 120ms；全 unlimited 降到 1s（choose_watcher_interval）。", R("choose_watcher_interval")),
    ],
)

# ============================================================
# 模块 7 · 资源控制
# ============================================================
m7 = module(
    "m7", "QOS", "资源控制：三层限额 + 一个「聪明」的开关",
    "HAMi 的 QoS 分三层：调度层（requests 决定去哪）、容器层（libvgpu 决定能用多少）、集群层（ResourceQuota 决定 namespace 总量）。最有意思的是算力限流的默认策略：独占时不限，有邻居才限——vGPUmonitor 在背后拨开关。",
    "像健身房跑步机：预约系统（scheduler）保证每台机器同时最多 N 人；机器上的限速器（libvgpu）保证你只能跑 30% 速度；会员总额度（quota）限制你们公司一共能约几台。而限速器默认不开——整台机器只有你一个人时，何必限你？旁边来了人，教练（monitor）才按下限速按钮。",
    "资源控制 = ①显存：调度期 Fit 校验 + 运行期 oom_check 硬限（容器级共享账本）；②算力：运行期令牌桶（NVML 利用率反馈闭环），enforcement 开关由 vGPUmonitor 按优先级/活跃度动态设置；③配额：webhook 准入期 FitQuotaForPod + scheduler 记账期双重校验；④超卖：deviceMemoryScaling>1 时显存可超售（CUDA_OVERSUBSCRIBE=true）。",
    [
        P("<b>显存双闸</b>：调度期 Fit 保证「账面不超」（Usedmem+请求 ≤ Totalmem×scaling）；运行期 oom_check 保证「实际不超」（含 context 开销、graph 内存）。两层数字可能不同——框架实际分配比 requests 多是常态，第二层才是真闸门。"),
        P("<b>算力闭环</b>：watcher 读 NVML 进程利用率 userutil，与 sm_limit 比较：低了加令牌（increment 按差值加速），高了减。桶容量 g_total_cuda_cores 在「大 kernel 把桶扣穿」时自动翻倍——注释：once doubled, a step sized for the initial bucket cannot pull share back down。"),
        P("<b>动态开关（default 策略）</b>：vGPUmonitor 的 watchAndFeedback 周期性扫共享内存：CheckPriority——同卡存在<b>同优先级或更高优先级</b>的其他活跃任务才把 utilization_switch 置 1；CheckBlocking——存在更高优先级任务时把 recent_kernel 置 -1，低优先级任务的 ENSURE_RUNNING 宏会 while 等待（让路）。"),
        note("src", "这就是「独占不限速」的实现：你一个人用卡时 switch=0，rate_limiter 直接 return（但仍发布活跃标记，否则 monitor 永远看不到你、开关永远不开——源码注释专门强调 CAS 防覆盖）。"),
        P("<b>优先级</b>：nvidia.com/priority（webhook 转成 CUDA_TASK_PRIORITY env）数字越小优先级越高，默认 1。高优先级任务可让低优先级任务在 launch 前阻塞。"),
        P("<b>配额</b>：ResourceQuota 里写 nvidia.com/gpumem 等扩展资源名，webhook 准入期按「init 峰值/sidecar 并发」口径算总需求（podDeviceRequestTotal），超了直接 Denied；scheduler 侧 quotaManager 再按实际分配记账。"),
        P("<b>超卖</b>：deviceMemoryScaling=1.5 → 注册显存×1.5，调度允许 150% 账面占用，plugin 注 CUDA_OVERSUBSCRIBE=true。适合推理波谷错峰，代价是真 OOM 风险回到应用层。"),
    ],
    [
        f(R("oom_check"), "运行期显存闸：graph 回收后复查"),
        f(R("rate_limiter"), "算力令牌桶扣减"),
        f(R("delta"), "反馈步长：差值<5 取 5，差值>limit/2 加速"),
        f(R("utilization_watcher"), "桶容量自适应翻倍逻辑"),
        f(R("watchAndFeedback"), "monitor 主循环：扫容器→拨开关"),
        f(R("CheckPriority"), "同/高优先级邻居存在才开限流"),
        f(R("CheckBlocking"), "高优先级邻居存在则阻塞低优先级"),
        f(R("fitResourceQuota"), "webhook 配额校验"),
        f(R("envOversub"), "scaling>1 注入 CUDA_OVERSUBSCRIBE"),
        f(R("macroEnsureRunning"), "ENSURE_RUNNING：被阻塞时 while+sleep(1) 让路"),
    ],
    [
        p("nvidia.com/gpucores", "0", "0=不限；1-99=百分比限额；100=独占（不限速但占满账面）", line_ref("charts/hami/values.yaml", 801, "nvidia.com/gpucores")),
        p("nvidia.com/priority", "1（unset 时）", "数字小=优先级高；影响动态开关与阻塞", line_ref("charts/hami/values.yaml", 806, "nvidia.com/priority")),
        p("gpuCorePolicy", "default", "default=monitor 动态；force=恒限；disable=恒不限", line_ref("charts/hami/values.yaml", 836, "gpuCorePolicy: default")),
        p("deviceMemoryScaling", "1", ">1 显存超卖，注册值×系数", line_ref("charts/hami/values.yaml", 814, "deviceMemoryScaling: 1")),
        p("deviceCoreScaling", "1", ">1 算力超卖，100×系数", line_ref("charts/hami/values.yaml", 818, "deviceCoreScaling: 1")),
        p("deviceSplitCount", "10", "每卡最多几个容器共享（vGPU 份数）", line_ref("charts/hami/values.yaml", 810, "deviceSplitCount: 10")),
    ],
    [
        "准入：podDeviceRequestTotal（init 峰值+sidecar 并发）→ FitQuotaForPod → 超限 Denied",
        "调度：Fit 校验 Usedmem/Usedcores+请求 ≤ Total → AddResourceUsage 记账",
        "运行：cuMemAlloc → oom_check（账本含 context_size）→ OOM 或放行",
        "运行：cuLaunchKernel → rate_limiter（switch=1 才扣桶）→ 桶负自旋",
        "monitor 循环：NVML+共享内存 → CheckPriority/CheckBlocking → SetUtilizationSwitch/SetRecentKernel",
        "watcher：userutil vs sm_limit → delta → change_token → 桶增减",
    ],
    [
        P("<b>为什么默认「独占不限速」？</b>限流有真实代价（launch 延迟、吞吐损失）。整卡只有一个任务时限速纯亏。把 enforcement 做成动态开关，独占用户零开销，共享用户才付费——这是 HAMi 与「恒限速」方案的本质区别。"),
        P("<b>为什么显存不做超卖默认？</b>显存 OOM 是硬错误（训练直接崩），算力超限只是慢。所以默认 scaling=1 保守，超卖留给用户显式选择。"),
        P("<b>为什么配额在 webhook 和 scheduler 各查一次？</b>webhook 查的是「请求口径」（含默认值展开），scheduler 记的是「分配口径」（实际落卡）。两者可能因 memoryFactor/取整不同，双查保证准入承诺与记账一致。"),
    ],
    [
        pit("gpucores:100 会被限速到 100%", "100 和 0 都不限速（cached_sm_limit>=100 || ==0 直接 return）。100 的意义是账面独占，别人 Fit 不进来。", R("rate_limiter")),
        pit("设了 gpucores:30 立刻生效", "default 策略下要等 monitor 发现同卡有同/高优先级邻居才开 switch。独占时 30 只是账面数字。想恒限设 gpuCorePolicy=force。", R("CheckPriority")),
        pit("显存限额=框架可用显存", "还要扣 CUDA context 开销（context_size 计入账本），框架看到的可用量比限额略少。", R("oom_check")),
        pit("超卖后 OOM 是 HAMi bug", "scaling>1 时账面允许超物理，真 OOM 由应用承担——这是超卖的契约，不是缺陷。", R("envOversub")),
    ],
)

# ============================================================
# 模块 8 · CLI 与运维
# ============================================================
m8 = module(
    "m8", "OPERATIONS", "运维入口：看哪层、查哪个对象",
    "HAMi 没有自己的 kubectl 插件。运维三板斧：kubectl 看 annotation（状态层）、日志按组件分（决策层）、Prometheus 看指标（趋势层）。排障时先定位卡在哪一步（对照 02 节 15 步），再选对应的观察面。",
    "像查快递：物流单号（pod annotation）告诉你卡在哪个网点；网点监控（组件日志）告诉你为什么卡；总部大屏（Prometheus）告诉你最近哪个网点经常卡。三层看的粒度不同，别拿大屏找单个包裹。",
    "运维面 = ①对象层：kubectl get pod/node -o yaml 里的 hami.io/* annotation 是全部事实；②日志层：scheduler/device-plugin/monitor 三组件 klog，-v 级别控制 verbosity；③指标层：scheduler :9395（调度结果/耗时/失败原因）、monitor :9394（容器显存/利用率）；④诊断：--profiling 开 pprof、scheduler validate 子命令离线校验配置。",
    [
        P("<b>卡 Pending 排查路线</b>：kubectl describe pod 看 Events——FilteringFailed 事件带每个节点的失败原因（GenReason 统一格式「count/total Reason」）；FilteringSucceed 事件带全部节点得分。没有事件=还没到 HAMi（查 webhook/schedulerName）。"),
        P("<b>卡 ContainerCreating 排查路线</b>：看 bind-phase annotation——allocating 超过 5 分钟说明 device-plugin 没发货（查 plugin 日志/节点锁）；failed 说明 Allocate 出错（事件+plugin 日志有原因）。scheduler 的 WatchAllocateTimeouts 会把这种超时计入指标。"),
        P("<b>指标</b>：scheduler 暴露 allocate/bind 的结果计数（按 device_type×failure_reason 有界标签）、耗时直方图；monitor 暴露容器级显存/算力用量（读共享内存账本+NVML）。legacy-metrics flag 兼容旧指标名。"),
        P("<b>配置校验</b>：<code>scheduler validate device-config --config path</code> 离线校验 device-config.json，不用起进程。chart 渲染错误在部署前就能抓住。"),
        note("src", "节点级运维：hami.io/device-cordon annotation 可以「隔离某节点的设备」而不 cordon 整个节点——register 循环的 refreshCordonAnnotation 专门处理这种只改 cordon 的更新。"),
    ],
    [
        f(R("validateCmd"), "scheduler validate 子命令"),
        f(R("WatchAllocateTimeouts"), "allocating 超时统计循环"),
        f(R("monitorMetricsBind"), "monitor :9394"),
        f(R("RegisterFromNodeAnnotations"), "15s 对账循环（日志 V(5) 可看每轮）"),
        f(R("scheduler_main_start"), "--profiling / --legacy-metrics flag"),
        f(line_ref("pkg/scheduler/scheduler.go", 1219, "func (s *Scheduler) refreshCordonAnnotation"), "device-cordon 注解热刷新"),
    ],
    [
        p("-v (klog)", "0", "V(4) 看每节点得分，V(5) 看设备级细节", line_ref("cmd/scheduler/main.go", 109, "InitKlogFlags")),
        p("--profiling", "false", "pprof 诊断，默认 127.0.0.1:6060", line_ref("cmd/scheduler/main.go", 95, "profiling")),
        p("--legacy-metrics", "false", "新旧指标名双发，迁移期用", line_ref("cmd/scheduler/main.go", 106, "legacy-metrics")),
        p("hami.io/device-cordon", "无", "节点设备隔离注解（不影响非 GPU Pod）", line_ref("pkg/scheduler/scheduler.go", 1227, "DeviceCordonAnnotation")),
        p("LIBCUDA_LOG_LEVEL", "1", "容器内 libvgpu 日志级别，排查限额问题调到 4", line_ref("charts/hami/values.yaml", 841, "libCudaLogLevel")),
    ],
    [
        "Pending → describe pod Events → FilteringFailed 原因 → 对照节点注册表（kubectl get node -o yaml）",
        "ContainerCreating → get pod -o yaml 看 bind-phase → plugin 日志 / 节点锁 annotation",
        "容器内 OOM/慢 → LIBCUDA_LOG_LEVEL=4 重建 Pod → 容器日志看 libvgpu 记账",
        "趋势 → Prometheus :9395/:9394 → 失败原因/耗时/用量",
        "配置变更前 → scheduler validate device-config 离线校验",
    ],
    [
        P("<b>为什么事件里带全节点得分？</b>genSuccessMsg 把所有 fit 节点的分都写进事件——调度是黑盒，得分是唯一的「解释性输出」。没有它，用户只能看到「选了 A」不知道为什么不是 B。"),
        P("<b>为什么超时统计放 scheduler 而不是 plugin？</b>plugin 可能整个挂掉（正是超时主因），幸存者偏差；scheduler 有全局 informer 视野，能从 bind-time 算出所有 allocating 超时的 Pod。"),
    ],
    [
        pit("kubectl top pod 能看 GPU 用量", "top 只有 CPU/内存。GPU 用量看 monitor :9394 指标或容器内 nvidia-smi（已被 NVML hook 改成限额视图）。", R("monitorMetricsBind")),
        pit("日志 -v=5 生产常开", "V(5) 每 15s 打全部节点设备明细，大集群日志量巨大。排障临时开，平时 V(2)。", R("RegisterFromNodeAnnotations")),
        pit("validate 会连接集群", "validate 子命令纯本地读配置文件校验，不需要 kubeconfig。", R("validateCmd")),
    ],
)

# ============================================================
# 模块 9 · 构建测试调试
# ============================================================
m9 = module(
    "m9", "BUILD & TEST", "构建与测试：Go+C 双栈的流水线",
    "HAMi 是 Go（调度/插件）+ C（libvgpu）双栈。make build 编 Go 二进制，libvgpu 用 CMake 独立编译，docker 目标把两者装进一个镜像。测试以 Go 单测为主，仓库里测试文件比实现文件还多——这是它敢做「预留/回滚/并发」这类复杂状态机的底气。",
    "像两间厨房合用一个出餐口：中餐间（Go）和西餐间（CMake）各自做菜，最后装进同一个餐盒（Docker 镜像）。质检（单测）主要在中餐间——因为状态机逻辑都在那里；西餐间的质检靠集成环境真卡验证。",
    "构建 = Makefile（Go 各 cmd + docker 多阶段镜像，libvgpu 子模块 CMake 产物 COPY 进镜像）；测试 = hack/unit-test.sh 驱动的 go test（含 race/bench）；调试 = pprof + klog 分级 + LIBCUDA_LOG_LEVEL + 事件。",
    [
        P("<b>Go 侧</b>：<code>make build</code> 编 cmd 下全部二进制；<code>make test</code> 跑 hack/unit-test.sh（覆盖率输出 _output/coverage）；<code>make bench</code> 跑全部 benchmark（BENCHTIME 可调）。仓库 384 个 Go 文件里测试占比极高，scheduler 包几乎每个行为都有回归测试（如 preempt_pdb_test、register_race_test）。"),
        P("<b>C 侧</b>：libvgpu/CMakeLists.txt 独立构建，产出 libvgpu.so；docker/Dockerfile 多阶段：nvbuild 阶段编 C 库 → COPY 到 /k8s-vgpu/lib/nvidia/libvgpu.so.$VERSION。版本号来自 VERSION 文件（当前 v2.11.0）。"),
        P("<b>镜像</b>：docker/Dockerfile（标准）、Dockerfile.withlib（用预编译 libvgpu.so，跳过 C 构建）。init 容器 vgpu-init.sh 把库与 ld.so.preload 铺到宿主机 HOOK_PATH。"),
        P("<b>调试</b>：scheduler --profiling 开 pprof（CPU/heap/goroutine）；tracing 包支持 OpenTelemetry（Filter/Bind/Allocate 全链路 span，traceparent 写进 pod annotation 跨组件传播）。"),
        note("src", "测试文化证据：pkg/scheduler 下 60+ 个 *_test.go，覆盖「Filter 写预留后 informer 旧事件回灌」（filterWriteSettle）这类时序陷阱——每个注释里的 issue 号（#3484/#3435/#3027）都对应一个回归测试。"),
    ],
    [
        f(R("MakefileBuild"), "make build：全部 cmd"),
        f(R("MakefileTest"), "make test → hack/unit-test.sh"),
        f(R("MakefileDocker"), "make docker：多阶段镜像"),
        f(line_ref("docker/Dockerfile", 85, "libvgpu.so"), "C 库产物 COPY 进镜像"),
        f(R("vgpuInitPreload"), "init 脚本生成 preload"),
        f(R("validateCmd"), "离线配置校验"),
        f(line_ref("cmd/scheduler/main.go", 185, 'tracing.Setup'), "OpenTelemetry 初始化"),
    ],
    [
        p("BENCHTIME", "go 默认", "make bench 的基准时长，如 BENCHTIME=1s", line_ref("Makefile", 78, "BENCHTIME")),
        p("VERSION 文件", "v2.11.0", "镜像 tag 与 libvgpu.so 后缀", line_ref("VERSION", 1, "v2.11.0")),
        p("--profiling-bind-address", "127.0.0.1:6060", "pprof 地址，保持回环用 port-forward 访问", line_ref("cmd/scheduler/main.go", 96, "profiling-bind-address")),
    ],
    [
        "git clone --recursive（或 submodule update --init libvgpu）→ make build（Go）",
        "libvgpu：cmake -B build && make -C build → libvgpu.so",
        "make docker → nvbuild 阶段编 C → 最终镜像含 Go 二进制 + libvgpu.so.$VERSION",
        "helm install hami ./charts/hami → scheduler Deployment + device-plugin DaemonSet + monitor DaemonSet",
        "验证：kubectl get node -o yaml 看注册 annotation → 起测试 Pod → 看 15 步全链路",
    ],
    [
        P("<b>为什么 C 库独立仓库？</b>libvgpu 的发布节奏（跟 CUDA 版本走）与调度器（跟 K8s 版本走）不同；子模块让两边独立打 tag，主仓库锁定一个已验证的 core commit。"),
        P("<b>为什么测试这么密？</b>HAMi 的核心资产是「记账正确性」：预留/回滚/重启重建/并发 Filter，任何一处算错都是显存超卖或饿死。这类 bug 线上难复现，只能靠时序回归测试在 CI 拦住。"),
    ],
    [
        pit("make build 会编 libvgpu", "不会。Go 与 C 是两条构建线，docker 目标才把两者合一。本地改 C 代码要单独 cmake。", R("MakefileBuild")),
        pit("测试需要真 GPU", "Go 单测全部用 fake client/NVML mock，无卡可跑。真卡验证在集成环境。", R("MakefileTest")),
    ],
)

MODULES = [m1, m2, m3, m4, m5, m6, m7, m8, m9]

# ============================================================
# 参数手册（策展表：影响大/常调/易误解）
# ============================================================
CRITERIA = [
    dict(k="影响大（I: 1-3）", x="改错会导致调度失败 / 显存超卖 / 安全边界变化。3=全局行为改变（如 deviceSplitCount、force-overwrite-default-scheduler）；2=单厂商/单节点行为（如 memoryFactor）；1=局部优化。"),
    dict(k="常调（F: 1-3）", x="生产部署/扩容/排障时实际会动的频率。3=几乎每个集群都要确认（资源名、策略）；2=特定场景（超卖、MIG、HA）；1=默认即可。"),
    dict(k="易误解（T）", x="字面含义与实际行为有落差，社区 issue 高频踩坑：gpucores:100 不限速、gpu:2 不是两张物理卡、defaultMemory=0 是整卡不是零、Filter 只回一个节点等。"),
]

def param(n, d, c, x, I, F, T, loc):
    return dict(n=n, d=d, c=c, x=x, I=I, F=F, T=T, loc=loc)

PARAMS = [
    param("deviceSplitCount", "10", "device-plugin",
          "每张物理卡对外 advertised 的 vGPU 份数=最多几个容器共享一卡。调大不增加显存，只放宽「人头」上限；MIG 模式下由实例数决定。",
          3, 3, True, line_ref("charts/hami/values.yaml", 810, "deviceSplitCount: 10")),
    param("nvidia.com/gpucores", "0", "Pod 资源",
          "0=不限算力；1-99=百分比（default 策略下有邻居才 enforcement）；100=账面独占且不限速。不是 SM 硬切分。",
          3, 3, True, line_ref("charts/hami/values.yaml", 801, "nvidia.com/gpucores")),
    param("nvidia.com/gpumem", "0", "Pod 资源",
          "每卡显存 MiB×memoryFactor。0/缺省=整卡显存（defaultMemory=0 时）。与 gpumem-percentage 二选一，同时写以 MiB 优先。",
          3, 3, True, line_ref("charts/hami/values.yaml", 795, "nvidia.com/gpumem")),
    param("defaultMemory", "0", "chart/nvidia",
          "容器没写显存资源时的默认。0 的语义是「整卡显存」而不是「0 MiB」——最常见的理解反转。",
          3, 2, True, line_ref("charts/hami/values.yaml", 778, "defaultMemory: 0")),
    param("defaultCores", "0", "chart/nvidia",
          "没写 gpucores 时的默认算力。0=不限。但 webhook 对「要卡不要显存」的容器会自动补 100（独占），优先于此默认。",
          3, 2, True, line_ref("charts/hami/values.yaml", 783, "defaultCores: 0")),
    param("defaultGPUNum", "1", "chart/nvidia",
          "只写了 gpumem/gpucores 没写 gpu 数量时 webhook 补的数量。0=不补（该容器不算 GPU 请求）。",
          2, 2, True, line_ref("charts/hami/values.yaml", 786, "defaultGPUNum: 1")),
    param("memoryFactor", "1", "chart/nvidia",
          "gpumem 的乘数：1024 让 gpumem:4 变成 4GiB。ResourceQuota 同口径缩放。改它=改全集群的「货币单位」。",
          3, 2, True, line_ref("charts/hami/values.yaml", 790, "memoryFactor: 1")),
    param("deviceMemoryScaling", "1", "chart/nvidia",
          "显存超卖系数。>1 时账面可超物理，容器注 CUDA_OVERSUBSCRIBE=true，真 OOM 风险归应用。MIG 模式不生效。",
          3, 2, True, line_ref("charts/hami/values.yaml", 814, "deviceMemoryScaling: 1")),
    param("deviceCoreScaling", "1", "chart/nvidia",
          "算力超卖系数（注册核数=100×系数）。>1 允许多个容器的 gpucores 加起来超 100。",
          2, 1, False, line_ref("charts/hami/values.yaml", 818, "deviceCoreScaling: 1")),
    param("nodeSchedulerPolicy", "binpack", "chart/scheduler",
          "节点级策略：binpack 先填满忙节点（省整机），spread 摊开（抗热点）。Pod annotation hami.io/node-scheduler-policy 可覆盖。",
          3, 3, False, line_ref("charts/hami/values.yaml", 77, "nodeSchedulerPolicy: binpack")),
    param("gpuSchedulerPolicy", "spread", "chart/scheduler",
          "节点内选卡策略：spread 摊开 / binpack 填满 / topology-aware 按 NVLink 拓扑。注意默认与节点级相反（节点 binpack、卡 spread）。",
          3, 3, True, line_ref("charts/hami/values.yaml", 80, "gpuSchedulerPolicy: spread")),
    param("schedulerName", "hami-scheduler", "chart",
          "webhook 把 GPU Pod 的 schedulerName 改成它。必须与 kube-scheduler 容器的 profile 名一致，否则 Pod 永远 Pending。",
          3, 2, False, line_ref("charts/hami/values.yaml", 57, 'schedulerName: "hami-scheduler"')),
    param("--force-overwrite-default-scheduler", "true", "scheduler flag",
          "true 时把 default-scheduler 的 GPU Pod 也抢过来。false 则只处理显式写 hami-scheduler 的 Pod——存量集群灰度接入的开关。",
          3, 2, True, line_ref("cmd/scheduler/main.go", 99, "force-overwrite-default-scheduler")),
    param("--node-scheduler-policy", "binpack", "scheduler flag",
          "节点策略命令行默认（chart 会传）。与 Pod annotation 的优先级：annotation > flag。",
          2, 2, False, line_ref("cmd/scheduler/main.go", 82, "node-scheduler-policy")),
    param("--gpu-scheduler-policy", "spread", "scheduler flag",
          "卡策略命令行默认。支持逗号链式（binpack,spread）与 mutex/topology-aware/numa 修饰。",
          2, 2, False, line_ref("cmd/scheduler/main.go", 83, "gpu-scheduler-policy")),
    param("--node-lock-timeout", "5m（HAMI_NODELOCK_EXPIRE）", "scheduler flag",
          "节点锁过期。调小加速死锁恢复但可能抢走还在 Allocate 的锁；调大反之。与 extender httpTimeout 联动。",
          3, 1, True, line_ref("cmd/scheduler/main.go", 97, "node-lock-timeout")),
    param("--node-lock-retry-timeout", "28s", "scheduler flag",
          "PodGroup 成员抢锁失败的重试窗口。0=快速失败。必须小于 KubeSchedulerConfiguration 里 extender 的 httpTimeout。",
          2, 1, True, line_ref("cmd/scheduler/main.go", 98, "node-lock-retry-timeout")),
    param("--extender-bind", "127.0.0.1:9444", "scheduler flag",
          "extender 监听。默认回环是安全设计（/filter /bind 无认证）。kube-scheduler 不在同 Pod 时才改，并自担暴露风险。",
          3, 1, True, line_ref("cmd/scheduler/main.go", 78, "extender-bind")),
    param("--http_bind", "127.0.0.1:8080", "scheduler flag",
          "webhook/refit/探针监听。生产必须改成集群可达（chart 处理），否则 apiserver 回调不通。",
          3, 2, False, line_ref("cmd/scheduler/main.go", 77, "http_bind")),
    param("--leader-elect", "false", "scheduler flag",
          "多副本 HA 必开。不开则每个副本都自认 leader，重复记账/重复注册。",
          3, 2, True, line_ref("cmd/scheduler/main.go", 103, "leader-elect")),
    param("--kube-qps / --kube-burst", "5 / 10（client 默认）", "scheduler flag",
          "对 apiserver 的客户端限流。千节点集群默认值会让 Filter 的 annotation patch 排队，表现为调度延迟。",
          2, 2, False, line_ref("cmd/scheduler/main.go", 92, "kube-qps")),
    param("--node-affinity-score-weight", "0", "scheduler flag",
          "preferred nodeAffinity 加分权重。0=忽略（HAMi 只回一个节点，官方 Score 插件失效）。>30 可压过 GPU 占用分。",
          2, 1, True, line_ref("cmd/scheduler/main.go", 84, "node-affinity-score-weight")),
    param("--taint-toleration-score-weight", "0", "scheduler flag",
          "PreferNoSchedule 污点罚分权重。同上，0=官方 TaintToleration 打分对 HAMi Pod 无效。",
          2, 1, True, line_ref("cmd/scheduler/main.go", 85, "taint-toleration-score-weight")),
    param("gpuCorePolicy", "default", "chart/nvidia",
          "算力 enforcement 策略：default=monitor 动态开关（独占不限）；force=恒限；disable=恒不限。压测要 force 才见真实限额。",
          3, 2, True, line_ref("charts/hami/values.yaml", 836, "gpuCorePolicy: default")),
    param("nvidia.com/priority", "1", "Pod 资源",
          "任务优先级，小=高。影响动态限流开关与低优先级阻塞。webhook 转成 CUDA_TASK_PRIORITY。",
          2, 1, False, line_ref("charts/hami/values.yaml", 806, "nvidia.com/priority")),
    param("limitDelivery", "file", "chart/nvidia",
          "限额交付方式：file=env+只读 /overrideEnv 文件（防 su/sudo/cron 丢 env）；env=仅环境变量。Pod annotation hami.io/limit-delivery 可覆盖。",
          2, 1, True, line_ref("charts/hami/values.yaml", 848, "limitDelivery: file")),
    param("libCudaLogLevel", "1", "chart/nvidia",
          "容器内 libvgpu 日志：0/1 错误、2 警告、3 info、4 debug。排查限额问题调 4，平时 1。",
          1, 2, False, line_ref("charts/hami/values.yaml", 841, "libCudaLogLevel: 1")),
    param("overwriteEnv", "false", "chart",
          "true 时给无 GPU 容器注 NVIDIA_VISIBLE_DEVICES=none（防「蹭卡」）。Pod annotation hami.io/overwrite-env 覆盖。",
          2, 1, True, line_ref("charts/hami/values.yaml", 73, 'overwriteEnv: "false"')),
    param("nvidia.com/vgpu-mode", "无（默认 hami-core）", "Pod annotation",
          "选择隔离引擎：hami-core（软限）/ mig（硬切分）。MIG 需要 device-plugin operatingmode=mig + profile 白名单。",
          3, 1, True, line_ref("pkg/device/nvidia/device.go", 56, "AllocateMode")),
    param("nvidia.com/use-gpuuuid", "无", "Pod annotation",
          "指定只用某些物理 UUID（白名单）。与 nouse-gpuuuid 互斥语义。这是「钦点卡」的合法通道（伪造分配 annotation 会被拒）。",
          2, 1, False, line_ref("pkg/device/nvidia/device.go", 53, "GPUUseUUID")),
    param("hami.io/node-scheduler-policy", "继承 flag", "Pod annotation",
          "单 Pod 覆盖节点策略。非法值 webhook 直接 Denied（#2767：以前静默忽略导致打包异常）。",
          2, 2, False, line_ref("pkg/util/types.go", 96, "node-scheduler-policy")),
    param("hami.io/gpu-scheduler-policy", "继承 flag", "Pod annotation",
          "单 Pod 覆盖卡策略，支持链式与 numa/mutex/topology-aware。",
          2, 2, False, line_ref("pkg/util/types.go", 98, "gpu-scheduler-policy")),
    param("--metrics-bind-address", ":9395", "scheduler flag",
          "scheduler Prometheus 端口。monitor 是 :9394，别抓错。",
          1, 2, False, line_ref("cmd/scheduler/main.go", 86, "metrics-bind-address")),
    param("enableNumaTopology", "false", "chart/nvidia",
          "向 kubelet TopologyManager 上报 GPU NUMA 节点。开了会改变 single-numa-node 策略下的 Pod 准入结果——默认关是保守选择。",
          2, 1, True, line_ref("charts/hami/values.yaml", 826, "enableNumaTopology: false")),
    param("--profiling", "false", "scheduler flag",
          "pprof 开关。地址默认回环，用 kubectl port-forward 访问。生产常关。",
          1, 1, False, line_ref("cmd/scheduler/main.go", 95, "profiling")),
]

# 全量 flag 表（脚本抓取）
ALL_FLAGS = [dict(n=x["n"], kind=x["kind"], d=x["d"], c="scheduler", loc=x["loc"]) for x in FACTS["schedulerFlags"]]

# ============================================================
# 术语表
# ============================================================
GLOSSARY = [
    dict(en="HAMi", cn="异构算力虚拟化中间件", x="Heterogeneous AI Computing Virtualization Middleware。CNCF 项目，前身为 k8s-vGPU-scheduler。"),
    dict(en="vGPU", cn="虚拟 GPU", x="HAMi 语境=一张物理卡上的一个「份额」（显存+算力配额），不是 NVIDIA vGPU 产品（那是 GRID 授权虚拟化）。"),
    dict(en="Scheduler Extender", cn="调度器扩展器", x="kube-scheduler 的官方 HTTP 扩展点：Filter/Bind/Prioritize/Preempt 回调。HAMi 实现前三者。"),
    dict(en="MutatingAdmissionWebhook", cn="变更准入 webhook", x="apiserver 在对象持久化前回调的 HTTPS 钩子，可改写（JSONPatch）或拒绝对象。"),
    dict(en="Device Plugin", cn="设备插件", x="kubelet 的 gRPC 扩展点（v1beta1）：ListAndWatch 上报设备、Allocate 返回容器运行时配置。"),
    dict(en="LD_PRELOAD / ld.so.preload", cn="动态库预加载", x="让 ld.so 先加载指定库从而抢占符号。文件版（/etc/ld.so.preload）不受环境变量清洗影响。"),
    dict(en="dlsym / dlvsym", cn="运行时符号查找", x="dlopen 后按名取函数指针。dlvsym 带 glibc 版本。HAMi-core 连这两个函数本身也劫持。"),
    dict(en="CUDA Driver API", cn="CUDA 驱动层 API", x="cu* 前缀（cuMemAlloc_v2/cuLaunchKernel），libcuda.so 导出。Runtime API（cudaMalloc）最终也落到这层，所以劫持驱动层=全覆盖。"),
    dict(en="NVML", cn="NVIDIA 管理库", x="nvidia-smi 背后的查询库：利用率/显存/温度。HAMi-core 用它做利用率反馈，也劫持它改容器内视图。"),
    dict(en="SM", cn="流式多处理器", x="Streaming Multiprocessor，GPU 的计算单元。gpucores 百分比限的是「提交速率≈利用率」，不是物理 SM 划分。"),
    dict(en="MIG", cn="多实例 GPU", x="Multi-Instance GPU。A100/H100 等把一卡硬切成最多 7 个隔离实例（独立显存/SM）。HAMi 的 mig 模式动态创建/回收 GI/CI。"),
    dict(en="MPS", cn="多进程服务", x="Multi-Process Service。NVIDIA 的进程级共享方案。HAMi 的 mps-v3 模式走另一条 enforcement 路线。"),
    dict(en="binpack / spread", cn="装箱 / 摊开", x="binpack 优先填满已用节点/卡（利于空出整机）；spread 优先空闲（利于抗热点）。HAMi 节点级默认 binpack、卡级默认 spread。"),
    dict(en="annotation", cn="注解", x="K8s 对象上的任意 key-value 元数据。HAMi 的全部持久化状态都是 annotation。"),
    dict(en="informer", cn="事件缓存器", x="client-go 的 list-watch 本地缓存+事件回调。HAMi 的库存/记账全靠它驱动，读零 RTT。"),
    dict(en="乐观并发 / resourceVersion", cn="Optimistic Concurrency", x="写时带上读到的版本号，apiserver 版本不符即拒绝。HAMi 节点锁用它防双写。"),
    dict(en="Token Bucket", cn="令牌桶", x="以令牌计量消费的限流器。HAMi 用「线程数」计价、NVML 利用率反馈补币，桶负则 launch 自旋等待。"),
    dict(en="CAS", cn="比较并交换", x="Compare-And-Swap 原子指令。宏 CAS 展开为 __sync_bool_compare_and_swap（x86: lock cmpxchg）。"),
    dict(en="OOM", cn="显存耗尽", x="Out Of Memory。HAMi 限额触发的是 CUDA_ERROR_OUT_OF_MEMORY 返回码，不是进程 kill。"),
    dict(en="ResourceQuota", cn="资源配额", x="namespace 级总量限制。HAMi 把扩展资源名（gpumem/gpucores）纳入配额，webhook 准入期校验。"),
    dict(en="PodGroup / Gang", cn="组调度", x="一组 Pod 要么全调度要么全等待。HAMi 用 scheduling.x-k8s.io/pod-group label 识别，节点锁重试窗口为其服务。"),
    dict(en="NUMA", cn="非一致内存访问", x="CPU/设备的内存亲和域。GPU 跨 NUMA 访问 PCIe 带宽受损，HAMi 支持 numa 策略与 TopologyManager 对齐。"),
    dict(en="SuperPod / 拓扑层级", cn="超节点", x="NVLink 互联域。hami.io/superpodid/rackid label 描述层级，topology-tier-labels 建模，同任务收敛到同域。"),
    dict(en="traceparent", cn="链路追踪上下文", x="W3C Trace Context header。HAMi 把它写进 pod annotation，让 Filter→Bind→Allocate 跨组件串成一条 trace。"),
    dict(en="SubjectAccessReview", cn="权限审查", x="问 apiserver「某用户能否做某操作」。HAMi 用它验证改分配 annotation 的调用者有 node patch 权限。"),
    dict(en="extender httpTimeout", cn="扩展器超时", x="KubeSchedulerConfiguration 里 extenders 的调用超时。必须大于 node-lock-retry-timeout，否则重试被掐断。"),
]

# ============================================================
# 自检清单
# ============================================================
def ck(i, c, loc, n):
    return dict(i=i, c=c, loc=loc, n=n)

CHECKLIST = [
    ck("hami-scheduler Pod 内含 kube-scheduler 容器，extender 走回环", "源码支撑", R("extenderRouter"), "flag 帮助文本明说 called by the kube-scheduler container in this pod"),
    ck("Filter 只返回一个节点，官方 Score 插件对 HAMi Pod 失效", "源码支撑", line_ref("pkg/scheduler/scheduler.go", 2111, "NodeNames: &[]string{m.NodeID}"), "res 构造只放 m.NodeID"),
    ck("Filter 阶段即写预留 annotation（extender 无 Unreserve）", "源码支撑", R("Filter"), "PatchPodAnnotations 在返回前执行；失败回滚记账"),
    ck("创建时带 scheduler-owned annotation 直接 Denied", "源码支撑", R("schedulerOwnedAnnotation"), "webhook.Handle 在 scheduler 分支之前检查"),
    ck("UPDATE 改分配 annotation 需 node patch 权限（SAR）", "源码支撑", R("canWriteNodes"), "SubjectAccessReviews().Create patch nodes"),
    ck("节点锁=annotation+resourceVersion 乐观并发，5m 过期", "源码支撑", R("setNodeLockLocked"), "patchData 含 resourceVersion；NodeLockTimeout=5m"),
    ck("kubelet Allocate 不带 Pod 身份，plugin 读节点锁反查", "源码支撑", R("GetPendingPod"), "GetAllocatePodByNode 解析锁值取 ns/name"),
    ck("只写 gpumem 自动补 gpu:1；要卡不要显存自动补 cores:100", "源码支撑", R("defaultExclusiveCoreIfNeeded"), "mutateContainerResource + defaultExclusiveCoreIfNeeded"),
    ck("整卡分配自动注 CUDA_DISABLE_CONTROL=true 且不挂 preload", "源码支撑", R("envDisableControl"), "wholeGPUDisableHAMiCoreAllowed 分支"),
    ck("显存限额经 CUDA_DEVICE_MEMORY_LIMIT_* 注入，C 侧解析", "源码支撑", R("do_init_device_memory_limits"), "env_name 拼接 _%d 后缀"),
    ck("cuMemAlloc 超限返回 CUDA_ERROR_OUT_OF_MEMORY，不 kill 进程", "源码支撑", R("oom_check"), "reserve_device_memory_impl 返回 OOM 码"),
    ck("算力限流=launch 入口令牌桶+NVML 利用率反馈闭环", "源码支撑", R("utilization_watcher"), "delta/change_token 按 userutil 增减"),
    ck("gpucores 0/100 不限速；default 策略有邻居才 enforcement", "源码支撑", R("rate_limiter"), "cached_sm_limit>=100||==0 快速出口；CheckPriority"),
    ck("watcher 有限额 120ms、全 unlimited 1s；等令牌自旋 10ms", "源码支撑", R("g_wait"), "g_wait/g_idle_wait/g_cycle 常量"),
    ck("CAS 宏展开为 __sync_bool_compare_and_swap", "源码支撑", line_ref("libvgpu/src/multiprocess/multiprocess_utilization_watcher.h", 3, "__sync_bool_compare_and_swap"), "宏定义原文"),
    ck("ld.so.preload 由 init 脚本生成，指向实际挂载路径", "源码支撑", R("vgpuInitPreload"), "printf '%s/libvgpu.so' > ld.so.preload"),
    ck("dlsym 劫持用 dlvsym 多 glibc 版本探测真函数", "源码支撑", R("initialize_dlsym"), "GLIBC_2.2.5/2.17 版本表"),
    ck("注册表新格式 JSON、旧格式逗号串，解码器双兼容", "源码支撑", R("UnMarshalNodeDevices"), "MarshalNodeDevices json.Marshal；EncodeNodeDevices 逗号"),
    ck("注册/健康推送内容不变则跳过（写去重）", "源码支撑", R("RegisterInAnnotation"), "deviceCache 比对；ListAndWatch maps.Equal"),
    ck("每节点一 goroutine 并行打分，DeepCopy 隔离", "源码支撑", R("calcScoreWithOptions"), "wg.Add(1); go func(nodeID, node)"),
    ck("节点默认 binpack、卡默认 spread", "源码支撑", line_ref("charts/hami/values.yaml", 77, "nodeSchedulerPolicy: binpack"), "values.yaml 两处默认"),
    ck("deviceSplitCount 默认 10（代码兜底也是 10）", "源码支撑", R("deviceSplitCountDefault"), "register.go uint(10) 兜底"),
    ck("memoryFactor 默认 1；gpumem-percentage 0 视为未设", "源码支撑", R("GenerateResourceRequests"), "mempnums>0 才生效；factor=max(config,1)"),
    ck("init 容器按峰值、sidecar 按并发计占用", "源码支撑", line_ref("pkg/scheduler/webhook.go", 472, "max(initPeakMemoryReq"), "podDeviceRequestTotal 取 max"),
    ck("Filter 失败/调度放弃的预留由 informer 更新释放（#3484）", "源码支撑", line_ref("pkg/scheduler/scheduler.go", 433, "releaseOnSchedulingFailureLocked"), "onUpdatePod 分支"),
    ck("Terminating Pod 仍占额度直到删净", "注释说明", line_ref("pkg/scheduler/scheduler.go", 345, "terminating pod still holds"), "注释原话 a terminating pod still holds its devices"),
    ck("请求体 Pod 是输入不是证据（extender 无认证）", "注释说明", line_ref("pkg/scheduler/scheduler.go", 1890, "input, not evidence"), "authoritativePod 注释原话"),
    ck("按线程数计费防大 GEMM 漏限", "注释说明", line_ref("libvgpu/src/multiprocess/multiprocess_utilization_watcher.c", 46, "Charge by thread count"), "rate_limiter 注释原话"),
    ck("两组路由拆分是安全边界设计", "推断", R("clusterRouter"), "由回环默认+无认证注释推出，源码未明说「安全」二字"),
    ck("to-allocate/allocated 双 key 为发货进度与记账事实分离", "推断", R("PatchAnnotations"), "由擦除行为与重建路径推出"),
    ck("账本用文件 mmap 便于宿主机侧 monitor 直读", "推断", R("try_create_shrreg"), "由 monitor 读同路径文件推出"),
    ck("CUDA_OVERSUBSCRIBE 在 HAMi-core 当前 commit 的消费点", "未确认", "libvgpu f0288c0", "Go 侧注入已确认；C 侧 getenv 未检索到该变量，可能经其他机制消费或已重构"),
    ck("CUDA_DISABLE_CONTROL 在 C 侧的读取点", "未确认", "libvgpu f0288c0", "Go 侧靠不挂 preload 实现绕过；C 侧未见同名 getenv"),
    ck("remoteGPUmonitor 的内部协议细节", "未确认", "cmd/remoteGPUmonitor", "本课程未展开 remotegpu/lupine 子系统"),
    ck("MPS v3 模式的 enforcement 细节", "未确认", "pkg/device-plugin/.../mpsv3.go", "本课程聚焦 hami-core 与 mig 主线，MPS 未逐行核对"),
]

# ============================================================
# 装配
# ============================================================
DATA = dict(
    meta=dict(
        repo="~/git/HAMi", version=M["version"],
        head=M["head"].split()[0][:9], date=M["head"].split()[1],
        coreHead=M["coreHead"][:9],
        goFiles=M["goFiles"], goLoc=M["goLoc"], cFiles=M["cFiles"], cLoc=M["cLoc"],
        vendors=M["vendors"], vendorCount=len(M["vendors"]),
        symbolCount=len(FACTS["symbols"]), flagCount=len(ALL_FLAGS),
        paramCount=len(PARAMS), stepCount=len(STEPS),
        structCount=len(FACTS["structs"]), annoCount=len(FACTS["annotations"]),
    ),
    modules=MODULES,
    steps=STEPS,
    structs=[dict(type=s["type"], loc=s["loc"], fields=s["fields"],
                  note=STRUCT_NOTES.get(s["type"], "")) for s in FACTS["structs"]] if False else [],
    annotations=FACTS["annotations"],
    params=PARAMS,
    criteria=CRITERIA,
    allFlags=ALL_FLAGS,
    values=FACTS["values"],
    glossary=GLOSSARY,
    checklist=CHECKLIST,
    cGetenv=FACTS["cGetenv"],
)

STRUCT_NOTES = {
    "Scheduler": "调度器本体：三本账（node/pod/quota）+ 两把锁（lock 读写锁护缓存、allocLock 串行化预留变更）+ 一组「写后读」防回灌缓存（filterWrites/refitWrites）。",
    "DeviceUsage": "一张卡在打分视图里的「活账本」：Used/Usedmem/Usedcores 随模拟分配增长，Total* 来自注册表。",
    "DeviceInfo": "注册表里的一张卡（不可变快照）：Count=切分份数，Devmem/Devcore=可分配总量，Mode=hami-core/mig/mps-v3。",
    "ContainerDevice": "一个容器拿到的一张卡：UUID+显存+算力。Slots 用于 init 折叠后的并发计数。",
    "ContainerDeviceRequest": "一个容器对某厂商的请求：Nums 份数、Memreq MiB、MemPercentagereq 百分比（101=未设哨兵）、Coresreq 0-100。",
    "PodInfo": "已分配 Pod 的缓存条目：嵌入原 Pod + 落点 NodeID + 折叠后/原始两份设备账。",
    "NodeUsage": "一个节点的打分视图：原 Node + 注册快照 + 设备活账列表。",
    "NvidiaConfig": "NVIDIA 后端全部旋钮：资源名四件套 + 默认值三件套 + 缩放/超卖 + MIG 白名单 + 限额交付方式。",
}
DATA["structs"] = [dict(type=s["type"], loc=s["loc"], fields=s["fields"],
                        note=STRUCT_NOTES.get(s["type"], "")) for s in FACTS["structs"]]

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as fp:
    fp.write("window.HAMI = ")
    json.dump(DATA, fp, ensure_ascii=False, separators=(",", ":"))
    fp.write(";\n")
print(f"data.js written: {len(MODULES)} modules, {len(STEPS)} steps, "
      f"{len(PARAMS)} curated params, {len(ALL_FLAGS)} flags, "
      f"{len(DATA['structs'])} structs, {len(GLOSSARY)} glossary, {len(CHECKLIST)} checklist")