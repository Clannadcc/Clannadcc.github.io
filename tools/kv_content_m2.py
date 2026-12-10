# -*- coding: utf-8 -*-
"""m4 / m5 / m6 / m7 / m8 / m9 六个模块的内容。由 kv_content 末尾 import 进来。

拆成独立文件是为了让 kv_content.py 保持「元信息 + 术语 + m1~m3」的可读长度，
而这个文件专门放后六个模块——它们共用一套「三层视角」（协议 / 引擎 / 资源）的叙述。
所有 loc 都写 `路径:符号`，由 build_data 解析成行号并校验。
"""

import json as _json
import os as _os

_HERE = _os.path.dirname(_os.path.abspath(__file__))
with open(_os.path.join(_HERE, "../source/course/kubevirt-internals/data/configurators.json"),
          encoding="utf-8") as _f:
    CONFIGURATORS = _json.load(_f)

MODULES = []

# ================================================================ m4 协议栈与准入
MODULES.append({
    "id": "m4",
    "nav": "协议栈与准入",
    "tag": "API & ADMISSION",
    "title": "CRD 只能 CRUD，其余 {RT} 条路由都归 virt-api",
    "lead": "很多讲 KubeVirt 的材料会跳过这一层，直接说「virt-api 是 webhook」。"
            "但实际读源码会发现，virt-api 同时扮演三个角色：mutating webhook、validating webhook、"
            "以及 {RT} 条 subresource 路由的后端。理解它，才能解释「为什么 kubectl 不能 console 进 VM」"
            "「为什么改 VMI 有时被拒有时被默默改掉」。",
    "analogy": "把 apiserver 想成政务大厅的总受理窗口。它只认标准表格（CRUD）。"
               "但你要办的是「进去看一眼机器」（console）、「把机器搬到另一栋楼」（migrate）、"
               "「塞一块盘进去」（addvolume）——这些不是标准表格。"
               "KubeVirt 的做法是在大厅里设一个「专项窗口」（subresource），"
               "总受理窗口把这类请求原样转过去，由 virt-api 真正办。"
               "同时 virt-api 还兼着「表格预审」：你交表时它先替你补全必填项（mutating），"
               "再检查有没有自相矛盾（validating）。",
    "def": "对外协议栈分三条独立的通道："
           "① 标准资源通道——VMI/VM/Migration 等都是 CRD，走 apiserver 的标准 REST，"
           "由 etcd 持久化，任何 k8s 客户端都能读写；"
           "② 准入通道——apiserver 在写 etcd 前后回调 virt-api 的 HTTP 端点，"
           "mutating 阶段改对象（补默认值、加 finalizer），validating 阶段只返回允许/拒绝；"
           "③ subresource 通道——apiserver 把 `/apis/subresources.kubevirt.io/v1/namespaces/x/virtualmachineinstances/y/console` "
           "这类请求反向代理到 virt-api 的 8443，virt-api 再用 SubjectAccessReview 做一次鉴权，"
           "然后通过 virt-handler 的 8186 端口把字节流转到 launcher 的 unix socket。",
    "purpose": [
        ("t", "为什么 KubeVirt 需要自己的 subresource 组（subresources.kubevirt.io）"),
        ("x", "K8s 原生支持给 CRD 定义 subresource，但只支持固定的几种（status、scale）。"
              "要加自定义动作（console / migrate / freeze），只能注册成 aggregator API 或独立的 "
              "APIService。KubeVirt 走的是 APIService 路线：把自己的 group 注册进 apiserver，"
              "apiserver 只做代理与鉴权，实现全在 virt-api。这样 kubectl 与 RBAC 都能无缝用。"),
        ("t", "为什么 mutating 和 validating 要分成两个 webhook"),
        ("x", "因为它们的输入不同、职责不同、失败影响也不同。mutating 拿到的对象还可能被改，"
              "它必须返回 patch；validating 拿到的是「即将入盘的最终版本」，只能判断行不行。"
              "分开的另一个理由是顺序：K8s 保证所有 mutating 先跑完，再跑 validating。"
              "如果把校验写进 mutator，用户会看到「对象被改了但没报错」，问题被藏起来。"),
        ("t", "为什么 subresource 还要再做一次鉴权"),
        ("x", "因为 apiserver 对 aggregator API 的默认鉴权只到「能不能访问这个 URL」这一层，"
              "不区分 console 与 vnc、不区分 verb。源码里 generateAccessReview 把请求方法、"
              "路径、子资源名拼成一个 SubjectAccessReview 发给 apiserver 复核，"
              "这样 RBAC 才能写成 `resources: [virtualmachineinstances/console], verbs: [get]`。"),
        ("t", "为什么 virt-api 要 2 副本反亲和"),
        ("x", "因为所有 VMI 的写操作都要过它的 webhook。单副本挂了，整个集群就再也创建不了 VM——"
              "这是「控制面单点」。反亲和保证两个副本不在同一台机器上，机器级故障也不会全灭。"
              "注意它是无状态的，所以不需要选主，多副本直接负载均衡。"),
    ],
    "files": [
        ("pkg/virt-api/api.go:composeSubresources",
         "{RT} 条 subresource 路由的唯一装配点。读这个函数就是读 KubeVirt 的完整对外动作清单。"
         "每条路由都写清 method、path、handler，以及要求的 RBAC verb。"),
        ("pkg/virt-api/api.go:defaultPort",
         "virt-api 默认监听 443。另有 console-server-port 默认 8186（连 virt-handler 用的端口）。"),
        ("pkg/virt-api/rest/authorizer.go:Authorize",
         "subresource 的鉴权实现。先放行 isNoAuthEndpoint 的公开端点，再要求已认证，"
         "最后构造 SubjectAccessReview 交给 apiserver 判定。"),
        ("pkg/virt-api/rest/streamer.go:Handle",
         "字节流转发的通用骨架：先拨后端（dialUnderlying），再升级客户端连接为 WebSocket，"
         "然后起两个 goroutine 双向拷贝，任一方向结束就 cancel 另一个。"
         "console / vnc / portforward / usbredir 全部复用它。"),
        ("pkg/virt-api/rest/console.go:ConsoleRequestHandler",
         "console 的具体实现。它只做三件事：构造 RawStreamer、传入校验函数、传入 URL 解析器。"
         "真正的活都在 Streamer 里。"),
        ("pkg/virt-api/rest/dialers.go:virtHandlerDialer",
         "决定「这个 VMI 的 handler 在哪」。按 vmi.Status.NodeName 找到节点，"
         "拼出 handler 的地址。注意 getVirtHandlerConnForVMI 会拒绝非 Running 且非 Scheduled 的 VMI。"),
        ("pkg/virt-api/webhooks/mutating-webhook/mutators/vmi-mutator.go:Mutate",
         "VMI 的 mutator。Create 时依次做：applyPresets → ApplyNewVMIMutations（补默认值）→ "
         "加 finalizer → 把 status.phase 置 Pending → 返回 patch。"),
        ("pkg/virt-api/webhooks/validating-webhook/admitters/vmi-create-admitter.go:Admit",
         "VMI 创建校验的入口。它不返回 patch，只返回 StatusCause 列表。"
         "2396 行的文件里，绝大部分是逐字段的约束检查。"),
        ("pkg/util/webhooks/validating-webhooks/validating-webhook.go:Serve",
         "所有 validating webhook 的公共 HTTP 骨架：解析 AdmissionReview、调 admitter.Admit、"
         "序列化回 AdmissionReview。admitter 只需实现 Admit 一个方法。"),
    ],
    "params": [
        ("console-server-port", "8186", "pkg/virt-api/api.go:console-server-port",
         "virt-api 连 virt-handler 时用的端口。不是给用户访问的端口——用户访问的是 443 上的 subresource。"),
        ("virt-api 监听端口", "443", "pkg/virt-api/api.go:defaultPort",
         "virt-api 本体监听 443，走 TLS。证书由 virt-operator 生成并轮转。"),
        ("vmi-preset 相关", "—", "pkg/virt-api/webhooks/mutating-webhook/mutators/preset.go:applyPresets",
         "VMI 创建时会先应用 VirtualMachineInstancePreset。这是老机制，"
         "已被 instancetype 取代但仍保留——看到 VMI 里多出你没写的字段，先查有没有 preset。"),
        ("--console-server-port 与 --port 别混",
         "443 / 8186", "pkg/virt-api/api.go:composeSubresources",
         "两个端口方向相反：443 是「别人访问 virt-api」，8186 是「virt-api 访问 handler」。"
         "网络策略只需要放开 443 给用户端，8186 是集群内部东西向。"),
    ],
    "flow": [
        "① 用户 kubectl apply。apiserver 先解析 CRD schema，再按 MutatingWebhookConfiguration 找到 virt-api。",
        "② mutating：POST 到 virt-api 的 /virtualmachineinstances-mutate。Mutate() 补默认值、加 finalizer、置 Pending，返回 JSONPatch。",
        "③ apiserver 应用 patch，再按 ValidatingWebhookConfiguration 回调 virt-api 的 /virtualmachineinstances-validate。",
        "④ validating：Admit() 逐字段校验。任一条不通过就返回 StatusCause 列表，apiserver 把整个请求拒成 422。",
        "⑤ 通过后写 etcd。此时 watch 才开始有事件——注意 webhook 发生在「落盘之前」，controller 发生在「落盘之后」。",
        "⑥ 用户要 console：kubectl 请求 /apis/subresources.kubevirt.io/v1/.../console。apiserver 查 APIService，转发到 virt-api。",
        "⑦ virt-api 的 authorizer 先做 SubjectAccessReview 复核。拒绝则返回 403，通过则进 handler。",
        "⑧ ConsoleRequestHandler 构造 RawStreamer：fetch VMI → validate（必须 Running）→ dial handler。",
        "⑨ dialer 按 vmi.Status.NodeName 找到节点上的 virt-handler（8186 端口，TLS 双向认证）。",
        "⑩ Streamer 把客户端连接升级成 WebSocket，起两个 goroutine 双向拷贝字节，任一方向 EOF 就整体 cancel。",
        "⑪ 后端链路：virt-api → virt-handler → 节点上的 launcher-sock（unix socket）→ virt-launcher → libvirt serial。",
    ],
    "why": [
        ("t", "为什么 webhook 拒绝时用户看到 422 而不是 500"),
        ("x", "因为校验失败是「用户输入不合法」，是客户端错误。源码里把这类响应显式构造成 "
              "StatusReasonInvalid + Code 422，并把每条违规放进 Details.Causes。"
              "这样 kubectl 能把「具体哪个字段错了」打印出来，而不是一句 internal error。"),
        ("t", "为什么 mutator 要加 finalizer"),
        ("x", "因为 VMI 被删除时需要 launcher 先优雅停 domain 并清理，不能直接消失。"
              "finalizer 让对象进入 Terminating 而保持在 etcd 里，等 handler 确认清理完成后才移除 finalizer。"
              "这就是「kubectl delete vmi 后对象还挂在那」的原因——通常是 handler 那边卡住了。"),
        ("t", "为什么 streamer 要双向拷贝而不是简单代理"),
        ("x", "因为 subresource 是长连接交互式协议：客户端按键、服务端回显，两边都可能是主动方。"
              "单向代理会在客户端停止输入时把连接判死。双向拷贝 + 任一方向结束就 cancel，"
              "才能正确处理「用户按 Ctrl-] 退出」与「VM 关机导致后端 EOF」两种情况。"),
        ("t", "为什么校验要放在 admission，而不是放到 controller 里"),
        ("x", "因为 admission 是唯一能「拒绝写入」的地方。放到 controller 里，非法对象已经进了 etcd，"
              "controller 只能报 condition 或事件，对象会一直存在并反复重试——用户看到的是「一直 Pending」，"
              "而不是「apply 报错」。错误越早暴露越好。"),
        ("t", "为什么 {RT} 条路由里有 freeze / unfreeze 这种「看起来很小」的动作"),
        ("x", "因为它们对应 guest 文件系统的一致性操作，做快照或备份前必须 freeze。"
              "这类动作没法用「改 spec 等 reconcile」表达——它是一次性的、要求立即生效的副作用。"
              "凡是这种语义都得走 subresource，这是 K8s 声明式模型表达不了的边界。"),
    ],
    "pitfalls": [
        ("以为 kubectl 能直接 console 是因为 CRD 支持",
         "不是。CRD 只提供 CRUD。console 是 APIService 注册的 aggregator API，"
         "apiserver 只做代理。所以 console 不通时，要查的是 virt-api 的 Service/Endpoints，而不是 CRD。",
         "pkg/virt-api/api.go:composeSubresources"),
        ("以为 webhook 挂了只是「不能创建新 VM」",
         "mutating webhook 的 failurePolicy 若为 Fail，则所有 VMI/VM 写操作（含更新、删除的 admission）都会被拒。"
         "更严重的是它可能阻塞 namespace 删除——因为删除也要过 admission。",
         "pkg/virt-api/webhooks/mutating-webhook/mutators/vmi-mutator.go:Mutate"),
        ("看到 403 就去查 RBAC 里的 virtualmachineinstances",
         "subresource 的 RBAC 资源名带斜杠：`virtualmachineinstances/console`。"
         "只给 `virtualmachineinstances` 权限是不够的，这是最常见的 403 原因。",
         "pkg/virt-api/rest/authorizer.go:generateAccessReview"),
        ("以为 console 连的是 VM 的 IP",
         "不是。console/vnc 走的是「到节点的 handler」再到「节点上的 unix socket」，"
         "完全不经过网络栈。所以 VM 网络不通时 console 仍然可用——这是它作为救援通道的价值。",
         "pkg/virt-api/rest/dialers.go:getVirtHandlerConnForVMI"),
        ("把 validating 的 warning 当成错误",
         "Admit 可以同时返回 allowed=true 和 warnings。例如用了已弃用字段时只警告不拒绝。"
         "kubectl 会把 warning 打到 stderr，但对象确实创建成功了。",
         "pkg/virt-api/webhooks/validating-webhook/admitters/vmi-create-admitter.go:warnDeprecatedAPIs"),
    ],
})

