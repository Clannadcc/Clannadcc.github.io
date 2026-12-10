# -*- coding: utf-8 -*-
"""KubeVirt 讲义的人工撰写内容层。

分工：
  本文件  = 讲什么、怎么讲（人工撰写，含判断与类比）
  scan_*.py = 结构性事实（路径、行号、默认值、数量，脚本生成）
  build_data.py = 装配 + 逐条校验引用，对不上就构建失败

所有 loc 字段都写 `路径:符号名` 形式，由 kv_refs 在构建时解析成行号。
不写死行号，是因为行号会随 commit 漂移；符号名稳定得多。
只有必须指向某一行原文时，才用 `路径:行号` 形式并附 must 子串。
"""

# ---------------------------------------------------------------- 元信息
META = {
    "repo": "kubevirt/kubevirt",
    "branch": "main",
    "goNote": "本仓库以 Go 为主，另有少量 C（libvirt 绑定）与 Shell（构建脚本）",
}

# ---------------------------------------------------------------- 侧栏分区
SECTIONS = [
    ("p0", "00", "全景与读法", "开始"),
    ("m1", "01", "架构与进程模型", "分层"),
    ("m2", "02", "主流程：一次 apply", None),
    ("m3", "03", "存储与配置层", None),
    ("m4", "04", "协议栈与准入", "深入"),
    ("m5", "05", "执行引擎：libvirt", None),
    ("m6", "06", "高性能路径", None),
    ("m7", "07", "资源控制", None),
    ("m8", "08", "CLI 与运维", None),
    ("m9", "09", "构建与调试", None),
    ("p10", "10", "数据结构浏览器", "工具"),
    ("p11", "11", "参数手册", None),
    ("p12", "12", "特性开关", None),
    ("p13", "13", "术语表", None),
    ("p14", "14", "自检清单", None),
]

# ---------------------------------------------------------------- 术语表
GLOSSARY = [
    ("VMI", "VirtualMachineInstance", "一次虚拟机运行实例。跟 Pod 同级，是 K8s 对象，不是进程。删掉就没了。"),
    ("VM", "VirtualMachine", "虚拟机的「定义」。它管启停策略、模板，自己不运行。VM 会派生出 VMI。"),
    ("virt-api", "API 服务", "kubevirt 的 admission webhook 与 subresource 提供者。跑在控制面，副本数 2。"),
    ("virt-controller", "集群级控制器", "把 VMI 翻译成 Pod 的调度意图。跑在控制面，选主后单实例工作。"),
    ("virt-handler", "节点代理", "每节点一个 DaemonSet，HostPID=true。它把 VMI 变成该节点上的 libvirt domain。"),
    ("virt-launcher", "单 VM 的沙箱进程", "每个 VMI 一个 Pod，Pod 里只有一个 compute 容器，里面跑 virt-launcher。"),
    ("virt-operator", "安装与升级器", "装 CRD、装组件、管升级顺序。跑在控制面。"),
    ("virtctl", "命令行客户端", "console / ssh / migrate / image-upload 等子命令，走 subresource 到 virt-api。"),
    ("domain", "libvirt 域", "libvirt 对「一台虚拟机」的称呼。kubevirt 把 VMI spec 翻译成 domain XML。"),
    ("libvirt", "虚拟化管理库", "管理 QEMU 进程的中间层。它持有 QMP 连接，kubevirt 不直接跟 QEMU 说话。"),
    ("QMP", "QEMU Monitor Protocol", "JSON over unix socket。libvirt 用它控制 QEMU。"),
    ("Informer", "本地缓存 + 事件源", "client-go 的机制：先 list 全量，再 watch 增量，维护一份本地缓存，事件推给 handler。"),
    ("workqueue", "限速工作队列", "Informer 事件投进队列，worker 从队列取 key 处理。同 key 自动去重，失败按指数退避重试。"),
    ("expectations", "期望计数", "控制器写了一个对象后，先记「我期望看到 N 个变化」，避免自己的写还没被 watch 到就重复写。"),
    ("subresource", "子资源", "形如 /vmi/name/console 的 HTTP 路径，走 apiserver 的代理转发到 virt-api。"),
    ("admission webhook", "准入回调", "apiserver 在写 etcd 前回调外部 HTTP 服务。mutating 改对象，validating 只说行不行。"),
    ("feature gate", "特性开关", "Go 没有 #ifdef 的等价物：两份代码都编译进二进制，运行时查 bool 决定走哪条。"),
    ("DataVolume", "CDI 的数据卷", "CDI 项目提供的对象，负责把镜像导入 PVC。kubevirt 等它 ready 才建 Pod。"),
    ("PVC", "PersistentVolumeClaim", "存储声明。VM 的磁盘最终落到实处就是一个 PVC。"),
    ("WaitForFirstConsumer", "延迟绑定", "StorageClass 的绑定模式：PVC 要等到有 Pod 用它才真正绑定到节点。kubevirt 为此会先建一个临时 Pod。"),
    ("memory overhead", "内存开销", "QEMU 进程自身与虚拟化开销占的内存。kubevirt 显式算出来加到 Pod request 上，否则节点会 OOM。"),
    ("compute 容器", "compute container", "virt-launcher Pod 里的主容器名。查 Pod 时按这个名字找镜像版本。"),
    ("migration", "热迁移", "把运行中的 domain 从一台节点搬到另一台。源端和目标端各有一个 virt-launcher。"),
    ("hotplug", "热插拔", "运行中增删磁盘/网卡。kubevirt 用额外的 attachment pod 做这件事。"),
    ("QoS", "服务质量等级", "K8s 按 request/limit 是否相等把 Pod 分 Guaranteed / Burstable / BestEffort。VM 的 QoS 由 launcher Pod 决定。"),
    ("cgroup", "控制组", "内核的资源隔离机制。virt-handler 用它把 VM 的内存/CPU 约束到 domain 上。"),
    ("vhost-net", "内核态 virtio 后端", "把 virtio 的数据面从用户态 QEMU 挪到内核，减少一次拷贝与上下文切换。"),
    ("SR-IOV", "单根 IO 虚拟化", "网卡硬件分 VF，直通给 VM，绕过软件交换。"),
    ("virtiofs", "共享文件系统", "用 virtio 通道把宿主目录给 guest 用。kubevirt 用它挂 ConfigMap/Secret。"),
    ("SEV/TDX", "内存加密", "AMD SEV 与 Intel TDX，让宿主机也看不到 guest 内存。kubevirt 通过 launchSecurity 配。"),
]

