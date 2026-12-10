/* ============================================================
   NVIDIA 全栈源码课 · 渲染与交互
   数据全部来自 assets/data.js（由 tools/build_data.py 生成，
   行号经 refs.py 构建期校验）
   ============================================================ */
(function () {
  const D = window.NVSTACK;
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
    { id: "m1", idx: "01", nav: "三层政府：全景架构", group: "分层" },
    { id: "m2", idx: "02", nav: "主流程：20 步接力", group: null },
    { id: "m3", idx: "03", nav: "状态与配置层", group: null },
    { id: "m4", idx: "04", nav: "协议栈：ioctl·TCP·verbs", group: "深入" },
    { id: "m5", idx: "05", nav: "执行引擎：GPU kernel", group: null },
    { id: "m6", idx: "06", nav: "高性能路径四把刀", group: null },
    { id: "m7", idx: "07", nav: "资源控制与配额", group: null },
    { id: "m8", idx: "08", nav: "运维与排障", group: null },
    { id: "m9", idx: "09", nav: "构建与测试", group: null },
    { id: "p10", idx: "10", nav: "数据结构浏览器", group: "工具" },
    { id: "p11", idx: "11", nav: "参数手册", group: null },
    { id: "p12", idx: "12", nav: "硬件事实与全量参数", group: null },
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
    const saved = qp || localStorage.getItem("nvstack-theme");
    const dark = qp ? qp === "dark" : saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    updateThemeBtn();
    $("#themeBtn").onclick = () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("nvstack-theme", next);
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
        NVIDIA 数据中心全栈 · 硬件 → 驱动 → NCCL · 源码导读
      </div>
      <h2>8 张卡怎么变成「1 张卡」？<br>一次 AllReduce 从 HBM 到 IB 网卡的 20 步接力</h2>
      <p>这份报告面向「会 C 和 Linux 命令行，但没接触过 GPU 互联与集合通信」的读者。不要求你改代码，只要求读完能在大脑里放一张图：一行 <code>ncclAllReduce(...)</code>，从 CPU 下发到 GPU kernel 搬数据、再到网卡出机房，中间经过了谁的手、状态存在哪、卡在哪一环该看哪里。三层各占约 1/3：硬件（HBM/NVLink/PCIe/IB）、驱动（RM/GSP/UVM/peermem/gdrcopy）、NCCL（bootstrap/拓扑/算法/协议/proxy）。</p>
      <div class="meta-row">
        <span class="pill">NCCL <b>${esc(m.ncclVersion)}</b> · ${esc(m.ncclHead)}</span>
        <span class="pill">driver <b>${esc(m.drvVersion)}</b> · ${esc(m.drvHead)}</span>
        <span class="pill">gdrcopy <b>${esc(m.gdrHead)}</b></span>
        <span class="pill">NCCL <b>${fmt(m.ncclFiles)}</b> 文件 / <b>${fmt(m.ncclLoc)}</b> 行</span>
        <span class="pill">RM <b>${fmt(m.rmLoc)}</b> 行 · UVM <b>${fmt(m.uvmLoc)}</b> 行</span>
      </div>
    </div>

    <h3 class="sec">全景图 <span class="sub">点击任意方块，跳到讲它的那一节</span></h3>
    <div class="arch-wrap">${archSVG()}</div>
    <p class="arch-tip">绿色箭头 = 一次 AllReduce 的数据路径（02 节动画走的路线）；虚线 = 控制/观测路径。上层是用户态 NCCL，中层是内核驱动，底层是硬件。</p>
    <p class="scroll-hint">← 图可左右滑动 →</p>

    <div class="cards">
      <div class="card"><div class="n">3</div><div class="l">贯通层数</div><div class="d">硬件 / 内核驱动 / NCCL 用户态，三个仓库 + 官方硬件资料。</div></div>
      <div class="card"><div class="n">${m.stepCount}</div><div class="l">主流程步数</div><div class="d">从 ncclGetUniqueId 到 GPU kernel 归约完成，可单步回放。</div></div>
      <div class="card"><div class="n">${m.symbolCount}</div><div class="l">已校验引用</div><div class="d">每个引用指向真实文件行，构建时逐条校验。</div></div>
      <div class="card"><div class="n">${m.paramCount}</div><div class="l">策展参数</div><div class="d">按影响大/常调/易误解筛出，另有 ${m.allParamCount} 个 NCCL 参数全量表。</div></div>
    </div>

    <h3 class="sec">三层各管什么 <span class="sub">一句话分工</span></h3>
    <div class="prose">
      <ul>
        <li><b>硬件层</b>：HBM 是「仓库」，SM 是「工人」，NVLink/NVSwitch 是「楼内高速电梯」，PCIe 是「楼外公路」，IB 网卡是「跨城货运」。带宽数字见 12 节硬件事实表（全部标注官方来源）。</li>
        <li><b>驱动层</b>：<code>nvidia.ko</code>（RM 资源管家 + GSP 固件代理）管「谁能用哪块显存」；<code>nvidia-uvm.ko</code> 管「缺页了怎么搬」；<code>nvidia-peermem</code> 和 <code>gdrdrv</code> 管「让网卡/CPU 直接摸显存」。</li>
        <li><b>NCCL 层</b>：纯用户态库。先靠 TCP「婚介所」让进程互相认识（bootstrap），再探测拓扑、搜索环/树，最后把通信编译成 GPU kernel + proxy 线程的流水线。<b>它不在内核里，也不改驱动。</b></li>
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
      <p>每条结论后面跟着一个绿色小徽标，形如 <code>init.cc:1219</code>。点一下复制完整路径。行号不是手抄的：<code>tools/scan.py</code> 扫描三个仓库生成 <code>facts.json</code>，<code>tools/build_data.py</code> 装配时逐个校验，行号对不上直接构建失败。硬件规格没有源码可查，一律标「官方文档」并给出出处。</p>
      <p><b>关于「宏和条件编译」</b>：这套栈全是 C/C++，宏是重头戏——<code>NCCL_PARAM(...)</code> 展开成带缓存的 getenv 函数、<code>NV_DEFINE_REG_ENTRY(...)</code> 展开成 module_param、UVM 的 <code>uvm_va_block</code> 尺寸由宏定死 2MB——正文逐个说明实际展开，不让你对着宏名猜。</p>
    </div>

    <h3 class="sec">建议的读法</h3>
    <div class="prose">
      <ul>
        <li><b>第一遍（40 分钟）</b>：看完这页的图，走一遍 02 节 20 步动画。不要停、不要点引用，先建立「谁先后」的时间感：前 13 步铺路，后 7 步跑车。</li>
        <li><b>第二遍（按需）</b>：多机 hang → 02+04+08；带宽上不去 → 06+07+12；想理解驱动在干嘛 → 01+03+04；关心 GPU kernel 怎么写通信 → 05。</li>
        <li><b>第三遍（动手时）</b>：打开 11 节参数手册，按「易误解」筛一遍。这套栈的坑一半在参数语义：-2 不是负数配置、IB_TIMEOUT 是指数、NVLS_ENABLE=2 才是自动。</li>
      </ul>
    </div>
    <div class="pager" id="pager"></div>
    <div class="footer">数据来源：本地仓库 <code>~/git/nccl</code>（${esc(m.ncclHead)}）、<code>~/git/open-gpu-kernel-modules</code>（${esc(m.drvHead)}）、<code>~/git/gdrcopy</code>（${esc(m.gdrHead)}）。生成脚本见 <code>course/nvidia-stack/tools/</code>。</div>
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
    <svg class="arch" viewBox="0 0 920 640" role="img" aria-label="NVIDIA 全栈三层架构图">
      <defs>
        <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--line-2)"/>
        </marker>
        <marker id="ahg" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--accent)"/>
        </marker>
      </defs>

      <rect class="zone" x="20" y="26" width="880" height="212" rx="14"/>
      <text class="zone-label" x="36" y="46">用户态 · NCCL（每进程一份，无守护进程）</text>
      <rect class="zone" x="20" y="266" width="880" height="160" rx="14"/>
      <text class="zone-label" x="36" y="286">内核态 · NVIDIA 驱动模块（每节点一份）</text>
      <rect class="zone" x="20" y="454" width="880" height="164" rx="14"/>
      <text class="zone-label" x="36" y="474">硬件 · 单机 8 卡 + 网络</text>

      ${n(40, 60, 150, 60, "应用进程", "PyTorch / nccl-tests", "m2")}
      ${n(220, 60, 170, 60, "bootstrap", "TCP 环 · 两次 AllGather", "m4")}
      ${n(420, 60, 170, 60, "拓扑 + 图搜索", "XML → Ring/Tree/NVLS", "m2")}
      ${n(620, 60, 130, 60, "tuning", "算法×协议×channel", "m7")}
      ${n(780, 60, 104, 60, "enqueue", "下发 work", "m2")}

      ${n(40, 152, 190, 66, "GPU kernel", "Primitives 收发归约", "m5")}
      ${n(260, 152, 170, 66, "proxy 线程", "Service+Progress", "m5")}
      ${n(460, 152, 150, 66, "LL / LL128", "flag 内联免同步", "m6")}
      ${n(640, 152, 110, 66, "PXN", "借邻居 GPU 出网", "m6")}
      ${n(780, 152, 104, 66, "RAS/日志", "健康观测", "m8")}

      ${n(40, 300, 180, 60, "nvidia.ko · RM", "资源管家 + GSP RPC", "m1")}
      ${n(250, 300, 160, 60, "GSP 固件", "RM 跑在 GPU 上", "m4")}
      ${n(440, 300, 160, 60, "nvidia-uvm.ko", "缺页 · 2MB block", "m3")}
      ${n(630, 300, 130, 60, "nvidia-peermem", "IB 直读显存", "m6")}
      ${n(790, 300, 94, 60, "gdrdrv", "BAR1 WC 映射", "m6")}
      ${n(40, 376, 844, 34, "/dev/nvidia* ioctl · /proc/driver/nvidia · module_param(NVreg_*) · /sys", "", "m3")}

      ${n(40, 490, 170, 62, "GPU ×8", "SM + HBM3/3e", "m1")}
      ${n(240, 490, 170, 62, "NVLink + NVSwitch", "900GB/s · SHARP 在网归约", "m6")}
      ${n(440, 490, 140, 62, "PCIe Gen5", "CPU↔GPU 公路", "m1")}
      ${n(610, 490, 130, 62, "IB 网卡 ×N", "NDR/XDR · GDR", "m6")}
      ${n(770, 490, 114, 62, "CPU + DRAM", "proxy 线程在这", "m1")}
      ${n(40, 566, 844, 34, "跨机：IB/RoCE 交换机（collnet/SHARP 可选在网归约）", "", "m6")}

      <path class="arrow hot" d="M190 90 H214" marker-end="url(#ahg)"/>
      <text class="alabel" x="188" y="82">init</text>
      <path class="arrow hot" d="M390 90 H414" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M590 90 H614" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M750 90 H774" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M832 120 V 146" marker-end="url(#ahg)" stroke-dasharray="4 3"/>
      <text class="alabel" x="838" y="138">launch</text>
      <path class="arrow hot" d="M115 120 V 146" marker-end="url(#ahg)"/>
      <text class="alabel" x="121" y="138">kernel</text>
      <path class="arrow hot" d="M230 185 H254" marker-end="url(#ahg)"/>
      <text class="alabel" x="228" y="176">网络步</text>
      <path class="arrow hot" d="M135 218 V 484" marker-end="url(#ahg)"/>
      <text class="alabel" x="141" y="350">读写 HBM / NVLink</text>
      <path class="arrow hot" d="M345 218 C 345 260, 660 420, 668 484" marker-end="url(#ahg)"/>
      <text class="alabel" x="430" y="330">verbs 发送（GDR 时网卡直读显存）</text>
      <path class="arrow" d="M695 360 V 484" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="701" y="440">peer pages</text>
      <path class="arrow" d="M837 360 C 837 420, 200 430, 150 484" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="700" y="416">BAR1 映射</text>
      <path class="arrow" d="M220 330 H244" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="216" y="322">RPC</text>
      <path class="arrow" d="M305 90 C 305 130, 130 260, 130 294" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="150" y="256">ioctl（经 libcuda）</text>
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
    <h3 class="sec">时序图 <span class="sub">五个阶段的接力（简化）</span></h3>
    <div class="seq"><svg viewBox="0 0 860 340">
      ${["rank0 进程", "bootstrap root", "其他 rank", "拓扑/图搜索", "proxy 线程", "GPU kernel", "IB 网卡"].map((a, i) => {
        const x = 60 + i * 125;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="320" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M60 50 H185" marker-end="url(#ahg)"/><text x="70" y="44">1 起 root 监听</text>
      <path class="hot" d="M310 80 H185" marker-end="url(#ahg)"/><text x="200" y="74">2-3 连 root · 建 TCP 环</text>
      <path class="hot" d="M310 110 H185" marker-end="url(#ahg)"/><text x="196" y="104">4 两次 AllGather 换 peerInfo</text>
      <path class="hot" d="M60 140 H435" marker-end="url(#ahg)"/><text x="150" y="134">5-8 探测 XML → 搜环/树</text>
      <path class="hot" d="M60 170 H560" marker-end="url(#ahg)"/><text x="230" y="164">9-13 建 channel 连接（P2P/SHM/NET）</text>
      <path class="hot" d="M60 205 H685" marker-end="url(#ahg)"/><text x="300" y="199">14-16 enqueue → launch kernel + proxy op</text>
      <path class="hot" d="M685 240 H560" marker-end="url(#ahg)"/><text x="565" y="234">17-18 connFifo 槽位握手</text>
      <path class="hot" d="M560 270 H810" marker-end="url(#ahg)"/><text x="600" y="264">19 isend/irecv</text>
      <path class="hot" d="M810 300 H685" marker-end="url(#ahg)"/><text x="620" y="294">20 CQE→tail 前进→kernel 归约</text>
    </svg></div>`;
  }

  function seqSVGCore() {
    return `
    <h3 class="sec">一个 channel 的三方流水线 <span class="sub">GPU kernel ↔ connFifo ↔ proxy ↔ 网卡</span></h3>
    <div class="seq"><svg viewBox="0 0 860 250">
      ${["GPU kernel(SM)", "connFifo(8槽)", "proxy 线程", "IB 网卡", "远端 GPU"].map((a, i) => {
        const x = 80 + i * 175;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="230" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M80 55 H255" marker-end="url(#ahg)"/><text x="86" y="49">写数据进 buff，head++（等 tail 留空位）</text>
      <path class="hot" d="M430 85 H255" marker-end="url(#ahg)"/><text x="260" y="79">轮询 head：有新槽位？</text>
      <path class="hot" d="M430 115 H605" marker-end="url(#ahg)"/><text x="436" y="109">ibv_post_send（GDR：网卡直读显存）</text>
      <path class="hot" d="M605 145 H780" marker-end="url(#ahg)"/><text x="611" y="139">RDMA WRITE 到对端 buff</text>
      <path class="hot" d="M605 175 H430" marker-end="url(#ahg)"/><text x="436" y="169">poll CQ：完成事件</text>
      <path d="M430 205 H255" marker-end="url(#ah)"/><text x="260" y="199">tail++（kernel 可复用槽位）</text>
    </svg></div>`;
  }

  function seqSVGDrv() {
    return `
    <h3 class="sec">驱动侧：一次 ioctl 怎么到 GSP <span class="sub">CPU RM ↔ GPU 固件</span></h3>
    <div class="seq"><svg viewBox="0 0 860 230">
      ${["libcuda(用户态)", "nvidia.ko 入口", "OS 无关 RM", "GSP RPC 队列", "GSP 固件(GPU)"].map((a, i) => {
        const x = 80 + i * 175;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="210" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M80 55 H255" marker-end="url(#ahg)"/><text x="86" y="49">ioctl(/dev/nvidiactl, NV_ESC_RM_CONTROL)</text>
      <path class="hot" d="M255 85 H430" marker-end="url(#ahg)"/><text x="260" y="79">切独立栈 → rm_ioctl → resserv 查对象</text>
      <path class="hot" d="M430 115 H605" marker-end="url(#ahg)"/><text x="436" y="109">rpcRmApiControl_GSP 编组消息</text>
      <path class="hot" d="M605 145 H780" marker-end="url(#ahg)"/><text x="611" y="139">MCTP 消息队列发往 GPU</text>
      <path d="M780 175 H430" marker-end="url(#ah)"/><text x="470" y="169">GSP 处理完回 RPC → RM 返回用户态</text>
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
      <p>NCCL 侧 9 个（comm/channel/conn/proxy/transport），驱动侧 6 个（UVM 三件套/独立栈/RM 对象/p2p 页表）。只列与「数据怎么走」「状态存在哪」直接相关的字段（大结构体做了策展筛选）。字段名与行号由脚本从源码解析，不是手抄。</p>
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
      <h2>${D.params.length} 个值得看的参数，和 ${D.allNcclParams.length + D.allNvreg.length + D.allUvm.length} 个能查的</h2>
      <p>上方是策展表：按「影响大 / 常调 / 易误解」筛出来，横跨 NCCL 环境变量、nvidia.ko 模块参数（NVreg_*）与 nvidia-uvm.ko 模块参数。全量表（NCCL ${D.allNcclParams.length} + NVreg ${D.allNvreg.length} + UVM ${D.allUvm.length}）在 12 节，全部由脚本抓取。</p>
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

  /* ---------------- 硬件事实与全量参数 ---------------- */
  function renderAnnos() {
    $("#p12").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">HW FACTS &amp; FULL PARAMETERS</div>
      <h2>硬件事实表 + ${D.allNcclParams.length + D.allNvreg.length + D.allUvm.length} 个全量参数</h2>
      <p>硬件规格没有源码可查，全部标注官方出处（可信度=官方文档，不是源码）。参数全量表由脚本从三个仓库抓取：NCCL_PARAM/DEFINE_NCCL_PARAM 宏、NVreg 模块参数、UVM module_param。</p>
    </div>

    <h3 class="sec">硬件事实表 <span class="sub">数字都有出处，不空喊「性能高」</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>硬件</th><th>关键规格</th><th>来源</th><th>可信度</th></tr></thead>
      <tbody>${D.hwFacts.map((h) => `<tr>
        <td><b>${esc(h.k)}</b></td><td>${esc(h.v)}</td>
        <td style="font-size:12px;color:var(--ink-3)">${esc(h.src)}</td>
        <td><span class="badge b-cmt">${esc(h.c)}</span></td></tr>`).join("")}</tbody>
    </table></div>

    <h3 class="sec">NCCL 全量参数 <span class="sub">${D.allNcclParams.length} 个 · 脚本抓取 NCCL_PARAM / DEFINE_NCCL_PARAM</span></h3>
    <div class="toolbar">
      <input type="search" id="fQ" placeholder="搜索 NCCL 参数名，例如 IB / NVLS / BUFF">
      <span class="cnt" id="fCnt"></span>
    </div>
    <div id="fBody"></div>

    <h3 class="sec">getenv 直读参数 <span class="sub">${D.getenv.length} 个 · 字符串型，无 int 默认值</span></h3>
    <div class="prose"><p>这些参数不走 NCCL_PARAM 宏（多为字符串/列表型），源码里直接 <code>ncclGetEnv("...")</code> 读取。SOCKET_IFNAME、IB_HCA、ALGO、PROTO 都在此列。</p></div>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>环境变量</th><th>读取位置</th></tr></thead>
      <tbody>${D.getenv.map((g) => `<tr><td><code>${esc(g.n)}</code></td><td>${refBadge(g.loc)}</td></tr>`).join("")}</tbody>
    </table></div>

    <h3 class="sec">nvidia.ko 模块参数（NVreg_*） <span class="sub">${D.allNvreg.length} 个 · 脚本抓取 NV_DEFINE_REG_ENTRY</span></h3>
    <div class="toolbar">
      <input type="search" id="vQ" placeholder="搜索 NVreg 参数，例如 Firmware / Peer / Memory">
      <span class="cnt" id="vCnt"></span>
    </div>
    <div id="vBody"></div>

    <h3 class="sec">nvidia-uvm.ko 模块参数 <span class="sub">${D.allUvm.length} 个 · 脚本抓取 module_param</span></h3>
    <div class="toolbar">
      <input type="search" id="uQ" placeholder="搜索 UVM 参数，例如 perf / fault / hmm">
      <span class="cnt" id="uCnt"></span>
    </div>
    <div id="uBody"></div>`;
    $("#fQ").oninput = (e) => drawFlags(e.target.value.trim().toLowerCase());
    $("#vQ").oninput = (e) => drawValues(e.target.value.trim().toLowerCase());
    $("#uQ").oninput = (e) => drawUvm(e.target.value.trim().toLowerCase());
    drawFlags(""); drawValues(""); drawUvm("");
  }

  function drawFlags(q) {
    const list = D.allNcclParams.filter((f) => !q || f.n.toLowerCase().includes(q));
    $("#fCnt").textContent = `${list.length} / ${D.allNcclParams.length}`;
    const rows = list.map((f) => `<tr>
      <td><code>${esc(f.n)}</code></td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ink-3)">${esc(f.kind)}</td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ok)">${esc(f.d)}</td>
      <td>${refBadge(f.loc)}</td></tr>`).join("");
    $("#fBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>环境变量</th><th>宏</th><th>默认值表达式</th><th>定义位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="4"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>
      <p style="font-size:12px;color:var(--ink-3)">默认值 -2 是「自动」哨兵，真实默认在运行时决定（如 BUFFSIZE 实际 4MiB，见 07 节）。</p>`;
  }

  function drawValues(q) {
    const list = D.allNvreg.filter((v) => !q || v.n.toLowerCase().includes(q));
    $("#vCnt").textContent = `${list.length} / ${D.allNvreg.length}`;
    const rows = list.map((v) => `<tr>
      <td><code>NVreg_${esc(v.n)}</code></td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ok)">${esc(v.d)}</td>
      <td>${refBadge(v.loc)}</td></tr>`).join("");
    $("#vBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>模块参数</th><th>默认值</th><th>位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="3"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>`;
  }

  function drawUvm(q) {
    const list = D.allUvm.filter((v) => !q || v.n.toLowerCase().includes(q));
    $("#uCnt").textContent = `${list.length} / ${D.allUvm.length}`;
    const rows = list.map((v) => `<tr>
      <td><code>${esc(v.n)}</code></td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ok)">${esc(v.d)}</td>
      <td>${refBadge(v.loc)}</td></tr>`).join("");
    $("#uBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>模块参数</th><th>默认值</th><th>位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="3"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>`;
  }

  /* ---------------- 术语表 ---------------- */
  function renderGlossary() {
    $("#p13").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">GLOSSARY</div>
      <h2>术语表：先把词对上，再谈机制</h2>
      <p>统一「英文 → 中文 → 一句话解释」，正文用的都是这套。特别注意 channel（NCCL 软件流水）与 GPU 硬件通道、GDR 与 gdrcopy 的区别。</p>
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
        <li><code>tools/scan.py</code>：扫三个仓库产出 <code>data/facts.json</code> —— ${D.meta.symbolCount}+ 个符号行号、${D.meta.allParamCount} 个 NCCL 参数宏、${D.meta.nvregCount} 个 NVreg、${D.meta.uvmParamCount} 个 UVM 参数、${D.meta.structCount} 个结构体字段表、getenv 直读点。</li>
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