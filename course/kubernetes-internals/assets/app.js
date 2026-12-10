/* ============================================================
   Kubernetes 内部机制 · 渲染与交互
   数据全部来自 assets/data.js（由 tools/build_data.py 生成）
   ============================================================ */
(function () {
  const D = window.K8S;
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
      case "p":
        return `<p>${b.x}</p>`;
      case "h":
        return `<h4 class="mini">${b.x}</h4>`;
      case "ul":
        return `<ul>${b.x.map((i) => `<li>${i}</li>`).join("")}</ul>`;
      case "note":
        return `<div class="note ${b.kind}"><span class="tag">${NOTE_LABEL[b.kind] || b.kind}</span>${b.x}</div>`;
      case "tbl": {
        const head = `<tr>${b.head.map((h) => `<th>${h}</th>`).join("")}</tr>`;
        const rows = b.rows
          .map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`)
          .join("");
        return `<div class="tbl-wrap"><table class="tbl"><thead>${head}</thead><tbody>${rows}</tbody></table></div>`;
      }
      default:
        return "";
    }
  }

  /* ---------------- 侧栏与路由 ---------------- */
  const SECTIONS = [
    { id: "p0", idx: "00", nav: "全景与读法", group: "开始" },
    { id: "m1", idx: "01", nav: "架构与进程模型", group: "分层" },
    { id: "m2", idx: "02", nav: "主流程：一次 apply", group: null },
    { id: "m3", idx: "03", nav: "存储层：etcd 与缓存", group: null },
    { id: "m4", idx: "04", nav: "协议栈：REST 与 watch", group: "深入" },
    { id: "m5", idx: "05", nav: "执行引擎：kubelet", group: null },
    { id: "m6", idx: "06", nav: "高性能路径", group: null },
    { id: "m7", idx: "07", nav: "资源控制", group: null },
    { id: "m8", idx: "08", nav: "CLI 与运维", group: null },
    { id: "m9", idx: "09", nav: "构建与测试", group: null },
    { id: "p10", idx: "10", nav: "数据结构浏览器", group: "工具" },
    { id: "p11", idx: "11", nav: "参数手册", group: null },
    { id: "p12", idx: "12", nav: "特性开关", group: null },
    { id: "p13", idx: "13", nav: "术语表", group: null },
    { id: "p14", idx: "14", nav: "自检清单", group: null },
  ];

  function buildNav() {
    const nav = $("#nav");
    nav.innerHTML = SECTIONS.map((s) => {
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
    if (id === "p2") anim.reset();
    closeDrawer();
    const pager = $("#pager");
    if (pager) {
      const i = SECTIONS.findIndex((x) => x.id === id);
      const prev = SECTIONS[i - 1], next = SECTIONS[i + 1];
      pager.innerHTML =
        (prev ? `<a href="#${prev.id}">← ${prev.idx} ${prev.nav}</a>` : "<span></span>") +
        (next ? `<a href="#${next.id}">${next.idx} ${next.nav} →</a>` : "<span></span>");
    }
  }

  /* ---------------- 主题 ---------------- */
  function initTheme() {
    const qp = new URLSearchParams(location.search).get("theme");
    if (qp === "dark" || qp === "light") document.documentElement.dataset.theme = qp;
    const saved = qp || localStorage.getItem("k8s-theme");
    const dark = qp ? qp === "dark" : saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    updateThemeBtn();
    $("#themeBtn").onclick = () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("k8s-theme", next);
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
        kubernetes · 源码导读 · ${esc(m.tag)}
      </div>
      <h2>它不神秘，<br>它只是把「创建一个 Pod」拆成了 17 个人的接力</h2>
      <p>这份报告面向「会 Go、会用 kubectl，但没读过 K8s 源码」的读者。不要求你改代码，只要求读完能在大脑里放一张图：一个 YAML 从你按下回车，到容器真正跑起来，中间经过了谁的手、谁在等谁、卡在哪一环该看哪里。</p>
      <div class="meta-row">
        <span class="pill">release <b>${esc(m.tag)}</b></span>
        <span class="pill">commit <b>${esc(m.head)}</b></span>
        <span class="pill">Go <b>${esc(m.go)}</b></span>
        <span class="pill"><b>${fmt(m.goFiles)}</b> 个 Go 文件</span>
        <span class="pill"><b>${fmt(m.goLoc)}</b> 行</span>
      </div>
    </div>

    <h3 class="sec">全景图 <span class="sub">点击任意方块，跳到讲它的那一节</span></h3>
    <div class="arch-wrap">${archSVG()}</div>
    <p class="arch-tip">箭头方向 = 谁向谁发请求。蓝色高亮的那条是写路径，也是第 02 节动画要走的路线。</p>
    <p class="scroll-hint">← 图可左右滑动 →</p>

    <div class="cards">
      <div class="card"><div class="n">${m.gateCount}</div><div class="l">feature gate</div><div class="d">其中 ${m.gateOn} 个默认开启。它们不是编译开关。</div></div>
      <div class="card"><div class="n">${m.flagCount}</div><div class="l">可注册命令行参数</div><div class="d">从 17 个 options 文件里脚本抓出来的，含默认值表达式。</div></div>
      <div class="card"><div class="n">${m.symbolCount}</div><div class="l">已校验符号</div><div class="d">每个引用都指向真实文件行，构建时逐条校验。</div></div>
      <div class="card"><div class="n">${(m.goLoc / 1000000).toFixed(1)}M</div><div class="l">行 Go 代码（不含 vendor）</div><div class="d">staging 占 ${((m.dirStats.staging.loc / m.goLoc) * 100).toFixed(0)}%，pkg 占 ${((m.dirStats.pkg.loc / m.goLoc) * 100).toFixed(0)}%。</div></div>
    </div>

    <h3 class="sec">三种可信度，全文都标了</h3>
    <div class="legend">
      <span><span class="badge b-src">源码明确</span> 代码里能直接读到的行为</span>
      <span><span class="badge b-cmt">注释原话</span> 作者写在注释里的意图</span>
      <span><span class="badge b-inf">推断</span> 由代码结构推出，但源码没有明说</span>
      <span><span class="badge b-unk">未确认</span> 没在源码里找到，不编</span>
    </div>
    <div class="prose">
      <p>每条结论后面跟着一个蓝色小徽标，形如 <code>config.go:1078</code>。点一下会复制完整路径，方便你直接 <code>sed -n '1078p'</code> 去看。这些行号不是手抄的：<code>tools/scan.py</code> 扫描源码生成 <code>facts.json</code>，<code>tools/build_data.py</code> 在生成页面数据时逐个校验，行号对不上就直接构建失败。</p>
      <p><b>关于「宏和条件编译」</b>：K8s 是 Go 写的，Go 没有 <code>#ifdef</code>。它的等价物是 <b>feature gate</b> —— 一个运行时的布尔查表。这一点非常容易被按 C 的直觉理解错，第 12 节专门用 234 个真实开关讲清楚。</p>
    </div>

    <h3 class="sec">建议的读法</h3>
    <div class="prose">
      <ul>
        <li><b>第一遍（30 分钟）</b>：看完这一页的图，然后走一遍 02 节的 17 步动画。不要停，不要点开引用。目标是建立「谁先后」的时间感。</li>
        <li><b>第二遍（按需）</b>：遇到问题时回来查。Pod 起不来 → 02 + 05；apiserver 慢 → 04 + 06；资源被驱逐 → 07。</li>
        <li><b>第三遍（动手时）</b>：打开 11 节参数手册，按「易误解」筛一遍。生产事故里一半是参数理解错了，不是代码有 bug。</li>
      </ul>
    </div>
    <div class="pager" id="pager"></div>
    <div class="footer">数据来源：本地仓库 <code>${esc(m.repo)}</code>，HEAD <code>${esc(m.head)}</code>（${esc(m.date)}）。生成脚本见 <code>k8s-course/tools/</code>。</div>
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
    <svg class="arch" viewBox="0 0 900 560" role="img" aria-label="Kubernetes 全景架构图">
      <defs>
        <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--line-2)"/>
        </marker>
        <marker id="ahb" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--accent)"/>
        </marker>
      </defs>

      <rect class="zone" x="210" y="30" width="470" height="220" rx="14"/>
      <text class="zone-label" x="226" y="50">control plane · 控制面</text>
      <rect class="zone" x="700" y="30" width="180" height="220" rx="14"/>
      <text class="zone-label" x="716" y="50">storage</text>
      <rect class="zone" x="210" y="290" width="470" height="220" rx="14"/>
      <text class="zone-label" x="664" y="310" text-anchor="end">node · 每个工作节点一份</text>

      ${n(232, 62, 190, 62, "kube-apiserver", "唯一入口 · 无状态", "m2")}
      ${n(400, 152, 166, 62, "controller-mgr", "对账循环", "m1")}
      ${n(232, 152, 150, 62, "kube-scheduler", "选节点", "m2")}
      ${n(716, 62, 148, 120, "etcd", "Raft · 唯一真相", "m3")}

      ${n(30, 56, 148, 58, "kubectl", "客户端", "m8")}
      ${n(30, 132, 148, 58, "kubeadm", "引导器", "m9")}

      ${n(232, 330, 160, 64, "kubelet", "节点代理", "m5")}
      ${n(412, 330, 132, 64, "containerd", "CRI 运行时", "m5")}
      ${n(556, 330, 100, 64, "kube-proxy", "Service 规则", "m6")}
      ${n(232, 424, 168, 58, "Pods / 容器", "cgroups · QoS", "m7")}

      <path class="arrow hot" d="M178 85 H226" marker-end="url(#ahb)"/>
      <text class="alabel" x="182" y="78">POST</text>
      <path class="arrow hot" d="M178 161 C 196 161, 200 140, 228 130" marker-end="url(#ahb)"/>
      <path class="arrow hot" d="M422 90 H710" marker-end="url(#ahb)"/>
      <text class="alabel" x="500" y="82">持久化 / watch</text>
      <path class="arrow" d="M310 152 V 128" marker-end="url(#ah)"/>
      <path class="arrow" d="M480 152 C 470 138, 440 130, 424 128" marker-end="url(#ah)"/>
      <path class="arrow" d="M300 330 V 258" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="306" y="284">watch / 回写状态</text>
      <path class="arrow" d="M392 362 H406" marker-end="url(#ah)"/>
      <text class="alabel" x="396" y="322">CRI</text>
      <path class="arrow" d="M478 394 V 420" marker-end="url(#ah)"/>
      <text class="alabel" x="484" y="410">run</text>
      <path class="arrow" d="M634 330 V 268 C 634 256, 520 248, 440 244" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="640" y="278">watch svc</text>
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

      ${m.id === "m2" ? flowAnimHTML() : ""}

      <h3 class="sec">关键文件与函数 <span class="sub">where to read</span></h3>
      <ul class="files">
        ${m.files.map((f) => `<li>${refBadge(f.loc)}<span class="w">${f.what}</span></li>`).join("")}
      </ul>

      <h3 class="sec">关键参数与默认值 <span class="sub">what to tune</span></h3>
      <div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>参数</th><th>默认值</th><th>为什么重要</th><th>来源</th></tr></thead>
        <tbody>${m.params
          .map(
            (p) =>
              `<tr><td><code>${esc(p.name)}</code></td><td><code style="color:var(--ok)">${esc(p.default)}</code></td><td>${p.note}</td><td>${refBadge(p.loc)}</td></tr>`
          )
          .join("")}</tbody>
      </table></div>

      <h3 class="sec">调用链 / 数据流 <span class="sub">in → process → out</span></h3>
      <div class="prose"><ul>${m.flow.map((f, i) => `<li><b>${i + 1}.</b> ${f}</li>`).join("")}</ul></div>

      <h3 class="sec">为什么这样设计 <span class="sub">motivation</span></h3>
      <div class="prose">${m.why.map(block).join("")}</div>

      <h3 class="sec">常见误区 <span class="sub">common traps</span></h3>
      <div class="pit">
        ${m.pitfalls
          .map(
            (p) => `<div class="row">
              <div class="wrong"><span class="lab">误区</span>${p.wrong}</div>
              <div class="right"><span class="lab">实际</span>${p.right}${p.loc ? "<br>" + refBadge(p.loc) : ""}</div>
            </div>`
          )
          .join("")}
      </div>
      <div class="pager" id="pager-${m.id}"></div>
      `;
    });
    // 每个模块底部放一个页内翻页
    D.modules.forEach((m) => {
      const i = SECTIONS.findIndex((s) => s.id === m.id);
      const prev = SECTIONS[i - 1], next = SECTIONS[i + 1];
      const el = document.getElementById("pager-" + m.id);
      if (!el) return;
      el.innerHTML =
        (prev ? `<a href="#${prev.id}">← ${prev.idx} ${prev.nav}</a>` : "<span></span>") +
        (next ? `<a href="#${next.id}">${next.idx} ${next.nav} →</a>` : "<span></span>");
    });
  }

  /* ---------------- 17 步动画 ---------------- */
  function flowAnimHTML() {
    return `
    <h3 class="sec">分步动画 <span class="sub">17 steps · 可单步 / 自动 / 切快慢路径</span></h3>
    <div class="anim" id="anim">
      <div class="anim-head">
        <div class="t">第 <b id="aCur">1</b> / 17 步 · <span id="aPhase">请求</span></div>
        <div class="seg" id="aPath">
          <button data-path="normal" class="on">标准路径</button>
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
      dots.innerHTML = all
        .map((s) => {
          const dim = this.path === "fast" && !s.fast;
          return `<div class="dot ${s.fast ? "fast" : ""} ${dim ? "skip" : ""}" data-i="${s.n - 1}" title="${esc(s.title)}">${s.n}</div>`;
        })
        .join("");
      const phases = [...new Set(all.map((s) => s.phase))];
      const cur = this.list[Math.min(this.i, this.list.length - 1)];
      $("#aPhases").innerHTML = phases.map((p) => `<span class="phase ${cur && cur.phase === p ? "on" : ""}">${p}</span>`).join("");
      const s = cur;
      const skipNote =
        this.path === "fast" && !s.fast
          ? `<div class="note warn" style="margin:10px 0 0"><span class="tag">注意</span>当前是「快速路径」模式，这一步在快速路径里被跳过或加速。</div>`
          : "";
      $("#aCard").innerHTML = `
        <div class="h">
          <span class="no">${s.n}</span>
          <span class="actor">${esc(s.actor)}</span>
          ${s.fast ? `<span class="fast-tag">快速路径</span>` : ""}
          <h5>${s.title}</h5>
        </div>
        <div class="io">${esc(s.io)}</div>
        <div class="why">${s.why}</div>
        ${s.fastNote ? `<div class="note infer" style="margin:10px 0 0"><span class="tag">加速点</span>${s.fastNote}</div>` : ""}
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
      const tick = () => { this.next(); if (this.i >= this.list.length - 1) { this.stop(); } };
      this.timer = setInterval(tick, this.speed === "fast" ? 900 : 2200);
    },
  };

  function initAnim() {
    const sp = parseInt(new URLSearchParams(location.search).get("step") || "0", 10);
    if (sp > 0 && sp <= D.steps.length) anim.i = sp - 1;
    // 事件委托，因为动画区是后插入的
    document.addEventListener("click", (e) => {
      const t = e.target;
      if (t.id === "aNext") anim.next();
      else if (t.id === "aPrev") anim.prev();
      else if (t.id === "aPlay") anim.play();
      else if (t.id === "aReset") { anim.stop(); anim.i = 0; anim.render(); }
      else if (t.closest("#aPath button")) {
        $$("#aPath button").forEach((b) => b.classList.toggle("on", b === t));
        anim.path = t.dataset.path;
        anim.stop();
        anim.i = 0;
        anim.render();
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
      <h2>七个结构体，装下整个控制面</h2>
      <p>这里不列全部字段（Kubelet 有上百个），只列导出的、且与「请求怎么走」「状态存在哪」直接相关的。字段名与行号由脚本从源码解析，不是手抄。</p>
    </div>
    <div class="split">
      <div class="tlist" id="sList"></div>
      <div>
        <div class="toolbar"><input type="search" id="sQ" placeholder="在字段名与类型里搜索，例如 pods / sync / resourceVersion"></div>
        <div id="sBody"></div>
      </div>
    </div>`;
    const list = $("#sList");
    list.innerHTML = D.structs
      .map((s, i) => `<button data-i="${i}" class="${i === 0 ? "on" : ""}">${s.type}<small>${s.fields.length} fields</small></button>`)
      .join("");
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
        <tbody>${rows
          .map((f) => `<tr><td><code>${esc(f.name)}</code></td><td style="font-family:var(--mono);font-size:11.8px">${esc(f.type)}</td><td>${refBadge(s.loc.split(":")[0] + ":" + f.line)}</td></tr>`)
          .join("") || `<tr><td colspan="3"><div class="empty">没有匹配的字段</div></td></tr>`}</tbody>
      </table></div>
      <p style="font-size:12.4px;color:var(--ink-3)">只展示前 ${s.fields.length} 个字段，按源码顺序。点行号复制路径。</p>`;
  }

  /* ---------------- 参数手册 ---------------- */
  const ps = { q: "", c: "all", trap: false, sort: "impact", tab: "curated" };
  function renderParams() {
    const comps = ["all", ...new Set(D.params.map((p) => p.c))];
    $("#p11").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">PARAMETERS</div>
      <h2>${D.params.length} 个值得看的参数，和 ${D.allFlags.length} 个能查的</h2>
      <p>上方是策展表：按「影响大 / 常调 / 易误解」三个维度筛出来的。下方是全量表：脚本把 17 个 options 文件里的 flag 注册全抓了下来，含默认值表达式。</p>
    </div>

    <h3 class="sec">筛选标准 <span class="sub">为什么是这些，不是全部</span></h3>
    <div class="prose"><p>全仓库可注册 flag 有数百个，但生产上真正会动的不到 10%。筛选用三条标准，每条 1–3 分：</p></div>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>标准</th><th>含义</th></tr></thead>
      <tbody>${D.criteria.map((c) => `<tr><td>${c.k}</td><td>${c.x}</td></tr>`).join("")}</tbody>
    </table></div>
    <div class="prose"><p>被排除的典型：<code>--kube-api-qps</code> 这类已废弃但仍存在的（保留是因为排查老集群时会遇到）、纯路径类（<code>--cert-dir</code>）、以及只影响日志格式的。它们的共同点是：改了不出事，但也解决不了问题。</p></div>

    <div class="toolbar">
      <input type="search" id="pQ" placeholder="搜索参数名或说明，例如 watch / eviction / qps">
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

    <h3 class="sec">全量参数表 <span class="sub">${D.allFlags.length} flags · 脚本抓取</span></h3>
    <div class="toolbar">
      <input type="search" id="fQ" placeholder="搜索 flag 名，例如 max / etcd / cache">
      <select id="fC"><option value="all">全部来源</option>${[...new Set(D.allFlags.map((f) => f.c))].map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}</select>
      <span class="cnt" id="fCnt"></span>
    </div>
    <div id="fBody"></div>`;

    $("#pQ").oninput = (e) => { ps.q = e.target.value.trim().toLowerCase(); drawParams(); };
    $("#pC").onchange = (e) => { ps.c = e.target.value; drawParams(); };
    $("#pS").onchange = (e) => { ps.sort = e.target.value; drawParams(); };
    $("#pTrap").onclick = () => {
      ps.trap = !ps.trap;
      $("#pTrap").classList.toggle("on", ps.trap);
      drawParams();
    };
    $("#fQ").oninput = (e) => { drawFlags(e.target.value.trim().toLowerCase(), $("#fC").value); };
    $("#fC").onchange = (e) => { drawFlags($("#fQ").value.trim().toLowerCase(), e.target.value); };
    drawParams();
    drawFlags("", "all");
  }

  function drawParams() {
    let list = D.params.filter((p) => {
      if (ps.c !== "all" && p.c !== ps.c) return false;
      if (ps.trap && !p.T) return false;
      if (ps.q) {
        const hay = (p.n + p.x + p.c + p.d).toLowerCase();
        if (!hay.includes(ps.q)) return false;
      }
      return true;
    });
    const key = ps.sort === "name" ? (p) => p.n : (p) => -(p[ps.sort === "impact" ? "I" : "F"] * 10 + p.I);
    list = list.slice().sort((a, b) => (ps.sort === "name" ? a.n.localeCompare(b.n) : b[ps.sort === "impact" ? "I" : "F"] - a[ps.sort === "impact" ? "I" : "F"]));
    $("#pCnt").textContent = `${list.length} / ${D.params.length}`;
    $("#pBody").innerHTML =
      list
        .map(
          (p) => `<div class="pcard">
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
      </div>`
        )
        .join("") || `<div class="empty">没有符合条件的参数</div>`;
  }

  function drawFlags(q, c) {
    const list = D.allFlags.filter((f) => (c === "all" || f.c === c) && (!q || f.n.toLowerCase().includes(q)));
    $("#fCnt").textContent = `${list.length} / ${D.allFlags.length}`;
    const rows = list.slice(0, 260).map((f) => `<tr>
      <td><code>--${esc(f.n)}</code></td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ink-3)">${esc(f.kind)}</td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ok)">${esc(f.d)}</td>
      <td>${refBadge(f.loc)}</td></tr>`).join("");
    $("#fBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>flag</th><th>类型</th><th>默认值表达式</th><th>定义位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="4"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>
      ${list.length > 260 ? `<p style="font-size:12px;color:var(--ink-3)">仅显示前 260 条，共 ${list.length} 条。用搜索缩小范围。</p>` : ""}`;
  }

  /* ---------------- 特性开关 ---------------- */
  function renderGates() {
    $("#p12").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">FEATURE GATES</div>
      <h2>Go 里没有 <code>#ifdef</code>，只有一张 bool 表</h2>
      <p>${D.meta.gateCount} 个开关，${D.meta.gateOn} 个默认开。这是全站最容易被按 C 直觉理解错的地方：关掉一个 gate，<b>不会</b>让那段代码从二进制里消失。</p>
    </div>

    <div class="prose">
      <p>在 C 里，<code>#ifdef FOOBAR</code> 是预处理阶段的事：不满足条件，那段代码<b>根本不会进编译器</b>，二进制里没有它。Go 没有预处理阶段的这种能力，所以 K8s 的做法是：两份逻辑都编译进去，运行时查一张 map 决定走哪条：</p>
    </div>
    <pre style="background:var(--code);color:#d7e0ea;padding:14px 16px;border-radius:10px;overflow-x:auto;font-family:var(--mono);font-size:12.4px;line-height:1.7"><code>if utilfeature.DefaultFeatureGate.Enabled(features.OpportunisticBatching) {
        // 新路径：两份代码都在二进制里
} else {
        // 旧路径
}</code></pre>
    <div class="prose">
      <p>所以「关掉 gate 能省内存/减小二进制」是错的；「关掉 gate 就不会执行那段代码」才是对的。调试时你甚至可以给已经编译好的二进制传 <code>--feature-gates</code> 来改变行为，这本身就证明了它不是编译期的事。</p>
    </div>
    <div class="note src"><span class="tag">源码明确</span><code>Enabled()</code> 的实现是运行时查 <code>featureGate</code> map；gate 的默认值、引入版本、成熟度都写在同一张表里，见下表行号。</div>

    <div class="toolbar">
      <input type="search" id="gQ" placeholder="搜索 gate 名，例如 PLEG / Batch / Dynamic">
      <select id="gD"><option value="all">全部</option><option value="on">默认开启</option><option value="off">默认关闭</option></select>
      <span class="cnt" id="gCnt"></span>
    </div>
    <div id="gBody"></div>`;
    const draw = () => {
      const q = $("#gQ").value.trim().toLowerCase();
      const d = $("#gD").value;
      const list = D.gates.filter((g) => (!q || g.n.toLowerCase().includes(q)) && (d === "all" || (d === "on") === g.d));
      $("#gCnt").textContent = `${list.length} / ${D.gates.length}`;
      $("#gBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>gate</th><th>默认</th><th>成熟度</th><th>引入版本</th><th>定义位置</th></tr></thead>
        <tbody>${list
          .map(
            (g) => `<tr><td><code>${esc(g.n)}</code></td>
            <td><span class="badge ${g.d ? "b-src" : "b-inf"}">${g.d ? "true" : "false"}</span></td>
            <td style="font-family:var(--mono);font-size:11.6px">${esc(g.stage)}</td>
            <td style="font-family:var(--mono);font-size:11.6px">${esc(g.since)}</td>
            <td>${refBadge(g.loc)}</td></tr>`
          )
          .join("")}</tbody></table></div>`;
    };
    $("#gQ").oninput = draw;
    $("#gD").onchange = draw;
    draw();
  }

  /* ---------------- 术语表 ---------------- */
  function renderGlossary() {
    $("#p13").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">GLOSSARY</div>
      <h2>术语表：先把词对上，再谈机制</h2>
      <p>K8s 的中文资料里，同一个英文词常有三四种译法。这里统一给「英文 → 中文 → 一句话解释」，正文用的都是这套。</p>
    </div>
    <div class="toolbar"><input type="search" id="glQ" placeholder="搜索术语，例如 watch / 驱逐 / cache"></div>
    <div class="gloss" id="glBody"></div>`;
    const draw = () => {
      const q = $("#glQ").value.trim().toLowerCase();
      const list = D.glossary.filter((g) => !q || (g.en + g.cn + g.x).toLowerCase().includes(q));
      $("#glBody").innerHTML =
        list
          .map((g) => `<div class="gcard"><div class="en">${esc(g.en)}</div><div class="cn">${esc(g.cn)}</div><div class="x">${esc(g.x)}</div></div>`)
          .join("") || `<div class="empty">没有匹配的术语</div>`;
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
      <p>这份报告里所有「结论级」的说法都在下面。你可以逐条去核；标「未确认」的就是我没找到证据的，请不要当事实用。</p>
    </div>
    <div class="cards">
      <div class="card"><div class="n" style="color:var(--ok)">${count("源码支撑")}</div><div class="l">源码支撑</div><div class="d">能指到具体代码行为</div></div>
      <div class="card"><div class="n" style="color:var(--accent)">${count("注释说明")}</div><div class="l">注释说明</div><div class="d">作者写在注释里的意图</div></div>
      <div class="card"><div class="n" style="color:var(--infer)">${count("推断")}</div><div class="l">推断</div><div class="d">结构合理但源码未明说</div></div>
      <div class="card"><div class="n" style="color:var(--warn)">${count("未确认")}</div><div class="l">未确认</div><div class="d">没找到，不编</div></div>
    </div>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>结论</th><th>可信度</th><th>依据</th><th>说明</th></tr></thead>
      <tbody>${D.checklist
        .map(
          (i) => `<tr>
          <td>${i.i}</td>
          <td><span class="badge ${cls[i.c] || "b-unk"}">${i.c}</span></td>
          <td style="font-family:var(--mono);font-size:11.6px">${esc(i.loc)}</td>
          <td>${i.n}</td></tr>`
        )
        .join("")}</tbody>
    </table></div>
    <h3 class="sec">这份报告是怎么生成的</h3>
    <div class="prose">
      <ul>
        <li><code>tools/scan.py</code>：扫仓库，产出 <code>data/facts.json</code> —— 139 个符号行号、212 个 flag 注册、89 条默认值赋值、234 个 feature gate、7 个结构体字段、目录体量统计。</li>
        <li><code>tools/refs.py</code>：引用校验层。每次 <code>ref()</code> 都要求符号在扫描结果里；每次 <code>line_ref()</code> 都去读真实文件确认那一行确实包含预期文本。</li>
        <li><code>tools/build_data.py</code>：把人工撰写的讲解与脚本事实装配成 <code>assets/data.js</code>；任一引用对不上，构建直接失败。</li>
      </ul>
      <p>换句话说：<b>这份页面里的行号，是构建时从源码里读出来的</b>。你 clone 的版本如果不同，行号会漂移，但符号名和文件路径仍然有效。</p>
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
    renderGates();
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
