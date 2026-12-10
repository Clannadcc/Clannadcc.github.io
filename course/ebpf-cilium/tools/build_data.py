#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""装配 data.js：人工讲解 + 脚本事实。
所有源码引用经 refs.py 校验，行号对不上直接构建失败。
运行：python3 tools/scan.py && python3 tools/build_data.py"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import refs
from refs import ref, line_ref, flag, default, cmap, sec, enum_val, FACTS

OUT = os.path.join(os.path.dirname(__file__), "..", "assets", "data.js")
PREFIX = {"kern": "kern/", "libbpf": "libbpf/", "cilium": "cilium/"}


def R(repo, symbol):
    return PREFIX[repo] + ref(repo, symbol)


def L(repo, path, line, expect):
    return PREFIX[repo] + line_ref(repo, path, line, expect)


def P(name, note, c, I, F, T=False):
    """策展参数卡：Cilium agent flag，默认值从 cmdref 扫描取。"""
    f = flag(name)
    return {"n": name, "d": f["default"] or "（无默认/bool）", "x": note, "c": c, "I": I, "F": F, "T": T,
            "loc": "cilium/" + f["loc"]}


def DV(name, note, c, I, F, T=False):
    """defaults.go 常量型参数。"""
    d = default(name)
    return {"n": name, "d": d["d"], "x": note, "c": c, "I": I, "F": F, "T": T,
            "loc": "cilium/" + d["loc"]}


def KP(name, note, c, I, F, T=False, loc=None):
    """内核/libbpf 参数或上限：用 line_ref 实证。"""
    return {"n": name, "d": note.get("d", "") if isinstance(note, dict) else "", "x": note if isinstance(note, str) else note.get("x", ""),
            "c": c, "I": I, "F": F, "T": T, "loc": loc or ""}


# ============================================================
# 主流程 20 步：一个发往 ClusterIP 的包，从 connect() 到进 Pod
# 加载期（1-10）铺路，运行期（11-20）跑车
# ============================================================
steps = [
    dict(n=1, phase="加载", actor="cilium-agent", fast=True,
         title="watch K8s：Service/Endpoint/Policy 进内存",
         io="输入: apiserver watch 流 → 处理: 转成内部模型 → 输出: 待写 map 的 service/backend/policy",
         why="Cilium 没有自己的数据库。它 watch apiserver，把 Service/EndpointSlice/NetworkPolicy 转成内部对象，再写进内核 BPF map。map 就是它的「数据库」。",
         loc=R("cilium", "newLoader"),
         fastNote="加载期只做一次（或变更时增量），运行期每个包不再经过 agent。"),
    dict(n=2, phase="加载", actor="loader", fast=False,
         title="clang 编译 bpf_lxc.c / bpf_sock.c",
         io="输入: C 源码 + ep_config.h/node_config.h → 处理: clang -target bpf -O2 → 输出: ELF 字节码",
         why="每个 endpoint 的 BPF 程序按需编译：endpoint 配置生成 C 宏头文件，clang 编成 ELF（有模板缓存）。1.20 起部分配置走 .rodata.config 段（DECLARE_CONFIG），加载期由 Go 直接改写变量值，无需重编译。Go 侧用 cilium/ebpf（不是 libbpf）加载。",
         loc=R("cilium", "compile") + " · " + R("cilium", "writeNodeConfigHeader")),
    dict(n=3, phase="加载", actor="loader", fast=False,
         title="创建 map：BPF_MAP_CREATE",
         io="输入: BTF map 定义（__section_maps_btf）→ 处理: sys_bpf(MAP_CREATE) → 输出: map fd",
         why="CT/LB/ipcache/policy 等 map 在加载期创建并 pin 到 bpffs（/sys/fs/bpf），跨程序共享。max_entries 多为编译期宏或运行时按内存比例算。",
         loc=L("cilium", "bpf/lib/conntrack_map.h", 111, "cilium_ct4_global")),
    dict(n=4, phase="加载", actor="verifier", fast=True,
         title="BPF_PROG_LOAD：把字节码交给内核安检",
         io="输入: 指令数组 + log_buf → 处理: bpf_check() 逐指令检查 → 输出: 通过/拒绝+日志",
         why="verifier 是静态代码分析器：走所有条件分支直到 exit，拒绝越界/死循环/未初始化寄存器。这是 BPF「安全」的来源——不是靠信任程序员，是靠证明。",
         loc=R("kern", "bpf_check") + " · " + L("kern", "kernel/bpf/verifier.c", 64, "static code analyzer")),
    dict(n=5, phase="加载", actor="verifier", fast=False,
         title="check_cfg + do_check：DAG 与状态剪枝",
         io="输入: 指令流 → 处理: 先 DFS 查环，再逐指令推寄存器类型 → 输出: 每条指令的安全状态",
         why="第一遍 check_cfg 确认程序是 DAG（无环）；第二遍 do_check 用 bpf_reg_state 跟踪每个寄存器是「指针/标量/ctx」，用 tnum 跟踪已知位。状态等价则剪枝，避免指数爆炸。",
         loc=L("kern", "kernel/bpf/verifier.c", 20682, "BPF_COMPLEXITY_LIMIT_INSNS")),
    dict(n=6, phase="加载", actor="JIT", fast=True,
         title="do_jit：字节码 → x86 原生指令",
         io="输入: 已验证字节码 → 处理: 逐条翻译成 mov/call/jmp → 输出: 可执行机器码",
         why="verifier 通过后，JIT 把 BPF 寄存器映射到 x86 寄存器（R0→rax, R1→rdi…），helper 调用翻译成 call。此后运行不再解释执行，接近原生速度。",
         loc=R("kern", "do_jit") + " · " + R("kern", "bpf_int_jit_compile")),
    dict(n=7, phase="加载", actor="loader", fast=False,
         title="attach：挂到 tc/tcx 或 netkit",
         io="输入: prog fd + 设备 → 处理: netlink RTM_NEWQDISC/NEWTFILTER 或 bpf_link → 输出: 钩子生效",
         why="默认 datapath-mode=veth：程序挂到容器 veth 的 tc ingress/egress（cls_bpf）。netkit 模式则挂到 netkit 设备的 peer，省掉 tc 层。XDP 挂得更早（驱动层）。",
         loc=R("cilium", "attachSKBProgram") + " · " + R("cilium", "upsertTCProgram") + " · " + L("cilium", "pkg/defaults/defaults.go", 245, 'DatapathMode = "veth"')),
    dict(n=8, phase="加载", actor="LB reconciler", fast=True,
         title="Service/Backend 写进 LB map",
         io="输入: Service+EndpointSlice → 处理: 转 lb4_key/lb4_service/lb4_backend → 输出: cilium_lb4_services_v2/backends_v3",
         why="kube-proxy 的 iptables/IPVS 规则被换成 BPF map：service map 存「ClusterIP:port → 后端数/标志」，backend map 存「具体 PodIP:port」。查表 O(1)，不随 Service 数线性变慢。",
         loc=cmap("cilium_lb4_services_v2")["loc"] and L("cilium", "bpf/lib/lb.h", 284, "cilium_lb4_services_v2")),
    dict(n=9, phase="加载", actor="identity", fast=False,
         title="IP → security identity 写 ipcache",
         io="输入: Pod IP + label → 处理: 分配数字 identity → 输出: cilium_ipcache_v2 map（LPM_TRIE）",
         why="Cilium 的策略不基于 IP 而基于 identity（一组 label 的哈希编号）。ipcache map 把 IP 映射到 identity，策略 map 用 identity 做 key——Pod 重建 IP 变了但 identity 不变，策略不用改。类型是 LPM_TRIE（最长前缀匹配），支持 CIDR 级条目。",
         loc=L("cilium", "bpf/lib/eps.h", 126, "cilium_ipcache_v2")),
    dict(n=10, phase="加载", actor="socketlb", fast=False,
         title="cgroup/connect4 挂上 socket LB",
         io="输入: bpf_sock.c 的 cil_sock4_connect → 处理: attach 到 root cgroup → 输出: connect() 被拦截",
         why="kube-proxy-replacement 开启时（默认 false），把 connect4/getpeername4/sendmsg4 等挂到 cgroup。这样 connect(ClusterIP) 在系统调用层就被改写成 PodIP——不是每包 NAT。",
         loc=R("cilium", "cil_sock4_connect") + " · " + L("cilium", "pkg/kpr/kpr.go", 25, "KubeProxyReplacement: false")),
    dict(n=11, phase="运行", actor="应用", fast=True,
         title="connect(ClusterIP:port)：被 cgroup BPF 拦截",
         io="输入: 应用 connect() → 处理: cil_sock4_connect 查 LB map → 输出: ctx->user_ip4 改成 PodIP",
         why="这是 socket LB 的精髓：在 connect 时一次性选定后端并改写目的地址，内核协议栈随后用 PodIP 建连接。应用以为连的是 ClusterIP（getpeername 也被 hook 回去），实际连的是 Pod。",
         loc=R("cilium", "cil_sock4_connect") + " · " + R("cilium", "lb4_lookup_service")),
    dict(n=12, phase="运行", actor="bpf_lxc", fast=True,
         title="包出容器：cil_from_container 接管",
         io="输入: 容器 veth ingress 的包 → 处理: 解析 L2/L3/L4 → 输出: 进入处理链",
         why="包从容器出来，先到宿主侧 veth 的 tc ingress，被 cil_from_container 接管。这里做 CT 查找、策略判定、转发决策——全部在内核 BPF 里，不进 iptables。",
         loc=L("cilium", "bpf/bpf_lxc.c", 1771, "cil_from_container")),
    dict(n=13, phase="运行", actor="conntrack", fast=True,
         title="查 CT：是已有连接还是新连接？",
         io="输入: 五元组 ipv4_ct_tuple → 处理: ct_lookup4 查 cilium_ct4_global → 输出: CT_NEW/ESTABLISHED/REPLY",
         why="CT（连接跟踪）map 是 LRU_HASH：记住每条连接的状态和 NAT 信息。回包查 REPLY 条目直接反向 NAT，不用重新选后端。LRU 满了淘汰最久未用的。",
         loc=R("cilium", "ct_lookup4") + " · " + L("cilium", "bpf/lib/conntrack.h", 88, "struct ct_entry")),
    dict(n=14, phase="运行", actor="policy", fast=False,
         title="策略判定：policy_can_egress",
         io="输入: src identity + dst identity + port/proto → 处理: 查 cilium_policy_v3_<epID> → 输出: 放行/丢弃",
         why="策略 map 的 key 是 (identity, port, proto)，不是 IP。先查 ipcache 把目的 IP 换成 identity，再查策略。L7 策略则把包重定向到 Envoy（CT 标记 proxy_port）。",
         loc=R("cilium", "policy_can_egress") + " · " + L("cilium", "bpf/lib/policy.h", 58, "struct policy_key")),
    dict(n=15, phase="运行", actor="ipcache", fast=False,
         title="查 ipcache：目的 IP 是谁？",
         io="输入: 目的 IP → 处理: ipcache_lookup4 → 输出: remote_endpoint_info（identity+位置）",
         why="ipcache 告诉 BPF 程序：这个 IP 是本机 Pod、远端节点 Pod、还是集群外。据此决定走 veth 直送、隧道封装、还是 SNAT 出网。",
         loc=R("cilium", "ipcache_lookup4") + " · " + L("cilium", "bpf/lib/eps.h", 92, "struct remote_endpoint_info")),
    dict(n=16, phase="运行", actor="lb/nodeport", fast=False,
         title="（NodePort 路径）nodeport_lb4 做 DNAT/SNAT",
         io="输入: 发往 NodeIP:NodePort 的包 → 处理: 查 LB 选后端 → 输出: 改写目的+源地址",
         why="外部流量走 NodePort 时，bpf_host.c 的 nodeport_lb4 在物理网卡 tc ingress 做 DNAT（ClusterIP→PodIP）和 SNAT（保证回包经过本节点）。这是「每包 NAT」路径，与 socket LB 的「connect 时改写」互补。",
         loc=R("cilium", "nodeport_lb4") + " · " + R("cilium", "lb4_xlate")),
    dict(n=17, phase="运行", actor="conntrack", fast=False,
         title="建 CT 条目：记住这条连接",
         io="输入: 五元组 + NAT 信息 → 处理: ct_create4 写 map → 输出: CT_ENTRY（含反向键）",
         why="新连接第一次转发时创建 CT 条目，同时写反向键（REPLY），这样回包能直接查到并反向 NAT。CT 条目带 lifetime，由 Go 侧 GC 定期清理。",
         loc=R("cilium", "ct_create4")),
    dict(n=18, phase="运行", actor="fib/redirect", fast=True,
         title="转发决策：bpf_redirect / fib_lookup",
         io="输入: 目的 MAC/IP + ifindex → 处理: bpf_redirect 或 bpf_fib_lookup → 输出: 包从目标设备发出",
         why="BPF 程序不自己排队发包，而是调 helper：bpf_redirect 直接把包塞到目标设备的收发队列（跳过整个协议栈），bpf_fib_lookup 查内核路由表拿下一跳。这是「内核旁路」的关键。",
         loc=R("kern", "bpf_redirect") + " · " + R("kern", "bpf_skb_fib_lookup")),
    dict(n=19, phase="运行", actor="bpf_host", fast=False,
         title="进目的容器：ingress 策略判定",
         io="输入: 发往目的 Pod 的包 → 处理: tail call 到目的 endpoint 的策略程序查 ingress 策略 → 输出: 放行/丢弃",
         why="ingress 策略在包进目的 Pod 前执行（双向策略）。默认（endpoint-routes=false）由 bpf_host 经 tail call 调目的 endpoint 的策略程序（cil_lxc_policy）；只有开启 --enable-endpoint-routes 时才在 veth egress 挂独立的 cil_to_container（RequireEgressProg）。",
         loc=L("cilium", "bpf/bpf_lxc.c", 1376, "Without per-endpoint routes") + " · " + L("cilium", "bpf/bpf_lxc.c", 2510, "cil_lxc_policy") + " · " + L("cilium", "pkg/endpoint/endpoint.go", 1009, "RequireEgressProg = true")),
    dict(n=20, phase="运行", actor="观测", fast=False,
         title="全程留痕：trace/drop 事件 + metrics",
         io="输入: 每个决策点 → 处理: send_trace_notify / send_drop_notify → 输出: cilium_events（PERF_EVENT_ARRAY）事件 + cilium_metrics（PERCPU_HASH）计数",
         why="cilium monitor 能看到包在每个钩子的轨迹（TRACE_REASON_*），丢包有 DROP_* 原因码。事件走 bpf_perf_event_output 写 cilium_events；metrics map 是 per-CPU hash，每 CPU 独立计数免锁。排障全靠这些。",
         loc=R("cilium", "send_trace_notify") + " · " + L("cilium", "bpf/lib/events.h", 9, "BPF_MAP_TYPE_PERF_EVENT_ARRAY") + " · " + L("cilium", "bpf/lib/metrics.h", 29, "BPF_MAP_TYPE_PERCPU_HASH")),
]

