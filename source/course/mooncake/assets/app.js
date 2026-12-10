/* ============================================================
   Mooncake 源码课 · 渲染与交互
   数据全部来自 assets/data.js（由 tools/build_data.py 生成，
   行号经 refs.py 构建期校验）
   ============================================================ */
(function () {
  const D = window.MOONCAKE;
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
    { id: "m1", idx: "01", nav: "架构：一个库，不是服务", group: "分层" },
    { id: "m2", idx: "02", nav: "主流程：一块 KV 的 18 步", group: null },
    { id: "m3", idx: "03", nav: "元数据与 Store 存储层", group: null },
    { id: "m4", idx: "04", nav: "协议栈：C++/C/Python 门面", group: "深入" },
    { id: "m5", idx: "05", nav: "RDMA 三件套执行引擎", group: null },
    { id: "m6", idx: "06", nav: "高性能：拓扑·多轨·GPUDirect", group: null },
    { id: "m7", idx: "07", nav: "限流、熔断与拥塞控制", group: null },
    { id: "m8", idx: "08", nav: "命令行与运维入口", group: null },
    { id: "m9", idx: "09", nav: "构建、测试与调试", group: null },
    { id: "p10", idx: "10", nav: "结构体浏览器", group: "工具" },
    { id: "p11", idx: "11", nav: "参数手册", group: null },
    { id: "p12", idx: "12", nav: "事实表与全量参数", group: null },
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
    if (!el) return;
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
    const saved = qp || localStorage.getItem("mooncake-theme");
    const dark = qp ? qp === "dark" : saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    updateThemeBtn();
    $("#themeBtn").onclick = () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("mooncake-theme", next);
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
        Mooncake · Kimi 的 KVCache 中心式 PD 分离 · 源码 + 原理 + 运维
      </div>
      <h2>一块 KV cache 怎么从 Prefill 节点的显存<br>飞进 Decode 节点的显存？18 步之旅</h2>
      <p>这份报告面向「会 C 和 Linux 命令行，但没接触过 RDMA 和 LLM 推理分离架构」的读者。读完你脑子里应该有一张图：Prefill 算完的 KV cache 怎么被注册成网卡能直接读的内存（rkey）、怎么按名字找到对端（SegmentDesc 地址簿）、怎么剁成 64KB 的片撒到多张网卡上（多轨聚合）、RDMA 单边操作怎么做到对端 CPU 全程不知情、坏了怎么换卡重试和熔断、以及 Mooncake Store 怎么用「两阶段写 + 租约 + 水位淘汰」把集群空闲内存变成 KV 对象池。基线是 main 分支 commit ${esc(m.commit)}（${esc(m.date)}），全部行号按这份源码逐条校验。</p>
      <div class="meta-row">
        <span class="pill">Mooncake <b>${esc(m.version)}</b> · ${esc(m.commit)}</span>
        <span class="pill">TE <b>${fmt(m.teFiles)}</b> 文件 · <b>${fmt(m.teLoc)}</b> 行</span>
        <span class="pill">Store <b>${fmt(m.storeFiles)}</b> 文件 · <b>${fmt(m.storeLoc)}</b> 行</span>
        <span class="pill">env <b>${m.envCount}</b> · gflags <b>${m.gflagCount}</b> · CMake <b>${m.optCount}</b></span>
      </div>
    </div>

    <h3 class="sec">全景图 <span class="sub">点击任意方块，跳到讲它的那一节</span></h3>
    <div class="arch-wrap">${archSVG()}</div>
    <p class="arch-tip">蓝色箭头 = 一块 KV 的数据路径（02 节动画走的路线）；虚线 = 控制面（元数据/握手/Store 协调）。左半边是 Prefill 节点（数据源），右半边是 Decode 节点（发起 READ 的一方），中间下方是元数据服务与 Mooncake Store。注意：Transfer Engine 是嵌在 vLLM/SGLang 进程里的库，图上每个「节点」框住的其实是同一个推理进程的内部。</p>
    <p class="scroll-hint">← 图可左右滑动 →</p>

    <div class="cards">
      <div class="card"><div class="n">${m.stepCount}</div><div class="l">主流程步数</div><div class="d">从 globalConfig 定型到 freeBatchID，可单步回放。</div></div>
      <div class="card"><div class="n">${m.symbolCount}</div><div class="l">已校验引用</div><div class="d">每个引用指向真实文件行，构建时逐条校验。</div></div>
      <div class="card"><div class="n">${m.paramCount}</div><div class="l">策展参数</div><div class="d">按影响大/常调/易误解筛出，另有 ${m.envCount} env + ${m.gflagCount} gflags + ${m.optCount} CMake 全量表。</div></div>
      <div class="card"><div class="n">${m.pybindCount}</div><div class="l">Python 绑定</div><div class="d">TransferEngine + Store 两个 pybind 类的全部方法。</div></div>
    </div>

    <h3 class="sec">三大件各管什么 <span class="sub">一句话分工</span></h3>
    <div class="prose">
      <ul>
        <li><b>Transfer Engine（进程内 C++ 库）</b>：把「注册过的本地内存」和「按名字找到的远端内存」之间搬字节。上层给它 TransferRequest（源地址、目标 segment、目标地址、长度、READ/WRITE），它切片、选卡、建 QP、post WR、poll CQ，最后给一个可轮询的 BatchID。<b>它不是独立服务，没有自己的进程</b>——init 后在调用方进程里起若干 worker 线程。</li>
        <li><b>元数据服务（控制面）</b>：一本「地址簿」。每个节点把自己的 SegmentDesc（名字 → 网卡列表 + 注册 buffer 的 addr/rkey + 拓扑矩阵）发布上去；对端 openSegment 按名字拉取。四种后端：HTTP（默认）/ etcd / Redis / P2P 直连握手。数据面流量一个字节都不经过它。</li>
        <li><b>Mooncake Store（可选的对象池）</b>：把集群里各节点贡献的空闲 DRAM/显存聚合成一个分布式 KV 对象存储。Master 只管「谁有哪个 key 的副本、放哪、租约多久」，数据由客户端用 Transfer Engine 直写直读。两阶段写保证读到的一定是完整对象，租约保证正在读的对象不被淘汰。</li>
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
      <p>每条结论后面跟着一个蓝色小徽标，形如 <code>rdma_endpoint.cpp:1448</code>。点一下复制完整路径。行号不是手抄的：<code>tools/scan.py</code> 用正则+括号配平解析源码生成 <code>facts.json</code>（${m.cfgCount} 个配置字段、${m.envCount} 个环境变量、${m.gflagCount} 个 gflags、${m.optCount} 个 CMake 选项、16 个结构体字段表、${m.pybindCount} 个 pybind 方法），<code>tools/build_data.py</code> 装配时经 <code>refs.py</code> 逐条读真实文件校验，行号对不上直接构建失败。</p>
      <p><b>为什么读 main 而不是论文</b>：Mooncake 论文（FAST'25）描述的是设计思想，这份源码是持续演进的实现——多协议栈（TCP/SHM/CXL/NVLink）、SIEVE 端点缓存、三层熔断、TENT 新引擎试验、拥塞控制开关都是论文之后加的。本课以源码为准，论文概念只做对照。</p>
    </div>

    <h3 class="sec">建议的读法</h3>
    <div class="prose">
      <ul>
        <li><b>第一遍（40 分钟）</b>：看完这页的图，走一遍 02 节 18 步动画。先建立时间感：前 8 步（准备期）进程启动走一次，后 10 步（传输期）每批 KV 都走。不懂 RDMA 没关系，先记住「注册内存拿钥匙 → 按名字查地址 → 切片发车 → 收割回执」。</li>
        <li><b>第二遍（按需）</b>：想懂 RDMA 为什么快 → 05+06；连不上/超时 → 04+07+08；对象池怎么不丢数据 → 03；Python 侧语义（GIL/超时/重试）→ 04；编译开关怎么选 → 09。</li>
        <li><b>第三遍（动手时）</b>：打开 11 节参数手册，按「易误解」筛一遍。这套栈的坑一半在参数语义：MC_IB_TIMEOUT 是指数不是毫秒、init 的 rpc_port 参数会被忽略、软钉对象默认照样可淘汰、Python 超时不是引擎超时、TENT 开关依赖编译选项。</li>
      </ul>
    </div>
    <div class="pager" id="pager"></div>
    <div class="footer">数据来源：本地仓库 <code>~/git/Mooncake</code>（main，commit ${esc(m.commit)}，${esc(m.date)}）。生成脚本见 <code>course/mooncake/tools/</code>：scan.py（源码扫描）→ refs.py（引用校验）→ build_data.py（装配）。</div>
    `;
  }

  /* ---------------- 架构图（双节点全景） ---------------- */
  function archSVG() {
    const n = (x, y, w, h, label, sub, mod) => `
      <g class="node" data-m="${mod}" data-name="${esc(label)}">
        <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="9"/>
        <text x="${x + w / 2}" y="${y + (sub ? h / 2 - 2 : h / 2 + 5)}" text-anchor="middle">${label}</text>
        ${sub ? `<text class="sub" x="${x + w / 2}" y="${y + h / 2 + 14}" text-anchor="middle">${sub}</text>` : ""}
      </g>`;
    return `
    <svg class="arch" viewBox="0 0 920 700" role="img" aria-label="Mooncake 双节点架构图">
      <defs>
        <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--line-2)"/>
        </marker>
        <marker id="ahg" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--accent)"/>
        </marker>
      </defs>

      <rect class="zone" x="20" y="26" width="430" height="440" rx="14"/>
      <text class="zone-label" x="36" y="46">Prefill 节点 · 推理进程（数据源）</text>
      <rect class="zone" x="470" y="26" width="430" height="440" rx="14"/>
      <text class="zone-label" x="486" y="46">Decode 节点 · 推理进程（发起 READ）</text>
      <rect class="zone" x="20" y="494" width="880" height="90" rx="14"/>
      <text class="zone-label" x="36" y="514">控制面 · 元数据服务（地址簿，数据不经过）</text>
      <rect class="zone" x="20" y="608" width="880" height="76" rx="14"/>
      <text class="zone-label" x="36" y="628">Mooncake Store（可选）· 集群内存对象池</text>

      ${n(40, 60, 180, 56, "vLLM / SGLang", "Python 绑定 · GIL", "m4")}
      ${n(250, 60, 180, 56, "TransferEngine 门面", "init / register / submit", "m1")}
      ${n(40, 140, 180, 56, "KV 池（GPU/CPU）", "registerLocalMemory", "m2")}
      ${n(250, 140, 180, 56, "SegmentDesc 发布", "名字→rkey+拓扑", "m3")}
      ${n(40, 220, 180, 56, "RdmaContext ×N卡", "PD / CQ / MR", "m5")}
      ${n(250, 220, 180, 56, "WorkerPool", "2 worker + 1 monitor", "m5")}
      ${n(40, 300, 180, 56, "RNIC ×N（多轨）", "mlx5_0 … mlx5_7", "m6")}
      ${n(250, 300, 180, 56, "TopologyMatrix", "cuda:N→近卡/远卡", "m6")}
      ${n(40, 380, 390, 56, "QP 端点（被动侧）", "握手守护 :12001 · 对端来换 QP 号后 modify_qp→RTS", "m5")}

      ${n(490, 60, 180, 56, "vLLM / SGLang", "transferSync 轮询", "m4")}
      ${n(700, 60, 180, 56, "BatchID / TransferTask", "Slice 64KB 切片", "m2")}
      ${n(490, 140, 180, 56, "openSegment(name)", "metacache 命中/拉取", "m3")}
      ${n(700, 140, 180, 56, "selectTransport", "rdma / tcp / shm…", "m2")}
      ${n(490, 220, 180, 56, "RdmaEndPoint", "每本地卡×对端卡 2 QP", "m5")}
      ${n(700, 220, 180, 56, "submitPostSend", "wr 链 · ibv_post_send", "m5")}
      ${n(490, 300, 180, 56, "poll CQ → markSuccess", "wr_id 还原 Slice*", "m2")}
      ${n(700, 300, 180, 56, "重试 / 熔断", "轨道30s·ctx5s·conn TTL", "m7")}
      ${n(490, 380, 390, 56, "QP 端点（主动侧）+ SIEVE 缓存", "TCP 握手换 QP 号 · 容量 65536 · getTransferStatus 轮到终态", "m5")}

      ${n(40, 528, 200, 44, "HTTP metadata :8080", "默认后端 · REST", "m3")}
      ${n(270, 528, 150, 44, "etcd / Redis", "可选后端", "m3")}
      ${n(450, 528, 190, 44, "P2PHANDSHAKE", "无中心 · 直连换描述", "m3")}
      ${n(670, 528, 210, 44, "RPC 端口 15000-17000", "握手/notify 走 TCP", "m4")}

      ${n(40, 640, 180, 34, "Master :50051", "coro_rpc · 租约/淘汰", "m3")}
      ${n(250, 640, 200, 34, "PutStart→直写→PutEnd", "两阶段写 · 数据不经 Master", "m3")}
      ${n(480, 640, 190, 34, "GetReplicaList→直读", "租约 10s 保护读", "m3")}
      ${n(700, 640, 180, 34, "水位淘汰 90%/5%", "软钉 30min 默认可淘", "m3")}

      <path class="arrow hot" d="M220 88 H244" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M130 140 V122 H244" marker-end="url(#ahg)" transform="translate(0,0)"/>
      <path class="arrow hot" d="M670 88 H694" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M790 116 V134" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M700 168 H676" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M580 196 V214" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M670 248 H694" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M790 276 C 790 300, 640 300, 585 300" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M700 328 H676" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M130 356 C 130 470, 460 480, 700 470 C 850 462, 880 360, 878 330" marker-end="url(#ahg)"/>
      <text class="alabel" x="330" y="478">单边 RDMA READ：网卡直读 Prefill 显存（GPUDirect），对端 CPU 不知情</text>
      <path class="arrow" d="M340 196 C 340 340, 140 470, 140 522" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="146" y="500">发布 SegmentDesc</text>
      <path class="arrow" d="M580 196 C 580 340, 200 480, 165 522" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="420" y="508">拉取 SegmentDesc（miss 时）</text>
      <path class="arrow" d="M430 408 C 460 408, 460 408, 484 408" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="437" y="398">TCP 握手</text>
      <path class="arrow" d="M790 88 C 890 100, 895 560, 690 636" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="800" y="590">Store RPC（若启用）</text>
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
      <div class="lead-box"><div class="k">技术定义</div><p>${m.definition}</p></div>

      <h3 class="sec">作用是什么 <span class="sub">why it exists</span></h3>
      <div class="prose">${m.purpose.map(block).join("")}</div>

      ${m.id === "m2" ? flowAnimHTML() + seqSVG() : ""}
      ${m.id === "m3" ? seqSVGStore() : ""}
      ${m.id === "m5" ? seqSVGHandshake() : ""}

      <h3 class="sec">关键文件与函数 <span class="sub">where to read</span></h3>
      <ul class="files">
        ${m.files.map((f) => `<li>${refBadge(f.loc)}<span class="w">${f.what}</span></li>`).join("")}
      </ul>

      <h3 class="sec">关键参数与默认值 <span class="sub">what to tune</span></h3>
      <div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>参数</th><th>默认值</th><th>为什么重要</th><th>来源</th></tr></thead>
        <tbody>${m.params.map((p) =>
          `<tr><td><code>${esc(p.name)}</code></td><td><code style="color:var(--ok)">${esc(p.default)}</code></td><td>${p.note}</td><td>${refBadges(p.loc)}</td></tr>`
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
          <div class="right"><span class="lab">实际</span>${p.right}${p.loc ? "<br>" + refBadges(p.loc) : ""}</div>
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
    <h3 class="sec">时序图 <span class="sub">传输期简化：Decode 发起 READ，Prefill CPU 不参与</span></h3>
    <div class="seq"><svg viewBox="0 0 860 360">
      ${["应用(Python)", "TE 门面", "WorkerPool", "本地 RNIC", "对端 RNIC", "对端内存"].map((a, i) => {
        const x = 70 + i * 148;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="340" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M70 50 H218" marker-end="url(#ahg)"/><text x="76" y="44">10 allocateBatchID + TransferRequest</text>
      <path class="hot" d="M218 80 H366" marker-end="url(#ahg)"/><text x="224" y="74">11-12 selectTransport → 64KB 切片 → 选卡</text>
      <path class="hot" d="M366 110 H218" marker-end="url(#ahg)"/><text x="224" y="104">13 首次建链：TCP 握手换 QP 号（仅一次）</text>
      <path class="hot" d="M366 140 H514" marker-end="url(#ahg)"/><text x="372" y="134">14 submitPostSend → ibv_post_send（wr 链）</text>
      <path class="hot" d="M514 170 H662" marker-end="url(#ahg)"/><text x="520" y="164">15 RDMA READ 请求（网络）</text>
      <path class="hot" d="M662 200 H810" marker-end="url(#ahg)"/><text x="668" y="194">DMA 直读（GPUDirect 时不经主机内存）</text>
      <path class="hot" d="M810 230 H514" marker-end="url(#ahg)"/><text x="560" y="224">READ 响应数据原路返回，写入本地注册内存</text>
      <path class="hot" d="M514 260 H366" marker-end="url(#ahg)"/><text x="372" y="254">16 CQE → performPollCq → markSuccess 原子计数</text>
      <path class="hot" d="M218 290 H70" marker-end="url(#ahg)"/><text x="76" y="284">18 getTransferStatus 轮到 COMPLETED</text>
      <path d="M366 320 H514" marker-end="url(#ah)"/><text x="372" y="314">17 失败：换卡重试 redispatch → 熔断 → FAILED 上报</text>
    </svg></div>`;
  }

  function seqSVGStore() {
    return `
    <h3 class="sec">Store 两阶段写与租约读 <span class="sub">Master 只管账本，数据客户端直写直读</span></h3>
    <div class="seq"><svg viewBox="0 0 860 280">
      ${["Client(写)", "Master", "远端节点内存", "Client(读)"].map((a, i) => {
        const x = 100 + i * 220;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="260" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M100 55 H320" marker-end="url(#ahg)"/><text x="106" y="49">PutStart(key, size)：分配副本位置，状态 PROCESSING</text>
      <path class="hot" d="M100 85 H540" marker-end="url(#ahg)"/><text x="180" y="79">TransferWrite：数据直写目标节点（不经 Master）</text>
      <path class="hot" d="M100 115 H320" marker-end="url(#ahg)"/><text x="106" y="109">PutEnd：副本转 COMPLETE，key 可见</text>
      <path class="hot" d="M760 145 H320" marker-end="url(#ahg)"/><text x="360" y="139">GetReplicaList(key)：位置 + 发租约（默认 10s）</text>
      <path class="hot" d="M760 175 H540" marker-end="url(#ahg)"/><text x="560" y="169">TransferRead：直读副本数据</text>
      <path d="M320 205 H540" marker-end="url(#ah)"/><text x="330" y="199">水位 90% 触发淘汰：每轮 5%，租约内/硬钉不动，软钉可淘</text>
      <path d="M320 235 H100" marker-end="url(#ah)"/><text x="110" y="229">写失败/超时：PROCESSING 副本被回收，读方永远看不到半个对象</text>
    </svg></div>`;
  }

  function seqSVGHandshake() {
    return `
    <h3 class="sec">QP 建链握手 <span class="sub">RDMA 的「电话号码交换」走 TCP，数据走 RDMA</span></h3>
    <div class="seq"><svg viewBox="0 0 860 250">
      ${["主动侧 worker", "本地 QP", "TCP :12001", "对端守护线程", "对端 QP"].map((a, i) => {
        const x = 80 + i * 175;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="230" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M80 55 H255" marker-end="url(#ahg)"/><text x="86" y="49">create_qp ×2 → INIT（本地卡×对端卡一个端点）</text>
      <path class="hot" d="M80 85 H605" marker-end="url(#ahg)"/><text x="230" y="79">sendHandshake：本地 qpn/gid/lid 打包发出</text>
      <path class="hot" d="M605 115 H780" marker-end="url(#ahg)"/><text x="611" y="109">被动 create_qp → 用对方信息 modify_qp：INIT→RTR→RTS</text>
      <path class="hot" d="M605 145 H80" marker-end="url(#ahg)"/><text x="230" y="139">回包：对端 qpn/gid/lid</text>
      <path class="hot" d="M80 175 H255" marker-end="url(#ahg)"/><text x="86" y="169">本地 modify_qp → RTS，端点 CONNECTED，可 post</text>
      <path d="M80 205 H780" marker-end="url(#ah)"/><text x="230" y="199">之后数据全程 RDMA 单边；TCP 只在握手/notify/元数据用</text>
    </svg></div>`;
  }

  /* ---------------- 18 步动画 ---------------- */
  function flowAnimHTML() {
    return `
    <h3 class="sec">分步动画 <span class="sub">${D.meta.stepCount} steps · 可单步 / 自动 / 切快慢路径</span></h3>
    <div class="anim" id="anim">
      <div class="anim-head">
        <div class="t">第 <b id="aCur">1</b> / ${D.meta.stepCount} 步 · <span id="aPhase">准备</span></div>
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
      <p style="font-size:12px;color:var(--ink-3);margin:8px 0 0">「快速路径」= 只看有状态变更的关键步，跳过纯编排步骤（灰色圆点）。前 8 步（准备期）进程启动走一次；后 10 步（传输期）每批 KV 都走。第 13 步的 TCP 握手只在首次对某「本地卡×对端卡」建链时走，之后命中 SIEVE 端点缓存。</p>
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

  /* ---------------- 结构体浏览器 ---------------- */
  const st = { sel: 0, q: "" };
  function renderStructs() {
    const host = $("#p10");
    host.innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">DATA STRUCTURES</div>
      <h2>${D.structs.length} 个结构体，装下一块 KV 的全部状态</h2>
      <p>配置侧（GlobalConfig 83 字段）、请求侧（TransferRequest/TransferStatus/BatchDesc/TransferTask/Slice）、元数据侧（SegmentDesc/BufferDesc/DeviceDesc/TopologyEntry/HandShakeDesc/NotifyDesc/RpcMetaDesc）、Store 侧（Segment/ReplicateConfig）。字段名、类型、默认值与行号由脚本括号配平解析，不是手抄。</p>
    </div>
    <div class="split">
      <div class="tlist" id="sList"></div>
      <div>
        <div class="toolbar"><input type="search" id="sQ" placeholder="在字段名与类型里搜索，例如 slice / rkey / qp"></div>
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
        <thead><tr><th>字段</th><th>类型</th><th>默认值</th><th>行号</th></tr></thead>
        <tbody>${rows.map((f) =>
          `<tr><td><code>${esc(f.name)}</code></td><td style="font-family:var(--mono);font-size:11.8px">${esc(f.type)}</td><td style="font-size:12.2px;color:var(--ink-2)">${esc(f.comment || "")}</td><td>${refBadge(s.loc.split(":")[0] + ":" + f.line)}</td></tr>`
        ).join("") || `<tr><td colspan="4"><div class="empty">没有匹配的字段</div></td></tr>`}</tbody>
      </table></div>
      <p style="font-size:12.4px;color:var(--ink-3)">共 ${s.fields.length} 个字段，按源码顺序。点行号复制路径。</p>`;
  }

  /* ---------------- 参数手册 ---------------- */
  const ps = { q: "", c: "all", trap: false, sort: "impact" };
  function renderParams() {
    const comps = ["all", ...new Set(D.params.map((p) => p.c))];
    $("#p11").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">PARAMETERS</div>
      <h2>${D.params.length} 个值得看的参数，和 ${D.meta.envCount + D.meta.gflagCount + D.meta.optCount} 个能查的</h2>
      <p>上方是策展表：按「影响大 / 常调 / 易误解」筛出来，覆盖 Transfer Engine 环境变量与 Mooncake Store gflags。默认值全部来自扫描（config.h 字段初始化值 / DEFINE_xxx 第二参），不是文档抄的。全量 ${D.meta.envCount} 个环境变量、${D.meta.gflagCount} 个 gflags、${D.meta.optCount} 个 CMake 选项在 12 节。</p>
    </div>

    <h3 class="sec">筛选标准 <span class="sub">为什么是这些，不是全部</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>标准</th><th>含义</th></tr></thead>
      <tbody>${D.criteria.map((c) => `<tr><td>${c.k}</td><td>${c.x}</td></tr>`).join("")}</tbody>
    </table></div>

    <div class="toolbar">
      <input type="search" id="pQ" placeholder="搜索参数名或说明，例如 slice / timeout / lease / eviction">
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
          <span class="flag">${esc(p.flag || "")}</span>
          <span class="dv">${esc(p.d)}</span>
          <span class="cp">${esc(p.c)}</span>
        </div>
        <div class="x">${p.x}</div>
        ${p.help ? `<div style="font-size:11.5px;color:var(--ink-3);font-family:var(--mono);margin:0 0 6px">help: ${esc(p.help)}</div>` : ""}
        ${p.checks && p.checks.length ? `<div style="font-size:11.5px;color:var(--ink-3);font-family:var(--mono);margin:0 0 6px">源码校验: ${esc(p.checks.join(" && "))}</div>` : ""}
        <div class="scores">
          <span class="sc ${p.I === 3 ? "hi" : ""}">影响 ${p.I}/3</span>
          <span class="sc">常调 ${p.F}/3</span>
          ${p.T ? `<span class="sc trap">易误解</span>` : ""}
          <span class="sp" style="flex:1"></span>
          ${refBadges(p.loc)}
        </div>
      </div>`).join("") || `<div class="empty">没有符合条件的参数</div>`;
  }

  /* ---------------- 事实表与全量参数 ---------------- */
  function renderAnnos() {
    $("#p12").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">FACTS &amp; FULL TABLES</div>
      <h2>事实表 + ${D.meta.envCount} 环境变量 + ${D.meta.gflagCount} gflags + ${D.meta.optCount} CMake 选项 + ${D.meta.pybindCount} Python 方法</h2>
      <p>全部由脚本从 main（${esc(D.meta.commit)}）源码解析：config.h 字段声明与前置注释、config.cpp 的 getenv→字段映射与校验区间、DEFINE_xxx 宏、CMake option()、pybind .def 注册。行号构建期校验。环境变量表里「默认值」为空表示该变量不映射 GlobalConfig 字段（在读取点局部处理），语义见讲解各节。</p>
    </div>

    <h3 class="sec">事实表 <span class="sub">关键机制与数值，都有源码出处</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>事实</th><th>数值/说明</th><th>来源</th><th>可信度</th></tr></thead>
      <tbody>${D.facts.map((h) => `<tr>
        <td><b>${esc(h.k)}</b></td><td>${esc(h.v)}</td>
        <td>${refBadges(h.loc)}</td>
        <td><span class="badge ${h.c === "源码明确" ? "b-src" : h.c === "注释原话" ? "b-cmt" : h.c === "推断" ? "b-inf" : "b-unk"}">${esc(h.c)}</span></td></tr>`).join("")}</tbody>
    </table></div>

    <h3 class="sec">环境变量全量 <span class="sub">${D.meta.envCount} 个 · 脚本扫描 getenv / parse*Env / pair 表</span></h3>
    <div class="toolbar">
      <input type="search" id="eQ" placeholder="搜索环境变量，例如 MC_SLICE / GID / TENT">
      <span class="cnt" id="eCnt"></span>
    </div>
    <div id="eBody"></div>

    <h3 class="sec">gflags 全量 <span class="sub">${D.meta.gflagCount} 个 · store-master / store-client / te-bench</span></h3>
    <div class="toolbar">
      <input type="search" id="gQ" placeholder="搜索 gflag，例如 lease / eviction / segment">
      <select id="gC"><option value="all">全部组件</option>${[...new Set(D.allGflags.map((g) => g.comp))].map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}</select>
      <span class="cnt" id="gCnt"></span>
    </div>
    <div id="gBody"></div>

    <h3 class="sec">CMake 选项全量 <span class="sub">${D.meta.optCount} 个 · 决定哪些代码被编译进二进制</span></h3>
    <div class="toolbar">
      <input type="search" id="oQ" placeholder="搜索选项，例如 CUDA / TENT / ETCD / METRICS">
      <span class="cnt" id="oCnt"></span>
    </div>
    <div id="oBody"></div>

    <h3 class="sec">枚举 <span class="sub">${D.enums.length} 个 · 状态机的合法取值</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>枚举</th><th>取值</th><th>位置</th></tr></thead>
      <tbody>${D.enums.map((e) => `<tr>
        <td><code>${esc(e.name)}</code></td>
        <td style="font-family:var(--mono);font-size:11.6px">${e.values.map((v) => esc(v.name) + (v.value != null ? "=" + esc(v.value) : "")).join(" · ")}</td>
        <td>${refBadge(e.loc)}</td></tr>`).join("")}</tbody>
    </table></div>

    <h3 class="sec">Python 绑定方法全量 <span class="sub">${D.meta.pybindCount} 个 · TransferEngine / Store 两个 pybind 类</span></h3>
    <div class="toolbar">
      <input type="search" id="bQ" placeholder="搜索方法，例如 transfer / put / get / register">
      <select id="bC"><option value="all">全部类</option>${[...new Set(D.pybind.map((p) => p.comp))].map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}</select>
      <span class="cnt" id="bCnt"></span>
    </div>
    <div id="bBody"></div>`;
    $("#eQ").oninput = () => drawEnvs();
    $("#gQ").oninput = () => drawGflags();
    $("#gC").onchange = () => drawGflags();
    $("#oQ").oninput = () => drawOpts();
    $("#bQ").oninput = () => drawPybind();
    $("#bC").onchange = () => drawPybind();
    drawEnvs(); drawGflags(); drawOpts(); drawPybind();
  }

  function drawEnvs() {
    const q = $("#eQ").value.trim().toLowerCase();
    const list = D.allEnvs.filter((e) => !q || (e.name + (e.field || "") + (e.comment || "")).toLowerCase().includes(q));
    $("#eCnt").textContent = `${list.length} / ${D.allEnvs.length}`;
    const rows = list.slice(0, 250).map((e) => `<tr>
      <td><code>${esc(e.name)}</code></td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ok)">${esc(e.default || "—")}</td>
      <td style="font-family:var(--mono);font-size:11.2px;color:var(--ink-3)">${esc(e.field || "（局部处理）")}</td>
      <td style="font-size:12px;color:var(--ink-2)">${esc((e.comment || "").slice(0, 220))}${(e.comment || "").length > 220 ? "…" : ""}</td>
      <td>${refBadge(e.loc)}</td></tr>`).join("");
    $("#eBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>环境变量</th><th>默认值</th><th>映射字段</th><th>config.h 注释（截断）</th><th>读取位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="5"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>
      ${list.length > 250 ? `<p style="font-size:12px;color:var(--ink-3)">仅显示前 250 条，共 ${list.length} 条。用搜索缩小范围。</p>` : ""}`;
  }

  function drawGflags() {
    const q = $("#gQ").value.trim().toLowerCase();
    const c = $("#gC").value;
    const list = D.allGflags.filter((g) =>
      (c === "all" || g.comp === c) &&
      (!q || (g.name + (g.help || "")).toLowerCase().includes(q)));
    $("#gCnt").textContent = `${list.length} / ${D.allGflags.length}`;
    const rows = list.slice(0, 250).map((g) => `<tr>
      <td><code>${esc(g.flag)}</code></td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ok)">${esc(g.default)}</td>
      <td style="font-size:12px;color:var(--ink-2)">${esc(g.help || "—")}</td>
      <td style="font-family:var(--mono);font-size:11.2px;color:var(--ink-3)">${esc(g.comp)}</td>
      <td>${refBadge(g.loc)}</td></tr>`).join("");
    $("#gBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>flag</th><th>默认值</th><th>help 原文</th><th>组件</th><th>位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="5"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>
      ${list.length > 250 ? `<p style="font-size:12px;color:var(--ink-3)">仅显示前 250 条，共 ${list.length} 条。</p>` : ""}`;
  }

  function drawOpts() {
    const q = $("#oQ").value.trim().toLowerCase();
    const list = D.allOptions.filter((o) => !q || (o.name + (o.help || "")).toLowerCase().includes(q));
    $("#oCnt").textContent = `${list.length} / ${D.allOptions.length}`;
    const rows = list.map((o) => `<tr>
      <td><code>${esc(o.name)}</code></td>
      <td><span class="badge ${o.default === "ON" ? "b-src" : "b-unk"}">${esc(o.default)}</span></td>
      <td style="font-size:12px;color:var(--ink-2)">${esc(o.help || "—")}</td>
      <td>${refBadge(o.loc)}</td></tr>`).join("");
    $("#oBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>选项</th><th>默认</th><th>说明</th><th>位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="4"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>`;
  }

  function drawPybind() {
    const q = $("#bQ").value.trim().toLowerCase();
    const c = $("#bC").value;
    const list = D.pybind.filter((p) =>
      (c === "all" || p.comp === c) && (!q || p.name.toLowerCase().includes(q)));
    $("#bCnt").textContent = `${list.length} / ${D.pybind.length}`;
    const rows = list.map((p) => `<tr>
      <td><code>${esc(p.name)}</code></td>
      <td style="font-family:var(--mono);font-size:11.2px;color:var(--ink-3)">${esc(p.comp)}</td>
      <td>${refBadge(p.loc)}</td></tr>`).join("");
    $("#bBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>方法</th><th>类</th><th>注册位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="3"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>`;
  }

  /* ---------------- 术语表 ---------------- */
  function renderGlossary() {
    $("#p13").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">GLOSSARY</div>
      <h2>术语表：先把词对上，再谈机制</h2>
      <p>统一「英文 → 中文 → 一句话解释」，正文用的都是这套。特别注意：Segment 不是 TCP 的段、Slice 是 Mooncake 自己的 64KB 切片、BatchID 是指针不是序号、单边操作对端 CPU 不参与、rkey 是远端内存钥匙。</p>
    </div>
    <div class="toolbar"><input type="search" id="glQ" placeholder="搜索术语，例如 RDMA / QP / rkey / 租约 / PD分离"></div>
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
    const cls = { 源码支撑: "b-src", 注释说明: "b-cmt", 注释原话: "b-cmt", 推断: "b-inf", 未确认: "b-unk" };
    const count = (k) => D.checklist.filter((i) => i.c === k).length;
    $("#p14").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">SELF CHECK</div>
      <h2>自检清单：哪条有源码撑，哪条是我推的</h2>
      <p>全部「结论级」说法都在下面，可逐条去核。标「推断」的由代码结构推出但源码未明说；没找到证据的标「未确认」，不编。</p>
    </div>
    <div class="cards">
      <div class="card"><div class="n" style="color:var(--ok)">${count("源码支撑")}</div><div class="l">源码支撑</div><div class="d">能指到具体代码行为</div></div>
      <div class="card"><div class="n" style="color:var(--accent)">${count("注释原话")}</div><div class="l">注释原话</div><div class="d">作者写在注释里的意图</div></div>
      <div class="card"><div class="n" style="color:var(--infer)">${count("推断")}</div><div class="l">推断</div><div class="d">结构合理但源码未明说</div></div>
      <div class="card"><div class="n" style="color:var(--warn)">${count("未确认")}</div><div class="l">未确认</div><div class="d">没找到，不编</div></div>
    </div>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>结论</th><th>可信度</th><th>依据</th><th>说明</th></tr></thead>
      <tbody>${D.checklist.map((i) => `<tr>
          <td>${i.i}</td>
          <td><span class="badge ${cls[i.c] || "b-unk"}">${i.c}</span></td>
          <td style="font-family:var(--mono);font-size:11.6px">${refBadges(i.loc)}</td>
          <td>${i.n}</td></tr>`).join("")}</tbody>
    </table></div>
    <h3 class="sec">这份报告是怎么生成的</h3>
    <div class="prose">
      <ul>
        <li><code>tools/scan.py</code>：正则+括号配平解析源码产出 <code>data/facts.json</code> —— ${D.meta.cfgCount} 个 GlobalConfig 字段（含默认值与前置注释）、${D.meta.envCount} 个环境变量（getenv→字段映射与校验区间）、${D.meta.gflagCount} 个 gflags、${D.meta.optCount} 个 CMake 选项、1192 个符号行号、16 个结构体字段表、7 个枚举、${D.meta.pybindCount} 个 pybind 方法。</li>
        <li><code>tools/refs.py</code>：引用校验层。R() 要求符号在扫描结果里；L() 读真实文件确认该行包含预期文本；S()/E()/G()/O()/EN()/PB() 要求对应实体存在。</li>
        <li><code>tools/build_data.py</code>：人工讲解 + 脚本事实装配成 <code>assets/data.js</code>；任一引用对不上，构建直接失败。本课共 ${D.meta.symbolCount} 条已校验引用。</li>
      </ul>
      <p><b>页面里的行号是构建时从源码读出来的。</b>你 clone 的版本不同行号会漂移，但符号名和文件路径仍然有效。基线：main（commit ${esc(D.meta.commit)}，${esc(D.meta.date)}）。</p>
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