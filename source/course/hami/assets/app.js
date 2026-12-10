/* ============================================================
   HAMi 全景源码课 · 渲染与交互
   数据全部来自 assets/data.js（由 tools/build_data.py 生成，
   行号经 refs.py 构建期校验）
   ============================================================ */
(function () {
  const D = window.HAMI;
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
    { id: "m1", idx: "01", nav: "架构与进程模型", group: "分层" },
    { id: "m2", idx: "02", nav: "主流程：15 步接力", group: null },
    { id: "m3", idx: "03", nav: "存储层：annotation", group: null },
    { id: "m4", idx: "04", nav: "协议栈：三种方言", group: "深入" },
    { id: "m5", idx: "05", nav: "执行引擎：libvgpu", group: null },
    { id: "m6", idx: "06", nav: "高性能路径", group: null },
    { id: "m7", idx: "07", nav: "资源控制 QoS", group: null },
    { id: "m8", idx: "08", nav: "CLI 与运维", group: null },
    { id: "m9", idx: "09", nav: "构建与测试", group: null },
    { id: "p10", idx: "10", nav: "数据结构浏览器", group: "工具" },
    { id: "p11", idx: "11", nav: "参数手册", group: null },
    { id: "p12", idx: "12", nav: "Annotation 总表", group: null },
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
    const saved = qp || localStorage.getItem("hami-theme");
    const dark = qp ? qp === "dark" : saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    updateThemeBtn();
    $("#themeBtn").onclick = () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("hami-theme", next);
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
        HAMi · K8s GPU 虚拟化 · 源码导读 · ${esc(m.version)}
      </div>
      <h2>一张卡怎么分给十个人？<br>三个 Go 进程 + 一个 C「卧底」的完整答案</h2>
      <p>这份报告面向「会 C 和 Linux 命令行、用过 kubectl，但没接触过 GPU 虚拟化」的读者。不要求你改代码，只要求读完能在大脑里放一张图：一个写着 <code>nvidia.com/gpumem: 8000</code> 的 Pod，从按下回车到容器里 CUDA 限额真正生效，中间经过了谁的手、状态存在哪、卡在哪一环该看哪里。</p>
      <div class="meta-row">
        <span class="pill">release <b>${esc(m.version)}</b></span>
        <span class="pill">commit <b>${esc(m.head)}</b></span>
        <span class="pill">HAMi-core <b>${esc(m.coreHead)}</b></span>
        <span class="pill"><b>${fmt(m.goFiles)}</b> 个 Go 文件 / <b>${fmt(m.goLoc)}</b> 行</span>
        <span class="pill">C 侧 <b>${fmt(m.cLoc)}</b> 行</span>
      </div>
    </div>

    <h3 class="sec">全景图 <span class="sub">点击任意方块，跳到讲它的那一节</span></h3>
    <div class="arch-wrap">${archSVG()}</div>
    <p class="arch-tip">绿色箭头 = 一个 vGPU Pod 的写路径（02 节动画走的路线）；虚线 = 对账/观测路径。</p>
    <p class="scroll-hint">← 图可左右滑动 →</p>

    <div class="cards">
      <div class="card"><div class="n">${m.vendorCount}</div><div class="l">厂商后端</div><div class="d">NVIDIA/昇腾/寒武纪/海光/摩尔线程…同一个 Devices 接口。</div></div>
      <div class="card"><div class="n">${m.stepCount}</div><div class="l">主流程步数</div><div class="d">从 kubectl apply 到 CUDA 限额生效，可单步回放。</div></div>
      <div class="card"><div class="n">${m.symbolCount}</div><div class="l">已校验符号</div><div class="d">每个引用指向真实文件行，构建时逐条校验。</div></div>
      <div class="card"><div class="n">${m.paramCount}</div><div class="l">策展参数</div><div class="d">按影响大/常调/易误解筛出，另有 ${m.flagCount} 个 flag 全量表。</div></div>
    </div>

    <h3 class="sec">${m.vendorCount} 个厂商后端，一套接口</h3>
    <div class="vendor-grid">
      ${m.vendors.map((v) => `<div class="vendor ${v === "nvidia" ? "hot" : ""}">${esc(v)}</div>`).join("")}
    </div>
    <p style="font-size:12.6px;color:var(--ink-3)">本课程以 NVIDIA 后端为主线（hami-core 软限 + MIG 硬切），其余厂商走同一接口，差异在各自 Fit/Mutate 实现。目录来自脚本扫描 <code>pkg/device/</code>。</p>

    <h3 class="sec">三种可信度，全文都标了</h3>
    <div class="legend">
      <span><span class="badge b-src">源码明确</span> 代码里能直接读到的行为</span>
      <span><span class="badge b-cmt">注释原话</span> 作者写在注释里的意图</span>
      <span><span class="badge b-inf">推断</span> 由代码结构推出，但源码没有明说</span>
      <span><span class="badge b-unk">未确认</span> 没在源码里找到，不编</span>
    </div>
    <div class="prose">
      <p>每条结论后面跟着一个绿色小徽标，形如 <code>scheduler.go:1943</code>。点一下复制完整路径。行号不是手抄的：<code>tools/scan.py</code> 扫描源码生成 <code>facts.json</code>，<code>tools/build_data.py</code> 装配时逐个校验，行号对不上直接构建失败。</p>
      <p><b>关于「宏和条件编译」</b>：Go 侧没有 <code>#ifdef</code>，行为分支靠运行时配置与接口分派；C 侧（libvgpu）有真宏，比如 <code>CAS()</code> 展开成 <code>__sync_bool_compare_and_swap</code>、<code>ENSURE_RUNNING()</code> 展开成初始化+等待序列——05/06 节逐个说明实际展开。</p>
    </div>

    <h3 class="sec">建议的读法</h3>
    <div class="prose">
      <ul>
        <li><b>第一遍（30 分钟）</b>：看完这页的图，走一遍 02 节 15 步动画。不要停、不要点引用，先建立「谁先后」的时间感。</li>
        <li><b>第二遍（按需）</b>：Pod 起不来 → 02+08；显存/算力对不上 → 05+07；想理解状态存哪 → 03；关心性能 → 06。</li>
        <li><b>第三遍（动手时）</b>：打开 11 节参数手册，按「易误解」筛一遍。HAMi 的坑一半在参数语义：gpucores:100 不限速、defaultMemory:0 是整卡、gpu:2 不是两张物理卡。</li>
      </ul>
    </div>
    <div class="pager" id="pager"></div>
    <div class="footer">数据来源：本地仓库 <code>${esc(m.repo)}</code>，HEAD <code>${esc(m.head)}</code>（${esc(m.date)}），libvgpu 子模块 <code>${esc(m.coreHead)}</code>。生成脚本见 <code>course/hami/tools/</code>。</div>
    `;
  }

  /* ---------------- 架构图 ---------------- */
  function archSVG() {
    const n = (x, y, w, h, label, sub, mod) => `
      <g class="node" data-m="${mod}" data-name="${esc(label)}">
        <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="9"/>
        <text x="${x + w / 2}" y="${y + (sub ? h / 2 - 2 : h / 2 + 5)}" text-anchor="middle">${label}</text>
        ${sub ? `<text class="sub" x="${x + w / 2}" y="${y + h / 2 + 14}" text-anchor="middle">${sub}</text>` : ""}
      </g>`;
    return `
    <svg class="arch" viewBox="0 0 920 600" role="img" aria-label="HAMi 全景架构图">
      <defs>
        <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--line-2)"/>
        </marker>
        <marker id="ahg" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--accent)"/>
        </marker>
      </defs>

      <rect class="zone" x="200" y="26" width="500" height="240" rx="14"/>
      <text class="zone-label" x="216" y="46">control plane</text>
      <rect class="zone" x="724" y="26" width="176" height="240" rx="14"/>
      <text class="zone-label" x="740" y="46">state（无数据库）</text>
      <rect class="zone" x="200" y="300" width="700" height="270" rx="14"/>
      <text class="zone-label" x="884" y="320" text-anchor="end">GPU node · 每节点一份</text>

      ${n(222, 60, 200, 64, "kube-apiserver", "唯一入口", "m4")}
      ${n(222, 158, 210, 88, "hami-scheduler Pod", "kube-scheduler + extender", "m2")}
      ${n(452, 158, 116, 60, "/webhook", "准入改写", "m2")}
      ${n(452, 226, 116, 34, "/filter /bind", "选节点选卡", "m2")}
      ${n(740, 60, 144, 88, "etcd", "annotation 即数据库", "m3")}
      ${n(740, 164, 144, 82, "node/pod annos", "注册表·分配表·节点锁", "m3")}

      ${n(24, 60, 148, 58, "kubectl", "gpu:1 gpumem:8000", "m8")}
      ${n(24, 158, 148, 58, "Prometheus", ":9395 / :9394", "m8")}

      ${n(222, 336, 150, 62, "kubelet", "节点代理", "m4")}
      ${n(396, 336, 176, 62, "device-plugin", "照 annotation 发货", "m2")}
      ${n(596, 336, 140, 62, "vGPUmonitor", "动态限流开关", "m7")}
      ${n(222, 432, 350, 108, "业务容器", "libvgpu.so 劫持 CUDA", "m5")}
      ${n(596, 432, 140, 52, "usage.cache", "mmap 共享账本", "m5")}
      ${n(596, 496, 140, 44, "物理 GPU", "NVML / libcuda", "m5")}
      ${n(760, 432, 124, 108, "ld.so.preload", "只读挂载注入", "m5")}

      <path class="arrow hot" d="M172 89 H216" marker-end="url(#ahg)"/>
      <text class="alabel" x="176" y="82">POST Pod</text>
      <path class="arrow hot" d="M422 92 C 440 92, 448 150, 452 178" marker-end="url(#ahg)"/>
      <text class="alabel" x="430" y="120">admission</text>
      <path class="arrow hot" d="M330 158 V 128" marker-end="url(#ahg)"/>
      <text class="alabel" x="336" y="146">extender 回调</text>
      <path class="arrow hot" d="M568 190 C 640 190, 660 120, 736 104" marker-end="url(#ahg)"/>
      <text class="alabel" x="600" y="150">patch annos / Bind</text>
      <path class="arrow" d="M740 148 V 160" marker-end="url(#ah)"/>
      <path class="arrow hot" d="M300 336 V 250" marker-end="url(#ahg)" stroke-dasharray="4 3"/>
      <text class="alabel" x="306" y="290">watch Pod</text>
      <path class="arrow hot" d="M372 367 H390" marker-end="url(#ahg)"/>
      <text class="alabel" x="374" y="330">gRPC Allocate</text>
      <path class="arrow hot" d="M484 398 V 428" marker-end="url(#ahg)"/>
      <text class="alabel" x="490" y="416">env + mounts</text>
      <path class="arrow" d="M572 470 H592" marker-end="url(#ah)"/>
      <path class="arrow" d="M666 484 V 492" marker-end="url(#ah)"/>
      <path class="arrow" d="M666 398 V 428" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="672" y="416">读账本+NVML</text>
      <path class="arrow" d="M596 366 C 500 366, 460 300, 440 250" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="470" y="310">注册 annos（15s 对账）</text>
      <path class="arrow" d="M760 470 H 576" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="700" y="462">preload</text>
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
    <div class="seq"><svg viewBox="0 0 860 330">
      ${["apiserver", "webhook", "kube-sched", "extender", "kubelet", "device-plugin", "libvgpu"].map((a, i) => {
        const x = 60 + i * 125;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="310" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M60 50 H185" marker-end="url(#ahg)"/><text x="70" y="44">1-2 CREATE→改写</text>
      <path class="hot" d="M60 80 H310" marker-end="url(#ahg)"/><text x="70" y="74">3 Pod 入队</text>
      <path class="hot" d="M310 110 H435" marker-end="url(#ahg)"/><text x="316" y="104">4 /filter</text>
      <path class="hot" d="M435 140 H60" marker-end="url(#ahg)"/><text x="150" y="134">9 patch 预留 annos</text>
      <path class="hot" d="M310 170 H435" marker-end="url(#ahg)"/><text x="316" y="164">10 /bind</text>
      <path class="hot" d="M435 200 H60" marker-end="url(#ahg)"/><text x="120" y="194">11-12 节点锁+Binding</text>
      <path class="hot" d="M60 230 H560" marker-end="url(#ahg)"/><text x="300" y="224">13 watch→Allocate(gRPC)</text>
      <path class="hot" d="M685 260 H810" marker-end="url(#ahg)"/><text x="690" y="254">14 env+mounts</text>
      <path class="hot" d="M810 290 H685" marker-end="url(#ahg)"/><text x="690" y="284">15 CUDA 过闸</text>
    </svg></div>`;
  }

  function seqSVGCore() {
    return `
    <h3 class="sec">容器内两条拦截路径 <span class="sub">显存路 vs 算力路</span></h3>
    <div class="seq"><svg viewBox="0 0 860 240">
      ${["应用(PyTorch)", "libvgpu hook", "共享账本", "watcher线程", "真 libcuda"].map((a, i) => {
        const x = 80 + i * 175;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="220" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M80 55 H255" marker-end="url(#ahg)"/><text x="86" y="49">cuMemAlloc_v2</text>
      <path class="hot" d="M255 85 H430" marker-end="url(#ahg)"/><text x="260" y="79">oom_check(已用+新&gt;限额?)</text>
      <path class="hot" d="M255 115 H780" marker-end="url(#ahg)"/><text x="420" y="109">放行→CUDA_OVERRIDE_CALL</text>
      <path class="hot" d="M80 150 H255" marker-end="url(#ahg)"/><text x="86" y="144">cuLaunchKernel</text>
      <path class="hot" d="M255 180 H430" marker-end="url(#ahg)"/><text x="260" y="174">rate_limiter CAS 扣桶(负则自旋)</text>
      <path d="M605 200 H430" marker-end="url(#ah)"/><text x="440" y="194">120ms: NVML利用率→delta→补/收令牌</text>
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
      <p style="font-size:12px;color:var(--ink-3);margin:8px 0 0">「快速路径」= 跳过/合并纯编排步骤，只看有状态变更的关键步；灰色圆点是被跳过的步骤。</p>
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
        <div class="fl">源码：${refBadge(s.loc)}</div>`;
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
      <h2>八个结构体，装下整个 HAMi</h2>
      <p>只列与「请求怎么走」「状态存在哪」直接相关的结构体。字段名与行号由脚本从源码解析，不是手抄。</p>
    </div>
    <div class="split">
      <div class="tlist" id="sList"></div>
      <div>
        <div class="toolbar"><input type="search" id="sQ" placeholder="在字段名与类型里搜索，例如 Usedmem / lock / Devices"></div>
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
        <div class="top"><span class="nm">type ${s.type} struct</span><span class="cp">${refBadge(s.loc)}</span></div>
        <div class="x">${s.note}</div>
      </div>
      <div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>字段</th><th>类型</th><th>行号</th></tr></thead>
        <tbody>${rows.map((f) =>
          `<tr><td><code>${esc(f.name)}</code></td><td style="font-family:var(--mono);font-size:11.8px">${esc(f.type)}</td><td>${refBadge(s.loc.split(":")[0] + ":" + f.line)}</td></tr>`
        ).join("") || `<tr><td colspan="3"><div class="empty">没有匹配的字段</div></td></tr>`}</tbody>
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
      <h2>${D.params.length} 个值得看的参数，和 ${D.allFlags.length} 个能查的</h2>
      <p>上方是策展表：按「影响大 / 常调 / 易误解」筛出来。下方是 scheduler 全部命令行 flag（脚本从 cmd/scheduler/main.go 抓取，含默认值表达式）。</p>
    </div>

    <h3 class="sec">筛选标准 <span class="sub">为什么是这些，不是全部</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>标准</th><th>含义</th></tr></thead>
      <tbody>${D.criteria.map((c) => `<tr><td>${c.k}</td><td>${c.x}</td></tr>`).join("")}</tbody>
    </table></div>
    <div class="prose"><p>被排除的典型：纯路径类（cert_file/key_file）、只影响日志格式的、以及已废弃但保留兼容的。共同点：改了不出事，但也解决不了问题。</p></div>

    <div class="toolbar">
      <input type="search" id="pQ" placeholder="搜索参数名或说明，例如 gpumem / scaling / lock">
      <select id="pC"><option value="all">全部组件</option>${comps.slice(1).map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}</select>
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

    <h3 class="sec">scheduler 全量 flag <span class="sub">${D.allFlags.length} flags · 脚本抓取</span></h3>
    <div class="toolbar">
      <input type="search" id="fQ" placeholder="搜索 flag 名，例如 lock / policy / bind">
      <span class="cnt" id="fCnt"></span>
    </div>
    <div id="fBody"></div>

    <h3 class="sec">Helm values 关键默认值 <span class="sub">脚本抓取 · 含行号</span></h3>
    <div class="toolbar">
      <input type="search" id="vQ" placeholder="搜索 values key，例如 device / default / policy">
      <span class="cnt" id="vCnt"></span>
    </div>
    <div id="vBody"></div>`;

    $("#pQ").oninput = (e) => { ps.q = e.target.value.trim().toLowerCase(); drawParams(); };
    $("#pC").onchange = (e) => { ps.c = e.target.value; drawParams(); };
    $("#pS").onchange = (e) => { ps.sort = e.target.value; drawParams(); };
    $("#pTrap").onclick = () => {
      ps.trap = !ps.trap;
      $("#pTrap").classList.toggle("on", ps.trap);
      drawParams();
    };
    $("#fQ").oninput = (e) => drawFlags(e.target.value.trim().toLowerCase());
    $("#vQ").oninput = (e) => drawValues(e.target.value.trim().toLowerCase());
    drawParams(); drawFlags(""); drawValues("");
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

  function drawFlags(q) {
    const list = D.allFlags.filter((f) => !q || f.n.toLowerCase().includes(q));
    $("#fCnt").textContent = `${list.length} / ${D.allFlags.length}`;
    const rows = list.map((f) => `<tr>
      <td><code>--${esc(f.n)}</code></td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ink-3)">${esc(f.kind)}</td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ok)">${esc(f.d)}</td>
      <td>${refBadge(f.loc)}</td></tr>`).join("");
    $("#fBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>flag</th><th>类型</th><th>默认值表达式</th><th>定义位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="4"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>`;
  }

  function drawValues(q) {
    const list = D.values.filter((v) => !q || (v.n + v.section).toLowerCase().includes(q));
    $("#vCnt").textContent = `${list.length} / ${D.values.length}`;
    const rows = list.slice(0, 200).map((v) => `<tr>
      <td><code>${esc(v.section)}.${esc(v.n)}</code></td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ok)">${esc(v.d || "(复杂结构)")}</td>
      <td>${refBadge(v.loc)}</td></tr>`).join("");
    $("#vBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>values key</th><th>默认值</th><th>位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="3"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>
      ${list.length > 200 ? `<p style="font-size:12px;color:var(--ink-3)">仅显示前 200 条，共 ${list.length} 条。用搜索缩小范围。</p>` : ""}`;
  }

  /* ---------------- Annotation 总表 ---------------- */
  function renderAnnos() {
    $("#p12").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">ANNOTATIONS</div>
      <h2>${D.annotations.length} 个 annotation：HAMi 的全部「数据库表」</h2>
      <p>脚本从 pkg/util/types.go 与 pkg/device/nvidia/device.go 抓取的常量。谁写、谁读、什么时候变——对照 03 节存储层。</p>
    </div>
    <div class="toolbar"><input type="search" id="anQ" placeholder="搜索 annotation，例如 vgpu / lock / policy"><span class="cnt" id="anCnt"></span></div>
    <div id="anBody"></div>
    <h3 class="sec">容器内环境变量 <span class="sub">device-plugin 注入 → libvgpu 消费</span></h3>
    <div class="prose">
      <p>
        <span class="env-tag">CUDA_DEVICE_MEMORY_LIMIT_0=8000m</span>
        <span class="env-tag">CUDA_DEVICE_SM_LIMIT=30</span>
        <span class="env-tag">CUDA_DEVICE_MEMORY_SHARED_CACHE</span>
        <span class="env-tag">CUDA_TASK_PRIORITY</span>
        <span class="env-tag">GPU_CORE_UTILIZATION_POLICY</span>
        <span class="env-tag">CUDA_DISABLE_CONTROL</span>
        <span class="env-tag">CUDA_OVERSUBSCRIBE</span>
        <span class="env-tag">LIBCUDA_LOG_LEVEL</span>
      </p>
      <p>C 侧实际 getenv 读取点（脚本扫描）：</p>
    </div>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>getenv 参数</th><th>读取位置</th></tr></thead>
      <tbody>${D.cGetenv.map((g) => `<tr><td><code>${esc(g.env)}</code></td><td>${refBadge(g.loc)}</td></tr>`).join("")}</tbody>
    </table></div>
    <div class="note warn"><span class="tag">注意</span>CUDA_OVERSUBSCRIBE / CUDA_DISABLE_CONTROL 由 Go 侧注入已确认；在 HAMi-core 当前 commit 的 getenv 消费点未检索到（见 14 节自检清单「未确认」条目）。CUDA_DISABLE_CONTROL 的实际效果由「不挂 preload」实现。</div>`;
    const draw = () => {
      const q = $("#anQ").value.trim().toLowerCase();
      const list = D.annotations.filter((a) => !q || (a.n + a.v).toLowerCase().includes(q));
      $("#anCnt").textContent = `${list.length} / ${D.annotations.length}`;
      $("#anBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>常量名</th><th>annotation key</th><th>定义位置</th></tr></thead>
        <tbody>${list.map((a) => `<tr><td><code>${esc(a.n)}</code></td><td><code style="color:var(--accent-ink)">${esc(a.v)}</code></td><td>${refBadge(a.loc)}</td></tr>`).join("")}</tbody>
      </table></div>`;
    };
    $("#anQ").oninput = draw;
    draw();
  }

  /* ---------------- 术语表 ---------------- */
  function renderGlossary() {
    $("#p13").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">GLOSSARY</div>
      <h2>术语表：先把词对上，再谈机制</h2>
      <p>统一「英文 → 中文 → 一句话解释」，正文用的都是这套。特别注意 vGPU 在 HAMi 语境与 NVIDIA GRID 产品的区别。</p>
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
        <li><code>tools/scan.py</code>：扫仓库产出 <code>data/facts.json</code> —— ${D.meta.symbolCount} 个符号行号、${D.meta.flagCount} 个 flag 注册、${D.values.length} 条 values 默认值、${D.annotations.length} 个 annotation 常量、${D.meta.structCount} 个结构体字段表、C 侧 getenv/宏定义。</li>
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