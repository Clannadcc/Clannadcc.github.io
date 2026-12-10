/* ============================================================
   智算组网全景课 · 渲染与交互
   数据全部来自 assets/data.js（由 tools/build_data.py 生成，
   行号经 refs.py 构建期校验）
   ============================================================ */
(function () {
  const D = window.ZSNET;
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
  const NOTE_LABEL = { src: "源码明确", comment: "注释/文档原话", infer: "推断", warn: "注意" };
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
    { id: "m1", idx: "01", nav: "整体架构：三层带宽", group: "分层" },
    { id: "m2", idx: "02", nav: "主流程：18 步接力", group: null },
    { id: "m3", idx: "03", nav: "拓扑与配置存储层", group: null },
    { id: "m4", idx: "04", nav: "协议栈：TCP·verbs·三网", group: "深入" },
    { id: "m5", idx: "05", nav: "执行引擎：图搜索", group: null },
    { id: "m6", idx: "06", nav: "高性能路径四件套", group: null },
    { id: "m7", idx: "07", nav: "资源控制与配额", group: null },
    { id: "m8", idx: "08", nav: "运维与排障", group: null },
    { id: "m9", idx: "09", nav: "构建与验证", group: null },
    { id: "p10", idx: "10", nav: "拓扑浏览器 + 结构体", group: "工具" },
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
    const saved = qp || localStorage.getItem("zsnet-theme");
    const dark = qp ? qp === "dark" : saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    updateThemeBtn();
    $("#themeBtn").onclick = () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("zsnet-theme", next);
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
        智算中心 · 硬件方案 → 组网拓扑 → NCCL 选路 · 源码导读
      </div>
      <h2>8 卡服务器怎么拼成万卡集群？<br>三张网、两种拓扑、一套把硬件「编译」成通信方案的源码</h2>
      <p>这份报告面向「会 C 和 Linux 命令行，但没接触过智算组网、RDMA、集合通信拓扑」的读者。不要求改源码，只要求读完脑子里有一张图：一台 DGX 的 8 张卡怎么经 NVLink 抱成团，8 张 IB 网卡怎么按 rail 对齐接上 leaf 交换机，NCCL 又怎么在初始化时把这一切「编译」成 Ring/Tree——以及华为 CloudMatrix384 为什么走了另一条全光超节点的路。</p>
      <div class="meta-row">
        <span class="pill">NCCL <b>${esc(m.version)}</b> · ${esc(m.head)}</span>
        <span class="pill">src <b>${fmt(m.srcFiles)}</b> 文件 / <b>${fmt(m.srcLoc)}</b> 行</span>
        <span class="pill">graph/ <b>${m.graphFiles}</b> 文件 / <b>${fmt(m.graphLoc)}</b> 行</span>
        <span class="pill">硬件规格 <b>${m.hwCount}</b> 条（官方出处）</span>
      </div>
    </div>

    <h3 class="sec">全景图 <span class="sub">点击任意方块，跳到讲它的那一节</span></h3>
    <div class="arch-wrap">${archSVG()}</div>
    <p class="arch-tip">青色实线 = 一次跨机 AllReduce 的数据路径（02 节动画走的路线）；灰色虚线 = 控制/管理路径。上层软件选路，中层三张网，底层硬件方案。</p>
    <p class="scroll-hint">← 图可左右滑动 →</p>

    <div class="cards">
      <div class="card"><div class="n">3</div><div class="l">硬件方案对比</div><div class="d">DGX SuperPOD（IB rail）/ GB200 NVL72（机柜 NVLink）/ CloudMatrix384（全光超节点），12 节有规格与出处。</div></div>
      <div class="card"><div class="n">${m.stepCount}</div><div class="l">主流程步数</div><div class="d">从 TCP 握手到 rail 上的 RDMA，可单步回放、切快慢路径。</div></div>
      <div class="card"><div class="n">${m.symbolCount}</div><div class="l">已校验引用</div><div class="d">每个引用指向真实文件行，构建时逐条校验，对不上直接失败。</div></div>
      <div class="card"><div class="n">${m.paramCount}</div><div class="l">策展参数</div><div class="d">按影响大/常调/易误解筛出，另有 ${m.allParamCount} 个全量参数 + ${m.getenvCount} 个 getenv 直读。</div></div>
    </div>

    <h3 class="sec">三种硬件方案，一句话分工 <span class="sub">详见 12 节硬件事实表</span></h3>
    <div class="scheme-grid">
      <div class="scheme">
        <h4>NVIDIA DGX SuperPOD</h4>
        <div class="tagline">scale-out 路线 · IB rail-optimized</div>
        <ul>
          <li>积木：DGX H100（8 GPU + 8×NDR400 网卡）</li>
          <li>SU=32 节点挂 8 台 leaf（每 rail 一台）</li>
          <li>4 SU 经 spine 互联 = 127 节点 1016 GPU</li>
          <li>计算/存储/带内/带外四网分离</li>
        </ul>
        <div class="src">NVIDIA DGX SuperPOD H100 参考架构（官方）</div>
      </div>
      <div class="scheme">
        <h4>NVIDIA GB200 NVL72</h4>
        <div class="tagline">scale-up 优先 · 机柜即一台机器</div>
        <ul>
          <li>单机柜 72 B200 + 36 Grace，NVLink5 全互联</li>
          <li>机柜内铜缆背板，每卡 1.8TB/s 双向</li>
          <li>72 卡逻辑上像 1 张超大 GPU</li>
          <li>跨机柜仍走 IB/RoCE（NVL72 之间）</li>
        </ul>
        <div class="src">NVIDIA GB200 NVL72 公开资料</div>
      </div>
      <div class="scheme">
        <h4>华为 CloudMatrix384</h4>
        <div class="tagline">系统工程路线 · 全光超节点</div>
        <ul>
          <li>384 昇腾 910 + 192 鲲鹏，16 柜全光互联</li>
          <li>灵衢 UnifiedBus：D2D 784GB/s，48TB 统一编址</li>
          <li>307.2 PFLOPS@FP16，总线 1:1 无收敛</li>
          <li>代价：~6912 光模块、~560kW（第三方测算）</li>
        </ul>
        <div class="src">华为昇腾硬件彩页（官方）+ SemiAnalysis（测算）</div>
      </div>
    </div>

    <h3 class="sec">读法建议 <span class="sub">先建立心智模型，再看代码细节</span></h3>
    <div class="prose">
      <ul>
        <li><b>第一遍</b>：01 全景 → 02 动画走一遍「快速路径」→ 10 拓扑浏览器点四个 tab。目标是记住「机内 NVLink / 跨机 rail / 三网分离」三个词。</li>
        <li><b>第二遍</b>：02 动画走「完整路径」，每步点开源码引用；04 协议栈 + 06 高性能路径对照读。</li>
        <li><b>当手册用</b>：11 参数手册（可搜索/筛选/排序）、12 硬件事实与全量参数、13 术语表、14 自检清单。</li>
      </ul>
    </div>

    <h3 class="sec">三种可信度，全文都标了 <span class="sub">不许编造</span></h3>
    <div class="legend">
      <span><span class="badge b-src">源码明确</span> 能指到具体代码行</span>
      <span><span class="badge b-cmt">注释/文档原话</span> 作者写下的意图（引原话）</span>
      <span><span class="badge b-inf">推断</span> 结构合理但源码未明说</span>
      <span><span class="badge b-unk">未确认</span> 没找到证据，不编</span>
    </div>
    <div class="prose"><p>硬件规格没有源码可查，一律标官方出处（12 节）；第三方测算（如 CloudMatrix 功耗）单独标注。42 条结论级说法在 14 节自检清单里可逐条去核。</p></div>
    <div class="pager" id="pager"></div>`;
  }

  /* ---------------- 全景架构图 ---------------- */
  function archSVG() {
    const N = (x, y, w, h, t, s, target) => `
      <g class="node" data-target="${target}" transform="translate(${x},${y})">
        <rect width="${w}" height="${h}" rx="9"></rect>
        <text x="${w / 2}" y="${h / 2 - 3}" text-anchor="middle">${t}</text>
        <text class="sub" x="${w / 2}" y="${h / 2 + 13}" text-anchor="middle">${s}</text>
      </g>`;
    return `
    <svg class="arch" viewBox="0 0 880 560">
      <defs>
        <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="var(--line-2)"/></marker>
        <marker id="ahg" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="var(--accent)"/></marker>
      </defs>

      <rect class="zone" x="14" y="14" width="852" height="120" rx="12"/>
      <text class="zone-label" x="28" y="36">软件层 · NCCL 把硬件编译成通信方案（用户态）</text>
      ${N(30, 48, 150, 62, "bootstrap TCP", "认识彼此·换名片", "m2")}
      ${N(200, 48, 150, 62, "拓扑探测/融合", "/sys → XML → 图", "m3")}
      ${N(370, 48, 150, 62, "paths 距离矩阵", "NVL/PIX/PXB/PHB/SYS", "m3")}
      ${N(540, 48, 150, 62, "图搜索", "Ring/Tree/NVLS", "m5")}
      ${N(710, 48, 140, 62, "传输选择", "P2P→SHM→NET", "m4")}

      <rect class="zone" x="14" y="152" width="852" height="150" rx="12"/>
      <text class="zone-label" x="28" y="174">网络层 · 三张网各司其职</text>
      ${N(30, 188, 250, 96, "计算网（IB / RoCE）", "rail-optimized · leaf→spine · 无损", "m6")}
      ${N(310, 188, 250, 96, "存储网（独立 IB）", "checkpoint/数据集 · >40GB/s/节点", "m4")}
      ${N(590, 188, 260, 96, "管理网（以太网）", "带内 100GbE + 带外 1GbE BMC", "m4")}

      <rect class="zone" x="14" y="320" width="852" height="222" rx="12"/>
      <text class="zone-label" x="28" y="342">硬件层 · 节点内 scale-up 域</text>
      ${N(30, 356, 180, 76, "GPU×8 (HBM)", "H100 80GB · 3.35TB/s", "m1")}
      ${N(230, 356, 170, 76, "NVLink+NVSwitch", "每卡 900GB/s 双向", "m1")}
      ${N(420, 356, 150, 76, "PCIe Gen5", "CPU/NUMA · ~64GB/s", "m3")}
      ${N(590, 356, 260, 76, "IB 网卡×8 (ConnectX-7)", "NDR 400Gb/s · GDR 直读显存", "m6")}
      ${N(30, 452, 390, 72, "PXN：借邻居 GPU 出网", "跨 rail 流量机内 NVLink 消化", "m6")}
      ${N(440, 452, 410, 72, "在网归约：NVLS / SHARP", "交换芯片替 GPU 算加法", "m6")}

      <path class="arrow hot" d="M105 110 V188" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M275 110 V145 H155 V188" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M615 110 V145 H155 V188" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M780 110 V145 H155 V188" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M155 284 V356" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M120 356 V336 H315 V356" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M400 394 H420" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M570 394 H590" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M720 356 V300 H280 V284" marker-end="url(#ahg)"/>
      <path class="arrow" d="M720 284 V320" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="470" y="310">数据面：HBM→NVLink→PCIe→网卡→rail</text>
      <text class="alabel" x="60" y="140">控制面（TCP，KB 级）</text>
    </svg>`;
  }

  document.addEventListener("click", (e) => {
    const n = e.target.closest(".arch .node");
    if (!n) return;
    $$(".arch .node").forEach((x) => x.classList.toggle("sel", x === n));
    location.hash = n.dataset.target;
  });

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
      ${m.id === "m6" ? seqSVGRail() : ""}
      ${m.id === "m5" ? seqSVGSearch() : ""}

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

  /* ---------------- 时序图 ---------------- */
  function seqSVG() {
    return `
    <h3 class="sec">时序图 <span class="sub">六个阶段的接力（简化）</span></h3>
    <div class="seq"><svg viewBox="0 0 860 330">
      ${["rank0 进程", "bootstrap TCP", "拓扑/融合", "图搜索", "IB QP/proxy", "GPU kernel", "rail 交换机"].map((a, i) => {
        const x = 60 + i * 125;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="310" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M60 50 H185" marker-end="url(#ahg)"/><text x="70" y="44">1 起 root · 建 TCP 环</text>
      <path class="hot" d="M310 80 H185" marker-end="url(#ahg)"/><text x="196" y="74">2 AllGather 换 peerInfo</text>
      <path class="hot" d="M60 110 H310" marker-end="url(#ahg)"/><text x="90" y="104">3-4 /sys 探测 → XML 融合</text>
      <path class="hot" d="M310 140 H435" marker-end="url(#ahg)"/><text x="316" y="134">5-7 距离矩阵·PXN·GDR</text>
      <path class="hot" d="M435 170 H435" marker-end="url(#ahg)"/><text x="356" y="164">8-10 搜 Ring/Tree（rail 约束）</text>
      <path class="hot" d="M435 200 H560" marker-end="url(#ahg)"/><text x="440" y="194">11-12 缝合全局环 · 建 RC QP</text>
      <path class="hot" d="M60 235 H685" marker-end="url(#ahg)"/><text x="280" y="229">13-14 enqueue → 机内 ReduceScatter</text>
      <path class="hot" d="M560 265 H810" marker-end="url(#ahg)"/><text x="580" y="259">15-16 RDMA WRITE 沿 rail · CQE</text>
      <path class="hot" d="M685 295 H560" marker-end="url(#ahg)"/><text x="565" y="289">17-18 机内 AllGather → 返回</text>
    </svg></div>`;
  }

  function seqSVGRail() {
    return `
    <h3 class="sec">rail 对齐 vs 跨 rail <span class="sub">同 rail 一跳，跨 rail 上 spine（或 PXN 机内消化）</span></h3>
    <div class="seq"><svg viewBox="0 0 860 260">
      ${["A机 GPU0", "A机 NIC0", "leaf rail0", "B机 NIC0", "B机 GPU0", "spine"].map((a, i) => {
        const x = 70 + i * 150;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="240" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M70 60 H220" marker-end="url(#ahg)"/><text x="80" y="54">PCIe（GDR 直读显存）</text>
      <path class="hot" d="M220 95 H370" marker-end="url(#ahg)"/><text x="230" y="89">同 rail 上行</text>
      <path class="hot" d="M370 130 H520" marker-end="url(#ahg)"/><text x="380" y="124">同 rail 下行（一跳直达）</text>
      <path class="hot" d="M520 165 H670" marker-end="url(#ahg)"/><text x="530" y="159">PCIe 写入 B机 GPU0</text>
      <path d="M370 200 H820" marker-end="url(#ah)" stroke-dasharray="4 3"/><text x="420" y="194">跨 rail 流量才上 spine（CROSS_NIC=0 时被搜索拒绝）</text>
      <text x="70" y="230">PXN 替代方案：A机 GPU0 →NVLink→ A机 GPU6 →NIC6（rail6），跨 rail 在机内消化</text>
    </svg></div>`;
  }

  function seqSVGSearch() {
    return `
    <h3 class="sec">搜索的一次尝试与回溯 <span class="sub">followPath 扣带宽，走不通就还回去</span></h3>
    <div class="seq"><svg viewBox="0 0 860 250">
      ${["ncclTopoCompute", "SearchRecGpu", "followPath", "SearchRecNet", "CheckNet"].map((a, i) => {
        const x = 90 + i * 170;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="230" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M90 55 H260" marker-end="url(#ahg)"/><text x="96" y="49">选带宽档 48.0，开始递归</text>
      <path class="hot" d="M260 85 H430" marker-end="url(#ahg)"/><text x="266" y="79">走 GPU→GPU，扣链路带宽</text>
      <path class="hot" d="M260 115 H600" marker-end="url(#ahg)"/><text x="300" y="109">step==backToNet：找出口 NIC</text>
      <path class="hot" d="M600 145 H770" marker-end="url(#ahg)"/><text x="606" y="139">railId/planeId 配对检查</text>
      <path d="M770 175 H430" marker-end="url(#ah)" stroke-dasharray="4 3"/><text x="470" y="169">不合法 → 回溯，-bw 恢复带宽</text>
      <path d="M430 205 H90" marker-end="url(#ah)" stroke-dasharray="4 3"/><text x="150" y="199">预算耗尽 → 降档/放宽距离/重试 crossNic</text>
    </svg></div>`;
  }

  /* ---------------- 18 步动画 ---------------- */
  function flowAnimHTML() {
    return `
    <h3 class="sec">分步动画 <span class="sub">${D.meta.stepCount} steps · 可单步 / 自动 / 切快慢路径</span></h3>
    <div class="anim" id="anim">
      <div class="anim-head">
        <div class="t">第 <b id="aCur">1</b> / ${D.meta.stepCount} 步 · <span id="aPhase">引导</span></div>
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
      <p style="font-size:12px;color:var(--ink-3);margin:8px 0 0">「快速路径」= 跳过/合并纯编排步骤，只看有组网决策的关键步；灰色圆点是被跳过的步骤。前 12 步（引导/拓扑/搜索/建链）每个 communicator 只走一次，后 6 步每次集合通信都走。</p>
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

  /* ---------------- 拓扑浏览器 ---------------- */
  const TOPO_TABS = [
    { id: "node", name: "单机 8 卡（scale-up 域）" },
    { id: "rail", name: "Rail-optimized 计算网" },
    { id: "fattree", name: "全互联胖树（对比）" },
    { id: "three", name: "三网分离全景" },
    { id: "cm", name: "CloudMatrix384 超节点" },
  ];
  let topoSel = "rail";

  function topoSVG(id) {
    if (id === "node") {
      const gpus = Array.from({ length: 8 }, (_, i) => {
        const x = 40 + (i % 4) * 200, y = 60 + Math.floor(i / 4) * 150;
        return `<rect class="tbox" x="${x}" y="${y}" width="150" height="64" rx="8"/>
          <text class="tlabel" x="${x + 75}" y="${y + 26}" text-anchor="middle">GPU${i} · HBM 80GB</text>
          <text class="tsub" x="${x + 75}" y="${y + 44}" text-anchor="middle">NVLink4 900GB/s 双向</text>`;
      }).join("");
      const nics = Array.from({ length: 4 }, (_, i) => {
        const x = 40 + i * 200;
        return `<rect class="tbox" x="${x}" y="330" width="150" height="52" rx="8"/>
          <text class="tlabel" x="${x + 75}" y="${352}" text-anchor="middle">NIC${i} (CX-7)</text>
          <text class="tsub" x="${x + 75}" y="${368}" text-anchor="middle">NDR 400Gb/s · rail${i}</text>
          <line class="tline hot" x1="${x + 75}" y1="274" x2="${x + 75}" y2="330"/>`;
      }).join("");
      return `<svg viewBox="0 0 880 420">
        <rect class="tbox hot" x="30" y="140" width="790" height="52" rx="10"/>
        <text class="tlabel" x="425" y="162" text-anchor="middle">NVSwitch ×4（全互联，任意两卡 900GB/s）</text>
        <text class="tsub" x="425" y="180" text-anchor="middle">Hopper 起支持 NVLS 在网归约</text>
        ${gpus}${nics}
        <line class="tline" x1="115" y1="124" x2="115" y2="140"/><line class="tline" x1="315" y1="124" x2="315" y2="140"/>
        <line class="tline" x1="515" y1="124" x2="515" y2="140"/><line class="tline" x1="715" y1="124" x2="715" y2="140"/>
        <line class="tline" x1="115" y1="192" x2="115" y2="210"/><line class="tline" x1="315" y1="192" x2="315" y2="210"/>
        <line class="tline" x1="515" y1="192" x2="515" y2="210"/><line class="tline" x1="715" y1="192" x2="715" y2="210"/>
        <text class="tsub" x="425" y="408" text-anchor="middle">示意：每 2 GPU 共享 1 PCIe switch 下挂 NIC（GDR 距离=PXB）；DGX H100 实际 8 口计算网卡，此处画 4 组示意</text>
      </svg>`;
    }
    if (id === "rail") {
      const leaves = Array.from({ length: 4 }, (_, r) => {
        const x = 60 + r * 200;
        const links = Array.from({ length: 4 }, (_, n) => {
          const nx = 60 + n * 200 + 75;
          return `<line class="tline ${n === r ? "hot" : "dim"}" x1="${x + 75}" y1="150" x2="${nx}" y2="230"/>`;
        }).join("");
        return `<rect class="tbox hot" x="${x}" y="98" width="150" height="52" rx="8"/>
          <text class="tlabel" x="${x + 75}" y="120" text-anchor="middle">leaf rail${r}</text>
          <text class="tsub" x="${x + 75}" y="138" text-anchor="middle">QM9700 NDR · 32 节点</text>${links}`;
      }).join("");
      const nodes = Array.from({ length: 4 }, (_, n) => {
        const x = 60 + n * 200;
        return `<rect class="tbox" x="${x}" y="230" width="150" height="64" rx="8"/>
          <text class="tlabel" x="${x + 75}" y="254" text-anchor="middle">节点${n}（8 GPU）</text>
          <text class="tsub" x="${x + 75}" y="272" text-anchor="middle">NIC0..3 → rail0..3</text>`;
      }).join("");
      return `<svg viewBox="0 0 880 360">
        <rect class="tbox" x="230" y="20" width="420" height="44" rx="8"/>
        <text class="tlabel" x="440" y="40" text-anchor="middle">spine（跨 rail / 跨 SU 才走）</text>
        <text class="tsub" x="440" y="56" text-anchor="middle">4 SU 时 16 台 spine</text>
        ${Array.from({ length: 4 }, (_, r) => `<line class="tline dim" x1="${60 + r * 200 + 75}" y1="98" x2="440" y2="64"/>`).join("")}
        ${leaves}${nodes}
        <text class="tsub" x="440" y="330" text-anchor="middle">青色实线 = 同 rail 一跳直达（GPUk↔GPUk）；虚线 = 其余 rail 的连接（每节点 4/8 张卡各接一台 leaf）</text>
      </svg>`;
    }
    if (id === "fattree") {
      const leaves = Array.from({ length: 4 }, (_, r) => {
        const x = 60 + r * 200;
        const links = Array.from({ length: 4 }, (_, n) => {
          const nx = 60 + n * 200 + 75;
          return `<line class="tline hot" x1="${x + 75}" y1="150" x2="${nx}" y2="230"/>`;
        }).join("");
        return `<rect class="tbox" x="${x}" y="98" width="150" height="52" rx="8"/>
          <text class="tlabel" x="${x + 75}" y="120" text-anchor="middle">leaf ${r}</text>
          <text class="tsub" x="${x + 75}" y="138" text-anchor="middle">所有 NIC 混接</text>${links}`;
      }).join("");
      const nodes = Array.from({ length: 4 }, (_, n) => {
        const x = 60 + n * 200;
        return `<rect class="tbox" x="${x}" y="230" width="150" height="64" rx="8"/>
          <text class="tlabel" x="${x + 75}" y="254" text-anchor="middle">节点${n}（8 GPU）</text>
          <text class="tsub" x="${x + 75}" y="272" text-anchor="middle">NIC 任意接 leaf</text>`;
      }).join("");
      return `<svg viewBox="0 0 880 360">
        <rect class="tbox hot" x="230" y="20" width="420" height="44" rx="8"/>
        <text class="tlabel" x="440" y="40" text-anchor="middle">spine（1:1 无收敛，任意对不抢路）</text>
        <text class="tsub" x="440" y="56" text-anchor="middle">All-to-all（EP/TP 跨机）友好</text>
        ${Array.from({ length: 4 }, (_, r) => `<line class="tline hot" x1="${60 + r * 200 + 75}" y1="98" x2="440" y2="64"/>`).join("")}
        ${leaves}${nodes}
        <text class="tsub" x="440" y="330" text-anchor="middle">对比 rail 图：这里每节点到每台 leaf 都有线（全互联），交换机/线缆更多；NCCL 侧对应 CROSS_NIC=1</text>
      </svg>`;
    }
    if (id === "three") {
      return `<svg viewBox="0 0 880 400">
        <rect class="tbox hot" x="40" y="30" width="250" height="80" rx="10"/>
        <text class="tlabel" x="165" y="58" text-anchor="middle">计算网 · IB NDR</text>
        <text class="tsub" x="165" y="76" text-anchor="middle">梯度 AllReduce · rail 胖树</text>
        <text class="tsub" x="165" y="92" text-anchor="middle">8×400Gb/s/节点</text>
        <rect class="tbox" x="320" y="30" width="250" height="80" rx="10"/>
        <text class="tlabel" x="445" y="58" text-anchor="middle">存储网 · 独立 IB</text>
        <text class="tsub" x="445" y="76" text-anchor="middle">checkpoint/数据集 · >40GB/s</text>
        <text class="tsub" x="445" y="92" text-anchor="middle">节点侧 ~4:3 超额认购</text>
        <rect class="tbox" x="600" y="30" width="240" height="80" rx="10"/>
        <text class="tlabel" x="720" y="58" text-anchor="middle">管理网 · 以太网</text>
        <text class="tsub" x="720" y="76" text-anchor="middle">带内 100GbE：Slurm/挂载</text>
        <text class="tsub" x="720" y="92" text-anchor="middle">带外 1GbE：BMC/PDU</text>
        ${Array.from({ length: 3 }, (_, n) => {
          const x = 120 + n * 260;
          return `<rect class="tbox" x="${x}" y="250" width="200" height="70" rx="10"/>
            <text class="tlabel" x="${x + 100}" y="278" text-anchor="middle">DGX 节点${n}</text>
            <text class="tsub" x="${x + 100}" y="296" text-anchor="middle">8 GPU + 8 计算口 + 2 存储/管理口</text>
            <line class="tline hot" x1="${x + 40}" y1="250" x2="165" y2="110"/>
            <line class="tline" x1="${x + 100}" y1="250" x2="445" y2="110"/>
            <line class="tline dim" x1="${x + 160}" y1="250" x2="720" y2="110"/>`;
        }).join("")}
        <text class="tsub" x="440" y="360" text-anchor="middle">三网物理分离：货运（计算）、仓库（存储）、物业（管理）互不抢道 · SuperPOD 另配 UFM 管理 IB fabric</text>
      </svg>`;
    }
    // cm
    const cabinets = Array.from({ length: 12 }, (_, i) => {
      const x = 40 + (i % 6) * 135, y = 210 + Math.floor(i / 6) * 80;
      return `<rect class="tbox" x="${x}" y="${y}" width="120" height="60" rx="8"/>
        <text class="tlabel" x="${x + 60}" y="${y + 24}" text-anchor="middle">计算柜${i}</text>
        <text class="tsub" x="${x + 60}" y="${y + 42}" text-anchor="middle">32 昇腾 + 16 鲲鹏</text>`;
    }).join("");
    const busCabs = Array.from({ length: 4 }, (_, i) => {
      const x = 120 + i * 180;
      return `<rect class="tbox hot" x="${x}" y="60" width="150" height="64" rx="8"/>
        <text class="tlabel" x="${x + 75}" y="84" text-anchor="middle">总线柜${i}</text>
        <text class="tsub" x="${x + 75}" y="102" text-anchor="middle">7 交换平面×16 芯片</text>
        <line class="tline hot" x1="${x + 75}" y1="124" x2="${x + 75}" y2="180"/>`;
    }).join("");
    return `<svg viewBox="0 0 880 400">
      <rect class="tbox" x="40" y="180" width="800" height="24" rx="6"/>
      <text class="tsub" x="440" y="196" text-anchor="middle">灵衢 UnifiedBus 全光互联 · D2D 双向 784GB/s · 48TB 片上内存统一编址 · 1:1 无收敛</text>
      ${busCabs}${cabinets}
      <text class="tsub" x="440" y="382" text-anchor="middle">12 计算柜（384 NPU）+ 4 总线柜 · 每节点 7 颗一级交换芯片 · ~6912 个 400G 光模块（SemiAnalysis 测算）· 计算柜液冷</text>
    </svg>`;
  }

  const TOPO_NOTES = {
    node: "机内是 scale-up 域：NVSwitch 让 8 卡全互联（900GB/s 双向/卡），PCIe switch 把 GPU 和 NIC 放在同一 subtree（GDR 距离=PXB 的物理基础）。NCCL 的 paths 矩阵在这一层算出 NVL/PIX/PXB。",
    rail: "rail-optimized：每机第 k 张网卡接第 k 台 leaf，同号卡跨机通信一跳直达。NCCL 源码落点：railId 由网卡 guid 哈希（topo.cc ncclTopoGetNetDevKey），CheckNet 在 CROSS_NIC=0 时强制 railId 相同（search.cc）。SuperPOD 一个 SU=32 节点挂 8 台 leaf（每 rail 一台），4 SU 经 16 台 spine 互联。",
    fattree: "全互联胖树：任意 GPU 对都有无阻塞路径，适合 EP/TP 等 all-to-all 流量；代价是交换机与线缆更贵。NCCL 侧对应 CROSS_NIC=1（允许跨 NIC 配对）。行业里 MoE 集群开始给 EP 单独配这种网（推断，见自检清单）。",
    three: "三网分离是 SuperPOD 参考架构的明确设计：计算网（IB rail 胖树）、存储网（独立 IB，节点 I/O >40GB/s）、带内管理（100GbE）+带外管理（1GbE BMC）。bootstrap TCP 走管理网，梯度走计算网，checkpoint 走存储网——三种流量互不抢道。",
    cm: "CloudMatrix384 走的是另一条路：不追求单芯片最强，而是把 384 颗昇腾用全光总线拼成「一台大计算机」——内存统一编址、任意两卡 D2D 直连。与 NVL72 的铜缆机柜方案相比，规模更大（16 柜 vs 1 柜）但光模块与功耗代价更高（第三方测算 ~560kW）。规格出处见 12 节。",
  };

  function renderTopo() {
    const host = $("#p10");
    host.innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">TOPOLOGY &amp; DATA STRUCTURES</div>
      <h2>拓扑浏览器 + ${D.structs.length} 个结构体</h2>
      <p>上半部分：五种组网形态的可点切换示意图（单机/rail/胖树/三网/超节点）。下半部分：NCCL 装下这些拓扑的 8 个结构体，字段名与行号由脚本从源码解析，不是手抄。</p>
    </div>
    <div class="topo-tabs" id="topoTabs">${TOPO_TABS.map((t) => `<button data-id="${t.id}" class="${t.id === topoSel ? "on" : ""}">${t.name}</button>`).join("")}</div>
    <div class="topo-wrap" id="topoBody"></div>
    <div class="topo-note" id="topoNote"></div>

    <h3 class="sec">结构体浏览器 <span class="sub">字段表脚本生成 · 注释列为源码原话</span></h3>
    <div class="split">
      <div class="tlist" id="sList"></div>
      <div>
        <div class="toolbar"><input type="search" id="sQ" placeholder="在字段名与类型里搜索，例如 railId / paths / inter"></div>
        <div id="sBody"></div>
      </div>
    </div>
    <div class="pager" id="pager-p10"></div>`;
    $("#topoTabs").onclick = (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      topoSel = b.dataset.id;
      $$("#topoTabs button").forEach((x) => x.classList.toggle("on", x === b));
      drawTopo();
    };
    drawTopo();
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
    fillPager($("#pager-p10"), "p10");
  }

  function drawTopo() {
    $("#topoBody").innerHTML = topoSVG(topoSel);
    $("#topoNote").innerHTML = TOPO_NOTES[topoSel];
  }

  /* ---------------- 结构体 ---------------- */
  const st = { sel: 0, q: "" };
  function drawStruct() {
    const s = D.structs[st.sel];
    if (!s) return;
    const q = st.q;
    const rows = s.fields.filter((f) => !q || f.name.toLowerCase().includes(q) || f.type.toLowerCase().includes(q));
    $("#sBody").innerHTML = `
      <div class="pcard">
        <div class="top"><span class="nm">struct ${esc(s.type)}</span><span class="cp">${refBadge("nccl/" + s.loc)}</span></div>
        <div class="x">${s.note}</div>
      </div>
      <div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>字段</th><th>类型</th><th>注释 / 说明</th><th>行号</th></tr></thead>
        <tbody>${rows.map((f) =>
          `<tr><td><code>${esc(f.name)}</code></td><td style="font-family:var(--mono);font-size:11.8px">${esc(f.type)}</td><td style="font-size:12.2px;color:var(--ink-2)">${esc(f.comment || "")}</td><td>${refBadge("nccl/" + s.loc.split(":")[0] + ":" + f.line)}</td></tr>`
        ).join("") || `<tr><td colspan="4"><div class="empty">没有匹配的字段</div></td></tr>`}</tbody>
      </table></div>
      <p style="font-size:12.4px;color:var(--ink-3)">共 ${s.fields.length} 个字段（匿名 union/struct 以成员名收录），按源码顺序。注释列为源码原话。点行号复制路径。</p>`;
  }

  /* ---------------- 参数手册 ---------------- */
  const ps = { q: "", c: "all", trap: false, sort: "impact" };
  function renderParams() {
    const comps = ["all", ...new Set(D.params.map((p) => p.c))];
    $("#p11").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">PARAMETERS</div>
      <h2>${D.params.length} 个值得看的参数，和 ${D.allNcclParams.length + D.getenv.length} 个能查的</h2>
      <p>策展表按「影响大 / 常调 / 易误解」筛出，聚焦组网：拓扑/rail、网卡选择、GDR/PXN、QoS、可靠性、排障。全量表（${D.allNcclParams.length} 个宏参数 + ${D.getenv.length} 个 getenv 直读）在 12 节，全部由脚本抓取。</p>
    </div>

    <h3 class="sec">筛选标准 <span class="sub">为什么是这些，不是全部</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>标准</th><th>含义</th></tr></thead>
      <tbody>${D.criteria.map((c) => `<tr><td>${c.k}</td><td>${c.x}</td></tr>`).join("")}</tbody>
    </table></div>

    <div class="toolbar">
      <input type="search" id="pQ" placeholder="搜索参数名或说明，例如 CROSS_NIC / GDR / rail">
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
    <div id="pBody"></div>
    <div class="pager" id="pager-p11"></div>`;

    $("#pQ").oninput = (e) => { ps.q = e.target.value.trim().toLowerCase(); drawParams(); };
    $("#pC").onchange = (e) => { ps.c = e.target.value; drawParams(); };
    $("#pS").onchange = (e) => { ps.sort = e.target.value; drawParams(); };
    $("#pTrap").onclick = () => {
      ps.trap = !ps.trap;
      $("#pTrap").classList.toggle("on", ps.trap);
      drawParams();
    };
    drawParams();
    fillPager($("#pager-p11"), "p11");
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
  function renderFacts() {
    $("#p12").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">HW FACTS &amp; FULL PARAMETERS</div>
      <h2>硬件事实表 + ${D.allNcclParams.length + D.getenv.length} 个全量参数 + 源码常量</h2>
      <p>硬件规格没有源码可查，全部标注出处（官方文档 / 第三方测算分开标）。参数与常量表由脚本从 nccl 仓库抓取：NCCL_PARAM/DEFINE_NCCL_PARAM 宏、getenv 直读、PATH/LINK 宏、带宽常量、搜索档位数组。</p>
    </div>

    <h3 class="sec">硬件事实表 <span class="sub">数字都有出处，不空喊「性能高」</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>硬件/方案</th><th>关键规格</th><th>来源</th><th>可信度</th></tr></thead>
      <tbody>${D.hwFacts.map((h) => `<tr>
        <td><b>${esc(h.k)}</b></td><td>${esc(h.v)}</td>
        <td style="font-size:12px;color:var(--ink-3)">${esc(h.src)}</td>
        <td><span class="badge ${h.c === "第三方测算" ? "b-inf" : h.c === "源码明确" ? "b-src" : "b-cmt"}">${esc(h.c)}</span></td></tr>`).join("")}</tbody>
    </table></div>

    <h3 class="sec">PATH 距离等级宏 <span class="sub">脚本抓取 · 注释为源码原话</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>宏</th><th>值</th><th>注释原文</th><th>位置</th></tr></thead>
      <tbody>${D.pathMacros.map((p) => `<tr>
        <td><code>${esc(p.name)}</code></td><td style="font-family:var(--mono)">${esc(p.val)}</td>
        <td style="font-size:12.2px">${esc(p.comment || "—")}</td><td>${refBadge("nccl/" + p.loc)}</td></tr>`).join("")}</tbody>
    </table></div>

    <h3 class="sec">带宽建模常量 <span class="sub">GB/s · NCCL 内部估速口径</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>常量</th><th>值</th><th>注释</th><th>位置</th></tr></thead>
      <tbody>${D.bwConsts.map((b) => `<tr>
        <td><code>${esc(b.name)}</code></td><td style="font-family:var(--mono);color:var(--ok)">${esc(b.val)}</td>
        <td style="font-size:12.2px">${esc(b.comment || "—")}</td><td>${refBadge("nccl/" + b.loc)}</td></tr>`).join("")}</tbody>
    </table></div>

    <h3 class="sec">搜索带宽档位数组 <span class="sub">从高到低试 · 跨机/机内 × 架构</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>数组</th><th>档位（GB/s）</th><th>位置</th></tr></thead>
      <tbody>${D.speedArrays.map((a) => `<tr>
        <td><code>${esc(a.name)}</code></td><td style="font-family:var(--mono);font-size:11.4px">${a.values.join(" / ")}</td>
        <td>${refBadge("nccl/" + a.loc)}</td></tr>`).join("")}</tbody>
    </table></div>

    <h3 class="sec">搜索预算常量 <span class="sub">步数，非毫秒</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>常量</th><th>表达式</th><th>展开值</th><th>位置</th></tr></thead>
      <tbody>${D.timeouts.map((t) => `<tr>
        <td><code>${esc(t.name)}</code></td><td style="font-family:var(--mono)">${esc(t.expr)}</td>
        <td style="font-family:var(--mono);color:var(--ok)">${t.val === null ? "—" : t.val.toLocaleString()}</td>
        <td>${refBadge("nccl/" + t.loc)}</td></tr>`).join("")}</tbody>
    </table></div>

    <h3 class="sec">NCCL 全量宏参数 <span class="sub">${D.allNcclParams.length} 个 · 脚本抓取</span></h3>
    <div class="toolbar">
      <input type="search" id="fQ" placeholder="搜索 NCCL 参数名，例如 IB / NVLS / RAIL">
      <span class="cnt" id="fCnt"></span>
    </div>
    <div id="fBody"></div>

    <h3 class="sec">getenv 直读参数 <span class="sub">${D.getenv.length} 个 · 字符串型，无 int 默认值</span></h3>
    <div class="prose"><p>这些参数不走 NCCL_PARAM 宏（多为字符串/列表型），源码里直接 <code>ncclGetEnv("...")</code> 读取。SOCKET_IFNAME、IB_HCA、ALGO、PROTO、TOPO_FILE 都在此列。</p></div>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>环境变量</th><th>读取位置</th></tr></thead>
      <tbody>${D.getenv.map((g) => `<tr><td><code>${esc(g.n)}</code></td><td>${refBadge("nccl/" + g.loc)}</td></tr>`).join("")}</tbody>
    </table></div>
    <div class="pager" id="pager-p12"></div>`;
    $("#fQ").oninput = (e) => drawFlags(e.target.value.trim().toLowerCase());
    drawFlags("");
    fillPager($("#pager-p12"), "p12");
  }

  function drawFlags(q) {
    const list = D.allNcclParams.filter((f) => !q || f.n.toLowerCase().includes(q));
    $("#fCnt").textContent = `${list.length} / ${D.allNcclParams.length}`;
    const rows = list.map((f) => `<tr>
      <td><code>${esc(f.n)}</code></td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ink-3)">${esc(f.kind)}</td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ok)">${esc(f.d)}</td>
      <td>${refBadge("nccl/" + f.loc)}</td></tr>`).join("");
    $("#fBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>环境变量</th><th>宏</th><th>默认值表达式</th><th>定义位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="4"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>
      <p style="font-size:12px;color:var(--ink-3)">默认值 -2 是「自动」哨兵，真实默认运行时决定（如 BUFFSIZE 实际 4MiB，见 07 节）；NCCL_PARAM_VAL_AUTO/NCCL_CONFIG_UNDEF_INT 同理。</p>`;
  }

  /* ---------------- 术语表 ---------------- */
  function renderGlossary() {
    $("#p13").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">GLOSSARY</div>
      <h2>术语表：先把词对上，再谈机制</h2>
      <p>统一「英文 → 中文 → 一句话解释」，正文用的都是这套。特别注意 rail（布线概念）与 railId（NCCL 内部编号）、channel（软件流水）与 GPU 硬件通道的区别。</p>
    </div>
    <div class="toolbar"><input type="search" id="glQ" placeholder="搜索术语，例如 rail / PFC / PXN / 胖树"></div>
    <div class="gloss" id="glBody"></div>
    <div class="pager" id="pager-p13"></div>`;
    const draw = () => {
      const q = $("#glQ").value.trim().toLowerCase();
      const list = D.glossary.filter((g) => !q || (g.en + g.cn + g.x).toLowerCase().includes(q));
      $("#glBody").innerHTML = list.map((g) =>
        `<div class="gcard"><div class="en">${esc(g.en)}</div><div class="cn">${esc(g.cn)}</div><div class="x">${esc(g.x)}</div></div>`
      ).join("") || `<div class="empty">没有匹配的术语</div>`;
    };
    $("#glQ").oninput = draw;
    draw();
    fillPager($("#pager-p13"), "p13");
  }

  /* ---------------- 自检清单 ---------------- */
  function renderChecklist() {
    const cls = { 源码支撑: "b-src", 注释说明: "b-cmt", 推断: "b-inf", 未确认: "b-unk" };
    const count = (k) => D.checklist.filter((i) => i.c === k).length;
    $("#p14").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">SELF CHECK</div>
      <h2>自检清单：哪条有源码撑，哪条是我推的</h2>
      <p>全部「结论级」说法都在下面，可逐条去核。标「未确认」的就是没找到证据的，请不要当事实用。硬件规格的「源码支撑」指官方文档明确给出（出处见依据列），非 NCCL 源码。</p>
    </div>
    <div class="cards">
      <div class="card"><div class="n" style="color:var(--ok)">${count("源码支撑")}</div><div class="l">源码/官方文档支撑</div><div class="d">能指到具体代码行或官方规格</div></div>
      <div class="card"><div class="n" style="color:var(--accent)">${count("注释说明")}</div><div class="l">注释/文档原话</div><div class="d">作者写下的意图</div></div>
      <div class="card"><div class="n" style="color:var(--infer)">${count("推断")}</div><div class="l">推断</div><div class="d">结构合理但未明说</div></div>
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
        <li><code>tools/scan.py</code>：扫 ~/git/nccl 产出 <code>data/facts.json</code> —— 219 个 NCCL_PARAM + 21 个 DEFINE_NCCL_PARAM + 38 个 getenv 直读 + 332 个符号行号 + 8 个结构体字段表 + 67 个证据行 + 126 节官方 env 文档 + PATH/LINK 宏 + 带宽常量与档位数组。</li>
        <li><code>tools/refs.py</code>：引用校验层。每个 ref() 要求符号在扫描结果里；每个 line_ref() 读真实文件确认该行包含预期文本。</li>
        <li><code>tools/build_data.py</code>：人工讲解 + 脚本事实装配成 <code>assets/data.js</code>；任一引用对不上，构建直接失败。本次构建校验 ${D.meta.symbolCount} 条引用。</li>
      </ul>
      <p><b>页面里的行号是构建时从源码读出来的</b>（commit ${esc(D.meta.head)}）。你 clone 的版本不同行号会漂移，但符号名和文件路径仍然有效。</p>
    </div>
    <div class="pager" id="pager-p14"></div>`;
    fillPager($("#pager-p14"), "p14");
  }

  /* ---------------- 启动 ---------------- */
  function boot() {
    buildNav();
    renderHome();
    renderModules();
    renderTopo();
    renderParams();
    renderFacts();
    renderGlossary();
    renderChecklist();
    initTheme();
    initDrawer();
    initAnim();
    const go = () => activate((location.hash || "#p0").slice(1));
    window.addEventListener("hashchange", go);
    go();
    anim.render();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();