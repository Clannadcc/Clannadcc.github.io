# -*- coding: utf-8 -*-
"""模块 4-9 的内容（协议栈 / 执行引擎 / 高性能 / 资源控制 / 运维 / 构建测试）。"""
from refs import ref, line_ref, flag, dflt, gate, loc

CFG = "staging/src/k8s.io/apiserver/pkg/server/config.go"
STORE = "staging/src/k8s.io/apiserver/pkg/storage/etcd3/store.go"
REG = "staging/src/k8s.io/apiserver/pkg/registry/generic/registry/store.go"

M4 = {
    "id": "m4",
    "nav": "04 协议栈：REST 与 watch",
    "tag": "PROTOCOL",
    "title": "对外只有一种协议：带 watch 的 REST",
    "lead": "K8s 的 API 不是 gRPC，也不是自定义二进制协议，而是一个长得像普通 REST、但多了一个「订阅」能力的 HTTP 服务。所有客户端 —— kubectl、kubelet、控制器、你的 Operator —— 用的都是同一套。",
    "analogy": "像图书馆的借阅系统：普通 REST 是「你去柜台问一次，我答一次」；watch 是「你办一张订阅卡，之后每进一本新书我就推给你」，而且这张卡可以带「从第 1024 号新书开始推」的断点。",
    "def": "资源路径固定为 <code>/api/v1/…</code>（核心组）与 <code>/apis/&lt;group&gt;/&lt;version&gt;/…</code>（扩展组），动词靠 HTTP 方法表达，子资源用路径后缀（<code>/status</code>、<code>/scale</code>、<code>/binding</code>、<code>/proxy</code>）。列表接口加 <code>?watch=true</code> 就变成流式订阅。",
    "purpose": [
        {"t": "p", "x": "这套协议的设计目标是「任何语言、任何年代的工具都能接」：用 URL 表达资源，用 JSON 表达结构，用 HTTP 状态码表达结果。gRPC 只出现在内部（kubelet↔CRI、apiserver↔webhook 的部分场景），从不暴露给用户。"},
        {"t": "tbl", "head": ["能力", "怎么表达", "源码"], "rows": [
            ["创建", "POST 集合路径", ref("staging/src/k8s.io/apiserver/pkg/endpoints/handlers/create.go", "CreateResource")],
            ["读取", "GET 单对象 / 集合", ref("staging/src/k8s.io/apiserver/pkg/endpoints/handlers/get.go", "GetResource")],
            ["更新", "PUT 单对象（带 resourceVersion）", ref("staging/src/k8s.io/apiserver/pkg/endpoints/handlers/update.go", "UpdateResource")],
            ["订阅", "GET + ?watch=true + resourceVersion", ref("staging/src/k8s.io/apiserver/pkg/storage/cacher/cacher.go", "Watch")],
            ["子资源", "路径后缀，独立鉴权", ref("staging/src/k8s.io/apiserver/pkg/endpoints/installer.go", "registerResourceHandlers")],
            ["发现", "/api、/apis、/openapi/v2|v3", ref("staging/src/k8s.io/apiserver/pkg/endpoints/installer.go", "Install")],
        ]},
        {"t": "note", "kind": "src", "x": "默认序列化是 JSON，但集群内部组件协商成 protobuf：<code>" + line_ref("staging/src/k8s.io/apimachinery/pkg/runtime/types.go", 48, "application/vnd.kubernetes.protobuf") + "</code>。这是「对外好接、对内省带宽」的折中。"},
    ],
    "files": [
        {"loc": ref("staging/src/k8s.io/apiserver/pkg/endpoints/installer.go", "registerResourceHandlers"), "what": "把一个资源的所有动词挂成路由，~700 行，是理解 URL 规则的唯一入口"},
        {"loc": ref("staging/src/k8s.io/apiserver/pkg/endpoints/handlers/get.go", "GetResource"), "what": "读：区分单对象/集合、是否 watch、是否分页"},
        {"loc": ref("staging/src/k8s.io/apiserver/pkg/endpoints/handlers/update.go", "UpdateResource"), "what": "更新：PUT 与 PATCH 的分流"},
        {"loc": ref("staging/src/k8s.io/apiserver/pkg/storage/cacher/cacher.go", "Watch"), "what": "watch 服务端实现：补历史 + 订阅增量"},
        {"loc": ref("staging/src/k8s.io/cri-api/pkg/apis/services.go", "RuntimeService"), "what": "内部 gRPC：kubelet 调运行时的接口定义"},
    ],
    "params": [
        {"name": "--min-request-timeout", "default": "1800", "loc": line_ref("staging/src/k8s.io/apiserver/pkg/server/config.go", 479, "MinRequestTimeout"), "note": "watch 的 timeoutSeconds 下限；服务端会在此之后主动断开，让客户端重连以分摊负载"},
        {"name": "--request-timeout", "default": "60s", "loc": line_ref("staging/src/k8s.io/apiserver/pkg/server/config.go", 478, "RequestTimeout"), "note": "非长请求写超时；watch/exec/attach 被识别为长请求，豁免"},
        {"name": "--max-request-body-bytes", "default": "3MiB", "loc": line_ref("staging/src/k8s.io/apiserver/pkg/server/config.go", 499, "MaxRequestBodyBytes"), "note": "超过直接 413，注释解释了为什么是 1.5MB 的两倍"},
    ],
    "flow": [
        "客户端 GET /api/v1/pods?watch=true&resourceVersion=100&timeoutSeconds=300",
        "过滤器链 → RequestInfo 解析出（组、版本、资源、子资源、动词）",
        "handler 判断 watch=true → 走 serveWatch 分支，而不是普通 List",
        "Cacher.Watch：从缓存补齐 rv>100 的历史事件 → 注册 watcher → 流式写回，事件之间用换行分隔",
        "到达 timeoutSeconds 或客户端断开 → 关闭流；客户端带最新 resourceVersion 重连",
    ],
    "why": [
        {"t": "p", "x": "<b>为什么不直接用 gRPC？</b>因为 K8s 要支持浏览器、curl、任何语言的裸 HTTP 客户端，还要能被七层负载均衡、被 API 网关鉴权、被审计系统抓包。REST 的「笨」在这里是优点。"},
        {"t": "p", "x": "<b>为什么 watch 必须带 timeoutSeconds？</b>否则一条连接永远挂着，apiserver 重启时就要同时处理几十万条重连。主动断开让重连在时间上被摊平 —— 这是一个「用客户端重连换服务端平滑」的经典取舍。"},
        {"t": "p", "x": "<b>为什么会有 bookmark 事件？</b>长时间没有真实事件时，服务端定期推一个只带 resourceVersion 的 bookmark，让客户端知道「我还活着，版本到这儿了」，避免客户端误判断流。"},
    ],
    "pitfalls": [
        {"wrong": "K8s API 是 gRPC", "right": "对外是 REST/JSON；gRPC 只在 CRI、部分 webhook 和聚合层内部使用。", "loc": ref("staging/src/k8s.io/cri-api/pkg/apis/services.go", "RuntimeService")},
        {"wrong": "watch 是 WebSocket", "right": "是 chunked HTTP 响应流，JSON 模式下每行一个对象。用 curl 就能看到。", "loc": ref("staging/src/k8s.io/apiserver/pkg/storage/cacher/cacher.go", "Watch")},
        {"wrong": "PATCH 和 PUT 等价", "right": "PUT 是整体替换且必须带 resourceVersion；PATCH 支持 merge/strategic/json-patch/apply，语义和冲突检测都不同。", "loc": ref("staging/src/k8s.io/apiserver/pkg/endpoints/handlers/update.go", "UpdateResource")},
    ],
}