# ============================================================
# 9 个模块页
# ============================================================
modules = []


def M(id, tag, title, lead, analogy, defn, purpose, files, params, flow, why, pitfalls):
    modules.append(dict(id=id, tag=tag, title=title, lead=lead, analogy=analogy, **{"def": defn},
                        purpose=purpose, files=files, params=params, flow=flow, why=why, pitfalls=pitfalls))


M("m1", "架构", "三层全景：内核 eBPF · libbpf · Cilium",
  "从网卡收到一个包到它进 Pod，中间隔着两套软件：内核 eBPF 机制（提供「安全的内核内可编程」）和 Cilium（把它用成 K8s 网络数据面）。libbpf 是 C 生态的标准加载器，Cilium 用的是 Go 的 cilium/ebpf——机制同源，生态两条。",
  "把内核想成一栋大楼：eBPF 是「经安检后允许你在楼内指定位置装自动门」的许可制度（verifier 是安检，JIT 是把门装好，map 是楼内共享储物柜，helper 是你能按的电梯按钮）；libbpf 是「帮你把门运进来装好」的 C 施工队；Cilium 是「承包整栋楼门禁系统」的物业公司，它有自己的 Go 施工队（cilium/ebpf），但装的是同一种门。",
  "eBPF（extended Berkeley Packet Filter）是 Linux 内核内的沙箱虚拟机：用户提交字节码，内核 verifier 证明其安全后 JIT 编译执行，可挂在网络/跟踪/安全等钩子上。Cilium 是基于 eBPF 的 K8s CNI 与网络数据面，用 BPF 程序替代 iptables/kube-proxy 做转发、LB、策略。",
  [dict(t="p", x="三层的边界与进程模型完全不同，这是理解全栈的钥匙："),
   dict(t="ul", x=[
       "<b>内核 eBPF</b>：不是一个进程，是内核子系统（kernel/bpf/）。verifier/JIT/map 都在内核态，由 bpf() 系统调用驱动。BPF 程序运行在内核上下文，但被限制只能调 helper。",
       "<b>libbpf</b>：用户态 C 库（src/libbpf.c 16066 行）。把 ELF 加载进内核，是 bpftool/大多数 C eBPF 程序的底座。<b>Cilium 不用它</b>。",
       "<b>Cilium</b>：用户态 Go agent（每节点一个 cilium-agent 进程）+ 一堆 BPF C 程序（bpf/ 目录 93711 行）。Go 侧用 github.com/cilium/ebpf v0.22.0 加载。",
   ]),
   dict(t="note", kind="src", x="cilium/ebpf 版本见 go.mod:21（github.com/cilium/ebpf v0.22.0）。libbpf 与 cilium/ebpf 是两条独立实现，本课 libbpf 讲 C 生态标准机制，Cilium 侧讲 Go 编排，两者机制同源（都调 bpf() syscall）。"),
   ],
  [dict(loc=R("kern", "bpf_check"), what="verifier 入口（kernel/bpf/verifier.c）"),
   dict(loc=R("kern", "do_jit"), what="x86 JIT 主翻译循环"),
   dict(loc=R("libbpf", "bpf_object__load"), what="libbpf 加载总入口"),
   dict(loc=R("cilium", "newLoader"), what="Cilium Go loader 构造"),
   dict(loc=L("cilium", "bpf/bpf_lxc.c", 1771, "cil_from_container"), what="容器侧 BPF 入口"),
   dict(loc=L("cilium", "go.mod", 21, "cilium/ebpf v0.22.0"), what="Cilium 用 Go eBPF 库的证据")],
  [dict(name="datapath-mode", default="veth", note="veth/netkit/netkit-l2/auto，决定 BPF 挂哪", loc=L("cilium", "pkg/defaults/defaults.go", 245, 'DatapathMode = "veth"')),
   dict(name="kube-proxy-replacement", default="false", note="开启才用 BPF 替代 kube-proxy", loc=L("cilium", "pkg/kpr/kpr.go", 25, "KubeProxyReplacement: false"))],
  ["应用发包 → 内核钩子（tc/XDP/cgroup）触发 BPF 程序",
   "BPF 程序查 map（CT/LB/ipcache/policy）做决策",
   "调 helper（redirect/fib_lookup）转发或丢弃",
   "Go agent 在用户态维护 map 内容（watch K8s → 写 map）"],
  [dict(t="p", x="为什么是「内核内可编程」而不是「用户态转发」？"),
   dict(t="ul", x=[
       "用户态转发（如 OVS userspace、DPDK）要把包从内核拷到用户态再拷回，每包两次上下文切换+拷贝。eBPF 在内核里直接改包/转发，零拷贝。",
       "但内核内执行必须安全：一个死循环或越界写就能搞崩内核。verifier 用静态分析证明程序安全（所有分支、所有内存访问），这是 eBPF 与「随便写内核模块」的本质区别。",
   ]),
   dict(t="note", kind="comment", x="verifier.c:64 注释原话：「bpf_check() is a static code analyzer that walks eBPF program instruction by instruction and updates register/stack state. All paths of conditional branches are analyzed until 'bpf_exit' insn.」")],
  [dict(wrong="「Cilium 用 libbpf 加载 BPF」", right="Cilium 用 Go 的 github.com/cilium/ebpf v0.22.0，不用 C 的 libbpf。两者都调 bpf() syscall，机制同源但实现独立。", loc=L("cilium", "go.mod", 21, "cilium/ebpf v0.22.0")),
   dict(wrong="「eBPF 程序能调任意内核函数」", right="只能调白名单内的 helper（bpf_func_proto 注册），且 verifier 逐条检查参数类型。这是沙箱的核心约束。", loc=R("kern", "bpf_map_lookup_elem")),
   dict(wrong="「netkit 是 Cilium 默认 datapath」", right="v1.20.5 默认 datapath-mode=veth（defaults.go:245）。netkit 是可选新模式，需显式开启。", loc=L("cilium", "pkg/defaults/defaults.go", 245, 'DatapathMode = "veth"'))])

M("m2", "主流程", "主流程：一个包的 20 步内核旁路之旅",
  "这是全课最重要的一页。一个发往 ClusterIP 的包，从应用 connect() 到进目的 Pod，经过加载期铺路（1-10）和运行期跑车（11-20）。跟着动画走一遍，建立「谁先后」的时间感。",
  "把整个过程想成「修路+通车」：加载期是修路（编译程序、安检、装到钩子、把 Service/策略写进 map），运行期是通车（每个包按 map 里的规则被改写/转发）。修路只做一次，通车每个包都走。",
  "一次完整的 Cilium 数据面处理：加载期 agent watch K8s → clang 编译 → verifier 安检 → JIT → attach 钩子 → 写 map；运行期包触发 BPF 程序 → 查 CT/策略/ipcache/LB → 改写/建 CT → redirect 转发 → 进 Pod。",
  [dict(t="p", x="20 步分两个阶段，性质完全不同："),
   dict(t="ul", x=[
       "<b>加载期（1-10）</b>：控制面。agent 把 K8s 状态翻译成 BPF 程序和 map 内容。只在启动/变更时走，每个包不再经过。",
       "<b>运行期（11-20）</b>：数据面。包在内核里被 BPF 程序处理，纯内核态，不经过用户态 agent。这是性能的关键。",
   ]),
   dict(t="note", kind="infer", x="「加载期/运行期」的划分是为教学归纳的；源码里 agent 的 reconcile 循环和 BPF 的包处理是两条独立路径，没有显式的「阶段」标记。")],
  [dict(loc=R("cilium", "cil_sock4_connect"), what="socket LB connect4 入口"),
   dict(loc=L("cilium", "bpf/bpf_lxc.c", 1771, "cil_from_container"), what="容器出包入口"),
   dict(loc=L("cilium", "bpf/bpf_lxc.c", 2627, "cil_to_container"), what="容器入包入口（仅 endpoint-routes 模式挂载）"),
   dict(loc=L("cilium", "bpf/bpf_lxc.c", 1395, "handle_ipv4_from_lxc"), what="容器出包主处理链"),
   dict(loc=R("cilium", "ct_lookup4"), what="CT 查找"),
   dict(loc=R("cilium", "lb4_lookup_service"), what="LB service 查找"),
   dict(loc=R("cilium", "ipcache_lookup4"), what="ipcache 查找"),
   dict(loc=R("kern", "bpf_redirect"), what="转发 helper"),
   dict(loc=R("cilium", "send_trace_notify"), what="trace 事件")],
  [dict(name="bpf-lb-mode", default="snat", note="snat/dsr/hybrid，NodePort 回包路径", loc=flag("--bpf-lb-mode")["loc"] and L("cilium", "Documentation/cmdref/cilium-agent.md", 57, "bpf-lb-mode")),
   dict(name="bpf-lb-algorithm", default="random", note="random/maglev，后端选择算法", loc=L("cilium", "Documentation/cmdref/cilium-agent.md", 50, "bpf-lb-algorithm"))],
  ["connect(ClusterIP) → cgroup/connect4 改写为 PodIP（socket LB）",
   "包出容器 → cil_from_container → 查 CT（新/旧连接）",
   "查策略（identity）→ 查 ipcache（目的位置）",
   "新连接建 CT → bpf_redirect 转发 → 目的端 ingress 策略（tail call；endpoint-routes 时为 cil_to_container）→ 进 Pod"],
  [dict(t="p", x="为什么 socket LB 在 connect 时改写，而不是每包 NAT？"),
   dict(t="ul", x=[
       "每包 NAT（iptables/IPVS）要对每个包查规则、改地址、算校验和，规则多时线性变慢。socket LB 在 connect 时一次性选定后端，后续包直接走 PodIP，零额外开销。",
       "代价：getpeername 也要 hook（让应用仍看到 ClusterIP），且只对「主动 connect」生效；被动接收的包（如 NodePort 外部流量）仍走每包 NAT 路径。两条路互补。",
   ]),
   dict(t="note", kind="src", x="cil_sock4_connect（bpf_sock.c:467）调 __sock4_xlate_fwd 改写 ctx->user_ip4；失败返回 SYS_REJECT 拒绝 connect。")],
  [dict(wrong="「socket LB 和 NodePort NAT 是同一条路」", right="socket LB 在 connect 时改写（cgroup 钩子，主动连接）；NodePort 在 bpf_host 每包 DNAT/SNAT（tc 钩子，被动流量）。两条独立路径。", loc=R("cilium", "nodeport_lb4")),
   dict(wrong="「每个包都要经过 cilium-agent」", right="运行期包处理纯内核态 BPF，不经过用户态 agent。agent 只在加载/变更时写 map。", loc=R("cilium", "newLoader")),
   dict(wrong="「CT 查找在策略之后」", right="先查 CT：已有连接（ESTABLISHED/REPLY）直接放行/反向 NAT，不再查策略；只有新连接才走完整策略判定。", loc=R("cilium", "ct_lookup4"))])

