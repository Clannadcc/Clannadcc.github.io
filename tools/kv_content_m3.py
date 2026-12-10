# -*- coding: utf-8 -*-
"""m7 / m8 / m9 三个模块。与 kv_content_m2.py 同一套约定。"""

MODULES = []

# ================================================================ m7 资源控制
MODULES.append({
    "id": "m7",
    "nav": "资源控制",
    "tag": "RESOURCE CONTROL",
    "title": "四层限流，四个不同的旋钮",
    "lead": "「VM 太占资源」在 KubeVirt 里可能指四件完全不同的事："
            "Pod 被分到多少 CPU/内存（QoS 与 request/limit）、"
            "QEMU 进程被 cgroup 限到多少、"
            "同时能做多少次迁移（并发限流）、"
            "以及节点腾空时先动谁（驱逐与 PDB）。"
            "这四个旋钮在不同组件里、用不同机制实现，"
            "调错一个不会报错，只会让现象与预期不符。",
    "analogy": "想成一家有 100 间客房的酒店。"
               "QoS 是「预订时押多少押金」——押全款（Guaranteed）就保证有房，押一点（Burstable）可能被调剂，"
               "不押（BestEffort）随时被赶走。"
               "cgroup 是「房间的电表上限」——超了就断电（限流），而不是赶人。"
               "迁移并发限制是「同时最多几辆行李车在走廊上」——多了会堵。"
               "驱逐与 PDB 是「消防演练时先撤哪层、每层至少留几个人」。"
               "四件事都在管「资源」，但作用点、生效时机、失败表现完全不同。",
    "def": "资源控制分四层，自上而下："
           "① 调度层——virt-controller 渲染 Pod 时算出 request/limit，决定 QoS 等级与能否被调度；"
           "② 内核层——virt-handler 通过 cgroup（v1 或 v2）对 QEMU 进程设置 CPU 配额与 cpuset，"
           "并借助 isolation 包把 launcher 的 PID/mount namespace 找出来；"
           "③ 控制器层——migration controller 用 ParallelMigrationsPerCluster 与 "
           "ParallelOutboundMigrationsPerNode 两个计数限制并发；workqueue 用 rate limiter 限制重试速率；"
           "④ 编排层——evacuation controller 响应节点 drain，disruptionbudget controller 维护 PDB，"
           "配合 EvictionStrategy 决定 VM 是被迁移还是被杀。",
    "purpose": [
        ("t", "为什么 VM 的 QoS 由 launcher Pod 决定，而不是 VMI 自己"),
        ("x", "因为 K8s 的 QoS 是 Pod 级概念，由 Pod 内所有容器的 request/limit 计算。"
              "VMI 不是 Pod，没有 QoS。所以 KubeVirt 必须把 VMI 的资源声明翻译成 Pod 的 request/limit，"
              "而且必须保证「同一个 Pod 里所有容器（compute + sidecar）的 request 都等于 limit」"
              "才能拿到 Guaranteed。这就是为什么多一个 hook sidecar 就可能把 VM 从 Guaranteed 降级。"),
        ("t", "为什么 CPU 要除以 cpuAllocationRatio"),
        ("x", "因为 VM 的 vCPU 数不等于它实际会用的 CPU 量。一台 8 vCPU 的 VM 大部分时间可能只用 0.5 核。"
              "如果按 vCPU 数申请 request，一个节点只能放几台 VM，浪费严重。"
              "默认比例 10 意味着「8 vCPU 的 VM 申请 0.8 核」——"
              "这是有意的超卖，代价是 VM 同时跑满时会互相抢（靠 cgroup 限住上限）。"),
        ("t", "为什么迁移要限并发"),
        ("x", "因为迁移吃的是网络带宽与源/目标两端的 CPU。并发迁移会把网络打满，"
              "导致所有迁移都变慢、内存迭代收敛不了、最后全部超时失败。"
              "源码里两道闸：集群级 ParallelMigrationsPerCluster 与节点级 "
              "ParallelOutboundMigrationsPerNode，两级都要过。超过就延迟重入队（不是失败）。"),
        ("t", "为什么需要 disruptionbudget 这个控制器"),
        ("x", "因为 K8s 的 PDB 只认 Pod，而 drain 一个节点时 kubelet 会逐个 evict Pod。"
              "如果没有配 PDB，所有 Pod 会同时被 evict，VM 全部同时停机。"
              "KubeVirt 的 disruptionbudget controller 会自动为有 EvictionStrategy 的 VM 创建 PDB，"
              "把「同时最多坏几个」这件事表达给 K8s 的 eviction API。"),
    ],
    "files": [
        ("pkg/virt-controller/services/renderresources.go:WithoutDedicatedCPU",
         "非独占场景的 CPU 计算。把 vCPU 数与 IO 线程数相加，再除以 cpuAllocationRatio。"
         "小于 1 核时转成毫核（乘 1000 加 m 后缀）——这个单位转换是这里最容易读错的地方。"),
        ("pkg/virt-controller/services/renderresources.go:NewResourceRenderer",
         "资源渲染器。它不直接写 Pod，而是先算出 calculatedRequests / calculatedLimits 两个 map，"
         "再由调用方写进 Pod。这种「先算后写」让每条规则可以独立测试。"),
        ("pkg/virt-controller/services/renderresources.go:WithHugePages",
         "大页资源申请。注意它同时处理 request 与 limit，且要做 2Mi 对齐——"
         "大页不能只申请一半。"),
        ("pkg/virt-controller/services/nodeselectorrenderer.go:Render",
         "节点选择的最终装配。它把「VMI 自己的 nodeSelector」「集群配置里的 nodeSelector」"
         "「按需追加的能力标签」三者合并。追加的标签有：CPUManager、CPU 型号、机型、"
         "CPU feature、TSC 频率、realtime、SEV/SEV-ES/SEV-SNP、SecureExecution、TDX。"),
        ("pkg/virt-handler/cgroup/cgroup.go:Manager",
         "cgroup 操作的接口。核心方法 Set(Resources) 设配额、SetCpuSet 设亲和、"
         "AttachTID 把线程挪进子 cgroup。v1 与 v2 各有一套实现，接口统一。"),
        ("pkg/virt-handler/cgroup/cgroup.go:NewManagerFromVM",
         "按 VMI 找到它的 cgroup。内部用 isolation 检测器从 launcher 的 socket 反查 PID，"
         "再从 /proc/<pid>/cgroup 读出路径——这就是「handler 怎么知道 QEMU 属于哪个 cgroup」的答案。"),
        ("pkg/virt-handler/isolation/detector.go:PodIsolationDetector",
         "从 socket 路径反查进程。核心思路：launcher 的 socket 在 Pod 的 emptyDir 里，"
         "扫 /proc/*/fd 找到谁打开了这个 socket，那个进程就是 launcher。"
         "拿到 PID 后就能拿到 namespace 与 cgroup。"),
        ("pkg/virt-controller/watch/migration/migration.go:#ParallelMigrationsPerCluster",
         "迁移并发的两道闸就在这个函数里，两段连续的 if 检查。"
         "注意它们不返回错误，而是 AddWithOpts 延迟重入队——所以「迁移卡住不动」而不是「迁移失败」。"),
        ("pkg/virt-handler/migration-source.go::#*migrationConfiguration.BandwidthPerMigration",
         "把集群的 MigrationConfiguration 翻译成传给 launcher 的 MigrationOptions。"
         "带宽、超时、最大停机时间、是否允许 post-copy，全在这一处集中转换。"),
        ("pkg/virt-controller/watch/drain/disruptionbudget/disruptionbudget.go:Execute",
         "PDB 的维护循环。它监听 VMI 的 EvictionStrategy 变化，动态创建/删除对应的 PDB。"),
    ],
    "params": [
        ("cpu-allocation-ratio", "10", "pkg/virt-config/virt-config.go:DefaultCPUAllocationRatio",
         "CPU 超卖比例。request = (vCPU + ioThreads) / ratio。设 1 表示不超卖（一台 8 核 VM 要 8 核 request），"
         "设 10 表示超卖十倍。这是「为什么节点显示的 CPU 分配率很低但 VM 还是慢」的关键参数。"),
        ("parallel-migrations-per-cluster", "5",
         "staging/src/kubevirt.io/api/core/v1/types.go:#ParallelMigrationsPerCluster is the total number of concurrent",
         "集群级并发迁移上限。超过就排队等，不报错。默认值来自 defaultClusterConfig。"),
        ("parallel-outbound-migrations-per-node", "2",
         "staging/src/kubevirt.io/api/core/v1/types.go:#ParallelOutboundMigrationsPerNode is the maximum number of concurrent",
         "单节点作为源端的并发迁出上限。防止一台机器同时往外搬太多 VM 把网络打满。"),
        ("bandwidth-per-migration", "0Mi",
         "staging/src/kubevirt.io/api/core/v1/types.go:#BandwidthPerMigration limits the amount of network bandwidth",
         "单次迁移的带宽上限。0Mi 表示不限（让 libvirt 自己决定）。"
         "限制它是为了让迁移不把业务网络打满，代价是迁移变慢。"),
        ("completion-timeout-per-gib", "800",
         "staging/src/kubevirt.io/api/core/v1/types.go:#CompletionTimeoutPerGiB is the maximum number of seconds per GiB",
         "每 GiB 内存允许的最长迁移时间。超过就判定迁移失败。"
         "这个值要按你的网络带宽算——1GiB 内存在 1Gbps 上大约 10 秒，设 800 非常宽松。"),
        ("vmi-controller-threads / migration-controller-threads", "10 / 3",
         "pkg/virt-controller/watch/application.go:migration-controller-threads",
         "worker 数。migration 默认 3——因为并发迁移本来就被上面两个闸限住了，"
         "把 worker 调大不会让迁移更快，只会让排队检查更频繁。"),
    ],
    "flow": [
        "① VMI 声明 domain.cpu.cores/sockets/threads 与 domain.resources。virt-controller 计算 vCPUs 总数。",
        "② 非独占场景：WithoutDedicatedCPU 算 request = (vCPUs + ioThreads) / cpuAllocationRatio。ratio 来自集群配置。",
        "③ 独占场景：request = limit = 整数 vCPU 数。这样 Pod 得到 Guaranteed QoS，且能被 CPU Manager 静态分配。",
        "④ 内存：guest 内存 + memory overhead（QEMU 自身开销）→ request；按 overcommit 比例可下调 request 但 limit 保持实际需求。",
        "⑤ 大页场景：WithHugePages 把内存需求向上对齐到 2Mi，并申请 hugepages-2Mi 资源。",
        "⑥ 这些 request/limit 写进 Pod spec，Pod 由 scheduler 调度到有足够资源的节点。",
        "⑦ kubelet 创建 Pod 时，cgroup 按 request/limit 设初始配额。QEMU 进程继承这个 cgroup。",
        "⑧ virt-handler 通过 isolation 检测器从 launcher socket 反查出 launcher PID，再拿到它的 cgroup 路径。",
        "⑨ handler 用 cgroup Manager 对 QEMU 所在的 cgroup 做进一步设置：设 cpuset（绑核）、设 CPU 配额。",
        "⑩ 迁移时：migration controller 先查 runningMigrations 数是否 >= 集群上限，再查源节点 outbound 数是否 >= 节点上限。",
        "⑪ 两道闸都过，才创建目标 Pod。任一不过就按优先级延迟重入队，VMI 停在迁移等待状态。",
        "⑫ 真正迁移时 handler 把 MigrationConfiguration 翻译成 MigrationOptions（带宽/超时/停机时间）传给 launcher。",
        "⑬ 节点 drain 时：evacuation controller 看到节点 taint，对每个有 EvictionStrategy 的 VMI 创建 Migration。",
        "⑭ disruptionbudget controller 维护 PDB，让 K8s 的 eviction API 一次只 evict 允许的数量。",
    ],
    "why": [
        ("t", "为什么两层迁移限制都要检查"),
        ("x", "因为它们约束的是不同资源。集群级上限保护的是「整个集群的网络与 apiserver 压力」；"
              "节点级上限保护的是「单台机器的出向带宽」。一个集群可能有 100 个节点，"
              "集群级允许 5 个并发迁移，但如果 5 个都从同一台机器发出，那台机器的网络就废了。"
              "所以两个条件是与的关系，不是或。"),
        ("t", "为什么 cgroup 设置要 virt-handler 来做，而不是 launcher 自己做"),
        ("x", "因为 launcher 跑在容器里，它看不到宿主上自己的 cgroup 路径，也没有权限改。"
              "virt-handler 在宿主上（HostPID=true），能读 /proc 找到 launcher 的 cgroup，"
              "并且有权限设配额。这是「特权操作必须在特权进程做」的直接体现。"),
        ("t", "为什么 CPU 单位要区分核与毫核"),
        ("x", "因为超卖后 request 常常小于 1 核。K8s 的 CPU 资源单位是「核」，"
              "但允许小数与毫核后缀（`500m` = 0.5 核）。源码里先算浮点值，"
              "小于 1 时乘 1000 转成毫核字符串——不这么转，`0.8` 会因为精度问题变成 `800m` 之外的怪值。"),
        ("t", "为什么 EvictionStrategy 要有 LiveMigrateIfPossible 这个中间档"),
        ("x", "因为 LiveMigrate 在无法迁移时会阻塞节点 drain（PDB 不允许 evict），"
              "导致运维卡死；None 则会直接杀掉 VM。IfPossible 是折中：能迁就迁，不能迁就允许杀掉。"
              "生产环境里「节点能不能顺利 drain」比「某台 VM 是否绝对不中断」更常成为问题。"),
        ("t", "为什么 workqueue 要用 rate limiter 而不是立即重试"),
        ("x", "因为控制器失败往往是「依赖未就绪」而非「代码 bug」。立即重试会打满 apiserver，"
              "形成雪崩。K8s 的标准做法是指数退避（DefaultTypedControllerRateLimiter："
              "5ms 起步，指数增长，上限 1000 秒）。KubeVirt 全部控制器都用这个默认限速器。"),
    ],
    "pitfalls": [
        ("以为 cpu-allocation-ratio 是「性能开关」",
         "它只影响 request（调度占位），不影响 limit（实际可用上限）。调大它能让更多 VM 挤进一个节点，"
         "但每台 VM 的可用上限没变——结果是「更多 VM 一起抢同样的物理 CPU」。",
         "pkg/virt-controller/services/renderresources.go:WithoutDedicatedCPU"),
        ("以为迁移超时是「超时时间」一个参数",
         "至少三个参数共同决定：completionTimeoutPerGiB（按内存量算的基础超时）、"
         "progressTimeout（多少秒没有进展就判失败）、maxDowntimeMs（每次迭代允许的停机上限）。"
         "调错其中任一个，迁移都会以「超出预期」的方式失败。",
         "pkg/virt-handler/migration-source.go:#Bandwidth"),
        ("把「迁移排队」当成「迁移卡住」",
         "并发超限时 controller 是 AddWithOpts 延迟重入队，不写失败事件。"
         "所以 VMI 的 migrationState 会一直停在 Pending 或 Scheduling，看起来像卡住。"
         "查 migration controller 的 V(3) 日志能看到 limit 提示。",
         "pkg/virt-controller/watch/migration/migration.go:#ParallelMigrationsPerCluster"),
        ("以为给 VMI 加了 sidecar 不影响 QoS",
         "会。Pod 的 QoS 由所有容器的 request/limit 决定。sidecar 只要有一个没设 limit，"
         "整个 Pod 就从 Guaranteed 掉到 Burstable，VM 的 CPU 独占性随之失效——静默降级。",
         "pkg/virt-controller/services/renderresources.go:NewResourceRenderer"),
        ("以为 PDB 要自己建",
         "不需要。只要 VMI 的 evictionStrategy 是 LiveMigrate，disruptionbudget controller "
         "会自动建对应的 PDB。自己再建一个会冲突，反而让 drain 卡住。",
         "pkg/virt-controller/watch/drain/disruptionbudget/disruptionbudget.go:Execute"),
    ],
})