M5 = {
    "id": "m5",
    "nav": "05 执行引擎：kubelet",
    "tag": "EXECUTION",
    "title": "kubelet 不认识 Docker，只认识 CRI",
    "lead": "kubelet 是唯一真正「动手」的组件。它的工作方式不是「接受命令」，而是「不停对比」：期望状态在 apiserver 里，实际状态在容器运行时里，它负责把两者抹平。",
    "analogy": "车间主任每天早上不看订单，而是走到车间里数一遍：应该有 3 台机器在转，实际转了 2 台，那第 3 台是没开机还是坏了？然后决定去开机还是去修。他不需要知道机器是哪个厂牌的（CRI 抽象）。",
    "def": "kubelet 的主循环 <code>syncLoop</code> 是一个 <code>select</code>，监听四类事件：配置变更（来自 apiserver 的 Pod 更新）、定时 sync、housekeeping、PLEG（容器生命周期事件）。每个 Pod 有一个工作队列，保证同一 Pod 的 sync 串行。",
    "purpose": [
        {"t": "p", "x": "kubelet 只做三件事：<b>发现</b>（哪些 Pod 归我）、<b>对比</b>（期望 vs 实际）、<b>执行</b>（调 CRI 抹平差异）。所有「业务逻辑」（镜像怎么拉、卷怎么挂、探针怎么跑）都在这一层，所以说它是 K8s 里最复杂的单文件进程。"},
        {"t": "note", "kind": "comment", "x": "syncLoop 里有一句很好的注释：「A one-second period is sufficient because the sync interval is defaulted to 10s.」（" + line_ref("pkg/kubelet/kubelet.go", 2917, "A one-second period is sufficient") + "）—— 解释了为什么 ticker 是 1s 而实际对账是 10s。"},
        {"t": "tbl", "head": ["机制", "周期/默认值", "源码"], "rows": [
            ["syncLoop 心跳 ticker", "1s", line_ref("pkg/kubelet/kubelet.go", 2919, "time.NewTicker(time.Second)")],
            ["housekeeping", "2s", line_ref("pkg/kubelet/kubelet.go", 191, "housekeepingPeriod = time.Second * 2")],
            ["PLEG relist（兜底巡检）", "1s", line_ref("pkg/kubelet/kubelet.go", 223, "genericPlegRelistPeriod")],
            ["PLEG 判定「卡住」阈值", "3m", line_ref("pkg/kubelet/kubelet.go", 224, "genericPlegRelistThreshold")],
            ["全量对账 SyncFrequency", "1m", dflt("pkg/kubelet/apis/config/v1beta1/defaults.go", "SyncFrequency")],
            ["单次 CRI 调用超时", "2m", dflt("pkg/kubelet/apis/config/v1beta1/defaults.go", "RuntimeRequestTimeout")],
        ]},
    ],
    "files": [
        {"loc": ref("pkg/kubelet/kubelet.go", "syncLoopIteration"), "what": "四路 select：配置 / 定时 / housekeeping / PLEG"},
        {"loc": ref("pkg/kubelet/pleg/generic.go", "Relist"), "what": "PLEG 的核心：定期全量列举容器，与上次比对生成事件"},
        {"loc": ref("pkg/kubelet/kuberuntime/kuberuntime_manager.go", "computePodActions"), "what": "决定「要杀谁、要建谁、要重启谁」"},
        {"loc": ref("pkg/kubelet/kuberuntime/kuberuntime_manager.go", "SyncPod"), "what": "九步事务的执行体"},
        {"loc": ref("pkg/kubelet/status/status_manager.go", "SetPodStatus"), "what": "把本地状态汇总后回写 apiserver（这里最容易产生「状态延迟」）"},
        {"loc": ref("pkg/kubelet/cm/container_manager_linux.go", "Start"), "what": "cgroup 层级与资源约束的初始化"},
    ],
    "params": [
        {"name": "SyncFrequency", "default": "1m", "loc": dflt("pkg/kubelet/apis/config/v1beta1/defaults.go", "SyncFrequency"), "note": "全量对账周期，调小会增加 apiserver 压力"},
        {"name": "NodeStatusUpdateFrequency", "default": "10s", "loc": dflt("pkg/kubelet/apis/config/v1beta1/defaults.go", "NodeStatusUpdateFrequency"), "note": "节点状态上报；必须小于 controller 的 nodeMonitorGracePeriod，否则节点会「假死」"},
        {"name": "RuntimeRequestTimeout", "default": "2m", "loc": dflt("pkg/kubelet/apis/config/v1beta1/defaults.go", "RuntimeRequestTimeout"), "note": "拉大镜像时最先撞到这个超时，表现为 SyncPod 反复失败"},
        {"name": "MaxPods", "default": "110", "loc": dflt("pkg/kubelet/apis/config/v1beta1/defaults.go", "MaxPods"), "note": "影响节点容量与 Pod CIDR 规划；改它要同步改 CNI 的 IP 池"},
        {"name": "ContainerRuntimeEndpoint", "default": "unix:///run/containerd/containerd.sock", "loc": dflt("pkg/kubelet/apis/config/v1beta1/defaults.go", "ContainerRuntimeEndpoint"), "note": "1.38 里 dockershim 早已移除，默认就是 containerd"},
        {"name": "CgroupDriver", "default": "cgroupfs", "loc": dflt("pkg/kubelet/apis/config/v1beta1/defaults.go", "CgroupDriver"), "note": "源码默认 cgroupfs，但 kubeadm 会写成 systemd；两者混用会导致「资源限制不生效」"},
    ],
    "flow": [
        "输入：podManager 里出现一个 nodeName=本机 的 Pod（来自 apiserver watch）",
        "处理：HandlePodAdditions → 放进 podWorkers 队列 → 该 Pod 的 worker goroutine 串行执行 SyncPod",
        "SyncPod 内部：computePodActions 对比期望与实际 → 拉镜像 → 建/删 sandbox → 建/启容器 → 更新状态",
        "输出：CRI 调用（RunPodSandbox / CreateContainer / StartContainer），状态经 statusManager 回写 apiserver",
    ],
    "why": [
        {"t": "p", "x": "<b>为什么要 PLEG 这层「多余的巡检」？</b>因为容器可能被外部杀掉（OOM、docker kill、运行时崩溃），CRI 不会主动通知 kubelet。PLEG 定期 relist 是唯一能发现「静默死亡」的手段，1s 的周期是「及时发现」与「别把运行时打爆」的折中。"},
        {"t": "p", "x": "<b>为什么每个 Pod 要串行 sync？</b>并发 sync 同一个 Pod 会导致「A 刚建好容器、B 认为该删」的竞态。工作队列 + 单 worker 把并发问题变成排队问题。"},
        {"t": "p", "x": "<b>为什么 SyncPod 不做回滚？</b>因为容器世界没有事务。删掉的容器、拉了一半的镜像都无法「撤销」。唯一可行的策略是幂等重试：每次从当前实际状态重新计算差异。"},
    ],
    "pitfalls": [
        {"wrong": "kubelet 通过 Docker API 操作容器", "right": "只通过 CRI gRPC。dockershim 已在 1.24 移除，现在默认端点就是 containerd 的 socket。", "loc": dflt("pkg/kubelet/apis/config/v1beta1/defaults.go", "ContainerRuntimeEndpoint")},
        {"wrong": "Pod 状态是实时的", "right": "状态要经过 PLEG 发现 → kubelet 汇总 → statusManager 批量回写，天然有秒级延迟。看到的 Running 可能已经死了 1 秒。", "loc": ref("pkg/kubelet/status/status_manager.go", "SetPodStatus")},
        {"wrong": "改了 limits 会立刻生效", "right": "普通容器要重建才生效；只有开了 InPlacePodVerticalScaling 且运行时支持，才会原地 resize（代码里那条 UpdateActuatedPodLevelResources 分支）。", "loc": ref("pkg/kubelet/kuberuntime/kuberuntime_manager.go", "SyncPod")},
    ],
}