M("m3", "状态", "状态层：map 即数据库",
  "这套栈没有 etcd、没有配置文件数据库。Cilium 的全部运行时状态——连接跟踪、Service 后端、IP→identity、策略——都存在内核 BPF map 里。Go agent 是「写 map 的手」，BPF 程序是「读 map 的眼」。",
  "把 map 想成大楼里的共享储物柜：物业（Go agent）往柜子里放「哪个房间住谁、哪些人允许进」的纸条，自动门（BPF 程序）每次有人经过就开柜查纸条。柜子在内核里，物业和门都能访问，但门只读、物业可写。",
  "BPF map 是内核里的键值存储，用户态（经 bpf() syscall）和 BPF 程序（经 helper）都能访问。Cilium 用 LRU_HASH 存 CT、HASH 存 LB/policy、LPM_TRIE 存 ipcache、PERCPU_HASH 存 metrics、PERF_EVENT_ARRAY 存事件、PROG_ARRAY 存 tail call 目标。",
  [dict(t="p", x="关键 map 一览（全量 90 个见 12 节）："),
   dict(t="ul", x=[
       "<b>cilium_ct4_global</b>（LRU_HASH）：连接跟踪，key=五元组，value=ct_entry（NAT+状态+寿命）。LRU 满淘汰最久未用。",
       "<b>cilium_lb4_services_v2 / backends_v3</b>（HASH）：Service→后端数/标志，backend→PodIP:port。",
       "<b>cilium_ipcache_v2</b>（LPM_TRIE）：IP→identity+位置，最长前缀匹配支持 CIDR 条目。",
       "<b>cilium_policy_v3_&lt;epID&gt;</b>（HASH）：(identity,port,proto)→允许/拒绝，每 endpoint 一份。",
       "<b>cilium_events</b>（PERF_EVENT_ARRAY）：trace/drop 事件通道；<b>cilium_metrics</b>（PERCPU_HASH）：每 CPU 计数。",
       "<b>cilium_calls_*</b>（PROG_ARRAY）：tail call 跳转目标。",
   ]),
   dict(t="note", kind="src", x="map 定义用 BTF 风格：struct { __uint(type,...); __type(key,...); __type(value,...); } NAME __section_maps_btf; 由 scan.py 抓取，共 90 个。")],
  [dict(loc=L("cilium", "bpf/lib/conntrack_map.h", 111, "cilium_ct4_global"), what="CT map 定义"),
   dict(loc=L("cilium", "bpf/lib/lb.h", 284, "cilium_lb4_services_v2"), what="LB service map"),
   dict(loc=L("cilium", "bpf/lib/eps.h", 107, "struct ipcache_key"), what="ipcache key"),
   dict(loc=R("kern", "htab_map_alloc"), what="内核 hash map 分配"),
   dict(loc=R("kern", "htab_map_lookup_elem"), what="内核 hash 查找"),
   dict(loc=R("kern", "array_map_lookup_elem"), what="array map 直接寻址")],
  [dict(name="bpf-ct-global-tcp-max", default="524288", note="CT map 容量（TCP），LRU 淘汰", loc=L("cilium", "Documentation/cmdref/cilium-agent.md", 36, "bpf-ct-global-tcp-max")),
   dict(name="bpf-map-dynamic-size-ratio", default="0.0025", note="按内存比例动态算 map 容量", loc=L("cilium", "Documentation/cmdref/cilium-agent.md", 64, "bpf-map-dynamic-size-ratio"))],
  ["Go agent watch K8s → 转内部模型 → sys_bpf(MAP_UPDATE_ELEM) 写 map",
   "BPF 程序运行 → bpf_map_lookup_elem helper 读 map",
   "CT 条目由 BPF 程序创建（ct_create4），由 Go GC 清理",
   "map pin 到 bpffs（/sys/fs/bpf/tc/globals/），跨程序/跨重启共享"],
  [dict(t="p", x="为什么用 map 而不是让用户态 agent 每包决策？"),
   dict(t="ul", x=[
       "map 在内核里，BPF 程序读它是纳秒级哈希查找；若每包都问用户态 agent，要上下文切换+拷贝，慢几个数量级。",
       "map 是「控制面与数据面的解耦点」：agent 慢慢写（watch/reconcile），BPF 快快读（每包）。两者通过 map 异步协作。",
   ]),
   dict(t="note", kind="src", x="hashtab.c 的 htab_map_lookup_elem 用 bucket+spinlock；prealloc 模式启动时分配全部元素避免运行时分配失败。BPF_F_NO_PREALLOC 则按需分配。")],
  [dict(wrong="「identity 就是 IP」", right="identity 是一组 label 的哈希编号（数字），ipcache 把 IP 映射到 identity。Pod 重建 IP 变但 identity 不变，策略不用改。", loc=L("cilium", "bpf/lib/eps.h", 92, "struct remote_endpoint_info")),
   dict(wrong="「CT map 满了会拒绝新连接」", right="CT 是 LRU_HASH：满了淘汰最久未用的条目，不拒绝新连接。但被淘汰的连接回包会查不到 CT 而被丢。", loc=L("cilium", "bpf/lib/conntrack_map.h", 105, "BPF_MAP_TYPE_LRU_HASH")),
   dict(wrong="「map 只能 BPF 程序读」", right="用户态也能经 bpf() syscall 读写 map（BPF_MAP_LOOKUP_ELEM/UPDATE_ELEM）。cilium CLI 和 Go agent 就是这么读写的。", loc=R("kern", "bpf_map_lookup_elem"))])

M("m4", "协议栈", "协议栈：bpf() syscall · netlink · cgroup",
  "这套栈对外说三种「语言」：对内核说 bpf() 系统调用（加载程序/管理 map），对网络设备说 netlink（attach 到 tc/XDP），对进程说 cgroup 钩子（socket LB）。三张网各司其职。",
  "bpf() syscall 是「向内核提交程序/开储物柜」的统一窗口；netlink 是「跟网络设备对话」的对讲机（把程序挂到某个网卡的某个方向）；cgroup 钩子是「在进程的系统调用路径上装拦截器」（connect/bind/sendmsg 经过时触发 BPF）。",
  "bpf() 是单一系统调用（__NR_bpf），用 cmd 参数分派 42 种操作（PROG_LOAD/MAP_CREATE/LINK_CREATE…）。attach 走 netlink（tc 的 RTM_NEWQDISC/NEWTFILTER、XDP 的 IFLA_XDP）或 bpf_link（tcx/netkit/cgroup）。",
  [dict(t="p", x="bpf() syscall 的 cmd 分派（uapi 枚举 42 个，全量见 12 节）："),
   dict(t="ul", x=[
       "<b>BPF_PROG_LOAD</b>：提交字节码 → verifier → JIT → 返回 prog fd。",
       "<b>BPF_MAP_CREATE</b>：按 type/key_size/value_size/max_entries 创建 map → 返回 map fd。",
       "<b>BPF_MAP_LOOKUP/UPDATE_ELEM</b>：用户态读写 map。",
       "<b>BPF_LINK_CREATE</b>：把 prog attach 到钩子（tcx/netkit/cgroup），返回 link fd。",
   ]),
   dict(t="note", kind="src", x="SYSCALL_DEFINE5(bpf,...) 在 syscall.c:6602（7.4 已从 DEFINE3 改为 DEFINE5，多了 token 参数）。cmd 分派用 switch。")],
  [dict(loc=L("kern", "kernel/bpf/syscall.c", 6602, "SYSCALL_DEFINE5(bpf"), what="bpf syscall 入口"),
   dict(loc=R("libbpf", "bpf_prog_load"), what="libbpf 加载封装"),
   dict(loc=R("libbpf", "bpf_map_create"), what="libbpf map 创建"),
   dict(loc=R("libbpf", "bpf_tc_attach"), what="libbpf tc attach（netlink）"),
   dict(loc=R("libbpf", "bpf_xdp_attach"), what="libbpf XDP attach"),
   dict(loc=R("cilium", "attachSKBProgram"), what="Cilium tc attach")],
  [dict(name="SEC(\"xdp\")", default="→ XDP prog_type", note="libbpf sec_defs 把 SEC 名映射到 prog_type", loc=sec("xdp")["loc"] and L("libbpf", "src/libbpf.c", 10841, 'SEC_DEF("socket"')),
   dict(name="SEC(\"cgroup/connect4\")", default="→ CGROUP_SOCK_ADDR", note="socket LB 的钩子类型", loc=L("cilium", "bpf/bpf_sock.c", 466, 'cgroup/connect4'))],
  ["libbpf: bpf_object__open 解析 ELF → 找 SEC 段/BTF/relo",
   "bpf_object__load: 创建 map → CO-RE 重定位 → BPF_PROG_LOAD",
   "attach: bpf_link_create（tcx/cgroup）或 netlink（tc/XDP）",
   "Cilium: cilium/ebpf 做同样的事，Go 封装"],
  [dict(t="p", x="为什么 attach 有 netlink 和 bpf_link 两条路？"),
   dict(t="ul", x=[
       "老 tc（cls_bpf）走 netlink：把 BPF 程序当成一个 tc filter 挂到 qdisc。这是历史路径，兼容性好但管理粗糙。",
       "新 tcx/netkit 走 bpf_link：内核提供专门的 attach 点，支持多程序优先级排序、原子替换、link fd 生命周期管理。Cilium 1.20 优先用 tcx/netkit。",
   ]),
   dict(t="note", kind="src", x="tcx.c 的 tcx_prog_attach/tcx_link_attach 用 bpf_mprog 框架管理多程序；netlink 路径在 libbpf src/netlink.c 的 bpf_tc_attach。")],
  [dict(wrong="「bpf() 有很多个系统调用」", right="只有一个 bpf() 系统调用（__NR_bpf），用 cmd 参数分派 42 种操作。不是每种操作一个 syscall。", loc=L("kern", "kernel/bpf/syscall.c", 6602, "SYSCALL_DEFINE5(bpf")),
   dict(wrong="「SEC 名随便起」", right="SEC 名必须匹配 libbpf sec_defs 表（116 个），它决定 prog_type 和 expected_attach_type。写错 SEC 名加载会失败或 attach 错钩子。", loc=L("libbpf", "src/libbpf.c", 10840, "section_defs")),
   dict(wrong="「tc 和 tcx 是一回事」", right="tc（cls_bpf）走 netlink 挂 qdisc；tcx 是新的 bpf_link attach 点，支持多程序优先级。Cilium 优先 tcx。", loc=R("kern", "tcx_prog_attach"))])

