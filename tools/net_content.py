# -*- coding: utf-8 -*-
"""三层云原生网络讲义的人工撰写内容层（OVS / OVN / Kube-OVN）。

分工与 KubeVirt 那套完全一致：
  本文件       = 讲什么、怎么讲（人工撰写，含判断与类比）
  scan_net.py  = 结构性事实（路径、行号、默认值、数量，脚本生成）
  build_net.py = 装配 + 逐条校验引用，对不上就构建失败

所有 loc 都写 `repo:path:symbol`（或 `repo:path::#子串`、`repo:path:行号`），
由 net_refs 在构建时解析成行号。不写死行号，因为行号会随 commit 漂移。

九个模块一条主线：
    每一节都按「数据面 OVS → 控制面 OVN → 编排面 Kube-OVN」三层递进讲。
    这不是凑数：同一件事在三层的做法完全不同，放在一起看才看得出「为什么分层」。
"""

# ---------------------------------------------------------------- 元信息
META = {
    "title": "读懂云原生网络的三层：OVS → OVN → Kube-OVN",
    "kicker": "networking · 源码导读",
}

# ---------------------------------------------------------------- 侧栏分区
SECTIONS = [
    ("p0", "00", "全景与读法", "开始"),
    ("m1", "01", "架构与进程模型", "分层"),
    ("m2", "02", "主流程：一个 Pod 接到网里", None),
    ("m3", "03", "持久化与配置存储", None),
    ("m4", "04", "对外协议栈", "深入"),
    ("m5", "05", "底层执行引擎", None),
    ("m6", "06", "高性能路径", None),
    ("m7", "07", "资源控制", None),
    ("m8", "08", "CLI 与运维", None),
    ("m9", "09", "构建与测试调试", None),
    ("p10", "10", "数据结构浏览器", "工具"),
    ("p11", "11", "参数手册", None),
    ("p12", "12", "术语表", None),
    ("p13", "13", "自检清单", None),
]

# ---------------------------------------------------------------- 术语表
GLOSSARY = [
    ("datapath", "数据面", "真正执行转发的那部分。OVS 里有两种：内核模块（system 类型，不在本仓库）与用户态 dpif-netdev（netdev 类型）。"),
    ("vswitchd", "ovs-vswitchd", "OVS 的用户态守护进程。读 OVSDB、算 OpenFlow 语义、管 upcall、把流表下发给 datapath。"),
    ("ovsdb-server", "OVSDB 服务端", "存配置的数据库进程。所有 ovs-vsctl / ovn-nbctl 的写都是写给它的。"),
    ("OVSDB", "Open vSwitch Database", "带 schema 的 JSON 数据库。支持 monitor（订阅变更）与事务。"),
    ("OpenFlow", "OpenFlow 协议", "控制器与交换机之间的流表协议。OVN 不用它做南北向，但 OVN 最终把逻辑流表翻成 OpenFlow 下发给 OVS。"),
    ("dpif", "DataPath Interface", "OVS 对数据面的抽象接口。同一套 API 有两个实现：dpif-netlink（内核）与 dpif-netdev（用户态）。"),
    ("upcall", "上送", "数据面遇到不认识的包时，把包送到用户态问「怎么处理」。这是慢路径的入口。"),
    ("revalidator", "重验证线程", "定期检查 datapath 里的流表是否还和 OpenFlow 规则一致。不一致就删掉。"),
    ("EMC", "Exact Match Cache", "用户态数据面的第一级缓存：按整包哈希精确匹配。命中就跳过流表分类。"),
    ("dpcls", "Datapath Classifier", "用户态数据面的第二级查找：按字段做元组分类（Tuple Space Search）。"),
    ("PMD", "Poll Mode Driver", "DPDK 的轮询线程。不睡眠、一直 poll 网卡队列，用满 CPU 换低延迟。"),
    ("DPDK", "Data Plane Development Kit", "一套用户态网卡驱动。绕过内核协议栈，靠轮询与巨页内存。"),
    ("vhost-user", "vhost-user", "DPDK 给虚拟机用的虚拟网卡后端。QEMU 通过共享内存队列与 PMD 收发。"),
    ("OVN", "Open Virtual Network", "OVS 之上的控制面。管理逻辑交换机、逻辑路由器、ACL、NAT 等逻辑对象。"),
    ("逻辑交换机", "Logical_Switch", "OVN NB 表里的一张表。它不等于一台交换机，而是一份「哪些端口在一起」的意图。"),
    ("逻辑端口", "Logical_Switch_Port", "逻辑交换机上的端口，对应一个 Pod 的网卡或一个路由器口。"),
    ("逻辑路由器", "Logical_Router", "OVN 的逻辑路由器。VPC 隔离靠它，不是靠 namespace。"),
    ("northd", "ovn-northd", "OVN 的控制面编译器：把 NB 的逻辑对象编译成 SB 的 Logical_Flow。"),
    ("ovn-controller", "ovn-controller", "每节点一个。把 SB 的逻辑流表翻成 OVS 的 OpenFlow，并建隧道。"),
    ("NB", "Northbound", "北向数据库。存用户意图（逻辑交换机、ACL、NAT）。用户只写这里。"),
    ("SB", "Southbound", "南向数据库。存编译结果（Logical_Flow、Port_Binding、Chassis）。消费者只读这里。"),
    ("Logical_Flow", "逻辑流表", "SB 里的一行。match + actions + priority，还带 pipeline/stage，是 OVN 自己的流表格式。"),
    ("lflow", "Logical Flow（缩写）", "同上。northd 在内存里维护一份 lflow_table，最后同步到 SB。"),
    ("inc-proc", "增量处理引擎", "OVN 的引擎：节点有输入、有 handler、有状态（STALE/UPDATED/UNCHANGED），只重算变化的部分。"),
    ("Chassis", "机箱 / 节点", "OVN 对一台主机的称呼。Chassis 在 SB 里，包含 Encaps（隧道地址）等。"),
    ("Encap", "隧道端点", "一条 Geneve 隧道。Cross-host 时 ovn-controller 在两边各建一个 tunnel port。"),
    ("Port_Binding", "端口绑定", "SB 表：一个逻辑端口被绑定到了哪个 Chassis。调度结果。"),
    ("CNI", "Container Network Interface", "K8s 的容器网络插件标准。kube-ovn 提供 cmd/cni 这个二进制实现它。"),
    ("Subnet", "Kube-OVN 子网", "Kube-OVN 自己的 CRD。一个 Subnet 对应一个 OVN 逻辑交换机 + 一段 IP 地址池。"),
    ("IPPool", "Kube-OVN 地址池", "Kube-OVN CRD。给 Subnet 划地址区间，可做静态分配。"),
    ("VPC", "Kube-OVN 虚拟网络", "Kube-OVN CRD。一个 VPC 对应一个 OVN 逻辑路由器。VPC 之间默认隔离。"),
    ("ProviderNetwork", "提供者网络", "Kube-OVN 概念：直通物理网卡的 underlay 网络，可走 VLAN。"),
    ("Vlan", "Kube-OVN VLAN", "Kube-OVN CRD，描述一个 VLAN 配置，配合 ProviderNetwork 用。"),
    ("CNIPlan", "CNI 执行计划", "Kube-OVN v1.18 的改动：CNI 插件只负责执行，规划由 daemon 算好返回一个 plan。"),
    ("annotate", "注解", "Kube-OVN 用 Pod 的 annotation 下发网络配置（ip、mac、subnet、gateway、qos 等）。"),
    ("QoS", "Quality of Service", "服务质量。OVS 的 QoS 表挂在 Port 上，管 egress 限速；policing 管 ingress。"),
    ("Meter", "OVN Meter", "OVN NB 里的表，把一堆 ACL 归到一个 meter 上做限速（如 log 限速）。"),
    ("RA", "Router Advertisement", "IPv6 路由通告。OVN 用 RA 给 Pod 下发默认路由与前缀。"),
    ("NAT", "网络地址转换", "OVN NB 的 NAT 表：snat/dnat/snat_and_dnat。Kube-OVN 的 snat/eip/fip 最终落到这里。"),
]

# ---------------------------------------------------------------- 筛选标准
CRITERIA = [
    ("影响大",
     "直接决定「包走哪条路」「限速多少」「用不用内核」。改错了会直接断流、丢包、CPU 打满，不是变慢一点。"),
    ("常调",
     "排障时高频改动：超时、线程数、缓存概率、日志级别。不改不会坏，但改了能定位问题。"),
    ("易误解",
     "看着像 A 其实是 B。典型：名字里有 rate 但是 bit/ms；默认值只在文档里；同名键在不同表里语义不同。"),
]


# ---------------------------------------------------------------- 模块 1
MODULES = []

MODULES.append({
    "id": "m1",
    "nav": "架构与进程模型",
    "tag": "ARCHITECTURE",
    "title": "九个进程，三层分工：谁转发、谁决策、谁编排",
    "lead": "先把「到底有几个程序在跑」数清楚。这一节不讲转发逻辑，只讲组织关系——"
            "但它是后面所有内容的地基。三层的关系是一句话："
            "OVS 管「这个包怎么过」，OVN 管「这个包该不该过、往哪过」，"
            "Kube-OVN 管「谁有资格进这张网、进来拿哪个地址」。",
    "analogy": "把整套系统想成一栋写字楼的门禁与快递系统。"
               "OVS 是每层楼口那台闸机——它只认自己手里那张名单（流表），刷一下就过，不思考；名单上没这个人就喊楼上的保安（upcall）。"
               "OVN 是整栋楼的安全中心——它手里有「哪些人能进哪层、哪些人之间不许串门」的规则（逻辑流表），"
               "但它自己不站岗，只把规则发给闸机（ovn-controller 往 OVS 下发 OpenFlow）。"
               "Kube-OVN 是物业公司——它管的是「租户登记、分配门牌号、每层楼开几个工位」，"
               "它落进楼里面的事，全都是去改安全中心的规则（写 OVN NB）。"
               "关键点：三者不是一层包一层地调用。OVS 和 OVN 之间隔着 OVSDB 与 OpenFlow，"
               "OVN 和 Kube-OVN 之间隔着 OVN 的 NB 数据库。谁都不直接调谁的函数。",
    "def": "云原生网络分三层。数据面是 OVS：一个用户态守护进程 ovs-vswitchd 加一个内核 datapath，"
           "靠 ovsdb-server 存配置，靠 upcall 把首包送给用户态决策。"
           "控制面是 OVN：ovn-northd 把 NB 里的逻辑对象（逻辑交换机、路由器、ACL）编译成 SB 里的 Logical_Flow；"
           "每节点一个 ovn-controller，把 Logical_Flow 翻译成 OpenFlow 下发给本机 OVS，并负责建隧道与端口绑定。"
           "编排面是 Kube-OVN：一个 controller（Deployment）把 K8s 的 Subnet / VPC / Pod 翻译成 OVN 的 NB 对象，"
           "每节点一个 daemon（DaemonSet）作为 CNI server 给 Pod 配网卡。"
           "三层之间唯一的通信介质是数据库：OVSDB、OVN NB、OVN SB。这是整套架构最重要的约束。",
    "purpose": [
        ("t", "为什么 OVS 一定要拆成「内核转发 + 用户态决策」"),
        ("x", "因为这两件事的代价差三个数量级。内核里做一次流表查找是纳秒级，"
              "用户态算一次「这个包该怎么改、从哪个口出」是微秒到毫秒级。"
              "如果每个包都去用户态问，吞吐直接崩。所以 OVS 的做法是：首包上送用户态（upcall），"
              "算完后把结果写成一条 datapath 流表放进内核，后续同样的包在内核里直接命中、不再打扰用户态。"
              "这个「一次上送、长期命中」的机制就是 OVS 的全部性能秘密。"),
        ("t", "为什么 OVN 要分 northd 和 controller 两个角色"),
        ("x", "因为「编译」和「落地」的频率完全不同。逻辑流表（Logical_Flow）是全局的，"
              "只要 NB 里有一个对象变了，就可能影响成百上千条流表，这个编译集中在一个地方做更省事；"
              "但每台机器的端口、隧道、Chassis 状态都不一样，必须每台机器各自翻译成本机的 OpenFlow。"
              "northd 负责前者（全局编译），ovn-controller 负责后者（本地翻译）。"
              "两者只通过 SB 数据库对话，不需要互相知道对方在哪。"),
        ("t", "为什么 Kube-OVN 不直接写 OpenFlow，而要去写 OVN NB"),
        ("x", "因为 Kube-OVN 要表达的是「意图」而不是「包怎么改」。"
              "「这个 Subnet 的网关在这个地址」「这个 VPC 不许和那个 VPC 互通」这种话，"
              "写成 OpenFlow 要成百上千条规则，还要自己维护优先级与互相冲突；"
              "写成 OVN 的 Subnet 对象和 Logical_Router 只是一个 CRD、一行数据库记录。"
              "把「意图」交给 OVN 去编译成「规则」，是分层最值钱的地方。"),
    ],
    "files": [
        ("ovs:vswitchd/ovs-vswitchd.c:main", "OVS 用户态主进程入口。读 OVSDB、初始化 bridge、进 bridge_run() 主循环。"),
        ("ovs:ovsdb/ovsdb-server.c:main", "OVSDB 服务端入口。所有 ovs-vsctl 的写、所有守护进程的读都经它。"),
        ("ovs:vswitchd/bridge.c:bridge_run", "OVS 的主循环体。每一轮：跑 IDL、重配 bridge、跑 ofproto_run。"),
        ("ovs:ofproto/ofproto-dpif-upcall.c:udpif_set_threads", "handler 与 revalidator 线程数的计算与启动都在这。默认值不是常数，是 CPU 核数的函数。"),
        ("ovs:lib/dpif-netdev.c:pmd_thread_main", "用户态数据面（DPDK）的 PMD 线程主循环。一个线程一个核，轮询网卡队列。"),
        ("ovn:northd/ovn-northd.c:main", "ovn-northd 入口。初始化增量引擎、抢 SB 的 ovn_northd 锁、进主循环。"),
        ("ovn:controller/ovn-controller.c:main", "ovn-controller 入口。每节点一个，单线程主循环，里面跑增量引擎。"),
        ("ovn:lib/inc-proc-eng.c:engine_run", "OVN 增量引擎的执行入口。三个 OVN 守护进程（northd / controller / ic）都用它。"),
        ("ovn:controller/encaps.c:encaps_run", "跨主机隧道的创建与维护。把 SB 里的 Chassis Encap 变成 OVS 上的 tunnel 端口。"),
        ("kube-ovn:cmd/controller/cmdmain.go:main", "Kube-OVN controller 入口（Deployment，选主后单实例工作）。"),
        ("kube-ovn:cmd/daemon/cniserver.go:main", "Kube-OVN 每节点 daemon 入口（DaemonSet）。它同时是一个 CNI server：监听 unix socket 等 CNI 插件来问怎么配网。"),
        ("kube-ovn:cmd/cni/cni.go:cmdAdd", "CNI 插件本体。它自己不算任何东西，只把请求转给本机 daemon，拿到「计划」后执行。"),
    ],
    "params": [
        ("n-handler-threads", "CPU 核数 - revalidator 数（默认不固定）",
         'ovs:vswitchd/vswitch.xml::#key="n-handler-threads"',
         "upcall 处理线程数。每个 handler 一个线程，负责「算」新流。默认值是动态的：核数减去 revalidator 数。"),
        ("n-revalidator-threads", "CPU 核数 ÷ 4 + 1",
         'ovs:vswitchd/vswitch.xml::#key="n-revalidator-threads"',
         "重验证线程数。默认是核数的四分之一加一；一旦你显式设了 handler 数，它的默认就变成「剩下的核」。"),
        ("dpdk-init", "false",
         'ovs:vswitchd/vswitch.xml::#key="dpdk-init"',
         "是否启用 DPDK。不设成 true，后面所有 pmd-* 参数都不会生效。值域是 false/true/try。"),
        ("pmd-cpu-mask", "空（不绑核）",
         'ovs:vswitchd/vswitch.xml::#key="pmd-cpu-mask"',
         "PMD 线程绑到哪些 CPU 核。十六进制掩码。不设的话 PMD 线程会到处飘，延迟抖动大。"),
        ("n-threads", "1",
         'ovn:northd/ovn-northd.c::#"n-threads"',
         "ovn-northd 的并行编译线程数。注意它只影响「生成 lflow」这步（受 OVN_MAX_SUPPORTED_THREADS 限制），不影响写 SB。"),
        ("ovn-timeout", "60",
         'kube-ovn:pkg/controller/config.go::#"ovn-timeout"',
         "Kube-OVN controller 连 OVN NB 的超时（秒）。OVN 挂了的时候，排障先看这个。"),
        ("default-cidr", "10.16.0.0/16",
         'kube-ovn:pkg/controller/config.go::#"default-cidr"',
         "默认 Subnet 的 CIDR。装的时候如果没指定，Pod 地址就从这里划。"),
        ("iface", "空（自动选）",
         'kube-ovn:pkg/daemon/config.go::#"iface"',
         "节点上用于跨主机隧道的网卡。留空时 daemon 会自己找持有 POD_IP 或节点内网 IP 的那张网卡。"),
    ],
    "flow": [
        "ovsdb-server 先起：它加载 vswitch.ovsschema，打开数据库文件，监听 unix socket。",
        "ovs-vswitchd 起：连上 ovsdb-server 的 IDL，读 ovs_open_vswitch 等表，进 bridge_run() 循环。",
        "ovn-northd 起：连 NB 与 SB 两个数据库，抢 SB 上的 ovn_northd 锁（保证只有一个是 active）。",
        "ovn-controller 起（每节点一个）：连 SB 与 OVS 的 OVSDB，读 SB 的 Chassis 找到自己，开始跑增量引擎。",
        "kube-ovn-controller 起（Deployment，选主）：连 apiserver 与 OVN NB，把 Subnet/VPC 等 CRD 翻译成 NB 对象。",
        "kube-ovn-cni DaemonSet 起：在本机监听 CNI 的 unix socket；kubelet 调 CNI 时由它返回配网计划。",
        "ovs-ovn DaemonSet 起：它把 ovs-vswitchd / ovsdb-server / ovn-controller 三个进程装在同一个 Pod 里跑在宿主机上。",
    ],
    "why": [
        ("t", "为什么三层之间只用数据库通信，不用 RPC"),
        ("x", "因为这样每一层都能独立重启、独立升级、独立水平扩展。"
              "ovn-northd 挂了，ovn-controller 照样按 SB 里现有的 Logical_Flow 工作；"
              "ovn-controller 重启，只要重新读一遍 SB 就能恢复当前状态；"
              "Kube-OVN controller 重启，只要把 CRD 和 NB 重新对一遍即可。"
              "如果改成 RPC 调用，任何一层重启都会让上下游卡住，而且「谁是当前状态」会变成内存里的事，没法持久化。"),
        ("t", "为什么 ovn-controller 敢是单线程的"),
        ("x", "因为它要做的事基本不是 CPU 密集：读 SB 的增量变化、把变了的 Logical_Flow 翻译成 OpenFlow、"
              "通过 OVSDB 写给 OVS。真正的重活（比如全量重算上万条流表）被拆到了 northd 的并行编译里，"
              "而且增量引擎会保证「没变的部分不重算」。单线程的好处是完全没有锁、没有竞态，"
              "对「网络状态必须一致」这件事来说，简单比快更重要。"),
        ("t", "为什么 OVS 的线程数默认值这么绕（核数减来减去）"),
        ("x", "因为 handler 和 revalidator 抢的是同一批 CPU。源码里写的是："
              "revalidator 默认 = 核数/4 + 1；一旦显式设了 handler 数，revalidator 的默认就变成「总核数 - handler 数」。"
              "这个规则的目的是让两者之和不超过核数。看懂这点，就不会出现「我设了 16 个 handler，性能还不如默认」这种问题。"),
    ],
    "pitfalls": [
        ("把 ovn-controller 当成 OVS 的一部分",
         "它是独立进程、独立二进制、独立生命周期，只是恰好装在同一个 Pod（ovs-ovn DaemonSet）里。"
         "重启 ovn-controller 不会重启 ovs-vswitchd，已下发的 OpenFlow 仍然生效。",
         "ovn:controller/ovn-controller.c:main"),
        ("以为 northd 是「每节点一个」",
         "northd 是全局的，集群里只有一个是 active（靠 SB 上的 ovn_northd 锁选出来）。"
         "它编译的是全局的逻辑流表，不是某台机器的。",
         "ovn:northd/ovn-northd.c:main"),
        ("以为 DPDK 的 pmd 线程数可以随便设",
         "PMD 线程数由 pmd-cpu-mask 里指定的核数决定，不能凭空调大；"
         "不设掩码时 PMD 线程会漂移，延迟抖动明显。这一点源码没有强制，是运维约定。",
         "ovs:lib/dpif-netdev.c:pmd_thread_main"),
        ("以为设置 n-handler-threads 是「只改一项」",
         "它同时会改掉 n-revalidator-threads 的默认值（变成「剩余核数」）。"
         "两个参数是联动的，源码里有一段专门算这个分配。",
         "ovs:ofproto/ofproto-dpif-upcall.c:udpif_set_threads"),
        ("以为 Kube-OVN 把三个进程装一起是「为了省事」",
         "恰恰相反，它是把三层绑成了一个命运共同体：`start-ovs.sh` 一个脚本里依次起 ovsdb-server、"
         "ovs-vswitchd、ovn-controller。这意味着重启这个 Pod 会让本节点的三层同时重来一遍。"
         "而脚本里 `quit` 那段专门用 `cgroup_match` 判断「这个进程是不是我起的」——"
         "就是因为多副本滚动升级时，旧 Pod 退出时不能把新 Pod 已经接管的进程给停掉。",
         "kube-ovn:dist/images/start-ovs.sh::#restart_controller"),
        ("以为 ovs-ovn 的线程数是 OVS 默认值",
         "不是。Kube-OVN 在 `start-ovs.sh` 里做了覆盖：节点核数超过 12 时，"
         "直接 `n-revalidator-threads=4`、`n-handler-threads=10` 写死，"
         "不走上文那套「核数减来减去」的默认算法。"
         "所以你在多核节点上算出来的默认值和实际跑的不一样——这是两个来源，OVS 默认与 Kube-OVN 覆盖。",
         "kube-ovn:dist/images/start-ovs.sh::#n-revalidator-threads=4"),
    ],
})