# ---------------------------------------------------------------- 筛选标准
CRITERIA = [
    ("影响大", "直接决定资源分配（CPU/内存/磁盘）、决定主流程走向、或决定 VM 能不能起来。改错了会直接故障，不是变慢。"),
    ("常调", "排查问题时高频改动的日志、超时、并发、周期类参数。这类参数不改不会坏，但改了能定位问题。"),
    ("易误解", "看着像 A 实际是 B。典型三种：指针类型默认值不在 defaults.go；布尔默认 false 必须显式开；同名参数在不同组件里语义不同。"),
]

# ---------------------------------------------------------------- 九个模块
MODULES = []

# ================================================================ m1 架构
MODULES.append({
    "id": "m1",
    "nav": "架构与进程模型",
    "tag": "ARCHITECTURE",
    "title": "五个进程，各自只管一段",
    "lead": "KubeVirt 不是「一个跑虚拟机的程序」。它是五个独立二进制，靠 K8s 的对象做通信总线，"
            "把「一台虚拟机」这件古老的事拆成控制面编排 + 节点执行两层。",
    "analogy": "想成一家连锁酒店。virt-operator 是加盟部（负责把酒店建起来、装修、换代）；"
               "virt-controller 是前台排房（只决定「这位客人住哪间、需要什么配置的房」，不碰房间）；"
               "virt-handler 是楼层主管（每层一个，只对自己楼层负责，检查房间是否按排房单布置）；"
               "virt-launcher 是每间房配的专职管家（客人住进来这段时间只服务这一位，客人走了就撤）；"
               "virt-api 是门口那道登记闸机（所有进门请求先经过它改写与校验）。"
               "关键点：前台排房时并不知道房间真实样子，它只往系统里写一张「排房单」（Pod），"
               "楼层主管看到单子才去动手。",
    "def": "KubeVirt 扩展了 Kubernetes 的 API：把 VirtualMachineInstance（VMI）注册成 CRD，"
           "于是「一台虚拟机」成为一个 K8s 原生对象，能享受 etcd 持久化、watch、RBAC、"
           "resourceQuota、admission 等一整套机制。真正干虚拟化的只有 virt-launcher 一个进程，"
           "它跑在每台 VM 专属的 Pod 里，通过 libvirt 管一个 QEMU 进程。"
           "其余四个进程都是在「让 K8s 的调度与生命周期机制适配虚拟机」这件事上分工。",
    "purpose": [
        ("t", "为什么不让一个进程全干了"),
        ("x", "因为「虚拟机跑在哪台机器上」这个决定，必须由 K8s 调度器做。调度器只认 Pod。"
              "所以 KubeVirt 必须把自己的意图表达成 Pod，才能借到调度、亲和性、污点容忍、"
              "资源配额这一整套能力。这就强行分出了「表达意图的进程」（virt-controller）"
              "和「在节点上执行的进程」（virt-handler / virt-launcher）。"),
        ("t", "为什么要拆成 handler 和 launcher 两层"),
        ("x", "virt-handler 是节点级的、常驻的、需要 host 权限的（HostPID=true，要操作 cgroup、"
              "挂载、网络）。virt-launcher 是单 VM 级的、可随时被杀的、跑在 Pod 沙箱里的。"
              "把「需要特权的部分」和「跟着 VM 生死的部分」分开，才能做到："
              "launcher 崩了只影响一台 VM，handler 还活着能收拾残局。"),
        ("t", "为什么 virt-api 必须存在"),
        ("x", "K8s 的 CRD 只提供 CRUD。但 virtctl console 要一条 WebSocket、"
              "image-upload 要流式上传、migrate 要触发动作——这些都不是 CRUD。"
              "KubeVirt 用 subresource 机制解决：apiserver 把 /vmi/x/console 这类请求"
              "代理转发到 virt-api，由它实现真正的协议。"),
    ],
    "files": [
        ("cmd/virt-launcher/virt-launcher.go:main", "唯一真正操作虚拟化的进程。489 行，main 在 349 行。启动顺序：SetupLibvirt → StartVirtqemud → StartVirtlog → NewLibvirtDomainManager → gRPC 服务。"),
        ("cmd/virt-handler/virt-handler.go:main", "节点代理。765 行，是五个入口里最厚的——因为它要管 cgroup、网络、热插拔、迁移代理、心跳、metrics 一堆节点级事务。"),
        ("cmd/virt-controller/virt-controller.go:main", "25 行。自己什么都不做，只是转调 pkg/virt-controller/watch/application.go，真正的 flag 与控制器装配都在那里。"),
        ("cmd/virt-api/virt-api.go:main", "30 行。同样极薄，转调 pkg/virt-api/api.go（其中 flag 注册在 1330 行起）。"),
        ("cmd/virt-operator/virt-operator.go:main", "25 行。转调 pkg/virt-operator/application.go。"),
        ("pkg/virt-controller/watch/application.go:Run", "控制面装配体。所有控制器的线程数、QPS、限流、选主都在这里配，flag 从 1076 行起密集注册。Run() 就是拉起十来个控制器 goroutine 的地方。"),
        ("pkg/virt-operator/resource/generate/components/daemonsets.go:NewHandlerDaemonSet", "virt-handler 的 DaemonSet 定义。135 行有 pod.HostPID = true —— 这是它能操作节点级资源的前提。"),
        ("pkg/virt-operator/resource/generate/components/deployments.go:NewApiServerDeployment", "virt-api 的 Deployment：副本数 2、反亲和到不同主机。virt-controller 的对应函数是 NewControllerDeployment。"),
    ],
    "params": [
        ("vmi-controller-threads", "10", "pkg/virt-controller/watch/application.go:vmi-controller-threads",
         "处理 VMI 的 worker 数。是唯一默认值不为 3 的控制器——因为 VMI 数量远多于其他对象。"),
        ("node-controller-threads", "3", "pkg/virt-controller/watch/application.go:node-controller-threads",
         "其余控制器默认 3。改大只对超大规模集群有意义，改大不解决单个 VMI 卡住的问题。"),
        ("watchdog-timeout", "30s", "cmd/virt-handler/virt-handler.go:watchdog-timeout",
         "handler 判定 launcher 无响应的超时。太短会误判健康的慢启动 VM。"),
        ("max-devices", "1000", "cmd/virt-handler/virt-handler.go:max-devices",
         "单节点允许的最大设备数上限。SR-IOV 场景容易撞到。"),
        ("max-metric-requests", "3", "cmd/virt-handler/virt-handler.go:max-metric-requests",
         "metrics 端点的并发上限。注意名字叫 metric，卡的是 /metrics 抓取并发。"),
        ("domain-resync-period-seconds", "300", "cmd/virt-handler/virt-handler.go:domain-resync-period-seconds",
         "全量对账 domain 状态的周期。这是「事件丢了也能自愈」的兜底。"),
    ],
    "flow": [
        "virt-operator 启动 → 装 CRD → 装 virt-api / virt-controller / virt-handler → 全部就绪后置 KubeVirt CR 状态为 Deployed。",
        "virt-controller 起 10 个 VMI worker，每个 worker 是 `for c.Execute() {}` 的死循环，从 workqueue 取 key。",
        "virt-handler 以 DaemonSet 形态每节点一个，HostPID=true，通过 host 上的 unix socket 与同节点的 virt-launcher 通信。",
        "每个 VMI 对应一个 Pod，Pod 里只有一个 compute 容器，容器里跑 virt-launcher-monitor → virt-launcher → libvirt → QEMU。",
        "virt-launcher 建立 gRPC 服务端，监听 launcher-sock；virt-handler 作为客户端连它。方向是 handler 主动连 launcher。",
        "所有跨进程状态同步都走 K8s 对象：handler 改 VMI.Status，controller 读 VMI.Status；两者不直接对话。",
    ],
    "why": [
        ("t", "状态为什么必须写回 K8s 对象，而不是进程间传递"),
        ("x", "因为任一进程都可能重启。把状态放在 etcd 里，新起来的进程读一遍就能恢复；"
              "放在内存或管道里，进程一死就丢。代价是每次同步都要经 apiserver，延迟从微秒变成毫秒——"
              "这也是为什么 KubeVirt 的「启动一台 VM」是秒级而不是毫秒级。"),
        ("t", "为什么 virt-controller 要选主，virt-api 不选"),
        ("x", "控制器的工作是「比对期望与实际然后写回」，多个实例同时干会互相覆盖，所以必须选主；"
              "virt-api 是无状态的 HTTP 服务，多副本靠 Service 负载均衡即可，选主反而浪费。"
              "源码里 virt-controller 有 leaderElector 与 Lease 锁，virt-api 没有。"),
        ("t", "为什么 launcher 的 gRPC 是 handler 主动连，而不是 launcher 连 handler"),
        ("x", "launcher 的生命周期跟着 VM，随时可能被杀；handler 是常驻的。让短命的连长寿的，"
              "server 端（launcher）在 Pod 内监听固定的 unix socket 路径，client 端（handler）"
              "按 podUID 拼出路径去连。这样 launcher 重启后 handler 重连即可，不需要 launcher 知道 handler 在哪。"),
    ],
    "pitfalls": [
        ("把 VMI 当成「虚拟机进程」", "VMI 是 K8s 对象（一条 etcd 记录）。虚拟机进程是 QEMU，它由 virt-launcher 拉起，"
                                  "而 virt-launcher 在 Pod 里。三层东西，排障时看的层次完全不同。",
         "staging/src/kubevirt.io/api/core/v1/types.go:VirtualMachineInstanceSpec"),
        ("以为 virt-handler 会直接调 libvirt", "不会。handler 只通过 gRPC 让 launcher 去做。"
                                          "handler 里没有 libvirt 连接，所以 handler 日志里看不到 domain XML。",
         "pkg/virt-handler/vm.go:syncVirtualMachine"),
        ("以为 launcher 崩了 VM 就没了", "launcher 崩了 VM 确实挂了，但 handler 会发现 domain 处于异常状态，"
                                    "按 VMI 的期望重新拉起——只要 VMI 对象还在。VMI 对象被删才是真的终结。",
         "pkg/virt-handler/vm.go:sync"),
    ],
})