M("m5", "执行引擎", "执行引擎：verifier → JIT 的两段旅程",
  "BPF 程序的心脏不是「跑得多快」，而是「怎么被证明安全」。verifier 逐指令走所有分支，用寄存器状态+tnum 证明每次内存访问都合法；通过后 JIT 翻译成 x86 原生指令。这一页讲透这两段。",
  "verifier 像机场安检：不是抽查，是把你的每条路线（所有条件分支）都走一遍，确认你不会摸到不该摸的东西（越界）、不会绕圈出不来（死循环）、不会用没申报的工具（未初始化寄存器）。JIT 像把审批通过的图纸施工成真正的门。",
  "verifier（kernel/bpf/verifier.c，24399 行）是静态代码分析器：check_cfg 查 DAG，do_check 逐指令推 bpf_reg_state（类型/边界/tnum），check_mem_access 验证内存访问。JIT（arch/x86/net/bpf_jit_comp.c）把 BPF 寄存器映射到 x86 寄存器逐条翻译。",
  [dict(t="p", x="verifier 的关键机制："),
   dict(t="ul", x=[
       "<b>bpf_reg_state</b>：每个寄存器的抽象状态——类型（PTR_TO_MAP_VALUE/PTR_TO_CTX/SCALAR_VALUE…）、取值范围（umin/umax）、tnum（已知位掩码）。",
       "<b>tnum（tristate number）</b>：用 (value, mask) 表示「哪些位已知」，做位运算的抽象解释。比如 r & 0xff 后高位置未知。",
       "<b>状态剪枝</b>：两条路径到达同一指令且寄存器状态等价，则跳过重复检查，避免指数爆炸。",
       "<b>1M 指令上限</b>：BPF_COMPLEXITY_LIMIT_INSNS=1000000，检查的指令状态数超限就拒绝。",
   ]),
   dict(t="note", kind="comment", x="bpf.h:2603 注释原话：「#define BPF_COMPLEXITY_LIMIT_INSNS 1000000 /* yes. 1M insns */」——作者自己都觉得这个数字大得需要注释。")],
  [dict(loc=R("kern", "bpf_check"), what="verifier 总入口"),
   dict(loc=L("kern", "kernel/bpf/verifier.c", 20682, "BPF_COMPLEXITY_LIMIT_INSNS"), what="复杂度上限检查"),
   dict(loc=L("kern", "include/linux/bpf.h", 2603, "BPF_COMPLEXITY_LIMIT_INSNS"), what="1M 上限定义"),
   dict(loc=R("kern", "do_jit"), what="JIT 主循环"),
   dict(loc=R("kern", "bpf_int_jit_compile"), what="JIT 入口"),
   dict(loc=R("kern", "___bpf_prog_run"), what="解释器（JIT 关闭时回退）")],
  [dict(name="BPF_COMPLEXITY_LIMIT_INSNS", default="1000000", note="verifier 检查的指令状态上限", loc=L("kern", "include/linux/bpf.h", 2603, "BPF_COMPLEXITY_LIMIT_INSNS")),
   dict(name="MAX_TAIL_CALL_CNT", default="33", note="tail call 次数上限", loc=L("kern", "include/linux/bpf.h", 2604, "MAX_TAIL_CALL_CNT 33"))],
  ["BPF_PROG_LOAD → bpf_check()",
   "check_cfg：DFS 确认 DAG（无环）",
   "do_check：逐指令推寄存器状态，check_mem_access 验证访问",
   "通过 → bpf_int_jit_compile → do_jit 逐条翻译 → 机器码",
   "运行：CPU 直接执行机器码（或解释器 ___bpf_prog_run）"],
  [dict(t="p", x="为什么 verifier 要「走所有分支」而不是测试？"),
   dict(t="ul", x=[
       "测试只能覆盖部分输入；内核安全要求「对所有可能输入都安全」。verifier 用抽象解释（寄存器状态+tnum）证明每条路径的每次访问都合法，是数学证明不是抽样。",
       "代价：复杂程序可能状态爆炸，所以有 1M 上限和剪枝。这也是「为什么我的程序被 verifier 拒绝」的常见原因——不是程序错，是 verifier 证不动。",
   ]),
   dict(t="note", kind="src", x="JIT 的寄存器映射：BPF R0→rax（返回值）, R1→rdi（第1参数）, R2→rsi… 与 x86-64 调用约定对齐，helper 调用几乎零开销。")],
  [dict(wrong="「verifier 拒绝 = 程序有 bug」", right="可能是程序太复杂 verifier 证不动（超 1M 状态），或用了它不支持的模式。简化逻辑/拆 tail call 常能过。", loc=L("kern", "include/linux/bpf.h", 2603, "BPF_COMPLEXITY_LIMIT_INSNS")),
   dict(wrong="「BPF 总是解释执行」", right="默认 JIT 编译成原生指令（CONFIG_BPF_JIT）。解释器 ___bpf_prog_run 只在 JIT 关闭/不支持时回退。", loc=R("kern", "___bpf_prog_run")),
   dict(wrong="「JIT 后的代码不受限制」", right="JIT 只是翻译已验证的字节码，安全性由 verifier 保证。JIT 不引入新行为，blinding 等加固也在 JIT 阶段做。", loc=R("kern", "bpf_int_jit_compile"))])

M("m6", "高性能", "高性能路径：XDP · socket LB · tail call · redirect",
  "「性能高」不是形容词，是四个具体机制：XDP 在驱动层最早处理包（免 skb 分配）、socket LB 在 connect 时改写（免每包 NAT）、tail call 把大程序拆成链（免 verifier 复杂度爆炸）、bpf_redirect 直接塞设备队列（免协议栈）。",
  "XDP 像「快递还没进分拣中心就在门口拦下处理」；socket LB 像「打电话时一次性查好分机号，之后不用每句话都转接」；tail call 像「接力赛，每人跑一段」；redirect 像「直接把包裹扔进目标传送带，不走完整分拣流程」。",
  "XDP（eXpress Data Path）在网卡驱动收包最早期执行 BPF，此时 skb 还没分配，可 XDP_DROP/REDIRECT/TX。socket LB 在 cgroup connect 钩子改写目的地址。tail call 经 PROG_ARRAY 跳转到另一程序（上限 33 次）。bpf_redirect 把包直接送到目标设备。",
  [dict(t="p", x="四把快刀各自的适用与代价："),
   dict(t="ul", x=[
       "<b>XDP</b>：最早、最快（免 skb），但只能处理入站、不能睡眠、helper 受限。Cilium 用它做 NodePort 加速和早期丢弃。",
       "<b>socket LB</b>：免每包 NAT，但只对主动 connect 生效，被动流量仍走 NAT。",
       "<b>tail call</b>：拆程序绕过 verifier 复杂度，但每次跳转有开销，且上限 33 次。Cilium 用 CILIUM_CALL_* 常量编排。注意 tail call 不保留栈/寄存器——Cilium 用 per-CPU array（cilium_tail_call_buffer4，max_entries=1）在程序间传 CT 状态。",
       "<b>bpf_redirect</b>：跳过协议栈直送设备，但需要自己算好 MAC/路由（或调 bpf_fib_lookup）。",
   ]),
   dict(t="note", kind="src", x="MAX_TAIL_CALL_CNT=33（bpf.h:2604）；core.c:2187 检查 tail_call_cnt >= 上限则停止跳转。cilium_tail_call_buffer4 在 bpf_lxc.c:1133（PERCPU_ARRAY，value=struct ct_buffer4），tail call 前 map_update、跳转后 map_lookup 恢复状态。")],
  [dict(loc=L("cilium", "bpf/bpf_xdp.c", 1, "SPDX"), what="XDP 程序入口文件"),
   dict(loc=R("kern", "xdp_do_redirect"), what="XDP redirect 实现"),
   dict(loc=R("kern", "bpf_redirect"), what="tc redirect helper"),
   dict(loc=R("kern", "bpf_skb_fib_lookup"), what="查内核路由表"),
   dict(loc=L("kern", "include/linux/bpf.h", 2604, "MAX_TAIL_CALL_CNT 33"), what="tail call 上限"),
   dict(loc=L("cilium", "bpf/bpf_lxc.c", 1133, "cilium_tail_call_buffer4"), what="tail call 间传状态的 per-CPU buffer"),
   dict(loc=R("cilium", "cil_sock4_connect"), what="socket LB")],
  [dict(name="bpf-lb-acceleration", default="disabled", note="NodePort XDP 加速（native/generic/disabled）", loc=L("cilium", "Documentation/cmdref/cilium-agent.md", 49, "bpf-lb-acceleration")),
   dict(name="MAX_TAIL_CALL_CNT", default="33", note="内核硬上限，不可调", loc=L("kern", "include/linux/bpf.h", 2604, "MAX_TAIL_CALL_CNT 33"))],
  ["XDP：驱动收包 → bpf_xdp 程序 → XDP_DROP/REDIRECT/TX（skb 未分配）",
   "socket LB：connect → 查 LB map → 改写 user_ip4 → 内核用 PodIP 建连",
   "tail call：主程序 → bpf_tail_call(PROG_ARRAY, idx) → 子程序继续",
   "redirect：算好目的 → bpf_redirect(ifindex) → 包直送设备队列"],
  [dict(t="p", x="为什么 XDP 比 tc 快？"),
   dict(t="ul", x=[
       "tc 钩子在 skb 分配之后（协议栈已为包分配了 sk_buff 结构）；XDP 在驱动收包最早期，skb 还没分配，省掉分配/初始化开销。",
       "XDP 还能用 XDP_TX 直接从原网卡发回（免路由），或 XDP_REDIRECT 送到另一网卡/CPU。DDoS 防御常用 XDP_DROP 在最早期丢包。",
   ]),
   dict(t="note", kind="infer", x="「XDP 免 skb 分配」由 xdp_buff 与 sk_buff 的结构差异推出；具体驱动实现（如 mlx5）不在本课提取范围，标注为推断。")],
  [dict(wrong="「XDP 能处理出站包」", right="XDP 只在入站（驱动收包）执行。出站加速用 tc egress 或 bpf_redirect。", loc=R("kern", "xdp_do_redirect")),
   dict(wrong="「tail call 可以无限跳」", right="硬上限 33 次（MAX_TAIL_CALL_CNT），超过则停止跳转返回。这是防止程序链无限递归的安全限制。", loc=L("kern", "include/linux/bpf.h", 2604, "MAX_TAIL_CALL_CNT 33")),
   dict(wrong="「bpf_redirect 会查路由」", right="bpf_redirect 只按 ifindex 直送设备，不查路由。要查路由得先调 bpf_fib_lookup 拿下一跳和 MAC。", loc=R("kern", "bpf_skb_fib_lookup"))])

