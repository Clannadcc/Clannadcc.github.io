#!/usr/bin/env python3
"""装配 NVIDIA k8s-device-plugin 课程数据 -> assets/data.js
事实层: data/*.json 由 scan.py 从源码解析(行号/默认值/字段表)。
讲解层: 本文件内的中文讲解, 每个 ref 必须在 anchors 里或行号经源码核对。
构建期校验: line_ref(path, line, expect) 读真实文件, 该行必须包含 expect 文本, 否则构建失败。
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
REPO = Path.home() / "git" / "k8s-device-plugin"
DATA = HERE / "data"

baseline = json.loads((DATA / "baseline.json").read_text())
flags = json.loads((DATA / "flags.json").read_text())
structs_raw = json.loads((DATA / "structs.json").read_text())
consts = json.loads((DATA / "consts.json").read_text())
ANCHORS = consts["anchors"]
CONSTS = consts["consts"]

ERRORS = []


def A(key):
    """anchor 引用: scan.py 已确认存在"""
    loc = ANCHORS.get(key)
    if not loc:
        ERRORS.append(f"anchor missing: {key}")
        return "?:" + key
    return loc


def R(path, line, expect):
    """行级引用: 构建期读源码校验该行包含 expect"""
    src = (REPO / path).read_text().splitlines()
    if not (1 <= line <= len(src)):
        ERRORS.append(f"line out of range: {path}:{line}")
    elif expect not in src[line - 1]:
        ERRORS.append(f"line mismatch: {path}:{line} expect {expect!r} got {src[line-1]!r}")
    return f"{path}:{line}"


def flag_default(binary, name):
    for f in flags[binary]:
        if f["name"] == name:
            d = f["default"]
            if d is None:
                return "(未设置)"
            if isinstance(d, list):
                return ",".join(map(str, d))
            return str(d).lower() if isinstance(d, bool) else str(d)
    ERRORS.append(f"flag missing: {binary}/{name}")
    return "?"


def flag_loc(binary, name):
    for f in flags[binary]:
        if f["name"] == name:
            return f["ref"]
    return "?"


# ============ 讲解层 ============

meta = {
    "repo": "~/git/k8s-device-plugin",
    "version": baseline["describe"],
    "head": baseline["commit_short"],
    "date": baseline["commit_date"],
    "goFiles": baseline["go_files"],
    "goLoc": baseline["go_lines"],
    "testFiles": baseline["test_files"],
    "binaries": ["nvidia-device-plugin", "gpu-feature-discovery", "mps-control-daemon", "config-manager"],
    "stepCount": 14,
    "paramCount": 16,
    "flagCount": sum(len(v) for v in flags.values()),
    "structCount": len(structs_raw),
}

modules = [
    # ---------- m1 架构 ----------
    dict(id="m1", tag="ARCHITECTURE", title="架构与进程模型：四个二进制，各管一件事",
         lead="这个仓库不是一个进程，而是四个命令行程序共享一套配置代码。主角 nvidia-device-plugin 每台 GPU 节点跑一个（DaemonSet），其余三个是配角：贴标签的、开 MPS 的、换配置的。",
         analogy="把一台 GPU 节点想成一栋公寓楼。<b>nvidia-device-plugin</b> 是房管员：知道楼里有几间房（GPU），负责跟物业总部（kubelet）登记、发钥匙。<b>gpu-feature-discovery</b>（GFD）是售楼处的资料员：把每间房的户型面积写成宣传页（节点标签），让租客（调度器）挑。<b>mps-control-daemon</b> 是合租管理员：只在开启 MPS 合租模式时上班。<b>config-manager</b> 是传达室：盯着总部来信（节点 label），把房管员手里的规章手册换成对应版本，然后拍拍他肩膀（SIGHUP）让他重读。",
         defn="Kubernetes Device Plugin（设备插件）是 kubelet 定义的一种 gRPC 扩展机制：kubelet 本身不认识 GPU，任何厂商想把自己的硬件暴露成 <code>节点.status.capacity</code> 里的可调度资源，就实现 <code>DevicePlugin</code> 服务并在 kubelet 的注册目录里报到。NVIDIA 这个仓库就是该协议的官方 NVIDIA 实现。",
         purpose=[
            {"t": "p", "x": "四个二进制都在 <code>cmd/</code> 下，共享 <code>api/config/v1</code>（同一份 Config 结构）与 <code>internal/rm</code>（同一套设备发现）。这意味着你在 config.yaml 里写的 <code>sharing.timeSlicing</code>，插件和 MPS daemon 读到的是同一个结构体——两边配置必须一致，否则一边按 10 副本发货、另一边按整卡开限额。"},
            {"t": "tbl", "head": ["二进制", "进程形态", "职责", "入口"],
             "rows": [
                 ["nvidia-device-plugin", "每 GPU 节点 1 个，常驻", "向 kubelet 注册资源、响应 Allocate", R("cmd/nvidia-device-plugin/main.go", 51, "func main()")],
                 ["gpu-feature-discovery", "每 GPU 节点 1 个，常驻或 oneshot", "生成 nvidia.com/* 节点标签", R("cmd/gpu-feature-discovery/main.go", 40, "func main()")],
                 ["mps-control-daemon", "仅 MPS 模式部署", "启动/限额 nvidia-cuda-mps-control", R("cmd/mps-control-daemon/main.go", 51, "func main()")],
                 ["config-manager", "插件 Pod 里的 sidecar 容器", "按节点 label 切换配置文件并发信号", R("cmd/config-manager/main.go", 231, "func start(")],
             ]},
            {"t": "p", "x": "进程内部是「主 goroutine + 每插件若干 goroutine」模型：主循环 select 等三件事（重启定时器 / inotify 事件 / OS 信号）；每个资源插件有自己的 gRPC Serve goroutine、健康检查 goroutine，ListAndWatch 则是 gRPC 框架为每条流开的 goroutine。没有工作线程池，因为这里没有数据面——GPU 计算流量完全不经过本进程。"},
            {"t": "note", "kind": "src", "x": "主循环三事件源：" + R("cmd/nvidia-device-plugin/main.go", 309, "for {") + " 起的 select：restartTimeout（30s 重试）、watcher.Events（kubelet.sock 被重建 = kubelet 重启）、sigs（SIGHUP 重启 / 其余退出）。"},
         ],
         files=[
            {"loc": A("main入口"), "what": "CLI flag 注册 + start()，22 个 flag 全在这里"},
            {"loc": A("start重启循环"), "what": "restart: 标签 + goto 的无限重启循环"},
            {"loc": A("startPlugins"), "what": "加载配置→NVML→建插件→逐个 Start"},
            {"loc": A("GetPlugins"), "what": "组装 CDI handler、解析发现策略、调 plugin.New"},
            {"loc": A("plugin.New"), "what": "按 ResourceManager 数量生成插件实例"},
            {"loc": A("watch.Files"), "what": "fsnotify 封装；Signals() 封装 signal.Notify"},
         ],
         params=[
            {"name": "--fail-on-init-error", "default": flag_default("nvidia-device-plugin", "fail-on-init-error"), "note": "true=初始化失败就退出（Pod 重启）；false=无限等待。混合集群（有 GPU 和无 GPU 节点统一 DaemonSet）要设 false", "loc": flag_loc("nvidia-device-plugin", "fail-on-init-error")},
            {"name": "--device-discovery-strategy", "default": flag_default("nvidia-device-plugin", "device-discovery-strategy"), "note": "auto 按平台探测：NVML/WSL→nvml，Tegra（Jetson）→tegra", "loc": flag_loc("nvidia-device-plugin", "device-discovery-strategy")},
            {"name": "--kubelet-socket", "default": flag_default("nvidia-device-plugin", "kubelet-socket"), "note": "设空字符串=不连 kubelet，只做 CDI spec 生成（纯 CDI 场景）", "loc": flag_loc("nvidia-device-plugin", "kubelet-socket")},
         ],
         flow=[
            "输入：命令行 flag / 环境变量 / --config-file 指向的 YAML",
            "处理：main → start → startPlugins → loadConfig + validateFlags → GetPlugins → plugin.New（每个资源名一个插件）",
            "输出：N 个监听 unix socket 的 gRPC server + 1 个 select 主循环",
         ],
         why=[
            {"t": "p", "x": "<b>为什么按「资源名」拆插件而不是一个插件报所有设备？</b>kubelet 的注册协议是「一个 Endpoint 对应一个 ResourceName」。mixed MIG 策略下节点同时有 nvidia.com/gpu 和 nvidia.com/mig-1g.10gb 等多种资源，只能各起一个 server。见 " + A("plugin.New") + "：遍历 resourceManagers，每个生成一个 plugin。"},
            {"t": "p", "x": "<b>为什么用 goto restart 而不是函数递归？</b>kubelet 重启后所有注册作废，插件必须整套重来（停旧 server→删 socket→重新注册）。goto 回到循环顶部先 stopPlugins 再 startPlugins，状态机简单直白，避免递归栈增长。"},
         ],
         pitfalls=[
            {"wrong": "「device plugin 参与了 GPU 计算的数据通路，会影响推理性能」", "right": "不参与。它只在容器创建前发环境变量/挂载清单（控制面），容器跑起来后插件死掉都不影响已运行的 CUDA 程序。数据通路是 应用→libcuda→内核驱动。", "loc": A("Allocate")},
            {"wrong": "「四个二进制都要部署」", "right": "只有 nvidia-device-plugin 是必须的；GFD 可选（不调度按型号选卡就不需要）；mps-control-daemon 仅 sharing.strategy=mps 时部署；config-manager 是 helm 默认带的 sidecar。", "loc": R("deployments/helm/nvidia-device-plugin/templates/daemonset-mps-control-daemon.yml", 1, "{{")},
         ]),

    # ---------- m2 主流程 ----------
    dict(id="m2", tag="MAIN FLOW", title="主流程：一个 nvidia.com/gpu: 1 的 Pod，14 步拿到卡",
         lead="这是全仓库最重要的一条链：从 DaemonSet 启动注册，到业务 Pod 的 Allocate 发货。走一遍动画，你就知道『卡在哪一环该看哪里』。",
         analogy="房管员上岗（1-7 步）：先在物业前台（kubelet 注册目录）留名片，再打电话报到，然后把房间清单交给物业并承诺『有房间坏了随时通知』。租客看房（8-11 步）：物业收到租房申请，先问房管员『你推荐哪间？』，选定后通知发钥匙。发钥匙（12-14 步）：房管员核对订单、写好钥匙清单（环境变量+挂载），容器运行时照清单开门。",
         defn="Device Plugin 协议（v1beta1）共 5 个 RPC：注册走 kubelet 的 <code>Registration.Register</code>；其余 <code>ListAndWatch</code>（设备清单流）、<code>GetPreferredAllocation</code>（选卡建议）、<code>Allocate</code>（发货）、<code>GetDevicePluginOptions</code> / <code>PreStartContainer</code> 由插件实现。本插件注册时声明 GetPreferredAllocationAvailable=true，PreStartContainer 空实现。",
         purpose=[
            {"t": "p", "x": "主流程分两段：<b>启动段</b>（进程起来→资源出现在 node.status.capacity）与<b>分配段</b>（Pod 调度到本节点→容器拿到 GPU）。中间靠 kubelet 维护的「设备账本」衔接——插件报多少设备，kubelet 就记多少可分配额度；调度器只看这个额度，从不直接问插件。"},
            {"t": "note", "kind": "src", "x": "注册请求带 GetPreferredAllocationAvailable: true —— " + R("internal/plugin/server.go", 298, "GetPreferredAllocationAvailable: true") + "。kubelet 因此会在 Allocate 前先问一次 GetPreferredAllocation。"},
            {"t": "note", "kind": "comment", "x": "ListAndWatch 里作者留了 FIXME：「there is no way to recover from the Unhealthy state.」——设备一旦标记 Unhealthy，本进程生命周期内不会恢复 Healthy，只能重启插件。见 " + R("internal/plugin/server.go", 328, "FIXME")},
         ],
         files=[
            {"loc": A("plugin.Start"), "what": "initialize→(MPS等待)→Serve→Register→go CheckHealth"},
            {"loc": A("plugin.Serve"), "what": "清理僵尸 socket、监听 unix socket、崩溃自动重启(1小时窗口>5次则 Fatal)"},
            {"loc": A("plugin.Register"), "what": "拨 kubelet.sock，发 RegisterRequest{Version,Endpoint,ResourceName}"},
            {"loc": A("ListAndWatch"), "what": "先发全量设备，之后阻塞在 health channel，有坏卡就重发全量"},
            {"loc": A("GetPreferredAllocation_server"), "what": "转发给 ResourceManager 的选卡算法"},
            {"loc": A("Allocate"), "what": "逐容器 ValidateRequest→getAllocateResponse"},
            {"loc": A("getAllocateResponse"), "what": "去副本注解→按策略拼 env/mount/CDI/DeviceSpec"},
         ],
         params=[
            {"name": "--device-list-strategy", "default": flag_default("nvidia-device-plugin", "device-list-strategy"), "note": "发货方式：envvar=NVIDIA_VISIBLE_DEVICES；volume-mounts=/dev/null 挂载戏法；cdi-annotations/cdi-cri=新标准。可多选", "loc": flag_loc("nvidia-device-plugin", "device-list-strategy")},
            {"name": "--device-id-strategy", "default": flag_default("nvidia-device-plugin", "device-id-strategy"), "note": "envvar 里写 UUID 还是序号。index 在驱动重载后可能指向别的卡，UUID 稳定", "loc": flag_loc("nvidia-device-plugin", "device-id-strategy")},
            {"name": "--pass-device-specs", "default": flag_default("nvidia-device-plugin", "pass-device-specs"), "note": "true=把 /dev/nvidiaN 等设备节点直接塞进 Allocate 响应，绕过 runtime hook", "loc": flag_loc("nvidia-device-plugin", "pass-device-specs")},
         ],
         flow=[
            "输入：kubelet 的 AllocateRequest{ContainerRequests:[{DevicesIds:[GPU-uuid...]}]}",
            "处理：ValidateRequest（ID 都认识吗？共享资源请求>1 要不要拒绝？）→ uniqueDeviceIDsFromAnnotatedDeviceIDs（GPU-xxx::3 → GPU-xxx，去重）→ 按 device-list-strategy 组装响应",
            "输出：ContainerAllocateResponse{Envs:{NVIDIA_VISIBLE_DEVICES:GPU-uuid}, Mounts:[...], Annotations/CDIDevices, Devices:[...]}",
         ],
         why=[
            {"t": "p", "x": "<b>为什么 Allocate 请求里没有 Pod 名字？</b>协议如此：kubelet 只发设备 ID 列表。这和 HAMi 需要靠节点锁反查 Pod 的困境同源——官方插件不需要 Pod 身份，因为它对同一资源的每个容器发货逻辑完全一样，无状态。"},
            {"t": "p", "x": "<b>为什么 ListAndWatch 是流而不是轮询？</b>设备健康是低频事件，长连接推送比 kubelet 定时拉取省资源且及时。插件首发全量后 select 阻塞，健康检查 goroutine 通过 channel 推事件（" + A("ListAndWatch") + "）。"},
            {"t": "p", "x": "<b>为什么 socket 名带随机 session ID？</b>重启后旧 socket 可能残留。新会话用新名字（nvidia-gpu-<8位hex>.sock），启动时 removeStaleSockets 对旧名字逐个试连接，ECONNREFUSED 才删——不会误删活着的旧实例。见 " + R("internal/plugin/server.go", 129, "func (plugin *nvidiaDevicePlugin) removeStaleSockets")},
         ],
         pitfalls=[
            {"wrong": "「time-slicing replicas: 10 是把显存切成 10 份」", "right": "只是把同一张卡上报 10 次（ID 加 ::0 到 ::9 后缀），显存完全不隔离，10 个容器都能把整卡显存吃光。要隔离显存得用 MPS 或 MIG。", "loc": A("updateDeviceMapWithReplicas")},
            {"wrong": "「Allocate 慢是插件性能问题」", "right": "Allocate 本身只做字符串拼接和 map 查询；慢通常慢在 getAllocateResponse 里 CDI 分支或后面的容器运行时 hook。插件无数据面，见 m1。", "loc": A("getAllocateResponse")},
            {"wrong": "「设备 Unhealthy 后等它自己恢复」", "right": "源码 FIXME 明说无法恢复。Xid 事件把卡标记 Unhealthy 后，重启插件 Pod 才会重新按 Healthy 上报。", "loc": R("internal/plugin/server.go", 328, "FIXME")},
         ]),

    # ---------- m3 配置 ----------
    dict(id="m3", tag="CONFIG", title="配置存储层：没有数据库，只有 YAML、label 和 symlink",
         lead="插件不持久化任何状态：设备清单每次启动从 NVML 现查，配置来自文件，运行时换配置靠『节点 label → symlink → SIGHUP』三级联动。",
         analogy="房管员没有账本数据库。房间情况每天上班现场数一遍（NVML 枚举）；工作规章是一页纸（config.yaml），传达室（config-manager）看到总部公告栏（节点 label）换了版本号，就把他桌上的规章换成新版本（改 symlink），再拍肩膀（SIGHUP）让他重读。",
         defn="配置优先级：<b>命令行 flag > 环境变量 > 配置文件</b>（NewConfig 注释原话：populated in order of precedence from (1) command line, (2) environment variable, (3) config file）。Config 结构版本化（version: v1），YAML/JSON 都能解析（sigs.k8s.io/yaml 内部转 JSON）。",
         purpose=[
            {"t": "p", "x": "Config 四大块：<code>flags</code>（CLI 等价物）、<code>resources</code>（GPU/MIG 命名模式，当前被强制禁用自定义）、<code>sharing</code>（timeSlicing/mps 副本配置）、<code>imex</code>（GB200 跨节点通信通道）。"},
            {"t": "note", "kind": "src", "x": "resources.gpus/migs 自定义命名被 DisableResourceNamingInConfig 强制清空并打 Warning：「Customizing the 'resources' field is not yet supported in the config. Ignoring...」——配置文件里写了也白写。" + A("DisableResourceNamingInConfig")},
            {"t": "p", "x": "config-manager 的联动机制：Informer watch 本节点对象的 <code>nvidia.com/device-plugin.config</code> label（" + R("cmd/config-manager/main.go", 259, "cache.NewListWatchFromClient") + "）；label 值变化 → 在 ConfigMap 挂载目录里找同名文件 → 把 <code>--config-file-dst</code> 的 symlink 指过去（" + R("cmd/config-manager/main.go", 416, "os.Symlink") + "）→ 给 nvidia-device-plugin 进程发 SIGHUP（默认）→ 插件 goto restart 重新 loadConfig。"},
            {"t": "note", "kind": "src", "x": "空 label 的兜底策略链 fallback-strategies: [named, single]——先找名为 default 的配置，再在 ConfigMap 只有一个配置时直接用，都没有则 symlink 指向 /dev/null（空配置）。" + R("cmd/config-manager/main.go", 397, '"/dev/null"')},
         ],
         files=[
            {"loc": A("NewConfig"), "what": "文件→flag→env 三级合并；devRoot 缺省回退 driverRoot；MPS failRequestsGreaterThanOne 缺省补 true"},
            {"loc": R("api/config/v1/flags.go", 27, "func updateFromCLIFlag"), "what": "泛型合并函数：c.IsSet(flag) 或配置文件没给该项时才用 CLI 值"},
            {"loc": A("SharingStrategy"), "what": "MPS 优先于 TimeSlicing；replicas>1 才算启用共享"},
            {"loc": R("api/config/v1/replicas.go", 251, "s.Replicas < 2"), "what": "replicas 必须 >=2，写 1 直接解析报错"},
            {"loc": R("cmd/config-manager/main.go", 396, "func updateSymlink"), "what": "symlink 原子切换 + 幂等判断"},
         ],
         params=[
            {"name": "--config-file", "default": flag_default("nvidia-device-plugin", "config-file"), "note": "指向 config-manager 维护的 symlink；直接指文件则失去热切换能力", "loc": flag_loc("nvidia-device-plugin", "config-file")},
            {"name": "sharing.timeSlicing.resources[].replicas", "default": "(必填,>=2)", "note": "每张卡上报的副本数。改这个数=改 node capacity，已运行容器不受影响", "loc": R("api/config/v1/replicas.go", 251, "s.Replicas < 2")},
            {"name": "sharing.timeSlicing.failRequestsGreaterThanOne", "default": "(timeSlicing 默认 nil=允许)", "note": "true 时单容器申请 2 个共享副本会被拒。MPS 侧 NewConfig 强制默认 true，行为不对称！", "loc": R("api/config/v1/config.go", 73, "FailRequestsGreaterThanOne")},
            {"name": "config-manager --node-label", "default": flag_default("config-manager", "node-label"), "note": "watch 的节点 label key；给节点打这个 label 即可切换该节点配置", "loc": flag_loc("config-manager", "node-label")},
         ],
         flow=[
            "输入：kubectl label node xxx nvidia.com/device-plugin.config=mps-10",
            "处理：Informer UpdateFunc → SyncableConfig.Set → updateConfig → updateSymlink（ConfigMap 里的 mps-10 → /etc/nvidia-device-plugin/config.yaml）→ kill -HUP",
            "输出：插件重启循环重新 loadConfig，新的 sharing/replicas 生效，node capacity 更新",
         ],
         why=[
            {"t": "p", "x": "<b>为什么用 symlink 而不是直接写文件？</b>ConfigMap 挂载是只读的，且 kubelet 更新挂载有延迟。symlink 指向 ConfigMap 内的不同 key，切换是原子的（remove+symlink），插件任何时刻读到的都是完整的一份配置，不会读到半截。"},
            {"t": "p", "x": "<b>为什么配置要版本化（version: v1）？</b>为将来不兼容的结构变更留升级路径；当前解析器遇到非 v1 直接报错，防止旧插件误读新配置。见 " + R("api/config/v1/config.go", 133, "unknown version")},
         ],
         pitfalls=[
            {"wrong": "「timeSlicing 和 mps 可以同时配，叠加生效」", "right": "SharingStrategy() 里 MPS 优先：MPS 配了 replicas>1 就返回 mps，timeSlicing 被无视。二选一。", "loc": A("SharingStrategy")},
            {"wrong": "「配置文件里写 resources.gpus 可以改资源名」", "right": "当前版本强制忽略（源码 Warning 原话），只有 sharing 里的 rename 部分场景可用。", "loc": A("DisableResourceNamingInConfig")},
            {"wrong": "「改了 ConfigMap 插件就自动生效」", "right": "必须经过 label→config-manager→SIGHUP 链路，或手动重启 Pod。只改 ConfigMap 不打 label，symlink 不动，插件不重读。", "loc": R("cmd/config-manager/main.go", 248, "Waiting for change")},
         ]),

    # ---------- m4 协议栈 ----------
    dict(id="m4", tag="PROTOCOL", title="对外协议栈：gRPC 注册 + 四种『发货方言』",
         lead="插件对外说两种语言：对 kubelet 说 Device Plugin gRPC；对容器运行时说『发货方言』——envvar、volume-mounts、CDI-annotations、CDI-CRI，四种可组合。",
         analogy="房管员跟物业说行话（gRPC 五个方法）。发钥匙时对不同的门房（容器运行时）说不同方言：老门房只认贴在门上的纸条（环境变量 NVIDIA_VISIBLE_DEVICES）；有个门房不识字但认钥匙孔（volume-mounts：把 /dev/null 挂成特定路径当暗号）；新门房认标准工单（CDI：一份 JSON 说明书，写清要开哪些设备、挂哪些库）。",
         defn="CDI（Container Device Interface，容器设备接口）是 CNCF 的厂商中立标准：设备厂商生成 JSON spec（/var/run/cdi/*.json），运行时按名字（如 k8s.device-plugin.nvidia.com/gpu=GPU-uuid）查表注入设备节点、库挂载和 hook。取代 NVIDIA 私有 runtime hook 的下一代机制。",
         purpose=[
            {"t": "tbl", "head": ["方言", "机制", "谁消费", "源码"],
             "rows": [
                 ["envvar（默认）", "Envs[NVIDIA_VISIBLE_DEVICES]=uuid列表", "nvidia-container-runtime hook", R("internal/plugin/server.go", 533, "deviceListEnvVar")],
                 ["volume-mounts", "把 /dev/null 挂到容器 /var/run/nvidia-container-devices/<id>", "hook 扫挂载路径反推设备", R("internal/plugin/server.go", 548, "func (plugin *nvidiaDevicePlugin) updateResponseForDeviceMounts")],
                 ["cdi-annotations", "Annotations[cdi.k8s.io/nvidia-device-plugin_<uuid>]=设备全名", "支持 CDI 的 runtime/containerd", R("internal/plugin/server.go", 443, "DeviceListStrategyCDIAnnotations")],
                 ["cdi-cri", "response.CdiDevices（CRI 原生字段）", "containerd/CRI-O 新版本", R("internal/plugin/server.go", 450, "DeviceListStrategyCDICRI")],
             ]},
            {"t": "note", "kind": "src", "x": "volume-mounts 的戏法：HostPath 全是 /dev/null（不暴露任何真实设备），信息编码在 ContainerPath 里。这样即使运行时不支持 envvar 传递也能表达设备清单。" + R("internal/plugin/server.go", 50, "deviceListAsVolumeMountsHostPath")},
            {"t": "p", "x": "CDI spec 由 internal/cdi 调 nvidia-container-toolkit 的 nvcdi 库生成，写到 <code>/var/run/cdi/k8s.device-plugin.nvidia.com.json</code>（vendor 名在 GetPlugins 里指定）。全部策略都是 CDI 时（AllCDIEnabled），跳过 envvar/mounts 老路径。"},
            {"t": "note", "kind": "src", "x": "GDRCopy/GDS/MOFED 三个开关只是往响应 Envs 里加 NVIDIA_GDRCOPY/NVIDIA_GDS/NVIDIA_MOFED=enabled，真正干活的是 toolkit hook。" + R("internal/plugin/server.go", 391, "NVIDIA_GDRCOPY")},
         ],
         files=[
            {"loc": A("getAllocateResponse"), "what": "方言分发中心：AnyCDIEnabled→CDI 分支；AllCDIEnabled→提前 return"},
            {"loc": A("cdi.New"), "what": "无 CDI 策略时返回 null handler（零开销）"},
            {"loc": R("internal/cdi/cdi.go", 41, "cdiRoot"), "what": "spec 输出目录 /var/run/cdi"},
            {"loc": A("apiDeviceSpecs"), "what": "pass-device-specs=true 时的设备节点清单；4 个可选节点存在才加"},
            {"loc": R("internal/plugin/server.go", 483, "PreStartContainer"), "what": "空实现——协议里有但本插件不用"},
         ],
         params=[
            {"name": "--cdi-annotation-prefix", "default": flag_default("nvidia-device-plugin", "cdi-annotation-prefix"), "note": "自定义 CDI annotation 前缀，配合非标准 runtime 使用", "loc": flag_loc("nvidia-device-plugin", "cdi-annotation-prefix")},
            {"name": "--nvidia-cdi-hook-path", "default": flag_default("nvidia-device-plugin", "nvidia-cdi-hook-path"), "note": "CDI spec 里 hook 可执行文件路径；容器化部署 toolkit 时经常要改", "loc": flag_loc("nvidia-device-plugin", "nvidia-cdi-hook-path")},
            {"name": "--gds-enabled", "default": flag_default("nvidia-device-plugin", "gds-enabled"), "note": "GPUDirect Storage：存储 DMA 直达显存。只是注入 env，还需驱动+文件系统支持", "loc": flag_loc("nvidia-device-plugin", "gds-enabled")},
         ],
         flow=[
            "输入：deviceIDs（去副本注解后的 UUID 列表）+ deviceListStrategies 集合",
            "处理：CDI 分支拼 k8s.device-plugin.nvidia.com/gpu=<uuid> 全名→annotations 或 CdiDevices；老路径拼 envvar 或 mounts；IMEX 通道追加",
            "输出：ContainerAllocateResponse（kubelet 原样转给 CRI CreateContainer）",
         ],
         why=[
            {"t": "p", "x": "<b>为什么保留四种方言？</b>生态碎片化：存量集群用 nvidia runtime hook（envvar），KubeVirt 等场景 envvar 传不进 launcher 容器（volume-mounts），新集群走 CDI 标准。多策略可同选，响应里同时带多种表达，谁认识谁消费。"},
            {"t": "p", "x": "<b>为什么 CDI spec 每设备一个条目而不是每 Pod？</b>spec 是节点级静态文件（启动时生成一次），Pod 级动态部分只是『引用哪个条目』。这样 Allocate 不用改文件，避免并发写。"},
         ],
         pitfalls=[
            {"wrong": "「设了 cdi-cri 就不需要 NVIDIA Container Toolkit」", "right": "CDI spec 本身由 toolkit 的 nvcdi 库生成，hook 二进制也来自 toolkit。CDI 换掉的是 runtime 的注入机制，不是 toolkit 依赖。", "loc": R("internal/cdi/cdi.go", 28, "nvcdi")},
            {"wrong": "「NVIDIA_VISIBLE_DEVICES 是插件让 CUDA 只看到部分卡的机制」", "right": "插件只是写这个 env；真正做设备过滤的是 nvidia-container-runtime hook（改写 OCI spec）。插件本身不碰容器。", "loc": R("internal/plugin/server.go", 49, "deviceListEnvVar")},
         ]),

    # ---------- m5 底层 ----------
    dict(id="m5", tag="DISCOVERY", title="底层执行引擎：NVML 设备发现与 MIG 三级路径",
         lead="插件对硬件的全部认知来自 NVML（NVIDIA Management Library）——nvidia-smi 背后的同一个库。发现流程：枚举→按模式匹配→建 DeviceMap→每资源一个 ResourceManager。",
         analogy="房管员拿激光测距仪（NVML）逐间量房：整卡是一整套大平层；开了 MIG 的卡是已经隔好的小户型（GI 是隔墙，CI 是里面的工位）。single 策略要求全楼户型统一（方便按『间』卖）；mixed 策略允许混着卖，但每种户型单独挂牌（nvidia.com/mig-1g.10gb）。",
         defn="NVML 是 NVIDIA 驱动附带的管理 C 库（libnvidia-ml.so.1），Go 侧经 go-nvml 的 cgo/dynamic 绑定调用。MIG（Multi-Instance GPU）是 A100/H100 等的硬件分区：GPU Instance（GI，切显存+SM）内再建 Compute Instance（CI，切计算引擎），每个 (GI,CI) 组合是一个可独立分配的 MIG 设备。",
         purpose=[
            {"t": "p", "x": "设备发现主链：NewNVMLResourceManagers → NewDeviceMap → buildGPUDeviceMap（VisitDevices 枚举整卡，MIG-enabled 且策略非 none 的卡跳过整卡条目）→ buildMigDeviceMap（VisitMigDevices 枚举 MIG）→ updateDeviceMapWithReplicas（time-slicing/MPS 复制）。"},
            {"t": "note", "kind": "src", "x": "MIG 设备的『路径』不是 /dev/nvidiaN 一个节点，而是三个：父卡节点 + /proc/driver/nvidia/capabilities/gpuX/mig/giY/access + .../ciZ/access。内核靠这两个 capability 文件控制进程能访问哪个 MIG 实例。" + A("nvmlMigDevice.GetPaths")},
            {"t": "note", "kind": "src", "x": "single 策略两条硬约束：MIG-enabled 的卡必须至少配了一个 MIG 设备；全节点 MIG 设备属性必须一致（attrs != *previousAttributes 即报 more than one MIG device type present on node）。" + R("internal/rm/device_map.go", 195, "more than one MIG device type")},
            {"t": "p", "x": "NUMA 拓扑：GetPciInfo 拿 BusID → 读 /sys/bus/pci/devices/<bus>/numa_node → 写进 Device.Topology，kubelet TopologyManager 据此做 CPU-GPU 亲和对齐。MIG 设备继承父卡 NUMA 节点。"},
            {"t": "note", "kind": "src", "x": "WSL 平台特殊分支：所有 GPU 合并成一个 index=all 的设备（/dev/dxg），不做 aligned allocation。Jetson（tegra）走 CSV 文件发现，完全不用 NVML。" + R("internal/rm/device_map.go", 46, "PlatformWSL")},
         ],
         files=[
            {"loc": A("NewNVMLResourceManagers"), "what": "Init→NewDeviceMap→按资源名建 manager；WSL 用基类(无健康检查)"},
            {"loc": A("buildGPUDeviceMap"), "what": "整卡枚举与模式匹配（pattern 默认 * 匹配所有型号）"},
            {"loc": A("buildMigDeviceMap"), "what": "MIG 枚举，index 格式 i:j"},
            {"loc": A("nvmlDevice.GetPaths"), "what": "minor number → /dev/nvidiaN"},
            {"loc": A("GetNumaNode"), "what": "sysfs 读 NUMA；读不到返回 false 不报错"},
            {"loc": A("tryResolveLibrary"), "what": "driver-root 下按 6 个标准 lib 目录找 libnvidia-ml.so.1"},
         ],
         params=[
            {"name": "--mig-strategy", "default": flag_default("nvidia-device-plugin", "mig-strategy"), "note": "none=整卡(忽略MIG)；single=全节点统一 MIG 规格，仍叫 nvidia.com/gpu；mixed=按规格多资源名", "loc": flag_loc("nvidia-device-plugin", "mig-strategy")},
            {"name": "--driver-root", "default": flag_default("nvidia-device-plugin", "driver-root"), "note": "驱动容器化部署时=/run/nvidia/driver；影响 NVML 库搜索与设备节点路径", "loc": flag_loc("nvidia-device-plugin", "driver-root")},
            {"name": "--dev-root", "default": flag_default("nvidia-device-plugin", "dev-root"), "note": "设备节点根路径；未设置时回退 driver-root（NewConfig 里做的）", "loc": flag_loc("nvidia-device-plugin", "dev-root")},
         ],
         flow=[
            "输入：libnvidia-ml.so.1 + config.Resources 匹配模式",
            "处理：nvml.Init → VisitDevices/VisitMigDevices → BuildDevice{UUID,Paths,NUMA,Memory,ComputeCapability} → DeviceMap[资源名]Devices",
            "输出：每资源一个 ResourceManager（内含设备 map），供 ListAndWatch/Allocate 消费",
         ],
         why=[
            {"t": "p", "x": "<b>为什么用 UUID 做设备 ID 而不是序号？</b>序号（0,1,2）在驱动重载/卡故障后可能重排，UUID 烧在卡上不变。kubelet checkpoint 里存的是插件报的 ID，用 UUID 才能保证重启后对得上。index 策略仅为兼容老环境保留。"},
            {"t": "p", "x": "<b>为什么 MIG 设备要暴露 capability 路径？</b>/dev/nvidiaN 是父卡入口，无法区分 MIG 实例；Linux 侧用 nvidia-caps 的 access 文件做细粒度授权，容器挂了哪个 access 文件就能用哪个实例。这是驱动设计，插件只是照搬。"},
         ],
         pitfalls=[
            {"wrong": "「mig-strategy=single 会给每种 MIG 规格一个资源名」", "right": "那是 mixed。single 全节点统一规格、统一叫 nvidia.com/gpu；规格不统一直接启动失败。", "loc": A("AddDefaultResourcesToConfig")},
            {"wrong": "「MIG 切分是插件做的」", "right": "插件只发现已存在的 MIG 设备。切分要用 nvidia-smi mig -cgi ... -C 或 mig-parted 提前做好，插件不做任何分区操作。", "loc": A("buildMigDeviceMap")},
            {"wrong": "「mixed 策略下整卡和 MIG 可以同时用同一张卡」", "right": "MIG-enabled 的卡在 buildGPUDeviceMap 里被跳过整卡条目——开了 MIG 的卡只能按 MIG 卖，没开的按整卡卖，同卡不混。", "loc": R("internal/rm/device_map.go", 122, "migEnabled && *b.migStrategy")},
         ]),

    # ---------- m6 高性能路径 ----------
    dict(id="m6", tag="PERFORMANCE", title="高性能路径：拓扑对齐选卡 + O(n log m) 贪心堆",
         lead="『性能』在这个控制面组件里不是吞吐量，而是<b>选卡质量</b>：多卡训练任务拿到 NVLink 直连的卡，集合通信快数倍。两条算法路径：整卡走拓扑对齐，共享/MIG 走策略堆。",
         analogy="给旅行团分酒店房间：8 人团要 4 间房，随便分可能散在 4 个楼层（跨 NUMA/无 NVLink，串门慢）；聪明的分法是同层相邻 4 间（NVLink 全互联）。BestEffortPolicy 干的就是『把全楼所有可能的 4 间组合都打分，选总分最高的分组方案里最好的那组』。",
         defn="GetPreferredAllocation 是 kubelet 在 Allocate 前的『建议征询』：给可用设备集合、必选集合和数量，插件返回偏好列表。kubelet 尽量采纳但不保证。整卡路径用 go-gpuallocator 的 BestEffortPolicy（枚举 GPU 分区、按 NVLink/PCIe 链路打分）；共享路径用自研贪心堆（distributed/packed/spread 三策略）。",
         purpose=[
            {"t": "note", "kind": "src", "x": "路由条件：所有设备支持对齐分配（非 MIG、非 WSL）且请求 ID 无副本注解 → alignedAlloc；否则按 shared-devices-allocation-policy 走 greedyAlloc。" + A("getPreferredAllocation_rm")},
            {"t": "note", "kind": "comment", "x": "BestEffortPolicy 注释原话：「it looks for a solution that maximizes the total score when dividing up all available GPUs on the node into sets of size 'size'」——不是单次贪心，是全局分区最优里取最好一组。vendor/github.com/NVIDIA/go-gpuallocator/gpuallocator/besteffort_policy.go:26"},
            {"t": "p", "x": "greedyAlloc 数据结构：候选按物理卡分桶（gpuAllocState），每桶共享一个 replicaCount 指针；container/heap 建优先队列，比较器由策略决定——distributed 选已分配最少的卡（摊开），packed 选已分配最多的卡（堆满一张再用下一张），spread 选本次请求碰得最少的卡（跨物理卡）。每 pop 一张卡取一个副本、更新计数、push 回去。"},
            {"t": "note", "kind": "comment", "x": "复杂度注释原话：「Total cost is O(n log m) where n is needed and m is the number of distinct physical devices」" + R("internal/rm/allocate.go", 194, "O(n log m)")},
            {"t": "note", "kind": "src", "x": "spread 的 touched() = pickedFrom + requiredReplicas：必选副本已占的卡也算『碰过』，避免 spread 把剩余副本又放回同一张卡。distributed/packed 只看 pickedFrom 破平局。" + A("greedyAlloc")},
         ],
         files=[
            {"loc": A("getPreferredAllocation_rm"), "what": "对齐/贪心路由"},
            {"loc": A("alignedAlloc"), "what": "go-gpuallocator：NewDevices(NVML)→Filter→BestEffortPolicy.Allocate"},
            {"loc": A("allocationComparators"), "what": "三策略比较器表（函数值 map）"},
            {"loc": A("greedyAlloc"), "what": "分桶→建堆→pop/pick/push 循环"},
            {"loc": R("internal/rm/allocate.go", 85, "func (r *resourceManager) prepareCandidates"), "what": "候选=available-required；不够直接报错"},
         ],
         params=[
            {"name": "--shared-devices-allocation-policy", "default": flag_default("nvidia-device-plugin", "shared-devices-allocation-policy"), "note": "distributed=均匀摊开（默认）；packed=紧凑装箱；spread=单请求跨卡。只影响共享/MIG 资源", "loc": flag_loc("nvidia-device-plugin", "shared-devices-allocation-policy")},
         ],
         flow=[
            "输入：available=[GPU-A,GPU-B,...] required=[...] size=4",
            "处理（整卡）：NVML 查链路→枚举所有 4 卡分区→按链路分数选最优分区中的最优组",
            "处理（共享）：按物理卡分桶→策略比较器建堆→循环 pop 最优桶取 1 副本",
            "输出：偏好设备 ID 列表（kubelet 参考后仍自己拍板 Allocate 的 IDs）",
         ],
         why=[
            {"t": "p", "x": "<b>为什么全局分区而不是逐对贪心？</b>NVLink 拓扑非层次化（A-B 快不代表 A-C 慢），逐对贪心会把好链路提前用掉，让后续任务只能拿差组合。全局分区保证『连续多个任务都拿到好组合』。这是注释里明说的动机。"},
            {"t": "p", "x": "<b>为什么三策略共享一个循环只换比较器？</b>策略差异全在『下一张选谁』，桶维护/计数/heap 逻辑完全一致。函数值 map（allocationComparators）让新增策略只加一个比较器，不动主循环。"},
         ],
         pitfalls=[
            {"wrong": "「GetPreferredAllocation 返回什么 kubelet 就分配什么」", "right": "只是建议（Preferred）。kubelet 设备管理器有自己的账本与约束，最终 Allocate 的 IDs 可能不同——所以 Allocate 里还要 ValidateRequest 兜底。", "loc": A("Allocate")},
            {"wrong": "「packed 策略能省显存」", "right": "省的是『整卡空闲数』（把共享负载集中，腾出整卡给大任务），显存该超卖还是超卖，time-slicing 下无隔离。", "loc": A("allocationComparators")},
            {"wrong": "「拓扑对齐也作用于 MIG」", "right": "MIG 设备 AlignedAllocationSupported()=false，直接走贪心堆路径。MIG 实例间没有 NVLink 概念。", "loc": R("internal/rm/devices.go", 219, "func (d *Device) AlignedAllocationSupported")},
         ]),

    # ---------- m7 资源控制 ----------
    dict(id="m7", tag="QOS", title="资源控制：三种共享模式的『限额』到底限了什么",
         lead="整卡模式天然独占；time-slicing 只是数字游戏（无任何隔离）；MPS 才有真限额（显存+线程百分比）；MIG 是硬件隔离。健康检查的 Xid 过滤是另一层『资源可用性控制』。",
         analogy="四种租房模式：整卡=整租（天然独占）；time-slicing=中介把同一间房挂 10 次牌（谁抢到谁住，实际会挤爆）；MPS=真正的合租公寓（管理员给每人限定衣柜大小和用电配额）；MIG=开发商盖楼时就隔好的独立小户型（水电表独立）。",
         defn="MPS（Multi-Process Service）是 CUDA 的多进程共享服务：多个进程的 kernel 提交到同一个 GPU context 并发执行（时间片→空间并行）。control daemon 可设每客户端显存上限（pinned mem limit）与活跃线程百分比（active thread percentage）。",
         purpose=[
            {"t": "tbl", "head": ["模式", "显存隔离", "算力隔离", "故障隔离", "实现层"],
             "rows": [
                 ["整卡", "独占", "独占", "独占", "kubelet 账本"],
                 ["time-slicing", "无", "无(驱动时间片)", "无", "副本注解 ::N"],
                 ["MPS", "有(pinned limit)", "有(thread %)", "部分(MPS server 崩全崩)", "mps-control-daemon"],
                 ["MIG", "硬件级", "硬件级(SM 划分)", "硬件级", "驱动/硬件"],
             ]},
            {"t": "note", "kind": "src", "x": "MPS 限额算法：每卡显存上限 = TotalMemory / replicas（均分）；线程百分比 = 100 / replicas。通过 echo 'set_default_device_pinned_mem_limit <idx> <N>M' 和 set_default_active_thread_percentage 写进 control daemon。" + A("pinnedMemLimits") + " / " + A("activeThreadPercentage")},
            {"t": "note", "kind": "src", "x": "MPS daemon 启动前把每张卡 compute mode 设为 EXCLUSIVE_PROCESS（nvidia-smi -c），保证只有 MPS server 一个进程直接持有 GPU context，其余进程都经 MPS 转发。" + A("setComputeMode")},
            {"t": "p", "x": "健康检查：注册 NVML 事件（XidCriticalError|双比特ECC|单比特ECC），eventSet.Wait(5000) 循环。只处理 XidCriticalError；7 个『应用级错误』Xid 硬编码忽略：13,31,32,43,45,68,69（GPU 本身没坏，是程序错）。DP_DISABLE_HEALTHCHECKS / DP_ENABLE_HEALTHCHECKS 环境变量可覆盖。"},
            {"t": "note", "kind": "comment", "x": "硬编码忽略列表注释原话：「Application errors: the GPU should still be healthy」" + R("internal/rm/health.go", 273, "Application errors")},
            {"t": "note", "kind": "src", "x": "MIG 事件精确匹配：事件带 (GI,CI)，只有 matchesMigEvent 命中的 MIG 设备被标坏，同卡其他实例不受牵连。" + R("internal/rm/health.go", 56, "func matchesMigEvent")},
         ],
         files=[
            {"loc": A("ValidateRequest"), "what": "共享资源单容器请求>1 的拒绝逻辑（failRequestsGreaterThanOne）"},
            {"loc": A("mps.Start"), "what": "EXCLUSIVE_PROCESS→建目录→起 daemon→写限额→.started 文件"},
            {"loc": A("updateResponseForMPS"), "what": "Allocate 响应注入 CUDA_MPS_PIPE_DIRECTORY + pipe/shm 挂载"},
            {"loc": A("checkHealth"), "what": "NVML 事件循环主体"},
            {"loc": A("getDisabledHealthCheckXids"), "what": "禁用/启用 Xid 合并：显式 enable > 硬编码 ignore > 显式 disable"},
            {"loc": A("getMPSOptions"), "what": "MPS 不支持 MIG 设备（直接报错）"},
         ],
         params=[
            {"name": "sharing.mps.resources[].replicas", "default": "(必填)", "note": "决定显存/线程均分份额：replicas=4 → 每客户端 25% 显存 + 25% 线程", "loc": A("pinnedMemLimits")},
            {"name": "--mps-root", "default": flag_default("nvidia-device-plugin", "mps-root"), "note": "MPS 模式必填；host 上 pipe/log/shm 目录根，daemon 与业务 Pod 都要挂", "loc": flag_loc("nvidia-device-plugin", "mps-root")},
            {"name": "DP_DISABLE_HEALTHCHECKS", "default": "(未设置)", "note": "all=全关；逗号分隔 Xid 列表=选择性忽略。注意这是环境变量不是 flag（源码 TODO 想升级为配置项）", "loc": R("internal/rm/health.go", 34, "envDisableHealthChecks")},
            {"name": "sharing.*.failRequestsGreaterThanOne", "default": "MPS 侧强制 true", "note": "防止单容器拿多个共享副本绕过限额（拿 2 份=2 倍配额）", "loc": R("api/config/v1/config.go", 73, "FailRequestsGreaterThanOne")},
         ],
         flow=[
            "输入（MPS）：config.sharing.mps.replicas=N + 设备 TotalMemory",
            "处理：daemon 侧算限额写 control pipe；插件侧 Allocate 注入 pipe 目录 env+挂载",
            "输出：容器内 CUDA 进程自动连 MPS server，显存/线程限额生效",
            "输入（健康）：NVML Xid 事件流",
            "处理：过滤忽略列表→按 UUID/GI/CI 定位设备→unhealthy channel",
            "输出：ListAndWatch 重发清单，kubelet 停止向坏卡分配（已运行容器不动）",
         ],
         why=[
            {"t": "p", "x": "<b>为什么 MPS 限额是均分而不是按需配置？</b>当前实现取『同资源所有副本同权』的最简模型：TotalMemory/replicas。要不等份配额，得建多个资源名各配不同 replicas（如 gpu-shared-2 和 gpu-shared-4）——源码未提供每副本独立配额。"},
            {"t": "p", "x": "<b>为什么忽略那 7 个 Xid？</b>它们是应用错误的副产品（非法访存、页错误），GPU 硬件无恙。若不忽略，一个用户程序写崩 kernel 就会把整卡标坏影响其他租户。注释还留了 FIXME 说这个列表该正式化文档化。"},
         ],
         pitfalls=[
            {"wrong": "「time-slicing 的 replicas 数就是显存份数」", "right": "无任何显存隔离。10 副本=10 个容器可同时 malloc 整卡显存，第 11 个 OOM 的是运气差的那个。要限额用 MPS。", "loc": A("updateDeviceMapWithReplicas")},
            {"wrong": "「MPS 限额是硬限制，超了 malloc 返回错误」", "right": "pinned mem limit 超限时 CUDA 分配失败（这是硬的）；但 active thread percentage 是调度权重不是墙钟配额，空闲时别的客户端可用满卡。", "loc": A("mps.Start")},
            {"wrong": "「MPS 可以和 MIG 组合用」", "right": "getMPSOptions 遇到 MIG 设备直接报错 sharing using MPS is not supported for MIG devices；validateFlags 也拒绝 mig-strategy=mixed + MPS。", "loc": A("getMPSOptions")},
            {"wrong": "「设备标 Unhealthy 会驱逐运行中的 Pod」", "right": "只影响后续分配。kubelet 不会因设备 Unhealthy 杀已运行容器；要不要驱逐是上层（如 node problem detector）的事。", "loc": A("ListAndWatch")},
         ]),

    # ---------- m8 运维 ----------
    dict(id="m8", tag="OPS", title="命令行与运维入口：GFD 标签、日志与故障定位",
         lead="运维视角三件事：看资源（kubectl describe node）、看标签（GFD 产物）、看日志（klog 结构化日志 + MPS control.log tail）。四个二进制各自的 CLI 就是全部运维接口，没有 HTTP API。",
         analogy="物业巡检三板斧：查台账（node capacity/allocatable）、看户型宣传页（GFD 标签）、翻值班日志（Pod logs）。房管员不会给你开网页控制台——所有状态都在 K8s 对象和日志里。",
         defn="GFD（GPU Feature Discovery）把 NVML 查到的设备属性写成节点标签（nvidia.com/gpu.product、gpu.count、gpu.memory、cuda 版本等），供 nodeSelector/affinity 按型号选卡。输出两条路：文件（NFD 读取）或 NodeFeature CR（NFD API）。",
         purpose=[
            {"t": "p", "x": "GFD 循环：NewLabelers 合并 timestamp/product/count/memory/架构/MIG 标签 → Outputer 输出 → sleep-interval（默认 60s）后重来；SIGHUP 重载配置。oneshot=true 打标一次退出（initContainer 用法）。"},
            {"t": "note", "kind": "src", "x": "标签键格式：<资源名>.<suffix>，如 nvidia.com/gpu.product=NVIDIA-A100-SXM4-80GB、nvidia.com/gpu.count=8、nvidia.com/gpu.replicas=10、nvidia.com/gpu.sharing-strategy=time-slicing。" + R("internal/lm/resource.go", 155, "func (rl resourceLabeler) key")},
            {"t": "note", "kind": "src", "x": "use-node-feature-api=true（当前默认）走 NodeFeature CR：创建/更新 nfd node-feature 对象，由 NFD master 转成节点标签；false 走老路写 /etc/kubernetes/node-feature-discovery/features.d/gfd 文件。" + A("GFD输出NodeFeature")},
            {"t": "p", "x": "故障定位速查：资源不出现→查插件日志 'Retrieving plugins'/'No devices found'；NVML init 失败→日志会打印 runtime 配置指引（factory.go 里那段 Errorf）；Allocate 报错→invalid allocation request 说明 kubelet 账本与插件设备表不一致（常见于换配置后未重启 kubelet）。"},
         ],
         files=[
            {"loc": R("cmd/gpu-feature-discovery/main.go", 240, "func (d *gfd) run"), "what": "GFD 主循环 rerun: 标签"},
            {"loc": R("internal/lm/labeler.go", 33, "func NewLabelers"), "what": "标签器组装"},
            {"loc": A("GFDToFile"), "what": "文件输出器（NFD features.d）"},
            {"loc": R("internal/lm/timestamp.go", 35, "gfd.timestamp"), "what": "时间戳标签（no-timestamp 可关）"},
            {"loc": R("cmd/mps-control-daemon/mps/daemon.go", 139, "newTailer"), "what": "MPS control.log tail 到容器 stdout"},
         ],
         params=[
            {"name": "gfd --sleep-interval", "default": flag_default("gpu-feature-discovery", "sleep-interval"), "note": "打标周期；infinite=只打一次然后挂着（配合 NFD API）", "loc": flag_loc("gpu-feature-discovery", "sleep-interval")},
            {"name": "gfd --oneshot", "default": flag_default("gpu-feature-discovery", "oneshot"), "note": "打一次就退出；适合 initContainer", "loc": flag_loc("gpu-feature-discovery", "oneshot")},
            {"name": "gfd --output-file", "default": flag_default("gpu-feature-discovery", "output-file"), "note": "NFD 读取的标签文件路径；退出时会删除（防止陈旧标签）", "loc": flag_loc("gpu-feature-discovery", "output-file")},
            {"name": "gfd --mig-strategy", "default": flag_default("gpu-feature-discovery", "mig-strategy"), "note": "必须与插件一致，否则标签与资源名对不上", "loc": flag_loc("gpu-feature-discovery", "mig-strategy")},
         ],
         flow=[
            "输入：NVML 设备属性 + 节点名（Downward API env）",
            "处理：labelers 合并 → Labels map → NodeFeature CR 或文件",
            "输出：节点标签可被 nodeSelector 使用；kubectl get node --show-labels 可见",
         ],
         why=[
            {"t": "p", "x": "<b>为什么 GFD 独立成二进制而不是插件顺手打标？</b>职责分离：打标需要 kube API 权限（NodeFeature CR），插件本体不需要任何 K8s API 权限（只跟 kubelet 说话）。拆开后插件的 RBAC 可以为零，攻击面更小。"},
            {"t": "p", "x": "<b>为什么退出时删标签文件？</b>插件撤走后节点不再有 GPU 资源，留着旧标签会让调度器把 GPU 任务调过来。removeOutputFile 在 run() 的 defer 里执行。"},
         ],
         pitfalls=[
            {"wrong": "「GFD 标签是实时的」", "right": "默认 60s 周期，且 NFD 还有一层处理延迟。卡刚坏时标签可能滞后，真正的分配保护靠 ListAndWatch 健康流。", "loc": flag_loc("gpu-feature-discovery", "sleep-interval")},
            {"wrong": "「插件日志里能看到每个 Pod 分到哪张卡」", "right": "Allocate 日志不含 Pod 名（协议里没有）。要对账得看 kubelet 日志或容器内 NVIDIA_VISIBLE_DEVICES。", "loc": A("Allocate")},
         ]),

    # ---------- m9 构建测试 ----------
    dict(id="m9", tag="BUILD & TEST", title="构建、测试与调试：make 体系、mock 与 e2e",
         lead="标准 Go 工程：make build 出四个二进制，单测靠 moq 生成的接口 mock（不需要真 GPU），e2e 用真实 GPU 集群（holodeck/kind）。调试手段主要是 klog -v 级别与配置文件 dump。",
         analogy="出厂质检三道关：零件检验（单测：用假 NVML 接口测逻辑）、整机空转（build+lint）、真车路试（e2e：真 GPU 节点上跑 Pod 验证）。你在家没有真车（GPU），前两关照样能跑。",
         defn="moq 是 Go 接口 mock 生成器：rm_mock.go / device_mock.go 由 //go:generate moq 注释驱动生成，测试里给 ResourceManager / nvml.Interface 塞假实现，无需硬件。条件编译方面本仓库几乎不用 build tag（仅 internal/dependencies 一个 //go:build dependencies 工具文件），行为分支全部走运行时配置。",
         purpose=[
            {"t": "tbl", "head": ["命令", "作用", "来源"],
             "rows": [
                 ["make build / make cmds", "构建四个二进制到当前目录", R("Makefile", 1, "#")],
                 ["make test", "go test 单测（含 mock，无 GPU 可跑）", "Makefile:test"],
                 ["make check", "fmt/lint/mod-verify/helm schema 检查", "Makefile:check"],
                 ["make generate", "moq 重新生成 mock + helm values schema", "Makefile:generate"],
                 ["tests/e2e", "真集群 e2e（device-plugin/GFD 两个 suite）", "tests/e2e/e2e_test.go"],
             ]},
            {"t": "note", "kind": "src", "x": "mock 生成指令原话：//go:generate moq -rm -fmt=goimports -stub -out rm_mock.go . ResourceManager —— rm_mock.go 319 行、device_mock.go 474 行都是生成物，不要手改。" + R("internal/rm/rm.go", 41, "go:generate")},
            {"t": "p", "x": "调试三板斧：①启动日志必 dump 完整生效配置（Running with config: + JSON），配置合并结果一目了然；②klog -v=4 以上看 gRPC 细节；③MPS 问题看 control.log（daemon 已 tail 到 stdout）。"},
            {"t": "note", "kind": "src", "x": "启动即打印配置：" + R("cmd/nvidia-device-plugin/main.go", 389, "Running with config") + "。这是排查『flag/env/文件谁赢了』的第一现场。"},
            {"t": "p", "x": "部署形态：deployments/helm/nvidia-device-plugin 是官方 chart（含 config-manager sidecar、GFD、可选 MPS daemonset 模板）；deployments/static 是裸 YAML。镜像 nvcr.io/nvidia/k8s-device-plugin。demo/clusters/kind 提供本地 kind 集群脚本。"},
         ],
         files=[
            {"loc": R("internal/rm/rm.go", 41, "go:generate"), "what": "moq 生成指令"},
            {"loc": R("internal/dependencies/dependencies.go", 1, "go:build"), "what": "全仓库唯一 build tag（工具依赖清单，不参与正常构建）"},
            {"loc": R("tests/e2e/device-plugin_test.go", 1, "/*"), "what": "e2e：真集群验证资源上报与分配"},
            {"loc": R("deployments/helm/nvidia-device-plugin/values.yaml", 83, "repository"), "what": "官方镜像仓库"},
         ],
         params=[
            {"name": "helm config.map / config.default", "default": "(空)", "note": "chart 内建 ConfigMap 多配置；配合节点 label 切换", "loc": R("deployments/helm/nvidia-device-plugin/values.yaml", 26, "map:")},
            {"name": "helm failOnInitError", "default": "null(=用二进制默认 true)", "note": "混合集群统一 DaemonSet 时设 false", "loc": R("deployments/helm/nvidia-device-plugin/values.yaml", 39, "failOnInitError")},
         ],
         flow=[
            "输入：源码 + go.mod（vendor 目录自带全部依赖）",
            "处理：make build（CGO 由 go-nvml 决定）→ 容器镜像 → helm install",
            "输出：DaemonSet 跑起来，node capacity 出现 nvidia.com/gpu",
         ],
         why=[
            {"t": "p", "x": "<b>为什么 vendor 全量入库？</b>发布二进制与镜像构建要求可复现；go-nvml/go-nvlib 版本与驱动行为强相关，锁死 vendor 避免上游漂移。tests/ 还有独立 vendor（e2e 依赖 helm/kind 等重库，与主模块隔离）。"},
            {"t": "p", "x": "<b>为什么几乎不用条件编译？</b>Go 惯例是接口+运行时分支替代 #ifdef：平台差异（NVML/tegra/WSL）走 deviceDiscoveryStrategy 分派，测试差异走 moq 注入。唯一 build tag 是 dependencies 工具清单。"},
         ],
         pitfalls=[
            {"wrong": "「单测需要 GPU 机器」", "right": "internal/rm 与 api/config 的单测全部走 mock/纯逻辑，笔记本可跑 make test。需要真 GPU 的只有 tests/e2e。", "loc": R("internal/rm/rm.go", 41, "go:generate")},
            {"wrong": "「go:generate 生成的 mock 可以手工微调」", "right": "make generate 会整文件覆盖。要改行为在测试里给 mock 的 Func 字段赋值，不改生成文件。", "loc": R("internal/rm/rm.go", 41, "go:generate")},
         ]),
]

# ============ 14 步主流程 ============
steps = [
    dict(n=1, phase="启动", actor="main", fast=True, title="解析配置：flag > env > 文件",
         io="输入: os.Args + CONFIG_FILE → 输出: *spec.Config",
         why="loadConfig 调 spec.NewConfig 三级合并，随后 DisableResourceNamingInConfig 清掉不支持的自定义命名。启动日志会 dump 最终配置 JSON。",
         loc=A("loadConfig")),
    dict(n=2, phase="启动", actor="main", fast=False, title="构造 NVML 句柄并校验 flag",
         io="输入: driver-root → 输出: nvmllib + validateFlags 通过",
         why="tryResolveLibrary 在 driver-root 下 6 个标准目录找 libnvidia-ml.so.1；validateFlags 检查策略组合合法性（如 MPS+mixed 拒绝）。",
         loc=A("startPlugins")),
    dict(n=3, phase="启动", actor="rm", fast=True, title="设备发现：NVML 枚举 → DeviceMap",
         io="输入: VisitDevices/VisitMigDevices → 输出: map[资源名]Devices",
         why="整卡按 pattern 匹配（默认 * 全收）；MIG-enabled 卡跳过整卡条目；single 策略校验全节点规格统一。每设备记录 UUID/路径/NUMA/显存。",
         loc=A("NewDeviceMap")),
    dict(n=4, phase="启动", actor="rm", fast=True, title="共享副本展开：GPU-uuid → GPU-uuid::0..N-1",
         io="输入: sharing.timeSlicing/mps.replicas=N → 输出: 设备数 ×N",
         why="updateDeviceMapWithReplicas 给每个副本造 AnnotatedID（::后缀），Health/Topology/Paths 全部继承原卡。这就是 time-slicing『一张卡变十张』的全部真相。",
         loc=A("updateDeviceMapWithReplicas")),
    dict(n=5, phase="启动", actor="plugin", fast=False, title="每资源一个 gRPC server 监听 unix socket",
         io="输入: 资源名+sessionID → 输出: /var/lib/kubelet/device-plugins/nvidia-gpu-<hex>.sock",
         why="Serve 先 removeStaleSockets（试连接确认无监听才删），再 Listen；崩溃自动重启，1 小时内超 5 次 Fatal。",
         loc=A("plugin.Serve")),
    dict(n=6, phase="启动", actor="plugin→kubelet", fast=True, title="Register：向 kubelet 报到",
         io="输入: RegisterRequest{v1beta1, Endpoint, nvidia.com/gpu} → 输出: kubelet 认识了这个插件",
         why="拨 kubelet.sock 发注册请求，声明 GetPreferredAllocationAvailable=true。kubelet 随后主动连插件的 socket。",
         loc=A("plugin.Register")),
    dict(n=7, phase="启动", actor="plugin→kubelet", fast=True, title="ListAndWatch：上报设备清单，node capacity 更新",
         io="输入: apiDevices() → 输出: node.status.capacity[nvidia.com/gpu]=N",
         why="流式长连接：首发全量，之后阻塞等 health channel。调度器从 apiserver 看到这个额度才可能把 GPU Pod 调来。同时 go CheckHealth 开始 NVML 事件监听。",
         loc=A("ListAndWatch")),
    dict(n=8, phase="分配", actor="scheduler", fast=False, title="业务 Pod 调度到本节点",
         io="输入: Pod{nvidia.com/gpu:1} → 输出: Pod.spec.nodeName=本节点",
         why="kube-scheduler 只看 node capacity/allocatable 的扩展资源数字，不知道 GPU 为何物。这一步不在本仓库，列出来是为了定位『卡在哪一环』。",
         loc=R("internal/plugin/server.go", 57, "implements the Kubernetes device plugin API")),
    dict(n=9, phase="分配", actor="kubelet→plugin", fast=True, title="GetPreferredAllocation：你推荐哪张卡？",
         io="输入: available+required+size → 输出: 偏好设备 ID 列表",
         why="整卡且无副本注解→go-gpuallocator 拓扑对齐（NVLink 打分）；共享/MIG→distributed/packed/spread 贪心堆。kubelet 参考但不保证采纳。",
         loc=A("getPreferredAllocation_rm")),
    dict(n=10, phase="分配", actor="kubelet", fast=False, title="kubelet 拍板设备 IDs",
         io="输入: 偏好建议+自身账本 → 输出: AllocateRequest.DevicesIds",
         why="设备管理器有自己的已分配账本（checkpoint 持久化在 /var/lib/kubelet/device-plugins/），最终决定权在 kubelet。",
         loc=R("internal/plugin/server.go", 357, "func (plugin *nvidiaDevicePlugin) Allocate")),
    dict(n=11, phase="分配", actor="plugin", fast=True, title="Allocate 校验：ID 认识吗？共享超 1 拒绝吗？",
         io="输入: DevicesIds → 输出: 通过 / invalid allocation request",
         why="ValidateRequest 逐 ID 查设备表；共享资源且 failRequestsGreaterThanOne=true 时单容器请求>1 直接拒——防止拿多份副本绕限额。",
         loc=A("ValidateRequest")),
    dict(n=12, phase="发货", actor="plugin", fast=True, title="去副本注解 + 按方言组装响应",
         io="输入: GPU-uuid::3 → 输出: Envs{NVIDIA_VISIBLE_DEVICES:GPU-uuid} (+CDI/mounts)",
         why="uniqueDeviceIDsFromAnnotatedDeviceIDs 剥掉 ::N 去重（同卡多副本只发一次设备）；envvar/volume-mounts/CDI 按策略拼装；MPS 加 pipe 目录；GDS/GDRCopy 加开关 env。",
         loc=A("getAllocateResponse")),
    dict(n=13, phase="发货", actor="kubelet→CRI", fast=False, title="响应转给容器运行时",
         io="输入: ContainerAllocateResponse → 输出: CreateContainerRequest(envs/mounts/CDI)",
         why="kubelet 把 env/mount 合并进 CRI 请求。nvidia-container-runtime hook（或 CDI 注入器）据此改写 OCI spec：挂 /dev/nvidiaN、驱动库，设 CUDA 可见设备。",
         loc=R("internal/plugin/server.go", 406, "DeviceListStrategyEnvVar")),
    dict(n=14, phase="发货", actor="container", fast=True, title="容器启动，CUDA 只看到分到的卡",
         io="输入: NVIDIA_VISIBLE_DEVICES=GPU-uuid → 输出: cudaGetDeviceCount()=1",
         why="设备过滤发生在容器创建时（hook/CDI），不是 CUDA 运行时。插件到此退场——后续计算完全不经过它。",
         loc=R("internal/plugin/server.go", 533, "deviceListEnvVar")),
]

# ============ 参数手册（策展） ============
criteria = [
    {"k": "影响大 (I=3)", "x": "改变资源语义/隔离级别/发货机制：mig-strategy、sharing.*、device-list-strategy、fail-on-init-error"},
    {"k": "常调 (F=3)", "x": "几乎每个生产集群都要碰：replicas、driver-root、failOnInitError、node-label"},
    {"k": "易误解 (T)", "x": "名字与实际行为有落差：replicas≠显存切分、failRequestsGreaterThanOne 两侧默认不对称、resources 自定义被忽略、index 策略的稳定性陷阱"},
]
params = [
    dict(n="--mig-strategy", d=flag_default("nvidia-device-plugin", "mig-strategy"), c="plugin", I=3, F=2, T=True,
         x="none/single/mixed。single 要求全节点 MIG 规格统一且仍叫 nvidia.com/gpu；mixed 每规格一个资源名（mig-1g.10gb）。开了 MIG 的卡在非 none 策略下不再出整卡条目。",
         loc=flag_loc("nvidia-device-plugin", "mig-strategy")),
    dict(n="sharing.timeSlicing.resources[].replicas", d="(必填 ≥2)", c="config", I=3, F=3, T=True,
         x="同一张卡上报 N 个副本（::0..N-1），无显存/算力隔离。写 1 解析报错。这是『数字游戏』不是虚拟化。",
         loc=R("api/config/v1/replicas.go", 251, "s.Replicas < 2")),
    dict(n="sharing.mps.resources[].replicas", d="(必填 ≥2)", c="config", I=3, F=2, T=False,
         x="MPS 共享份数：每客户端显存上限=TotalMemory/N，线程百分比=100/N。与 timeSlicing 互斥（MPS 优先）。",
         loc=A("pinnedMemLimits")),
    dict(n="--device-list-strategy", d=flag_default("nvidia-device-plugin", "device-list-strategy"), c="plugin", I=3, F=2, T=True,
         x="envvar/volume-mounts/cdi-annotations/cdi-cri 可多选。volume-mounts 的 HostPath 全是 /dev/null，信息在 ContainerPath 里——不是真的挂设备。",
         loc=flag_loc("nvidia-device-plugin", "device-list-strategy")),
    dict(n="--device-id-strategy", d=flag_default("nvidia-device-plugin", "device-id-strategy"), c="plugin", I=2, F=1, T=True,
         x="uuid（默认，稳定）/index（驱动重载后可能错位）。kubelet checkpoint 存的是这个 ID，换策略需清 checkpoint。",
         loc=flag_loc("nvidia-device-plugin", "device-id-strategy")),
    dict(n="--fail-on-init-error", d=flag_default("nvidia-device-plugin", "fail-on-init-error"), c="plugin", I=3, F=3, T=False,
         x="true=NVML 初始化失败即退出；false=无限等待（混合集群统一 DaemonSet 必设）。GFD 同名 flag 独立设置。",
         loc=flag_loc("nvidia-device-plugin", "fail-on-init-error")),
    dict(n="--driver-root", d=flag_default("nvidia-device-plugin", "driver-root"), c="plugin", I=2, F=3, T=False,
         x="驱动容器化（GPU Operator）时=/run/nvidia/driver。影响 NVML 库搜索路径；dev-root 未设时回退到它。",
         loc=flag_loc("nvidia-device-plugin", "driver-root")),
    dict(n="--shared-devices-allocation-policy", d=flag_default("nvidia-device-plugin", "shared-devices-allocation-policy"), c="plugin", I=2, F=1, T=True,
         x="distributed/packed/spread 只作用于共享与 MIG 资源的选卡建议；整卡走拓扑对齐不受此影响。packed 不省显存，省整卡空闲数。",
         loc=flag_loc("nvidia-device-plugin", "shared-devices-allocation-policy")),
    dict(n="--pass-device-specs", d=flag_default("nvidia-device-plugin", "pass-device-specs"), c="plugin", I=2, F=1, T=False,
         x="true=Allocate 直接带 /dev/nvidiaN 等设备节点（绕过 runtime hook 的设备注入部分）。4 个可选节点（nvidiactl/uvm/uvm-tools/modeset）存在才加。",
         loc=flag_loc("nvidia-device-plugin", "pass-device-specs")),
    dict(n="--mps-root", d=flag_default("nvidia-device-plugin", "mps-root"), c="plugin", I=2, F=2, T=False,
         x="MPS 模式必填（validateFlags 强制）。host 上 MPS pipe/log/shm 根目录；daemon 容器挂到 /mps，业务容器挂 pipe 子目录。",
         loc=flag_loc("nvidia-device-plugin", "mps-root")),
    dict(n="sharing.*.failRequestsGreaterThanOne", d="MPS 强制 true / timeSlicing 默认允许", c="config", I=2, F=1, T=True,
         x="不对称陷阱：NewConfig 只给 MPS 补默认 true；timeSlicing 不补（nil=允许单容器拿多副本）。要一致行为需显式配置。",
         loc=R("api/config/v1/config.go", 73, "FailRequestsGreaterThanOne")),
    dict(n="DP_DISABLE_HEALTHCHECKS", d="(未设置)", c="env", I=2, F=1, T=True,
         x="all=关闭全部健康检查；Xid 逗号列表=选择性忽略。是环境变量不是 flag（源码 TODO 承认该升级为配置）。DP_ENABLE_HEALTHCHECKS 可反向覆盖。",
         loc=R("internal/rm/health.go", 34, "envDisableHealthChecks")),
    dict(n="config-manager --node-label", d=flag_default("config-manager", "node-label"), c="config-manager", I=2, F=3, T=False,
         x="watch 的节点 label。kubectl label node 改值即触发配置热切换（symlink+SIGHUP），无需重启 Pod。",
         loc=flag_loc("config-manager", "node-label")),
    dict(n="gfd --sleep-interval", d=flag_default("gpu-feature-discovery", "sleep-interval"), c="gfd", I=1, F=2, T=False,
         x="打标周期，支持 infinite（打一次后挂着）。标签有延迟，实时健康靠 ListAndWatch。",
         loc=flag_loc("gpu-feature-discovery", "sleep-interval")),
    dict(n="--kubelet-socket", d=flag_default("nvidia-device-plugin", "kubelet-socket"), c="plugin", I=2, F=1, T=True,
         x="设空=完全不连 kubelet（只生成 CDI spec 的模式）。不是『换个路径』那么简单，是关闭注册。",
         loc=flag_loc("nvidia-device-plugin", "kubelet-socket")),
    dict(n="resources.gpus/migs（配置文件）", d="强制忽略", c="config", I=1, F=1, T=True,
         x="写了会被 DisableResourceNamingInConfig 清空并 Warning。当前版本自定义资源命名未开放，别在这浪费时间。",
         loc=A("DisableResourceNamingInConfig")),
]

# ============ 结构体浏览器 ============
STRUCT_NOTES = {
    "Config": "配置文件根结构：version + flags + resources + sharing + imex 四大块。",
    "CommandLineFlags": "CLI 等价配置。全指针字段——nil 表示『配置文件没给』，合并时以此判断优先级。",
    "PluginCommandLineFlags": "插件专属 flag 的配置文件形态。",
    "GFDCommandLineFlags": "GFD 专属：oneshot/sleepInterval/outputFile 等。",
    "Sharing": "timeSlicing 与 mps 二选一：SharingStrategy() 里 MPS 优先。",
    "ReplicatedResources": "共享配置通用壳：renameByDefault / failRequestsGreaterThanOne / resources[]。",
    "ReplicatedResource": "一条共享规则：name + devices(全部/数量/列表) + replicas(≥2)。",
    "ReplicatedDevices": "union 语义：All/Count/List 三选一，自定义 UnmarshalJSON 支持 \"all\"/数字/数组三种写法。",
    "Device": "rm.Device = pluginapi.Device + Paths/Index/TotalMemory/ComputeCapability/Replicas。ID 可带 ::N 副本注解。",
    "replicaCount": "贪心分配的每卡计数：total/available，allocated()=差值。",
    "gpuAllocState": "贪心堆元素：共享 replicaCount 指针 + pickedFrom + requiredReplicas + 剩余候选。",
    "gpuPriorityQueue": "container/heap 实现，Less 由策略比较器决定。",
    "nvidiaDevicePlugin": "gRPC server 本体：rm + config + socket + health/stop channel + mps 选项。",
    "mpsOptions": "插件侧 MPS 挂钩：enabled + daemon 句柄 + hostRoot。",
    "Daemon": "MPS control daemon 管理器：rm + root + logTailer。",
    "Resource": "资源匹配规则：pattern(通配) + name。",
    "Resources": "gpus/migs 两组匹配规则（当前自定义被禁用，只用默认 *）。",
    "Imex": "GB200 IMEX 通道配置：channelIDs + required。",
}
structs = []
for s in structs_raw:
    structs.append({
        "type": s["struct"],
        "loc": f'{s["file"]}:{s["line"]}',
        "note": STRUCT_NOTES.get(s["struct"], ""),
        "fields": [{"name": f["name"], "type": f["type"], "line": f["line"]} for f in s["fields"]],
    })

# ============ 全量 flag 表 ============
allFlags = []
for binary, fl in flags.items():
    for f in fl:
        d = f["default"]
        ds = "(未设置)" if d is None else (",".join(map(str, d)) if isinstance(d, list) else str(d))
        allFlags.append({"n": f["name"], "bin": binary, "kind": f["type"], "d": ds,
                         "env": ",".join(f["env"]), "loc": f["ref"]})

# ============ 环境变量表（源码确认的消费点） ============
envs = [
    {"n": "NVIDIA_VISIBLE_DEVICES", "w": "插件写→runtime hook 读", "x": "设备可见性清单（UUID 或 index 逗号分隔）", "loc": R("internal/plugin/server.go", 49, "deviceListEnvVar")},
    {"n": "CUDA_MPS_PIPE_DIRECTORY", "w": "插件写→容器内 CUDA 读", "x": "MPS 客户端连 control daemon 的 pipe 目录", "loc": R("internal/plugin/mps.go", 79, "CUDA_MPS_PIPE_DIRECTORY")},
    {"n": "CUDA_MPS_LOG_DIRECTORY", "w": "daemon 自用", "x": "MPS control.log 目录", "loc": R("cmd/mps-control-daemon/mps/daemon.go", 88, "CUDA_MPS_LOG_DIRECTORY")},
    {"n": "NVIDIA_GDRCOPY / NVIDIA_GDS / NVIDIA_MOFED", "w": "插件写→toolkit hook 读", "x": "三个加速特性开关 env（值恒为 enabled）", "loc": R("internal/plugin/server.go", 391, "NVIDIA_GDRCOPY")},
    {"n": "DP_DISABLE_HEALTHCHECKS", "w": "运维设→插件读", "x": "all 或 Xid 列表，忽略健康事件", "loc": R("internal/rm/health.go", 34, "envDisableHealthChecks")},
    {"n": "DP_ENABLE_HEALTHCHECKS", "w": "运维设→插件读", "x": "显式启用 Xid（覆盖 disable 与硬编码忽略）", "loc": R("internal/rm/health.go", 40, "envEnableHealthChecks")},
    {"n": "MIG_STRATEGY / FAIL_ON_INIT_ERROR / ...", "w": "helm/运维设→CLI 读", "x": "每个 flag 的 EnvVars 等价物，全量见 flag 表 env 列", "loc": flag_loc("nvidia-device-plugin", "mig-strategy")},
    {"n": "NVIDIA_IMEX_CHANNELS", "w": "插件写→容器读", "x": "IMEX 通道 ID 列表（GB200 场景）", "loc": R("internal/plugin/server.go", 543, "ImexChannelEnvVar")},
]

# ============ 术语表 ============
glossary = [
    dict(en="Device Plugin", cn="设备插件", x="kubelet 的 gRPC 扩展机制，把厂商硬件暴露成可调度扩展资源。"),
    dict(en="Extended Resource", cn="扩展资源", x="node capacity 里除 cpu/memory 外的资源名，如 nvidia.com/gpu。调度器只认数字。"),
    dict(en="NVML", cn="NVIDIA 管理库", x="libnvidia-ml.so.1，nvidia-smi 背后的 C 库；插件的设备信息唯一来源。"),
    dict(en="MIG (Multi-Instance GPU)", cn="多实例 GPU", x="A100/H100 硬件分区：GI 切显存+SM，CI 再切计算引擎；硬件级隔离。"),
    dict(en="GI / CI", cn="GPU 实例 / 计算实例", x="MIG 两级分区坐标。MIG 设备 index 格式 i:j，事件按 (GI,CI) 精确匹配。"),
    dict(en="MPS (Multi-Process Service)", cn="多进程服务", x="CUDA 多进程共享 GPU 的官方服务；可设每客户端显存与线程百分比限额。"),
    dict(en="Time-Slicing", cn="时间片共享", x="本插件语境=把一张卡上报 N 个副本，无隔离；GPU 驱动本身的时间片调度是另一回事。"),
    dict(en="AnnotatedID", cn="带注解设备 ID", x="GPU-uuid::N 格式，N 是副本号；Allocate 时剥掉 ::N 去重。"),
    dict(en="CDI (Container Device Interface)", cn="容器设备接口", x="CNCF 标准：JSON spec 描述设备注入，取代厂商私有 runtime hook。"),
    dict(en="ListAndWatch", cn="设备清单流", x="插件→kubelet 的长连接流，首发全量、健康变化时重发。"),
    dict(en="GetPreferredAllocation", cn="偏好分配建议", x="kubelet 分配前征询插件意见；拓扑对齐/策略堆在这里跑。"),
    dict(en="Allocate", cn="分配/发货", x="kubelet 告知最终设备 IDs，插件返回 env/mount/CDI 清单；无 Pod 身份。"),
    dict(en="Xid", cn="NVIDIA 错误事件码", x="驱动上报的 GPU 错误编号；13/31/43 等是应用错误（卡没坏），插件硬编码忽略 7 个。"),
    dict(en="ECC", cn="纠错码", x="显存位翻转检测；单比特可纠、双比特不可纠，两者都在健康事件掩码里。"),
    dict(en="NVLink", cn="NV 高速互联", x="GPU 间直连总线；拓扑对齐选卡按链路打分，多卡训练通信快数倍。"),
    dict(en="GFD (GPU Feature Discovery)", cn="GPU 特征发现", x="独立二进制，把设备属性写成 nvidia.com/gpu.* 节点标签。"),
    dict(en="NFD (Node Feature Discovery)", cn="节点特征发现", x="K8s 生态的通用打标组件；GFD 经文件或 NodeFeature CR 把标签交给它。"),
    dict(en="DaemonSet", cn="守护进程集", x="每节点一 Pod 的工作负载；插件/GFD 的标准部署形态。"),
    dict(en="ConfigMap", cn="配置字典", x="K8s 配置对象；多份命名配置挂进插件 Pod，label 选哪份。"),
    dict(en="IMEX", cn="跨节点显存导出通道", x="GB200 NVL72 场景的 internode memory exchange；/dev/nvidia-caps-imex-channels/channelN。"),
    dict(en="GDRCopy / GDS / MOFED", cn="三种 IO 加速", x="低延迟显存拷贝 / GPU 直读存储 / Mellanox OFED 网络栈；插件只注入开关 env。"),
    dict(en="Tegra", cn="Jetson 平台", x="嵌入式 NVIDIA SoC；设备发现走 CSV 文件而非 NVML。"),
    dict(en="moq", cn="Go mock 生成器", x="//go:generate moq 生成接口假实现，单测无需真 GPU。"),
    dict(en="kubelet checkpoint", cn="设备账本持久化", x="/var/lib/kubelet/device-plugins/kubelet_internal_checkpoint，记录已分配设备 IDs。"),
]

# ============ 自检清单 ============
checklist = [
    dict(i="配置优先级 flag>env>文件", c="注释说明", loc=A("NewConfig"), n="NewConfig 注释原话写明三级顺序；实现经 updateFromCLIFlag 的 IsSet 判断"),
    dict(i="每资源名一个 gRPC server", c="源码支撑", loc=A("plugin.New"), n="遍历 resourceManagers 逐个 devicePluginForResource"),
    dict(i="kubelet 重启靠 inotify kubelet.sock 重建检测", c="源码支撑", loc=R("cmd/nvidia-device-plugin/main.go", 319, "fsnotify.Create"), n="event.Name==kubeletSocket 且 Create 事件→goto restart"),
    dict(i="启动失败 30s 重试", c="源码支撑", loc=R("cmd/nvidia-device-plugin/main.go", 304, "30 * time.Second"), n="restartPlugins=true 时 time.After(30s)"),
    dict(i="gRPC 崩溃 1 小时窗口超 5 次 Fatal", c="源码支撑", loc=R("internal/plugin/server.go", 244, "restartCount > 5"), n="Serve 内 restartCount 逻辑"),
    dict(i="Unhealthy 无法恢复", c="注释说明", loc=R("internal/plugin/server.go", 328, "FIXME"), n="FIXME 原话：no way to recover from the Unhealthy state"),
    dict(i="time-slicing 无显存隔离", c="源码支撑", loc=A("updateDeviceMapWithReplicas"), n="副本只改 ID/Replicas 字段，Paths/Memory 全继承；无任何限额机制"),
    dict(i="MPS 显存限额=TotalMemory/replicas", c="源码支撑", loc=A("pinnedMemLimits"), n="perDevicePinnedDeviceMemoryLimits 均分后 echo 给 control daemon"),
    dict(i="MPS 线程百分比=100/replicas", c="源码支撑", loc=A("activeThreadPercentage"), n="整除；replicas=3 时是 33% 不是 33.3%"),
    dict(i="MPS 启动前设 EXCLUSIVE_PROCESS", c="源码支撑", loc=A("setComputeMode"), n="nvidia-smi -i <uuid> -c EXCLUSIVE_PROCESS"),
    dict(i="MPS 与 MIG 互斥", c="源码支撑", loc=A("getMPSOptions"), n="MIG 设备直接报错；validateFlags 拒 mixed+MPS"),
    dict(i="failRequestsGreaterThanOne 默认不对称", c="源码支撑", loc=R("api/config/v1/config.go", 73, "FailRequestsGreaterThanOne"), n="NewConfig 只给 MPS 补 true；timeSlicing 保持 nil"),
    dict(i="7 个应用级 Xid 硬编码忽略", c="源码支撑", loc=A("ignoredXids硬编码"), n="13,31,32,43,45,68,69；注释：Application errors"),
    dict(i="健康事件掩码含单/双比特 ECC 但只处理 Xid", c="源码支撑", loc=R("internal/rm/health.go", 161, "EventTypeXidCriticalError"), n="注册三种事件，非 XidCriticalError 一律 Skip——ECC 事件实际被忽略"),
    dict(i="MIG 事件按 GI/CI 精确匹配", c="源码支撑", loc=R("internal/rm/health.go", 56, "matchesMigEvent"), n="ANY 通配或精确相等"),
    dict(i="整卡拓扑对齐用全局分区最优", c="注释说明", loc="vendor/github.com/NVIDIA/go-gpuallocator/gpuallocator/besteffort_policy.go:26", n="注释原话：maximizes the total score when dividing up all available GPUs"),
    dict(i="贪心堆 O(n log m)", c="注释说明", loc=R("internal/rm/allocate.go", 194, "O(n log m)"), n="注释原话给出复杂度"),
    dict(i="spread 把 required 副本算进 touched", c="源码支撑", loc=R("internal/rm/allocate.go", 124, "func (s *gpuAllocState) touched"), n="pickedFrom+requiredReplicas"),
    dict(i="volume-mounts HostPath 恒为 /dev/null", c="源码支撑", loc=R("internal/plugin/server.go", 50, "deviceListAsVolumeMountsHostPath"), n="信息编码在 ContainerPath"),
    dict(i="resources 自定义命名被强制忽略", c="源码支撑", loc=A("DisableResourceNamingInConfig"), n="清空 GPUs/MIGs 并 Warning"),
    dict(i="config-manager 用 symlink+SIGHUP 热切换", c="源码支撑", loc=R("cmd/config-manager/main.go", 416, "os.Symlink"), n="updateSymlink 后 signalProcess；默认信号 SIGHUP"),
    dict(i="空 label 兜底 named→single→empty", c="源码支撑", loc=R("cmd/config-manager/main.go", 397, '"/dev/null"'), n="updateConfigName 策略链；empty 时 symlink 指 /dev/null"),
    dict(i="GFD 默认走 NodeFeature CR", c="源码支撑", loc=flag_loc("gpu-feature-discovery", "use-node-feature-api"), n="use-node-feature-api 默认 true（脚本解析）"),
    dict(i="GFD 标签键=<资源名>.<suffix>", c="源码支撑", loc=R("internal/lm/resource.go", 155, "func (rl resourceLabeler) key"), n="key() 拼接"),
    dict(i="插件本体不需要 K8s API 权限", c="推断", loc=A("GetPlugins"), n="主链只连 kubelet.sock，未见 client-go 引用；GFD/config-manager 才需要 RBAC"),
    dict(i="MPS active thread percentage 是权重非硬配额", c="推断", loc=A("activeThreadPercentage"), n="CUDA MPS 文档语义；本仓库只负责设置该值，限额执行在 NVIDIA 闭源组件"),
    dict(i="MPS 每客户端独立不等份配额", c="未确认", loc="(未找到)", n="源码只有均分模型；未找到按副本差异化配额的实现"),
    dict(i="Allocate 响应中携带 Pod 名/命名空间", c="未确认", loc="(协议无此字段)", n="v1beta1 AllocateRequest 无 Pod 身份；如需对账须看 kubelet 侧"),
    dict(i="time-slicing 副本的算力公平性保证", c="未确认", loc="(无此机制)", n="无令牌桶/权重实现；公平性完全依赖驱动默认时间片行为"),
    dict(i="设备健康自动恢复机制", c="未确认", loc=R("internal/plugin/server.go", 328, "FIXME"), n="FIXME 明示无恢复路径；重启插件是唯一手段"),
]

# ============ 装配 ============
D = {
    "meta": meta, "modules": modules, "steps": steps,
    "criteria": criteria, "params": params,
    "structs": structs, "allFlags": allFlags, "envs": envs,
    "glossary": glossary, "checklist": checklist,
}
meta["symbolCount"] = len(ANCHORS)

if ERRORS:
    print("BUILD FAILED:")
    for e in ERRORS:
        print(" -", e)
    raise SystemExit(1)

out = HERE / "assets" / "data.js"
out.write_text("window.NVDP = " + json.dumps(D, ensure_ascii=False, separators=(",", ":")) + ";\n")
print(f"OK -> {out} ({out.stat().st_size} bytes)")
print(f"modules={len(modules)} steps={len(steps)} params={len(params)} flags={len(allFlags)} structs={len(structs)} glossary={len(glossary)} checklist={len(checklist)}")