# ================================================================ m2 主流程（最深）
MODULES.append({
    "id": "m2",
    "nav": "主流程：一次 apply",
    "tag": "MAIN FLOW",
    "title": "从 kubectl apply 到 QEMU 起来，13 段接力",
    "lead": "这是全站篇幅最长的一节，因为它回答的是最实际的问题：VM 起不来，卡在哪？"
            "下面按真实执行顺序拆成 13 段，每段都给出「谁在做、在哪一行、卡住时你会看到什么」。"
            "其中第 6 段（Pod 创建前的闸门）是最容易卡住的地方，单独展开。",
    "analogy": "把整个过程想成「寄一件易碎品」。你先填单子（apply），前台核对并补全必填项（admission），"
               "单子入档案库（etcd），仓库管理员被通知有新单（informer 入队），他按顺序处理（worker），"
               "处理时逐条检查「包装合格吗、收件地址确认了吗、有没有别的单抢同一件货」（闸门），"
               "检查通过才生成装箱单（Pod 模板），交给本地快递点（调度 + kubelet），"
               "本地站点按装箱单实际打包（virt-launcher 建 domain），最后封箱发出（QEMU 启动），"
               "运单状态回传给你（status 回写）。任何一步检查不过，包裹就停在原地等，而不会报错丢弃——"
               "这就是为什么你看到的常常是「一直 Pending」而不是「失败」。",
    "def": "一次 VMI 创建在 KubeVirt 里经过三个信任域：控制面（virt-api 改写 + etcd 落盘 + virt-controller 决策）、"
           "K8s 本体（scheduler 选节点 + kubelet 起 Pod）、节点侧（virt-handler 编排 + virt-launcher 执行）。"
           "跨越信任域的唯一手段是写 K8s 对象，因此每一步都可以在 `kubectl get/describe` 里看到痕迹。"
           "整条链路共 13 个可观察阶段，其中 4 个是「显式延迟」型闸门，卡住时只写事件不报错。",
    "purpose": [
        ("t", "为什么要分 13 段而不是「创建→运行」两步"),
        ("x", "因为每段的失败模式完全不同，排查入口也不同。第 2 段失败是 webhook 拒了（看 apiserver 事件）；"
              "第 6 段失败是一直 Pending（看 VMI conditions）；第 9 段失败是 gRPC 连不上（看 handler 日志）；"
              "第 12 段失败才轮到 QEMU（看 launcher 日志与 domain XML）。把段分清楚，才知道该看谁的日志。"),
        ("t", "为什么大部分闸门选择「延迟」而不是「失败」"),
        ("x", "因为绝大多数等待条件是暂时的：PVC 正在绑定、DataVolume 正在导入、拓扑提示正在计算。"
              "报错会让用户以为配置错了；延迟则让 VMI 自然停在 Pending，条件满足后自动继续。"
              "代价是用户必须学会看 conditions 而不是看 phase。"),
        ("t", "为什么 virt-controller 不直接把 VMI 变成 QEMU 进程"),
        ("x", "因为它跑在控制面，可能跟目标 VM 不在同一台机器，也没有 host 权限。"
              "它只能写一个 Pod 表达「我要这样的资源」，让 K8s 调度器决定放哪，"
              "再由那台机器上的 handler/launcher 落地。这是 K8s 的控制器模式强加的约束，也是它能复用调度能力的原因。"),
    ],
    "files": [
        ("pkg/virt-controller/watch/vmi/vmi.go:execute", "单个 VMI 的处理入口。先查缓存、校验 API 版本注解、等三重 expectations，再调 sync 与 updateStatus。"),
        ("pkg/virt-controller/watch/vmi/lifecycle.go:sync", "决策主体。Pod 不存在则走「创建」分支（含 15 个提前返回点），Pod 已存在则走「同步」分支。"),
        ("pkg/virt-controller/watch/vmi/lifecycle.go:updateStatus", "把 Pod 状态、DataVolume 状态、迁移状态折算成 VMI.Status 与 Conditions。用户看到的 Pending/Scheduling/Running 在这里产生。"),
        ("pkg/virt-controller/services/template.go:RenderLaunchManifest", "把 VMI spec 渲染成 Pod。先算 memory overhead，再调 renderLaunchManifest 拼容器、卷、命令参数。"),
        ("pkg/virt-handler/vm.go:sync", "节点侧的决策主体。用 shouldShutdown / shouldDelete / shouldUpdate 三个布尔把状态机摊平成 switch。"),
        ("pkg/virt-handler/vm.go:processVmUpdate", "真正触发创建/更新 domain 的路径。先 checkLauncherClient 确认 launcher 已初始化，再走 vmUpdateHelperDefault。"),
        ("pkg/virt-launcher/virtwrap/manager.go:SyncVMI", "domain 层的核心。持 domainModifyLock，转换 spec、查找或创建 domain、按状态决定 startDomain。"),
        ("pkg/virt-launcher/virtwrap/converter/converter.go:Convert_v1_VirtualMachineInstance_To_api_Domain", "VMI spec → libvirt domain 的翻译器。258 行的入口函数，内部串起几十个 Configurator。"),
    ],
    "params": [
        ("launcher-qemu-timeout", "240", "pkg/virt-controller/watch/application.go:launcher-qemu-timeout",
         "virt-controller 传给 launcher 的 --qemu-timeout 基准值。注意还会加 0~119 秒随机抖动，见模板里 generateQemuTimeoutWithJitter。"),
        ("qemu-timeout", "180s", "cmd/virt-launcher/virt-launcher.go:qemu-timeout",
         "launcher 自己等 QEMU 就绪的上限。默认 3 分钟（defaultStartTimeout）。与上面那个不是同一个值，容易混。"),
        ("grace-period-seconds", "30", "cmd/virt-launcher/virt-launcher.go:grace-period-seconds",
         "VMI 的优雅终止时间。渲染 Pod 时会再加 15 秒 padding（gracePeriodPaddingSeconds），所以 Pod 上的值比 VM 上大。"),
        ("launcher-qemu-timeout 的抖动范围", "0~119s", "pkg/virt-controller/services/template.go:qemuTimeoutJitterRange",
         "防止一批 VM 同时超时导致雪崩。这是「为什么实际超时不是整 240 秒」的答案。"),
        ("notReadyToStartContainersGracePeriod", "30s", "pkg/virt-controller/watch/vmi/lifecycle.go:notReadyToStartContainersGracePeriod",
         "Pod 报 PodReadyToStartContainers=False 后，VMI 等多久才把它当问题。避开健康 Pod 建沙箱的短暂窗口。"),
    ],
    "flow": [
        "① 提交：kubectl 写 VirtualMachine 或 VMI。VM 会由 vm controller 派生出 VMI，真正被处理的是 VMI。",
        "② 准入：virt-api 的 MutatingWebhook 补默认值（架构、机型、资源、网络、磁盘总线），并给 status 置 Pending；ValidatingWebhook 再校验一遍是否自相矛盾。",
        "③ 落盘：apiserver 把 VMI 写进 etcd。此时集群的「期望状态」确立，但还没有任何进程开始干活。",
        "④ 入队：virt-controller 的 VMI informer 收到 Add 事件 → addVirtualMachineInstance → 先降低 expectations 计数，再把 key 放进限速队列。",
        "⑤ 取出：10 个 worker 之一从队列取 key → Execute() → execute(key)。先确认对象还在缓存里，再确认 API 版本注解是最新的（不是就先补注解并重新入队），最后等三重 expectations 满足。",
        "⑥ 闸门：调 sync(vmi, pod, dataVolumes)。Pod 不存在时进入创建分支，逐条检查 15 个条件；任一不满足就 return，本轮结束，等下次事件再试。",
        "⑦ 渲染：闸门全过 → RenderLaunchManifest 把 VMI 变成 Pod 对象（compute 容器、卷、命令行参数、memory overhead 全在这里定），然后 createPod 写入 apiserver，记一条 SuccessfulCreatePod 事件。",
        "⑧ 调度与起容器：K8s scheduler 选节点，kubelet 在该节点起 Pod。virt-handler 的 Pod informer 看到「有个 Pod 落在我的节点上且属于某个 VMI」，进入自己的队列。",
        "⑨ 认领：handler 的 sync 判定 shouldUpdate=true → processVmUpdate → checkLauncherClient。若 launcher 客户端还没初始化，1 秒后重新入队，本轮不做事。",
        "⑩ 下发：vmUpdateHelperDefault → handleVMIState（未 Running 则走 handleStartingVMI，挂 containerDisk、配网络、调 cgroup）→ syncVirtualMachine → gRPC SyncVirtualMachine（注意：服务端方法名是 SyncVirtualMachine，不是 SyncVMI）。",
        "⑪ 转换：launcher 侧 SyncVirtualMachine 收到 VMI → domainManager.SyncVMI → generateConverterContext → Convert_v1_VirtualMachineInstance_To_api_Domain 把 spec 翻成 domain 结构 → SetObjectDefaults_Domain 补架构相关默认值。",
        "⑫ 建域并启动：lookupOrCreateVirDomain 拿到（或新建）domain → GetState 查当前状态 → 若 IsDown 且 VMI 未 Running → startDomain → generateCloudInitISO → ApplyPreBootHooks → dom.CreateWithFlags 真正拉起 QEMU。",
        "⑬ 回写：launcher 把 domain 状态回给 handler，handler 写 VMI.Status（phase=Running、domain 信息、guest agent 条件等），virt-controller 的 updateStatus 再把 Pod 侧信息合并进来。用户这时看到 Running。",
    ],
    "why": [
        ("t", "为什么要检查「API 版本注解」这么奇怪的步骤"),
        ("x", "源码注释写得很直白：这是 execute 的第一步，因为当 API 版本升级后重写对象，能确保 apiserver 里存的是最新版本。"
              "不这么做，老版本对象可能一直留在 etcd 里，后续读到的字段就可能是旧 schema。"),
        ("t", "为什么需要三重 expectations，而不是简单等一会"),
        ("x", "控制器写完 Pod 后，自己的写要经过 apiserver → etcd → watch 才回到自己的缓存。这个窗口里如果重新处理同一个 VMI，"
              "会看到「Pod 还不存在」从而重复创建。expectations 就是「我先记一笔，等这笔的 watch 事件回来再继续」。"
              "VMI、Pod、PVC 各一套，因为这三类对象都会被这个控制器写。"),
        ("t", "为什么闸门选择 return 而不是 etcd 级别的等待"),
        ("x", "因为控制器是无状态的循环：只要条件将来会变，就一定会触发新的 watch 事件把 key 重新入队。"
              "阻塞等待会占住 worker 线程，10 个 worker 很快被卡死。return 让出线程，代价是多几次空转。"),
        ("t", "为什么 memory overhead 要单独算并显式加到 Pod 上"),
        ("x", "因为 QEMU 进程自身、页表、设备模拟都要吃内存。如果 Pod 只按 guest 内存设 limit，"
              "节点上 QEMU 一涨就被 OOM kill——表现是「VM 莫名其妙消失」。算出来加在 request 上，"
              "才能让调度器和 kubelet 都认这笔账。"),
        ("t", "为什么转换和启动要放在 launcher，而不是 controller 里做"),
        ("x", "因为 domain XML 强依赖节点实际情况：可用机器类型、OVMF 路径、设备拓扑、大页、CPU 型号。"
              "这些只有在目标节点上才知道。controller 提前生成 XML 必然出错或是无效的。"),
    ],
    "pitfalls": [
        ("把 --qemu-timeout 与 --launcher-qemu-timeout 当成一个东西",
         "两个不同组件的参数：controller 的 launcher-qemu-timeout 默认 240（基准），渲染时加 0~119 秒抖动后传给 launcher 的 --qemu-timeout。"
         "launcher 自己的默认值是 180s，但实际跑起来几乎不会是 180。",
         "pkg/virt-controller/services/template.go:generateQemuTimeoutWithJitter"),
        ("以为 gRPC 方法叫 SyncVMI",
         "不是。gRPC 服务端方法名是 SyncVirtualMachine（server.go），SyncVMI 是更下层的 domainManager 接口方法（manager.go）。"
         "在 handler 日志里搜 SyncVMI 什么也搜不到，就是这个原因。",
         "pkg/virt-launcher/virtwrap/cmd-server/server.go:SyncVirtualMachine"),
        ("看到 Pending 就以为卡在调度",
         "VMI 的 Pending 意味着「Pod 还没建出来」，比调度早得多。真正卡调度时 phase 已经是 Scheduling。"
         "两者要看的对象不同：Pending 看 VMI conditions 与 controller 日志，Scheduling 看 Pod 的 events。",
         "pkg/virt-controller/watch/vmi/lifecycle.go:updateStatus"),
        ("以为 expectations 不满足会一直等",
         "不会。代码里有兜底：不满足时用 AddAfter 按 ExpectationsTimeout 重新入队，避免丢事件导致永久卡住。",
         "pkg/virt-controller/watch/vmi/vmi.go:execute"),
        ("认为 launcher Pod 里只有一个进程",
         "Pod 里至少三层：virt-launcher-monitor（守护，负责回收）→ virt-launcher（Go，管 libvirt）→ libvirt/qemu。"
         "另外 hook sidecar 会再加若干容器。ps 看到一堆 qemu 线程是正常的。",
         "pkg/virt-controller/services/template.go:renderLaunchManifest"),
    ],
})