# ================================================================ m8 CLI 与运维
MODULES.append({
    "id": "m8",
    "nav": "CLI 与运维",
    "tag": "CLI & OPS",
    "title": "{CMD} 个子命令，两条完全不同的实现路径",
    "lead": "virtctl 看起来只是 kubectl 的补充，但读 root.go 会发现它的 {CMD} 个子命令分两类，"
            "实现方式完全不同：一类是「改对象」（start/stop/migrate），"
            "本质是 patch VM 或创建 Migration 对象，跟 kubectl 做的事一样；"
            "另一类是「开隧道」（console/vnc/portforward/scp/ssh），"
            "走 subresource 建立长连接，kubectl 做不了。"
            "分清这两类，才知道某个命令失败时该查 RBAC 还是查网络。",
    "analogy": "把 virtctl 想成一把瑞士军刀。"
               "「改对象」类像螺丝刀——它只是把力传给螺丝（patch 对象），"
               "真正干活的是控制器；所以螺丝没转动，可能是螺丝刀不行，也可能是控制器没在转。"
               "「开隧道」类像吸管——它自己就是通道，通道断了就是断了，没有第三方在帮忙。"
               "两者的排障方向完全相反：前者查控制器日志，后者查连接路径。",
    "def": "virtctl 是一个 cobra 命令行程序，{CMD} 个子命令通过 `rootCmd.AddCommand` 注册在 `NewVirtctlCommandFn`。"
           "所有命令共用一套 kubeconfig 解析（clientconfig 包）与日志配置（log.VerbosityFlag）。"
           "按实现路径可分两类："
           "① 对象操作类——直接调 kubevirt client-go 做 Get/Patch/Create，"
           "语义等价于 kubectl，只是把「改哪个字段」这件事封装成了命令；"
           "② 隧道类——走 subresource 的 WebSocket 长连接，实现串口/VNC/端口转发/文件传输。"
           "另有第三类「纯本地」命令（version、guestfs、create），不碰集群或不依赖控制器。",
    "purpose": [
        ("t", "为什么有了 kubectl 还需要 virtctl"),
        ("x", "两个原因。一是语义封装：`virtctl start vm` 比 `kubectl patch vm x --type=merge -p '{\"spec\":{\"running\":true}}'` "
              "好记且不会写错字段。二是能力缺口：console/vnc/scp/portforward 需要 websocket 隧道与"
              "二进制流处理，kubectl 的 verb 模型里没有这个概念。前者是便利，后者是必需。"),
        ("t", "为什么 start/stop 是 patch 而不是调接口"),
        ("x", "因为 K8s 的声明式模型要求「状态由 spec 推导」。VM 的启停由 spec.running 表达，"
              "virtctl 只改这个布尔值，剩下的（创建/删除 VMI）交给 vm controller。"
              "这样做的好处是「命令执行完不代表状态已达成」——用户可以立刻看到 spec 已变，"
              "而实际启动进度通过 status 观察。坏处是用户常常误以为命令失败。"),
        ("t", "为什么 scp/ssh 要额外起一个端口转发"),
        ("x", "因为它们不是 KubeVirt 的能力，而是 SSH 的能力。virtctl 做的是"
              "「建一条到 guest 22 端口的隧道，然后把本地 ssh/scp 客户端接上去」。"
              "源码里 ssh 命令会先 portforward 再 exec 本地 ssh 二进制。"
              "所以本机没装 ssh 客户端时 virtctl ssh 会失败——这不是集群问题。"),
        ("t", "为什么 virtctl 要自己做版本兼容检查"),
        ("x", "因为 client 与 server 的版本可能不一致（尤其是升级过程中）。"
              "源码在 Execute() 里对命令错误额外做一次 checkClientServerVersion，"
              "把「版本不匹配」这个模糊错误翻译成明确提示。这是 CLI 层的可用性设计，不是功能。"),
    ],
    "files": [
        ("pkg/virtctl/root.go:NewVirtctlCommandFn",
         "{CMD} 个子命令的唯一注册点。读这个函数就能得到完整命令清单——"
         "比查文档可靠，因为文档会漏。"),
        ("pkg/virtctl/root.go:Execute",
         "入口。命令失败时会额外查一次 client/server 版本，把版本不匹配单独提示出来。"),
        ("pkg/virtctl/vm/start.go:NewStartCommand",
         "start 命令。它做的是 patch VM 的 spec.running=true，然后（可选定）等待 VMI 就绪。"
         "注意 --wait 是客户端轮询，不是服务端通知。"),
        ("pkg/virtctl/console/console.go:NewCommand",
         "console 命令。建立 subresource websocket，把本地 stdin/stdout 接上去，"
         "并处理终端 raw 模式与窗口大小变化（SIGWINCH）。"),
        ("pkg/virtctl/ssh/ssh.go:NewCommand",
         "ssh 命令。它不是自己实现 SSH 协议，而是「起 portforward + exec 本地 ssh」。"
         "这是理解 virtctl 设计取向的好例子：不重复造轮子。"),
        ("pkg/virtctl/scp/scp.go:NewCommand",
         "scp 同理：portforward + exec 本地 scp。所以它支持 -r 等参数全靠本地 scp 实现。"),
        ("pkg/virtctl/imageupload/imageupload.go:NewImageUploadCommand",
         "镜像上传。它创建 VirtualMachineExport 之外的另一条路径：先建 upload 用的 PVC 与 token，"
         "再把本地文件流式推给 CDI 的 uploadserver。"),
        ("pkg/virtctl/adm/adm.go:NewCommand",
         "adm 子命令组（如 adm migrate / adm log-verbosity）。这类命令直接改 KubeVirt CR 或节点注解，"
         "属于「集群运维」而非「VM 操作」，权限要求更高。"),
        ("pkg/virtctl/objectgraph/objectgraph.go:NewCommand",
         "把 VMI 相关的对象关系画成图（VM → VMI → Pod → PVC → DV）。"
         "排障时这是最快搞清「到底哪一层缺对象」的工具。"),
    ],
    "params": [
        ("--verbosity / -v", "2", "pkg/virtctl/root.go:addVerbosityFlag",
         "客户端日志级别。注意它和集群组件的 verbosity 是两套——"
         "调大它只让 virtctl 打印更多，不会让服务端打印更多。"),
        ("console-server-port", "8186", "pkg/virt-api/api.go:console-server-port",
         "隧道类命令最终要连的端口。virtctl 不直接连它，而是通过 apiserver 的 subresource 代理。"),
        ("--namespace / -n", "当前 context", "pkg/virtctl/root.go:NewVirtctlCommand",
         "所有命令都继承 kubeconfig 的 namespace。注意 adm 类命令往往要求显式指定，"
         "因为它们作用于集群级对象。"),
        ("--kubeconfig", "~/.kube/config", "pkg/virtctl/root.go:NewVirtctlCommand",
         "标准 kubeconfig 路径。virtctl 完全复用 client-go 的加载逻辑，"
         "所以 in-cluster 场景（Pod 里跑）也自动生效。"),
    ],
    "flow": [
        "① 用户执行 virtctl <verb>。cobra 解析命令与 flag，root 的 PersistentPreRun 初始化日志与 kubeconfig。",
        "② 对象类命令（start/stop/restart/migrate/expand/addvolume）：调 client-go patch 或 create 对象，然后可选 --wait 轮询。",
        "③ 隧道类命令（console/vnc/portforward/usbredir/vsock）：拼出 subresource URL，发起 HTTP 请求。",
        "④ apiserver 收到 subresource 请求，查 APIService，反向代理到 virt-api 的 443。",
        "⑤ virt-api 的 authorizer 用 SubjectAccessReview 复核权限，通过后进 handler。",
        "⑥ handler 按 vmi.Status.NodeName 找到 virt-handler，建立到 8186 的 TLS 连接。",
        "⑦ virt-handler 转发到该节点上 launcher 的 unix socket。",
        "⑧ virt-launcher 与 libvirt 交互，拿到串口/VNC 的字节流，原路返回。",
        "⑨ virtctl 侧把 stdin/stdout 与 websocket 对接。console 还要处理终端 raw 模式与 SIGWINCH。",
        "⑩ ssh/scp 类命令：先起本地 portforward 到 22 端口，再 exec 本地 ssh/scp 二进制连这个本地端口。",
        "⑪ 命令结束或连接断开时，virtctl 恢复终端模式并关闭隧道。任一侧异常都会让另一侧 EOF。",
    ],
    "why": [
        ("t", "为什么 virtctl 不实现一个统一的「远程执行」接口"),
        ("x", "因为它刻意复用现有工具。ssh/scp 的行为细节（密钥、known_hosts、ProxyJump）"
              "太多了，重新实现必然有兼容性坑。用 portforward + exec 本地二进制，"
              "所有 SSH 特性自动可用，代价是依赖本机装了 ssh。这是典型的「组合优于重写」。"),
        ("t", "为什么 console 要处理 SIGWINCH"),
        ("x", "因为串口 console 是有尺寸的字符终端。窗口大小变化时如果不把新尺寸发给对端，"
              "guest 里的程序（如 vi、top）会按老尺寸绘制，界面错乱。"
              "这类细节是「console 能不能真正当终端用」的分界线。"),
        ("t", "为什么 --wait 是客户端轮询而不是 watch"),
        ("x", "轮询实现简单、对 apiserver 压力可控（有间隔）、且不受 watch 连接超时影响。"
              "watch 更实时但要处理断线重连与资源版本过期。对一个「等待命令完成」的场景，"
              "秒级轮询足够，不值得引入 watch 的复杂度。"),
        ("t", "为什么 adm 类命令单独分组"),
        ("x", "因为它们的权限模型不同。普通用户可能有 namespace 内的 VM 操作权限，"
              "但改 KubeVirt CR（集群级对象）需要 cluster-admin 级别。"
              "分成 adm 子组后，RBAC 可以整组拒绝，用户也能从命令名看出「这是运维操作」。"),
    ],
    "pitfalls": [
        ("virtctl start 成功但 VM 没起来，以为命令失败",
         "start 只是 patch spec.running=true。VM 是否真的起来要看 VMI 的 phase 与 conditions。"
         "命令返回成功仅代表「意图已记录」。加 --wait 才会等实际就绪。",
         "pkg/virtctl/vm/start.go:NewStartCommand"),
        ("virtctl console 报 403 就去查 VM 的权限",
         "subresource 的 RBAC 资源名带子资源后缀：`virtualmachineinstances/console`。"
         "只授权 `virtualmachineinstances` 不够。这是 subresource 机制最常见的坑。",
         "pkg/virt-api/rest/authorizer.go:Authorize"),
        ("virtctl ssh 失败就以为集群网络有问题",
         "先确认本机有没有 ssh 客户端。virtctl ssh 是 exec 本地 ssh 二进制，"
         "本机没装就必然失败，与集群无关。",
         "pkg/virtctl/ssh/ssh.go:NewCommand"),
        ("看 virtctl 的 -v 输出找服务端错误",
         "virtctl 的 -v 只影响客户端日志。服务端错误在 virt-api / virt-handler 的日志里，"
         "要调它们的 verbosity（改 KubeVirt CR 的 configuration 或组件 Deployment 的 args）。",
         "pkg/virtctl/root.go:addVerbosityFlag"),
        ("以为 virtctl 版本必须与集群完全一致",
         "有小版本容差，但不匹配时行为可能异常。源码在命令失败时会额外检查版本并提示，"
         "所以看到「version mismatch」的提示时，先对齐版本再排查其他。",
         "pkg/virtctl/root.go:Execute"),
    ],
})