M("m7", "资源控制", "资源控制：配额与上限",
  "eBPF 没有 cgroup 式 QoS，它的资源控制是「硬上限+配额」：verifier 1M 指令状态、tail call 33 次、map 容量按内存比例、CT 条目 LRU 淘汰、ringbuf 固定大小。理解这些上限，就理解了「为什么我的程序/连接被限制」。",
  "像游乐场的限流：每个项目有身高限制（verifier 复杂度）、每人限玩 33 次接力（tail call）、储物柜数量有限（map max_entries）、柜子满了清理最久不用的（LRU）。不是按优先级分配，是硬边界。",
  "eBPF 的资源控制分两类：内核硬上限（BPF_COMPLEXITY_LIMIT_INSNS=1M、MAX_TAIL_CALL_CNT=33、BPF_MAXINSNS）和可配置配额（map max_entries、CT 容量、ringbuf 大小）。Cilium 在此之上加 map 动态 sizing（按节点内存比例）。",
  [dict(t="p", x="关键上限与配额："),
   dict(t="ul", x=[
       "<b>verifier 复杂度</b>：1M 指令状态（硬上限），超了拒绝加载。",
       "<b>tail call</b>：33 次（硬上限）。",
       "<b>map 容量</b>：max_entries 创建时定死；Cilium 按 bpf-map-dynamic-size-ratio（默认 0.0025）× 节点内存算 CT/LB/NAT 容量。",
       "<b>CT 淘汰</b>：LRU_HASH 满了淘汰最久未用；Go GC 按 lifetime 定期清理。",
       "<b>ringbuf</b>：固定字节数，满了 reserve 失败（不阻塞）。",
   ]),
   dict(t="note", kind="src", x="bpf-map-dynamic-size-ratio 默认 0.0025（cmdref:62）：CT TCP 容量 = 内存 × ratio / 条目大小，四舍五入到 2 的幂。")],
  [dict(loc=L("kern", "include/linux/bpf.h", 2603, "BPF_COMPLEXITY_LIMIT_INSNS"), what="verifier 上限"),
   dict(loc=L("kern", "include/linux/bpf.h", 2604, "MAX_TAIL_CALL_CNT 33"), what="tail call 上限"),
   dict(loc=R("kern", "htab_map_alloc"), what="hash map 容量分配"),
   dict(loc=R("kern", "bpf_lru_pop_free"), what="LRU 淘汰"),
   dict(loc=R("kern", "bpf_ringbuf_reserve"), what="ringbuf 预留")],
  [dict(name="bpf-map-dynamic-size-ratio", default="0.0025", note="map 容量占节点内存比例", loc=L("cilium", "Documentation/cmdref/cilium-agent.md", 64, "bpf-map-dynamic-size-ratio")),
   dict(name="bpf-ct-global-tcp-max", default="524288", note="CT TCP 容量上限", loc=L("cilium", "Documentation/cmdref/cilium-agent.md", 36, "bpf-ct-global-tcp-max")),
   dict(name="bpf-ct-timeout-regular-tcp", default="2h13m20s", note="CT TCP 条目寿命（6h）", loc=L("cilium", "Documentation/cmdref/cilium-agent.md", 38, "bpf-ct-timeout-regular-tcp"))],
  ["加载期：verifier 检查指令状态数 < 1M，否则拒绝",
   "运行期：tail call 计数 >= 33 则停止跳转",
   "map 满：LRU 淘汰最久未用（CT）或返回 E2BIG（HASH）",
   "Go GC：按 CT lifetime 定期清理过期条目"],
  [dict(t="p", x="为什么是硬上限而不是动态配额？"),
   dict(t="ul", x=[
       "内核安全要求确定性边界：verifier 必须在有限步内完成（否则加载本身成为 DoS），tail call 必须有限（否则无限递归）。这些是「证明可行」的前提，不能动态放宽。",
       "map 容量则是资源权衡：大了占内存，小了淘汰频繁。Cilium 用内存比例自动算，让用户不用手调。",
   ]),
   dict(t="note", kind="infer", x="「硬上限是证明可行的前提」为设计动机推断；源码只定义了数值，未明说动机。")],
  [dict(wrong="「CT 容量越大越好」", right="大了占内存（每条目几十字节×百万级），且 GC 扫描更久。按节点内存比例自动算通常够用；连接数真多再调。", loc=L("cilium", "Documentation/cmdref/cilium-agent.md", 64, "bpf-map-dynamic-size-ratio")),
   dict(wrong="「ringbuf 满了会阻塞等待」", right="bpf_ringbuf_reserve 满了返回 NULL（不阻塞），BPF 程序需自己处理丢弃。这是为了不阻塞内核路径。", loc=R("kern", "bpf_ringbuf_reserve")),
   dict(wrong="「verifier 上限可以调大」", right="BPF_COMPLEXITY_LIMIT_INSNS 是编译期宏，不可运行时调。程序太复杂只能简化逻辑或拆 tail call。", loc=L("kern", "include/linux/bpf.h", 2603, "BPF_COMPLEXITY_LIMIT_INSNS"))])

M("m8", "运维", "运维与排障：trace · drop · monitor · bpftool",
  "不改源码也要会看病：Cilium 的 trace 事件几乎把每个决策都打印出来（TRACE_REASON_*），丢包有 DROP_* 原因码；cilium monitor 实时看包轨迹；bpftool 看内核里的 prog/map；verifier 日志告诉你程序为什么被拒。",
  "像医院的监护仪：trace 是「每个生命体征的实时记录」，drop 是「报警代码」，monitor 是「 bedside 显示屏」，bpftool 是「透视机」（看内核里装了什么程序/柜子），verifier 日志是「安检拒入的理由单」。",
  "Cilium 观测三件套：send_trace_notify（TRACE_REASON_*，经 cilium_events PERF_EVENT_ARRAY 上报）、send_drop_notify（DROP_* 原因码）、cilium_metrics（PERCPU_HASH）计数。工具：cilium monitor/status、bpftool prog/map、verifier log_buf。",
  [dict(t="p", x="排障路径："),
   dict(t="ul", x=[
       "<b>Service 不通</b>：cilium status 看 KPR/CT/LB 状态 → cilium monitor 看包在哪被丢 → bpftool map dump 看 LB/CT 条目对不对。",
       "<b>程序加载失败</b>：看 verifier 日志（log_buf），定位哪条指令被拒（越界/未初始化/复杂度）。",
       "<b>丢包</b>：cilium monitor --type drop 看 DROP_* 原因码（CT 满/策略拒绝/无路由…）。",
       "<b>性能</b>：bpftool prog show 看 JIT 是否生效、run_time_ns；metrics map 看每 CPU 计数。",
   ]),
   dict(t="note", kind="src", x="send_trace_notify/_send_drop_notify 在 bpf/lib/dbg.h 与 drop.h；内部调 ctx_event_output（bpf_perf_event_output）写 cilium_events map（PERF_EVENT_ARRAY，events.h:9），用户态 cilium monitor 经 perf buffer 消费。Cilium 事件通道用的是 perfbuf 而不是 ringbuf。")],
  [dict(loc=R("cilium", "send_trace_notify"), what="trace 事件上报"),
   dict(loc=R("cilium", "_send_drop_notify"), what="drop 事件上报"),
   dict(loc=L("cilium", "bpf/lib/drop.h", 136, "_send_drop_notify"), what="drop 通知实现"),
   dict(loc=L("cilium", "bpf/lib/events.h", 9, "BPF_MAP_TYPE_PERF_EVENT_ARRAY"), what="cilium_events 事件通道（perfbuf）"),
   dict(loc=R("libbpf", "perf_buffer__new"), what="用户态读 perfbuf（同类机制）"),
   dict(loc=R("kern", "bpf_ringbuf_reserve"), what="ringbuf（内核另一代通道，Cilium 未用）")],
  [dict(name="debug", default="false", note="开启 BPF 调试日志（cilium_dbg）", loc=L("cilium", "Documentation/cmdref/cilium-agent.md", 96, "debug")),
   dict(name="enable-bpf-masquerade", default="false", note="BPF SNAT 替代 iptables masquerade", loc=L("cilium", "Documentation/cmdref/cilium-agent.md", 125, "enable-bpf-masquerade"))],
  ["BPF 程序决策点 → send_trace_notify（ reason + 包信息）",
   "丢包 → send_drop_notify（DROP_* 原因码）",
   "事件经 cilium_events（PERF_EVENT_ARRAY）→ 用户态 cilium monitor 消费",
   "bpftool prog/map 直接查内核状态；verifier log_buf 看加载失败原因"],
  [dict(t="p", x="为什么 trace 用 perf 事件缓冲而不是 printk？"),
   dict(t="ul", x=[
       "printk 慢且会刷屏（每包一条日志能拖垮内核）。perf 事件缓冲是 per-CPU 环形缓冲，BPF 程序经 bpf_perf_event_output 无锁写入，用户态按需消费，满了丢新事件不影响包处理。",
       "内核还有更新一代的 ringbuf（单一共享缓冲 + reserve/commit 零拷贝，免按 CPU 轮询），但 Cilium v1.20.5 的 cilium_events 仍是 PERF_EVENT_ARRAY（events.h:9），不是 ringbuf。",
   ]),
   dict(t="note", kind="src", x="ringbuf.c 的 consumer_pos/producer_pos 经 mmap 共享给用户态——这是内核 ringbuf 的机制，供对比理解；Cilium 事件走的是 perfbuf 路径。")],
  [dict(wrong="「cilium monitor 能看到所有包」", right="默认只上报 trace/drop 事件（采样/关键决策点），不是每包全量。全量抓包用 tcpdump 或 Hubble。", loc=R("cilium", "send_trace_notify")),
   dict(wrong="「verifier 日志没用」", right="log_buf 精确到「第 N 条指令、哪个寄存器、为什么被拒」，是调试加载失败的唯一权威依据。libbpf 会自动翻倍重试拿全日志。", loc=R("libbpf", "bpf_prog_load")),
   dict(wrong="「drop 原因码随便看看」", right="DROP_* 码直接定位问题层：CT 满（调容量）、策略拒绝（查 policy）、无路由（查 ipcache/fib）。比盲目抓包高效得多。", loc=R("cilium", "_send_drop_notify"))])