# ================================================================ m3 存储与配置层
MODULES.append({
    "id": "m3",
    "nav": "存储与配置层",
    "tag": "PERSISTENCE",
    "title": "三种状态，三种寿命，三套存法",
    "lead": "初学者最容易在这里迷路：KubeVirt 里「状态」不是一个东西。"
            "集群期望状态在 etcd（VMI/VM 对象），虚拟机内部状态在 PVC（磁盘、EFI 变量、TPM），"
            "而进程级状态在宿主机的 unix socket 与共享目录里。三者的寿命与备份方式完全不同，"
            "混为一谈就会做出「迁移后磁盘丢了」「删了 VM 磁盘也没了」这类事故。",
    "analogy": "想成一家诊所。病历档案室 = etcd（写进去就是权威记录，改一条要过前台）；"
               "病人的实体检查片子 = PVC（放在储物柜里，医生产生、医生读取，档案室只知道柜子编号）；"
               "医生此刻手边的便签 = host 上的 socket 与临时目录（出了事就没了，但有它才跑得动）。"
               "关键区别：档案室的记录可以随便复制到另一家诊所（etcd 有备份），"
               "但储物柜里的片子搬不走——这就是为什么「有状态 VM」的迁移比无状态难。",
    "def": "KubeVirt 的持久化分三层："
           "① 声明层——VMI/VM/KubeVirt 都是 CRD，落在 etcd，由 apiserver 提供 CRUD 与 watch；"
           "② 数据层——虚拟磁盘落在 PVC（或 hostDisk / containerDisk / emptyDisk），"
           "由 CDI 的 DataVolume 负责把镜像灌进 PVC；"
           "③ 配置层——集群级可调项放在 KubeVirt CR 的 spec.configuration，"
           "由 virt-config.ClusterConfig 缓存成进程内快照，五个组件都读它。"
           "此外还有一类容易被忽略的状态：VM 的「后端存储」（persistent-state-for-<vm> 这个 PVC），"
           "存 EFI NVRAM 变量、TPM 状态、以及内存快照，是 VM 能「关机再开还记得上次」的原因。",
    "purpose": [
        ("t", "为什么 VM 的定义（VM）和运行实例（VMI）要分成两个对象"),
        ("x", "因为它们的寿命不一样。VM 是「我要一台这样的机器」——它该长期存在，"
              "关机也不该消失；VMI 是「这台机器这一次运行」——关机就该消失。"
              "如果只有一个对象，你就无法表达「保留配置但停掉运行」，也无法在停机期间改配置。"
              "K8s 里 Deployment→Pod 是同一个道理，只是 KubeVirt 把它显式化了。"),
        ("t", "为什么集群配置放在 CR 里，而不是配置文件或 ConfigMap"),
        ("x", "因为要能被 k8s 的 RBAC 管、被 GitOps 管、被 watch 触发实时生效。"
              "KubeVirt CR 一改，virt-config 的 informer 收到 Update，所有组件下一次读 GetConfig() 就拿到新值——"
              "不需要重启进程。这是「配置即 API」的做法，代价是改配置也要过 admission 校验。"),
        ("t", "为什么需要单独的 backend-storage PVC"),
        ("x", "因为 EFI 的 NVRAM 变量、TPM 的状态、以及 VM 快照的内存镜像，都不是「磁盘」，"
              "没法放进用户的数据盘里。这类状态必须落在一个跟 VMI 寿命无关的地方，"
              "否则每次重启 EFI 变量就重置（启动项丢失），TPM 度量也归零。"
              "源码里这个 PVC 的命名规则是 `persistent-state-for-<vm名>`。"),
        ("t", "为什么磁盘类型要分这么多种（PVC / DataVolume / containerDisk / emptyDisk / hostDisk）"),
        ("x", "因为场景差异极大：containerDisk 把镜像塞在容器 registry 里，随 Pod 生命周期，"
              "适合一次性/无状态的测试机；PVC 才是持久盘；emptyDisk 只在 VMI 活着时存在，"
              "适合临时 scratch；hostDisk 直接用节点本地盘，性能最好但完全不可迁移。"
              "选错类型的后果不是「慢一点」，而是「数据丢了」或「迁移永远失败」。"),
    ],
    "files": [
        ("staging/src/kubevirt.io/api/core/v1/register.go:GroupVersion",
         "CRD 的 Group/Version 定义。Group 是 kubevirt.io，ApiLatestVersion 是 v1。"
         "注意还有一个 StorageGroupVersion——落 etcd 的版本与对外暴露的版本可以不同，这是 K8s 的版本转换机制。"),
        ("staging/src/kubevirt.io/api/core/v1/schema.go:VolumeSource",
         "卷来源的联合体。17 个字段互斥（注释原话：Only one of its members may be specified）。"
         "读这个结构体就能知道 KubeVirt 支持哪些盘。"),
        ("staging/src/kubevirt.io/api/core/v1/schema.go:DiskTarget",
         "盘接到 guest 的方式：Bus 可选 virtio / sata / scsi / usb，还有 ReadOnly 与 PciAddress。"
         "Bus 选 virtio 性能最好但老系统可能没驱动，选 sata 兼容性好但慢。"),
        ("pkg/defaults/defaults.go:SetDefaultVirtualMachineInstanceSpec",
         "VMI 默认值的总入口。架构、机型、资源 request、guest 内存、CPU 拓扑、"
         "镜像拉取策略、驱逐策略、网络接口、卷到盘的映射，全在这里补齐。"),
        ("pkg/storage/vmispec/defaults.go:SetDefaultVolumeDisk",
         "只干一件事：spec.volumes 里有、spec.domain.devices.disks 里没有的，自动补一个 Disk 条目。"
         "这就是「我只写了 volumes 没写 disks，为什么也能启动」的答案。"),
        ("pkg/virt-config/configuration.go:defaultClusterConfig",
         "集群级默认配置的构造函数。这是「KubeVirt CR 里没写任何配置时，实际生效什么」的唯一权威来源。"),
        ("pkg/virt-config/feature-gates.go:IsFeatureGateEnabled",
         "特性开关的查询入口。就是个 map 查表——Go 没有 #ifdef，两份代码都编译进二进制，运行时查 bool。"),
        ("pkg/storage/backend-storage/backend-storage.go:PVCForVMI",
         "按 VMI 找出它的后端存储 PVC。先看声明式（新路径），再回退到 label 匹配的老路径——"
         "这个双路径说明 API 演进时不能破坏存量对象。"),
        ("pkg/virt-controller/watch/vmi/datavolumes.go:areDataVolumesReady",
         "判断所有 DataVolume/PVC 是否就绪。注意它对 WaitForFirstConsumer 的特殊处理："
         "WFFC 的 PVC 在没 Pod 用之前永远不会 Ready，所以代码把 wffc 也算作「可继续」。"),
    ],
    "params": [
        ("vm-state-storage-class", "集群默认 SC",
         'staging/src/kubevirt.io/api/core/v1/types.go::#json:"vmStateStorageClass,omitempty"',
         "后端存储 PVC 用哪个 StorageClass。留空则用集群默认 SC。"
         "关键约束：这个 SC 必须支持 ReadWriteMany 或至少能被目标节点挂上，否则迁移会失败。"),
        ("default-cpu-request", "100m", "pkg/virt-config/virt-config.go:DefaultCPURequest",
         "没写 CPU request 的 VMI 用这个值。100m 是「几乎不占 CPU」的意思——"
         "注意它只影响调度与 QoS 等级，不会限制 VM 实际能用多少 CPU。"),
        ("memory-overcommit", "100", "pkg/virt-config/virt-config.go:DefaultMemoryOvercommit",
         "内存超分百分比。100 表示不超分（request = guest 内存 × 1.0）。"
         "设成 200 就是允许 request 只写一半——省内存但 guest 一用满就换页，性能断崖。"),
        ("default-network-interface", "bridge", "pkg/virt-config/virt-config.go:DefaultNetworkInterface",
         "默认网络绑定方式。默认是 bridge，不是 masquerade——很多人以为默认是 NAT。"
         "bridge 要求节点上有网桥，masquerade 更适合 pod 网络单网卡场景。"),
        ("less-pvc-space-toleration", "10", "pkg/virt-config/virt-config.go:DefaultLessPVCSpaceToleration",
         "允许 PVC 比镜像小多少百分比还算「够用」。CDI 导入时用，避免因为差几个字节就拒绝。"),
        ("min-reserve-pvc-bytes", "131072", "pkg/virt-config/virt-config.go:DefaultMinimumReservePVCBytes",
         "PVC 上给文件系统元数据预留的最小字节数（128 KiB）。"
         "这是「为什么 1Gi 的盘装不下刚好 1Gi 的镜像」的直接原因。"),
    ],
    "flow": [
        "用户写 VMI，volumes 里写 dataVolume 或 persistentVolumeClaim，disks 里可能什么都不写（会被补默认值）。",
        "virt-api 的 mutator 调 SetDefaultVirtualMachineInstanceSpec → SetDefaultVolumeDisk，把每个没映射的卷补成 Disk。",
        "如果卷是 DataVolume：virt-controller 先看 DV 是否 Ready。没 Ready 就写一条 DataVolumesReady=False 的 condition，本轮 return。",
        "DataVolume 由 CDI 负责：它创建 PVC，起 importer Pod 把镜像从 registry/HTTP 灌进 PVC，完成后把 DV 标成 Succeeded。",
        "DV Ready 时 areDataVolumesReady 返回 true（WFFC 的 PVC 特殊：算作可继续，因为 Pod 还没建）。",
        "RenderLaunchManifest 把卷翻译成 Pod 的 volumeMounts 与 volumes：PVC 直接挂、containerDisk 变成 initContainer 或 image volume、cloudInit 变成 Secret。",
        "virt-launcher 起来后，disksource 层把每个卷解析成宿主上的实际路径（块设备或文件路径）。",
        "converter 的 storage.DiskConfigurator 把这些路径写进 domain XML 的 <disk><source file=.../></disk>，并带上 bus 与 cache 模式。",
        "集群配置这条线独立：KubeVirt CR 被改 → virt-config informer 收到 Update → 各组件下次 GetConfig() 拿到新值，无需重启。",
        "后端存储这条线也独立：VM 有 EFI/TPM 时 virt-controller 建 persistent-state-for-<vm> PVC，迁移时由 backend-storage 做交接。",
    ],
    "why": [
        ("t", "为什么 WaitForFirstConsumer 要特殊处理"),
        ("x", "因为 WFFC 的语义就是「等有 Pod 用我才绑定」。如果 KubeVirt 也等它 Ready 才建 Pod，"
              "就成了死锁：Pod 等 PVC，PVC 等 Pod。源码里把 wffc 当成「可以继续」的独立标志位返回，"
              "就是为了打破这个循环。"),
        ("t", "为什么配置文件不放在 ConfigMap"),
        ("x", "ConfigMap 是给应用读的普通数据，没有 schema、没有 admission 校验、没有版本转换。"
              "KubeVirt 的配置项有 40 多个字段、彼此有约束（比如超分比例与 hugepages 冲突），"
              "必须用带 schema 的 CRD 才能校验。用 ConfigMap 就只能把校验写死在代码里，改一个字段要发版。"),
        ("t", "为什么 backend-storage 要用 PVC 而不是 hostPath"),
        ("x", "因为热迁移要把 VM 的完整状态搬到另一台节点。hostPath 绑死在单节点，"
              "迁移后目标节点读不到 EFI 变量，guest 会当成「第一次启动」。"
              "用 PVC（且 SC 支持多节点挂载）才能让状态跟着 VM 走。"),
        ("t", "为什么 default-cpu-request 是 100m 这么小"),
        ("x", "因为它只用于调度占位与 QoS 分级，不代表 VM 真能用的 CPU。"
              "VM 的 CPU 能力由 guest 里的 vCPU 数量与 cgroup 配额决定。"
              "设成 100m 让一个节点能塞下很多 VM（因为 K8s 按 request 调度），"
              "但代价是这些 VM 同时跑满时会互相抢——这是有意的设计取舍，不是漏洞。"),
    ],
    "pitfalls": [
        ("以为删了 VMI 磁盘就没了",
         "VMI 删除只删运行实例。数据盘是独立的 PVC，有独立的 ownerReference 与回收策略。"
         "真正决定会不会删的是 PVC 自己的 persistentVolumeClaimRetentionPolicy（K8s 1.27+）或 ownerRef。",
         "staging/src/kubevirt.io/api/core/v1/schema.go:VolumeSource"),
        ("以为 containerDisk 是持久盘",
         "containerDisk 的内容来自容器镜像层，Pod 一删就没了；写入落在容器的可写层（或者 emptyDir），"
         "VM 重启就丢。它是给「一次性测试机」用的，不能放业务数据。",
         "pkg/storage/container-disk/container-disk.go:LauncherVolume"),
        ("把 VMStateStorageClass 当成磁盘的 SC",
         "它是「后端状态」（EFI NVRAM / TPM / 快照）用的 SC，不是你的数据盘用的 SC。"
         "数据盘的 SC 在 PVC/DataVolume 的 storageClassName 里写。两个完全独立。",
         'staging/src/kubevirt.io/api/core/v1/types.go::#json:"vmStateStorageClass,omitempty"'),
        ("以为改了 KubeVirt CR 的所有字段都会立刻全量生效",
         "只有被标为 reloadable 的组件配置（apiConfiguration / controllerConfiguration / "
         "handlerConfiguration / webhookConfiguration）走热加载；其余字段要等对应组件重启，"
         "而重启由 virt-operator 按升级流程编排，不是立刻。",
         "staging/src/kubevirt.io/api/core/v1/types.go:ReloadableComponentConfiguration"),
        ("看到 PVC Pending 就以为是存储坏了",
         "WFFC 的 PVC 在没 Pod 用之前就是 Pending，这是正常状态而非故障。"
         "看 PVC 的 events 里有没有 waitForFirstConsumer 字样即可区分。",
         "pkg/virt-controller/watch/vmi/datavolumes.go:areDataVolumesReady"),
    ],
})

# ================================================================ m4~m9（各自成文件，此处并入）
import kv_content_m2  # noqa: E402

MODULES.extend(kv_content_m2.MODULES)
import kv_content_m3  # noqa: E402

MODULES.extend(kv_content_m3.MODULES)