M6 = {
    "id": "m6",
    "nav": "06 高性能路径",
    "tag": "PERFORMANCE",
    "title": "「快」不是形容词，是四个具体机制",
    "lead": "K8s 能撑住几千节点，不是因为 Go 快，而是因为它把「贵操作」全部换成了「便宜操作」。这一节只讲机制，不讲体感。",
    "analogy": "像一家餐厅：不是让厨师变快，而是①提前备菜（缓存）②不把所有菜都做一遍（抽样）③按桌号排队而不是挤在窗口（公平排队）④菜单用缩写而不是全文（protobuf）。",
    "def": "四个机制：<b>三级缓存</b>（watch cache → informer → 调度器快照）、<b>采样</b>（只评估一部分节点）、<b>公平排队</b>（APF 按优先级分配并发）、<b>批量复用</b>（一次调度结果服务多个 Pod）。每一个都能在源码里指到具体几行。",
    "purpose": [
        {"t": "tbl", "head": ["机制", "解决什么", "源码位置", "量化"], "rows": [
            ["watch cache", "N 个客户端 → 1 条 etcd watch", ref("staging/src/k8s.io/apiserver/pkg/storage/cacher/cacher.go", "dispatchEvents"), "LIST 从 O(etcd读) 变成 O(内存拷贝)"],
            ["informer 本地缓存", "控制器不用每次问 apiserver", ref("staging/src/k8s.io/client-go/tools/cache/reflector.go", "ListAndWatch"), "读走本地 map，写才发请求"],
            ["节点采样", "过滤复杂度 O(N) 的节点数 N", ref("pkg/scheduler/algorithm.go", "numFeasibleNodesToFind"), "500 节点只评 46%，下限 100"],
            ["first-fit 提前返回", "可行节点唯一时免打分", ref("pkg/scheduler/algorithm.go", "SchedulePod"), "命中时整段打分被跳过"],
            ["APF 公平排队", "一个客户端打爆全局", ref("staging/src/k8s.io/apiserver/pkg/util/flowcontrol/apf_filter.go", "New"), "按 share 分配，exempt 不排队"],
            ["protobuf", "内部组件带宽与解码开销", line_ref("staging/src/k8s.io/apimachinery/pkg/runtime/types.go", 48, "vnd.kubernetes.protobuf"), "同一对象体积显著小于 JSON"],
            ["OpportunisticBatching", "同批 Pod 重复调度计算", "pkg/features/kube_features.go:" + str(gate("OpportunisticBatching")["line"]), "1.35 起默认开"],
            ["PLEGOnDemandRelist", "单个 Pod 变化触发全量 relist", "pkg/features/kube_features.go:" + str(gate("PLEGOnDemandRelist")["line"]), "1.36 起默认开"],
        ]},
        {"t": "note", "kind": "src", "x": "采样公式不是经验值，是源码常量：<code>percentage = max(int32(50)-numAllNodes/125, minFeasibleNodesPercentageToFind)</code>（" + line_ref("pkg/scheduler/algorithm.go", 682, "numAllNodes/125") + "），下限常量 5 在 " + line_ref("pkg/scheduler/schedule_one.go", 59, "minFeasibleNodesPercentageToFind = 5") + "，最少节点数 100 在 " + line_ref("pkg/scheduler/schedule_one.go", 54, "minFeasibleNodesToFind = 100") + "。"},
    ],
    "files": [
        {"loc": ref("staging/src/k8s.io/apiserver/pkg/storage/cacher/cacher.go", "processEvent"), "what": "事件入缓存并推进 resourceVersion"},
        {"loc": ref("staging/src/k8s.io/client-go/tools/cache/shared_informer.go", "AddEventHandler"), "what": "一个 informer 多个消费者，是「共享」的含义"},
        {"loc": ref("pkg/scheduler/algorithm.go", "findNodesThatPassFilters"), "what": "并发跑 Filter 插件，配合 nodeFilterCoordinator 提前收工"},
        {"loc": ref("staging/src/k8s.io/apiserver/pkg/util/flowcontrol/fairqueuing/queueset/queueset.go", "StartRequest"), "what": "请求在队列里等 seat 的入口"},
        {"loc": ref("staging/src/k8s.io/apiserver/pkg/server/filters/priority-and-fairness.go", "WithPriorityAndFairness"), "what": "APF 的 HTTP 层包装"},
    ],
    "params": [
        {"name": "PercentageOfNodesToScore", "default": "0（自适应）", "loc": "pkg/scheduler/apis/config/types.go:265", "note": "0 = 用公式算；设成 100 = 全量（小集群排障时这么干）"},
        {"name": "minFeasibleNodesToFind", "default": "100", "loc": line_ref("pkg/scheduler/schedule_one.go", 54, "minFeasibleNodesToFind = 100"), "note": "无论百分比多小，至少找这么多；这是「小集群不受采样影响」的保证"},
        {"name": "NominalConcurrencyShares(system)", "default": "30", "loc": line_ref("staging/src/k8s.io/apiserver/pkg/apis/flowcontrol/bootstrap/default.go", 174, "NominalConcurrencyShares: ptr.To(int32(30))"), "note": "APF 里 system 优先级的并发份额，按比例分配 seat"},
        {"name": "--watch-cache", "default": "true", "loc": flag("watch-cache"), "note": "关掉等于放弃最大的一层加速"},
    ],
    "flow": [
        "一次 LIST：客户端 → Cacher.GetList → 内存快照（不碰 etcd）→ 序列化返回",
        "一次调度：PriorityQueue.Pop → 快照 UpdateSnapshot → findNodesThatFitPod（抽样 N 个）→ 并发 Filter → 提前收工 → 打分 → 选优",
        "一次写入风暴：APF 按 FlowSchema 分类 → 优先级队列 → 按 share 发 seat → 超时仍未拿到则 429",
    ],
    "why": [
        {"t": "p", "x": "<b>为什么采样不会调错？</b>因为打分只影响「在多个可行节点里挑哪个」，不影响「能不能调度」。抽样只损失最优性，不损失正确性 —— 这是它敢默认开启的前提。"},
        {"t": "p", "x": "<b>为什么 APF 比 max-inflight 好？</b>max-inflight 是一刀切：一个客户端占满 400 个并发，其他人全排队。APF 先分类再排队，坏客户端只会饿死自己那一档，list-watch 这类关键流量有独立份额。"},
        {"t": "p", "x": "<b>为什么 watch cache 不是「可有可无的优化」？</b>因为 LIST 的复杂度是 O(对象数)，而 watch 是 O(变化数)。没有缓存，任何一次全量 LIST 都会变成对 etcd 的全表扫描。"},
    ],
    "pitfalls": [
        {"wrong": "调大 --max-requests-inflight 就能提升吞吐", "right": "APF 开启时这个参数根本不生效（config.go 里是 if/else 两个分支）。要调的是 FlowSchema 的 share。", "loc": line_ref("staging/src/k8s.io/apiserver/pkg/server/config.go", 1105, "WithPriorityAndFairness")},
        {"wrong": "调度慢就加 scheduler 副本", "right": "默认只有一个 scheduler 在选主工作，加副本只是加备胎。要提速得看是不是 filter 插件太重或节点太多。", "loc": ref("pkg/scheduler/scheduler.go", "Run")},
        {"wrong": "feature gate 是编译开关", "right": "全是运行时判断。关掉只是让代码走 else 分支，二进制里两份逻辑都在。", "loc": "pkg/features/kube_features.go:" + str(gate("OpportunisticBatching")["line"])},
    ],
}