# ---------------------------------------------------------------- 模块 2（主流程，篇幅加倍）
MODULES.append({
    "id": "m2",
    "nav": "主流程：一个 Pod 接到网里",
    "tag": "MAIN FLOW",
    "title": "从 kubelet 调 CNI 到包能出去：三层各做了一步，15 段接力",
    "lead": "这是全站最长的一节。它回答一个很具体的问题：一个新 Pod 起来时，它的网卡是怎么有的、IP 是怎么分的、"
            "「这个 IP 属于哪个逻辑交换机」这个事实是写在哪的、最后包为什么能跑出去。"
            "整个过程跨三层：kubelet 先把活交给 Kube-OVN 的 CNI 插件；"
            "插件问 daemon 要计划、执行计划；同时 Kube-OVN controller 在后台把 IP 与逻辑端口写进 OVN NB；"
            "ovn-northd 把它编译成 SB 的逻辑流表；ovn-controller 再翻成 OVS 的 OpenFlow；"
            "最后 OVS 在数据面接住第一个包。",
    "analogy": "想成「给新租户办一张门禁卡」。前台（Kube-OVN controller）先在登记簿上记下「这位租户分到 302 号房」"
               "（给 Pod 分 IP、写 annotation）；这个记录会同步到保安总部（northd 编译成逻辑流表），"
               "再发到每层楼口的闸机（ovn-controller 下发 OpenFlow）。"
               "与此同时，物业师傅（CNI daemon）真正去把门装上、把线接好——这一步和前台登记是两条并行的线，"
               "但顺序上有个死结：装门的师傅必须等前台先登记完、拿到房号才能动手。"
               "所以你会看到 CNI 插件在「拿不到 plan」时重试等待，而不是自己瞎分一个号。",
    "def": "一条完整的创建链路分两半："
           "（A）Kube-OVN controller 的异步 reconcile：监听 Pod 创建事件 → 找 Subnet → 从 IPAM 划一个地址 → "
           "写回 Pod 的 annotation → 写 OVN NB 的逻辑端口（Logical_Switch_Port）。"
           "（B）kubelet 调 CNI 的同步路径：CNI 插件 → 发 RPC 给本机 daemon → daemon 返回一份 CNIPlan → "
           "CNI 插件按 plan 建 veth、把容器端挪进 netns、把宿主机端加到 OVS 网桥。"
           "两半靠 Pod 的 annotation 对接：controller 先在 annotation 里写 `kube-ovn/ip`，CNI daemon 读到它才知道该配什么。"
           "后面还有半条：OVN 内部把 NB 的逻辑端口编译成 SB 的 Logical_Flow（Port_Binding + pipeline），"
           "ovn-controller 再把 SB 翻成 OpenFlow 下发到 ovs-vswitchd，最后 OVS 的 upcall 路径把首包接住。",
    "purpose": [
        ("t", "为什么把「规划」和「执行」拆开（CNIPlan）"),
        ("x", "因为「决定给什么 IP、什么 MAC、什么网关、挂哪个逻辑交换机」这件事要读很多集群状态"
              "（Pod annotation、Subnet CRD、IPAM 的已分配表），这些只有常驻的 daemon / controller 手上有缓存。"
              "而 CNI 插件是一次性的短命进程，每次只跑几百毫秒，不可能自己把集群状态拉一遍。"
              "所以现在的版本让 CNI 插件只做「问 daemon 要一份计划」+「照着执行」，"
              "把决策留在常驻进程里。源码里 `handleAdd` 一开头就检查 `PrepareOnly` 必须为 true，"
              "旧的那种「插件自己全干」的调用方式被直接拒绝。"),
        ("t", "为什么分 IP 是 controller 做的，不是 CNI 插件做的"),
        ("x", "IP 必须被「记账」：谁拿了、还剩多少、回收没有。这需要持久化并且和 K8s 的对象对得上。"
              "CNI 插件是短命进程，没有持久化状态，所以分配与记账必须在 controller 的 reconcile 里做。"
              "插件只负责「拿现成的 IP 去配网卡」。这解释了一个常见现象："
              "Pod 已经 Running 但 CNI 报错拿不到 IP——因为 controller 那条异步线还没跑完。"),
        ("t", "为什么 ovn-northd 要重新编译一遍，不能把 NB 直接给 controller"),
        ("x", "因为 NB 里存的是「意图」，一条意图会展开成成百上千条 SB 的 Logical_Flow。"
              "比如「这两个端口属于同一个 Subnet」这一条 Subnet 记录，展开后是 ingress/egress 两条流水线、"
              "若干个 stage 上几十条带优先级的流表。这个展开是全局的、依赖所有对象的，"
              "只能集中在一个地方做完再同步出去。如果每台机器的 controller 各自去展开，"
              "既浪费 CPU，也容易因为数据库版本不一致而算出不同的结果。"),
        ("t", "为什么最后还要 ovn-controller 再翻译一次（SB → OpenFlow）"),
        ("x", "因为 SB 里的 Logical_Flow 是「与机器无关」的：它说「从 lport X 进来、匹配某个字段、送到哪」，"
              "但不知道本机的哪个 OVS 端口号对应 X。这一步必须每台机器自己做："
              "controller 读本机的 Port_Binding，知道 X 绑定到本机、对应的 ovs ofport 是几号，"
              "把逻辑端口号替换成真实的 ofport 号，才能生成一条合法的 OpenFlow。"),
    ],
    "files": [
        ("kube-ovn:cmd/cni/cni.go:main", "CNI 插件的入口。它做的第一件事是 runtime.LockOSThread()：后面要 setns 进容器 netns，goroutine 不能漂到别的线程去。"),
        ("kube-ovn:pkg/daemon/handler.go:handleAdd", "CNI daemon 的 /api/v1/add 处理器。校验请求、读 Pod annotation、等 IP 分配好、返回一份 CNIPlan。"),
        ("kube-ovn:pkg/cni/execution_linux.go:configureContainerNic", "把容器侧网卡的 IP、路由、MAC 配好。"),
        ("kube-ovn:pkg/cni/execution_linux.go:configureNic", "按 nicType 分流：veth / sriov / dpdk 各走各的分支。"),
        ("kube-ovn:pkg/controller/pod.go:handleAddOrUpdatePod", "controller 侧对 Pod 的 reconcile 入口。这里是「IP 记账」那一半的起点。"),
        ("kube-ovn:pkg/controller/pod.go:reconcileAllocateSubnets", "给 Pod 选 Subnet、调 IPAM 分配地址、把结果写进 annotation。"),
        ("kube-ovn:pkg/controller/ip.go:acquireIPAddress", "真正去 IPAM 取一个地址的地方。"),
        ("kube-ovn:pkg/controller/ovsdb_tables.go:createLogicalSwitchPort", "写 OVN NB 的逻辑端口：IP、MAC、所属 Subnet（逻辑交换机）、安全组。"),
        ("ovn:controller/lflow.c:lflow_run", "ovn-controller 侧的翻译入口：把本机相关的 SB Logical_Flow 转成 OpenFlow。"),
        ("ovn:controller/ofctrl.c:ofctrl_put", "把 desired flow table 里的差异推到 OVS。它只推差异，不全量刷。"),
        ("ovs:ofproto/ofproto-dpif-upcall.c:handle_upcalls", "OVS 收到 upcall 后的处理函数：这里才第一次真正「算」一个包该怎么走。"),
    ],
    "params": [
        ("default-gateway-check", "true",
         'kube-ovn:pkg/controller/config.go::#"default-gateway-check"',
         "检查默认网关是否存在。设为 false 可以让 Pod 先起来不管网关——排障时有用，但会掩盖网络不通。"),
        ("ovsdb-con-timeout", "3",
         'kube-ovn:pkg/controller/config.go::#"ovsdb-con-timeout"',
         "连 OVSDB 的超时（秒）。这个值很小，因为 OVSDB 在本机/localhost，连不上基本就是真挂了。"),
        ("ovsdb-con-maxretry", "60",
         'kube-ovn:pkg/controller/config.go::#"ovsdb-con-maxretry"',
         "OVSDB 重连的最大次数。超过就放弃并重启自己？不是——是记日志等下次。"),
        ("ovsdb-inactivity-timeout", "10",
         'kube-ovn:pkg/controller/config.go::#"ovsdb-inactivity-timeout"',
         "多久没收到 OVSDB 的消息就判定连接僵死（秒）。"),
        ("max-idle", "10000（毫秒）",
         'ovs:vswitchd/vswitch.xml::#key="max-idle"',
         "主流程最后一段的关键参数：首包 upcall 装进 datapath 的流，最多闲置多久被 revalidator 清掉。"
         "Pod 刚起来流量稀疏时流表会被反复删除重建——调小它会让「新 Pod 头几秒特别慢」更明显。"),
        ("ovn-encap-type", "geneve（也支持 vxlan）",
         'ovn:controller/ovn-controller.8.xml::#external_ids:ovn-encap-type',
         "跨主机隧道类型。文档明确说 vxlan 因为元数据少，能力和性能都会比 geneve 降一档。"
         "Kube-OVN 默认用 geneve，改成 vxlan 要连带看 6081 端口的放行规则。"),
        ("ovn-encap-ip", "无默认（必须配）",
         'ovn:controller/ovn-controller.8.xml::#external_ids:ovn-encap-ip',
         "本节点隧道用的 IP。可以给多个（逗号分隔），每个远端 chassis 会各建一条隧道。"
         "跨主机不通时第一件该核对的就是它——两端互相看到的 encap IP 必须能通 6081。"),
    ],
    "flow": [
        "kubelet 拿到 Pod 的 sandbox 要起网卡，调 CNI 插件（由 /etc/cni/net.d 下的 conflist 指定可执行文件）。",
        "CNI 插件的 cmdAdd 先 LockOSThread、解析 netconf 与 K8S_POD_NAME/NAMESPACE/UID 等参数，然后向本机 daemon 的 unix socket 发 Add 请求。",
        "daemon 的 handleAdd 收到请求：校验、从 Pod 的 annotation 读 IP/MAC/Subnet（这些由 controller 异步写好）。还没写就隔 1 秒重试，最多 20 次。",
        "拿不到 annotation 里的地址说明 controller 还没 reconcile 完，daemon 等；拿到后组一份 CNIPlan 返回给 CNI 插件。",
        "CNI 插件执行 plan：建 veth pair、把容器端挪进 netns、配 IP 与路由、把宿主机端加到 OVS 网桥（或做 SRIOV/DPDK 的特殊处理）。",
        "（并行的那条线）controller 的 handleAddOrUpdatePod 被 Pod 事件触发：选 Subnet、从 IPAM 分配 IP、写 annotation、写 OVN NB 的 Logical_Switch_Port。",
        "写进 NB 的逻辑端口，被 ovn-northd 的增量引擎看到：它把这个端口涉及的所有 Logical_Flow 重算一遍，写进 SB。",
        "ovn-controller 的增量引擎看到 SB 变了：lflow_run 把本机相关的 Logical_Flow 翻成 OpenFlow（端口号换成本机 ofport），ofctrl_put 把差异推给 OVS。",
        "ovs-vswitchd 收到 FlowMod，装进 ofproto 的表里；但注意此时 datapath 里还没有流表（这是第一个常见误区）。",
        "第一个包从 Pod 出去，命中不了 datapath：触发 upcall，handle_upcalls 把包送到用户态。",
        "用户态走 xlate_actions：按 OpenFlow 表算一遍，得到「改什么字段、从哪个口出」，同时把结果写成一条 datapath 流表（flow_put）。",
        "包发出去；后续同样的包直接在 datapath 命中，不再上送用户态。",
        "整条链路里，Kube-OVN 只管「写意图」，OVN 管「编译意图」，OVS 管「执行意图」——三层各做一步，这就是分层的实际样子。",
    ],
    "why": [
        ("t", "为什么 CNI 插件要等 annotation，而不是自己查 Subnet"),
        ("x", "因为分配 IP 要保证不冲突、要记账。如果 CNI 插件自己去读 Subnet CRD 并随手挑一个，"
              "两个 Pod 同时起来就很可能挑到同一个。让 controller 在 reconcile 里串行地分配并写回 annotation，"
              "CNI 插件只读结果，就避开了这个竞态。代价是「Pod 起来」多了一等：等 controller 那一轮 reconcile。"),
        ("t", "为什么 CNIPlan 这个改动这么重要"),
        ("x", "以前 CNI 插件要么自己直接调 OVS/OVN 的 API，要么调 daemon 里一堆独立的接口。"
              "现在改成「daemon 一次性算出一份 plan，插件照着执行」，好处有三个："
              "一，规划的逻辑都在 daemon 里，可测（源码里有 handler_test 测 prepare-only 路径）；"
              "二，插件变薄了，只做执行，出错时回滚也简单（rollbackConfiguredPlan）；"
              "三，某个节点上「包要怎么配」可以被一次性看完，不用追在多个 RPC 之间。"),
        ("t", "为什么 upcall 只发生在第一个包"),
        ("x", "因为 OVS 的模型是「数据面流表才是真相，算出来的结果必须落盘」。"
              "首包上送到用户态算完之后，xlate_actions 的结果会被写成一条 datapath 流表（在 dpif 层 flow_put）；"
              "后面的包拿着同样的五元组在 datapath 里直接命中，不再走用户态。"
              "这也解释了另一个常见现象：改了一条 OpenFlow 之后，老流不会立刻失效——"
              "要等 revalidator 发现 datapath 里的流和新的 OpenFlow 不一致，把它删掉，下一个包才会重新上送。"),
    ],
    "pitfalls": [
        ("以为「写了一条 FlowMod，datapath 里就立刻有了流表」",
         "不会。FlowMod 只改 ofproto 的软件表；datapath 流表是首包触发 upcall 时，"
         "xlate 完才由 flow_put 生成的。这是 OVS 里最反直觉的一点。",
         "ovs:ofproto/ofproto-dpif.c:rule_construct"),
        ("以为 CNI 插件会自己调 OVN 分配 IP",
         "不会。CNI 插件只问本机 daemon 要 plan；分配发生在 controller 的 reconcile 里，"
         "结果是写回 Pod annotation 的。插件读到的只是现成结果。",
         "kube-ovn:pkg/controller/pod.go:reconcileAllocateSubnets"),
        ("以为 Pod 的 IP 是 CNI 插件挑的",
         "是 Kube-OVN controller 的 IPAM 挑的，写在 annotation 里；插件只是照抄。"
         "所以「Pod 已经 Running，但 IP 还没出现」时，看的是 controller 的日志不是插件。",
         "kube-ovn:pkg/controller/ip.go:acquireIPAddress"),
        ("以为 SB 里的 Logical_Flow 就是最终下发到交换机的流表",
         "不是。SB 的 Logical_Flow 是逻辑的、机器无关的；ovn-controller 还要把它翻成带本机 ofport 的 OpenFlow，"
         "再经 OVSDB 写给 OVS。中间还隔着 lflow_cache 与 ofctrl 的差异计算。",
         "ovn:controller/lflow.c:lflow_run"),
        ("以为 northd 只在 NB 变化时才重算",
         "SB 的变化（比如 Chassis 增减、Port_Binding 变动）也会触发 northd 重算，"
         "因为逻辑流表里有些内容依赖 SB（比如 tunnel 相关的流表依赖 Chassis 的 Encap）。",
         "ovn:northd/inc-proc-northd.c:inc_proc_northd_init"),
    ],
})


# ---------------------------------------------------------------- 模块 3
MODULES.append({
    "id": "m3",
    "nav": "持久化与配置存储",
    "tag": "STORAGE",
    "title": "三层三套数据库：OVSDB、OVN NB、OVN SB",
    "lead": "三层之间唯一的通信介质是数据库。这一节讲清楚三套库各自存什么、谁写谁读、"
            "以及一个每个读了源码的人都会撞上的问题：两个进程同时改同一行时怎么办。"
            "答案不是加锁——是 OVSDB 的「乐观并发」：提交时带一个 `wait` 前置条件，"
            "如果发现行已经不是我以为的那个版本，这次事务整体回退重来。",
    "analogy": "把 OVSDB 想成一张图书馆的借阅卡。每张卡上写着「这本书现在在谁手里」。"
               "你想改一张卡，不是先把卡锁起来，而是走到柜台说："
               "「我记得这张卡上写的是 A，如果现在还是 A，就帮我改成 B」"
               "（这就是那条 `wait` 操作）。如果中间有人已经改成了 C，柜台会告诉你「不匹配，作废重来」——"
               "你重新读一遍再改。这就是为什么 OVS 的 IDL 层会把「提交」做成「尝试 + 可能重试」，"
               "而不是「拿锁 + 改 + 放锁」。",
    "def": "三套库的职责："
           "OVSDB（vswitch.ovsschema，19 张表）存「这台机器的交换机配置」——网桥、端口、接口、QoS、队列、Open_vSwitch。"
           "OVN NB（ovn-nb.ovsschema，39 张表）存「用户意图」——逻辑交换机、逻辑路由器、ACL、NAT、负载均衡。"
           "OVN SB（ovn-sb.ovsschema，39 张表）存「编译结果 + 运行时状态」——Logical_Flow、Port_Binding、Chassis、Encap。"
           "读写关系是单向的：用户写 NB，northd 读 NB 写 SB，ovn-controller 读 SB 写本机 OVSDB。"
           "谁都不写自己上游的库。这个单向性是排查「为什么改了没生效」时第一件该确认的事。"
           "编排面还有第四处存储：Kube-OVN 自己的意图（Subnet / VPC / QoSPolicy）并不直接存在 OVN NB 里，"
           "而是先以 CRD 的形式存在 K8s 的 etcd 里（`pkg/apis/kubeovn/v1` 那些带 kubebuilder 标记的类型），"
           "再由 controller 翻译成 NB 对象。它对 NB/SB 的访问不是手写 JSON-RPC，"
           "而是包了一层 libovsdb 客户端（`pkg/ovsdb/client` + `pkg/ovsdb/table`）："
           "连接时带 monitor 订阅、只跟 leader 说话、失败按指数退避重连；"
           "写的时候走「计划 + 提交 + 等缓存可见」三步，而不是裸发事务。",
    "purpose": [
        ("t", "为什么要专门做一套数据库，而不是配置文件"),
        ("x", "因为配置要「改一个字段通知到所有关心它的人」，还要「多进程并发改不能互相覆盖」。"
              "配置文件做不到增量通知：你改了一行，读的人得自己重新解析整个文件。"
              "OVSDB 有一套 schema 描述字段类型和引用关系、有 monitor 订阅变更、有事务与前置条件。"
              "更关键的是，OVSDB 的 schema 本身就带校验（外键、唯一索引、maxRows），"
              "坏数据在写的时候就被拦住，而不是等运行时才发现。"),
        ("t", "为什么 northd 要单独一个 SB，不直接让 controller 读 NB"),
        ("x", "因为编译是全局的。一个逻辑交换机里 100 个端口，每条端口的安全策略都会影响其他端口的流表。"
              "如果 1000 个 controller 各自去读 NB 并各自编译，会得到 1000 份计算结果，"
              "既浪费又有可能因为「读到的 NB 快照不同」而不一致。"
              "northd 编译一次、把结果写到 SB，所有 controller 读同一份 SB 快照，一致性就有了保证。"),
        ("t", "为什么 write 只写 NB，不写 SB"),
        ("x", "这是 OVN 的核心约束：SB 是「编译产物」，谁都不许手改；手改了下次 northd 重算就会覆盖。"
              "调试时有人去 `ovn-sbctl` 里改一条 Logical_Flow 想临时救火，"
              "结果过几秒就没了——因为它不是被改回去了，而是被重新编译出来了。"),
        ("t", "为什么 Kube-OVN 不直接写 NB，而要绕一圈 CRD"),
        ("x", "因为 Kube-OVN 的用户是 K8s 用户，他们只会 `kubectl apply`。意图得先落成 CRD，"
              "才能被 K8s 的生态接住（RBAC、审计、GitOps、kubectl get）。"
              "但这也带来一个真实的代价：同一份意图有两个副本（CRD 里一份、NB 里一份），"
              "它们靠 controller 的 reconcile 保持一致。"
              "所以「改了 Subnet CRD 但 NB 没变」这种问题，第一步该看的是 controller 有没有 reconcile 报错，"
              "而不是去查 OVSDB 的事务。"),
        ("t", "为什么 Kube-OVN 要自己包一层 libovsdb 客户端，不直接用现成的"),
        ("x", "因为它面对的是生产环境里 OVN 数据库会有的三件事：多副本集群、连接会断、缓存会滞后。"
              "`NewOvsDbClient` 针对这三点各做了处理：多 endpoint 时用零退避立刻换下一个、"
              "单 endpoint 时用指数退避（1 秒起、10 秒封顶）；"
              "一律带 `client.WithLeaderOnly(true)`，只跟 leader 说话，避免读到旧副本；"
              "连上之后按 monitor 列表订阅表。"
              "裸用 libovsdb 也能跑，但「连到 follower」「断线后疯狂重连」这类问题要自己兜。"),
        ("t", "为什么提交事务之后还要「等缓存可见」"),
        ("x", "因为 Kube-OVN 读的不是数据库本身，而是 libovsdb 维护的本地缓存。"
              "事务提交成功只说明数据库收下了，但缓存要等下一个 monitor update 才更新。"
              "如果提交完立刻去读缓存，很可能读到旧值——这就是「我明明写成功了，为什么读回来还是老的」。"
              "`CommitResult.WaitForCache` 就是这个观察屏障，源码注释说得很克制："
              "「This is an observation barrier, not a transaction revision guarantee」——"
              "它只保证「你能在缓存里看到」，不保证是某个特定版本。"),
    ],
    "files": [
        ("ovs:ovsdb/ovsdb.c:ovsdb_create", "从 schema 创建内存数据库对象。所有表的元数据都在这里装好。"),
        ("ovs:ovsdb/transaction.c:ovsdb_txn_precommit", "事务提交前的八步检查：determine_changes、update_ref_counts、collect_garbage、check_max_rows、assess_weak_refs、check_index_uniqueness、count_atoms、update_version。"),
        ("ovs:lib/ovsdb-idl.c:ovsdb_idl_run", "IDL 的事件循环入口：把收到的变更事件派发给对应的表与行。"),
        ("ovs:lib/ovsdb-idl.c:ovsdb_idl_txn_commit", "发事务时先为每行的 prereqs 拼一条 `wait` 操作，这就是乐观并发的实现。"),
        ("ovs:lib/ovsdb-idl.c:ovsdb_idl_txn_commit_block", "同步提交版：等到事务有结果才返回。启动期初始化常用它。"),
        ("ovn:northd/lflow-mgr.c:lflow_table_sync_to_sb", "把内存里的 lflow_table 同步到 SB：新增、更新、删除三路比较。"),
        ("ovn:controller/ovn-controller.c:main", "ovn-controller 同时连 SB 与 OVSDB 两个 IDL，两边各跑一遍 run/wait。"),
        ("kube-ovn:pkg/apis/kubeovn/v1/subnet.go:Subnet", "编排面的「第四套库」：Subnet 等 CRD 类型。kubebuilder 标记决定它在 etcd 里的形态。"),
        ("kube-ovn:pkg/ovsdb/client/client.go:NewOvsDbClient", "Kube-OVN 连 OVN 数据库的统一入口：按 endpoint 数量选退避策略，强制 leader-only，再挂 monitor。"),
        ("kube-ovn:pkg/ovs/ovn.go:ovnNBMonitorOptions", "NB 的 monitor 白名单：只订阅这 24 张表，不关心的一律不订阅。"),
        ("kube-ovn:pkg/ovs/ovn-table.go:connectOvsdb", "带重试的建连：失败后每 2 秒重试，超过 maxRetry 才放弃。"),
        ("kube-ovn:pkg/ovs/ovn.go:ovsTransactionObserver", "事务观察者：把耗时与成败打成指标；单笔超过 500ms 直接打 warning。"),
        ("kube-ovn:pkg/ovsdb/table/transaction.go:CommitPlan", "把一组操作攒成一个计划再提交：先攒（Add）后提（CommitPlan），返回的结果里带 Method 与操作数。"),
        ("kube-ovn:pkg/ovsdb/table/transaction.go:WaitForCache", "提交后的观察屏障：等这次写入在 monitor 缓存里看得见。"),
    ],
    "params": [
        ("max-idle", "10000",
         'ovs:vswitchd/vswitch.xml::#key="max-idle"',
         "datapath 里流表的最大空闲时间（毫秒）。超过后 revalidator 会把它删掉。改小了会频繁重学流表。"),
        ("flow-limit", "200000",
         'ovs:vswitchd/vswitch.xml::#key="flow-limit"',
         "datapath 流表条数上限。源码说明 OVS 内部会选一个比它更低的实际值，所以它是个「上限的上限」。"),
        ("max-revalidator", "500",
         'ovs:vswitchd/vswitch.xml::#key="max-revalidator"',
         "revalidator 两次执行之间的最长等待（毫秒）。实际生效的超时是它与 max-idle 的较小值。"),
        ("stats-update-interval", "5000",
         'ovs:vswitchd/vswitch.xml::#key="stats-update-interval"',
         "统计信息写回数据库的周期（毫秒）。调大会让 ovs-vsctl 看到的计数滞后，但能省数据库压力。"),
        ("flow-restore-wait", "false（仅 hot-upgrade 时设为 true）",
         'ovs:vswitchd/vswitch.xml::#key="flow-restore-wait"',
         "启动时先别清空流表、也别接控制器，等配置恢复完。做「重启 vswitchd 不断流」时用。"),
        ("ovn-nb-addr", "空（必须显式给）",
         'kube-ovn:pkg/controller/config.go::#"ovn-nb-addr"',
         "Kube-OVN controller 连 OVN NB 的地址。多个地址用逗号分隔时，客户端会用零退避立刻换下一个端点重试。"),
        ("ovsdb-con-timeout", "3（秒）",
         'kube-ovn:pkg/controller/config.go::#"ovsdb-con-timeout"',
         "建连超时，同时也是 monitor 订阅的超时。NB/SB 压力大时这个值太小会表现为「连不上」而不是「慢」。"),
        ("ovsdb-con-maxretry", "60（次）",
         'kube-ovn:pkg/controller/config.go::#"ovsdb-con-maxretry"',
         "建连失败的最大重试次数。`connectOvsdb` 每 2 秒重试一次，所以 60 次约等于两分钟的耐心。"),
        ("ovsdb-inactivity-timeout", "10（秒）",
         'kube-ovn:pkg/controller/config.go::#"ovsdb-inactivity-timeout"',
         "空闲检查超时。设了它就启用 inactivity check（顺带打开重连时的额外宽限）；设成 0 则退回普通重连。"
         "源码注释说得很实际：规模大时重连后重新解析整个库会慢得离谱，不给宽限就会陷入「重连 → 超时 → 重连」的死循环。"),
        ("--ovnsb-db", "unix:/var/run/ovn/ovnsb_db.sock（编译期默认）",
         'ovn:northd/ovn-northd.c::#"ovnsb-db"',
         "northd 连 SB 的地址。northd 对两个库各建一个 IDL：NB 用 --ovnnb-db、SB 用 --ovnsb-db，"
         "两个都得连上才谈得上编译。"
         "不配的话不会报错——源码在 765/769 行回落到 `default_sb_db()` / `default_nb_db()`，"
         "也就是本机 socket。所以「配错了地址」的典型表现不是启动失败，而是"
         "它连上了本机的空库、一直不去抢 SB 上的 ovn_northd 锁，看起来像「northd 没工作」。"),
        ("--dry-run", "不开",
         'ovn:northd/ovn-northd.8.xml::#--dry-run',
         "让 northd 启动即处于 paused 状态：它照常监控两个库、照常编译，但不往数据库提交任何改动。"
         "这是这一层唯一的「只读模式」，调试 northd 逻辑时用——可以看它算出什么，而不污染 SB。"),
    ],
    "flow": [
        "用户执行 ovs-vsctl set interface eth0 type=dpdk → 客户端连 ovsdb-server 发一个 JSON-RPC 事务。",
        "ovsdb-server 在预提交阶段跑八步检查：引用完整性、弱引用、唯一索引、maxRows、原子计数、版本号。",
        "检查过了才真正写盘；然后给所有订阅了这张表的客户端发变更通知（monitor update）。",
        "ovs-vswitchd 的 IDL 收到通知，把变更合进本地缓存，并在它自己的主循环里被 bridge_run 读到。",
        "同一套机制在 OVN 侧：Kube-OVN 写 NB → northd 的 NB IDL 收到变更 → 增量引擎重算 → 写 SB → controller 的 SB IDL 收到。",
        "写事务时如果发现行被别人改过：那条 `wait` 前置条件不满足，整笔事务作废、返回 TXN_TRY_AGAIN，客户端重读重试。",
        "Kube-OVN 这条线更靠前：kubectl apply 一个 Subnet CRD → 写进 etcd → controller 的 informer 收到 → reconcile → 攒一个 TxPlan → CommitPlan 提交给 NB。",
        "提交之后不能立刻读缓存：得 `WaitForCache` 等 monitor 把这次写入推回本地缓存，否则「写成功但读到旧值」。",
        "另一条并行的线：Kube-OVN 自己也订阅 NB（`ovnNBMonitorOptions` 那 24 张表），所以别人改的 NB 对象它也会收到通知并触发 reconcile。",
    ],
    "why": [
        ("t", "为什么用「乐观并发」而不是「悲观锁」"),
        ("x", "因为修改是稀疏的：大部分时间没人改，偶尔有。悲观锁要在「读」的时候就锁住，"
              "但 OVSDB 的读走的是 monitor 订阅（一份长连接上的推送），你没法「读一下然后锁住」——"
              "读和读之间可能夹着任何人的写。所以改成：读的时候记下你看到的版本（prereqs），"
              "写的时候带上「我看到的还是这个版本吗」的条件；不满足就整个事务失败重来。"
              "这样没有死锁、没有长持锁，代价是你得把「写」实现成可重试的。"),
        ("t", "为什么 ovsdb_txn_precommit 要做八步，不能简单写进去"),
        ("x", "因为这八步就是 schema 约束的落地：引用计数检查保证外键不悬空（删了被引用的行会导致别的表指向不存在的东西）；"
              "collect_garbage 把无人引用的行清掉（对应 schema 里的 garbage collection）；"
              "check_max_rows 保证不超过表的上限；check_index_uniqueness 保证唯一索引；"
              "update_version 给变了的行更新版本号（这又是给别人的 wait 条件用的）。"
              "如果省掉任何一步，数据库就会允许「schema 说不合法」的状态存进来，后面所有的读都要自己防御。"),
        ("t", "为什么 ovn-controller 要同时连 SB 和 OVSDB 两个库"),
        ("x", "因为它的活是「翻译」：左边读 SB（逻辑流表、端口绑定），右边写 OVSDB（把 OpenFlow 装进 OVS 的流表）。"
              "两边必须用同一个循环来协调：这一轮先 run 两个 IDL，再算差异，再双方 wait。"
              "如果它们分别在不同线程里跑，就会出现「算这次的差异时，输入已经变了」。"),
        ("t", "为什么 Kube-OVN 连 NB 要强制 leader-only"),
        ("x", "因为 OVN 的 NB 可以是集群部署的（多个副本）。如果随便连上一个 follower，"
              "写可能要到 leader 才能确认，读还可能拿到滞后数据——表现就是「配置时好时坏」。"
              "`client.WithLeaderOnly(true)` 让 libovsdb 自己盯着 leadership，只和当前 leader 通信。"
              "源码注释还提了一句实情：一个地址背后可能是 HA 的负载均衡器，"
              "所以不能只看「我连的那个地址」，得看后端实际是不是 leader。"),
        ("t", "为什么 Kube-OVN 要给事务加一层观察者（ovsTransactionObserver）"),
        ("x", "因为数据库操作一旦变慢，故障表现往往不是「报错」而是「反应慢」，"
              "没有指标就完全看不见。这个观察者把每笔事务的耗时、库名、方法、成败打成 Prometheus 指标，"
              "并且在单笔超过 500ms 时直接打 warning。"
              "配合 `ovsTracingBackend`（klog V(4) 时给每笔事务分配序号并记录完整操作），"
              "「NB 压力大」这种问题才有了可查的入口。"),
    ],
    "pitfalls": [
        ("以为改 SB 能「临时救火」",
         "不能。SB 是 northd 的编译产物，下次重算会覆盖你手改的内容。要改就改 NB。",
         "ovn:northd/lflow-mgr.c:lflow_table_sync_to_sb"),
        ("以为 OVSDB 是「配置文件换了个格式」",
         "不是。它有 schema 校验、事务、前置条件、订阅通知。这四样东西配置文件一样都没有。",
         "ovs:ovsdb/transaction.c:ovsdb_txn_precommit"),
        ("以为事务失败是「报错」",
         "是 `TXN_TRY_AGAIN`——这不是错误，是正常路径：说明别人先改了，你重读一遍再写就行。"
         "代码里大量「事务失败就重试」的地方不是 bug，是设计。",
         "ovs:lib/ovsdb-idl.c:ovsdb_idl_txn_commit"),
        ("以为 flow-limit 就是「我能配多少条流」",
         "它是上限的上限。源码注释说 OVS 内部会选一个比它更低的实际值。"
         "想知道实际值，要看 ofproto 的内存报告而不是看这个配置。",
         'ovs:vswitchd/vswitch.xml::#key="flow-limit"'),
        ("以为「事务提交成功」就等于「我读得到新值」",
         "不等于。Kube-OVN 读的是 libovsdb 的本地缓存，缓存靠 monitor 推送更新，比事务返回要晚一拍。"
         "提交后要读自己刚写的东西，得走 `WaitForCache`。"
         "而且它只是观察屏障，不保证你看到的是某个特定版本——源码注释特意点了这一句。",
         "kube-ovn:pkg/ovsdb/table/transaction.go:WaitForCache"),
        ("以为 Kube-OVN 把 NB 的表全订阅了",
         "不是。`ovnNBMonitorOptions` 只列了 24 张表（ACL、AddressSet、Logical_Switch_Port、NB_Global 等）。"
         "没订阅的表 Kube-OVN 根本看不到变更——这是有意的：订阅越少，数据库推送的量越小。",
         "kube-ovn:pkg/ovs/ovn.go:ovnNBMonitorOptions"),
        ("以为连不上 NB 就是「地址写错了」",
         "先看是不是连到了 follower。`NewOvsDbClient` 强制 leader-only，"
         "所以集群部署时「地址对但连不上」很可能只是那个副本不是 leader。"
         "另外 `connectOvsdb` 会每 2 秒重试、默认重试 60 次，"
         "所以「启动时卡两分钟」通常不是卡死，是在等 NB。",
         "kube-ovn:pkg/ovsdb/client/client.go:NewOvsDbClient"),
    ],
})