M("m9", "构建", "构建与测试：三个仓库怎么编、怎么验",
  "内核 eBPF 跟着内核编（CONFIG_BPF/CONFIG_BPF_JIT）；libbpf 是标准 C 库（make）；Cilium 的 BPF 程序由 agent 运行时用 clang 按需编译（每个 endpoint 一份），Go 侧用 cilium/ebpf 加载。测试从 selftests 到 cilium connectivity test。",
  "内核是「出厂自带的安全门生产线」；libbpf 是「通用安装工具包」；Cilium 是「按每户户型定制门（clang 按需编译）+ 物业统一安装（Go loader）」。测试是「装完挨个推拉确认」。",
  "内核 eBPF 编译进内核（kernel/bpf/，CONFIG_BPF=y）；libbpf 用 make 编 libbpf.a/so；Cilium BPF 用 clang -target bpf -O2 编译（loader/compile.go），Go agent 用 go build；测试用 kernel selftests/bpf、libbpf CI、cilium connectivity test。",
  [dict(t="p", x="三套构建的关键点："),
   dict(t="ul", x=[
       "<b>内核</b>：CONFIG_BPF/CONFIG_BPF_SYSCALL/CONFIG_BPF_JIT 决定 eBPF 是否可用。verifier/JIT 编进内核，不是模块。",
       "<b>libbpf</b>：make -C src 编静态/动态库；bpftool（内核 tools/bpf/bpftool）用它。",
       "<b>Cilium BPF</b>：不是预编译！agent 运行时按 endpoint 配置生成宏头文件，clang 编译（有模板缓存）。1.20 起部分配置改用 .rodata.config 段（DECLARE_CONFIG 宏）：变量带 BTF decl_tag，Go 侧在加载期经 CollectionSpec.Variables 直接改写值——这部分配置变更无需重编译。",
       "<b>Cilium Go</b>：go build，用 cilium/ebpf v0.22.0 加载 ELF。",
   ]),
   dict(t="note", kind="src", x="compile.go:160 的 compile() 调 clang；writeNodeConfigHeader/writeNetdevHeader 生成 C 宏头文件。static_data.h:9 定义 __CONFIG_SECTION=\".rodata.config\"，DECLARE_CONFIG（:15）把变量放进该段并打 btf_decl_tag；loader/endpoint.go:205 的 Constants: endpointConfiguration(...) 在加载期注入配置值。")],
  [   dict(loc=R("cilium", "compile"), what="Cilium clang 编译入口"),
   dict(loc=L("cilium", "bpf/lib/static_data.h", 15, "DECLARE_CONFIG(type"), what=".rodata.config 配置变量宏"),
   dict(loc=L("cilium", "pkg/datapath/loader/endpoint.go", 205, "Constants:"), what="加载期注入配置（免重编译）"),
   dict(loc=R("cilium", "writeNodeConfigHeader"), what="生成 node_config.h"),
   dict(loc=R("cilium", "writeNetdevHeader"), what="生成 netdev_config.h"),
   dict(loc=R("cilium", "ReloadDatapath"), what="endpoint 重建 datapath"),
   dict(loc=R("libbpf", "bpf_object__open_file"), what="libbpf 打开 ELF"),
   dict(loc=L("kern", "kernel/bpf/Makefile", 1, "SPDX"), what="内核 bpf 构建")],
  [dict(name="clang", default="（运行时调用）", note="Cilium 用 clang 编 BPF，版本影响可用性", loc=R("cilium", "compile")),
   dict(name="CONFIG_BPF_JIT", default="y（多数发行版）", note="内核 JIT 开关", loc=R("kern", "bpf_int_jit_compile"))],
  ["Cilium agent 启动 → 检测 clang/内核特性",
   "endpoint 创建 → 生成 ep_config.h → clang 编译 bpf_lxc.c",
   "cilium/ebpf 加载 ELF → verifier → JIT → attach",
   "变更 → ReloadDatapath 重新编译/加载（原子替换）"],
  [dict(t="p", x="为什么 Cilium 要运行时编译而不是预编译？"),
   dict(t="ul", x=[
       "每个 endpoint 的 identity/IP/策略开关不同，编译期宏把这些固化进程序，运行时常量折叠，比运行时查 map 更快。",
       "代价：需要节点上有 clang，编译有开销（所以有编译缓存 loader/cache.go）。这是「用编译期换运行期」的权衡。",
       "1.20 的新方向：把「值会变但结构不变」的配置迁到 .rodata.config（DECLARE_CONFIG + CONFIG() 访问），加载期由 Go 改写变量——同一份 ELF 模板可服务不同配置，减少重编译次数。",
   ]),
   dict(t="note", kind="infer", x="「常量折叠比查 map 快」为设计动机推断；源码体现了按需编译、缓存与 .rodata.config 机制，未明说性能动机。")],
  [dict(wrong="「Cilium BPF 是预编译的 .o」", right="是 agent 运行时用 clang 按 endpoint 配置编译的，每个 endpoint 可能不同。节点需要 clang。", loc=R("cilium", "compile")),
   dict(wrong="「libbpf 和 cilium/ebpf 能混用」", right="两套独立实现，各自管理 fd/生命周期。Cilium 全用 cilium/ebpf（Go），不链接 libbpf。", loc=L("cilium", "go.mod", 21, "cilium/ebpf v0.22.0")),
   dict(wrong="「BPF 程序改一行要重启 agent」", right="ReloadDatapath 支持原子替换：编译新程序 → attach 替换旧的 → 旧的引用计数归零后释放。不中断流量。", loc=R("cilium", "ReloadDatapath"))])

# ============================================================
# 结构体浏览器（策展筛选 + 说明）
# ============================================================
STRUCT_NOTES = {
    "bpf_reg_state": "verifier 的核心：每个寄存器的抽象状态。type 决定它是什么（指针/标量/ctx），umin/umax 是取值范围，tnum 是已知位。check_mem_access 靠它判断访问是否合法。",
    "bpf_map": "内核 map 的通用描述：type/ops/key_size/value_size/max_entries。所有 map 类型（hash/array/lru…）共用这个头，ops 指向各自实现。",
    "bpf_prog": "一个已加载的 BPF 程序：type、jited（是否 JIT）、len（指令数）、aux（辅助信息）。位域标志记录各种能力。",
    "bpf_map_ops": "map 类型的操作表（函数指针）：alloc/lookup/update/delete…。bpf_map_types[] 按 type 索引到对应 ops。",
    "bpf_htab": "hash map 实现：buckets 数组 + 每桶 spinlock + 元素池。prealloc 模式启动时分配全部元素。",
    "bpf_ringbuf": "ringbuf 实现：consumer_pos/producer_pos 两个 mmap 共享页 + 数据区。BPF 写 producer，用户态读 consumer。",
    "bpf_prog_aux": "程序的辅助信息（100+ 字段）：name、tag、jit 数据、attach 信息、BTF、stats。策展只列关键。",
    "bpf_insn": "一条 BPF 指令（8 字节）：code（操作）+ dst_reg/src_reg（寄存器）+ off（偏移）+ imm（立即数）。ldimm64 占两条。",
    "bpf_object": "libbpf 的核心对象：一个 ELF 文件解析后的全部状态——maps/progs 数组、BTF、重定位记录、fd。",
    "bpf_map": "libbpf 侧的 map 描述：name、type、key/value size、max_entries、fd、pin 路径。与内核 bpf_map 同名但不同结构。",
    "bpf_program": "libbpf 侧的程序描述：name、SEC 名、prog_type、指令数组、relo 记录、fd。",
    "ipv4_ct_tuple": "CT 的 key：五元组（saddr/daddr/sport/dport/nexthdr）+ 方向标志。反向键用于 REPLY 查找。",
    "ct_entry": "CT 的 value：NAT 地址/端口、TCP 状态、lifetime、packets/bytes 计数、proxy_port（L7 重定向）。",
    "lb4_key": "LB service 的 key：ClusterIP + port + proto。查它得到 lb4_service。",
    "lb4_service": "LB service 的 value：后端数、标志（NodePort/ExternalIP/LoadBalancer）、L7 代理端口、会话亲和。",
    "lb4_backend": "LB backend 的 value：PodIP + port + 状态（active/quarantined）。",
    "policy_key": "策略 map 的 key：identity + port + proto + 方向。注意是 identity 不是 IP。",
    "policy_entry": "策略 map 的 value：允许/拒绝标志、代理端口、字节/包计数。",
    "ipcache_key": "ipcache 的 key：IP（+ cluster_id）。查它得到 remote_endpoint_info。",
    "remote_endpoint_info": "ipcache 的 value：security identity + 位置（本机/远端节点/集群外）+ 隧道端点。",
    "endpoint_info": "本机 endpoint 信息：ifindex、identity、MAC、IP。lxc map 的 value。",
}
STRUCT_PICK = {
    "bpf_prog_aux": ["name", "tag", "jit_data", "jited_len", "attach_btf", "attach_btf_id", "prog", "used_maps", "map_fds", "func_cnt", "aux"],
}

structs = []
for repo, key in [("kern", "kernStructs"), ("libbpf", "libbpfStructs"), ("cilium", "ciliumStructs")]:
    for s in FACTS[key]:
        t = s["type"]
        fields = s["fields"]
        if t in STRUCT_PICK:
            want = set(STRUCT_PICK[t])
            picked = [f for f in fields if f["name"] in want]
            if picked:
                fields = picked
        structs.append({
            "type": t,
            "loc": PREFIX[repo] + s["loc"],
            "note": STRUCT_NOTES.get(t, ""),
            "fields": fields,
        })

# ============================================================
# 策展参数（影响大/常调/易误解）
# ============================================================
criteria = [
    dict(k="影响大（I=3）", x="改变数据路径或正确性：KPR 开关、datapath-mode、LB 模式/算法、CT 容量。选错性能差数倍甚至不通。"),
    dict(k="常调（F=3）", x="生产集群几乎必调：kube-proxy-replacement、routing-mode、bpf-lb-mode、CT 容量、debug。"),
    dict(k="易误解（T）", x="名字或默认值与直觉不符：KPR 默认 false、datapath-mode 默认 veth 不是 netkit、CT 是 LRU 不拒绝新连接。"),
]

params = [
    P("--kube-proxy-replacement", "BPF 替代 kube-proxy 总开关。默认 false！开启才用 socket LB + NodePort BPF。开启时自动带 bpf-lb-sock。", "KPR", 3, 3, True),
    P("--datapath-mode", "veth/netkit/netkit-l2/auto。默认 veth（不是 netkit）。netkit 需内核支持，省 tc 层。", "datapath", 3, 2, True),
    P("--routing-mode", "native/tunnel。默认 tunnel（vxlan）。native 要求底层网络能路由 PodIP。", "路由", 3, 3),
    P("--tunnel-protocol", "vxlan/geneve。默认 vxlan。tunnel 模式下的封装协议。", "路由", 2, 2),
    P("--bpf-lb-mode", "snat/dsr/hybrid。默认 snat。NodePort 回包路径：snat 经本节点，dsr 直接回客户端。", "LB", 3, 3, True),
    P("--bpf-lb-algorithm", "random/maglev。默认 random。maglev 一致性哈希，后端变化时连接扰动小。", "LB", 2, 2),
    P("--bpf-lb-acceleration", "disabled/native/generic。默认 disabled。NodePort XDP 加速，native 需网卡支持。", "LB", 2, 1),
    P("--bpf-ct-global-tcp-max", "CT TCP 容量。默认 524288。LRU 淘汰，满了丢最久未用连接的回包。", "CT", 3, 3, True),
    P("--bpf-map-dynamic-size-ratio", "map 容量占节点内存比例。默认 0.0025。自动算 CT/LB/NAT 容量。", "CT", 3, 2),
    P("--bpf-ct-timeout-regular-tcp", "CT TCP 条目寿命。默认 2h13m20s。空闲超时后 GC 清理。", "CT", 2, 2),
    P("--enable-bpf-masquerade", "BPF SNAT 替代 iptables masquerade。默认 false。开启需 KPR。", "NAT", 2, 2),
    P("--enable-ipv4-masquerade", "IPv4 出集群 SNAT。默认 true。Pod 访问集群外时源地址换成节点 IP。", "NAT", 2, 2),
    dict(n="--debug (-D)", d="false", x="BPF 调试日志（cilium_dbg）。默认 false。排障时开，性能开销大。", c="观测", I=2, F=3, T=False,
         loc=L("cilium", "Documentation/cmdref/cilium-agent.md", 96, "debug")),
    P("--enable-endpoint-routes", "每 endpoint 独立路由。默认 false。开启才在 veth egress 挂 cil_to_container（RequireEgressProg），ingress 策略路径随之改变。", "路由", 2, 2),
    P("--enable-tcx", "用 tcx 挂 endpoint 程序（内核支持时）。默认 true。tcx 基于 bpf_mprog，支持多程序有序 attach，替代旧 cls_bpf/netlink 方式。", "datapath", 2, 2),
    P("--bpf-lb-sock", "socket LB（E/W 流量）。默认 false，KPR 开启时自动 true。connect 时改写 ClusterIP。", "KPR", 3, 2, True),
    dict(n="--install-iptables-rules", d="true", x="装基础 iptables 规则。默认 true。与 KPR 配合，KPR 全量替代时可关。", c="KPR", I=2, F=1, T=False,
         loc=L("cilium", "pkg/option/config.go", 303, "install-iptables-rules")),
    DV("EnableBPFTProxy", "BPF TProxy（L7 重定向）。默认 false。Envoy 透明代理用。", "L7", 1, 1),
    DV("EnableEndpointRoutes", "per-endpoint 路由。默认 false。", "路由", 1, 1),
    # 内核/libbpf 上限型
    dict(n="BPF_COMPLEXITY_LIMIT_INSNS", d="1000000", x="verifier 检查的指令状态上限（硬上限，编译期宏）。超了拒绝加载，不可运行时调。", c="内核", I=3, F=1, T=True,
         loc=L("kern", "include/linux/bpf.h", 2603, "BPF_COMPLEXITY_LIMIT_INSNS")),
    dict(n="MAX_TAIL_CALL_CNT", d="33", x="tail call 次数硬上限。超过停止跳转。防无限递归。", c="内核", I=2, F=1, T=True,
         loc=L("kern", "include/linux/bpf.h", 2604, "MAX_TAIL_CALL_CNT 33")),
    dict(n="SEC() 宏", d="__attribute__((section(...), used))", x="把函数/变量放进指定 ELF 段。libbpf 按段名识别 prog/map。写错段名加载失败。", c="libbpf", I=3, F=2, T=True,
         loc=L("libbpf", "src/bpf_helpers.h", 1, "SPDX")),
]