M7 = {
    "id": "m7",
    "nav": "07 资源控制",
    "tag": "QOS",
    "title": "requests 决定去哪，limits 决定怎么死",
    "lead": "资源控制有四道闸：调度（去哪台机器）、cgroup（用多少）、驱逐（不够了杀谁）、准入配额（能不能建）。四道闸用的不是同一个数字。",
    "analogy": "像公司订工位：requests 是你跟行政说「我必须有个座位」（行政按这个安排楼层），limits 是你桌子的大小（超了就得站着干活），驱逐是公司裁员时先裁谁（没座位的先走）。",
    "def": "QoS 三档由 requests 与 limits 的关系自动推导，不需要你填：<b>Guaranteed</b>（每个容器都设了且 requests==limits）、<b>BestEffort</b>（全都没设）、<b>Burstable</b>（其余）。它决定 OOM 时的击杀顺序和驱逐优先级。",
    "purpose": [
        {"t": "tbl", "head": ["闸门", "依据", "源码"], "rows": [
            ["调度", "sum(requests) ≤ node allocatable", ref("pkg/scheduler/algorithm.go", "findNodesThatFitPod")],
            ["cgroup 限制", "limits（CPU 用 quota 限流，内存用 limit 触发 OOM）", ref("pkg/kubelet/cm/container_manager_linux.go", "Start")],
            ["驱逐", "节点压力 + QoS 排序 + 优先级", ref("pkg/kubelet/eviction/eviction_manager.go", "synchronize")],
            ["API 配额", "ResourceQuota / LimitRange（准入阶段拒绝）", ref("pkg/registry/core/pod/storage/storage.go", "NewStorage")],
            ["API 限流", "APF 的 FlowSchema + 优先级 share", ref("staging/src/k8s.io/apiserver/pkg/util/flowcontrol/apf_filter.go", "New")],
        ]},
        {"t": "note", "kind": "src", "x": "QoS 是算出来的，不是标的：<code>" + ref("pkg/apis/core/v1/helper/qos/qos.go", "ComputePodQOS") + "</code> 逐容器比较 requests 与 limits，最后归到三档之一。"},
    ],
    "files": [
        {"loc": ref("pkg/apis/core/v1/helper/qos/qos.go", "ComputePodQOS"), "what": "QoS 判定：Guaranteed / Burstable / BestEffort"},
        {"loc": ref("pkg/kubelet/eviction/eviction_manager.go", "synchronize"), "what": "驱逐主循环：按阈值与优先级选牺牲者"},
        {"loc": "pkg/kubelet/eviction/defaults_linux.go:22", "what": "默认硬驱逐阈值表（memory.available=100Mi 等）"},
        {"loc": ref("pkg/kubelet/cm/container_manager_linux.go", "Start"), "what": "cgroup 树与 QoS 层级"},
        {"loc": line_ref("staging/src/k8s.io/apiserver/pkg/apis/flowcontrol/bootstrap/default.go", 169, "SuggestedPriorityLevelConfigurationSystem"), "what": "APF 默认优先级额度表"},
    ],
    "params": [
        {"name": "evictionHard.memory.available", "default": "100Mi", "loc": line_ref("pkg/kubelet/eviction/defaults_linux.go", 23, "100Mi"), "note": "节点剩余内存低于它就开始杀 Pod；设太大容易误杀，太小容易整机 OOM"},
        {"name": "evictionHard.nodefs.available", "default": "10%", "loc": line_ref("pkg/kubelet/eviction/defaults_linux.go", 24, "10%"), "note": "磁盘压力阈值，日志写爆磁盘时最先触发"},
        {"name": "EvictionPressureTransitionPeriod", "default": "5m", "loc": dflt("pkg/kubelet/apis/config/v1beta1/defaults.go", "EvictionPressureTransitionPeriod"), "note": "压力解除后要观察这么久才撤销污点，防止抖动"},
        {"name": "ContainerLogMaxFiles", "default": "5", "loc": dflt("pkg/kubelet/apis/config/v1beta1/defaults.go", "ContainerLogMaxFiles"), "note": "配合 ContainerLogMaxSize=10Mi，决定单个容器日志上限"},
        {"name": "NominalConcurrencyShares(node-high)", "default": "40", "loc": line_ref("staging/src/k8s.io/apiserver/pkg/apis/flowcontrol/bootstrap/default.go", 191, "NominalConcurrencyShares: ptr.To(int32(40))"), "note": "节点心跳有独立份额，避免被业务流量挤掉导致误判 NotReady"},
    ],
    "flow": [
        "建 Pod：准入检查 ResourceQuota/LimitRange → 不满足直接 403，连 etcd 都到不了",
        "调度：按 requests 过滤节点（不是 limits）→ 因此 requests 设小会让节点超卖",
        "运行：cgroup 按 limits 设上限；CPU 超了被 throttle（不变慢而是变「卡」），内存超了被 OOMKill",
        "压力：kubelet 按 memory.available 阈值触发驱逐 → 先杀 BestEffort、再 Burstable 中超额最多的、最后 Guaranteed",
    ],
    "why": [
        {"t": "p", "x": "<b>为什么 requests 和 limits 要分开？</b>因为「保证」和「上限」是两件事。requests 参与调度（保证有位置），limits 参与运行时（防止失控）。合成一个数，要么浪费资源，要么无法超卖。"},
        {"t": "p", "x": "<b>为什么 CPU 超限是限流而内存超限是杀进程？</b>因为 CPU 是可压缩资源（少给点时间片还能跑），内存是不可压缩的（拿不回来只能杀）。这个区分写在 cgroup 的机制里，不是 K8s 的选择。"},
        {"t": "p", "x": "<b>为什么驱逐要看 QoS？</b>因为要让「给了保证」的负载活得更久。BestEffort 没有 requests，对节点没有任何承诺，天然第一个被牺牲。"},
    ],
    "pitfalls": [
        {"wrong": "limits 是「最多能用这么多」，所以设大点没坏处", "right": "limits 直接影响 QoS 档位与驱逐顺序；CPU limit 还会带来 throttling，很多延迟问题根源就是把 CPU limit 设得离 requests 太近。"},
        {"wrong": "requests 设小点，调度更容易成功", "right": "代价是节点超卖，实际运行时互相抢，最后大家一起变慢甚至被 OOM。requests 应该接近真实使用量。"},
        {"wrong": "BestEffort 不占资源", "right": "它不参与调度计算，但跑起来照样吃 CPU/内存，只是被杀时排第一。"},
    ],
}