# ---------------------------------------------------------------- 模块 4
MODULES.append({
    "id": "m4",
    "nav": "对外协议栈",
    "tag": "PROTOCOL",
    "title": "四面协议：OpenFlow、OVSDB 管理、CNI、准入",
    "lead": "把「进程」和「主流程」放一边，这一节只看「跨进程说话用什么语言」。"
            "你会数出四套对外协议：OVS 对控制器说的 OpenFlow、"
            "OVSDB 客户端与服务端说的 JSON-RPC（RFC 7047）、"
            "Kube-OVN 的 CNI 插件与本机 daemon 说的 HTTP over unix socket、"
            "以及 K8s API Server 在对象入库前调用的准入 Webhook。"
            "每套协议都有两个方向：谁发、谁收、消息长什么样、错误怎么回。",
    "analogy": "把这三层想成一家物流公司。OVS 是底下开车的司机，他只听得懂一张标准化的运单"
               "（OpenFlow 的 flow_mod：去哪、带什么标记、从哪个门出）；"
               "OVSDB 是公司内部的档案柜系统，用的是标准化的文书格式（JSON-RPC 请求/应答），"
               "谁都能查、谁都能提修改申请，但必须先过登记台（OVSDB 事务与前置条件）；"
               "Kube-OVN 是前台，客户（Kubelet）只会说一种话——「给这个 Pod 配网」（CNI 接口），"
               "前台把它翻译成一份施工单（CNIPlan），交给工人（CNI executor）照着做。"
               "最右边的 Webhook 是大楼门口的保安：你的物件还没进仓库（etcd），先被他看一遍。",
    "def": "四套协议各自的边界与格式："
           "① OpenFlow 1.5（OVS 支持 1.0–1.5，默认全集）：" 
           "ovn-controller 用 `rconn` 连 `br-int.mgmt`（unix socket），"
           "所有 flow_mod 打包成 OFPBF_ORDERED|OFPBF_ATOMIC 的 bundle，一条 bundle 里装几十条 flow_mod，"
           "最后跟一个 barrier 请求；OVS 侧 onf 帧从 `ofproto_run → connmgr_run → ofconn_run → handle_openflow` 交到 `handle_flow_mod`，"
           "用的是 `ofputil_decode_flow_mod`。"
           "② OVSDB 管理协议 = JSON-RPC over unix/tcp/ssl，规范是 RFC 7047；"
           "方法名是 `transact`/`monitor_cond`/`monitor_cond_since`/`lock`/`steal`/`assert`，"
           "服务端入口 `ovsdb_jsonrpc_server_run`，客户端是 `jsonrpc_session_send`。"
           "③ CNI 协议：本机 daemon 在 `/run/openvswitch/kube-ovn-daemon.sock` 上跑 go-restful HTTP 服务，"
           "路由是 `POST /api/v1/add`、`/del`、`/commit`、`/watch`、`/wait-interface-installed`、`/watch-interface`、`GET /health`；"
           "请求体是 `CniRequest`，响应里带 `CNIPlan`（要做什么）与 `CNIExecutionResult`（做完了没）。"
           "④ 准入 Webhook：controller-runtime 起的 HTTPS 服务（默认 8443，路径 `/validating`），"
           "把所有 CRD 与 Pod/Service/Deployment 等对象的 CREATE/UPDATE/DELETE 请求按 GVK 分发给 `createHooks/updateHooks/deleteHooks` 三张 map。",
    "purpose": [
        ("t", "为什么 OVN 到 OVS 用 OpenFlow，而不用 OVSDB 直写流表"),
        ("x", "因为 OpenFlow 是「每包怎么处理」的通用语言，OVS 已经把它实现得又好又快；"
              "而 OVSDB 的流表（Flow_Table）只是一个配置入口，粒度到表，不是到每一条规则。"
              "OpenFlow 的 flow_mod 能一条条装、能带 match/priority/actions/cookie、能用 bundle 原子提交、"
              "能用 barrier 确认，这些是「每台机器各有各的流表」必须的能力。"
              "而 OVSDB 那套（连接、队列、网桥）是「机器级配置」，两者分工清楚。"),
        ("t", "为什么 CNI 一定要拆成「插件 → 本机 daemon」而不是插件自己干"),
        ("x", "因为 CNI 插件是 kubelet 临时拉起的短命进程，跑在容器里、权限有限、没有长期状态；"
              "而配网要查 Pod 的 annotation、要读 OVSDB、要建 veth、要等 OVN 把端口绑好——"
              "这些都需要长期运行的缓存、OVS socket 和特权。"
              "所以插件只做一件事：把请求原样转给本机常驻的 daemon（`cni.go:62` 的 `NewCniServerClient`），"
              "拿回一份「施工单」，然后自己按单施工。"),
        ("t", "为什么还要有 admission webhook，而不能让 controller 兜底"),
        ("x", "因为「静态 IP 冲突」这种事必须在对象入库前就拒绝；"
              "等 controller 看到了再改，Pod 已经被调度、已经拿了这个 IP，"
              "两个 Pod 同 IP 的窗口期足够造成事故。"
              "Webhook 是 K8s 留下的唯一「写前拦截」口子，它挡的是「本来就不该被创建的请求」。"),
    ],
    "files": [
        ("ovs:ofproto/ofproto.c:handle_openflow", "OVS 收到一个 OpenFlow 消息的总入口。先 ofptype_decode 判类型，再分发给 handle_single_part_openflow。"),
        ("ovs:ofproto/ofproto.c:handle_single_part_openflow", "按 ofptype 的 switch 分发：PACKET_OUT → handle_packet_out，FLOW_MOD → handle_flow_mod，features 等各自处理。"),
        ("ovs:ofproto/ofproto.c:handle_flow_mod", "把 ofp_header 解码成 ofputil_flow_mod，再调 handle_flow_mod__ 走增删改。"),
        ("ovs:lib/ofp-flow.c:ofputil_decode_flow_mod", "OpenFlow wire 格式 → 内存结构（match 用 minimatch，actions 用 ofpacts）。"),
        ("ovs:lib/ofp-flow.c:ofputil_encode_flow_mod", "反向：内存结构 → wire。OVN 的 ofctrl 就是调它（经 encode_flow_mod 包一层，固定 OFPUTIL_P_OF15_OXM）。"),
        ("ovs:vswitchd/bridge.c:bridge_configure_remotes", "从 OVSDB 的 Controller 表读出控制器目标，转成 ofproto_controller 交给 ofproto_set_controllers。"),
        ("ovs:ovsdb/jsonrpc-server.c:ovsdb_jsonrpc_server_run", "OVSDB 服务端的读请求循环：解析 JSON-RPC、按方法分发、回 reply。"),
        ("ovs:lib/jsonrpc.c:jsonrpc_session_send", "客户端侧发 JSON-RPC 请求；带重连与重试的 session 封装。"),
        ("ovn:controller/ofctrl.c:ofctrl_put", "把内存里的 desired flow 与已安装的 installed flow 比出差异，打包成 bundle 发出去。"),
        ("ovn:controller/ofctrl.c:encode_flow_mod", "调 ofputil_encode_flow_mod(fm, OFPUTIL_P_OF15_OXM)，固定用 OpenFlow 1.5 的 OXM 编码。"),
        ("ovn:controller/ofctrl.c:add_flow_mod", "把一条 flow_mod 塞进 bundle_add 消息，超 65535 字节就拒绝（返回 false）。"),
        ("ovn:controller/ofctrl.c:ofctrl_run", "维护到 OVS 的 rconn 连接与状态机：S_NEW → 请求 TLV → 改 TLV → 清流表 → 开始更新。"),
        ("ovn:controller/pinctrl.c:pinctrl_recv", "独立线程收 OVS 发来的 packet-in（arp/nd/ra/bfd 等），回 packet-out。"),
        ("ovn:controller/lflow.c:lflow_parse_actions", "把 SB 里 Logical_Flow 的 actions 字符串（如 `next;`、`arp { eth.dst = ...; };`）解析成 ovnact 数组，再 encode 成 ofpacts。"),
        ("ovn:lib/actions.c:ovnacts_parse_string", "OVN 动作语言的解析器；支持嵌套、括号作用域。"),
        ("kube-ovn:pkg/request/cniserver.go:CniRequest", "CNI 请求体：pod_name/namespace/uid、container_id、net_ns、if_name、provider、routes、dns、dpdk 相关字段、prepare_only、plan、execution。"),
        ("kube-ovn:pkg/request/cniserver.go:CNIPlan", "一份「施工单」：容器侧、主机侧、OVS 侧各要做什么，由 daemon 算好、插件只照做。"),
        ("kube-ovn:pkg/daemon/server.go:createHandler", "注册 7 条路由：add、del、commit、watch、wait-interface-installed、watch-interface、health。"),
        ("kube-ovn:pkg/daemon/server.go:RunCNIServer", "在 unix listener 上起 http.Server，handler 是 createHandler。"),
        ("kube-ovn:cmd/webhook/server.go:CmdMain", "webhook 进程入口：新 webhook server（8443，证书在 /tmp/k8s-webhook-server/serving-certs），注册 /validating。"),
        ("kube-ovn:pkg/webhook/webhook.go:Handle", "准入总入口：按 operation 找 createHooks/updateHooks/deleteHooks 里对应 GVK 的 handler，找不到就 Allowed(\"bypass\")。"),
        ("kube-ovn:pkg/webhook/webhook.go:NewValidatingHook", "初始化三张 map：Deployment/StatefulSet/DaemonSet/CronJob/Job/Pod/Service + Subnet/VPC/IP/Vip + NatGateway/EgressGateway + 各 iptablesEIP/SNAT/DNAT/FIP + ovnEIP/FIP/SNAT/DNAT。"),
        ("kube-ovn:pkg/webhook/static_ip.go:PodCreateHook", "只看带 ip_pool 或 static_ip 注解的 Pod；带 KubeVirt live-migration 注解的直接放过；其余走 validateIP。"),
        ("kube-ovn:pkg/webhook/static_ip.go:validateIP", "先 ValidatePodNetwork（注解格式），再 List 出全量 IP 缓存查冲突，冲突 Denied、正常 Allowed。"),
    ],
    "params": [
        ("controller-queue-size", "100（上限 512）",
         'ovs:vswitchd/vswitch.xml::#key="controller-queue-size"',
         "待发给 OpenFlow 控制器的 packet-in 队列长度。调大能吸收 flow 新建潮，代价是延迟。"),
        ("protocols", "空 → 默认 1.0–1.5 全开",
         'ovs:vswitchd/vswitch.xml::#name="protocols"',
         "桥允许协商的 OpenFlow 版本。空 = 全开；设了之后，不在列表里的控制器连接会被拒。"),
        ("port", "8443",
         "kube-ovn:cmd/webhook/server.go:43",
         "Kube-OVN admission webhook 的 HTTPS 监听端口。证书目录固定是 /tmp/k8s-webhook-server/serving-certs。"),
        ("bind-socket", "/run/openvswitch/kube-ovn-daemon.sock",
         "kube-ovn:pkg/daemon/config_linux.go:11",
         "CNI server 监听的 unix socket 路径。CNI 插件的 serverSocket 配置必须和它一致。"),
        ("n-threads", "1（默认 1 个编译线程，上限 OVN_MAX_SUPPORTED_THREADS）",
         'ovn:northd/ovn-northd.c::#"n-threads"',
         "ovn-northd 并行编译逻辑流表的线程数。小于 1 被钳成 1，大于上限被钳成上限。"),
    ],
    "flow": [
        "① northd 把编译好的 Logical_Flow 写进 SB，同时把 SB_Global.nb_cfg 加一。",
        "② ovn-controller 的 SB IDL 收到通知，lflow_run（`controller/lflow.c:2092`）把变化的 Logical_Flow 重新翻译：match → minimatch，actions → ovnacts_parse_string → ovnacts_encode 成 ofpacts。",
        "③ 翻译结果放进 desired flow table；ofctrl_put（`ofctrl.c:2756`）拿 desired 与 installed 两表比出新增/删除/修改三类差异。",
        "④ 每条差异 encode_flow_mod（固定 OFPUTIL_P_OF15_OXM）→ add_flow_mod 塞进一个 OFPBF_ORDERED|OFPBF_ATOMIC 的 bundle。",
        "⑤ bundle 末尾跟一条 barrier 请求。发完之后，barrier 的 reply 回来，ofctrl 才把 Chassis.nb_cfg 推进到 req_cfg（`store_nb_cfg`）。",
        "⑥ OVS 侧：ofproto_run → connmgr_run → ofconn_run 从 rconn 收消息，handle_openflow 判出 OFPTYPE_FLOW_MOD，交 handle_flow_mod 解码。",
        "⑦ 解码出来的 ofputil_flow_mod 交给 handle_flow_mod__；它只改 OVS 的用户态流表（ofproto 里的 rule），不写 kernel datapath。",
        "⑧ 真正的 datapath 流表要等首包 missing 触发 upcall、用户态 xlate_actions 算完，才由 flow_put 写进去。",
        "⑨ 另一路：pinctrl 独立线程收 OVS 的 packet-in（ARP/ND/RA/BFD），自己构造并回 packet-out；它和 ofctrl 用的是两个不同的 rconn。",
        "⑩ Kube-OVN 侧：kubelet 调 CNI 插件 → cmdAdd 连 /run/openvswitch/kube-ovn-daemon.sock → POST /api/v1/add（prepare_only=true）→ daemon 返回 CNIPlan → 插件执行 → POST /commit 回报结果。",
        "⑪ K8s API Server 侧：带静态 IP 的 Pod 在入库前被 /validating 拦下，PodCreateHook → validateIP 查冲突；冲突 Denied，没冲突 Allowed。",
    ],
    "why": [
        ("t", "为什么 OVN 的 flow_mod 要装进 bundle 而不是一条条发"),
        ("x", "因为一组 Logical_Flow 的更新往往是「一组一起生效」才语义正确："
              "删一条旧流、加一条新流，中间有窗口期就可能会误丢包或误放行。"
              "OFPBF_ATOMIC 让这一组消息要么全部生效要么全部不生效，"
              "OFPBF_ORDERED 保证它们按队列顺序被处理。"
              "如果一条条单独发，中间任何一个 packet-in 都可能读到半旧半新的流表。"),
        ("t", "为什么 ofctrl_put 不每次都重发全量流表"),
        ("x", "因为全量几千条 flow_mod 每次发是 O(n)；"
              "而且 OVS 侧每收一条 flow_mod 都要做一次 rule 查表、替换、内存分配。"
              "所以 ofctrl 维护两张表：desired（northd 算出来的）与 installed（已经在 OVS 里的），"
              "只发差异。第一次连接时是 `S_CLEAR_FLOWS`（删全表）再重装，那是唯一一次全量。"),
        ("t", "为什么 CNI 协议要额外有 prepare/commit 两阶段"),
        ("x", "因为「分配 IP 与建端口」是有副作用的：如果插件执行失败（比如 veth 建不起来），"
              "端口已经建了、IP 已经占了，不清理就是泄漏。"
              "拆成 prepare（daemon 算、不改世界）+ 执行（插件干）+ commit（告诉 daemon 成功）"
              "就能让 daemon 在收到 commit 之前不提交状态，收到失败时可以回滚。"
              "`CNIExecutionResult` 这个结构体就是回执。"),
    ],
    "pitfalls": [
        ("以为 OpenFlow 1.3 是 OVS 默认唯一版本",
         "OVS 默认 1.0 到 1.5 全开（`OFPUTIL_SUPPORTED_VERSIONS`），具体用哪个由连接协商决定；"
         "而 OVN 的 ofctrl 是硬编码只走 OpenFlow 1.5（`1 << OFP15_VERSION`）。"
         "所以「ovn-controller 连不上 OVS」时先查 OVS 的 protocols 里有没有 1.5。",
         "ovs:include/openvswitch/ofp-protocol.h:150"),
        ("以为 bundle 超 64KB 会自动拆包",
         "不会。`add_flow_mod` 会直接返回 false，调用方记日志并跳过这条流。"
         "group_mod 那种大消息有拆桶逻辑，但 flow_mod 没有。",
         "ovn:controller/ofctrl.c:add_flow_mod"),
        ("以为 packet-in 也走 ofctrl 的 rconn",
         "不是。pinctrl 有自己单独的 rconn 和一个独立线程（`pinctrl_init` 里 `ovs_thread_create(\"ovn_pinctrl\", ...)`），"
         "专收 ARP/ND/RA/BFD 与其他 packet-in。"
         "所以「ovn-controller 到底是不是单线程」的准确答案是：主循环单线程，但另有 pinctrl 与 statctrl 两个辅助线程。",
         "ovn:controller/pinctrl.c:pinctrl_recv"),
        ("以为 webhook 是「所有请求都经过」",
         "不是。`Handle` 先看 operation，再看 GVK 在不在 map 里；不在的直接 `Allowed(\"bypass\")`。"
         "比如带 ip_pool 注解的 Pod 才进 PodCreateHook；不带注解的普通 Pod 连 hook 都不会触发。",
         "kube-ovn:pkg/webhook/webhook.go:Handle"),
        ("以为 CNI 插件自己算 IP",
         "不算。插件只把请求转给本机 daemon（`cni.go:62`），daemon 在 `handleAdd` 里读 annotation、查 subnet、"
         "返回一份 CNIPlan。插件干的是按单执行（建 veth、配地址、接 OVS）。",
         "kube-ovn:cmd/cni/cni.go:cmdAdd"),
    ],
})