# ============================================================
# 内核事实表（全部带源码出处）
# ============================================================
kernFacts = [
    dict(k="bpf() 系统调用", v="单一 syscall，cmd 分派 42 种操作（7.4 为 SYSCALL_DEFINE5，多 token 参数）", loc=L("kern", "kernel/bpf/syscall.c", 6602, "SYSCALL_DEFINE5(bpf"), c="源码明确"),
    dict(k="verifier 复杂度上限", v="1M 指令状态（BPF_COMPLEXITY_LIMIT_INSNS），超了拒绝", loc=L("kern", "include/linux/bpf.h", 2603, "BPF_COMPLEXITY_LIMIT_INSNS"), c="源码明确"),
    dict(k="tail call 上限", v="33 次（MAX_TAIL_CALL_CNT）", loc=L("kern", "include/linux/bpf.h", 2604, "MAX_TAIL_CALL_CNT 33"), c="源码明确"),
    dict(k="verifier 本质", v="静态代码分析器，走所有条件分支直到 exit", loc=L("kern", "kernel/bpf/verifier.c", 64, "static code analyzer"), c="注释原话"),
    dict(k="map 类型注册", v="X-macro：bpf_types.h 的 BPF_MAP_TYPE 行被 syscall.c:71 展开，35 种", loc=L("kern", "kernel/bpf/syscall.c", 71, "bpf_map_types"), c="源码明确"),
    dict(k="JIT 寄存器映射", v="BPF R0→rax, R1→rdi… 对齐 x86-64 调用约定", loc=R("kern", "do_jit"), c="源码明确"),
    dict(k="ringbuf 零拷贝", v="consumer/producer_pos 经 mmap 共享，reserve/commit 机制", loc=R("kern", "bpf_ringbuf_reserve"), c="源码明确"),
    dict(k="CT map 类型", v="LRU_HASH，满了淘汰最久未用，不拒绝新连接", loc=L("cilium", "bpf/lib/conntrack_map.h", 105, "BPF_MAP_TYPE_LRU_HASH"), c="源码明确"),
    dict(k="Cilium KPR 默认", v="false（kpr.go:25），开启自动带 socket LB", loc=L("cilium", "pkg/kpr/kpr.go", 25, "KubeProxyReplacement: false"), c="源码明确"),
    dict(k="Cilium datapath 默认", v="veth（defaults.go:245），netkit 需显式开启", loc=L("cilium", "pkg/defaults/defaults.go", 245, 'DatapathMode = "veth"'), c="源码明确"),
    dict(k="Cilium eBPF 库", v="github.com/cilium/ebpf v0.22.0（Go），不用 libbpf（C）", loc=L("cilium", "go.mod", 21, "cilium/ebpf v0.22.0"), c="源码明确"),
    dict(k="libbpf SEC 表", v="116 个 sec_defs，SEC 名→prog_type/attach_type", loc=L("libbpf", "src/libbpf.c", 10840, "section_defs"), c="源码明确"),
]

# ============================================================
# 术语表
# ============================================================
glossary = [
    dict(en="eBPF", cn="扩展伯克利包过滤器", x="内核内沙箱虚拟机：字节码经 verifier 证明安全后 JIT 执行，挂在网络/跟踪/安全钩子。"),
    dict(en="verifier", cn="验证器", x="静态代码分析器，走所有分支证明程序安全（无越界/死循环/未初始化）。kernel/bpf/verifier.c。"),
    dict(en="JIT", cn="即时编译", x="把已验证的 BPF 字节码翻译成 x86 原生指令，接近原生速度。arch/x86/net/bpf_jit_comp.c。"),
    dict(en="BPF map", cn="BPF 映射", x="内核键值存储，用户态和 BPF 程序都能访问。hash/array/lru/ringbuf/prog_array 等类型。"),
    dict(en="helper", cn="辅助函数", x="BPF 程序能调的白名单内核功能（redirect/fib_lookup/map_lookup…），经 bpf_func_proto 注册。"),
    dict(en="tail call", cn="尾调用", x="BPF 程序经 PROG_ARRAY 跳转到另一程序，上限 33 次。拆大程序绕过 verifier 复杂度。"),
    dict(en="XDP", cn="快速数据路径", x="eXpress Data Path，网卡驱动收包最早期执行 BPF（skb 未分配），可 DROP/REDIRECT/TX。"),
    dict(en="tc", cn="流量控制", x="Traffic Control，内核 qdisc 层。cls_bpf 把 BPF 挂到 tc ingress/egress。"),
    dict(en="tcx", cn="tc 扩展 attach 点", x="新的 bpf_link attach 点，支持多程序优先级排序、原子替换。比 cls_bpf 现代。"),
    dict(en="netkit", cn="netkit 设备", x="新型虚拟网络设备，BPF 挂 peer 端，省 tc 层。Cilium 可选 datapath-mode。"),
    dict(en="veth", cn="虚拟以太网对", x="成对的虚拟网卡，容器一端主机一端。Cilium 默认 datapath，BPF 挂主机侧 tc。"),
    dict(en="cgroup BPF", cn="cgroup BPF 钩子", x="挂在 cgroup 上的 BPF，拦截进程系统调用（connect/bind/sendmsg）。socket LB 用。"),
    dict(en="socket LB", cn="套接字负载均衡", x="connect 时经 cgroup/connect4 改写 ClusterIP→PodIP，免每包 NAT。"),
    dict(en="kube-proxy replacement", cn="kube-proxy 替代", x="Cilium 用 BPF 替代 kube-proxy 的 iptables/IPVS。默认 false，需开启。"),
    dict(en="CT", cn="连接跟踪", x="Connection Tracking，记住每条连接的状态和 NAT 信息。LRU_HASH map。"),
    dict(en="SNAT/DNAT", cn="源/目的地址转换", x="SNAT 改源地址（出网），DNAT 改目的地址（入站 LB）。"),
    dict(en="identity", cn="安全身份", x="一组 label 的哈希编号（数字），策略基于它而非 IP。Pod 重建 IP 变 identity 不变。"),
    dict(en="ipcache", cn="IP 缓存 map", x="IP→identity+位置的映射。BPF 程序查它知道目的 IP 是谁、在哪。"),
    dict(en="NodePort", cn="节点端口", x="K8s Service 类型，在每个节点开端口转发到 Pod。Cilium 用 bpf_host 做 DNAT/SNAT。"),
    dict(en="ClusterIP", cn="集群 IP", x="K8s Service 的虚拟 IP，只在集群内可达。socket LB 在 connect 时改写它。"),
    dict(en="CO-RE", cn="一次编译到处运行", x="Compile Once Run Everywhere，靠 BTF 字段重定位让 BPF 程序跨内核版本运行。"),
    dict(en="BTF", cn="BPF 类型格式", x="BPF Type Format，内核类型信息（/sys/kernel/btf/vmlinux）。CO-RE 和 BTF map 定义依赖它。"),
    dict(en="libbpf", cn="libbpf 库", x="C 生态标准 BPF 加载器：解析 ELF、CO-RE 重定位、加载、attach。Cilium 不用它。"),
    dict(en="cilium/ebpf", cn="cilium/ebpf 库", x="Go 的 eBPF 库（v0.22.0），Cilium 用它加载 BPF。与 libbpf 机制同源、实现独立。"),
    dict(en="SEC()", cn="段声明宏", x="__attribute__((section(...), used))，把函数/变量放进 ELF 段。libbpf 按段名识别。"),
    dict(en="bpffs", cn="BPF 文件系统", x="/sys/fs/bpf，map/prog 可 pin 到这里跨程序/跨重启共享。"),
    dict(en="bpf_link", cn="BPF 链接", x="attach 的抽象：link fd 管理程序与钩子的绑定，支持原子替换、生命周期管理。"),
    dict(en="ringbuf", cn="环形缓冲", x="BPF_MAP_TYPE_RINGBUF，单一共享缓冲，reserve/commit 零拷贝，用户态 epoll 消费。"),
    dict(en="perfbuf", cn="perf 缓冲", x="BPF_MAP_TYPE_PERF_EVENT_ARRAY，per-CPU 缓冲，老式事件通道。ringbuf 更优。"),
    dict(en="LRU_HASH", cn="最近最少使用哈希", x="BPF_MAP_TYPE_LRU_HASH，满了淘汰最久未用条目。CT map 用它。"),
    dict(en="PROG_ARRAY", cn="程序数组", x="BPF_MAP_TYPE_PROG_ARRAY，存 prog fd，tail call 按索引跳转。"),
    dict(en="tnum", cn="三态数", x="tristate number，(value,mask) 表示寄存器哪些位已知。verifier 抽象解释用。"),
    dict(en="DROP 原因码", cn="丢包原因码", x="DROP_* 常量，标识丢包原因（CT 满/策略拒绝/无路由…）。cilium monitor 可见。"),
    dict(en="TRACE_REASON", cn="追踪原因", x="TRACE_REASON_* 常量，标识 trace 事件类型（策略/CT/转发…）。"),
    dict(en="Hubble", cn="Hubble 观测", x="Cilium 的流观测组件，基于 BPF 事件做服务依赖/延迟/丢包可视化。"),
    dict(en="Envoy", cn="Envoy 代理", x="L7 代理，Cilium L7 策略把包重定向到它（CT 标记 proxy_port）。"),
]