M8 = {
    "id": "m8",
    "nav": "08 CLI 与运维入口",
    "tag": "OPERATIONS",
    "title": "排障的三把钥匙：describe、events、日志级别",
    "lead": "K8s 的排障不是靠猜，而是靠「在正确的层看正确的信号」。这一节把常用入口和它们背后的源码对应起来。",
    "analogy": "像查快递：describe 是看运单状态，events 是看物流轨迹，logs 是看包裹里的东西，metrics 是看仓库吞吐。用错工具就会得出「一切正常」的错觉。",
    "def": "kubectl 是纯客户端，它做的所有事最终都是一次 REST 调用（apply 甚至是「先 GET 再 PATCH」）。所谓「kubectl 的能力」其实是 apiserver 的能力，加上客户端的发现机制（discovery + RESTMapper）拼出来的。",
    "purpose": [
        {"t": "tbl", "head": ["入口", "看到什么", "对应源码"], "rows": [
            ["kubectl describe", "对象当前字段 + 关联 Events", ref(REG, "Get")],
            ["kubectl logs", "apiserver 代理到 kubelet 的 /logs/ 端点", line_ref("pkg/kubelet/server/server.go", 587, "InstallAuthRequiredHandlers")],
            ["kubectl exec/attach", "升级为 SPDY/WebSocket 流", ref("staging/src/k8s.io/apiserver/pkg/endpoints/handlers/get.go", "GetResource")],
            ["kubelet /metrics", "Prometheus 指标（含 PLEG、sync 耗时）", ref("pkg/kubelet/server/server.go", "Server")],
            ["apiserver /metrics", "请求延迟、APF 队列、etcd 延迟", line_ref("staging/src/k8s.io/apiserver/pkg/server/config.go", 473, "EnableProfiling")],
            ["--v / --vmodule", "组件内部日志级别", "k8s.io/component-base/logs"],
        ]},
        {"t": "note", "kind": "src", "x": "kubelet 的 HTTP 服务分三组安装：不需要认证的（healthz）、需要认证的（pods/logs/exec/metrics）、以及调试用（pprof，受 <code>enable-debugging-handlers</code> 控制）。见 <code>" + line_ref("pkg/kubelet/server/server.go", 487, "InstallAuthNotRequiredHandlers") + "</code> 与 <code>" + line_ref("pkg/kubelet/server/server.go", 718, "InstallDebuggingDisabledHandlers") + "</code>。"},
    ],
    "files": [
        {"loc": ref("cmd/kubectl/kubectl.go", "main"), "what": "kubectl 入口；真正的命令树在 staging/src/k8s.io/kubectl"},
        {"loc": ref("pkg/kubelet/server/server.go", "Server"), "what": "kubelet 的 HTTP 服务，运维接口全在这里"},
        {"loc": ref("staging/src/k8s.io/apiserver/pkg/storage/etcd3/store.go", "Get"), "what": "describe 背后那次真实的读"},
        {"loc": ref("staging/src/k8s.io/client-go/tools/cache/reflector.go", "Run"), "what": "控制器侧 watch 重连逻辑，排查「控制器不工作了」要看它"},
    ],
    "params": [
        {"name": "--v", "default": "0", "loc": "cmd/kubelet/app/options/options.go（日志级别 flag 由 component-base/logs 注册）", "note": "调到 4 以上才能看到调度/同步的决策细节，生产慎用"},
        {"name": "EnableProfiling", "default": "true", "loc": line_ref("staging/src/k8s.io/apiserver/pkg/server/config.go", 473, "EnableProfiling"), "note": "默认开启 /debug/pprof，生产环境是否关闭属于安全策略问题"},
        {"name": "HealthzPort", "default": "10248", "loc": dflt("pkg/kubelet/apis/config/v1beta1/defaults.go", "HealthzPort"), "note": "探活打这个端口，它不要求认证"},
    ],
    "flow": [
        "kubectl describe pod → GET 对象 + GET events（fieldSelector 过滤 involvedObject）",
        "kubectl logs → GET /api/v1/namespaces/x/pods/y/log → apiserver 反向代理到 kubelet:10250/logs/ → kubelet 读容器运行时日志文件",
        "kubectl exec → 协议升级 → apiserver 与 kubelet 建流 → kubelet 调 CRI ExecSync/Exec",
    ],
    "why": [
        {"t": "p", "x": "<b>为什么 kubectl 什么都能干，却什么业务逻辑都没有？</b>因为它把「资源是什么」交给 discovery（读 /api、/apis），把「怎么改」交给 patch 类型。加一个 CRD，kubectl 立刻就能操作它，不需要升级 kubectl。这就是 RESTMapper 的价值。"},
    ],
    "pitfalls": [
        {"wrong": "kubectl logs 读的是节点上的文件", "right": "严格说，是 apiserver 代理到 kubelet，kubelet 再向运行时/日志目录取。所以 kubelet 挂了 kubectl logs 也会失败。", "loc": ref("pkg/kubelet/server/server.go", "Server")},
        {"wrong": "kubectl apply 是纯客户端操作", "right": "apply 需要先 GET 现有对象算 patch（server-side apply 则把合并交给 apiserver），字段冲突就是这么产生的。"},
        {"wrong": "看 Events 就够了", "right": "Events 默认只保留 1 小时（由 apiserver 的 event TTL 控制），错过窗口就查不到；长期观测要靠 metrics 或外部采集。"},
    ],
}