# ---------------------------------------------------------------- 模块 5
MODULES.append({
    "id": "m5",
    "nav": "底层执行引擎",
    "tag": "ENGINE",
    "title": "三个翻译官：从规则到动作、从意图到流表、从请求到网卡",
    "lead": "前面讲的是「数据长什么样、走哪条路」。这一节讲真正干活的那部分代码："
            "OVS 的翻译器（xlate）把 OpenFlow 的 match/actions 翻译成「对包做哪些动作」，"
            "OVN 的编译器（northd）把逻辑对象编译成 Logical_Flow，"
            "Kube-OVN 的执行器把一份 CNIPlan 变成 veth、IP 地址、路由和 OVS 端口。"
            "三个引擎的共同点：它们都不做判断，只做转换——判断早就被上层做完了。",
    "analogy": "把这三层想成盖房子。northd 是设计院：把「这里要住人、那里要过车」这种需求"
               "（NB 的逻辑对象）画成施工图（Logical_Flow）。"
               "ovn-controller 是现场施工员：拿到施工图，翻译成本地能执行的工序单（OpenFlow）。"
               "OVS 的 xlate 是工人：对着每一块砖（每个包）决定「锯掉多少、打个孔、从哪个门搬出去」"
               "（datapath actions）。Kube-OVN 是工程队：它不做设计，只是按单干活——"
               "拉线（veth）、挂牌（IP/ MAC）、接进楼里（OVS 端口）。",
    "def": "三个引擎各自的输入输出："
           "① OVS xlate（`ofproto/ofproto-dpif-xlate.c`）：输入是 `struct flow`（包头）+ `ofproto`（流表版本）+ `ofp_in_port`，"
           "输出是 `struct xlate_out`（`odp_actions`：datapath 动作数组；`slow`：是否需要慢速路径；`wc`：通配掩码）。"
           "入口 `xlate_actions`，内部 `do_xlate_actions` 逐条遍历 ofpacts，`xlate_table_action` 做 goto_table 递归。"
           "② northd 编译器（`northd/northd.c`）：输入是 NB 的逻辑交换机、逻辑路由器、ACL、NAT、QoS 等；"
           "输出是 SB 的 `Logical_Flow` 表。主入口 `inc_proc_northd_run` → engine 节点 `en_northd_run` → `build_lflows`；"
           "并行部分是 `build_lflows_thread` + `run_update_worker_pool`（worker pool 线程数 = `n-threads`）。"
           "③ Kube-OVN 执行器：输入是 `CNIPlan`（daemon 算出来的施工单），"
           "输出是三层副作用——容器 netns 里的接口与路由、主机上的 veth 端口、OVS/OVN 里的端口绑定。"
           "入口 `pkg/cni/executor.go:AddContext` → `execution_linux.go:configureContainerNic` → `configureNic` → `setupVethPair`。",
    "purpose": [
        ("t", "为什么 OVS 要有个「翻译器」而不是直接让规则决定一切"),
        ("x", "因为同一条 OpenFlow 规则对不同包会产生完全不同的动作："
              "`output:2` 在 VLAN 场景下要加 tag、在 tunnel 场景下要封 Geneve、在 bond 场景下要选成员口。"
              "这些都要看包当时的状态才能定。xlate 就是那个「把规则 + 包 → 具体动作」的函数。"
              "它输出的动作不是 OpenFlow 动作，而是 datapath 动作（如 `netlink` 的 `ODP_ACTION_ATTR_OUTPUT`），"
              "也就是内核能直接照着做的东西。"),
        ("t", "为什么 northd 要把「逻辑流表生成」做成可并行的"),
        ("x", "因为它是整个 OVN 最重的一步：一个中等规模的集群，NB 里有几百台逻辑交换机、几千条 ACL，"
              "每条 ACL 展开成多条 Logical_Flow，全量重编译一次要生成几万条流表。"
              "而逻辑流表是按 datapath 互相独立的：交换机 A 的流表和交换机 B 的流表互不影响，"
              "所以可以按 datapath 分片，多线程并行生成，最后 `lflow_table_sync_to_sb` 做合并与差异下发。"
              "`n-threads` 这个参数就是给这一步用的。"),
        ("t", "为什么 Kube-OVN 要把「算」和「做」拆成两步"),
        ("x", "因为「算」是读逻辑的、可重试的、没有副作用的；「做」是改内核的、不可回退的。"
              "把「算」放在常驻的 daemon（有缓存、知道集群状态），把「做」放在插件（跑在容器里、只有一次机会），"
              "中间用一份 `CNIPlan` 传递。这样插件死了、重启了，照单重做就行；"
              "而 daemon 可以因为幂等而随时重算。"),
    ],
    "files": [
        ("ovs:ofproto/ofproto-dpif-xlate.c:xlate_actions", "翻译总入口：输入 flow + ofproto，输出 xlate_out（odp_actions / slow / wc）。"),
        ("ovs:ofproto/ofproto-dpif-xlate.c:do_xlate_actions", "逐条遍历 ofpacts 的循环；每个 ofpact 一个 case，越走越洋。"),
        ("ovs:ofproto/ofproto-dpif-xlate.c:xlate_table_action", "遇到 goto_table 时递归进入下一张表，逐条匹配 cls_rule。这是 OpenFlow 流水线的实现。"),
        ("ovs:ofproto/ofproto-dpif-xlate.c:compose_conntrack_action", "CT 动作的翻译：把 `ct(...)` 还原成 conntrack_execute 的入参，并生成 recirculate 上下文。"),
        ("ovs:ofproto/ofproto-dpif-xlate.c:finish_freezing", "翻译结束时冻结 recirculation 状态，让后续 recirc 能复用这次的翻译结果。"),
        ("ovs:ofproto/ofproto-dpif-upcall.c:should_install_flow", "判断这个 upcall 要不要装进 datapath：不是 MISS 不装、recirc 没引用不装、流表满不装（对比 flow_limit）。"),
        ("ovs:ofproto/ofproto-dpif-upcall.c:upcall_xlate", "对一个 upcall 调用 xlate_actions；把结果放进 upcall->xout。"),
        ("ovs:ofproto/ofproto-dpif-upcall.c:handle_upcalls", "批量处理 upcall：对每个 upcall 生成 ukey_install（写流表）与 DPIF_OP_EXECUTE（转发首包），一次 dpif_operate 提交。"),
        ("ovs:ofproto/ofproto-dpif-upcall.c:revalidate", "revalidator 的每轮工作：dump 一遍 datapath 流表，对每条做 revalidate，删掉已失效的。"),
        ("ovs:ofproto/ofproto-dpif-upcall.c:udpif_upcall_handler", "每个 handler 线程的主循环：从 upcall 队列取包、批量 xlate、批量提交。"),
        ("ovs:ofproto/ofproto-dpif-upcall.c:udpif_revalidator", "revalidator 线程主循环：leader 负责发起一轮 dump，所有 revalidator 在 barrier 处会合后各自处理。"),
        ("ovs:lib/dpif.c:dpif_flow_put", "datapath 抽象层的 flow_put：交给 dpif class 的 flow_put（netlink 或 netdev）。"),
        ("ovs:lib/dpif.c:dpif_operate", "批量操作入口：多个 flow_put/execute 一次调用，netlink 侧会合并成一次 netlink 消息。"),
        ("ovs:lib/conntrack.c:conntrack_execute", "用户态 conntrack 的执行入口（`ct(...)` 动作最终落到这里）。"),
        ("ovn:northd/northd.c:build_lflows", "northd 生成全部 Logical_Flow 的入口：先 build_lswitch，再 build_lrouter，最后收尾。"),
        ("ovn:northd/northd.c:build_lflows_thread", "worker pool 的工作线程函数：按分片处理 datapath，调 build_lswitch_and_lrouter_iterate_by_ls。"),
        ("ovn:northd/northd.c:run_update_worker_pool", "按 n-threads 增删 worker 线程（`update_worker_pool`）。"),
        ("ovn:northd/northd.c:build_lswitch_and_lrouter_iterate_by_ls", "单个逻辑交换机的流表生成主函数：安全、ACL、DHCP、DNS、LB、QoS 都在这。"),
        ("ovn:northd/northd.c:build_qos", "QoS 相关的流表生成：给匹配的流量打上 meter 或 set mark。"),
        ("ovn:northd/lflow-mgr.c:lflow_table_add_lflow", "往内存 lflow table 里加一条流表（`ovn_lflow_add` 宏最终展开到它）。"),
        ("ovn:northd/lflow-mgr.c:lflow_table_sync_to_sb", "把内存 lflow 表同步到 SB：新增、更新、删除三路比较。"),
        ("ovn:controller/lflow.c:lflow_run", "ovn-controller 的翻译入口：add_logical_flows + neighbor + lb_hairpin + fdb + port_sec 五路。"),
        ("ovn:controller/lflow.c:lflow_parse_actions", "解析 Logical_Flow 的 actions 字符串成 ovnact 再 encode 成 ofpacts。"),
        ("kube-ovn:pkg/cni/executor.go:AddContext", "CNI 执行器的总调度：校验 plan → 配置容器网卡 → 配主机侧 → 写结果，失败则 rollbackConfiguredPlan。"),
        ("kube-ovn:pkg/cni/execution_linux.go:configureContainerNic", "容器侧：在 netns 里配 IP、路由、MAC、MTU、网关检查。"),
        ("kube-ovn:pkg/cni/execution_linux.go:configureNic", "按 nicType 分发：veth / sriov / dpdk / 普通。"),
        ("kube-ovn:pkg/cni/execution_linux.go:configureLink", "把 IP、MAC、MTU 设到一个 link 上；可选 IPv4 冲突探测与 IPv6 DAD。"),
        ("kube-ovn:pkg/cni/execution_linux.go:setupVethPair", "建 veth 对：容器里叫 eth0（或 ifName），主机侧叫个随机名。"),
        ("kube-ovn:pkg/cni/execution_linux.go:setupSriovInterface", "SR-IOV 分支：把 VF 改成 vfio-pci 或留在 netns 里给容器。"),
        ("kube-ovn:pkg/daemon/ovs_linux.go:configureNic", "daemon 侧的配网（旧路径，仍在用）：把主机侧 veth 接进 OVS 网桥并设端口配置。"),
        ("kube-ovn:pkg/daemon/ovs_linux.go:deleteNic", "daemon 侧删网卡：断 OVS 端口、删 veth。"),
        ("kube-ovn:pkg/controller/controller.go:1997", "Kube-OVN 的 runWorker：每个 workqueue 一个 goroutine，失败就 rate-limit 重入队。"),
        ("kube-ovn:pkg/controller/pod.go:handlePod", "pod 的 reconcile 主函数：分配子网、建逻辑端口、改路由。"),
    ],
    "params": [
        ("hw-offload", "false（默认关闭；改它要重启 daemon）",
         'ovs:vswitchd/vswitch.xml::#key="hw-offload"',
         "打开 netdev flow offload：把流表卸载到网卡硬件（如 mlx5）。不开就全走软件。"),
        ("tc-policy", "空（等价 none）",
         'ovs:vswitchd/vswitch.xml::#key="tc-policy"',
         "硬件卸载时的流表策略：none=软件+硬件都装，skip_sw=只装硬件，skip_hw=只走软件。"),
        ("emc-insert-inv-prob", "100（即 1% 的命中流会插入 EMC）",
         'ovs:vswitchd/vswitch.xml::#key="emc-insert-inv-prob"',
         "「每 1/N 条新流插一条进 EMC」的 N。默认 100，也就是 1%。调成 1 = 全插，内存吃满。"),
        ("dpdk-init", "false / try / true 三档",
         'ovs:vswitchd/vswitch.xml::#key="dpdk-init"',
         "是否初始化 DPDK。try=有编译支持就启、没有就退回；true=没有就报错退出。"),
        ("pmd-perf-metrics", "false",
         'ovs:vswitchd/vswitch.xml::#key="pmd-perf-metrics"',
         "打开 PMD 性能指标采集（`ovs-appctl dpif-netdev/pmd-perf-show` 才有数据）。文档说会带来约 1% 的性能损耗。"),
        ("flow_limit_snippet", "见源码：`udpif_get_n_flows(udpif) >= flow_limit` 就拒绝安装",
         "ovs:ofproto/ofproto-dpif-upcall.c:should_install_flow",
         "datapath 流表条数的硬上限检查点。超出后新流不再安装，每个包都要走 upcall（慢速路径）。"),
        ("n-threads", "1（并行关闭）",
         'ovn:northd/ovn-northd.c::#"n-threads"',
         "northd 编译逻辑流表的并行线程数。文档写明有效范围是 [2-256]：给 1 就是关掉并行（默认行为）；"
         "小于 1 会被钳到 1 并打 warning；大于 256 会被钳到 256 并打 warning。"
         "它只影响「生成 lflow」这一步，写 SB 仍然是单线程。"),
        ("mtu", "0（从所选网卡推导）",
         'kube-ovn:pkg/daemon/config.go::#"mtu"',
         "Pod 网卡的 MTU。设成 0 时按网络类型与 IP 族从所选网卡推导。"
         "跨主机隧道有额外封装头，MTU 不对的表现是「大包通、小包通、ping 通但传输卡」——排障时很容易漏。"),
        ("pod-nic-type", "veth-pair",
         'kube-ovn:pkg/controller/config.go::#"pod-nic-type"',
         "Pod 网卡的实现类型。它决定 CNI 执行器走哪条分支（veth / sriov / dpdk），"
         "也决定宿主机侧要不要把口塞进 OVS 网桥。改它等于换了执行引擎，不是改个配置项那么轻。"),
    ],
    "flow": [
        "① 一个包进入内核 datapath，没命中流表 → 触发 upcall（携带包的前 N 字节与 key）。",
        "② 用户态 handler 线程从 upcall 队列取出，调 upcall_xlate → xlate_actions。",
        "③ xlate_actions 初始化 xlate_ctx：flow、ofproto 的流表版本（tables_version）、入口 ofport、包本身；然后 do_xlate_actions 遍历 ofpacts。",
        "④ 遇到 goto_table 就 xlate_table_action 递归进下一张表；遇到 ct(...) 就 compose_conntrack_action，生成 conntrack_execute 的参数与 recirculate 上下文。",
        "⑤ 翻译完成得到 odp_actions 与 slow 标记。handle_upcalls 对满足 should_install_flow 的 upcall 生成 ukey_install + DPIF_OP_EXECUTE，一次 dpif_operate 提交。",
        "⑥ dpif_flow_put 经 dpif class 落到具体实现：内核走 dpif-netlink（netlink 消息），用户态走 dpif-netdev 的 dp_netdev_flow_add。",
        "⑦ 后续同样的包直接在内核流表命中，不再 upcall。",
        "⑧ 另一边：revalidator 线程每隔一段时间 dump 一遍流表、调 revalidate，删掉已失效的（比如流表被改了），并把统计写回。",
        "⑨ OVN 侧：northd 的 engine 节点 en_northd_run → build_lflows → 按 datapath 分片 → build_lflows_thread（worker pool）→ lflow_table_add_lflow → lflow_table_sync_to_sb。",
        "⑩ ovn-controller 侧：lflow_run 把 SB 的 Logical_Flow 翻成 ovnact → ofpact → ofctrl_add_flow 进 desired table。",
        "⑪ Kube-OVN 侧：controller 的 workqueue worker 跑 handlePod；CNI 路径上 executor 的 Add → configureContainerNic → configureNic → setupVethPair。",
    ],
    "why": [
        ("t", "为什么 xlate 的结果要带一个 slow 标记"),
        ("x", "因为「翻译出来的动作」分两类：一类是内核能直接做的（output、set_field、load、push/pop vlan），"
              "另一类内核做不了，必须回到用户态（controller、ct、sample、recirculate 的某些形式）。"
              "slow 标记就是「这条流每次都要走慢速路径」的意思，"
              "它会影响 `should_install_flow` 的判断（部分 slow 流不会被安装到 datapath）。"),
        ("t", "为什么 revalidator 要存在，不能一装了事"),
        ("x", "因为 datapath 的流表是「翻译结果」，而翻译的输入会变："
              "OpenFlow 规则改了（tables_version 变了）、tunnel 配置变了、SKB mark 语义变了……"
              "一旦输入变了，旧翻译就错了。revalidator 定期把所有 datapath 流重新翻译一遍，"
              "对不上就删掉重装，并顺便把统计写回。它不负责「新增」，只管「校准」。"),
        ("t", "为什么 northd 要用 worker pool 而不是一次性开一堆线程"),
        ("x", "因为编译是「批量的一次性任务」，不需要「每个线程常驻等任务」这种结构。"
              "`worker_pool` 的模型是：一次 `ovn_run_pool` 调用把任务摊给固定数量的线程，"
              "跑完就停在那里等下一轮，线程数由 `n-threads` 控制。"
              "这与 ovs-vswitchd 的 handler 线程是两种不同的架构：后者是常驻消费队列。"),
    ],
    "pitfalls": [
        ("以为 upcall 会立即安装新流",
         "不是每次都装。`should_install_flow` 有四个条件：必须是 MISS、recirc 要有引用、流表不能超限、"
         "（对 slow 类）只有特定类型才装。所以看到「upcall 一直涨但流表没涨」，先查 flow_limit 与 recirc。",
         "ovs:ofproto/ofproto-dpif-upcall.c:should_install_flow"),
        ("以为 ovn-northd 的 `ovn_lflow_add` 是函数",
         "它是宏（`northd/lflow-mgr.h:119`），展开成 `lflow_table_add_lflow(&(struct lflow_table_add_args){...})`。"
         "所以你在 `northd.c` 里 grep 不到它的定义，也断不到它的点——要断就断 `lflow_table_add_lflow`。",
         "ovn:northd/lflow-mgr.h::#define ovn_lflow_add"),
        ("以为 CT 动作在 xlate 阶段就把包处理了",
         "不是。xlate 只是生成动作参数；真正执行 conntrack 是在 datapath 执行阶段（或用户态 datapath 的 conntrack_execute）。"
         "xlate 阶段的 `ct(...)` 处理会生成一个 recirculate 上下文，包按那个上下文再次进入流水线。",
         "ovs:ofproto/ofproto-dpif-xlate.c:compose_conntrack_action"),
        ("以为 CNIPlan 可以在插件里改",
         "不能。`executor.go:validateCNIPlan` 会检查 plan 的一致性；插件只是「照单执行」。"
         "要改分配结果，得让 daemon 重算（比如 `POST /add` 带 prepare_only，或直接改 Pod annotation 让 controller 重算）。",
         "kube-ovn:pkg/cni/executor.go:AddContext"),
        ("以为 Kube-OVN 的 reconcile 是同步调用的",
         "不是。Kube-OVN 用 workqueue 异步：事件到来 → enqueueAddPod → 队列 → 每个 queue 一个 goroutine（runWorker）。"
         "所以「创建 Pod 后网卡没配好」多半不是失败，而是队列还没消费到它。",
         "kube-ovn:pkg/controller/controller.go:1997"),
    ],
})