# ================================================================ m5 执行引擎
MODULES.append({
    "id": "m5",
    "nav": "执行引擎：libvirt",
    "tag": "ENGINE",
    "title": "{CFG} 个 Configurator 串成一次翻译",
    "lead": "从 VMI spec 到 QEMU 进程，中间隔着三层：KubeVirt 的 VMI 结构体、libvirt 的 domain 结构体、"
            "以及最终的 QEMU 命令行。这一节把「翻译」这件事拆开看——"
            "它不是一个大函数，而是一条 {CFG} 个 Configurator 依次改写 domain 的流水线。"
            "理解这条流水线的顺序，才知道「为什么我改了 A 字段，B 字段也跟着变了」。",
    "analogy": "想成装修一套毛坯房。VMI spec 是业主的需求清单（三室、要浴缸、要地暖）。"
               "domain 结构体是施工图。Configurator 是一队工人，每人只负责一道工序："
               "水电工先布管、泥瓦工再砌墙、木工最后装门。顺序不能乱——"
               "地暖（MemoryBacking）必须在铺地板（Disk）之前，否则要砸开重来。"
               "libvirt 是监理，它拿着施工图去指挥 QEMU（施工队）真正干活。"
               "KubeVirt 自己不碰 QEMU，就像业主不亲自砌砖。",
    "def": "执行引擎的核心是 `LibvirtDomainManager`：它持有一个 libvirt 连接，"
           "把 VMI 翻译成 `api.Domain` 结构（libvirt domain 的 Go 表示），"
           "再用 libvirt 的 API 创建/启动/修改 domain。"
           "翻译由 `Convert_v1_VirtualMachineInstance_To_api_Domain` 完成，"
           "它构造一个有 {CFG} 个元素的 `[]Configurator` 切片，交给 `DomainBuilder.Build` 顺序执行。"
           "每个 Configurator 实现同一个接口 `Configure(vmi, domain) error`，只改 domain 的一个方面。"
           "翻译完成后 `api.NewDefaulter(...).SetObjectDefaults_Domain` 再补 libvirt 侧的默认值，"
           "最后 `dom.CreateWithFlags` 让 libvirt 生成 QEMU 命令行并 fork 出进程。",
    "purpose": [
        ("t", "为什么用 Configurator 切片而不是一个大函数"),
        ("x", "因为需求维度太多且互相影响。CPU 拓扑、内存大页、IO 线程、PCI 拓扑、"
              "设备直通、加密虚拟化——每一项都要改 domain，且顺序有依赖。"
              "拆成切片后：单个维度可以独立测试（每个 Configurator 都有单测）、"
              "可以按条件增删（源码里 KVM 与 MSHV 就是在切片末尾 append 的）、"
              "顺序依赖变成显式的列表顺序而不是隐含的代码位置。"),
        ("t", "为什么 KubeVirt 不直接生成 QEMU 命令行"),
        ("x", "因为 QEMU 命令行有几百个参数、版本间不兼容、还有热插拔/迁移/快照等运行时操作。"
              "libvirt 提供的是「domain 这个抽象对象」以及围绕它的完整生命周期 API（define/start/migrate/snapshot）。"
              "直接用命令行，等于自己重写一遍 libvirt。代价是 KubeVirt 必须依赖节点上有 libvirt 与 virtqemud。"),
        ("t", "为什么翻译必须在节点侧（launcher）做，而不是控制面"),
        ("x", "因为 domain 的内容依赖节点实际情况：可用机型（q35 是否支持某特性）、"
              "OVMF 固件路径、可用 CPU 型号与 flag、大页数量、PCI 拓扑。"
              "这些在控制面完全不知道。源码里 ConverterContext 的字段绝大部分是「节点侧探测结果」，"
              "由 generateConverterContext 在 launcher 内填充。"),
        ("t", "为什么要有 lookupOrCreateVirDomain 而不是直接 define"),
        ("x", "因为 SyncVMI 会被反复调用（每次 handler 同步都调）。"
              "如果每次都 define，libvirt 会不断重写 XML 并可能重启 domain。"
              "源码先按名字查已存在的 domain，存在就比较并只做必要的 update，"
              "不存在才 create。这是「幂等」的落实——同一个 VMI 同步一百次，结果必须一样。"),
    ],
    "files": [
        ("pkg/virt-launcher/virtwrap/manager.go:SyncVMI",
         "domain 层的总入口。持 domainModifyLock（防并发改同一个 domain）→ 生成 ConverterContext → "
         "转换 → 补默认值 → lookupOrCreateVirDomain → 按 domain 状态决定是否 startDomain。"),
        ("pkg/virt-launcher/virtwrap/converter/converter.go:Convert_v1_VirtualMachineInstance_To_api_Domain",
         "翻译函数本体，只有 258 行——因为真正的活都在 {CFG} 个 Configurator 里。"
         "它负责算 IO 线程数、确定 virtio 模型、判定 SEV/TDX/PV，然后组装切片。"),
        ("pkg/virt-launcher/virtwrap/converter/types/builder.go:DomainBuilder",
         "只有 20 行的执行器：for 循环调每个 Configurator 的 Configure，遇到 error 立即返回。"
         "这个 20 行是整条流水线的骨架。"),
        ("pkg/virt-launcher/virtwrap/converter/types/converter-context.go:ConverterContext",
         "翻译的「环境变量」。31 个字段，全是节点侧探测结果或集群配置快照："
         "CPUSet、Topology、IsBlockPVC、SRIOVDevices、EFIConfiguration、HypervisorName 等。"),
        ("pkg/virt-launcher/virtwrap/manager.go:startDomain",
         "真正拉起 QEMU 的地方。顺序：generateCloudInitISO（生成 cloud-init 光盘）→ "
         "ApplyPreBootHooks（跑用户 hook）→ getDomainCreateFlags → dom.CreateWithFlags。"),
        ("pkg/virt-launcher/virtwrap/manager.go:lookupOrCreateVirDomain",
         "幂等的核心。先 LookupDomainByName，找到就 update，找不到才 define。"),
        ("pkg/virt-launcher/virtwrap/cli/libvirt.go:Connection",
         "libvirt 连接的接口抽象。KubeVirt 把所有用到的 libvirt 方法收在这个接口里，"
         "于是整个 virtwrap 层可以被 mock 单测——这是它能做到高覆盖率的原因。"),
        ("pkg/virt-launcher/virtwrap/converter/storage/configurator.go:NewDiskConfigurator",
         "磁盘翻译。把每个卷的目标路径、bus 类型、cache 模式、IO 模式写进 domain 的 disk 列表。"
         "这是「为什么我的盘变成 vda 而不是 sda」的答案所在。"),
        ("pkg/virt-launcher/virtwrap/converter/compute/memory_backing.go:MemoryBackingConfigurator",
         "内存后端翻译。只有大页、virtiofs 共享、或禁用 KSM 时才做任何事，"
         "否则直接 return——这就是「默认 domain XML 里没有 memoryBacking」的原因。"),
    ],
    "params": [
        ("qemu-timeout 与 startTimeout", "180s", "cmd/virt-launcher/virt-launcher.go:qemu-timeout",
         "launcher 等 QEMU 就绪的上限。注意 controller 传下来的 --qemu-timeout 会覆盖它，"
         "而 controller 的值是 240 加 0~119 秒抖动。"),
        ("ovmf-path", "/usr/share/edk2/ovmf", "pkg/virt-config/virt-config.go:DefaultARCHOVMFPath",
         "x86 的 OVMF 固件目录。EFI 启动必须。ARM 是 /usr/share/AAVMF，s390x 没有。"),
        ("default-machine-type", "q35", "pkg/virt-config/virt-config.go:DefaultAMD64MachineType",
         "x86 默认 q35（支持 PCIe）。老机器可能要用 pc-i440fx，但 q35 才能上 PCIe 设备与热插拔。"),
        ("allow-emulation", "false", "pkg/virt-config/virt-config.go:DefaultAllowEmulation",
         "是否允许在没有 KVM 时用纯软件模拟（TCG）。开着能救命但慢几十倍，"
         "生产环境应保持 false——否则你可能在无 KVM 的机器上起了一堆「能跑但极慢」的 VM。"),
        ("hypervisor", "kvm", 'cmd/virt-launcher/virt-launcher.go::#"hypervisor", v1.KvmHypervisorName',
         "翻译时选哪套加速器 Configurator。默认 kvm；HyperVDirect 会 append mshv 的 Configurator。"
         "注意这是「运行时选择」不是编译期分支。"),
        ("logSerialConsole", "跟随集群配置",
         "pkg/virt-launcher/virtwrap/manager.go:isSerialConsoleLogEnabled",
         "是否把 guest 串口输出落到 launcher 的 stdout。逻辑是「VMI 显式设置优先，"
         "否则看集群的 serialConsoleLogDisabled」。排查 guest 启动卡住时必开——"
         "否则你只能看到 domain 起来了，看不到 guest 内部到哪一步。"),
    ],
    "flow": [
        "① SyncVMI 进入，先 l.domainModifyLock.Lock()——同一 VMI 的并发同步被串行化。",
        "② generateConverterContext：探测节点能力（可用机型、CPU 型号、大页、PCI 拓扑、块设备 vs 文件），填进 ConverterContext。",
        "③ prepareVMStateLayout：把 EFI NVRAM、TPM 状态等从后端存储 PVC 映射到本次运行的路径。",
        "④ Convert_v1_VirtualMachineInstance_To_api_Domain：算出 ioThreadCount / scsiControllerThreads，确定 virtioModel，判定 SEV/TDX/PV。",
        "⑤ 构造 {CFG} 个 Configurator：metadata → network → TPM → VSOCK → launchSecurity → channels → "
        "clock → RNG → input → balloon → graphics → sound → hostDevice → watchdog → console → panic → "
        "hypervisorFeatures → sysinfo → OS → virtiofs → disk → usbRedirect → controllers → qemuCmd → "
        "CPU → ioThreads → memory → memoryBacking → rebootPolicy → IOMMUFD，"
        "末尾按 HypervisorName append KVM 或 MSHV。",
        "⑥ DomainBuilder.Build 顺序执行。顺序有意义：memoryBacking 在 disk 之前（共享内存要先声明），controllers 在 disk 之后（控制器要引用已存在的盘）。",
        "⑦ api.NewDefaulter(...).SetObjectDefaults_Domain：补 libvirt/libvirtxml 层的默认值（如默认设备地址）。",
        "⑧ lookupOrCreateVirDomain：按 domain 名字查。存在则比对并 update，不存在则 DefineXML。",
        "⑨ GetState 查当前状态。若 IsDown 且 VMI 未 Running 且不在终结中 → startDomain。",
        "⑩ startDomain：generateCloudInitISO → ApplyPreBootHooks → getDomainCreateFlags → dom.CreateWithFlags。",
        "⑪ libvirt 收到 Create，生成 QEMU 命令行，fork 出 qemu 进程，建立 QMP 通道。launcher 打印「Domain started.」。",
        "⑫ 之后 launcher 通过 libvirt 的事件回调（lifecycle / job / deviceAdded）持续感知 domain 状态，回写给 handler。",
    ],
    "why": [
        ("t", "为什么 domain 修改要加锁"),
        ("x", "因为同一个 VMI 可能同时被多个 goroutine 处理：常规同步、设备热插拔、"
              "迁移、console 连接都可能触发对 domain 的操作。libvirt 的 domain 对象不是并发安全的，"
              "并发 define/update 会产生损坏的 XML。源码用一把 per-domain 的 mutex 把这类操作串行化。"),
        ("t", "为什么 Configurator 的顺序不能随便改"),
        ("x", "因为后面的 Configurator 依赖前面建立的上下文。典型例子："
              "DiskConfigurator 会往 domain 的 Devices.Disks 里追加条目，"
              "而 ControllersDomainConfigurator 要根据 disk 的 bus 类型决定要不要加 SCSI 控制器——"
              "所以 controllers 必须在 disk 之后。同理 memoryBacking 要先于 memory，"
              "否则大页设置会被覆盖。"),
        ("t", "为什么 libvirt 连接要包一层自己的 Connection 接口"),
        ("x", "两个原因：一是可测试——把 libvirt 的 300 多个方法收窄到实际用到的几十个，"
              "就能写 mock 做单测，不需要真跑 libvirt；二是可替换——源码里有 HyperV 直通（mshv）路径，"
              "以及 mock 实现，同一套上层代码要能跑在不同后端上。"),
        ("t", "为什么 guest 内存和大页要分两步设置"),
        ("x", "因为 libvirtXML 里 memory 有两个层次：`<memory>` 是「给 guest 看到的总量」，"
              "`<memoryBacking><hugepages/>` 是「这些内存从哪来」。"
              "如果只设 memory 不设 memoryBacking，QEMU 用普通 4K 页；"
              "要 2M/1G 大页必须两处都设，且宿主要预先分配好大页，否则 QEMU 起不来。"),
        ("t", "为什么 startDomain 里要先生成 cloud-init ISO"),
        ("x", "因为 cloud-init 的内容是以「一张只读光盘」的形式挂给 guest 的，"
              "而这张光盘必须在 domain 定义时就存在——否则 QEMU 找不到文件会拒绝启动。"
              "所以顺序是「先造盘，再启动」，而不是「启动后注入」。这也解释了为什么改 cloud-init "
              "内容往往需要重启 VM：盘是启动时挂的，运行时改不了。"),
    ],
    "pitfalls": [
        ("以为改了 VMI spec 会影响已运行的 domain",
         "大部分字段改了不会立即生效。SyncVMI 会重新翻译，但只有被标记为「可热更新」的字段"
         "（如 CPU/内存的部分场景、热插拔盘）会走 update 路径，其余要么被忽略，要么要求重启。"
         "这是 VM 与 Deployment 最大的差别：Pod 改了会重建，VM 不会。",
         "pkg/virt-launcher/virtwrap/manager.go:SyncVMI"),
        ("在 launcher 日志里搜 QEMU 命令行搜不到",
         "QEMU 命令行是 libvirt 生成的，不在 launcher 的日志里。"
         "要看得去 domain XML（virsh dumpxml）或 libvirt 的日志。"
         "launcher 只打印「Domain started.」。",
         "pkg/virt-launcher/virtwrap/manager.go:startDomain"),
        ("把 Configurator 的个数当成固定的「功能数」",
         "它是 converter.go 里 configurators 切片的元素个数（{LIST} 个列表项 + 末尾按 HypervisorName "
         "追加的 1 个 = {CFG}）。这个数字会随版本变化，不要当成 API 契约引用。"
         "写在这里是为了让你知道「翻译是分治的」，不是让你记数字。",
         "pkg/virt-launcher/virtwrap/converter/converter.go:Convert_v1_VirtualMachineInstance_To_api_Domain"),
        ("把 allow-emulation 当成「兼容性开关」随手打开",
         "打开后没有 KVM 也能起 VM，但性能降一到两个数量级，且很多特性（嵌套虚拟化、"
         "某些 CPU flag）不可用。更糟的是它会掩盖「节点没配好 KVM」这个真问题。",
         "pkg/virt-config/virt-config.go:DefaultAllowEmulation"),
        ("看到 domain 状态是 paused 就以为 VM 挂了",
         "迁移过程中源端会 paused；某些 IO 错误也会 paused 而不是 shutdown。"
         "两者处理方式完全不同：前者等它恢复，后者要查磁盘。看 VMI 的 conditions 而不是只看 phase。",
         "pkg/virt-launcher/virtwrap/manager.go:SyncVMI"),
    ],
})

