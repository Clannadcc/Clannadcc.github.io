/* ============================================================
   eBPF + Cilium 源码课 · 渲染与交互
   数据全部来自 assets/data.js（由 tools/build_data.py 生成，
   行号经 refs.py 构建期校验）
   ============================================================ */
(function () {
  const D = window.EBPF;
  if (!D) return;

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  /* ---------------- 引用徽标 ---------------- */
  function refBadge(loc) {
    if (!loc) return "";
    const i = loc.lastIndexOf(":");
    const line = i > 0 ? loc.slice(i + 1) : "";
    const p = i > 0 ? loc.slice(0, i) : loc;
    const seg = p.split("/");
    const short = seg.slice(-2).join("/");
    return `<a class="ref" href="javascript:void(0)" data-full="${esc(loc)}" title="${esc(loc)}（点击复制路径）">${esc(short)}${line ? ":" + esc(line) : ""}</a>`;
  }

  function refBadges(loc) {
    if (!loc) return "";
    return String(loc).split(" · ").map(refBadge).join(" ");
  }

  document.addEventListener("click", (e) => {
    const a = e.target.closest("a.ref");
    if (!a) return;
    const t = a.getAttribute("data-full");
    if (navigator.clipboard) navigator.clipboard.writeText(t);
    toast("已复制：" + t);
  });

  let toastTimer;
  function toast(msg) {
    let el = $("#toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "toast";
      el.style.cssText =
        "position:fixed;left:50%;bottom:26px;transform:translateX(-50%);background:var(--ink);color:var(--bg);" +
        "padding:8px 14px;border-radius:9px;font-size:12.5px;z-index:99;opacity:0;transition:.2s;pointer-events:none;max-width:90vw;overflow:hidden;text-overflow:ellipsis;white-space:nowrap";
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.style.opacity = "1";
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (el.style.opacity = "0"), 1600);
  }

  /* ---------------- 通用块渲染 ---------------- */
  const NOTE_LABEL = { src: "源码明确", comment: "注释原话", infer: "推断", warn: "注意" };

  function block(b) {
    switch (b.t) {
      case "p": return `<p>${b.x}</p>`;
      case "h": return `<h4 class="mini">${b.x}</h4>`;
      case "ul": return `<ul>${b.x.map((i) => `<li>${i}</li>`).join("")}</ul>`;
      case "note": return `<div class="note ${b.kind}"><span class="tag">${NOTE_LABEL[b.kind] || b.kind}</span>${b.x}</div>`;
      case "tbl": {
        const head = `<tr>${b.head.map((h) => `<th>${h}</th>`).join("")}</tr>`;
        const rows = b.rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("");
        return `<div class="tbl-wrap"><table class="tbl"><thead>${head}</thead><tbody>${rows}</tbody></table></div>`;
      }
      default: return "";
    }
  }

  /* ---------------- 侧栏与路由 ---------------- */
  const SECTIONS = [
    { id: "p0", idx: "00", nav: "全景与读法", group: "开始" },
    { id: "m1", idx: "01", nav: "三层全景：内核·libbpf·Cilium", group: "分层" },
    { id: "m2", idx: "02", nav: "主流程：一个包的 20 步", group: null },
    { id: "m3", idx: "03", nav: "状态层：map 即数据库", group: null },
    { id: "m4", idx: "04", nav: "协议栈：syscall·netlink·cgroup", group: "深入" },
    { id: "m5", idx: "05", nav: "执行引擎：verifier→JIT", group: null },
    { id: "m6", idx: "06", nav: "高性能路径：XDP·sockmap·tailcall", group: null },
    { id: "m7", idx: "07", nav: "资源控制：配额与上限", group: null },
    { id: "m8", idx: "08", nav: "运维与排障", group: null },
    { id: "m9", idx: "09", nav: "构建与测试", group: null },
    { id: "p10", idx: "10", nav: "数据结构浏览器", group: "工具" },
    { id: "p11", idx: "11", nav: "参数手册", group: null },
    { id: "p12", idx: "12", nav: "内核事实与全量表", group: null },
    { id: "p13", idx: "13", nav: "术语表", group: null },
    { id: "p14", idx: "14", nav: "自检清单", group: null },
  ];

  function buildNav() {
    $("#nav").innerHTML = SECTIONS.map((s) => {
      const g = s.group ? `<div class="nav-group">${s.group}</div>` : "";
      return `${g}<a href="#${s.id}" data-id="${s.id}"><span class="idx">${s.idx}</span>${s.nav}</a>`;
    }).join("");
  }

  function activate(id) {
    if (!SECTIONS.some((s) => s.id === id)) id = "p0";
    $$("section.page").forEach((p) => p.classList.toggle("active", p.id === id));
    $$("#nav a").forEach((a) => a.classList.toggle("active", a.dataset.id === id));
    const s = SECTIONS.find((x) => x.id === id);
    $("#crumb").innerHTML = `<b>${s.nav}</b>`;
    window.scrollTo(0, 0);
    requestAnimationFrame(() => window.scrollTo(0, 0));
    if (id === "m2") anim.reset();
    closeDrawer();
    const pager = $("#pager");
    if (pager && id === "p0") fillPager(pager, id);
  }

  function fillPager(el, id) {
    const i = SECTIONS.findIndex((x) => x.id === id);
    const prev = SECTIONS[i - 1], next = SECTIONS[i + 1];
    el.innerHTML =
      (prev ? `<a href="#${prev.id}">← ${prev.idx} ${prev.nav}</a>` : "<span></span>") +
      (next ? `<a href="#${next.id}">${next.idx} ${next.nav} →</a>` : "<span></span>");
  }

  /* ---------------- 主题 ---------------- */
  function initTheme() {
    const qp = new URLSearchParams(location.search).get("theme");
    if (qp === "dark" || qp === "light") document.documentElement.dataset.theme = qp;
    const saved = qp || localStorage.getItem("ebpf-theme");
    const dark = qp ? qp === "dark" : saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    updateThemeBtn();
    $("#themeBtn").onclick = () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("ebpf-theme", next);
      updateThemeBtn();
    };
  }
  function updateThemeBtn() {
    const d = document.documentElement.dataset.theme === "dark";
    $("#themeBtn").textContent = d ? "◑ 浅色" : "◐ 深色";
  }

  /* ---------------- 抽屉 ---------------- */
  function closeDrawer() {
    $("#sidebar").classList.remove("open");
    $("#scrim").classList.remove("on");
  }
  function initDrawer() {
    $("#menuBtn").onclick = () => {
      $("#sidebar").classList.toggle("open");
      $("#scrim").classList.toggle("on");
    };
    $("#scrim").onclick = closeDrawer;
  }

  /* ---------------- 首页 ---------------- */
  function renderHome() {
    const m = D.meta;
    const fmt = (n) => n.toLocaleString("en-US");
    $("#p0").innerHTML = `
    <div class="hero">
      <div class="kicker" style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">
        eBPF 内核机制 → libbpf 加载器 → Cilium datapath · 源码导读
      </div>
      <h2>一个包怎么绕过 iptables？<br>从网卡到 Pod 的 20 步内核旁路之旅</h2>
      <p>这份报告面向「会 C 和 Linux 命令行，但没接触过 eBPF 与 Cilium」的读者。不要求你改代码，只要求读完能在大脑里放一张图：一个发往 ClusterIP 的包，怎么在 connect() 时就被改写目的地、怎么在 tc ingress 被 BPF 程序接管、CT/NAT/策略状态存在哪、卡在哪一环该看哪里。三层各占约 1/3：内核 eBPF（verifier/JIT/map）、libbpf（ELF/CO-RE/加载）、Cilium（bpf_lxc/bpf_host/bpf_sock 与 Go 编排）。</p>
      <div class="meta-row">
        <span class="pill">Cilium <b>${esc(m.ciliumVersion)}</b> · ${esc(m.ciliumHead)}</span>
        <span class="pill">libbpf <b>${esc(m.libbpfVersion)}</b> · ${esc(m.libbpfHead)}</span>
        <span class="pill">kernel <b>${esc(m.kernVersion)}</b> · ${esc(m.kernHead)}</span>
        <span class="pill">Cilium BPF <b>${fmt(m.ciliumBpfLoc)}</b> 行 · Go <b>${fmt(m.ciliumGoLoc)}</b> 行</span>
        <span class="pill">内核 eBPF <b>${fmt(m.kernLoc)}</b> 行 · libbpf <b>${fmt(m.libbpfLoc)}</b> 行</span>
      </div>
    </div>

    <h3 class="sec">全景图 <span class="sub">点击任意方块，跳到讲它的那一节</span></h3>
    <div class="arch-wrap">${archSVG()}</div>
    <p class="arch-tip">橙色箭头 = 一个包的数据路径（02 节动画走的路线）；虚线 = 加载/控制路径。上层是 Cilium 用户态编排，中层是内核 eBPF 机制，底层是钩子点与网络设备。</p>
    <p class="scroll-hint">← 图可左右滑动 →</p>

    <div class="cards">
      <div class="card"><div class="n">3</div><div class="l">贯通层数</div><div class="d">内核 eBPF / libbpf / Cilium，三个仓库逐行核对。</div></div>
      <div class="card"><div class="n">${m.stepCount}</div><div class="l">主流程步数</div><div class="d">从 connect() 到包进 Pod，可单步回放。</div></div>
      <div class="card"><div class="n">${m.symbolCount}</div><div class="l">已校验引用</div><div class="d">每个引用指向真实文件行，构建时逐条校验。</div></div>
      <div class="card"><div class="n">${m.paramCount}</div><div class="l">策展参数</div><div class="d">按影响大/常调/易误解筛出，另有 ${m.allFlagCount} 个 agent flag 全量表。</div></div>
    </div>

    <h3 class="sec">三层各管什么 <span class="sub">一句话分工</span></h3>
    <div class="prose">
      <ul>
        <li><b>内核 eBPF 层</b>：一台「带安检的虚拟机」。verifier 是安检（逐指令检查所有分支，拒绝越界/死循环/未初始化），JIT 把字节码翻译成 x86 原生指令，map 是内核里的共享哈希表（用户态和 BPF 程序都能读写），helper 是白名单内的内核功能调用。<b>BPF 程序不能随便调内核函数，只能调 helper。</b></li>
        <li><b>libbpf 层</b>：C 生态的「标准装载器」。把 clang 编出的 ELF 拆开（找 SEC 段、BTF 类型、重定位记录），创建 map、做 CO-RE 字段重定位、调 bpf() 系统调用加载、attach 到钩子。<b>注意：Cilium 不用 libbpf，用的是 Go 的 cilium/ebpf——两条生态，机制同源。</b></li>
        <li><b>Cilium 层</b>：把 eBPF 用成「K8s 的网络数据面」。Go agent 把 Service/Policy/identity 写进 map，clang 把 bpf_lxc.c/bpf_host.c/bpf_sock.c 编成程序挂到 tc/XDP/cgroup 钩子；包在内核里被 BPF 程序直接转发/改写/丢弃，<b>绕过 iptables 和 kube-proxy</b>。</li>
      </ul>
    </div>

    <h3 class="sec">三种可信度，全文都标了</h3>
    <div class="legend">
      <span><span class="badge b-src">源码明确</span> 代码里能直接读到的行为</span>
      <span><span class="badge b-cmt">注释原话</span> 作者写在注释里的意图</span>
      <span><span class="badge b-inf">推断</span> 由代码结构推出，但源码没有明说</span>
      <span><span class="badge b-unk">未确认</span> 没在源码里找到，不编</span>
    </div>
    <div class="prose">
      <p>每条结论后面跟着一个橙色小徽标，形如 <code>bpf_sock.c:467</code>。点一下复制完整路径。行号不是手抄的：<code>tools/scan.py</code> 扫描三个仓库生成 <code>facts.json</code>，<code>tools/build_data.py</code> 装配时逐个校验，行号对不上直接构建失败。</p>
      <p><b>关于「宏和条件编译」</b>：这套栈的宏是重头戏——<code>SEC("xdp")</code> 展开成 <code>__attribute__((section("xdp"), used))</code>、<code>BPF_CALL_2(name,...)</code> 展开成 helper 包装函数、Cilium 的 <code>__section_maps_btf</code> 把 map 定义放进 .maps 段、<code>CONFIG()</code> 宏从只读 map 读运行时配置——正文逐个说明实际展开。</p>
    </div>

    <h3 class="sec">建议的读法</h3>
    <div class="prose">
      <ul>
        <li><b>第一遍（40 分钟）</b>：看完这页的图，走一遍 02 节 20 步动画。不要停、不要点引用，先建立「谁先后」的时间感：加载期铺路，运行期跑车。</li>
        <li><b>第二遍（按需）</b>：Service 不通 → 02+03+08；想懂 verifier 为什么拒绝你的程序 → 05；关心性能 → 06+07；想懂 map 怎么存状态 → 03。</li>
        <li><b>第三遍（动手时）</b>：打开 11 节参数手册，按「易误解」筛一遍。这套栈的坑一半在参数语义：kube-proxy-replacement 的 true/false 语义、CT map 的 LRU 淘汰、identity 不是 IP。</li>
      </ul>
    </div>
    <div class="pager" id="pager"></div>
    <div class="footer">数据来源：本地仓库 <code>~/git/cilium-tar</code>（v1.20.5，${esc(m.ciliumHead)}）、<code>~/git/libbpf</code>（${esc(m.libbpfHead)}）、<code>~/git/linux-bpf-tar</code>（master ${esc(m.kernHead)}，稀疏提取 kernel/bpf 等目录）。生成脚本见 <code>course/ebpf-cilium/tools/</code>。</div>
    `;
  }

  /* ---------------- 架构图（三层全景） ---------------- */
  function archSVG() {
    const n = (x, y, w, h, label, sub, mod) => `
      <g class="node" data-m="${mod}" data-name="${esc(label)}">
        <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="9"/>
        <text x="${x + w / 2}" y="${y + (sub ? h / 2 - 2 : h / 2 + 5)}" text-anchor="middle">${label}</text>
        ${sub ? `<text class="sub" x="${x + w / 2}" y="${y + h / 2 + 14}" text-anchor="middle">${sub}</text>` : ""}
      </g>`;
    return `
    <svg class="arch" viewBox="0 0 920 640" role="img" aria-label="eBPF + Cilium 三层架构图">
      <defs>
        <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--line-2)"/>
        </marker>
        <marker id="ahg" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--accent)"/>
        </marker>
      </defs>

      <rect class="zone" x="20" y="26" width="880" height="212" rx="14"/>
      <text class="zone-label" x="36" y="46">用户态 · Cilium agent（Go，每节点一份）+ libbpf（C 生态对照）</text>
      <rect class="zone" x="20" y="266" width="880" height="160" rx="14"/>
      <text class="zone-label" x="36" y="286">内核态 · eBPF 机制（verifier / JIT / map / helper）</text>
      <rect class="zone" x="20" y="454" width="880" height="164" rx="14"/>
      <text class="zone-label" x="36" y="474">钩子点与网络设备 · 包从这里进出</text>

      ${n(40, 60, 150, 60, "K8s apiserver", "Service/Endpoint/Policy", "m2")}
      ${n(220, 60, 170, 60, "cilium-agent", "watch → 写 map", "m2")}
      ${n(420, 60, 170, 60, "loader（cilium/ebpf）", "clang 编译 → 加载", "m9")}
      ${n(620, 60, 130, 60, "libbpf（C）", "ELF/CO-RE/attach", "m4")}
      ${n(780, 60, 104, 60, "cilium CLI", "status/monitor", "m8")}

      ${n(40, 152, 190, 66, "LB reconciler", "service/backend map", "m3")}
      ${n(260, 152, 170, 66, "policy/identity", "ipcache/policy map", "m3")}
      ${n(460, 152, 150, 66, "CT GC", "连接表老化", "m3")}
      ${n(640, 152, 110, 66, "endpoint", "regenerate BPF", "m9")}
      ${n(780, 152, 104, 66, "monitor", "perf/ringbuf 事件", "m8")}

      ${n(40, 300, 180, 60, "verifier", "逐指令安检 · 1M 上限", "m5")}
      ${n(250, 300, 160, 60, "JIT（x86）", "字节码→原生指令", "m5")}
      ${n(440, 300, 160, 60, "map 子系统", "hash/lru/array/ringbuf", "m3")}
      ${n(630, 300, 130, 60, "helper", "redirect/fib/ct…", "m6")}
      ${n(790, 300, 94, 60, "tail call", "PROG_ARRAY · 33 次", "m6")}
      ${n(40, 376, 844, 34, "bpf() syscall · BTF（/sys/kernel/btf/vmlinux）· bpffs（/sys/fs/bpf）· netlink attach", "", "m4")}

      ${n(40, 490, 170, 62, "cgroup/connect4", "socket LB 改目的地", "m2")}
      ${n(240, 490, 170, 62, "tc ingress/egress", "bpf_lxc / bpf_host", "m2")}
      ${n(440, 490, 140, 62, "XDP（驱动层）", "最早丢弃/转发", "m6")}
      ${n(610, 490, 130, 62, "veth / netkit", "容器 ↔ 主机", "m1")}
      ${n(770, 490, 114, 62, "物理网卡", "eth0 / bond", "m1")}
      ${n(40, 566, 844, 34, "Pod 网络命名空间 · 容器应用（connect/send/recv）", "", "m2")}

      <path class="arrow hot" d="M190 90 H214" marker-end="url(#ahg)"/>
      <text class="alabel" x="188" y="82">watch</text>
      <path class="arrow hot" d="M390 90 H414" marker-end="url(#ahg)"/>
      <path class="arrow" d="M590 90 H614" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="588" y="82">C 生态对照</text>
      <path class="arrow hot" d="M305 120 V 146" marker-end="url(#ahg)"/>
      <text class="alabel" x="311" y="138">写 map</text>
      <path class="arrow hot" d="M505 120 C 505 200, 520 260, 520 294" marker-end="url(#ahg)"/>
      <text class="alabel" x="510" y="240">BPF_MAP_CREATE/UPDATE</text>
      <path class="arrow hot" d="M470 120 C 400 180, 130 250, 130 294" marker-end="url(#ahg)"/>
      <text class="alabel" x="150" y="240">BPF_PROG_LOAD → verifier</text>
      <path class="arrow" d="M220 330 H244" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="216" y="322">通过后 JIT</text>
      <path class="arrow hot" d="M125 490 V 428" marker-end="url(#ahg)" stroke-dasharray="4 3"/>
      <text class="alabel" x="131" y="440">attach</text>
      <path class="arrow hot" d="M125 552 V 580" marker-end="url(#ahg)"/>
      <text class="alabel" x="131" y="572">connect() 改写</text>
      <path class="arrow hot" d="M325 552 V 580" marker-end="url(#ahg)"/>
      <text class="alabel" x="331" y="572">包进 Pod</text>
      <path class="arrow hot" d="M675 490 V 428" marker-end="url(#ahg)" stroke-dasharray="4 3"/>
      <text class="alabel" x="681" y="440">tcx/netkit</text>
      <path class="arrow hot" d="M827 490 C 827 440, 700 430, 695 428" marker-end="url(#ahg)"/>
      <text class="alabel" x="760" y="440">收包</text>
      <path class="arrow" d="M832 218 V 294" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="838" y="240">读事件</text>
    </svg>`;
  }

  function initArch() {
    document.addEventListener("click", (e) => {
      const g = e.target.closest(".arch .node");
      if (!g) return;
      $$(".arch .node").forEach((x) => x.classList.remove("sel"));
      g.classList.add("sel");
      const m = g.dataset.m;
      if (m) location.hash = "#" + m;
    });
    $$(".arch .node").forEach((g) => {
      g.addEventListener("mouseenter", () => {
        const s = SECTIONS.find((x) => x.id === g.dataset.m);
        if (s) $("#crumb").innerHTML = `<b>${g.dataset.name}</b> · 见 ${s.idx} ${s.nav}`;
      });
    });
  }

  /* ---------------- 模块页 ---------------- */
  function renderModules() {
    D.modules.forEach((m) => {
      const host = document.getElementById(m.id);
      if (!host) return;
      host.innerHTML = `
      <div class="hero">
        <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">
          ${m.id.toUpperCase()} · ${m.tag}
        </div>
        <h2>${m.title}</h2>
        <p>${m.lead}</p>
      </div>

      <div class="analogy"><div class="k">生活化类比</div><p>${m.analogy}</p></div>
      <div class="lead-box"><div class="k">技术定义</div><p>${m.def}</p></div>

      <h3 class="sec">作用是什么 <span class="sub">why it exists</span></h3>
      <div class="prose">${m.purpose.map(block).join("")}</div>

      ${m.id === "m2" ? flowAnimHTML() + seqSVG() : ""}
      ${m.id === "m5" ? seqSVGCore() : ""}
      ${m.id === "m4" ? seqSVGDrv() : ""}

      <h3 class="sec">关键文件与函数 <span class="sub">where to read</span></h3>
      <ul class="files">
        ${m.files.map((f) => `<li>${refBadge(f.loc)}<span class="w">${f.what}</span></li>`).join("")}
      </ul>

      <h3 class="sec">关键参数与默认值 <span class="sub">what to tune</span></h3>
      <div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>参数</th><th>默认值</th><th>为什么重要</th><th>来源</th></tr></thead>
        <tbody>${m.params.map((p) =>
          `<tr><td><code>${esc(p.name)}</code></td><td><code style="color:var(--ok)">${esc(p.default)}</code></td><td>${p.note}</td><td>${refBadge(p.loc)}</td></tr>`
        ).join("")}</tbody>
      </table></div>

      <h3 class="sec">调用链 / 数据流 <span class="sub">in → process → out</span></h3>
      <div class="prose"><ul>${m.flow.map((f, i) => `<li><b>${i + 1}.</b> ${f}</li>`).join("")}</ul></div>

      <h3 class="sec">为什么这样设计 <span class="sub">motivation</span></h3>
      <div class="prose">${m.why.map(block).join("")}</div>

      <h3 class="sec">常见误区 <span class="sub">common traps</span></h3>
      <div class="pit">
        ${m.pitfalls.map((p) => `<div class="row">
          <div class="wrong"><span class="lab">误区</span>${p.wrong}</div>
          <div class="right"><span class="lab">实际</span>${p.right}${p.loc ? "<br>" + refBadge(p.loc) : ""}</div>
        </div>`).join("")}
      </div>
      <div class="pager" id="pager-${m.id}"></div>
      `;
    });
    D.modules.forEach((m) => fillPager($("#pager-" + m.id), m.id));
  }

  /* ---------------- 主流程时序图 ---------------- */
  function seqSVG() {
    return `
    <h3 class="sec">时序图 <span class="sub">加载期 + 运行期的接力（简化）</span></h3>
    <div class="seq"><svg viewBox="0 0 860 340">
      ${["cilium-agent", "loader/clang", "verifier", "JIT", "tc/cgroup 钩子", "BPF 程序", "map"].map((a, i) => {
        const x = 60 + i * 125;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="320" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M60 50 H185" marker-end="url(#ahg)"/><text x="70" y="44">1-3 watch → 编译 bpf_lxc.c</text>
      <path class="hot" d="M185 80 H310" marker-end="url(#ahg)"/><text x="196" y="74">4 BPF_PROG_LOAD</text>
      <path class="hot" d="M310 110 H435" marker-end="url(#ahg)"/><text x="316" y="104">5-6 安检通过 → JIT</text>
      <path class="hot" d="M185 140 H560" marker-end="url(#ahg)"/><text x="230" y="134">7 attach 到 tc/tcx</text>
      <path class="hot" d="M60 170 H810" marker-end="url(#ahg)"/><text x="300" y="164">8-10 Service/identity/policy 写 map</text>
      <path class="hot" d="M560 205 H685" marker-end="url(#ahg)"/><text x="565" y="199">11-13 包到 → 查 CT/policy</text>
      <path class="hot" d="M685 240 H810" marker-end="url(#ahg)"/><text x="690" y="234">14-16 查 ipcache/LB</text>
      <path class="hot" d="M685 270 H560" marker-end="url(#ahg)"/><text x="565" y="264">17-18 改写/建 CT</text>
      <path class="hot" d="M560 300 H685" marker-end="url(#ahg)"/><text x="565" y="294">19-20 redirect → 进 Pod</text>
    </svg></div>`;
  }

  function seqSVGCore() {
    return `
    <h3 class="sec">verifier → JIT → 运行 <span class="sub">一条指令的三段旅程</span></h3>
    <div class="seq"><svg viewBox="0 0 860 250">
      ${["BPF 字节码", "verifier", "JIT(x86)", "CPU 执行", "map/helper"].map((a, i) => {
        const x = 80 + i * 175;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="230" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M80 55 H255" marker-end="url(#ahg)"/><text x="86" y="49">r1 = ctx; r2 = map_fd; call lookup</text>
      <path class="hot" d="M255 85 H255" marker-end="url(#ahg)"/><text x="260" y="79">逐指令推寄存器类型/边界（所有分支）</text>
      <path class="hot" d="M255 115 H430" marker-end="url(#ahg)"/><text x="260" y="109">通过 → do_jit 逐条翻译</text>
      <path class="hot" d="M430 145 H605" marker-end="url(#ahg)"/><text x="436" y="139">mov rdi,rsi / call __htab_lookup</text>
      <path class="hot" d="M605 175 H780" marker-end="url(#ahg)"/><text x="611" y="169">helper 进内核查哈希表</text>
      <path d="M780 205 H605" marker-end="url(#ah)"/><text x="611" y="199">返回 value 指针（verifier 已保证安全）</text>
    </svg></div>`;
  }

  function seqSVGDrv() {
    return `
    <h3 class="sec">socket LB：connect 时改写 <span class="sub">不是每包 NAT</span></h3>
    <div class="seq"><svg viewBox="0 0 860 230">
      ${["应用 connect()", "cgroup/connect4", "lb4_services map", "lb4_backends map", "内核协议栈"].map((a, i) => {
        const x = 80 + i * 175;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="210" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M80 55 H255" marker-end="url(#ahg)"/><text x="86" y="49">connect(ClusterIP:port)</text>
      <path class="hot" d="M255 85 H430" marker-end="url(#ahg)"/><text x="260" y="79">lb4_lookup_service(key)</text>
      <path class="hot" d="M255 115 H605" marker-end="url(#ahg)"/><text x="260" y="109">选 backend（random/maglev）</text>
      <path class="hot" d="M255 145 H80" marker-end="url(#ahg)"/><text x="100" y="139">改写 ctx->user_ip4 = PodIP</text>
      <path d="M80 175 H780" marker-end="url(#ah)"/><text x="300" y="169">内核用 PodIP 建连接（应用仍以为连的是 ClusterIP）</text>
    </svg></div>`;
  }

  /* ---------------- 15 步动画 ---------------- */
  function flowAnimHTML() {
    return `
    <h3 class="sec">分步动画 <span class="sub">${D.meta.stepCount} steps · 可单步 / 自动 / 切快慢路径</span></h3>
    <div class="anim" id="anim">
      <div class="anim-head">
        <div class="t">第 <b id="aCur">1</b> / ${D.meta.stepCount} 步 · <span id="aPhase">准入</span></div>
        <div class="seg" id="aPath">
          <button data-path="normal" class="on">完整路径</button>
          <button data-path="fast">快速路径</button>
        </div>
        <div class="seg" id="aSpeed">
          <button data-speed="slow" class="on">慢</button>
          <button data-speed="fast">快</button>
        </div>
      </div>
      <div class="track">
        <div class="rail"></div>
        <div class="rail-fill" id="aFill" style="width:0%"></div>
        <div class="dots" id="aDots"></div>
      </div>
      <div class="phase-row" id="aPhases"></div>
      <div class="step-card" id="aCard"></div>
      <div class="anim-foot">
        <button class="btn" id="aPrev">← 上一步</button>
        <button class="btn primary" id="aPlay">▶ 自动播放</button>
        <button class="btn" id="aNext">下一步 →</button>
        <span class="sp"></span>
        <button class="btn" id="aReset">重置</button>
      </div>
      <p style="font-size:12px;color:var(--ink-3);margin:8px 0 0">「快速路径」= 跳过/合并纯编排步骤，只看有状态变更的关键步；灰色圆点是被跳过的步骤。前 13 步（引导/拓扑/建链）只在初始化走一次，后 7 步每次集合通信都走。</p>
    </div>`;
  }

  const anim = {
    i: 0, timer: null, playing: false, path: "normal", speed: "slow",
    get steps() { return D.steps; },
    get list() { return this.path === "fast" ? this.steps.filter((s) => s.fast) : this.steps; },
    reset() { this.stop(); this.i = 0; this.render(); },
    stop() { this.playing = false; clearInterval(this.timer); this.timer = null; const b = $("#aPlay"); if (b) b.textContent = "▶ 自动播放"; },
    render() {
      const dots = $("#aDots");
      if (!dots) return;
      const all = this.steps;
      dots.innerHTML = all.map((s) => {
        const dim = this.path === "fast" && !s.fast;
        return `<div class="dot ${s.fast ? "fast" : ""} ${dim ? "skip" : ""}" data-i="${s.n - 1}" title="${esc(s.title)}">${s.n}</div>`;
      }).join("");
      const phases = [...new Set(all.map((s) => s.phase))];
      const cur = this.list[Math.min(this.i, this.list.length - 1)];
      $("#aPhases").innerHTML = phases.map((p) => `<span class="phase ${cur && cur.phase === p ? "on" : ""}">${p}</span>`).join("");
      const s = cur;
      const skipNote = this.path === "fast" && !s.fast
        ? `<div class="note warn" style="margin:10px 0 0"><span class="tag">注意</span>当前是「快速路径」模式，这一步被跳过或合并。</div>` : "";
      $("#aCard").innerHTML = `
        <div class="h">
          <span class="no">${s.n}</span>
          <span class="actor">${esc(s.actor)}</span>
          ${s.fast ? `<span class="fast-tag">关键步</span>` : ""}
          <h5>${s.title}</h5>
        </div>
        <div class="io">${esc(s.io)}</div>
        <div class="why">${s.why}</div>
        ${s.fastNote ? `<div class="note infer" style="margin:10px 0 0"><span class="tag">要点</span>${s.fastNote}</div>` : ""}
        ${skipNote}
        <div class="fl">源码：${refBadges(s.loc)}</div>`;
      $$("#aDots .dot").forEach((d) => {
        const idx = +d.dataset.i;
        const curIdx = s.n - 1;
        d.classList.toggle("cur", idx === curIdx);
        d.classList.toggle("done", idx < curIdx);
      });
      $("#aCur").textContent = s.n;
      $("#aPhase").textContent = s.phase;
      $("#aFill").style.width = ((s.n - 1) / (all.length - 1)) * 100 + "%";
      $("#aPrev").disabled = this.i === 0;
      $("#aNext").disabled = this.i >= this.list.length - 1;
    },
    next() { if (this.i < this.list.length - 1) { this.i++; this.render(); } else this.stop(); },
    prev() { if (this.i > 0) { this.i--; this.render(); } },
    play() {
      if (this.playing) { this.stop(); return; }
      this.playing = true;
      $("#aPlay").textContent = "⏸ 暂停";
      const tick = () => { this.next(); if (this.i >= this.list.length - 1) this.stop(); };
      this.timer = setInterval(tick, this.speed === "fast" ? 900 : 2200);
    },
  };

  function initAnim() {
    const sp = parseInt(new URLSearchParams(location.search).get("step") || "0", 10);
    if (sp > 0 && sp <= D.steps.length) anim.i = sp - 1;
    document.addEventListener("click", (e) => {
      const t = e.target;
      if (t.id === "aNext") anim.next();
      else if (t.id === "aPrev") anim.prev();
      else if (t.id === "aPlay") anim.play();
      else if (t.id === "aReset") { anim.stop(); anim.i = 0; anim.render(); }
      else if (t.closest("#aPath button")) {
        $$("#aPath button").forEach((b) => b.classList.toggle("on", b === t));
        anim.path = t.dataset.path;
        anim.stop(); anim.i = 0; anim.render();
      } else if (t.closest("#aSpeed button")) {
        $$("#aSpeed button").forEach((b) => b.classList.toggle("on", b === t));
        anim.speed = t.dataset.speed;
        if (anim.playing) { anim.stop(); anim.play(); }
      } else if (t.classList.contains("dot")) {
        const n = +t.dataset.i;
        const pos = anim.list.findIndex((x) => x.n - 1 === n);
        if (pos >= 0) { anim.i = pos; anim.render(); }
      }
    });
  }

  /* ---------------- 数据结构浏览器 ---------------- */
  const st = { sel: 0, q: "" };
  function renderStructs() {
    const host = $("#p10");
    host.innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">DATA STRUCTURES</div>
      <h2>${D.structs.length} 个结构体，装下三层的状态</h2>
      <p>内核侧 8 个（寄存器状态/map/prog/ops/htab/ringbuf/insn），libbpf 侧 3 个（object/map/program），Cilium 侧 10 个（CT 元组/条目、LB key/service/backend、policy、ipcache、endpoint）。只列与「数据怎么走」「状态存在哪」直接相关的字段（大结构体做了策展筛选）。字段名与行号由脚本从源码解析，不是手抄。</p>
    </div>
    <div class="split">
      <div class="tlist" id="sList"></div>
      <div>
        <div class="toolbar"><input type="search" id="sQ" placeholder="在字段名与类型里搜索，例如 head / tail / buff / va_block"></div>
        <div id="sBody"></div>
      </div>
    </div>`;
    const list = $("#sList");
    list.innerHTML = D.structs.map((s, i) =>
      `<button data-i="${i}" class="${i === 0 ? "on" : ""}">${s.type}<small>${s.fields.length} fields</small></button>`).join("");
    list.onclick = (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      st.sel = +b.dataset.i;
      $$("#sList button").forEach((x) => x.classList.toggle("on", x === b));
      drawStruct();
    };
    $("#sQ").oninput = (e) => { st.q = e.target.value.trim().toLowerCase(); drawStruct(); };
    drawStruct();
  }

  function drawStruct() {
    const s = D.structs[st.sel];
    const q = st.q;
    const rows = s.fields.filter((f) => !q || f.name.toLowerCase().includes(q) || f.type.toLowerCase().includes(q));
    $("#sBody").innerHTML = `
      <div class="pcard">
        <div class="top"><span class="nm">struct ${esc(s.type)}</span><span class="cp">${refBadge(s.loc)}</span></div>
        <div class="x">${s.note}</div>
      </div>
      <div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>字段</th><th>类型</th><th>注释 / 说明</th><th>行号</th></tr></thead>
        <tbody>${rows.map((f) =>
          `<tr><td><code>${esc(f.name)}</code></td><td style="font-family:var(--mono);font-size:11.8px">${esc(f.type)}</td><td style="font-size:12.2px;color:var(--ink-2)">${esc(f.comment || "")}</td><td>${refBadge(s.loc.split(":")[0] + ":" + f.line)}</td></tr>`
        ).join("") || `<tr><td colspan="4"><div class="empty">没有匹配的字段</div></td></tr>`}</tbody>
      </table></div>
      <p style="font-size:12.4px;color:var(--ink-3)">共 ${s.fields.length} 个字段（策展筛选后），按源码顺序。注释列为源码原话。点行号复制路径。</p>`;
  }

  /* ---------------- 参数手册 ---------------- */
  const ps = { q: "", c: "all", trap: false, sort: "impact" };
  function renderParams() {
    const comps = ["all", ...new Set(D.params.map((p) => p.c))];
    $("#p11").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">PARAMETERS</div>
      <h2>${D.params.length} 个值得看的参数，和 ${D.allFlags.length + D.allMaps.length + D.secDefs.length} 个能查的</h2>
      <p>上方是策展表：按「影响大 / 常调 / 易误解」筛出来，横跨 Cilium agent flag、内核上限与 libbpf 行为。全量表（${D.allFlags.length} 个 agent flag + ${D.allMaps.length} 个 map + ${D.secDefs.length} 个 SEC + 内核枚举）在 12 节，全部由脚本抓取。</p>
    </div>

    <h3 class="sec">筛选标准 <span class="sub">为什么是这些，不是全部</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>标准</th><th>含义</th></tr></thead>
      <tbody>${D.criteria.map((c) => `<tr><td>${c.k}</td><td>${c.x}</td></tr>`).join("")}</tbody>
    </table></div>
    <div class="prose"><p>被排除的典型：纯调试/开发用（如各种 DUMP 路径类只留最有用的两个）、只影响日志格式的、以及特定新硬件才生效且默认已最优的。共同点：普通集群改了不出事，但也解决不了问题。</p></div>

    <div class="toolbar">
      <input type="search" id="pQ" placeholder="搜索参数名或说明，例如 IB_HCA / GDR / BUFFSIZE">
      <select id="pC"><option value="all">全部分类</option>${comps.slice(1).map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}</select>
      <select id="pS">
        <option value="impact">按影响大排序</option>
        <option value="freq">按常调排序</option>
        <option value="name">按名称排序</option>
      </select>
      <span class="cnt" id="pCnt"></span>
    </div>
    <div class="chips">
      <span class="chip" id="pTrap">只看易误解（${D.params.filter((p) => p.T).length}）</span>
    </div>
    <div id="pBody"></div>`;

    $("#pQ").oninput = (e) => { ps.q = e.target.value.trim().toLowerCase(); drawParams(); };
    $("#pC").onchange = (e) => { ps.c = e.target.value; drawParams(); };
    $("#pS").onchange = (e) => { ps.sort = e.target.value; drawParams(); };
    $("#pTrap").onclick = () => {
      ps.trap = !ps.trap;
      $("#pTrap").classList.toggle("on", ps.trap);
      drawParams();
    };
    drawParams();
  }

  function drawParams() {
    let list = D.params.filter((p) => {
      if (ps.c !== "all" && p.c !== ps.c) return false;
      if (ps.trap && !p.T) return false;
      if (ps.q && !(p.n + p.x + p.c + p.d).toLowerCase().includes(ps.q)) return false;
      return true;
    });
    list = list.slice().sort((a, b) => ps.sort === "name" ? a.n.localeCompare(b.n) : b[ps.sort === "impact" ? "I" : "F"] - a[ps.sort === "impact" ? "I" : "F"]);
    $("#pCnt").textContent = `${list.length} / ${D.params.length}`;
    $("#pBody").innerHTML = list.map((p) => `<div class="pcard">
        <div class="top">
          <span class="nm">${esc(p.n)}</span>
          <span class="dv">${esc(p.d)}</span>
          <span class="cp">${esc(p.c)}</span>
        </div>
        <div class="x">${p.x}</div>
        <div class="scores">
          <span class="sc ${p.I === 3 ? "hi" : ""}">影响 ${p.I}/3</span>
          <span class="sc">常调 ${p.F}/3</span>
          ${p.T ? `<span class="sc trap">易误解</span>` : ""}
          <span class="sp" style="flex:1"></span>
          ${refBadge(p.loc)}
        </div>
      </div>`).join("") || `<div class="empty">没有符合条件的参数</div>`;
  }

  /* ---------------- 内核事实与全量表 ---------------- */
  function renderAnnos() {
    $("#p12").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">KERNEL FACTS &amp; FULL TABLES</div>
      <h2>内核事实表 + ${D.allFlags.length} 个 agent flag + ${D.allMaps.length} 个 map + ${D.secDefs.length} 个 SEC</h2>
      <p>全部由脚本从三个仓库抓取：Cilium agent flag（cmdref）、BTF map 定义、libbpf sec_defs、内核 uapi 枚举与 map_ops 注册表。行号构建期校验。</p>
    </div>

    <h3 class="sec">内核事实表 <span class="sub">关键上限与机制，都有源码出处</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>事实</th><th>数值/说明</th><th>来源</th><th>可信度</th></tr></thead>
      <tbody>${D.kernFacts.map((h) => `<tr>
        <td><b>${esc(h.k)}</b></td><td>${esc(h.v)}</td>
        <td>${refBadge(h.loc)}</td>
        <td><span class="badge ${h.c === "源码明确" ? "b-src" : h.c === "注释原话" ? "b-cmt" : "b-inf"}">${esc(h.c)}</span></td></tr>`).join("")}</tbody>
    </table></div>

    <h3 class="sec">Cilium agent 全量 flag <span class="sub">${D.allFlags.length} 个 · 脚本抓取 cmdref</span></h3>
    <div class="toolbar">
      <input type="search" id="fQ" placeholder="搜索 flag，例如 bpf-lb / kube-proxy / routing / ct">
      <span class="cnt" id="fCnt"></span>
    </div>
    <div id="fBody"></div>

    <h3 class="sec">Cilium BTF map 全量 <span class="sub">${D.allMaps.length} 个 · 脚本抓取 __section_maps_btf</span></h3>
    <div class="toolbar">
      <input type="search" id="vQ" placeholder="搜索 map 名，例如 ct4 / lb4 / ipcache / policy">
      <span class="cnt" id="vCnt"></span>
    </div>
    <div id="vBody"></div>

    <h3 class="sec">libbpf SEC 定义全量 <span class="sub">${D.secDefs.length} 个 · SEC() 名 → prog_type</span></h3>
    <div class="toolbar">
      <input type="search" id="uQ" placeholder="搜索 SEC 名，例如 xdp / tc / cgroup / sockops">
      <span class="cnt" id="uCnt"></span>
    </div>
    <div id="uBody"></div>

    <h3 class="sec">内核 map 类型注册表 <span class="sub">${D.mapOps.length} 个 · bpf_types.h X-macro</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>map 类型</th><th>ops 实现</th><th>注册位置</th></tr></thead>
      <tbody>${D.mapOps.map((o) => `<tr><td><code>${esc(o.type)}</code></td><td><code>${esc(o.ops)}</code></td><td>${refBadge(o.loc)}</td></tr>`).join("")}</tbody>
    </table></div>

    <h3 class="sec">uapi 枚举 <span class="sub">bpf_cmd / bpf_map_type / bpf_prog_type / bpf_attach_type</span></h3>
    <div class="toolbar">
      <select id="eSel">${Object.keys(D.enums).map((k) => `<option value="${k}">${k}（${D.enums[k].values.length}）</option>`).join("")}</select>
      <input type="search" id="eQ" placeholder="搜索枚举值">
      <span class="cnt" id="eCnt"></span>
    </div>
    <div id="eBody"></div>`;
    $("#fQ").oninput = (e) => drawFlags(e.target.value.trim().toLowerCase());
    $("#vQ").oninput = (e) => drawValues(e.target.value.trim().toLowerCase());
    $("#uQ").oninput = (e) => drawUvm(e.target.value.trim().toLowerCase());
    $("#eSel").onchange = () => drawEnums();
    $("#eQ").oninput = () => drawEnums();
    drawFlags(""); drawValues(""); drawUvm(""); drawEnums();
  }

  function drawFlags(q) {
    const list = D.allFlags.filter((f) => !q || (f.n + f.desc).toLowerCase().includes(q));
    $("#fCnt").textContent = `${list.length} / ${D.allFlags.length}`;
    const rows = list.slice(0, 250).map((f) => `<tr>
      <td><code>${esc(f.n)}</code></td>
      <td style="font-size:12px;color:var(--ink-2)">${esc(f.desc)}</td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ok)">${esc(f.default || "—")}</td>
      <td>${refBadge(f.loc)}</td></tr>`).join("");
    $("#fBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>flag</th><th>说明</th><th>默认值</th><th>位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="4"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>
      ${list.length > 250 ? `<p style="font-size:12px;color:var(--ink-3)">仅显示前 250 条，共 ${list.length} 条。用搜索缩小范围。</p>` : ""}`;
  }

  function drawValues(q) {
    const list = D.allMaps.filter((v) => !q || v.n.toLowerCase().includes(q));
    $("#vCnt").textContent = `${list.length} / ${D.allMaps.length}`;
    const rows = list.map((v) => `<tr>
      <td><code>${esc(v.n)}</code></td>
      <td style="font-family:var(--mono);font-size:11.6px">${esc(v.type.replace("BPF_MAP_TYPE_", ""))}</td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ink-3)">${esc(v.max)}</td>
      <td>${refBadge(v.loc)}</td></tr>`).join("");
    $("#vBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>map 名</th><th>类型</th><th>max_entries</th><th>定义位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="4"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>`;
  }

  function drawUvm(q) {
    const list = D.secDefs.filter((v) => !q || v.sec.toLowerCase().includes(q));
    $("#uCnt").textContent = `${list.length} / ${D.secDefs.length}`;
    const rows = list.map((v) => `<tr>
      <td><code>${esc(v.sec)}</code></td>
      <td style="font-family:var(--mono);font-size:11.6px">${esc(v.prog_type.replace("BPF_PROG_TYPE_", ""))}</td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ink-3)">${esc(v.attach || "—")}</td>
      <td>${refBadge(v.loc)}</td></tr>`).join("");
    $("#uBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>SEC 名</th><th>prog_type</th><th>attach_type</th><th>位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="4"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>`;
  }

  function drawEnums() {
    const k = $("#eSel").value;
    const q = $("#eQ").value.trim().toLowerCase();
    const e = D.enums[k];
    const list = e.values.filter((v) => !q || v.n.toLowerCase().includes(q));
    $("#eCnt").textContent = `${list.length} / ${e.values.length}`;
    const rows = list.map((v) => `<tr>
      <td><code>${esc(v.n)}</code></td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ok)">${esc(v.v || "自动")}</td>
      <td>${refBadge(e.loc.split(":")[0] + ":" + v.line)}</td></tr>`).join("");
    $("#eBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>枚举值</th><th>值</th><th>位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="3"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>`;
  }

  /* ---------------- 术语表 ---------------- */
  function renderGlossary() {
    $("#p13").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">GLOSSARY</div>
      <h2>术语表：先把词对上，再谈机制</h2>
      <p>统一「英文 → 中文 → 一句话解释」，正文用的都是这套。特别注意 libbpf（C）与 cilium/ebpf（Go）是两条生态、identity 不是 IP、socket LB 在 connect 时改写而非每包 NAT。</p>
    </div>
    <div class="toolbar"><input type="search" id="glQ" placeholder="搜索术语，例如 MIG / 令牌 / preload"></div>
    <div class="gloss" id="glBody"></div>`;
    const draw = () => {
      const q = $("#glQ").value.trim().toLowerCase();
      const list = D.glossary.filter((g) => !q || (g.en + g.cn + g.x).toLowerCase().includes(q));
      $("#glBody").innerHTML = list.map((g) =>
        `<div class="gcard"><div class="en">${esc(g.en)}</div><div class="cn">${esc(g.cn)}</div><div class="x">${esc(g.x)}</div></div>`
      ).join("") || `<div class="empty">没有匹配的术语</div>`;
    };
    $("#glQ").oninput = draw;
    draw();
  }

  /* ---------------- 自检清单 ---------------- */
  function renderChecklist() {
    const cls = { 源码支撑: "b-src", 注释说明: "b-cmt", 推断: "b-inf", 未确认: "b-unk" };
    const count = (k) => D.checklist.filter((i) => i.c === k).length;
    $("#p14").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">SELF CHECK</div>
      <h2>自检清单：哪条有源码撑，哪条是我推的</h2>
      <p>全部「结论级」说法都在下面，可逐条去核。标「未确认」的就是没找到证据的，请不要当事实用。</p>
    </div>
    <div class="cards">
      <div class="card"><div class="n" style="color:var(--ok)">${count("源码支撑")}</div><div class="l">源码支撑</div><div class="d">能指到具体代码行为</div></div>
      <div class="card"><div class="n" style="color:var(--accent)">${count("注释说明")}</div><div class="l">注释说明</div><div class="d">作者写在注释里的意图</div></div>
      <div class="card"><div class="n" style="color:var(--infer)">${count("推断")}</div><div class="l">推断</div><div class="d">结构合理但源码未明说</div></div>
      <div class="card"><div class="n" style="color:var(--warn)">${count("未确认")}</div><div class="l">未确认</div><div class="d">没找到，不编</div></div>
    </div>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>结论</th><th>可信度</th><th>依据</th><th>说明</th></tr></thead>
      <tbody>${D.checklist.map((i) => `<tr>
          <td>${i.i}</td>
          <td><span class="badge ${cls[i.c] || "b-unk"}">${i.c}</span></td>
          <td style="font-family:var(--mono);font-size:11.6px">${esc(i.loc)}</td>
          <td>${i.n}</td></tr>`).join("")}</tbody>
    </table></div>
    <h3 class="sec">这份报告是怎么生成的</h3>
    <div class="prose">
      <ul>
        <li><code>tools/scan.py</code>：扫三个仓库产出 <code>data/facts.json</code> —— ${D.meta.symbolCount}+ 个符号行号、${D.meta.allFlagCount} 个 agent flag、${D.meta.allMapCount} 个 BTF map、${D.meta.secDefCount} 个 SEC 定义、${D.meta.structCount} 个结构体字段表、内核 uapi 枚举与 map_ops 注册表。</li>
        <li><code>tools/refs.py</code>：引用校验层。每个 ref() 要求符号在扫描结果里；每个 line_ref() 读真实文件确认该行包含预期文本。</li>
        <li><code>tools/build_data.py</code>：人工讲解 + 脚本事实装配成 <code>assets/data.js</code>；任一引用对不上，构建直接失败。</li>
      </ul>
      <p><b>页面里的行号是构建时从源码读出来的。</b>你 clone 的版本不同行号会漂移，但符号名和文件路径仍然有效。</p>
    </div>`;
  }

  /* ---------------- 启动 ---------------- */
  function boot() {
    buildNav();
    initTheme();
    initDrawer();
    renderHome();
    renderModules();
    renderStructs();
    renderParams();
    renderAnnos();
    renderGlossary();
    renderChecklist();
    initAnim();
    initArch();
    anim.render();
    window.addEventListener("hashchange", () => activate(location.hash.slice(1) || "p0"));
    activate(location.hash.slice(1) || "p0");
  }

  document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", boot) : boot();
})();