# ---------------------------------------------------------------- 模块 6
MODULES.append({
    "id": "m6",
    "nav": "高性能与加速",
    "tag": "FASTPATH",
    "title": "五条快路：内核缓存、用户态查表、硬件卸载、逻辑流表缓存、旁路 hook",
    "lead": "「高性能」不是一句形容词，它在这三个仓库里对应五处具体的机制："
            "① OVS 内核 datapath 的流表缓存（首包 upcall、后续包命中）——这条已经在模块 2、5 讲过；"
            "② 用户态 datapath 的三级查表（EMC 精确匹配 → SMC 签名匹配 → dpcls 掩码匹配）；"
            "③ 把流表卸载到网卡硬件（tc flower / DPDK rte_flow）；"
            "④ OVN 控制面的逻辑流表缓存——把「一条 Logical_Flow 的 match 字符串 → OpenFlow 匹配项」这个解析结果缓存起来，"
            "免得每次 SB 变更都把上万条流重新解析一遍；"
            "⑤ Kube-OVN 的内核模块 fastpath——在 netfilter 的 hook 上直接放行 Geneve/STT 流量。"
            "这一节逐条说清「快在哪、靠什么代码、什么情况下反而不该开」。",
    "analogy": "把这五条想成进小区："
               "① 流表缓存 = 保安记性：第一次见你要查登记本（upcall），记住之后你每天进他都不再看本子了。"
               "② 用户在查表 = 一个快递站的分拣："
               "EMC 是「一眼认出的老客户」（hash 直接对，一次内存访问）；"
               "SMC 是「先看姓什么、再看名字」（只比对签名，便宜，可能误中）；"
               "dpcls 是「翻分类手册逐条比对」（子表按掩码分好，最准但也最贵）。"
               "③ 硬件卸载 = 把门禁搬到闸机芯片里：进门这一下完全不用保安（CPU）出手。"
               "④ 逻辑流表缓存 = 物业把「哪条规则对应哪几个门」的对照表贴在墙上："
               "规则没变就不用每次重新对照一遍，直接照表执行。"
               "⑤ fastpath = 在小区门口竖个牌子「送货车免检」：不等安检（netfilter）排完队就直接放。",
    "def": "五条路径的具体机制（都来自源码）："
           "① 内核缓存：`dpif-netlink` 把流表交给 `openvswitch` 内核模块；datapath 命中就直接执行 actions，"
           "不命中则 `upcall` 到用户态（`connmgr` 的 upcall 队列 → handler 线程）。"
           "② 用户态 datapath（DPDK 或非 DPDK 的 `dpif-netdev`）："
           "`pmd_thread_main` 循环调 `dp_netdev_process_rxq_port` → `dp_netdev_input__` → `dfc_processing`；"
           "`dfc_processing` 先试 `emc_lookup`（`dpif-netdev-dfc.h:151`，环形容器的精确匹配），"
           "未中再 `dp_netdev_input__` 里 `fast_path_processing` → `smc_lookup_*`（签名缓存，`smc_entry_get:2473`），"
           "最后 `dpcls_lookup:9390`（`dpcls_subtable_lookup_generic:258` 或编译期生成的专门函数）。"
           "③ 硬件卸载：`hw-offload=true` + `tc-policy`，"
           "tc 路线走 `lib/tc.c`（`tc_add_del_qdisc:279`、`tc_replace_flower:3967`、`nl_parse_flower_eth:532`、`nl_parse_flower_ip:945`），"
           "由 `dpif-offload-tc.c` 的 `tc_offload_*` 把 OVS 的 flow 转成 tc flower 规则；"
           "DPDK 路线走 `rte_flow`（`dpif-offload-dpdk.c` / `dpif-offload-dpdk-netdev.c` 的 `dpdk_netdev_flow_put`）。"
           "④ 逻辑流表缓存：ovn-controller 每次处理 SB 变更都要把 Logical_Flow 的 match 字符串"
           "（`convert_match_to_expr`）解析成表达式、再展开成 OpenFlow 匹配项（`expr_to_matches`）。"
           "`lflow_cache` 把这个结果按 lflow 的 UUID 存起来，分两级："
           "不含 port group / address set 引用的存解析好的表达式树（`LCACHE_T_EXPR`），"
           "完全不含引用的直接存展开后的 matches（`LCACHE_T_MATCHES`），后者连 `expr_clone` 都省了。"
           "命中 `LCACHE_T_MATCHES` 时连 conjunction id 都直接复用（`conj_id_ofs`），不必重新分配。"
           "默认开启；条目数与内存默认都不设上限，由 `memory_trimmer` 按高水位的一半做修剪。"
           "⑤ fastpath：`fastpath/4.x-6.x/kube_ovn_fastpath.c` 的 `hook_func` 注册成 netfilter hook，"
           "匹配到 UDP 6081（Geneve）或 TCP 7471（STT，且不在 LOCAL_IN）时直接 `state->okfn(...)` 并返回 `NF_STOLEN`，"
           "跳过剩下的 netfilter hook。README 说这样大约省 20% 跨节点延迟。",
    "purpose": [
        ("t", "为什么有了内核流表还需要用户态 datapath 的三级查表"),
        ("x", "因为内核流表只能装不多的流量（flow_limit 默认 20 万，而且每条都要 netlink 往返），"
              "而云上大量的短连接会产生海量的不同 flow（每条只有几个包）。"
              "把这些流全塞进内核，光是安装/过期就是灾难。"
              "用户态 datapath 的好处是：没有内核态切换开销、可以批量处理（一次 32 个包）、"
              "可以把流表放在内存里随便扩。它的代价是必须自己做「查表」——"
              "于是才有了 EMC/SMC/dpcls 这三层：用不同的代价换不同的命中率。"),
        ("t", "为什么是「三层缓存」而不是直接上最准的那层"),
        ("x", "因为代价差很多。EMC 是一次 hash 查找（几个 cycle），但它只能存很少的条目（默认几千个）；"
              "SMC 只比对 16 位签名（更省内存，能存更多条目），但会误中，要再查一次 flow 表确认；"
              "dpcls 是「按掩码分到子表，再在子表里逐条比」，最准但最慢。"
              "所以顺序是「越便宜的先试」，平均下来绝大多数包在 EMC 就命中了，"
              "只有少数流走到 dpcls。这就是经典的「用便宜筛子换昂贵筛子」的工程套路。"),
        ("t", "为什么 Kube-OVN 要做个内核模块去绕 netfilter"),
        ("x", "因为 Kube-OVN 的 Pod 网络默认要在容器 netns 里做 DNAT/SNAT/masquerade，"
              "这些规则走在 netfilter 的 hook 上；而 Geneve 隧道封装的流量在宿主机上又要再过一遍 netfilter。"
              "同一个包被两个 netns 的 netfilter 各过一遍，成本不小。"
              "这个模块做的事很窄：只对「隧道口上的 Geneve/STT 包」直接放行，不碰其他流量。"
              "它的「高性能」不是自己更会转发，而是「让不该被检查的别被检查」。"),
        ("t", "为什么控制面也需要缓存——数据面缓存还不够吗"),
        ("x", "因为这是两笔完全不同的开销。数据面缓存省的是「每个包」的一次查表，"
              "控制面缓存省的是「每次 SB 变更」的一次全量解析。"
              "ovn-controller 每收到一批 SB 变更，就要对相关的 Logical_Flow 重跑一遍"
              "「match 字符串 → 表达式树 → OpenFlow 匹配项」——这是个字符串解析加集合运算的过程，"
              "而一个中等规模的集群 Logical_Flow 动辄上万条。"
              "同一批 lflow 在两次 SB 变更之间 match 根本没变，重解析一遍纯属浪费。"
              "所以缓存的键是 lflow 的 UUID（不是流表内容）：只要 UUID 没变、依赖没变，就直接复用上次的解析结果。"),
        ("t", "为什么缓存要分「表达式树」和「matches」两级，而不是只存最终结果"),
        ("x", "因为能不能存最终结果取决于这条 lflow 引用了什么。带 port group / address set / template variable "
              "引用的流，其解析结果依赖别的对象——那些对象一变，缓存就失效了，所以只能存「未展开的表达式树」，"
              "命中后还得 `expr_clone` 再做一次 evaluate + normalize。"
              "完全不含引用的流才可以直接存展开后的 matches，命中时连 clone 都省掉。"
              "源码里 `pg_addr_set_ref` 与 `sset_is_empty(&template_vars_ref)` 这两个判断就是在选「能存哪一级」。"
              "分级不是设计洁癖，是「存得越深越省，但能存的越少」的现实折中。"),
    ],
    "files": [
        ("ovs:lib/dpif-netdev-dfc.h:emc_lookup", "EMC 查找：static inline，按 hash 在环形容器里比 4 段，命中返回 flow。"),
        ("ovs:lib/dpif-netdev-dfc.h:134", "SMC 查找或 EMC 入口附近的 inline 辅助（dfc.h 的 134/143/150 行三个 inline）。"),
        ("ovs:lib/dpif-netdev-dfc.c:dfc_cache_init", "初始化 EMC+SMC 两级缓存：清表、置空。"),
        ("ovs:lib/dpif-netdev.c:pmd_thread_main", "PMD 线程主循环。每轮：收包、处理、发包、可能睡一会（pmd-sleep-max）、周期性优化（每 1024 轮）。"),
        ("ovs:lib/dpif-netdev.c:dp_netdev_process_rxq_port", "从一个 rxq 收一批包（最多 32）然后交给 dp_netdev_input__。"),
        ("ovs:lib/dpif-netdev.c:dp_netdev_input__", "批量输入：先 dfc_processing（EMC），剩的进 fast_path_processing（SMC + dpcls），再按 flow 聚合。"),
        ("ovs:lib/dpif-netdev.c:dfc_processing", "一级查找：先试 offload 命中、simple match、然后 miniflow_extract + hash + emc_lookup。"),
        ("ovs:lib/dpif-netdev.c:smc_entry_get", "SMC 查找：按 hash 找 bucket，比对 16 位签名，得到 flow 索引。"),
        ("ovs:lib/dpif-netdev.c:dpcls_lookup", "最后一级：在 dpcls 的多个子表里批量查，返回每个 key 命中的 rule。"),
        ("ovs:lib/dpif-netdev.c:dp_netdev_flow_add", "往用户态流表加一条流（安装时用）。"),
        ("ovs:lib/dpif-netdev.c:dp_netdev_pmd_try_optimize", "PMD 周期性优化：调整批量/睡眠/负载计数（每 1024 轮）。"),
        ("ovs:lib/dpif-netdev.c:dpif_netdev_run", "用户态 dpif 的 run 入口：处理主线程提交的 flow_put/flow_del 等操作。"),
        ("ovs:lib/dpif-netdev-perf.c:pmd_perf_start_iteration", "PMD 性能计数开始：一轮迭代的 rx/tx/cycles 计数起点。"),
        ("ovs:lib/netdev-dpdk.c:netdev_dpdk_rxq_recv", "DPDK 的 rx：从网卡队列收一批 mbuf，交给上层。"),
        ("ovs:lib/netdev-dpdk.c:netdev_dpdk_eth_tx_burst", "DPDK 的 tx：一批 mbuf 一次打出去。"),
        ("ovs:lib/dpif-netdev-dpcls.c:lookup_impl", "dpcls 子表查找的内部实现：block + 掩码比对。"),
        ("ovs:lib/dpif-netdev-dpcls.c:dpcls_subtable_lookup_generic", "通用（未特化）的子表查找函数；编译期会为常见位宽生成特化版。"),
        ("ovs:lib/tc.c:tc_add_del_qdisc", "给网卡加/删 qdisc（硬件卸载要先把 qdisc 与 block 挂好）。"),
        ("ovs:lib/tc.c:tc_replace_flower", "把一条 flow 写成 tc flower 规则（硬件卸载的 tc 路线）。"),
        ("ovs:lib/tc.c:nl_parse_flower_eth", "从 netlink 的 tc flower 响应里解析以太网字段（卸载后 dump 回来）。"),
        ("ovs:lib/tc.c:nl_parse_flower_ip", "从 tc flower 响应里解析 IP 字段（含 L4 端口）。"),
        ("ovs:lib/dpif-offload.c:32", "dpif-offload 的分发层：enable 时按 provider 找到 tc / dpdk 的 offload 实现。"),
        ("ovn:controller/lflow-cache.c:lflow_cache_enable", "逻辑流表缓存的总开关与参数设置入口。由 ovn-controller 主循环按 Chassis 的 external_ids 调用。"),
        ("ovn:controller/lflow-cache.c:lflow_cache_get", "按 lflow 的 UUID 查缓存，命中返回 lflow_cache_value（类型 + 内容 + conjunction 偏移）。"),
        ("ovn:controller/lflow-cache.c:lflow_cache_add_expr", "存一级：把解析好的表达式树按 UUID 存起来（带引用的流只能存这一级）。"),
        ("ovn:controller/lflow-cache.c:lflow_cache_add_matches", "存二级：直接存展开后的 matches（hmap）+ conjunction id 偏移，命中时连 id 都不用重新分配。"),
        ("ovn:controller/lflow-cache.c:lflow_cache_run", "缓存的周期性入口：只有 memory_trimmer 允许时才触发一次强制修剪。"),
        ("ovn:controller/lflow-cache.c:lflow_cache_get_stats", "把缓存统计打进 ds，喂给 `lflow-cache/show-stats` 这个 unixctl 命令。"),
        ("ovn:controller/lflow-cache.h:lflow_cache_value", "缓存条目的载荷：type 决定存的是 expr 还是 matches，n_conjs / conj_id_ofs 让 matches 命中时复用同一批 conjunction id。"),
        ("ovn:controller/lflow.c::#lflow_cache_get", "实际取用点：lflow.c 翻译每条流时先查缓存，三种命中类型走三条不同的分支。"),
        ("kube-ovn:fastpath/4.x-6.x/kube_ovn_fastpath.c:hook_func", "FastPath 内核模块的 netfilter hook：UDP 6081（Geneve）或 TCP 7471（STT，非 LOCAL_IN）直接放行。"),
        ("kube-ovn:fastpath/4.x-6.x/kube_ovn_fastpath.c:12", "该源文件的第 12 行起是 hook_func 定义。"),
        ("kube-ovn:fastpath/4.x-6.x/kube_ovn_fastpath.c:38", "匹配到 6081/7471 后调 state->okfn(...) 并 return NF_STOLEN 的那一段。"),
        ("kube-ovn:fastpath/README.md:1", "README 原文：「about 20% latency between Pods ... can be reduced」「bypass the unnecessary Netfilter hooks」。"),
    ],
    "params": [
        ("hw-offload", "false（改它要重启 daemon）",
         'ovs:vswitchd/vswitch.xml::#key="hw-offload"',
         "开 netdev flow offload。开了之后 flow 同时装软件与硬件两份（除非 tc-policy=skip_sw）。"),
        ("tc-policy", "空（等价 none）",
         'ovs:vswitchd/vswitch.xml::#key="tc-policy"',
         "none=软件+硬件都装；skip_sw=只装硬件（丢给软件的包会被丢）；skip_hw=只装软件。"),
        ("emc-insert-inv-prob", "100（即 1/100 的概率插入 EMC）",
         'ovs:vswitchd/vswitch.xml::#key="emc-insert-inv-prob"',
         "控制「新流有多大概率进 EMC」。默认 100 表示约 1% 进。调小（如 10）= 更多进 EMC，命中率高但抖动大。"),
        ("pmd-perf-metrics", "false",
         'ovs:vswitchd/vswitch.xml::#key="pmd-perf-metrics"',
         "打开 PMD 性能统计（`ovs-appctl dpif-netdev/pmd-perf-show` 的命令注册在 `dpif-netdev.c:1148`）。文档说会带来约 1% 的性能损失。"),
        ("dpdk-init", "false / try / true（默认 false）",
         'ovs:vswitchd/vswitch.xml::#key="dpdk-init"',
         "DPDK 初始化档位。try = 有编译支持就启，没有就回退；true = 没有就退出。"),
        ("pmd-sleep-max", "未在源码中确认具体默认值（描述里只说「最大睡眠微秒数」）",
         'ovs:vswitchd/vswitch.xml::#key="pmd-sleep-max"',
         "PMD 空转时每轮最多睡多少微秒。睡得多省 CPU，睡得少延迟低。"),
        ("ovn-enable-lflow-cache", "true（默认开启）",
         'ovn:controller/ovn-controller.c::#"ovn-enable-lflow-cache"',
         "逻辑流表缓存总开关。注意它不是命令行参数，是 Chassis 的 external_ids，"
         "要用 `ovs-vsctl set open-vswitch . external-ids:ovn-enable-lflow-cache=false` 改。"),
        ("ovn-limit-lflow-cache", "不设上限（UINT32_MAX）",
         'ovn:controller/ovn-controller.c::#"ovn-limit-lflow-cache"',
         "缓存条目数上限。默认 `DEFAULT_LFLOW_CACHE_MAX_ENTRIES` 是 UINT32_MAX，也就是不限；"
         "但 `lflow_cache_add__` 在 `n_entries == capacity` 时会先腾位置，满了就 `COVERAGE_INC(lflow_cache_full)` 放弃写入。"),
        ("ovn-memlimit-lflow-cache-kb", "不设上限（UINT64_MAX / 1024）",
         'ovn:controller/ovn-controller.c::#"ovn-memlimit-lflow-cache-kb"',
         "缓存内存上限（KB）。默认不限。超了同样直接放弃写入新条目——缓存满了不报错，只是退回重新解析。"),
        ("ovn-trim-limit-lflow-cache", "10000（条）",
         'ovn:controller/ovn-controller.c::#"ovn-trim-limit-lflow-cache"',
         "触发自动修剪的最低条目数。历史峰值不到 10000 条就根本不修剪——"
         "源码注释写明「Trim if we had at least TRIM_LIMIT elements at some point」。"),
        ("ovn-trim-wmark-perc-lflow-cache", "50（%）",
         'ovn:controller/ovn-controller.c::#"ovn-trim-wmark-perc-lflow-cache"',
         "修剪水位百分比：当前条目数降到历史高水位的一半以下才修剪。"
         "超过 100 会被钳到 100 并打 VLOG_WARN（`lflow_cache_enable` 开头）。"),
        ("ovn-trim-timeout-ms", "30000（毫秒）",
         'ovn:controller/ovn-controller.c::#"ovn-trim-timeout-ms"',
         "交给 memory_trimmer 的空闲超时。缓存有活动时不修剪，所以这个值决定「多久没新条目才允许收一次」。"),
        ("fastpath 模块安装", "不装（需手工 insmod）",
         "kube-ovn:fastpath/README.md::#insmod",
         "FastPath 不是 Kube-OVN 的启动参数，而是一个要单独编译的 .ko："
         "必须用与节点内核版本一致的 kernel-header 编译，再 `insmod kube_ovn_fastpath.ko`，用 `dmesg` 确认装上。"
         "所以它没法随 DaemonSet 一起开——这决定了它的适用场景比前四条窄得多。"),
    ],
    "flow": [
        "① PMD 线程（绑在一个核上）循环：`dp_netdev_process_rxq_port` 从 rxq 收最多 32 个包。",
        "② `dp_netdev_input__` → `dfc_processing`：先看 offload 命中的（如果开了卸载且有硬件命中标记），再看 simple match，然后 `miniflow_extract` + 算 hash + `emc_lookup`。",
        "③ EMC 没中：剩下的包交给 `fast_path_processing` → SMC 签名查找（`smc_entry_get`）→ 仍未中则 `dpcls_lookup` 在子表里找。",
        "④ 找到 flow 的包按 flow 聚合成 batch，一次执行 actions（`packet_batch_per_flow_execute`）；没找到的包走 upcall 到主线程 → `xlate_actions` → 装新流。",
        "⑤ 安装时：`dp_netdev_flow_add` 往用户态流表加一条；如果开了 hw-offload，再调 offload 的 `netdev_flow_put` 把它写成 tc flower 或 rte_flow 规则。",
        "⑥ 硬件卸载生效后，同一个 flow 的后续包由网卡直接转发，不再进 PMD 线程（CPU 占用降下来）。",
        "⑦ 控制面这条线：ovn-controller 收到 SB 变更 → lflow.c 逐条处理 Logical_Flow → 先 `lflow_cache_get(uuid)` 查缓存。",
        "⑧ 命中 `LCACHE_T_MATCHES`：直接用缓存的 matches，conjunction id 沿用 `conj_id_ofs`，整条跳过解析与展开。",
        "⑨ 命中 `LCACHE_T_EXPR`：`expr_clone` 后仍要跑 evaluate + normalize，但省掉了字符串解析。",
        "⑩ 没命中：`convert_match_to_expr` 解析 → normalize → `expr_to_matches` 展开 → 按是否带 port group / address set 引用决定存 expr 还是 matches。",
        "⑪ 另一条线：Kube-OVN 的 fastpath 模块在宿主机 netfilter 的 hook 上：看到目的/源端口 6081 的 UDP 包（或 7471 的 TCP 包且不是 LOCAL_IN），调 `okfn` 直接放行并 `return NF_STOLEN`。",
    ],
    "why": [
        ("t", "为什么 EMC 用「环形 + 4 段位移 hash」而不是普通哈希表"),
        ("x", "因为 EMC 在数据面最热的路径上，要的是「不开链、不分配、缓存友好」。"
              "普通的 hmap 要拉链，一次查找要追指针，cache miss 各付一次。"
              "EMC 的做法是：一个固定大小的数组，用 hash 的值取低位定位，再连续看 4 个位置（每次右移几位），"
              "这样 4 个候选就在同一两条 cache line 上。"
              "代价是会互相覆盖（冲突就顶掉），但 EMC 本来就是「缓存」——被顶掉就落到下一级，不是错误。"),
        ("t", "为什么要有简单匹配（simple match）这么个「土办法」"),
        ("x", "因为大量流其实只看 5 个字段（in_port、dl_type、vlan、nw_frag、tcp_flags）。"
              "对这种流不需要 miniflow、不需要 hash、不需要 dpcls："
              "直接在一个小的精确表里按这几个字段查，快得多。"
              "`dfc_processing` 里在 EMC 之前就先试它（`dp_netdev_simple_match_lookup`）。"
              "这也是「用最便宜的筛子先试」的又一例。"),
        ("t", "为什么卸了流表还要装一份软件流表"),
        ("x", "因为硬件表项空间小（几万条顶天），装不下就 OOR（out of resources）；"
              "而且硬件没命中、不能处理的包还得回软件。"
              "所以 `tc-policy=none`（默认）是「两份都装」：硬件命中走硬件，没命中走软件。"
              "只有明确知道「丢包也能接受」的场景才用 `skip_sw`。"),
        ("t", "为什么缓存满了不报错，只是放弃写入"),
        ("x", "因为它是缓存，不是状态。`lflow_cache_add__` 在内存超限或条目数到顶时直接 `return NULL`，"
              "调用方 `lflow.c` 拿到 NULL 就不存，照样走正常的解析路径——功能完全不受影响，只是慢了。"
              "这类「写不进去就算了」的设计在缓存里是对的：一旦让它报错，上层就得处理一个"
              "「本不该发生」的错误分支，反而把简单的慢路径复杂化。"),
        ("t", "为什么缓存命中了还要在 conjunction id 不够用时主动丢掉重算"),
        ("x", "因为 `LCACHE_T_MATCHES` 缓存的不只是匹配项，还包括当时分配的那批 conjunction id 偏移。"
              "如果这条流重算时那批 id 已经被回收（`lflow_conj_ids_alloc_specified` 返回失败），"
              "缓存里的 matches 就配不上新的 id 空间了。"
              "源码注释直接写了「This should happen very rarely」，然后 `lflow_cache_delete` 丢掉这条、"
              "退回 `LCACHE_T_NONE` 重算。这是「缓存附带的状态也会过期」的典型例子："
              "缓存的失效条件不止是「源对象变了」，还有「缓存里附带的其他资源失效了」。"),
        ("t", "为什么 fastpath 要拿 IP 转发开关当安全阀"),
        ("x", "因为它做的事是「跳过 netfilter」，而 netfilter 不只管转发，还管 conntrack、NAT、filter 链、"
              "mangle 的 fwmark 策略路由。源码注释把后果列得很清楚：跳过之后 DNAT/SNAT 不执行、"
              "回包找不到 conntrack 记录所以反向 NAT 也失效、所有防火墙规则被绕过。"
              "普通 Pod（forwarding=0）的流量只在端点之间、由 OVN 在虚拟交换机层管，跳过是安全的；"
              "但像 vpc-nat-gw 这种网关 Pod（forwarding=1）自己就在做路由和 NAT，"
              "进出两个方向都必须走完整 netfilter。"
              "所以 `IPV4_DEVCONF_ALL(state->net, FORWARDING)` 这一行不是优化判断，是安全阀："
              "「这个 netns 在转发，就一律 NF_ACCEPT」。"
              "这是本节五条快路里唯一一条「加速要靠判断来兜住正确性」的。"),
        ("t", "为什么 4.x-6.x 的 fastpath 和 3.x 的写法完全不一样"),
        ("x", "3.x 版靠 `in->ifalias[13] == 'c'` 猜「这是不是容器网卡」——取网卡别名的第 14 个字符，"
              "是 'c' 就当作容器流量直接 `NF_STOP`。这依赖命名约定，改个网卡名就失效。"
              "4.x-6.x 版改成按 `state->net` 分流：宿主机的 init_net 只处理 6081/7471 的隧道流量，"
              "非 init_net 才走容器逻辑，并且用 FORWARDING 开关决定放不放行。"
              "同时返回值从 `NF_STOP` 换成了 `okfn(...)` + `NF_STOLEN`——"
              "NF_STOP 是「到此为止」，而 NF_STOLEN 明确告诉内核「这个包我接管了」，语义更准确。"
              "另外 3.x 只注册了三个 hook，4.x-6.x 用 `nf_register_net_hooks` 一次注册四个并走 `pernet_operations`，"
              "对每个 netns 独立注册与清理。"
              "两版并存本身就是提醒：内核模块的写法跟着内核 API 走，抄旧版会踩坑。"),
    ],
    "pitfalls": [
        ("把 `emc_lookup` 当函数而不是 static inline",
         "它在 `lib/dpif-netdev-dfc.h:151`，是 `static inline` 头文件函数。"
         "所以你在 `dpif-netdev.c` 里 grep 它的定义是找不到的，断点也下不到。",
         "ovs:lib/dpif-netdev-dfc.h:151"),
        ("以为 DPDK 一定有独立线程处理每个网卡",
         "PMD 线程的「一个线程负责哪些 rxq」是由 `pmd-cpu-mask` 与 rxq 分配（`pmd-rxq-assign`）决定的；"
         "同一线程可以轮询多个 rxq。线程数不是「网卡数」，而是掩码里选的核数。",
         'ovs:vswitchd/vswitch.xml::#key="pmd-cpu-mask"'),
        ("以为开了 hw-offload 就一定更快",
         "它把所有流表变成了两份（软件 + 硬件），安装代价更高；"
         "对短连接（每流几个包）的场景反而更慢——卸载的收益要看到包量才能摊平。"
         "而且 `tc-policy=skip_sw` 时没卸成功的流直接被丢。",
         'ovs:vswitchd/vswitch.xml::#key="tc-policy"'),
        ("以为 Kube-OVN fastpath 是「加速转发」",
         "它只做一件事：跳过隧道流量的 netfilter hook（`NF_STOLEN`）。"
         "它不加速查表、不做 GSO/TSO，也不改变转发路径。"
         "如果你没开 Geneve/STT，这个模块基本没作用。",
         "kube-ovn:fastpath/4.x-6.x/kube_ovn_fastpath.c:12"),
        ("以为 `dpcls_lookup` 永远是同一种实现",
         "不是。`dpcls_subtable_lookup_generic` 只是通用兜底；"
         "常见位宽（如 u0_bits/u1_bits 的组合）在编译期会被特化，走 `lookup_impl` 的展开版本。"
         "所以性能差别要看 CPU 支持的指令集（AVX2/AVX-512）与编译选项。",
         "ovs:lib/dpif-netdev-dpcls.c:dpcls_subtable_lookup_generic"),
        ("以为 lflow cache 是命令行参数",
         "不是。六个 `ovn-*-lflow-cache` 全在 Chassis 的 external_ids 里，由 `get_chassis_external_id_value_*` 读出来。"
         "改它得用 `ovs-vsctl set open-vswitch . external-ids:...`，不是 `ovn-controller --xxx`。"
         "默认是开启的，且条目数与内存都不设上限——所以「不配」是常态，配了反而要当心。",
         'ovn:controller/ovn-controller.c::#"ovn-enable-lflow-cache"'),
        ("以为缓存存的是「流表本身」",
         "不是。它存的是「match 字符串解析出来的中间结果」——要么是表达式树（LCACHE_T_EXPR），"
         "要么是展开后的 matches（LCACHE_T_MATCHES），键是 lflow 的 UUID。"
         "actions 不在缓存里：每条流的动作仍要照常生成。"
         "而且带 port group / address set 引用的流只能存到 expr 这一级，命中后还得重新展开。",
         "ovn:controller/lflow-cache.h:lflow_cache_value"),
    ],
})