# ================================================================ m6 高性能路径
MODULES.append({
    "id": "m6",
    "nav": "高性能路径",
    "tag": "PERFORMANCE",
    "title": "性能不是「调参调出来的」，是几种机制的组合",
    "lead": "这一节只讲源码里能指到具体代码的加速机制，不讲「性能优化建议」。"
            "KubeVirt 的高性能路径可以归成四类：绕过用户态（vhost）、减少上下文切换（CPU 绑核 + 独占线程）、"
            "减少缺页与 TLB miss（大页 + memory backing）、绕过软件栈（SR-IOV / vhost-user）。"
            "每一类都能在源码里找到对应的 Configurator 与开关。",
    "analogy": "想成快递分拣。默认 virtio 是「快递员把包裹送到中转站，中转站再送上门」——"
               "多一次交接（用户态与内核态之间的拷贝）。"
               "vhost 是「让中转站直接对接你家楼下的柜子」（内核态直接处理），少一次交接。"
               "CPU 绑核是「给这条线路配专职分拣员」，不跟别人抢。"
               "大页是「把货架格子做大」，一次搬更多、找得更快。"
               "SR-IOV 则是「干脆修一条专用管道直通你家」，连中转站都不用了。",
    "def": "KubeVirt 的性能机制全部落在两个地方："
           "① 翻译层——Configurator 根据 VMI 的请求把 domain 配成高性能形态"
           "（`<driver name='vhost' queues='N'/>`、`<iothreads>`、`<hugepages/>`、`<cpu mode='host-passthrough'>`）；"
           "② 资源层——virt-controller 渲染 Pod 时申请独占 CPU、大页内存、设备资源"
           "（`requests.cpu` 整数、`hugepages-2Mi`、`devices.kubevirt.io/...`），"
           "让 kubelet 的 CPU Manager 与 Device Plugin 真正把资源锁给这个 Pod。"
           "两层必须配合：只在 domain 里写 vhost 而不申请独占 CPU，效果会被邻居噪声吃掉。",
    "purpose": [
        ("t", "vhost 到底省了什么"),
        ("x", "virtio 的数据路径本来是：guest 写 virtqueue → VM Exit 到 QEMU（用户态）→ QEMU 读队列 → "
              "调 write() 进内核 → 内核发给对端。vhost 把「读队列 + 转发」这段挪进内核（vhost-net 模块），"
              "QEMU 只在建立时参与。省掉的是「每次 IO 都要 VM Exit 到用户态再进内核」这一次往返。"
              "源码里就是 interface driver 写成 vhost 并设 queues 数。"),
        ("t", "为什么多队列要按 vCPU 数算"),
        ("x", "因为 virtio-net 的队列是「一个队列一个处理线程」，队列数少于 vCPU 数时，"
              "多个 vCPU 会抢同一个队列的锁。源码 NetworkQueuesCapacity 直接把队列数设成 "
              "CalculateRequestedVCPUs 的结果，并 cap 到 256（tap 设备的上限）。"
              "这就是「为什么 8 核 VM 默认 8 个队列」。"),
        ("t", "为什么大页能提升性能"),
        ("x", "两层原因：一是 TLB 覆盖范围变大（2MiB 页 vs 4KiB 页，同一 TLB 项覆盖 512 倍内存），"
              "TLB miss 大幅减少；二是大页内存是启动时预分配的，不会被换出、不会缺页，"
              "消除了运行时的 page fault 抖动。KubeVirt 的做法是「Pod 申请 hugepages-2Mi，"
              "同时在 domain 里声明 memoryBacking hugepages」——两处都做才算数。"),
        ("t", "为什么 CPU 绑核要靠 Pod 的 Guaranteed QoS"),
        ("x", "因为 CPU Manager 的 static 策略只对 Guaranteed Pod 生效（requests == limits 且为整数）。"
              "KubeVirt 在 VMI 声明 dedicatedCPUPlacement 时，会把 Pod 渲染成 requests.cpu = limits.cpu = N（整数），"
              "于是 kubelet 分配独占 cpuset，virt-handler 再把这个 cpuset 通过 ConverterContext.CPUSet "
              "传给 launcher，最终由 vcpu.AdjustDomainForTopologyAndCPUSet 写进 domain 的 cputune。 "
              "链路有四段，缺一段就退化成共享 CPU。"),
    ],
    "files": [
        ("pkg/virt-launcher/virtwrap/converter/network/virtio-queues.go:NetworkQueuesCapacity",
         "队列数计算。只看两件事：NetworkInterfaceMultiQueue 是否为 true，以及 vCPU 数。"
         "上限是 MultiQueueMaxQueues = 256（tap 设备的硬限制）。"),
        ("pkg/virt-launcher/virtwrap/converter/network/configurator.go:newVirtioDriver",
         "决定 interface 的 driver。队列数 > 0 或需要 IOMMU 时写 `name: vhost`。"
         "注意：不满足条件时 driver 是 nil，也就是走 QEMU 用户态 virtio——性能差一截。"),
        ("pkg/virt-launcher/virtwrap/converter/compute/memory_backing.go:MemoryBackingConfigurator",
         "内存后端。只有三种情况做任何事：有大页、需要共享（virtiofs/passt）、或要禁用 KSM。"
         "三者都不满足就直接 return，domain 里不会出现 memoryBacking 节点。"),
        ("pkg/virt-launcher/virtwrap/converter/iothreads/iothreads.go:AutoThreadPoolMax",
         "IO 线程池上限 8。AutoPoolSize 取 min(autoThreads, vcpus, 8) ——"
         "三个约束取最小，说明「线程不是越多越好」。"),
        ("pkg/virt-launcher/virtwrap/converter/iothreads/iothreads.go:GetIOThreadsCountType",
         "算 IO 线程数的总入口。区分 dedicated（每个盘一个）与 auto（共享池）两种策略。"),
        ("pkg/virt-launcher/virtwrap/converter/vcpu/vcpu.go:AdjustDomainForTopologyAndCPUSet",
         "把 CPUSet 落到 domain 的 cputune/vcpupin。只有 IsCPUDedicated 时才调用——"
         "非独占场景不做任何绑核。"),
        ("pkg/virt-controller/services/renderresources.go:WithHugePages",
         "Pod 侧的大页资源申请。这里算的是「要多少 2Mi 页」，并处理 memory overhead 的取整。"),
        ("staging/src/kubevirt.io/api/core/v1/schema.go:InterfaceBindingMethod",
         "网络绑定方式的联合体。bridge / masquerade / SRIOV / passtBinding 四选一。"
         "SRIOV 是硬件直通路径，masquerade 是 NAT（走内核转发，吞吐比 bridge 高但要求单网卡）。"),
    ],
    "params": [
        ("NetworkInterfaceMultiQueue", "false（不设）",
         "pkg/virt-launcher/virtwrap/converter/network/virtio-queues.go:NetworkQueuesCapacity",
         "显式开启多队列。不开时队列数为 0，driver 也不写 vhost。"
         "这是「为什么小 VM 网络吞吐上不去」的第一号原因。"),
        ("MultiQueueMaxQueues", "256",
         "pkg/virt-launcher/virtwrap/converter/network/virtio-queues.go:MultiQueueMaxQueues",
         "队列数硬上限，来自 tap 设备的限制。超过会被 cap 并打日志。"),
        ("AutoThreadPoolMax", "8",
         "pkg/virt-launcher/virtwrap/converter/iothreads/iothreads.go:AutoThreadPoolMax",
         "IO 线程池上限。设为 8 是因为线程过多会加剧调度抖动，收益递减。"),
        ("dedicatedCPUPlacement", "false（不设）",
         "staging/src/kubevirt.io/api/core/v1/schema.go:DiskTarget",
         "VMI 的 CPU 独占开关。开了才会触发 Guaranteed QoS + cpuset 绑核那条四段链路。"),
        ("hugepages", "不设",
         "pkg/virt-launcher/virtwrap/converter/compute/memory_backing.go:MemoryBackingConfigurator",
         "VMI 里写 domain.memory.hugepages 才启用大页。必须同时保证节点上有预分配的大页，"
         "否则 Pod 会一直 Pending（找不到 hugepages 资源）。"),
        ("IOThreadsPolicy", "不设",
         "pkg/virt-launcher/virtwrap/converter/iothreads/iothreads.go:GetIOThreadsCountType",
         "不设则完全不用 IO 线程，所有磁盘 IO 走主线程。高 IO 场景必须设，"
         "否则一个慢盘会拖住整个 QEMU 主循环（包括网络）。"),
    ],
    "flow": [
        "① VMI 声明高性能需求：dedicatedCPUPlacement、hugepages、NetworkInterfaceMultiQueue、IOThreadsPolicy。",
        "② virt-controller 渲染 Pod 时，resourceRenderer 按这些需求申请：整数 CPU（requests=limits）、hugepages-2Mi、设备资源。",
        "③ 因为 requests==limits 且 CPU 为整数，Pod 得到 Guaranteed QoS。kubelet 的 CPU Manager（static 策略）分配独占 cpuset。",
        "④ virt-handler 通过 Topology（来自 Pod 的 cpuset 与 NUMA 信息）填进 gRPC 请求，传给 launcher。",
        "⑤ launcher 的 generateConverterContext 把这些填进 ConverterContext 的 CPUSet / Topology / FreePageReporting 等字段。",
        "⑥ {CFG} 个 Configurator 里有几个专门处理性能："
        "NewIOThreadsDomainConfigurator、NewMemoryBackingConfigurator、NewCPUDomainConfigurator、network.NewDomainConfigurator。",
        "⑦ network configurator 调 newVirtioDriver：队列数 > 0 就写 `driver name=vhost queues=N`。",
        "⑧ memory backing configurator 按需写 `<memoryBacking><hugePages/>` 与 `<access mode=shared/>`。",
        "⑨ CPU configurator 写 `<cpu mode=host-passthrough>`（配合 dedicated 时还要 topology）。",
        "⑩ 转换后若 IsCPUDedicated，再调 AdjustDomainForTopologyAndCPUSet 把 cpuset 写成 vcpupin / emulatorpin。",
        "⑪ QEMU 起来时，内核看到 vhost 配置就加载 vhost-net 并建立内核态后端，之后数据面不再经过 QEMU。",
    ],
    "why": [
        ("t", "为什么「只在 domain 里写 vhost」不够"),
        ("x", "因为 vhost-net 需要在 tap 设备上工作，而 tap 的队列数与 CPU 亲和性由内核与 cgroup 决定。"
              "如果 Pod 没拿到独占 CPU，vhost 的处理线程会和别的进程抢核，"
              "吞吐抖动比不开 vhost 还大。所以要「资源申请 + domain 配置」两层同时做。"),
        ("t", "为什么 IO 线程池上限是 8"),
        ("x", "源码里 AutoPoolSize 取 min(autoThreads, vcpus, 8)。"
              "三个约束里 8 是经验值：QEMU 的 IO 线程会争抢块设备的锁，"
              "线程数超过一定量后，锁竞争带来的开销超过并行收益。"
              "真正需要更多并行时应该用 dedicatedIOThread（每盘独立线程），而不是加大池。"),
        ("t", "为什么 SR-IOV 不需要 vhost"),
        ("x", "因为 SR-IOV 的 VF 是硬件直通给 guest 的，数据面完全不经过宿主机的软件栈——"
              "没有 virtio 队列、没有 tap、没有 vhost。所以它的 driver 配置是 vfio 而不是 vhost。"
              "代价是失去了迁移能力（VF 绑在物理位置）与网络策略（流量绕过宿主机防火墙）。"),
        ("t", "为什么 memory overhead 在大页场景要特殊处理"),
        ("x", "因为大页必须整页分配。如果 overhead 算出来是 1.3 GiB，而大页是 2 MiB 一页，"
              "就必须向上取整到 2 MiB 的整数倍，否则 Pod 申请的资源量无法映射成大页。"
              "renderresources.go 的 WithHugePages 就在做这件事——这是一个「看起来只是除法」但极易算错的地方。"),
    ],
    "pitfalls": [
        ("以为开了 dedicatedCPUPlacement 就一定绑核成功",
         "四段链路缺一不可：Pod 必须是 Guaranteed（requests==limits）、CPU 必须是整数、"
         "kubelet 的 cpuManagerPolicy 必须是 static、节点上得有足够的独占核。"
         "任何一条不满足就静默退化成共享——没有报错，只有性能不对。",
         "pkg/virt-launcher/virtwrap/converter/vcpu/vcpu.go:AdjustDomainForTopologyAndCPUSet"),
        ("把 NetworkInterfaceMultiQueue 当成「设了就快」",
         "队列数按 vCPU 算。如果 VM 只有 1 个 vCPU，开多队列也只有 1 个队列，没有收益。"
         "真正的收益要求「多 vCPU + 多队列 + 独占 CPU」三者同时成立。",
         "pkg/virt-launcher/virtwrap/converter/network/virtio-queues.go:NetworkQueuesCapacity"),
        ("看到 domain XML 里没有 memoryBacking 就以为大页没生效",
         "先确认 VMI 里是否真的写了 domain.memory.hugepages。"
         "MemoryBackingConfigurator 在三个条件都不满足时直接 return，不写任何东西。",
         "pkg/virt-launcher/virtwrap/converter/compute/memory_backing.go:MemoryBackingConfigurator"),
        ("以为 vhost 一定比 virtio 快",
         "在小包、低负载、或 vCPU 极少时，vhost 的内核线程开销可能超过收益。"
         "KubeVirt 默认不开多队列/vhost，就是因为通用场景下它不一定更好。",
         "pkg/virt-launcher/virtwrap/converter/network/configurator.go:newVirtioDriver"),
        ("以为 SR-IOV 的 VM 也能迁移",
         "不能。VF 是物理位置绑定的，迁移后目标节点没有同一个 VF。"
         "所以 KubeVirt 会把这类 VMI 的 LiveMigratable condition 置为 False，"
         "reason 是 InterfaceNotLiveMigratable。",
         "staging/src/kubevirt.io/api/core/v1/types.go:#VirtualMachineInstanceReasonInterfaceNotMigratable"),
    ],
})