# ============================================================
# 自检清单（结论级说法逐条标可信度）
# ============================================================
checklist = [
    dict(i="bpf() 是单一 syscall，cmd 分派 42 种操作", c="源码支撑", loc=L("kern", "kernel/bpf/syscall.c", 6602, "SYSCALL_DEFINE5(bpf"), n="7.4 为 DEFINE5（多 token 参数）；uapi bpf_cmd 枚举 42 值"),
    dict(i="verifier 走所有条件分支证明安全", c="注释说明", loc=L("kern", "kernel/bpf/verifier.c", 64, "static code analyzer"), n="注释原话：static code analyzer…All paths of conditional branches"),
    dict(i="verifier 复杂度上限 1M 指令状态", c="源码支撑", loc=L("kern", "include/linux/bpf.h", 2603, "BPF_COMPLEXITY_LIMIT_INSNS"), n="宏定义 1000000，注释 yes. 1M insns"),
    dict(i="tail call 上限 33 次", c="源码支撑", loc=L("kern", "include/linux/bpf.h", 2604, "MAX_TAIL_CALL_CNT 33"), n="core.c:2187 检查超限停止"),
    dict(i="JIT 把 BPF 寄存器映射到 x86 寄存器", c="源码支撑", loc=R("kern", "do_jit"), n="do_jit 逐条翻译，R0→rax R1→rdi"),
    dict(i="map 类型经 X-macro 注册（35 种）", c="源码支撑", loc=L("kern", "kernel/bpf/syscall.c", 71, "bpf_map_types"), n="bpf_types.h BPF_MAP_TYPE 行被 #include 展开"),
    dict(i="hash map 用 bucket+spinlock，prealloc 预分配", c="源码支撑", loc=R("kern", "htab_map_alloc"), n="hashtab.c htab_map_alloc/lookup"),
    dict(i="ringbuf 经 mmap 共享 consumer/producer 页", c="源码支撑", loc=R("kern", "bpf_ringbuf_reserve"), n="ringbuf.c reserve/commit 机制"),
    dict(i="libbpf SEC 表 116 个，SEC 名→prog_type", c="源码支撑", loc=L("libbpf", "src/libbpf.c", 10840, "section_defs"), n="sec_defs 数组，scan.py 抓取 116 条"),
    dict(i="libbpf 加载流程：open→create maps→relocate→load→attach", c="源码支撑", loc=R("libbpf", "bpf_object__load"), n="bpf_object__load 步骤序列"),
    dict(i="CO-RE 字段重定位靠 BTF", c="源码支撑", loc=R("libbpf", "bpf_core_calc_relo_insn"), n="relo_core.c calc_relo_insn/patch_insn"),
    dict(i="Cilium 用 cilium/ebpf（Go）不用 libbpf（C）", c="源码支撑", loc=L("cilium", "go.mod", 21, "cilium/ebpf v0.22.0"), n="go.mod 依赖 v0.22.0"),
    dict(i="Cilium KPR 默认 false", c="源码支撑", loc=L("cilium", "pkg/kpr/kpr.go", 25, "KubeProxyReplacement: false"), n="defaultFlags KubeProxyReplacement: false"),
    dict(i="KPR 开启自动带 socket LB", c="源码支撑", loc=L("cilium", "pkg/kpr/kpr.go", 47, "if flags.KubeProxyReplacement"), n="NewKPRConfig: if KPR { EnableSocketLB = true }"),
    dict(i="Cilium datapath-mode 默认 veth", c="源码支撑", loc=L("cilium", "pkg/defaults/defaults.go", 245, 'DatapathMode = "veth"'), n="defaults.go:245；cmdref:94 同"),
    dict(i="Cilium BPF 运行时 clang 按需编译", c="源码支撑", loc=R("cilium", "compile"), n="compile.go:160 调 clang；writeNodeConfigHeader 生成宏"),
    dict(i="socket LB 在 connect 时改写目的地址", c="源码支撑", loc=R("cilium", "cil_sock4_connect"), n="bpf_sock.c:467 调 __sock4_xlate_fwd 改 user_ip4"),
    dict(i="CT map 是 LRU_HASH，满淘汰不拒绝", c="源码支撑", loc=L("cilium", "bpf/lib/conntrack_map.h", 105, "BPF_MAP_TYPE_LRU_HASH"), n="cilium_ct4_global type=LRU_HASH"),
    dict(i="策略基于 identity 而非 IP", c="源码支撑", loc=L("cilium", "bpf/lib/policy.h", 58, "struct policy_key"), n="policy_key 含 identity 字段；ipcache 做 IP→identity"),
    dict(i="CT 查找在策略之前（回包免策略）", c="注释说明", loc=L("cilium", "bpf/bpf_lxc.c", 1544, "Skip policy enforcement for return traffic"), n="注释原话：CT_RELATED/CT_REPLY 分支「Skip policy enforcement for return traffic.」"),
    dict(i="bpf_redirect 跳过协议栈直送设备", c="源码支撑", loc=R("kern", "bpf_redirect"), n="net/core/filter.c bpf_redirect 实现"),
    dict(i="bpf_fib_lookup 查内核路由表", c="源码支撑", loc=R("kern", "bpf_skb_fib_lookup"), n="filter.c:6805 BPF_CALL_4(bpf_skb_fib_lookup)"),
    dict(i="XDP 在 skb 分配前执行（免分配开销）", c="推断", loc=R("kern", "xdp_do_redirect"), n="xdp_buff vs sk_buff 结构差异推出；驱动实现未核对"),
    dict(i="trace/drop 经 perf 事件缓冲上报（非 ringbuf）", c="源码支撑", loc=L("cilium", "bpf/lib/events.h", 9, "BPF_MAP_TYPE_PERF_EVENT_ARRAY"), n="cilium_events 是 PERF_EVENT_ARRAY；dbg.h/drop.h 调 ctx_event_output"),
    dict(i="ipcache 是 LPM_TRIE（cilium_ipcache_v2）", c="源码支撑", loc=L("cilium", "bpf/lib/eps.h", 120, "BPF_MAP_TYPE_LPM_TRIE"), n="LPM 最长前缀匹配，支持 CIDR 条目；Go 侧名同（pkg/maps/ipcache/ipcache.go:29）"),
    dict(i="policy map 名为 cilium_policy_v3_<epID>", c="源码支撑", loc=L("cilium", "pkg/maps/policymap/policymap.go", 46, 'MapName = "cilium_policy_v3_"'), n="每 endpoint 一份，v3 前缀"),
    dict(i="cilium_metrics 是 PERCPU_HASH", c="源码支撑", loc=L("cilium", "bpf/lib/metrics.h", 29, "BPF_MAP_TYPE_PERCPU_HASH"), n="key=metrics_key（reason/dir/family），每 CPU 独立计数"),
    dict(i="cil_to_container 仅 endpoint-routes 模式挂载", c="源码支撑", loc=L("cilium", "pkg/endpoint/endpoint.go", 1009, "RequireEgressProg = true"), n="EnableEndpointRoutes=true 才置 RequireEgressProg；默认 ingress 策略经 bpf_host tail call（bpf_lxc.c:1376 注释）"),
    dict(i="1.20 部分配置走 .rodata.config 加载期改写", c="源码支撑", loc=L("cilium", "bpf/lib/static_data.h", 15, "DECLARE_CONFIG(type"), n="DECLARE_CONFIG 变量进 .rodata.config 段；loader/endpoint.go:205 Constants 注入，免重编译"),
    dict(i="--enable-tcx 默认 true", c="源码支撑", loc=L("cilium", "Documentation/cmdref/cilium-agent.md", 189, "enable-tcx"), n="cmdref:189 default true；内核支持时用 tcx 挂 endpoint 程序"),
    dict(i="tail call 间用 per-CPU array 传状态", c="源码支撑", loc=L("cilium", "bpf/bpf_lxc.c", 1133, "cilium_tail_call_buffer4"), n="cilium_tail_call_buffer4：PERCPU_ARRAY max_entries=1，tail call 不保留栈/寄存器，靠它传 CT 状态"),
    dict(i="ringbuf 比 perfbuf 优（单缓冲/零拷贝）", c="推断", loc=R("kern", "bpf_ringbuf_reserve"), n="结构差异推出；性能量级未实测"),
    dict(i="verifier 拒绝可能是复杂度超限而非 bug", c="源码支撑", loc=L("kern", "kernel/bpf/verifier.c", 20682, "BPF_COMPLEXITY_LIMIT_INSNS"), n="insn_processed 超限检查"),
    dict(i="map 容量按内存比例动态算（0.0025）", c="源码支撑", loc=L("cilium", "Documentation/cmdref/cilium-agent.md", 64, "bpf-map-dynamic-size-ratio"), n="cmdref 默认 0.0025"),
    dict(i="netkit 省 tc 层（BPF 挂 peer）", c="源码支撑", loc=R("cilium", "attachSKBProgram"), n="netkit.go upsertNetkitProgram/attachNetkit"),
    dict(i="tcx 支持多程序优先级（bpf_mprog）", c="源码支撑", loc=R("kern", "tcx_prog_attach"), n="tcx.c 用 bpf_mprog 框架"),
    dict(i="Cilium 运行期包处理不经过用户态 agent", c="推断", loc=R("cilium", "newLoader"), n="由控制面/数据面分离架构推出；源码无显式阶段标记"),
    dict(i="getpeername 被 hook 让应用仍见 ClusterIP", c="源码支撑", loc=L("cilium", "bpf/bpf_sock.c", 656, "cgroup/getpeername4"), n="bpf_sock.c:656 SEC cgroup/getpeername4"),
    dict(i="NodePort 走每包 NAT（与 socket LB 互补）", c="源码支撑", loc=R("cilium", "nodeport_lb4"), n="bpf_host.c nodeport_lb4 做 DNAT/SNAT"),
    dict(i="BPF 程序只能调白名单 helper", c="源码支撑", loc=R("kern", "bpf_map_lookup_elem"), n="bpf_func_proto 注册 + verifier 检查"),
    dict(i="JIT 关闭时回退解释器 ___bpf_prog_run", c="源码支撑", loc=R("kern", "___bpf_prog_run"), n="core.c:1876 解释器用 computed-goto 跳转表（不是 switch）"),
    dict(i="libbpf verifier 日志 ENOSPC 翻倍重试", c="源码支撑", loc=R("libbpf", "bpf_prog_load"), n="bpf.c prog_load log_buf 重试逻辑"),
    dict(i="Cilium endpoint 变更原子替换 BPF（ReloadDatapath）", c="源码支撑", loc=R("cilium", "ReloadDatapath"), n="endpoint.go:83 ReloadDatapath"),
    dict(i="identity 是 label 哈希编号", c="推断", loc=L("cilium", "bpf/lib/eps.h", 92, "struct remote_endpoint_info"), n="结构含 identity 字段；哈希算法在 pkg/identity 未提取"),
    dict(i="L7 策略重定向到 Envoy（proxy_port）", c="源码支撑", loc=L("cilium", "bpf/lib/conntrack.h", 88, "struct ct_entry"), n="ct_entry 含 proxy_port 字段"),
    dict(i="CT GC 由 Go 侧定期清理", c="推断", loc=R("cilium", "ct_create4"), n="BPF 建 CT；GC 在 pkg/maps/ctmap（部分提取），循环细节未核对"),
    dict(i="XDP 加速 NodePort 需网卡支持（native）", c="源码支撑", loc=L("cilium", "Documentation/cmdref/cilium-agent.md", 49, "bpf-lb-acceleration"), n="cmdref：native/generic/disabled"),
    dict(i="内核 eBPF 编进内核非模块", c="推断", loc=L("kern", "kernel/bpf/Makefile", 1, "SPDX"), n="kernel/bpf/Makefile obj-y；CONFIG_BPF 布尔（未逐行核对 Kconfig）"),
    dict(i="Cilium 编译缓存避免重复 clang", c="源码支撑", loc=R("cilium", "compile"), n="loader/cache.go 存在；compile 调用缓存"),
]

# ============================================================
# 输出 data.js
# ============================================================
meta = dict(
    title="eBPF + Cilium 源码课",
    ciliumVersion=FACTS["meta"]["ciliumVersion"],
    ciliumHead=FACTS["meta"]["ciliumHead"],
    libbpfVersion=FACTS["meta"]["libbpfVersion"],
    libbpfHead=FACTS["meta"]["libbpfHead"],
    kernVersion=FACTS["meta"]["kernVersion"],
    kernHead=FACTS["meta"]["kernHead"],
    ciliumBpfLoc=93711, ciliumGoLoc=123276, kernLoc=130314, libbpfLoc=53802,
    stepCount=len(steps), symbolCount=len(refs.USED),
    paramCount=len(params), allFlagCount=len(FACTS["agentFlags"]),
    allMapCount=len(FACTS["ciliumMaps"]), secDefCount=len(FACTS["secDefs"]),
    structCount=len(structs), checkCount=len(checklist),
)

data = dict(
    meta=meta, steps=steps, modules=modules, structs=structs,
    criteria=criteria, params=params,
    allFlags=[{"n": f["n"], "desc": f["desc"], "default": f["default"], "loc": "cilium/" + f["loc"]} for f in FACTS["agentFlags"]],
    allMaps=[{"n": m["n"], "type": m["type"], "max": m["max"], "loc": "cilium/" + m["loc"]} for m in FACTS["ciliumMaps"]],
    secDefs=[{"sec": s["sec"], "prog_type": s["prog_type"], "attach": s["attach"], "loc": "libbpf/" + s["loc"]} for s in FACTS["secDefs"]],
    mapOps=[{"type": o["type"], "ops": o["ops"], "loc": "kern/" + o["loc"]} for o in FACTS["mapOps"]],
    enums={k: {"loc": "kern/" + v["loc"], "values": v["values"]} for k, v in FACTS["uapiEnums"].items()},
    kernFacts=kernFacts, glossary=glossary, checklist=checklist,
)

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    f.write("window.EBPF = ")
    json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    f.write(";\n")

print(f"OK: {len(steps)} steps, {len(modules)} modules, {len(structs)} structs, "
      f"{len(params)} curated params, {len(FACTS['agentFlags'])} flags, {len(FACTS['ciliumMaps'])} maps, "
      f"{len(checklist)} checklist items, {len(refs.USED)} verified refs")