# ---------------------------------------------------------------- 模块 7
MODULES.append({
    "id": "m7",
    "nav": "资源控制与 QoS",
    "tag": "QOS",
    "title": "限速这件事，三层各管一段：meter、htb、ingress_policing",
    "lead": "「限流」在 OVS/OVN/Kube-OVN 里不是一个开关，而是三套并存的机制，"
            "而且它们落在完全不同的位置："
            "OVN 的 QoS 走 NB 的 QoS 表 → northd 编译成 `set_meter(...)` → OpenFlow meter（内核 meter）；"
            "OVS 自己的 QoS 走 OVSDB 的 QoS/Queue 表 → `netdev_set_qos` → tc htb/netem 或 DPDK 的 qos；"
            "还有 ingress_policing（直接挂在接口上的一对速率值）。"
            "Kube-OVN 走的是第二条：它直接写 OVS 的 QoS/Queue 表，不写 OVN 的 QoS。"
            "这一节把这三种机制分清，再讲清 Kube-OVN 那两个注解（ingress_rate / egress_rate）落到哪。",
    "analogy": "把一篇稿子交出去之前要过三道关："
            "第一道是「总闸」——ovn-controller 下发的 meter：所有匹配的包先被计数，超了就丢（这是 OVN 的 QoS，粗粒度、按逻辑端口匹配）。"
            "第二道是「分拣台的速度」——tc htb：给每个队列分一个最大速率和突发额度，超出就先排队再发（这是 OVS 的 QoS，细粒度、按端口和队列）。"
            "第三道是「门口那道栏杆」——ingress_policing：只做「超速就丢」，不排队（一个接口两个数字）。"
            "Kube-OVN 给 Pod 限速时选的是第二道 + 第三道：出方向用 htb 排队，入方向用 policing 丢包。",
    "def": "三条机制，各自的表与函数："
           "① OVN QoS：NB 的 `QoS` 表（列 priority/direction/match/action/bandwidth/external_ids），"
           "northd 在 `build_qos`（`northd.c:8927`）里把它翻成 `set_meter(<rate>[, <burst>])` 与 `ip.dscp = N` / `pkt.mark = N` 的 Logical_Flow；"
           "ovn-controller 把 `set_meter` 翻成 OpenFlow meter，`ofctrl_meter_bands_update` 把 meter bands 写下去。"
           "② OVS QoS：OVSDB 的 `QoS` 表（type 列：linux-htb / linux-hfsc / linux-netem / linux-fq_codel / linux-sfq / linux-codel / egress-policer …），"
           "`vswitchd/bridge.c:iface_configure_qos`（4975）读表，调 `netdev_set_qos`（`lib/netdev.c:1819`）→ 各 netdev class 的 `set_qos`（Linux 是 `netdev_linux_set_qos:3334`，DPDK 是 `netdev_dpdk_set_qos:5378`）；"
           "Linux 侧由 `lib/tc.c` 下发 tc 规则（`tc_add_del_qdisc:279`），tc_ops 表里是 htb/hfsc/codel/fqcodel/sfq/netem/noop/other 八种（`netdev-linux.c:484-503`）。"
           "③ ingress_policing：Interface 表的 `ingress_policing_rate` / `ingress_policing_burst`（Kbit/s、Kbit），"
           "`iface_configure_qos` 末尾调 `netdev_set_policing`（`lib/netdev.c:1687`）。"
           "Kube-OVN 走的是 ②+③：QoS 表 + Interface 的 ingress_policing，"
           "写表的代码在 `pkg/ovs/ovs-vswitch-qos-table.go:setInterfaceBandwidthTable`。",
    "purpose": [
        ("t", "为什么 OVN 要用 meter 限速，而不是直接用 OVS 的 QoS 表"),
        ("x", "因为 OVN 的 QoS 面向的是「逻辑端口」，它不知道那个端口最终落在宿主机上哪张网卡、"
              "也不知道它会不会被迁移。meter 是 OpenFlow 的机制，绑在「匹配 + 动作」上："
              "只要某条 Logical_Flow 匹配了，就按 meter 的速率计数。"
              "这让限速策略可以跟着「逻辑拓扑」走，而不是跟着物理网卡走。"
              "代价是它只有「拍死」（超了就丢）没有「排队」（没有队列缓冲），所以对 TCP 吞吐不友好。"),
        ("t", "为什么 Kube-OVN 不写 OVN 的 QoS，反而直接写 OVS 的 QoS 表"),
        ("x", "因为 Kube-OVN 要的是「每个 Pod 网卡一个独立的限速器」："
              "它的 egress 限速要做成 htb 队列（有缓冲、能整形），ingress 限速要做成 policing（直接丢）。"
              "OVN 的 QoS 只有 meter，没有队列，也不在 Pod 的 tap 接口上。"
              "而 OVS 的 QoS 表就是挂在 Port 上的——Kube-OVN 的每个 Pod 端口正好是一个 OVS Port，天然对应。"
              "（这是读源码得出的结论：Kube-OVN 全仓没有任何写 NB QoS 的代码，只写 OVS 的 vswitch.QoS / vswitch.Queue。）"),
        ("t", "为什么 ingress 用 policing 而 egress 用 htb"),
        ("x", "因为方向不同对应的瓶颈不同。"
              "对宿主机来说，Pod 的 egress 是「它要发出去的东西」，可以在宿主机的网卡队列上排队整形（htb），"
              "让突发被摊平而不是被丢；"
              "而 Pod 的 ingress 是「外面要送给它的东西」，宿主机无法替发送方排队，"
              "只能在进入的瞬间决定「收不收」——这就是 policing（超出突发的直接丢）。"),
    ],
    "files": [
        ("ovn:northd/northd.c:build_qos", "把 NB 的 QoS 规则编译成 `set_meter(rate[, burst])` 与 dscp/mark 的 Logical_Flow。"),
        ("ovn:northd/northd.c::#set_meter", "build_qos 里拼动作字符串那几行（set_meter 的两种格式：带 burst 与不带）。"),
        ("ovn:controller/ofctrl.c:ofctrl_meter_bands_update", "把 SB 里的 meter bands 转成 OpenFlow meter band（rate/burst）。"),
        ("ovn:controller/ofctrl.c:ofctrl_meter_bands_sync", "比对 desired 与 existing 的 meter 表，生成增删。"),
        ("ovn:controller/binding.c:configure_qos", "ovn-controller 写 OVS QoS 表的入口：读 SB Port_Binding 里的 qos_* option，决定加/改/删 QoS 行。"),
        ("ovn:controller/binding.c:add_ovs_qos_table_entry", "真正往 OVSDB 插 QoS / Queue 行：type=linux-htb（`OVN_QOS_TYPE`），max-rate 取 `OVN_QOS_MAX_RATE`（veth/tap 或算不出链速时）。"),
        ("ovn:controller/binding.c::#OVN_QOS_MAX_RATE", "34359738360ULL = (2^32-1)*8：netdev_set_qos 不支持 64 位 rate，这是能写进去的最大值。注释在这里。"),
        ("ovn:controller/binding.c:update_qos", "遍历 SB 的 Port_Binding 调 configure_qos；每轮把不再需要的 QoS 删掉。"),
        ("ovs:vswitchd/bridge.c:iface_configure_qos", "读 OVSDB 的 QoS 表与 Queue 表，逐队列 netdev_set_queue，最后 netdev_set_policing。入口在第 4975 行。"),
        ("ovs:vswitchd/bridge.c:5041", "读 iface 的 ingress_policing_rate / ingress_policing_burst 并钳到 UINT32_MAX，交给 netdev_set_policing（MIN 四个参数，第 5041 行起）。"),
        ("ovs:lib/netdev.c:netdev_set_policing", "接口限速的设置入口（kbits_rate / kbits_burst / kpkts_rate / kpkts_burst）。"),
        ("ovs:lib/netdev.c:netdev_set_qos", "QoS 的设置入口：按 qos type 找到 tc_ops，再调 netdev 类的 set_qos。"),
        ("ovs:lib/netdev-linux.c:netdev_linux_set_qos", "Linux netdev 的 set_qos：把 OVSDB 的其它配置转成 tc_ops 的 qdisc 参数。"),
        ("ovs:lib/netdev-linux.c:5450", "tc_ops_htb 的定义（ops 表）。tc_ops 的八种实现在 484-503 行声明。"),
        ("ovs:lib/tc.c:tc_add_del_qdisc", "加/删 qdisc 的 netlink 实现（htb 的 root/class/leaf 靠它挂上）。"),
        ("ovs:lib/netdev-dpdk.c:netdev_dpdk_set_qos", "DPDK netdev 的 set_qos：给 DPDK 端口配 QoS（rte_meter）。"),
        ("ovs:lib/netdev-dpdk.c:netdev_dpdk_qos_run", "DPDK 发送前跑一遍 QoS（policing/qos 决定这个包能不能发）。"),
        ("ovs:lib/netdev-dpdk.c:ingress_policer_run", "DPDK 的 ingress policer（入口丢包）。"),
        ("ovs:ofproto/ofproto-dpif-xlate.c:xlate_meter_action", "把 OpenFlow 的 meter 动作翻成 datapath 动作 OVS_ACTION_ATTR_METER。"),
        ("ovs:lib/dpif.c:dpif_meter_set", "datapath 抽象层的 meter 设置：交给 dpif_class->meter_set（netlink 是 `dpif_netlink_meter_set:3382`）。"),
        ("kube-ovn:pkg/ovs/ovs-vswitch-qos-table.go:setInterfaceBandwidthTable", "Kube-OVN 的一次性带宽设置：一个事务里同时改 Interface 的 ingress_policing 与建/改 QoS+Queue（htb）。"),
        ("kube-ovn:pkg/ovs/ovs-vsctl_linux.go:SetInterfaceBandwidth", "对外入口：把 ingress/egress 从 Mbps 转成内部的 Kbit、bps；注意它把入出参「反着」传（源码注释写了原因）。"),
        ("kube-ovn:pkg/ovs/ovs-vsctl_linux.go:SetHtbQosQueueRecord", "写 OVS Queue 行（other_config 里是 max-rate/burst），external_ids 带 iface-id 与 pod。"),
        ("kube-ovn:pkg/ovs/ovs-vsctl_linux.go:SetQosQueueBinding", "把 Queue 行绑到 QoS 行（queues map），再把 QoS 行绑到 Port。"),
        ("kube-ovn:pkg/ovs/ovs-vsctl_linux.go:SetNetemQos", "另一类 QoS：netem（延迟/丢包/抖动），给「模拟弱网」用。"),
        ("kube-ovn:pkg/ovs/ovs-vswitch-cni-qos_linux.go:SetCNIBandwidth", "CNI 路径上的带宽设置（比 daemon 那条路径新），直接在一个事务里建 QoS+Queue。"),
        ("kube-ovn:pkg/ovs/ovs-vswitch-cni-qos_linux.go:SetCNINetem", "CNI 路径上的 netem 设置。"),
        ("kube-ovn:pkg/cni/execution_linux.go:746", "CNI executor 配完网卡后调 SetCNIBandwidth（入参顺序：egress, ingress 反着传）。"),
        ("kube-ovn:pkg/cni/execution_linux.go:751", "紧接着调 SetCNINetem 配延迟/丢包/抖动。"),
        ("kube-ovn:pkg/daemon/handler.go:290", "daemon 从 Pod 注解读 ingress/egress/burst 以及 netem 的 latency/limit/loss/jitter（各四个）。"),
        ("kube-ovn:pkg/util/const.go::#IngressRateAnnotation", "注解名：`ovn.kubernetes.io/ingress_rate`（模板是以 provider 为前缀的 `%s.kubernetes.io/ingress_rate`）。"),
        ("kube-ovn:pkg/util/const.go::#IngressRateAnnotationTemplate", "带 provider 前缀的模板形式（多网卡时用）。"),
        ("kube-ovn:pkg/apis/kubeovn/v1/qos-policy.go:QoSPolicy", "QoSPolicy CRD 的类型定义（第 43 行）：bindingType 只能是 EIP 或 NATGW。"),
        ("kube-ovn:charts/kube-ovn-v2/crds/kubeovn.io_qos-policies.yaml::#plural: qos-policies", "QoSPolicy 的 CRD 定义文件（集群级资源，短名 qos）。"),
    ],
    "params": [
        ("max-rate", "OVS 侧取 iface 的 link_speed；虚拟接口（veth/tap）取 OVN_QOS_MAX_RATE 34359738360",
         "ovn:controller/binding.c:257",
         "QoS 的总速率上限（bit/s）。OVN 写 QoS 表时的取值规则就在这里：真实网卡读 link_speed，虚拟接口给最大值。"),
        ("burst", "由 Kube-OVN 按 80% 规则算（空 burst 时）",
         "kube-ovn:pkg/ovs/ovs-vsctl_linux.go:85",
         "突发额度。源码注释：空的 burst 回落到速率的 80%，显式写 \"0\" 就按 0 传。"),
        ("worker-num", "3",
         "kube-ovn:pkg/controller/config.go:256",
         "每个 workqueue 的 worker goroutine 数。注意它不是「总并发」，而是「每个队列几个消费者」。"),
        ("gc-interval", "360（秒）",
         "kube-ovn:pkg/controller/config.go:305",
         "垃圾回收周期（清理孤儿 IP/端口等）。调小更及时但更耗 API。"),
        ("inspect-interval", "20（秒）",
         "kube-ovn:pkg/controller/config.go:306",
         "巡检周期（检查子网/端口一致性）。"),
        ("np-enforcement", "\"standard\"",
         "kube-ovn:pkg/controller/config.go:274",
         "NetworkPolicy 的执行模式（standard / loose）。影响 ACL 的生成方式。"),
        ("ingress_policing_rate", "0（不限速）",
         'ovs:vswitchd/vswitch.xml::#name="ingress_policing_rate"',
         "接口入方向限速，单位 kbps，超速直接丢包。它是 Interface 表的列，不是 other_config，"
         "所以要用 `ovs-vsctl set interface eth0 ingress_policing_rate=1000` 改。"
         "Kube-OVN 的限速最终就落在这里或 QoS 表。"),
        ("ingress_policing_burst", "0（即 8000 kbit）",
         'ovs:vswitchd/vswitch.xml::#name="ingress_policing_burst"',
         "入方向突发额度，单位 kb。文档给了两条实操建议：至少要大于接口 MTU；"
         "数值上不小于 rate 的 80% 时 TCP 才能接近跑满——这正是 Kube-OVN「空 burst 按 80% 算」那条规则的出处。"),
        ("ingress_policing_kpkts_rate", "0（不限）",
         'ovs:vswitchd/vswitch.xml::#name="ingress_policing_kpkts_rate"',
         "按包速率限速，单位 kpps（1000 pps）。与按字节限速是两个独立桶，"
         "小包场景下只限 kbps 往往拦不住——这是限速不生效的一个常见原因。"),
    ],
    "flow": [
        "① 用户给 Pod 加 `ovn.kubernetes.io/ingress_rate: \"100\"` 这样的注解（单位 Mbps）。",
        "② 走 CNI 路径：daemon 的 handleAdd 在 290 行附近用 `GetAnnotationWithIfNameOverride` 把这些值读出来（连同 burst、latency、limit、loss、jitter）。",
        "③ CNI executor 配完网卡（configureNic）后，调 `SetCNIBandwidth`（egress, ingress 反着传），再调 `SetCNINetem`。",
        "④ `setInterfaceBandwidthTable` 在一个事务里：改 Interface 的 ingress_policing_rate/burst（入方向 policing）；建/改 QoS（type=linux-htb）+ Queue（max-rate/burst），绑到 Port。",
        "⑤ OVS 的 iface_configure_qos 看到 QoS 表变了：逐队列 netdev_set_queue，再 netdev_set_qos → netdev_linux_set_qos → tc_add_del_qdisc 下发 tc htb 规则。",
        "⑥ 出方向的包在 htb 里排队整形；入方向的包在 ingress_policing 处超速即丢。",
        "⑦ 另一条完全不同的路：如果用户用的是 OVN 的 QoS（`ovn-nbctl qos-add`）——",
        "⑧ northd 的 build_qos 把它编成 `set_meter(rate[, burst])` 的 Logical_Flow，ovn-controller 翻成 OpenFlow meter，",
        "⑨ 包到了 datapath，xlate 把 meter 动作翻成 `OVS_ACTION_ATTR_METER`，datapath 按 meter 速率计数。",
    ],
    "why": [
        ("t", "为什么 Kube-OVN 的 SetInterfaceBandwidth 要把 ingress 与 egress 反着传"),
        ("x", "源码注释直接写了：「annotation values are for node/pod but ingress/egress parameters here are from the point of ovs port/interface view, so reverse input parameters」。"
              "也就是说：从 Pod 的角度看「入方向」是往 Pod 里送，从 OVS 端口的角度看那是「从这个口发出去」——"
              "方向定义反了，所以要换位。这个坑如果不看注释，很容易把限速配到反方向。"),
        ("t", "为什么 egress 限速要建 Queue（htb）而不只是写个 max-rate"),
        ("x", "因为 htb 的层次是「qdisc（整口）→ class（一个速率档）→ queue（队列）」："
              "只写 QoS 的 max-rate 只能给出整口的总上限；要按队列分配（比如主队列 + 控制队列）就必须建 Queue 行。"
              "Kube-OVN 建的是 queue 0，把 max-rate 写在 Queue 的 other_config 里——"
              "这样每个 Pod 口有一条独立的整形队列。"),
        ("t", "为什么 OVN 的 QoS 只有 meter、没有队列"),
        ("x", "因为 OVN 的 QoS 是「逻辑流表里的动作」，它的执行位置在 OVS 的 datapath 动作层（`OVS_ACTION_ATTR_METER`）。"
              "datapath 的 meter 只有「速率 + 突发」两个参数（band），没有队列概念——"
              "所以它只能做 policing（超了丢），做不了 shaping（超了排队）。"
              "真要做 shaping，就得回到 OVS 的 QoS 表（htb），那才是 OVS 的地盘。"),
    ],
    "pitfalls": [
        ("以为 Kube-OVN 的 QoS 走的是 OVN 的 QoS 表",
         "不是。Kube-OVN 只写 OVS 的 vswitch.QoS / vswitch.Queue 表（type=linux-htb 或 linux-netem），"
         "从来不写 OVN NB 的 QoS。所以 `ovn-nbctl qos-list` 里看不到 Pod 的限速，"
         "要看 `ovs-vsctl list qos` / `ovs-vsctl list queue`。",
         "kube-ovn:pkg/ovs/ovs-vswitch-qos-table.go:setInterfaceBandwidthTable"),
        ("以为给注解写了 100 就是 100 MB/s",
         "注解单位是 Mbps（兆比特每秒）。源码里 ingress 的换算系数是 1000（Mbps → Kbit/s），"
         "egress 的系数是 1000*1000（Mbps → bit/s）。搞混这两个系数会出现「写了 100 结果只剩 12.5MB/s」的困惑。",
         "kube-ovn:pkg/ovs/ovs-vswitch-qos-table.go:newInterfaceBandwidthConfig"),
        ("以为 QoS 的 max-rate 在 OVN 那边也是那么算的",
         "OVN 写 QoS 的 max-rate 时用的是 iface 的 link_speed（真网卡）或 34359738360（veth/tap，因为链速对虚拟接口不可信）。"
         "源码注释说了原因，并且这是「绕开 netdev_set_qos 不支持 64 位 rate」的办法。",
         "ovn:controller/binding.c:255"),
        ("以为 `set_meter` 报错是 OVS 不支持",
         "OVS 支持 meter，但需要 datapath 侧实现；用户态 dpif-netdev 有，内核 netlink 走 ovs_meter。"
         "如果 meter 相关命令（ovs-ofctl -O OpenFlow15 meter-features）报错，先确认题目的 OpenFlow 版本支持。",
         "ovs:lib/dpif-netlink.c:dpif_netlink_meter_set"),
        ("以为 netem 是「更弱的 htb」",
         "netem 完全不限速，它做的是「人为加延迟/丢失/抖动」，用来模拟弱网测试。"
         "两者在 Kube-OVN 里可以同时配在一个 Pod 上，但归属不同注解。",
         "kube-ovn:pkg/ovs/ovs-vsctl_linux.go:SetNetemQos"),
    ],
})


# ---------------------------------------------------------------- 模块 8
MODULES.append({
    "id": "m8",
    "nav": "命令行与运维入口",
    "tag": "CLI & OPS",
    "title": "三条命令线，一个共同点：它们都只是「往数据库写一行」",
    "lead": "前七节都在讲机制，这一节讲你每天真正敲的东西。"
            "三层的命令行长得完全不像，但剥开看是同一件事："
            "ovs-vsctl 连 ovsdb-server 提交一个事务；ovn-nbctl 连 OVN NB 提交一个事务；"
            "kubectl-ko 根本不碰数据库，它通过 Kubernetes API 找到一个 Pod，在容器里 `exec` 上面两条命令。"
            "还有一类是「控制通道」——ovs-appctl / ovn-appctl，它们走 unix socket，"
            "不进数据库，用来问运行时状态（线程、upcall 统计、trace）。"
            "分清「写数据库」和「问运行态」这两类，是运维不迷路的关键。",
    "analogy": "把整套系统想成一家有前台的银行。"
            "ovs-vsctl / ovn-nbctl 是「递单子」：单子递到柜台的登记簿（数据库），"
            "柜台收单之后什么时候执行、执行成什么样，要等后台流程走完（守护进程 reidentify、编译、翻译）。"
            "ovs-appctl / ovn-appctl 是「探头问一句」：不递单子，直接拍柜台里面那台机器的屏幕（unix socket 上的运行态），"
            "问「现在几个线程在跑」「最近送进来多少单（upcall）」。"
            "kubectl-ko 是「远程通话」：你不在这栋楼里，先按楼里的门牌找到人（K8s API 找 Pod），"
            "再让他替你去柜台递单子（exec 进容器跑 ovn-nbctl）。"
            "最容易搞混的是：递了单子就以为生效了——其实单子只是进了登记簿，柜台的灯（日志）才告诉你办没办成。",
    "def": "OVS 有四条命令线："
           "`ovs-vsctl`（41 个子命令，3332 行）读写 OVSDB；"
           "`ovs-ofctl`（75 个，5196 行）直接跟 ovs-vswitchd 讲 OpenFlow，走的是 OpenFlow 连接而不是 OVSDB；"
           "`ovs-dpctl`（234 行的薄壳，真正的命令表在 `lib/dpctl.c`，43 个）；"
           "`ovs-appctl`（348 行）根本不知道有数据库这回事——它读 `%s/%s.pid` 拿 pid、拼出 `%s/%s.%ld.ctl` 这个 unix socket，"
           "把一条 unixctl 命令发过去。`lib/dpctl.c:dpctl_unixctl_register` 把 dpctl 的命令表注册成 `dpctl/<name>`，"
           "所以 `ovs-appctl dpctl/dump-flows` 和 `ovs-dpctl dump-flows` 是同一份实现的两个入口。"
           "OVN 侧：`ovn-nbctl`（121 个）、`ovn-sbctl`（15 个）共用 `utilities/ovn-dbctl.c` 的主循环与开关（no-wait / dry-run / oneline / timeout / db）；"
           "`ovn-appctl` 同 ovs-appctl，只是默认 target 换成 `ovn-controller`；"
           "`ovn-trace` 在用户态仿真一条包在逻辑流表里的路径；`ovn-detrace` 是一个 python 脚本的符号链接，把 trace 结果反查回 NB 对象。"
           "Kube-OVN 侧：`kubectl-ko` 是 cobra 应用，24 个子命令；它不直连 ovsdb，而是按角色找 leader Pod 或某个节点的 Pod，"
           "再 `RemoteCommand` 进去跑 `ovn-nbctl` / `ovs-vsctl` 这些工具。",
    "purpose": [
        ("t", "为什么 ovs-dpctl 只是一层 234 行的壳"),
        ("x", "因为「看 datapath 里的流」这件事，既可以从命令行敲，也可以从 `ovs-appctl` 敲（运维时后者才是常态，"
              "因为 appctl 能连本机任意一个守护进程，不需要多传 datapath 名字）。"
              "把命令表放进 `lib/dpctl.c` 并同时注册成 `dpctl/*` 的 unixctl 命令，一份实现两处可用，"
              "`ovs-dpctl` 这个二进制就退化成一个极薄的 main：解析几个选项、调 `dpctl_run_command`。"),
        ("t", "为什么 appctl 要绕一圈读 pidfile 拼 socket 名"),
        ("x", "因为 OVS 的 unixctl socket 名里带 pid（`%s/%s.%ld.ctl`），一个进程一个 socket，"
              "这样同一个程序起两个实例（比如两个 ovn-controller 分别在两个 netns 里调试）不会互相顶掉。"
              "代价是调用方得先读 `%s/%s.pid` 拿到 pid 才能拼出名字——"
              "这也解释了两个常见报错：读不到 pidfile 就是「cannot read pidfile」，拼出来的 socket 连不上就是「cannot connect to」。"
              "排查时先看 `/var/run/openvswitch/`（OVS）或 `/var/run/ovn/`（OVN）下到底有哪些文件。"),
        ("t", "为什么 kubectl-ko 不直接把 ovn-nbctl 打包进去自己连数据库"),
        ("x", "因为「连 NB 数据库」这件事需要：数据库地址、Leader 是哪个 Pod、TLS 证书、以及「谁在充当 leader」。"
              "这些信息在集群里是动态的（northd 会切主、DB 会搬、证书会轮转）。"
              "让 kubectl-ko 去复刻这套发现与鉴权逻辑，等于在客户端维护第二套真相。"
              "现在它的做法是：用标签 `ovn-nb-leader=true` 这种**选择器**找到一个 Pod，然后 `exec` 进去跑现成的 `ovn-nbctl`——"
              "因为那个容器里的 ovn-nbctl 本来就连得上。"),
        ("t", "为什么「写数据库」和「问运行态」必须分成两类工具"),
        ("x", "因为它们的失败模式完全不同。写数据库是同步的、事务的：命令返回成功 = 数据落盘了；"
              "但落到配置不等于立刻生效——ovs-vswitchd、northd、ovn-controller 都是「读库 → 重配」的异步流程，"
              "你改完 `ovs-vsctl set interface ...` 立刻 `ovs-ofctl dump-flows` 可能还是旧的。"
              "而 appctl 这类只读运行态的命令是一次性请求-应答，不产生事务、不留痕迹。"
              "把两者混为一谈，就会出现「我明明改了怎么没生效」这种误判。"),
    ],
    "files": [
        ("ovs:utilities/ovs-vsctl.c:main", "ovs-vsctl 入口：解析全局选项 → 连 IDL → 按命令表拼事务 → `do_vsctl` 提交。"),
        ("ovs:utilities/ovs-vsctl.c:do_vsctl", "真正提交事务的地方：先拿一个 `ovsdb_idl_txn`，逐条执行命令改 in-memory 表，最后 `ovsdb_idl_txn_commit_block` 阻塞等结果。"),
        ("ovs:utilities/ovs-vsctl.c:vsctl_commands", "41 条子命令的语法表（`add-br` / `set` / `list` / `find` …）。加命令改这里。"),
        ("ovs:utilities/ovs-ofctl.c:all_commands", "75 条子命令的表。注意 ovs-ofctl 是直接讲 OpenFlow 的，不经过 OVSDB。"),
        ("ovs:utilities/ovs-dpctl.c:main", "234 行的薄壳：不实现任何命令，只是把 argv 转给 `lib/dpctl.c` 的 `dpctl_run_command`。"),
        ("ovs:lib/dpctl.c:dpctl_unixctl_register", "把整张命令表注册成 `dpctl/<name>` 的 unixctl 命令（所以能 `ovs-appctl dpctl/dump-flows`）。"),
        ("ovs:lib/dpctl.c:dpctl_dump_flows", "`dump-flows` 的实现：遍历 datapath 里的流（`dpif_flow_dump_next`），也可以指定 netdev。"),
        ("ovs:utilities/ovs-appctl.c:main", "appctl 入口。只做三件事：解析命令行、连接目标、把回号打出来。"),
        ("ovs:utilities/ovs-appctl.c:connect_to_target", "读 pidfile 拼出 `%s/%s.%ld.ctl` 再连；target 以 `/` 开头时直接当 socket 路径用。"),
        ("ovs:lib/unixctl.c:unixctl_command_register", "所有 unixctl 命令最终都注册到这里（名字、用法、参数个数、回调）。"),
        ("ovs:lib/unixctl.c:unixctl_server_create", "守护进程侧的服务端初始化：建监听 socket，并顺手注册 `list-commands`。"),
        ("ovs:ofproto/ofproto-dpif-trace.c:ofproto_unixctl_trace", "`ofproto/trace` 的实现：给一条流的描述，用户态仿真它走完 OpenFlow 表的过程。"),
        ("ovs:ofproto/ofproto-dpif-upcall.c:upcall_unixctl_show", "`upcall/show` 的实现：打印每个 handler/revalidator 线程的 upcall 统计。"),
        ("ovs:lib/vlog.c::#\"vlog/set\"", "`vlog/set <module>:<level>`：运行时改日志级别，不用重启（排障第一步）。"),
        ("ovs:lib/memory.c::#\"memory/show\"", "`memory/show`：看 OVS 自己分配了多少内存，查内存泄漏时用。"),
        ("ovs:lib/dpif-netdev.c::#\"dpif-netdev/pmd-perf-show\"", "DPDK PMD 的性能统计（每轮处理的包数、命中率、睡眠比例）。"),
        ("ovn:utilities/ovn-nbctl.c:main", "ovn-nbctl 入口：构造 `ovn_dbctl_options` 后交给共享的 `ovn_dbctl_main`。"),
        ("ovn:utilities/ovn-nbctl.c:nbctl_commands", "121 条子命令（`ls` / `lsp-add` / `acl-add` / `qos-add` / `lb-add` …）。"),
        ("ovn:utilities/ovn-sbctl.c:sbctl_commands", "15 条子命令（`show` / `lflow-list` / `dump-flows` …），比 nbctl 少是因为 SB 是只读的产物。"),
        ("ovn:utilities/ovn-dbctl.c:ovn_dbctl_main", "nbctl 与 sbctl 共享的主循环：等 IDL 同步 → 跑命令 → 等数据库确认（wait）→ 必要时重试。"),
        ("ovn:utilities/ovn-appctl.c:main", "ovn 版 appctl。与 ovs-appctl 同构，只是 rundir 不同、默认 target 默认是 `ovn-controller`。"),
        ("ovn:utilities/ovn-appctl.c:connect_to_target", "同样读 `%s/%s.pid` 拼 `%s/%s.%ld.ctl`，只是目录是 `ovn_rundir()`。"),
        ("ovn:utilities/ovn-trace.c:main", "ovn-trace：给一条包描述，在用户态按逻辑流表逐条匹配，打印它「本该」怎么走。"),
        ("ovn:utilities/ovn_detrace.py.in::#def main", "ovn-detrace：读 ovn-trace 的输出，反查每一跳对应的 NB 对象（ACL / NAT / LB）。"),
        ("kube-ovn:cmd/kubectl-ko/main.go:main", "kubectl-ko 入口（14 行左右），调 `pkg/ko` 里组好的 cobra 树。"),
        ("kube-ovn:pkg/ko/command.go:New", "组装 `kubectl-ko` 根命令：注册 6 组子命令 + version，挂上三个全局选项。"),
        ("kube-ovn:pkg/ko/command.go:addControlCommands", "注册 `exec` 以及 `nbctl/sbctl/ic-nbctl/ic-sbctl`（找 leader）、`vsctl/ofctl/dpctl/appctl`（找节点）。"),
        ("kube-ovn:pkg/ko/discovery.go:leader", "按角色找 leader：标签选择器 `ovn-<role>-leader=true`，容器名 `ovn-central`（ic- 开头换 `ovn-ic-server`）。"),
        ("kube-ovn:pkg/ko/discovery.go:nodeTarget", "按节点找容器：默认 `app=openvswitch`，`kube-ovn-cni` 则找 `app=kube-ovn-cni` 的 `cni-server` 容器。"),
        ("kube-ovn:pkg/ko/exec.go:exec", "拿到 Pod 后经 RemoteCommand 进容器执行 argv（`ovn-nbctl` / `ovs-vsctl` 等）。"),
        ("kube-ovn:pkg/ko/diagnose.go:addDiagnosticCommands", "诊断类子命令（diagnose / health / environment）的注册入口。"),
        ("kube-ovn:pkg/ko/diagnose.go:diagnose", "diagnose 的实现：对着各组件跑一批检查项（配置、kube-proxy、OVN 连接、探针）。"),
        ("kube-ovn:cmd/ko-helper/main.go:main", "node-agent Pod 里的 ko-helper：每个 `--stdio` 进程从 stdin 读一个请求、写完 stdout 就退。"),
    ],
    "params": [
        ("--timeout", "0 → 回落到环境变量 OVS_CTL_TIMEOUT；两者都没有就不设",
         'ovs:utilities/ovs-vsctl.c::#{"timeout", required_argument',
         "ovs-vsctl 的全局超时（秒）。0 不是「不超时」而是「去看 OVS_CTL_TIMEOUT」，都没设就真的不限时。实现是 `ctl_timeout_setup` 里的 `time_alarm`。"),
        ("--no-wait", "默认不等（no-wait 是显式开关）",
         'ovs:utilities/ovs-vsctl.c::#"no-wait", no_argument',
         "默认情况下 ovs-vsctl 会等数据库确认（`_block` 提交）；加 `--no-wait` 只把事务发出去就返回。批量改很多条时能快，但失败你看不到。"),
        ("--target", "ovs-vswitchd",
         'ovs:utilities/ovs-appctl.c::#args->target = "ovs-vswitchd"',
         "ovs-appctl 默认连 ovs-vswitchd。要连 ovsdb-server 得写 `-t ovsdb-server`，连别的守护进程写它的 pidfile 名。"),
        ("--target", "ovn-controller",
         'ovn:utilities/ovn-appctl.c::#target ? target : "ovn-controller"',
         "ovn-appctl 默认连 ovn-controller。要问 northd 得 `-t ovn-northd`（注意它读的是 ovn 的 rundir，不是 ovs 的）。"),
        ("--timeout", "0（不设总超时）",
         'kube-ovn:pkg/ko/command.go::#"timeout", 0',
         "kubectl-ko 的总超时。0 表示允许长驻命令（如 `logs -f`、`capture`）。注意它与 `--discovery-timeout` 是两个东西：后者只管道「找目标」。"),
        ("--discovery-timeout", "10s",
         'kube-ovn:pkg/ko/command.go::#"discovery-timeout", 10*time.Second',
         "等一个「唯一且 ready」的目标 Pod 的时间。节点上同标签的 Pod 不止一个时，会等到只剩一个才动手。"),
        ("--kube-ovn-namespace", "kube-system（可用 KUBE_OVN_NS 覆盖）",
         'kube-ovn:pkg/ko/command.go::#"kube-ovn-namespace"',
         "Kube-OVN 组件所在的 namespace。装到别的 namespace 时，每条命令都要带它（或者设环境变量）。"),
        ("--pod-running-timeout", "1m",
         'kube-ovn:pkg/ko/command.go::#"pod-running-timeout", time.Minute',
         "`exec` 等目标 Pod 进入 Running 的时间。Pod 刚重启（比如 northd 换主）时会卡在这一步。"),
    ],
    "flow": [
        "① 你在终端敲 `ovs-vsctl set interface eth0 ingress_policing_rate=10000`：main 解析出全局选项（timeout / no-wait …），剩下的按命令表匹配到 `set`。",
        "② 它 `ovsdb_idl_create` 连上 ovsdb-server，等 IDL 第一次同步完（拿到 vswitch 库的当前快照，并带上那一版的 seqno）。",
        "③ `do_vsctl` 拿到一个 `ovsdb_idl_txn`，把命令转成对本地副本的修改（读改写的是内存里的行对象）。",
        "④ `ovsdb_idl_txn_commit_block` 提交：携带它基于的 seqno 与每行的 prereq，服务器（`ovsdb/transaction.c`）校验通过才落盘。",
        "⑤ 命令返回 0：这只说明「数据库里那一行改了」。节点上的 ovs-vswitchd 还没动。",
        "⑥ ovs-vswitchd 的 IDL 下一轮（`ovsdb_idl_run`）看到 Interface 行变了，`bridge_reconfigure` 把新值交给 `iface_configure_qos` → `netdev_set_policing`，这时限速才真正生效。",
        "⑦ 你想确认生效没有：`ovs-appctl -t ovs-vswitchd ...` 或 `ovs-ofctl dump-ports`；想确认「看到的流」是内核的还是用户态的，用 `ovs-dpctl dump-flows`。",
        "⑧ 同样一条链路在 OVN：`ovn-nbctl lsp-add sw p1` → 写 NB → 返回；northd 的引擎看到 NB 变了 → 重编 lflow → 写 SB；ovn-controller 看到 SB 变了 → 翻译 → 写 OVS 的 OpenFlow。",
        "⑨ 在 Kubernetes 里：`kubectl-ko nbctl show` → 拼 cobra 命令 → 发现 `ovn-nb-leader=true` 的 Pod → RemoteCommand 进它的 `ovn-central` 容器 → 跑 `ovn-nbctl show`。",
        "⑩ 所以「命令行能敲通」只证明「数据库连得上」；「配置生效」要看三层守护进程的日志与下一层的表。这是运维最常踩的时间差。",
    ],
    "why": [
        ("t", "为什么 ovs-vsctl 的提交是「阻塞」的，而 ovs-appctl 是一次性的"),
        ("x", "因为两者面对的东西不同。ovs-vsctl 要知道「这次写到底成没成功」——数据库有并发（别的进程也在写），"
              "提交可能因为 seqno 过期而被拒（`TXN_TRY_AGAIN`），所以要阻塞等服务器的确认，失败还得重试。"
              "appctl 发的是只读请求，没有并发冲突可言，一问一答就够了。"),
        ("t", "为什么 OVN 要单独做一个 ovn-dbctl.c 给 nbctl / sbctl 共用"),
        ("x", "因为这两个工具 90% 的逻辑是一样的：选项解析、IDL 等待、事务提交、`--wait` 的轮询、"
              "以及「命令执行完要等数据库把这次改动广播回来」的那段。差别只有默认库、可用的命令表和个别选项。"
              "抽出来做个共享 main loop，两边各自只注册自己的命令表，就不会出现「nbctl 支持 --dry-run 而 sbctl 忘了支持」这种漂移。"),
        ("t", "为什么 kubectl-ko 要做「找 leader」和「找节点」两种寻址"),
        ("x", "因为要执行的东西本来就分两类。"
              "`nbctl / sbctl / ic-nbctl / ic-sbctl` 操作的是「全局唯一的数据库」——必须打在 leader 上，打在从库上命令会失败（只读）。"
              "`vsctl / ofctl / dpctl / appctl` 操作的是「本机那一份」——必须落在指定节点上，打错节点看到的是别的机器的流表。"
              "源码里 `leader()` 用标签选，`nodeTarget()` 用 node 名 + `app=` 标签选，正是这两种寻址的体现。"),
        ("t", "为什么会有 ovn-trace 这种「不改任何东西」的工具"),
        ("x", "因为 OVN 的流表是编译出来的、层层展开的，"
              "光看 SB 的 Logical_Flow 很难回答「我这个包到底会怎么走」——那是几十条 pipeline 的合流。"
              "ovn-trace 做的事是：在用户态拿一条包描述，按 pipeline 逐张表匹配、执行动作，把每一步打印出来。"
              "它不发包、不写库，纯仿真。同类的是 OVS 的 `ofproto/trace`——两者都是「先算给你看，再去抓包」。"),
    ],
    "pitfalls": [
        ("以为 ovs-vsctl 写成功 = 立刻生效",
         "它只代表数据库那一行改了。ovs-vswitchd 要等 IDL 下一轮同步、`bridge_reconfigure` 走完才把新配置推给 datapath。"
         "中间有几十到几百毫秒的窗口（批量改配置时更久）。验证要看下一层的表（`ovs-ofctl dump-flows` / `ovs-dpctl dump-flows`）。",
         "ovs:utilities/ovs-vsctl.c:do_vsctl"),
        ("以为 ovs-dpctl 和 ovs-ofctl 看的是同一张表",
         "ovs-ofctl dump-flows 看的是 ofproto 的软件流表（OpenFlow 表），"
         "ovs-dpctl dump-flows 看的是 datapath 里的流（内核或用户态）。"
         "首包刚上送、还没 flow_put 时，前者有、后者没有；revalidator 没来得及删时，后者有、前者已无。",
         "ovs:lib/dpctl.c:dpctl_dump_flows"),
        ("把 `ovs-appctl -t` 当成「选数据库」",
         "`-t` 选的是**进程**（读它的 pidfile 拼 socket），不是数据库。它根本不读 OVSDB。"
         "所以 `ovs-appctl -t ovsdb-server` 能看到 ovsdb-server 自己的运行态（比如 `ovsdb-server/memory-trim`），"
         "那也不是在读写它的表。",
         "ovs:utilities/ovs-appctl.c:connect_to_target"),
        ("在 ovn-nbctl 上敲 `--no-wait` 以为只是「不等回显」",
         "在 OVN 里 `--wait` / `--no-wait` 的语义是「命令执行完要不要等数据库把这次改动**广播回来**（等这一版 seqno 到达）」。"
         "不加 --no-wait 时，`lsp-add` 返回后紧接着 `lsp-list` 能立刻看到新端口；加了可能看不到——不是失败，是还没同步。",
         "ovn:utilities/ovn-dbctl.c:328"),
        ("以为 kubectl-ko 是本地工具，不依赖集群",
         "它全靠 Kubernetes API 才能工作（values.yaml 里另有一个 `kubectl-ko-node-agent` 专门给「没有 kube-ovn-cni/ovs-ovn 容器的节点」兜底）。"
         "集群 API 不通、或者 `--kube-ovn-namespace` 指错，所有子命令都动不了。",
         "kube-ovn:pkg/ko/command.go:addControlCommands"),
    ],
})