M9 = {
    "id": "m9",
    "nav": "09 构建、测试与调试",
    "tag": "BUILD",
    "title": "只编译你要的那一个二进制",
    "lead": "K8s 仓库大到不该整体编译。它的构建系统围绕一个变量设计：WHAT。",
    "analogy": "像宜家的仓库：不会把整个仓库搬到你家，而是按货号取件（WHAT=cmd/kubelet），需要说明书才取说明书（WHAT=cmd/kubectl）。",
    "def": "<code>make all WHAT=cmd/kubelet</code> 会调用 <code>hack/make-rules/build.sh</code>，只构建指定包；<code>DBG=1</code> 保留调试符号（默认加 <code>-s -w</code> 剥离）。测试走 <code>hack/make-rules/test.sh</code>，参数通过 <code>KUBE_TEST_ARGS</code> 透传给 <code>go test</code>。",
    "purpose": [
        {"t": "tbl", "head": ["目的", "命令", "实现"], "rows": [
            ["编译单个组件", "make all WHAT=cmd/kubelet", line_ref("build/root/Makefile", 97, "hack/make-rules/build.sh")],
            ["保留调试符号", "make all WHAT=cmd/kubelet DBG=1", line_ref("build/root/Makefile", 89, "-s -w")],
            ["单元测试", "make test WHAT=./pkg/kubelet/...", line_ref("hack/make-rules/test.sh", 330, "go test -json")],
            ["集成测试", "make test-integration", "hack/make-rules/test-integration.sh"],
            ["静态检查", "make verify", "hack/make-rules/verify.sh"],
            ["端到端", "make test-e2e", "hack/make-rules/test-e2e-node.sh"],
        ]},
        {"t": "note", "kind": "comment", "x": "Makefile 注释原话：「Specify DBG=1 for building unstripped binaries, which allows you to use code debugging tools like delve. When DBG is unspecified, it defaults to \"-s -w\" which strips debug information.」（" + line_ref("build/root/Makefile", 87, "DBG=1") + "）"},
    ],
    "files": [
        {"loc": "hack/make-rules/build.sh", "what": "真正的编译入口，处理 WHAT/GOFLAGS/DBG"},
        {"loc": "hack/make-rules/test.sh", "what": "go test 的包装：覆盖率、超时、并行度"},
        {"loc": "hack/make-rules/verify.sh", "what": "代码规范检查（gofmt、import 限制、生成文件一致性）"},
        {"loc": ref("staging/src/k8s.io/client-go/tools/cache/shared_informer.go", "AddEventHandler"), "what": "写单测时最常用的假 informer 依赖点"},
    ],
    "params": [
        {"name": "WHAT", "default": "空（全部）", "loc": line_ref("build/root/Makefile", 97, "hack/make-rules/build.sh $(WHAT)"), "note": "不指定会编译所有 cmd，非常慢；永远指定它"},
        {"name": "DBG", "default": "空（剥离符号）", "loc": line_ref("build/root/Makefile", 89, "-s -w"), "note": "调试必须 DBG=1，否则 delve 看不到变量"},
        {"name": "KUBE_TEST_ARGS", "default": "空", "loc": line_ref("hack/make-rules/test.sh", 153, "KUBE_TEST_ARGS"), "note": "透传给 go test，例如 KUBE_TEST_ARGS='-run TestSyncPod -v'"},
    ],
    "flow": [
        "make all WHAT=cmd/kubelet → build.sh → go build -o _output/bin/kubelet ./cmd/kubelet",
        "注入版本信息（ldflags -X k8s.io/component-base/version.gitVersion=…），所以 kubectl version 能看到编译时的 git 信息",
        "make test WHAT=./pkg/scheduler/... → test.sh → go test -json，结果按包汇总",
    ],
    "why": [
        {"t": "p", "x": "<b>为什么必须 WHAT？</b>因为仓库有 13981 个 Go 文件，全量编译在小机器上可能需要十几分钟且吃满内存。WHAT 把「构建整个产品」变成「构建一个包」。"},
        {"t": "p", "x": "<b>为什么 go test ./... 会失败？</b>因为 staging/ 下的模块是独立 module（通过 go.work 关联）。必须用 hack 脚本或在对应模块目录里跑，直接 ./... 会漏掉它们。"},
    ],
    "pitfalls": [
        {"wrong": "make 就是编译全部", "right": "不带 WHAT 才编全部。CI 里也从不这么干。"},
        {"wrong": "go build ./... 能编出 kubectl", "right": "kubectl 的实现在 staging/src/k8s.io/kubectl，是独立模块；仓根的 cmd/kubectl 只是薄壳，依赖 replace 到本地路径。"},
        {"wrong": "改了代码不用重新生成就能测", "right": "改了 API 类型必须跑 hack/update-codegen.sh，否则 deepcopy/conversion 是旧的，测试会以奇怪的方式失败。", "loc": "hack/make-rules/update.sh"},
    ],
}