# ================================================================ m9 构建与调试
MODULES.append({
    "id": "m9",
    "nav": "构建与调试",
    "tag": "BUILD & DEBUG",
    "title": "从源码到可调试的集群，四步",
    "lead": "这一节解决一个很实际的问题：你改了代码，怎么把它跑起来、怎么确认改动生效、"
            "怎么在失控的控制器里定位问题。KubeVirt 的构建体系以 bazel 为主、go 为辅，"
            "测试分单测/集成/功能三层，调试手段则分散在 subresource、日志分级、"
            "以及「用 virtctl 把中间对象抓出来」这几条路上。",
    "analogy": "想成造一辆车并上路测试。"
               "bazel 是全自动流水线（一致性好、首次慢）；go build 是手工装配（快、但要自己保证环境）。"
               "单测是零件台架试验；集成测试是整车在厂区跑；功能测试是真的上公开道路跑十万公里。"
               "调试则是「在仪表盘上接诊断线」——KubeVirt 的「诊断线」就是 subresource 与分级日志。",
    "def": "构建：Makefile 是唯一入口，主路径是 `make generate` + `make bazel-build`；"
           "另有 `KUBEVIRT_NO_BAZEL=true` 的 go 路径用于快速迭代。产物是 5 个二进制 + 镜像。"
           "测试分三层：`go-test`/`bazel-test`（单测，按包并行）、"
           "`test-integration`（起 envtest，用真 apiserver 但假 kubelet）、"
           "`functest`（真集群，ginkgo 组织，tests/ 目录 {TF} 个测试文件）。"
           "调试手段四种：分级日志（V(1)~V(9)）、subresource 的 cluster profiler（pprof）、"
           "`virtctl objectgraph` 看对象关系、以及直接进 launcher 容器看 domain XML 与 qemu 进程。",
    "purpose": [
        ("t", "为什么主构建用 bazel 而不是 go build"),
        ("x", "因为 KubeVirt 的产物不只有 Go 二进制：还有容器镜像、CRD 的 yaml、"
              "protobuf 生成代码、mock 生成代码、swagger 文档。"
              "bazel 把这些放进同一张依赖图，做到「一次命令产出全部一致产物」，"
              "且能精确缓存（改一个包只重编它）。代价是首次构建慢、学习曲线陡。"),
        ("t", "为什么需要三层测试，不能只写单测"),
        ("x", "因为三层测的是不同东西。单测验证「函数逻辑」，但控制器的大部分 bug 在"
              "「多对象协作 + 时序 + 重试」上；集成测试用真 apiserver 能测到 watch/expectations 行为；"
              "功能测试才有真 kubelet、真 libvirt、真 QEMU。"
              "跳过中间层会导致「单测全绿但集群上起不来」——这在控制器项目里是常态。"),
        ("t", "为什么要有 cluster profiler 这个 subresource"),
        ("x", "因为控制面进程（virt-api/controller/handler）跑在 Pod 里，"
              "你没法直接 `go tool pprof` 连上去。profiler subresource 提供了一个"
              "「通过 apiserver 代理去抓 pprof 数据」的通道，且需要显式开 ClusterProfiler 特性开关——"
              "这是安全考虑：profiling 端点会暴露内部状态，不该默认开放。"),
        ("t", "为什么 ps 里能看到一堆 qemu 线程"),
        ("x", "因为 QEMU 是多线程程序：每个 vCPU 一个线程、IO 线程若干、"
              "主循环一个、以及 vhost 内核线程。KubeVirt 不做线程池复用，"
              "线程数与 vCPU 数、IO 线程策略直接相关。看到「线程数 ≈ vCPU 数 + 常数」是正常的。"),
    ],
    "files": [
        ("Makefile::make:generate",
         "代码生成总目标。包含 ginkgo 引导、generate.sh、bazel-generate（BUILD 文件）、"
         "以及 virt-template/common-instancetypes 的同步。改 API 类型后必须重跑。"),
        ("Makefile::make:go-test",
         "单测入口，走 hack/dockerized 进容器跑（保证环境一致）。"
         "设 KUBEVIRT_NO_BAZEL=true 可以绕开 bazel 直接用 go test。"),
        ("Makefile::make:test-integration",
         "集成测试。直接 `go test -race ./tests/integration/...`，"
         "用 envtest 起真 apiserver + etcd，但不需真节点。"),
        ("Makefile::make:functest",
         "功能测试。依赖已部署的集群，用 ginkgo 跑 tests/ 下的用例。"
         "这是唯一能验证「VM 真的能起来」的层。"),
        ("hack/dockerized::#kubevirt_builder_version=",
         "所有构建/测试的统一包装：在固定版本的构建容器里跑命令。"
         "「本地能编过、CI 编不过」的问题大多源于绕过了这个包装。"),
        ("tests/tests_suite_test.go:TestTests",
         "功能测试的唯一 Go 入口。所有 ginkgo 用例通过它启动——"
         "所以「只跑某个用例」要用 ginkgo 的 focus 参数而不是 go test -run。"),
        ("pkg/virt-api/rest/profiler.go:StartClusterProfilerHandler",
         "cluster profiler 的实现。它通过 apiserver 代理访问各组件 Pod 的 profiler 端口，"
         "抓取 CPU/heap profile。需要 ClusterProfiler 特性开关。"),
        ("pkg/virtctl/objectgraph/objectgraph.go:NewCommand",
         "对象关系图。排障第一步：确认 VM → VMI → Pod → PVC → DV 这条链上哪一环缺对象。"),
        ("pkg/virt-launcher/virtwrap/cli/libvirt.go:Connection",
         "调试时最常看的接口。想知道某个操作最后调了 libvirt 的什么方法，"
         "从这里找对应实现，再看它拼了什么 XML。"),
    ],
    "params": [
        ("--v / verbosity", "2", "pkg/virt-config/virt-config.go:DefaultVirtControllerLogVerbosity",
         "各组件默认日志级别都是 2。V(3) 开始出决策信息（如 Delaying pod creation），"
         "V(4) 出对象级细节。排障时先调到 4，别一上来就 9（日志量爆炸且影响性能）。"),
        ("ARTIFACTS", "未设", "Makefile::make:go-test-cache-save",
         "测试产物输出目录。CI 靠它收集 junit 与覆盖率。本地跑时设了便于看报告。"),
        ("WHAT", "未设（全部）", "Makefile::make:go-test",
         "限定只构建/测试哪些包。迭代时用 `WHAT=./pkg/virt-handler/...` 能省大量时间。"),
        ("KUBEVIRT_NO_BAZEL", "未设", "Makefile::make:go-build",
         "设为 true 走纯 go 构建路径，跳过 bazel。快速迭代用，但产物可能与 CI 不一致。"),
        ("ClusterProfiler", "false", "pkg/virt-api/rest/profiler.go::#feature gate must be enabled",
         "profiler subresource 的特性开关。默认关——因为 pprof 端点会暴露内部状态。"),
    ],
    "flow": [
        "① 开发：改代码 → `make generate`（改过 API 类型时必须）→ `make bazel-build` 或 `KUBEVIRT_NO_BAZEL=true make go-build`。",
        "② 构建走 hack/dockerized，在固定版本的构建容器里执行，保证与 CI 环境一致。",
        "③ 产物：virt-api / virt-controller / virt-handler / virt-launcher / virt-operator 五个二进制，再打进镜像。",
        "④ 部署：`make bazel-push-images` 推镜像，`make dump`（hack/dump.sh）把镜像与 manifest 装进集群。",
        "⑤ 单测：`make go-test`（或 bazel-test）。按包并行，失败会打印 ginkgo 的完整树。",
        "⑥ 集成：`make test-integration`。envtest 起真 apiserver + etcd，控制器连它跑，验证 watch/expectations/重试。",
        "⑦ 功能：`make functest`。对已部署集群跑 tests/ 下用例，ginkgo 组织，可 focus 单个 spec。",
        "⑧ 调试控制器：调高对应组件的 verbosity（改 KubeVirt CR 或 Deployment args），看 V(3)/V(4) 的决策日志。",
        "⑨ 调试执行层：kubectl exec 进 launcher 容器，看 domain XML（libvirt 的 dumpxml）、qemu 进程参数、serial 日志。",
        "⑩ 调试性能：开 ClusterProfiler 特性开关，用 profiler subresource 抓 pprof。",
        "⑪ 排障入口：先 `virtctl objectgraph` 看对象链完整不完整，再决定看哪一层日志。",
    ],
    "why": [
        ("t", "为什么所有构建都要过 hack/dockerized"),
        ("x", "因为 KubeVirt 依赖特定版本的 Go、protoc、bazel、以及一堆系统库。"
              "在宿主上直接构建，很容易出现「我这能编、CI 编不过」。"
              "dockerized 把工具链版本固化下来，让「本地通过」与「CI 通过」等价。"
              "代价是首次拉镜像慢，以及需要 docker/podman。"),
        ("t", "为什么集成测试要用真 apiserver"),
        ("x", "因为控制器的核心机制（informer 缓存、watch 事件顺序、resourceVersion 冲突、"
              "admission webhook 调用）都是 apiserver 的行为，用 mock client 测不出来。"
              "envtest 提供真 apiserver + etcd 但没有 kubelet/scheduler，"
              "正好覆盖「控制器逻辑」这一层而不引入节点依赖。"),
        ("t", "为什么功能测试要用 ginkgo 而不是标准 testing"),
        ("x", "因为功能测试的结构是「若干前置条件 → 一组操作 → 一组断言」，"
              "且大量用例共享 BeforeEach/AfterEach 的集群状态准备。"
              "ginkgo 的 Describe/Context/It 天然表达这个结构，"
              "还支持 focus、pending、并行分布。标准 testing 的表格驱动写这种场景很别扭。"),
        ("t", "为什么排障要先看 objectgraph 再看日志"),
        ("x", "因为大部分「VM 起不来」是「某个对象不存在」或「某个对象状态不对」，"
              "而不是「代码有 bug」。先确认对象链完整（VM → VMI → Pod → PVC），"
              "能在一分钟内排除掉一半可能性，比翻日志快得多。"),
    ],
    "pitfalls": [
        ("改了 API 类型但没跑 make generate",
         "会编译失败或行为诡异：deepcopy、openapi、client 代码都是生成的，不重新生成就对不上。"
         "看到「方法不存在」或「字段没被序列化」时，先怀疑忘了 generate。",
         "Makefile::make:generate"),
        ("用 go test -run 想跑单个功能测试",
         "功能测试只有一个 Go 测试函数 TestTests，所有 ginkgo 用例都在它里面。"
         "要用 ginkgo 的 --focus 或环境变量来筛，go test -run 只能全跑或全不跑。",
         "tests/tests_suite_test.go:TestTests"),
        ("以为调高 verbosity 不影响性能",
         "日志量大时会有实际影响：格式化、IO、以及某些日志会读对象（如 Object(vmi) 会序列化）。"
         "生产环境长期开 V(4) 是不推荐的，排障完要调回。",
         "pkg/virt-config/virt-config.go:DefaultVirtControllerLogVerbosity"),
        ("在宿主上直接 go build 然后就报「找不到包」",
         "KubeVirt 用 vendor 目录 + 特定的 build tag。直接 go build 可能因为 GOFLAGS 或 tag 不对而失败。"
         "用 hack/dockerized 或至少参考 hack/build-go.sh 里的环境变量设置。",
         "Makefile::make:go-build"),
        ("profiler 抓不到数据就以为代码有问题",
         "先确认 ClusterProfiler 特性开关开了，且目标组件确实在处理请求。"
         "profiler 是通过 apiserver 代理到 Pod 的，网络策略或 PSA 都可能拦住它。",
         "pkg/virt-api/rest/profiler.go:StartClusterProfilerHandler"),
    ],
})