# ---------------------------------------------------------------- 模块 9
MODULES.append({
    "id": "m9",
    "nav": "构建、测试与调试",
    "tag": "BUILD · TEST · DEBUG",
    "title": "三个仓库三种测试法：autotest、pcap 比对、ginkgo + 真集群",
    "lead": "最后一节讲「怎么验证自己看懂了」。"
            "OVS 用 GNU autotest：一堆 `.at` 脚本起真实的 ovs-vswitchd、建 dummy 网卡、再 `ovs-vsctl` / `ovs-appctl` 断言；"
            "OVN 沿用同一套，但加了一个很聪明的约定——`OVN_CHECK_PACKETS` 把抓到的包和期望的十六进制逐字节比；"
            "Kube-OVN 是 Go，单测 + 把 ovs 关进 docker 的 `ovs-sandbox` 目标 + 一堆在真实 kind/k8s 集群上跑的 ginkgo e2e。"
            "调试入口则是另一条线：`ofproto/trace`、`ovn-trace`、`kubectl-ko diagnose`——"
            "它们共同的思想是「先在用户态把路径算一遍，再决定要不要抓包」。",
    "analogy": "三种测试法像三种验货方式。"
            "OVS 的 autotest 是「把整条流水线开起来跑一遍」：真起进程、真建桥、真发包，"
            "然后看 `ovs-ofctl dump-flows` 里有没有那一条。慢，但什么都能验到。"
            "OVN 的 pcap 比对是「拿标准样品逐粒对」：发一个包，把抓到的 pcap 里那个包的字节展开成十六进制，"
            "和脚本里写死的一串字符逐位比——多一个字节、改一个 MAC 都会红。"
            "Kube-OVN 的 e2e 是「请真人来柜台办一笔业务」：在真的集群里建 Pod、建 Subnet、建 VPC，"
            "然后 `kubectl exec` 进去 ping 一下。最慢，但只有它能证明「整条链路在真环境里通」。",
    "def": "构建：OVS / OVN 都是 autotools——`configure.ac` 里一串 `OVS_CHECK_*` 宏决定编什么（`OVS_CHECK_COVERAGE`、"
           "`OVS_CHECK_NDEBUG`、`OVS_CHECK_DPDK`、`OVS_CHECK_VALGRIND` 等）。"
           "测试：OVS 的 `tests/automake.mk` 里 `TESTSUITE_AT` 列了 33 个 `.at` 文件（目录下共 115 个 `.at`），"
           "宏在 `tests/ovs-macros.at`（`OVS_WAIT` / `OVS_WAIT_UNTIL` / `OVS_DAEMONIZE`）与 `tests/ofproto-macros.at`（`OVS_VSWITCHD_START`）；"
           "OVN 的 `tests/automake.mk` 里 `TESTSUITE_AT` 是 26 个 `.at`（目录下 46 个），"
           "四个 `COMMON_MACROS_AT` 直接复用 OVS 的宏，再加自己的 `OVN_CHECK_PACKETS` / `OVN_CLEANUP` / `OVN_FOR_EACH_NORTHD`。"
           "Kube-OVN 是 Go：`makefiles/ut.mk` 的 `ut` 目标跑 `go test`（`-coverprofile`），`cover` 只跑 `pkg/ovs pkg/util pkg/ipam`，"
           "`ovs-sandbox` 目标是 docker 起一个装了 ovs 的容器给 `pkg/ovs` 的单测用（因为那些测试真的调 ovs-vsctl）；"
           "`makefiles/e2e.mk` 是 ~34 个 ginkgo 目标，按「测什么」分（conformance / netpol / ipsec / bgp …），"
           "`build.mk` 的 `gen-crd` / `verify-crd` 管代码生成，`build-go` 编译。",
    "purpose": [
        ("t", "为什么 OVS 敢用「起真进程」的集成测试，而不是只写单测"),
        ("x", "因为 OVS 的核心正确性在「多个进程 + 内核/用户态 datapath + 数据库」的交互里："
              "流表装没装、upcall 有没有触发、revalidator 有没有把旧流删掉——这些用 mock 测不出来。"
              "autotest 的做法是给每个用例一个临时目录，起 ovsdb-server + ovs-vswitchd（用 dummy 网卡，不需要 root 也不需要真网卡），"
              "再用 `ovs-vsctl` 配置、用 `ovs-appctl ofproto/trace` 或真发包验证。"
              "`OVS_WAIT_UNTIL` 这种「最多等 N 秒、每秒轮一次」的宏就是为这种异步系统准备的——不能 `sleep 1` 了事。"),
        ("t", "为什么 OVN 的测试要逐包比对 pcap"),
        ("x", "因为 OVN 的产物是「包长什么样」：封装的 Geneve 头、改写的 MAC、加上的选项，任何一个字节错都是 bug，"
              "而这些错误在「ping 通不通」层面是看不出来的（多一个 VLAN tag 也可能照样通）。"
              "`OVN_CHECK_PACKETS` 把 pcap 拆开、把每个包转成 hex 字符串，和期望值逐字节比；"
              "一个包不对就打印 diff。这让「封装格式」「选项顺序」「校验和」这类细节都能被回归测试钉住。"),
        ("t", "为什么 Kube-OVN 的 e2e 要分成几十个目标，而不是一个 `make e2e`"),
        ("x", "因为它的 e2e 依赖真实集群能力：有的要 DPDK、有的要 IPsec、有的要 BGP、有的要 kind 里装多套 CNI、"
              "有的要 KubeVirt 装 VM。把这些都塞进一个目标，跑一次要几小时，没人会跑。"
              "拆开之后，「改了一个 netpol 的代码」就只跑 `kube-ovn-anp-e2e` 这类子集。"
              "代价是 CI 要维护一张「哪个 PR 该跑哪些目标」的映射表——这也是源码里 e2e 目标这么多、"
              "每个目标都带一串 `E2E_*` 环境变量的原因。"),
        ("t", "为什么调试工具都是「trace」而不是「抓包」"),
        ("x", "因为抓包只能告诉你「包长这样」，trace 能告诉你「它为什么长这样」。"
              "`ofproto/trace` 在用户态把一张 OpenFlow 表从头走到尾，打印每一步匹配了哪条流、执行了什么动作；"
              "`ovn-trace` 更上一层，从逻辑流表开始走。"
              "排障正确顺序是：先 trace（几秒，无副作用），确认「按理应该走哪」；再抓包，看「实际是不是这么走」。"
              "反过来先抓包，往往对着一堆 pcap 不知道从哪看起。"),
    ],
    "files": [
        ("ovs:configure.ac::#OVS_CHECK_COVERAGE", "configure.ac 里的构建开关宏之一：`--enable-coverage` 打开 gcov。类似的还有 ndebug / usdt / af-xdp / dpdk / valgrind。"),
        ("ovs:configure.ac::#OVS_CHECK_NDEBUG", "`--enable-ndebug`：关掉调试期断言以换性能。它是编译期的事，和运行时参数是两码事。"),
        ("ovs:configure.ac::#OVS_CHECK_DPDK", "`--with-dpdk` 这条线：决定了 dpif-netdev 的 DPDK 部分编不编进来。"),
        ("ovs:tests/automake.mk::#TESTSUITE_AT =", "autotest 的入口文件清单从这里开始（`testsuite.at` 起，共 33 个 `.at` 被 `m4_include`）。"),
        ("ovs:tests/automake.mk::#check-local", "`make check` 真正的入口：先构建 testsuite，再跑它。"),
        ("ovs:tests/ovs-macros.at::#m4_define([OVS_WAIT_UNTIL]", "「等到某条件成立，最多 N 秒」的轮询宏。异步系统的测试全靠它，禁止裸 sleep。"),
        ("ovs:tests/ovs-macros.at::#m4_define([OVS_WAIT]", "上面那个的简写形式（条件成立就过，不成立就反复查）。"),
        ("ovs:tests/ovs-macros.at::#m4_define([OVS_DAEMONIZE]", "把一个前台命令包成后台守护并记下 pid，测试结束时统一清理。"),
        ("ovs:tests/ofproto-macros.at::#m4_define([OVS_VSWITCHD_START]", "起一套 ovsdb-server + ovs-vswitchd（dummy 网卡）的脚手架。几乎所有用例第一行都是它。"),
        ("ovs:tutorial/ovs-sandbox:1", "ovs-sandbox：交互式的沙箱脚本。不用 `make check` 也能起一套隔离的 OVS 来玩（学习/复现 bug 用）。"),
        ("ovs:utilities/checkpatch.py::#def print_error", "提交补丁前的风格检查器（缩进、行宽、commit message 等）。不是测试，但 `make check` 会跑。"),
        ("ovs:Documentation/internals/contributing/coding-style.rst::#coding style", "编码风格文档：为什么 OVS 的 C 写成这样（比如注释用 `/* */`、不用 C99 的声明混排）。"),
        ("ovn:tests/automake.mk::#TESTSUITE_AT =", "OVN 的 `.at` 清单（26 行起）。`COMMON_MACROS_AT` 在它上面：直接 include OVS 的 ovs-macros.at / ofproto-macros.at。"),
        ("ovn:tests/ovn-macros.at::#m4_define([OVN_CHECK_PACKETS]", "逐包比对：把 pcap 里的包转成 hex 串，与期望文本逐个比。OVN 测试的看家宏。"),
        ("ovn:tests/ovn-macros.at::#m4_define([OVN_CLEANUP]", "把 northd / controller / vswitch / dbs / sbox 全停掉并清目录，每个用例结尾都挂它。"),
        ("ovn:tests/ovn-macros.at::#m4_define([OVN_FOR_EACH_NORTHD]", "同一用例跑两遍：一遍走「northd 编完下发」，一遍走「ovn-controller 自己算」的 lflow cache 路径。"),
        ("ovn:tests/ovn-macros.at::#m4_define([OVN_CLEANUP_DBS]", "清数据库：每个用例单独一套 ovn-nb / ovn-sb，跑完就丢。"),
        ("kube-ovn:Makefile::#include makefiles", "顶层 Makefile：把 build / ut / kind / talos / e2e 五个 makefile include 进来。"),
        ("kube-ovn:makefiles/ut.mk::#ut:", "单测入口：`go test -coverprofile` 扫 `./cmd/... ./pkg/...`（跳过自动生成的 client 包），再加三个 nat gateway 的脚本测试。"),
        ("kube-ovn:makefiles/ut.mk::#cover:", "只对 `pkg/ovs`、`pkg/util`、`pkg/ipam` 跑覆盖率（这三块有可测的纯逻辑）。"),
        ("kube-ovn:makefiles/ut.mk::#ipam-bench:", "IPAM 的基准测试（`-bench='^BenchmarkIPAM'`）。IPAM 是纯内存算法，适合压。"),
        ("kube-ovn:makefiles/ut.mk::#ovs-sandbox:", "起一个装了 ovs 的 docker 容器（`ut-ovs-sandbox`）给 `pkg/ovs` 的单测用——那些测试真的在敲 ovs-vsctl。"),
        ("kube-ovn:makefiles/build.mk::#gen-crd:", "代码生成：从 CRD / ovsdb schema 生成 Go 类型与 client（libovsdb modelgen 那套）。"),
        ("kube-ovn:makefiles/build.mk::#verify-crd:", "校验生成物与源码一致（CI 用，防止改了 YAML 忘了重新生成）。"),
        ("kube-ovn:makefiles/build.mk::#build-go:", "真正的 `go build`：编译全部二进制到 `dist/images/`。"),
        ("kube-ovn:makefiles/e2e.mk::#e2e:", "e2e 的总目标（指向 kube-ovn-conformance-e2e），下面还有 ~34 个按能力拆的子目标。"),
        ("kube-ovn:makefiles/e2e.mk::#KUBECONFIG", "e2e 用的集群凭据来源；旁边 `E2E_IP_FAMILY` / `E2E_NETWORK_MODE` 决定矩阵。"),
    ],
    "params": [
        ("--enable-coverage", "false（默认不开）",
         "ovs:configure.ac::#OVS_CHECK_COVERAGE",
         "编出带 gcov 的版本。开了 OVS 会在运行时写 .gcda，配合 `make check-lcov` 出覆盖率报告。排障时别开——慢一倍。"),
        ("--enable-ndebug", "false（默认带断言）",
         "ovs:configure.ac::#OVS_CHECK_NDEBUG",
         "关掉 `ovs_assert` 这种调试断言以换性能。生产包一般开它，但「线上偶发崩溃」时把它关掉会丢线索，所以调试包要保留。"),
        ("--with-dpdk", "不指定则不编 DPDK 支持",
         "ovs:configure.ac::#OVS_CHECK_DPDK",
         "决定 `dpif-netdev` 里的 DPDK 代码编不编进来。没编进来的二进制，`dpdk-init` 设了也没用（这正是 m1 里那个「设了没用」的根源）。"),
        ("E2E_NETWORK_MODE", "未在源码中确认默认值（由 e2e.mk 的变量赋值决定）",
         "kube-ovn:makefiles/e2e.mk::#E2E_NETWORK_MODE",
         "e2e 的网络模式矩阵（overlay / underlay 等）。改它决定跑哪一类用例。要看默认值请直接看 e2e.mk 第 9 行附近的赋值。"),
        ("E2E_IP_FAMILY", "未在源码中确认默认值（由 e2e.mk 的变量赋值决定）",
         "kube-ovn:makefiles/e2e.mk::#E2E_IP_FAMILY",
         "e2e 的地址族矩阵（IPv4 / IPv6 / dual）。"),
        ("COVERPROFILE", "profile.cov（ut.mk 里写死输出名）",
         "kube-ovn:makefiles/ut.mk::#ut:",
         "`make ut` 的覆盖率输出文件。注意 `ut` 目标会跳过 `pkg/client`（生成代码，覆盖率没意义）。"),
        ("--enable-coverage（OVN）", "false（默认不开）",
         "ovn:m4/ovn.m4::#OVN_CHECK_COVERAGE",
         "OVN 侧的覆盖率开关，定义在 m4/ovn.m4 而不是 configure.ac。"
         "开启时它会把 CFLAGS 里的 -O2 摘掉——源码注释解释得很实在："
         "不摘掉优化，覆盖率数据就没法用。这也是「开了 coverage 的构建不能拿来测性能」的原因。"),
        ("--enable-valgrind（OVN）", "取决于头文件是否存在",
         "ovn:m4/ovn.m4::#OVN_CHECK_VALGRIND",
         "注意它不是开关，而是 `AC_CHECK_HEADERS([valgrind/valgrind.h])`——"
         "装了就自动带上，没装就没有。所以「同一个源码树在两台机器上编出来的行为不一样」是可能的。"),
        ("--enable-perf-event（OVN）", "取决于头文件是否存在",
         "ovn:m4/ovn.m4::#OVN_CHECK_PERF_EVENT",
         "同样是探测式：找 `linux/perf_event.h`。这决定了 OVN 的性能采样能力在不在，"
         "和 valgrind 一样属于「环境决定功能」，不是你能用参数打开的。"),
    ],
    "flow": [
        "① `make check`（OVS）→ `tests/automake.mk` 的 `check-local` 构建 `tests/testsuite`（把 33 个 `.at` 用 m4 展开成一个 shell 脚本）。",
        "② 每个用例是一个 shell 片段：起 `OVS_VSWITCHD_START`（ovsdb-server + ovs-vswitchd，dummy 网卡）→ `ovs-vsctl add-br` → 断言。",
        "③ 断言异步结果用 `OVS_WAIT_UNTIL`（轮询）而不是 sleep；失败时自动把日志和流表打出来。",
        "④ OVN 的用例同样起一整套（northd + controller + ovs），但多一步：发一个包、抓 pcap、`OVN_CHECK_PACKETS` 逐字节比。",
        "⑤ `OVN_FOR_EACH_NORTHD` 让同一个用例跑两遍，验证「northd 算」和「controller 自己算（lflow cache）」两条路结果一致。",
        "⑥ Kube-OVN：`make ut` 跑单测（纯逻辑 + 需要 ovs 的进 `ovs-sandbox` 容器）；改了 CRD 先 `make gen-crd`。",
        "⑦ 改完要连集群验证：在 kind 上起集群 → `make kube-ovn-conformance-e2e`（或按改动挑子目标）→ ginkgo 跑真实 Pod。",
        "⑧ 调试：`ovs-appctl ofproto/trace` 给一条包描述，看它在本机 OpenFlow 表里怎么走；`ovn-trace --summary` 看它在逻辑流表里怎么走；",
        "⑨ 对上了再抓包（tcpdump / `kubectl-ko capture`）；对不上就是流表本身错了，回到 m4/m5 查翻译。",
    ],
    "why": [
        ("t", "为什么 OVS 用 autotest（shell 脚本）而不是 C 单测框"),
        ("x", "因为要测的是「进程之间的关系」，不是「一个函数算得对不对」。"
              "shell 脚本天生擅长「起进程、等状态、敲命令、比输出」；"
              "而且测试用例本身就是文档——你看一个 `.at` 文件就能明白「这个功能在命令行上怎么用」。"
              "代价是没有类型检查、cases 之间可能互相影响，所以每个用例都在独立的临时目录里跑。"),
        ("t", "为什么 OVN 的 `OVN_CHECK_PACKETS` 要用 pcap 而不是「看结果对不对」"),
        ("x", "因为 OVN 是个「改包」的系统——它做的事就是加封装、改 MAC、插选项。"
              "这类 bug 的表现往往不是「不通」而是「通了但不对」（比如多了个不该有的 option、"
              "VLAN tag 多了一层但两端刚好都认）。只有逐字节比才能钉住这种。"
              "而且 pcap 格式是标准的，`tcpdump -r` 人眼也能看，失败时好排查。"),
        ("t", "为什么 Kube-OVN 的单测要把 ovs 装进 docker 里"),
        ("x", "因为 `pkg/ovs` 这一层的函数签名就是「调 ovs-vsctl / ovs-ofctl 改 OVSDB」——"
              "它们没有纯逻辑可 mock（mock 了就变成测 mock）。"
              "源码的做法是 `make ovs-sandbox` 起一个特权容器、里面有真的 ovs，"
              "再让单测在容器里跑，这样测的是「拼出来的 ovs-vsctl 命令对不对、落库结果对不对」。"),
        ("t", "为什么 CI 里 `verify-crd` 和 `build-go` 是两个独立目标"),
        ("x", "因为 Kube-OVN 有一大批「从 YAML / schema 生成的 Go 代码」（CRD 类型、libovsdb 的表模型）。"
              "改了 YAML 忘了重生成，代码能编过但运行时行为不对（字段对不上）。"
              "所以 CI 里单拎一个 `verify-crd`：重新生成一遍，看 `git diff` 是否为空。空了才算过。"
              "这是「生成代码入库」这种做法的标配守卫。"),
    ],
    "pitfalls": [
        ("把 `make check` 跑通当成「代码没问题」",
         "OVS 的 autotest 覆盖的是「单机、dummy 网卡、不开 DPDK」的路径。DPDK、硬件卸载、"
         "真实内核 datapath（system 类型）都要另外的 `SYSTEM_*` 测试套件，而且要 root 和真网卡。"
         "`tests/automake.mk` 里 `SYSTEM_KMOD_TESTSUITE` / `SYSTEM_DPDK_OFFLOADS_TESTSUITE` 这些变量就是为此存在的。",
         "ovs:tests/automake.mk::#TESTSUITE_AT ="),
        ("以为 OVN 的测试只测 northd",
         "`OVN_FOR_EACH_NORTHD` 的两条腿分别是「northd 编出来的 Logical_Flow」和「ovn-controller 用 lflow cache 自己算」。"
         "只跑一遍会漏掉另一条路径的差异——这类不一致是 OVN 里很典型的一类 bug。",
         "ovn:tests/ovn-macros.at::#m4_define([OVN_FOR_EACH_NORTHD]"),
        ("在 `pkg/ovs` 的单测里看到「ovs-vsctl not found」以为是代码坏了",
         "那组测试要求本机有 ovs 工具，所以 ut.mk 专门有个 `ovs-sandbox` 目标在容器里跑。"
         "在裸机直接 `go test ./pkg/ovs` 会失败，是环境问题不是代码问题。",
         "kube-ovn:makefiles/ut.mk::#ovs-sandbox:"),
        ("排障时先抓包",
         "顺序反了。`ofproto/trace` / `ovn-trace` 是纯用户态仿真、无副作用、几秒出结果；"
         "抓包要复现、要选网卡、要装 tcpdump，拿到 pcap 还要人肉看。"
         "先 trace 确认「按流表该走哪」，再抓包看「实际走没走」，最后才看「包长对不对」。",
         "ovs:ofproto/ofproto-dpif-trace.c:ofproto_unixctl_trace"),
        ("以为 `ovs-ofctl dump-flows` 看到的流就是内核里的流",
         "一个是 ofproto 的软件表（OpenFlow 语义），一个是 datapath 的流（实际执行）。"
         "排障时两个都要看：软件表对、datapath 没有 → 首包还没来；datapath 有、软件表没了 → revalidator 还没删。",
         "ovs:lib/dpctl.c:dpctl_dump_flows"),
    ],
})


# ---------------------------------------------------------------- 主流程动画（15 段）
# 每段：n 序号 / phase 大阶段 / actor 谁在做 / title / loc 源码 / io 输入→输出 / why 卡住看什么 / fast 是否稳态快路径
STEPS = [
    {"n": 1, "phase": "触发", "actor": "kubelet", "title": "调 CNI 插件",
     "loc": "kube-ovn:cmd/cni/cni.go:cmdAdd",
     "io": "Pod sandbox 就绪 → 执行 /opt/cni/bin/kube-ovn（参数 K8S_POD_NAME/NAMESPACE/UID）",
     "why": "看 /var/log/kubelet.log 里有没有 plugin type=kube-ovn 的调用记录；CNI 配置文件在 /etc/cni/net.d/ 下。",
     "fast": False},
    {"n": 2, "phase": "触发", "actor": "CNI 插件", "title": "LockOSThread 后发 Add 请求（PrepareOnly=true）",
     "loc": "kube-ovn:cmd/cni/cni.go:cmdAdd",
     "io": "netconf + args → 通过 unix socket 发给本机 daemon 的 POST /api/v1/add",
     "why": "RPC 失败会包成 ErrTryAgainLater（kubelet 会重试）。socket 路径默认 /run/openvswitch/kube-ovn-daemon.sock，连不上先看这个文件在不在。",
     "fast": False},
    {"n": 3, "phase": "规划", "actor": "kube-ovn-cni daemon", "title": "handleAdd：等 controller 把 annotation 写好",
     "loc": "kube-ovn:pkg/daemon/handler.go:handleAdd",
     "io": "CniRequest → 读 Pod annotation 里的 ip / mac / subnet / gateway → CNIPlan",
     "why": "annotation 还没写就隔 1 秒重试。卡在这一步说明 reconcile 没跑完，去看 controller 日志而不是 CNI。",
     "fast": False},
    {"n": 4, "phase": "规划", "actor": "CNI 插件", "title": "拿到 CNIPlan，挂上心跳与 Pod watch",
     "loc": "kube-ovn:pkg/cni/plan.go:cniResponseForPlan",
     "io": "CniResponse{Plan} → executor + 后台 goroutine（WatchPodWithUID / Health 每 2s）",
     "why": "daemon 重启或 Pod 被删时，后台 watch 会取消执行上下文——这是 v1.18 生命周期处理的关键。",
     "fast": False},
    {"n": 5, "phase": "执行", "actor": "CNI 插件", "title": "按 plan 配网卡：veth / netns / OVS 端口",
     "loc": "kube-ovn:pkg/cni/execution_linux.go:configureNic",
     "io": "CNIPlan → veth pair、容器侧 IP/路由、宿主机侧塞进 OVS 网桥（iface-id=逻辑端口名）",
     "why": "这一步失败会回滚（rollbackConfiguredPlan）。常见报错：netns 进不去、OVS 端口名冲突、地址已被占。",
     "fast": False},
    {"n": 6, "phase": "编排", "actor": "kube-ovn-controller", "title": "reconcile Pod：选 Subnet、IPAM 取地址、写 annotation",
     "loc": "kube-ovn:pkg/controller/pod.go:handleAddOrUpdatePod",
     "io": "Pod 事件 → 读 Subnet CRD → 分配 IP → 写回 Pod annotation",
     "why": "这条线与 CNI 是并行的：annotation 没写出来，第 3 步就一直等。看 controller 日志里有没有 reconcile 报错。",
     "fast": False},
    {"n": 7, "phase": "编排", "actor": "kube-ovn-controller", "title": "写 OVN NB 的 Logical_Switch_Port",
     "loc": "kube-ovn:pkg/controller/ovsdb_tables.go:createLogicalSwitchPort",
     "io": "Pod 网络参数 → NB.Logical_Switch_Port{name, addresses, external_ids}",
     "why": "逻辑端口名 = iface-id。这一步写完，OVN 才知道网络里多了一个口。",
     "fast": False},
    {"n": 8, "phase": "编译", "actor": "ovn-northd", "title": "把 NB 对象编译成 SB 的 Logical_Flow",
     "loc": "ovn:northd/lflow-mgr.c:lflow_table_sync_to_sb",
     "io": "NB（意图）→ lflow_table 增量重算 → SB.Logical_Flow（每行带 pipeline / stage / priority）",
     "why": "只有持有 ovn_northd 锁的那个 northd 在写 SB。怀疑 northd 没动作先看锁有没有被抢。",
     "fast": False},
    {"n": 9, "phase": "翻译", "actor": "ovn-controller", "title": "lflow_run：把本机相关的 Logical_Flow 翻成 OpenFlow",
     "loc": "ovn:controller/lflow.c:lflow_run",
     "io": "SB.Logical_Flow + 本机 Port_Binding → OpenFlow 表（逻辑端口号换成本机 ofport）",
     "why": "增量引擎只重算变了的 flow。查 /var/log/ovn/ovn-controller.log 里的 recompute / lflow 相关记录。",
     "fast": False},
    {"n": 10, "phase": "翻译", "actor": "ovn-controller", "title": "ofctrl_put：把差异推成 FlowMod 写给 OVS",
     "loc": "ovn:controller/ofctrl.c:ofctrl_put",
     "io": "desired flow table → 差异 → OpenFlow 1.5 的 OFPT_FLOW_MOD（经 OVSDB 的 Open_vSwitch 连接）",
     "why": "只在 ofctrl_can_put 成立时才推。OVS 没起或 idl 没同步完时，会看到 ofctrl 的 backlog 在涨。",
     "fast": False},
    {"n": 11, "phase": "安装", "actor": "ovs-vswitchd", "title": "handle_flow_mod：装进 ofproto 软件表（datapath 还没有）",
     "loc": "ovs:ofproto/ofproto.c:handle_flow_mod",
     "io": "FlowMod → ofproto 表 → rule_construct（只算，不等价于写 datapath）",
     "why": "这是最反直觉的一点：软件表有了，内核（或用户态 dpif）里还没有流。要等第一个包来问。",
     "fast": False},
    {"n": 12, "phase": "慢路径", "actor": "数据面 → ovs-vswitchd", "title": "首包不命中 → upcall → handle_upcalls",
     "loc": "ovs:ofproto/ofproto-dpif-upcall.c:handle_upcalls",
     "io": "datapath 里找不到匹配 → 包交给 handler 线程 → process_upcall",
     "why": "upcall 的速率就是慢路径的速率。大量 upcall 说明流表没装住（或流量太散），看 upcall/show。",
     "fast": False},
    {"n": 13, "phase": "慢路径", "actor": "ovs-vswitchd", "title": "xlate_actions：走完 OpenFlow 表，算动作 + 装流",
     "loc": "ovs:ofproto/ofproto-dpif-xlate.c:xlate_actions",
     "io": "包的 flow → 逐表匹配 → odp actions → dpif_flow_put 把结果写成 datapath 流",
     "why": "这一步同时做两件事：算出「这个包怎么改」，以及「记住这个配方」。xlate 失败会给包一个 drop。",
     "fast": False},
    {"n": 14, "phase": "快路径", "actor": "datapath", "title": "后续包直接命中 datapath 流（不再上送）",
     "loc": "ovs:lib/dpif.c:dpif_flow_put",
     "io": "五元组命中已装的流 → 直接执行 odp actions → 从出端口发走",
     "why": "这才是稳态。命中率看 `ovs-dpctl dump-flows` 的 used 与 stats 计数，或 pmd-perf-show。",
     "fast": True},
    {"n": 15, "phase": "快路径", "actor": "对端主机 OVS", "title": "Geneve 出隧道 → 对端解封装 → 再查本机流表",
     "loc": "ovn:controller/encaps.c:encaps_run",
     "io": "本机出端口是 tunnel port → Geneve 封装 → 对端 ovn-controller 已建好的 tunnel 流命中 → 送到目标 Pod",
     "why": "跨主机不通：先看两端 encaps 建的 tunnel port 有没有、Chassis Encap 的 IP 对不对、geneve 端口 6081 通不通。",
     "fast": True},
]


# ---------------------------------------------------------------- 结构体说明（p10 用）
STRUCT_NOTES = {
    "udpif": "一个 datapath 的 upcall/重验证上下文：线程数组（handlers / revalidators）、已用的流数、flow_limit、dump/put 队列都在这里。看它是为了回答「这台机器上有几个 handler 线程」。",
    "upcall": "一次「包上送」的载荷：从 datapath 读上来的 flow/mask/ufid、对应包、以及 fitness（这份 key 与 OpenFlow 语义的贴近程度）。",
    "udpif_key": "用户态记的一条流：ufid 是主键，key/mask 是 datapath 的匹配键，state 记录「已装」还是「已删但还没回收」。",
    "xlate_ctx": "翻译一趟的上下文：输入 xin、输出 xout、当前深度、当前表号、递归/隧道/CT 的标志。理解 OVS 的「一次 xlate 走完所有表」就靠它。",
    "bridge": "ovs-vswitchd 里「一个桥」的运行时对象：cfg 是 OVSDB 那一行的镜像、ofproto 是 OpenFlow 侧的实例、ports 是端口数组。",
    "dp_netdev_pmd_thread": "用户态数据面（netdev）的一个 PMD 线程：绑在哪个核、掩码是什么、流缓存（flow_cache）与 flow_table。",
    "dp_netdev_flow": "用户态数据面里的一条流：原始 flow、ufid、pmd_id（是否独占某个核）、dpcls 节点。",
    "dpcls_subtable": "dpcls 的一个子表：一组掩码相同的规则 + 一个 lookup_func（可能是编译出来的专门匹配函数）。",
    "dfc_cache": "用户态数据面的两级缓存：EMC（整包精确）与 SMC（按掩码的少量条目）。都在这一个结构里。",
    "ovn_flow": "ovn-controller 看的「一条 OpenFlow」：table_id / priority / match / ofpacts / cookie，它才是 ofctrl 推给 OVS 的最小单位。",
    "lflow_ctx_in": "ovn-controller 翻译一趟的输入：各种 SB 表索引、本机 Chassis / Encap、CT 区段配置、是否在追踪模式。",
    "lflow_table": "northd 内存里的逻辑流表：entries（按 hash 索引）与 max_seen_lflow_size（历史上最大多少条，用来估容量）。",
    "engine_node": "增量引擎的一个节点：name / 输入数组 / 三个回调（run / needs_input_change / clear） / state / stats。函数指针被扫描器跳过，所以字段数看起来偏少。",
    "worker_pool": "并行编译的工作池：size、线程控制数组、完成的信号量。northd --n-threads 改的就是它的大小。",
    "CniRequest": "CNI 插件发给 daemon 的请求：谁（Pod 名/ns/UID/容器 ID）、在哪个 netns、配哪张网卡、是否 PrepareOnly。",
    "CNIPlan": "daemon 算给插件执行的一份完整计划：IP/MAC/路由/网关/MTU/网卡类型（veth/sriov/dpdk）+ QoS + 各种开关。47 个字段，是 CNI 新模型的核心。",
    "CniResponse": "daemon 回给插件的响应外壳：Plan + 执行结果 + 错误信息。",
    "CNIExecutionResult": "插件执行完回传给 daemon 的结果（宿主机侧网卡名、容器侧网卡名、生成的接口 UUID），用于 commit 与回滚。",
}


# ---------------------------------------------------------------- 自检清单（p13 用）
CHECKLIST = [
    ("三层之间只通过数据库通信，没有 RPC",
     "源码支撑", ["ovs:ovsdb/ovsdb-server.c:main", "ovn:controller/ovn-controller.c:main"],
     "Kube-OVN 只连 NB（ovn-nb-addr），northd 只连 NB/SB，ovn-controller 只连 SB 与本地 OVSDB。没有跨层调用的链接库。"),
    ("OVS 的 handler/revalidator 默认线程数是 CPU 核数的函数，不是常数",
     "源码支撑", "ovs:ofproto/ofproto-dpif-upcall.c:udpif_set_threads",
     "revalidator 默认 = 核数/4 + 1；显式设了 handler 数后 revalidator 默认 = 核数 − handler 数。两个参数联动。"),
    ("写一条 FlowMod 之后，datapath 里立刻有流",
     "推断", "ovs:ofproto/ofproto-dpif.c:rule_construct",
     "不对。rule_construct 只做 rule_check 与统计初始化，不含 dpif_flow_put；datapath 流由首包 upcall 经 xlate 生成。这条是从代码里「没有调用」推出的，属否定性证据。"),
    ("northd 是全局单写者，靠 SB 上的锁选出来",
     "源码支撑", "ovn:northd/ovn-northd.c::#ovsdb_idl_set_lock(ovnsb_idl_loop.idl, \"ovn_northd\")",
     "锁名 ovn_northd，加在 SB 上；只有 has_lock 的 northd 才写 SB。"),
    ("Kube-OVN 的 CNI 新模型：插件不算，只执行 daemon 给的 plan",
     "源码支撑", "kube-ovn:pkg/daemon/handler.go:209",
     "handler 里 `if !podRequest.PrepareOnly` 直接回 415 StatusUpgradeRequired，旧调用方式被拒。"),
    ("ovs-vsctl 是同步事务：返回 0 = 数据库落盘，不等于配置生效",
     "源码支撑", "ovs:utilities/ovs-vsctl.c:do_vsctl",
     "do_vsctl 末尾用 ovsdb_idl_txn_commit_block 阻塞等结果；之后要等 ovs-vswitchd 的下一轮 IDL 同步与 bridge_reconfigure。"),
    ("ovs-appctl 默认连 ovs-vswitchd，ovn-appctl 默认连 ovn-controller",
     "源码支撑", ["ovs:utilities/ovs-appctl.c:284", "ovn:utilities/ovn-appctl.c:207"],
     "两处都是「没给 target 就用默认名」；名字落进 %s/%s.pid 再拼 socket。"),
    ("ovs-dpctl 是薄壳，命令实现在 lib/dpctl.c，并且注册成 dpctl/* 的 unixctl 命令",
     "源码支撑", "ovs:lib/dpctl.c:dpctl_unixctl_register",
     "循环 all_commands，拼 `dpctl/%s` 注册，跳过 help。所以 ovs-appctl dpctl/dump-flows 与 ovs-dpctl dump-flows 同源。"),
    ("kubectl-ko 不直连数据库，它通过 K8s API 找 Pod 再 exec 进容器",
     "源码支撑", "kube-ovn:pkg/ko/command.go:addControlCommands",
     "nbctl/sbctl 走 leader()（标签 ovn-<role>-leader=true），vsctl/ofctl/dpctl/appctl 走 nodeTarget()（节点上的 openvswitch 容器）。"),
    ("kubectl-ko 的子命令数由脚本从源码 Use:\" 抽出来，不是手数",
     "源码支撑", "kube-ovn:pkg/ko/command.go:New",
     "pkg/ko 里 6 个 add*Commands 注册的顶层命令 + version；另有 nbctl/sbctl/ic-nbctl/ic-sbctl/vsctl/ofctl/dpctl/appctl 是拼出来的名字。"),
    ("OVS 的测试是 autotest：起真实进程、dummy 网卡、用 wait-until 轮询",
     "源码支撑", "ovs:tests/ofproto-macros.at::#m4_define([OVS_VSWITCHD_START]",
     "每个用例在独立临时目录里起 ovsdb-server + ovs-vswitchd；等待用 OVS_WAIT_UNTIL 而非 sleep。"),
    ("OVN 的测试逐字节比对 pcap，而不是只看通不通",
     "源码支撑", "ovn:tests/ovn-macros.at::#m4_define([OVN_CHECK_PACKETS]",
     "pcap 拆包转 hex 串与期望文本逐项比；同一用例还会用 OVN_FOR_EACH_NORTHD 跑两条路径。"),
    ("Kube-OVN 的 pkg/ovs 单测要把 ovs 装进 docker 才能跑",
     "源码支撑", "kube-ovn:makefiles/ut.mk::#ovs-sandbox:",
     "ut.mk 里 ovs-sandbox 目标起一个特权容器（ut-ovs-sandbox）装了 ovs；没有这个环境跑 go test ./pkg/ovs 会失败。"),
    ("OVS 有 compile-time 开关（--enable-coverage / --enable-ndebug / --with-dpdk）",
     "源码支撑", "ovs:configure.ac::#OVS_CHECK_NDEBUG",
     "autoconf 的 AC_ARG_ENABLE 宏，决定代码编不编进来。这和 OVSDB 的 other_config（运行时改）是两种机制。"),
    ("Kube-OVN 的 QoS 只写 OVS 的 QoS/Queue 表，不写 OVN NB 的 QoS",
     "推断", "kube-ovn:pkg/ovs/ovs-vswitch-qos-table.go:setInterfaceBandwidthTable",
     "全仓搜 ovnnb.QoS / QoSAdd 在非测试代码里无命中（pkg/ovsdb/ovnnb/qos.go 是生成的模型，只在 model.go 注册）。否定性证据。"),
    ("ovn-northd 默认 n-threads=1；小于 1 被钳到 1，大于上限被钳到 OVN_MAX_SUPPORTED_THREADS",
     "源码支撑", "ovn:northd/ovn-northd.c::#*n_threads = 1;",
     "main 里 `int n_threads = 1`；parse_options 里两处钳制并 VLOG_WARN。"),
    ("Kube-OVN 的 subnet/VPC 这些 CRD 有 25 个",
     "源码支撑", "kube-ovn:charts/kube-ovn-v2/crds/kubeovn.io_qos-policies.yaml::#plural: qos-policies",
     "charts/kube-ovn-v2/crds 下 25 个 yaml，脚本按文件数点出来的。"),
    ("三套 OVSDB schema 的表/列规模：NB 39 表 252 列，SB 39 表 223 列",
     "源码支撑", ["ovn:ovn-nb.ovsschema:1", "ovn:ovn-sb.ovsschema:1"],
     "脚本按 JSON 的 tables 字段数出来。"),
    ("这个 OVS 4.0.90 仓库里没有内核 datapath（没有 datapath/ 目录）",
     "源码支撑", "ovs:README.rst:105",
     "README 第 105 行还在说「datapath 目录下的文件用 GPLv2」，但本仓库树里 `ls` 可见并无 datapath/ 目录 —— 内核侧代码不在这个克隆里，server 类型（内核 datapath）要走另一个树。"),
    ("ovs-vsctl --no-wait 会更快但看不到失败",
     "推断", "ovs:utilities/ovs-vsctl.c::#{\"no-wait\", no_argument",
     "源码里 no-wait 只是不走 commit_block 的等待路径；失败如何上报（是否打 warning）未在正文断言，属推断。"),
    ("Kube-OVN 的 e2e 各目标默认的 IP 族/网络模式矩阵",
     "未在源码中确认", "kube-ovn:makefiles/e2e.mk",
     "e2e.mk 里有 E2E_IP_FAMILY / E2E_NETWORK_MODE 这类变量赋值，但正文没有断言它们的默认值，需要时直接看文件前 20 行。"),
    ("OVN 的 lflow cache 与 northd 编译结果在什么情况下会不一致",
     "未在源码中确认", "—",
     "正文只说 OVN_FOR_EACH_NORTHD 会跑两条路验证一致，没有断言「不一致时如何兜底」。"),
    ("三个仓库总共 1829 个源文件、77.2 万行代码",
     "源码支撑", "tools/scan_net.py 的 overall 统计",
     "ovs 667 / ovn 276 / kube-ovn 886 个文件；行数 387793 / 168492 / 216023，合计 772308。按 .c/.h/.go 统计、跳过测试文件。"),
]
