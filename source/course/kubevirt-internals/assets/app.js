/* ============================================================
   KubeVirt 内部机制 · 渲染与交互
   数据全部来自 assets/data.js（由 tools/build_data.py 生成）
   ============================================================ */
(function () {
  const D = window.KV;
  if (!D) {
    document.body.innerHTML =
      '<div style="padding:40px;font-family:monospace;color:#c00">' +
      'data.js 未加载。请先在站点根目录运行 python3 tools/build_data.py</div>';
    return;
  }

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const esc = (s) =>
    String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  /* ---------------- 引用徽标 ---------------- */
  // 路径太长，只显示最后两段 + 行号；点一下复制完整路径
  function refBadge(loc) {
    if (!loc) return "";
    const i = loc.lastIndexOf(":");
    const line = i > 0 ? loc.slice(i + 1) : "";
    const p = i > 0 ? loc.slice(0, i) : loc;
    const seg = p.split("/");
    const short = seg.slice(-2).join("/");
    return `<a class="ref" href="javascript:void(0)" data-full="${esc(loc)}" title="${esc(loc)}（点击复制）">${esc(short)}${line ? ":" + esc(line) : ""}</a>`;
  }

  let toastTimer;
  function toast(msg) {
    let el = $("#toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "toast";
      el.style.cssText =
        "position:fixed;left:50%;bottom:26px;transform:translateX(-50%);background:var(--ink);color:var(--bg);" +
        "padding:8px 14px;border-radius:9px;font-size:12.5px;z-index:99;opacity:0;transition:.2s;" +
        "pointer-events:none;max-width:90vw;overflow:hidden;text-overflow:ellipsis;white-space:nowrap";
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.style.opacity = "1";
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (el.style.opacity = "0"), 1800);
  }

  document.addEventListener("click", (e) => {
    const a = e.target.closest("a.ref");
    if (!a) return;
    const t = a.getAttribute("data-full");
    if (navigator.clipboard) {
      navigator.clipboard.writeText(t).then(
        () => toast("已复制：" + t),
        () => toast(t)
      );
    } else {
      toast(t);
    }
  });

  /* ---------------- 通用块 ---------------- */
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
      default:
        return "";
    }
  }

  /* ---------------- 侧栏与路由 ---------------- */
  function buildNav() {
    $("#nav").innerHTML = D.sections
      .map((s) => {
        const g = s.group ? `<div class="nav-group">${s.group}</div>` : "";
        return `${g}<a href="#${s.id}" data-id="${s.id}"><span class="idx">${s.idx}</span>${s.nav}</a>`;
      })
      .join("");
  }

  function activate(id) {
    if (!D.sections.some((s) => s.id === id)) id = "p0";
    $$("section.page").forEach((p) => p.classList.toggle("active", p.id === id));
    $$("#nav a").forEach((a) => a.classList.toggle("active", a.dataset.id === id));
    const s = D.sections.find((x) => x.id === id);
    $("#crumb").innerHTML = `<b>${s.nav}</b>`;
    window.scrollTo(0, 0);
    requestAnimationFrame(() => window.scrollTo(0, 0));
    if (id === "m2") anim.render();
    closeDrawer();
  }

  /* ---------------- 主题 ---------------- */
  function initTheme() {
    const qp = new URLSearchParams(location.search).get("theme");
    const saved = localStorage.getItem("kv-theme");
    const dark =
      qp === "dark" ? true
      : qp === "light" ? false
      : saved ? saved === "dark"
      : window.matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    updateThemeBtn();
    $("#themeBtn").onclick = () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("kv-theme", next);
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
    const totalLines = m.modules.reduce((a, x) => a + x.lines, 0);

    $("#p0").innerHTML = `
    <div class="hero">
      <div class="kicker">kubevirt · 源码导读 · ${esc(m.head)}</div>
      <h2>它不神秘，<br>它只是把「跑一台虚拟机」拆成了五个进程的接力</h2>
      <p>这份讲义面向「会 C 与 Linux 命令行、能读 Go、但没碰过 KubeVirt」的读者。
         不要求你改源码，只要求读完之后脑子里有一张图：一个 VMI 从 <code>kubectl apply</code>
         到 QEMU 真正跑起来，中间经过谁的手、谁在等谁、卡在哪一环该看哪里。</p>
      <div class="meta-row">
        <span class="pill">commit <b>${esc(m.head)}</b></span>
        <span class="pill">${esc(m.date)}</span>
        <span class="pill"><b>${fmt(m.goFiles)}</b> 个 Go 文件</span>
        <span class="pill">九模块 <b>${fmt(totalLines)}</b> 行</span>
        <span class="pill">主流程 <b>${m.flowTotal}</b> 段</span>
      </div>
    </div>

    <h3 class="sec">全景图 <span class="sub">点任意方块，跳到讲它的那一节</span></h3>
    <div class="arch-wrap">${archSVG()}</div>
    <p class="arch-tip">箭头方向 = 谁向谁发请求。蓝色那条是写路径，也是 02 节动画要走的路线。虚线是 watch（读）方向。</p>
    <p class="scroll-hint">← 图可左右滑动 →</p>

    <div class="cards">
      <div class="card"><div class="n">5</div><div class="l">个独立二进制</div>
        <div class="d">operator / api / controller / handler / launcher，各自编译、各自崩溃、各自重启。</div></div>
      <div class="card"><div class="n">${m.flowTotal}</div><div class="l">段主流程</div>
        <div class="d">全部由脚本从源码校验过，路径与行号在构建时回读确认。</div></div>
      <div class="card"><div class="n">${m.gateCount}</div><div class="l">个 feature gate</div>
        <div class="d">其中 ${m.gateOn} 个默认开启。它们不是编译开关，是运行时分支。</div></div>
      <div class="card"><div class="n">${m.flagCount}</div><div class="l">个命令行参数</div>
        <div class="d">从 ${m.flagFiles.length} 个文件里脚本抓出来的，含默认值表达式与换算结果。</div></div>
    </div>

    <h3 class="sec">三种可信度，全文都标了</h3>
    <div class="legend">
      <span><span class="badge b-src">源码明确</span> 代码里能直接读到的行为</span>
      <span><span class="badge b-cmt">注释原话</span> 作者写在注释里的意图</span>
      <span><span class="badge b-inf">推断</span> 由结构推出，源码没明说</span>
      <span><span class="badge b-unk">未确认</span> 没找到，不编</span>
    </div>
    <div class="prose">
      <p>每条引用后面跟着一个蓝色小徽标，形如 <code>lifecycle.go:73</code>。点一下复制完整路径，
         方便直接 <code>sed -n '73p'</code> 去看。这些行号不是手抄的：<code>tools/scan_flow.py</code>
         扫源码生成阶段表，<code>tools/build_data.py</code> 在装配时逐条回读文件确认该行确实存在，
         对不上就构建失败。</p>
      <p><b>关于「宏与条件编译」</b>：KubeVirt 以 Go 为主，Go 没有 <code>#ifdef</code>。
         它的等价物是 <b>feature gate</b> —— 一个运行时的布尔查表。这一点按 C 的直觉理解必错，
         第 12 节用 ${m.gateCount} 个真实开关讲清楚。</p>
    </div>

    <h3 class="sec">建议的读法</h3>
    <div class="prose">
      <ul>
        <li><b>第一遍（约 40 分钟）</b>：看完这页的图，走一遍 02 节的 ${m.flowTotal} 段动画。
            不要停，不要点引用。目标是建立「谁先后」的时间感。</li>
        <li><b>第二遍（按需）</b>：遇到问题回来查。VMI 一直 Pending → 02 的闸门段 + 03；
            VM 起来了但连不上 → 05 + 06；节点内存被打爆 → 07。</li>
        <li><b>第三遍（动手前）</b>：打开 11 节参数手册，按「易误解」筛一遍。
            线上事故里相当一部分是参数理解错了，不是代码有 bug。</li>
      </ul>
    </div>

    <div class="pager" id="pager"></div>
    <div class="footer">
      数据来源：本地仓库 <code>${esc(m.repo)}</code>，HEAD <code>${esc(m.commit)}</code>（${esc(m.date)}）。
      生成脚本见 <code>tools/</code>：<code>scan_kubevirt.py</code>、<code>scan_flow.py</code>、
      <code>scan_pod_gates.py</code>、<code>scan_params.py</code>、<code>scan_gates.py</code>、
      <code>build_data.py</code>。行号随 commit 漂移，符号名与文件路径相对稳定。
    </div>`;

    drawPager("pager", "p0");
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
    <svg class="arch" viewBox="0 0 920 610" role="img" aria-label="KubeVirt 全景架构图">
      <defs>
        <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--line-2)"/>
        </marker>
        <marker id="ahb" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--accent)"/>
        </marker>
      </defs>

      <!-- 控制面 -->
      <rect class="zone" x="196" y="26" width="490" height="232" rx="14"/>
      <text class="zone-label" x="212" y="46">control plane · 控制面</text>

      ${n(216, 58, 176, 60, "virt-operator", "装 CRD · 管升级", "m1")}
      ${n(408, 58, 176, 60, "virt-api", "admission + subresource", "m4")}
      ${n(216, 138, 176, 60, "virt-controller", "写 Pod 表达意图", "m2")}
      ${n(408, 138, 176, 60, "etcd", "唯一真相（经 apiserver）", "m3")}

      <!-- 客户端 -->
      ${n(24, 58, 148, 56, "kubectl", "标准 REST", "m4")}
      ${n(24, 132, 148, 56, "virtctl", "走 subresource", "m8")}

      <!-- 节点侧 -->
      <rect class="zone" x="196" y="300" width="490" height="284" rx="14"/>
      <text class="zone-label" x="672" y="320" text-anchor="end">node · 每节点一份</text>

      ${n(216, 332, 176, 62, "virt-handler", "DaemonSet · HostPID", "m2")}
      ${n(408, 332, 176, 62, "kubelet", "起 Pod", "m5")}

      <!-- launcher pod 框 -->
      <rect x="216" y="424" width="368" height="140" rx="11"
            fill="none" stroke="var(--accent)" stroke-width="1.2" stroke-dasharray="5 4"/>
      <text class="alabel" x="228" y="442">Pod（每个 VMI 一个）</text>

      ${n(232, 452, 152, 46, "virt-launcher", "compute 容器", "m5")}
      ${n(400, 452, 168, 46, "libvirt", "管 domain", "m5")}
      ${n(232, 512, 152, 40, "QEMU", "真正跑 vCPU", "m5")}
      ${n(400, 512, 168, 40, "domain XML", "VMI 翻译而来", "m5")}

      <!-- 写路径（蓝） -->
      <path class="arrow hot" d="M172 86 H210" marker-end="url(#ahb)"/>
      <text class="alabel" x="176" y="79">POST</text>
      <path class="arrow hot" d="M172 160 C 188 160, 196 130, 212 122" marker-end="url(#ahb)"/>
      <path class="arrow hot" d="M392 88 H402" marker-end="url(#ahb)"/>

      <!-- watch（虚线） -->
      <path class="arrow" d="M300 138 V 122" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="306" y="116">watch</text>
      <path class="arrow" d="M304 332 V 202" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="310" y="264">读 VMI / 写 status</text>
      <path class="arrow" d="M496 332 V 202" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="502" y="270">Pod</text>

      <!-- 节点内 -->
      <path class="arrow hot" d="M304 394 V 448" marker-end="url(#ahb)"/>
      <text class="alabel" x="310" y="420">gRPC</text>
      <path class="arrow" d="M388 475 H396" marker-end="url(#ah)"/>
      <path class="arrow" d="M308 498 V 508" marker-end="url(#ah)"/>
      <text class="alabel" x="314" y="508">create</text>
      <path class="arrow" d="M484 498 V 508" marker-end="url(#ah)" stroke-dasharray="3 3"/>
    </svg>`;
  }

  function initArch() {
    document.addEventListener("click", (e) => {
      const g = e.target.closest(".arch .node");
      if (!g) return;
      $$(".arch .node").forEach((x) => x.classList.remove("sel"));
      g.classList.add("sel");
      if (g.dataset.m) location.hash = "#" + g.dataset.m;
    });
    document.addEventListener("mouseover", (e) => {
      const g = e.target.closest(".arch .node");
      if (!g) return;
      const s = D.sections.find((x) => x.id === g.dataset.m);
      if (s) $("#crumb").innerHTML = `<b>${g.dataset.name}</b> · 见 ${s.idx} ${s.nav}`;
    });
  }

  /* ---------------- 模块页 ---------------- */
  function renderModules() {
    D.modules.forEach((m) => {
      const host = document.getElementById(m.id);
      if (!host) return;
      host.innerHTML = `
      <div class="hero">
        <div class="kicker">${m.id.toUpperCase()} · ${esc(m.tag)}</div>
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
            (p) => `<tr>
              <td><code>${esc(p.name)}</code></td>
              <td><code style="color:var(--ok)">${esc(p.default)}</code></td>
              <td>${p.note}</td>
              <td>${refBadge(p.loc)}</td></tr>`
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
      <div class="pager" id="pager-${m.id}"></div>`;
      drawPager("pager-" + m.id, m.id);
    });
  }

  function drawPager(elId, curId) {
    const el = document.getElementById(elId);
    if (!el) return;
    const i = D.sections.findIndex((x) => x.id === curId);
    const prev = D.sections[i - 1];
    const next = D.sections[i + 1];
    el.innerHTML =
      (prev ? `<a href="#${prev.id}">← ${prev.idx} ${prev.nav}</a>` : "<span></span>") +
      (next ? `<a href="#${next.id}">${next.idx} ${next.nav} →</a>` : "<span></span>");
  }

  /* ---------------- 主流程动画 ---------------- */
  function flowAnimHTML() {
    const n = D.steps.length;
    return `
    <h3 class="sec">分步动画 <span class="sub">${n} 段 · 单步 / 自动 / 快慢路径</span></h3>
    <div class="anim" id="anim">
      <div class="anim-head">
        <div class="t">第 <b id="aCur">1</b> / ${n} 段 · <span id="aPhase">请求</span></div>
        <div class="seg" id="aPath">
          <button data-path="normal" class="on">全流程</button>
          <button data-path="fast">稳态同步</button>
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
    </div>
    <div class="note infer"><span class="tag">怎么读</span>
      「稳态同步」只保留 VMI 已存在时每轮真正跑的那几段——正常运行时 virt-controller 每收到一次事件就走这条路，
      不重新建 Pod。这才是日常状态，而不是创建流程。</div>`;
  }

  const anim = {
    i: 0,
    timer: null,
    playing: false,
    path: "normal",
    speed: "slow",
    get steps() {
      return D.steps;
    },
    get list() {
      return this.path === "fast" ? this.steps.filter((s) => s.fast) : this.steps;
    },
    stop() {
      this.playing = false;
      clearInterval(this.timer);
      this.timer = null;
      const b = $("#aPlay");
      if (b) b.textContent = "▶ 自动播放";
    },
    render() {
      const dots = $("#aDots");
      if (!dots) return;
      const all = this.steps;

      dots.innerHTML = all
        .map((s) => {
          const dim = this.path === "fast" && !s.fast;
          return `<div class="dot ${s.fast ? "fast" : ""} ${dim ? "skip" : ""}" data-i="${s.n - 1}"
                    title="${esc(s.n + ". " + s.title)}">${s.n}</div>`;
        })
        .join("");

      const phases = [...new Set(all.map((s) => s.phase))];
      const cur = this.list[Math.min(this.i, this.list.length - 1)];
      $("#aPhases").innerHTML = phases
        .map((p) => `<span class="phase ${cur && cur.phase === p ? "on" : ""}">${p}</span>`)
        .join("");

      const s = cur;
      const skipNote =
        this.path === "fast" && !s.fast
          ? `<div class="note warn" style="margin:10px 0 0"><span class="tag">注意</span>稳态同步路径不经过这一步。</div>`
          : "";

      const gatesHTML =
        s.gates && s.gates.length
          ? `<div style="margin-top:12px">
               <div style="font-size:12.4px;color:var(--ink-3);margin-bottom:6px">
                 该分支内共 <b style="color:var(--ink)">${s.gateTotal}</b> 个提前返回点，
                 其中 <b style="color:var(--warn)">${s.gateDelayed}</b> 个是显式「延迟创建」（写 Delaying 日志），
                 其余为保护性返回。下面按代码顺序列出：
               </div>
               <div class="gate-list">
                 ${s.gates
                   .map(
                     (g, i) => `<div class="gate-item ${g.delay ? "delay" : "protect"}">
                       <span class="gno">${i + 1}</span>
                       <span class="gkind">${g.delay ? "延迟" : "保护"}</span>
                       <span class="gcond">${esc(g.cond)}</span>
                     </div>`
                   )
                   .join("")}
               </div>
               <div style="font-size:11.8px;color:var(--ink-3);margin-top:7px">
                 清单由 <code>tools/scan_pod_gates.py</code> 逐行解析生成，不是手数。
               </div>
             </div>`
          : "";

      $("#aCard").innerHTML = `
        <div class="h">
          <span class="no">${s.n}</span>
          <span class="actor">${esc(s.actor)}</span>
          ${s.fast ? `<span class="fast-tag">稳态也走</span>` : ""}
          <h5>${esc(s.title)}</h5>
        </div>
        <div class="io">${esc(s.io)}</div>
        <div class="why">${s.why}</div>
        ${gatesHTML}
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
      const pos = all.findIndex((x) => x.n === s.n);
      $("#aFill").style.width = (pos / Math.max(1, all.length - 1)) * 100 + "%";
      $("#aPrev").disabled = this.i === 0;
      $("#aNext").disabled = this.i >= this.list.length - 1;
    },
    next() {
      if (this.i < this.list.length - 1) {
        this.i++;
        this.render();
      } else this.stop();
    },
    prev() {
      if (this.i > 0) {
        this.i--;
        this.render();
      }
    },
    play() {
      if (this.playing) {
        this.stop();
        return;
      }
      if (this.i >= this.list.length - 1) this.i = 0;
      this.playing = true;
      $("#aPlay").textContent = "⏸ 暂停";
      this.render();
      const tick = () => {
        if (this.i >= this.list.length - 1) {
          this.stop();
          return;
        }
        this.next();
      };
      this.timer = setInterval(tick, this.speed === "fast" ? 1100 : 2600);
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
      else if (t.id === "aReset") {
        anim.stop();
        anim.i = 0;
        anim.render();
      } else if (t.closest("#aPath button")) {
        $$("#aPath button").forEach((b) => b.classList.toggle("on", b === t));
        anim.path = t.dataset.path;
        anim.stop();
        anim.i = 0;
        anim.render();
      } else if (t.closest("#aSpeed button")) {
        $$("#aSpeed button").forEach((b) => b.classList.toggle("on", b === t));
        anim.speed = t.dataset.speed;
        if (anim.playing) {
          anim.stop();
          anim.play();
        }
      } else if (t.classList.contains("dot")) {
        const n = +t.dataset.i;
        const p = anim.list.findIndex((x) => x.n - 1 === n);
        if (p >= 0) {
          anim.i = p;
          anim.render();
        }
      }
    });
    // 切到别的页就停止播放，避免后台空转
    window.addEventListener("hashchange", () => {
      if (location.hash.slice(1) !== "m2") anim.stop();
    });
  }

  /* ---------------- 结构体浏览器 ---------------- */
  const st = { sel: 0, q: "" };

  function renderStructs() {
    const host = $("#p10");
    if (!host) return;
    host.innerHTML = `
    <div class="hero">
      <div class="kicker">DATA STRUCTURES</div>
      <h2>几个结构体，装下整个 API 面</h2>
      <p>这里不列全部字段（仅 VMI spec 就有二十多个顶层字段，KubeVirtConfiguration 有四十多个），
         只列与「请求怎么走」「状态存哪」「排障看什么」直接相关的。字段名与行号由脚本从
         <code>types.go</code> 解析，不是手抄。</p>
    </div>
    <div class="split">
      <div class="tlist" id="sList"></div>
      <div>
        <div class="toolbar">
          <input type="search" id="sQ" placeholder="在字段名与类型里搜索，例如 cpu / memory / phase / condition">
        </div>
        <div id="sBody"></div>
      </div>
    </div>`;

    $("#sList").innerHTML = D.structs
      .map(
        (s, i) => `<button data-i="${i}" class="${i === 0 ? "on" : ""}">${esc(s.type)}
          <small>${s.fields.length} 个字段</small></button>`
      )
      .join("");

    $("#sList").onclick = (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      st.sel = +b.dataset.i;
      $$("#sList button").forEach((x) => x.classList.toggle("on", x === b));
      drawStruct();
    };
    $("#sQ").oninput = (e) => {
      st.q = e.target.value.trim().toLowerCase();
      drawStruct();
    };
    drawStruct();
  }

  function drawStruct() {
    const s = D.structs[st.sel];
    if (!s) return;
    const q = st.q;
    const rows = s.fields.filter(
      (f) => !q || f.name.toLowerCase().includes(q) || f.type.toLowerCase().includes(q) || f.json.toLowerCase().includes(q)
    );
    const file = s.loc.slice(0, s.loc.lastIndexOf(":"));
    $("#sBody").innerHTML = `
      <div class="pcard">
        <div class="top"><span class="nm">type ${esc(s.type)} struct</span><span class="cp">${refBadge(s.loc)}</span></div>
        <div class="x">${s.note}</div>
      </div>
      <div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>字段</th><th>Go 类型</th><th>JSON</th><th>行号</th></tr></thead>
        <tbody>${
          rows
            .map(
              (f) => `<tr>
                <td><code>${esc(f.name)}</code></td>
                <td style="font-family:var(--mono);font-size:11.6px">${esc(f.type)}</td>
                <td style="font-family:var(--mono);font-size:11.6px;color:var(--ink-3)">${esc(f.json)}</td>
                <td>${refBadge(file + ":" + f.line)}</td></tr>`
            )
            .join("") || `<tr><td colspan="4"><div class="empty">没有匹配的字段</div></td></tr>`
        }</tbody>
      </table></div>
      <p style="font-size:12.2px;color:var(--ink-3)">
        展示 ${rows.length} / ${s.fields.length} 个字段（脚本最多采集 40 个），按源码顺序。点行号复制路径。
      </p>`;
  }

  /* ---------------- 参数手册 ---------------- */
  const ps = { q: "", c: "all", trap: false, sort: "impact" };

  function renderParams() {
    const host = $("#p11");
    if (!host) return;
    const comps = ["all", ...new Set(D.params.map((p) => p.c))];
    const allComps = [...new Set(D.allFlags.map((f) => f.c))];

    host.innerHTML = `
    <div class="hero">
      <div class="kicker">PARAMETERS</div>
      <h2>${D.params.length} 个值得看的参数，和 ${D.allFlags.length} 个能查的</h2>
      <p>上面是策展表：按「影响大 / 常调 / 易误解」三条标准筛出来的。下面是全量表：
         脚本把 ${D.meta.flagFiles.length} 个文件里注册的 flag 全抓了下来，含默认值原表达式与换算结果。</p>
    </div>

    <h3 class="sec">筛选标准 <span class="sub">为什么是这些，不是全部</span></h3>
    <div class="prose"><p>全仓库可注册的 flag 有 ${D.allFlags.length} 个（本讲义覆盖的五个组件），
      但生产上真正会动的不到两成。筛选用三条标准：</p></div>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>标准</th><th>含义</th></tr></thead>
      <tbody>${D.criteria.map((c) => `<tr><td><b>${c.k}</b></td><td>${c.x}</td></tr>`).join("")}</tbody>
    </table></div>
    <div class="prose"><p>被排除的典型：纯路径类（<code>--tls-cert-file</code> 这类只影响装在哪）、
      只影响 metrics 前缀的、以及 <code>--additional-launcher-annotations-sync</code> 这种
      只在特定集成场景才用到的。它们的共同点是：改了不出事，但也解决不了问题。</p></div>

    <div class="toolbar">
      <input type="search" id="pQ" placeholder="搜索参数名或说明，例如 timeout / thread / memory">
      <select id="pC"><option value="all">全部组件</option>${comps
        .slice(1)
        .map((c) => `<option value="${esc(c)}">${esc(c)}</option>`)
        .join("")}</select>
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

    <h3 class="sec">全量参数表 <span class="sub">${D.allFlags.length} 个 flag · 脚本抓取</span></h3>
    <div class="toolbar">
      <input type="search" id="fQ" placeholder="搜索 flag 名，例如 max / migration / console">
      <select id="fC"><option value="all">全部组件</option>${allComps
        .map((c) => `<option value="${esc(c)}">${esc(c)}</option>`)
        .join("")}</select>
      <span class="cnt" id="fCnt"></span>
    </div>
    <div id="fBody"></div>

    <div class="note warn"><span class="tag">注意</span>
      默认值来自源码里的注册语句。像 <code>disk-memory-limit</code> 这种默认值是
      <code>virtconfig.DefaultDiskVerificationMemoryLimitBytes</code> 的跨包符号，脚本不去猜它的值，
      原样保留——要确认就点旁边的行号去看，或看第 03 节里对应常量的定义。</div>`;

    $("#pQ").oninput = (e) => {
      ps.q = e.target.value.trim().toLowerCase();
      drawParams();
    };
    $("#pC").onchange = (e) => {
      ps.c = e.target.value;
      drawParams();
    };
    $("#pS").onchange = (e) => {
      ps.sort = e.target.value;
      drawParams();
    };
    $("#pTrap").onclick = () => {
      ps.trap = !ps.trap;
      $("#pTrap").classList.toggle("on", ps.trap);
      drawParams();
    };
    $("#fQ").oninput = (e) => drawFlags(e.target.value.trim().toLowerCase(), $("#fC").value);
    $("#fC").onchange = (e) => drawFlags($("#fQ").value.trim().toLowerCase(), e.target.value);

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

    if (ps.sort === "name") list = list.slice().sort((a, b) => a.n.localeCompare(b.n) || a.c.localeCompare(b.c));
    else if (ps.sort === "freq") list = list.slice().sort((a, b) => b.F - a.F || b.I - a.I || a.n.localeCompare(b.n));
    else list = list.slice().sort((a, b) => b.I - a.I || b.F - a.F || a.n.localeCompare(b.n) || a.c.localeCompare(b.c));

    // 同名参数出现在多个组件里时加一句提示：这不是重复项
    const nameCount = {};
    D.params.forEach((p) => (nameCount[p.n] = (nameCount[p.n] || 0) + 1));

    $("#pCnt").textContent = `${list.length} / ${D.params.length}`;
    $("#pBody").innerHTML =
      list
        .map((p) => {
          const dup =
            nameCount[p.n] > 1
              ? `<div style="font-size:11.4px;color:var(--warn);margin-top:5px">
                   注意：${nameCount[p.n]} 个组件都注册了 <code>${esc(p.n)}</code>，语义与默认值不同，改之前确认是哪一个。
                 </div>`
              : "";
          return `<div class="pcard">
        <div class="top">
          <span class="nm">--${esc(p.n)}</span>
          <span class="dv">${esc(p.d)}</span>
          <span class="cp">${esc(p.c)}</span>
        </div>
        <div class="x">${esc(p.x)}</div>
        ${dup}
        <div class="scores">
          <span class="sc ${p.I === 3 ? "hi" : ""}">影响 ${p.I}/3</span>
          <span class="sc ${p.F === 3 ? "hi" : ""}">常调 ${p.F}/3</span>
          ${p.T ? `<span class="sc trap">易误解</span>` : ""}
          <span style="flex:1"></span>
          ${refBadge(p.loc)}
        </div>
      </div>`;
        })
        .join("") || `<div class="empty">没有符合条件的参数</div>`;
  }

  function drawFlags(q, c) {
    const list = D.allFlags.filter(
      (f) => (c === "all" || f.c === c) && (!q || f.n.toLowerCase().includes(q))
    );
    $("#fCnt").textContent = `${list.length} / ${D.allFlags.length}`;
    const rows = list
      .slice(0, 300)
      .map(
        (f) => `<tr>
        <td><code>--${esc(f.n)}</code></td>
        <td style="font-family:var(--mono);font-size:11.6px;color:var(--ink-3)">${esc(f.kind)}</td>
        <td style="font-family:var(--mono);font-size:11.6px;color:var(--ok)">${esc(f.d)}</td>
        <td style="font-family:var(--mono);font-size:11.6px">${esc(f.c)}</td>
        <td>${refBadge(f.loc)}</td></tr>`
      )
      .join("");
    $("#fBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>flag</th><th>类型</th><th>默认值</th><th>组件</th><th>定义位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="5"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>
      ${list.length > 300 ? `<p style="font-size:12px;color:var(--ink-3)">仅显示前 300 条，共 ${list.length} 条。用搜索缩小范围。</p>` : ""}`;
  }

  /* ---------------- 特性开关 ---------------- */
  function renderGates() {
    const host = $("#p12");
    if (!host) return;
    host.innerHTML = `
    <div class="hero">
      <div class="kicker">FEATURE GATES</div>
      <h2>Go 里没有 <code>#ifdef</code>，只有一张 bool 表</h2>
      <p>${D.meta.gateCount} 个开关，${D.meta.gateOn} 个默认开启。这是最容易被按 C 直觉理解错的地方：
         关掉一个 gate，<b>不会</b>让那段代码从二进制里消失。</p>
    </div>

    <div class="prose">
      <p>在 C 里，<code>#ifdef FOOBAR</code> 是预处理阶段的事：条件不满足，那段代码根本不会进编译器，
         二进制里没有它。Go 没有这种预处理能力，所以 KubeVirt 的做法是：两份逻辑都编译进去，
         运行时查一张 map 决定走哪条：</p>
    </div>
    <pre class="code"><code><span class="kw">if</span> utilfeature.DefaultFeatureGate.Enabled(features.SomeGate) {
    <span class="cm">// 新路径：两份代码都在同一个二进制里</span>
} <span class="kw">else</span> {
    <span class="cm">// 旧路径</span>
}</code></pre>
    <div class="prose">
      <p>所以「关掉 gate 能减小二进制」是错的；「关掉 gate 那段逻辑不执行」才是对的。
         调试时你甚至可以给已经编译好的二进制传 <code>--feature-gates</code> 改变行为，
         这本身就证明它不是编译期的事。</p>
      <p>对排障的实际意义：<b>同一个版本、同一个镜像，行为可能不同</b>。先
         <code>kubectl get kubevirt -o yaml</code> 看 <code>spec.configuration.developerConfiguration.featureGates</code>，
         再谈代码逻辑。</p>
    </div>

    <div class="note src"><span class="tag">源码明确</span>
      gate 的注册分两个文件：<code>active.go</code>（仍在演进的）与 <code>inactive.go</code>
      （已 GA / 废弃 / 停用的）。下面每行的行号指向 <code>RegisterFeatureGate</code> 调用处，
      点开就能看到它的 State 与 Message。</div>

    <div class="toolbar">
      <input type="search" id="gQ" placeholder="搜索 gate 名，例如 Memory / Migration / VSOCK">
      <select id="gD">
        <option value="all">全部状态</option>
        <option value="Alpha">Alpha（默认关）</option>
        <option value="Beta">Beta（默认开）</option>
        <option value="GA">GA（已转正）</option>
        <option value="Deprecated">Deprecated</option>
        <option value="Discontinued">Discontinued</option>
      </select>
      <span class="cnt" id="gCnt"></span>
    </div>
    <div id="gBody"></div>`;

    const draw = () => {
      const q = $("#gQ").value.trim().toLowerCase();
      const d = $("#gD").value;
      const list = D.gates.filter(
        (g) => (d === "all" || g.stage === d) && (!q || (g.n + g.desc).toLowerCase().includes(q))
      );
      $("#gCnt").textContent = `${list.length} / ${D.gates.length}`;
      const cls = { Alpha: "b-unk", Beta: "b-src", GA: "b-cmt", Deprecated: "b-inf", Discontinued: "b-inf" };
      $("#gBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>gate</th><th>状态</th><th>引入</th><th>源码注释摘要</th><th>定义位置</th></tr></thead>
        <tbody>${
          list
            .map(
              (g) => `<tr>
            <td><code>${esc(g.n)}</code></td>
            <td><span class="badge ${cls[g.stage] || "b-unk"}">${esc(g.stage)}</span></td>
            <td style="font-family:var(--mono);font-size:11.4px;color:var(--ink-3)">${esc(g.since || "—")}</td>
            <td>${esc(g.desc || "（注释未说明用途）")}</td>
            <td>${refBadge(g.loc)}</td></tr>`
            )
            .join("") || `<tr><td colspan="5"><div class="empty">没有匹配</div></td></tr>`
        }</tbody></table></div>`;
    };
    $("#gQ").oninput = draw;
    $("#gD").onchange = draw;
    draw();
  }

  /* ---------------- 术语表 ---------------- */
  function renderGlossary() {
    const host = $("#p13");
    if (!host) return;
    host.innerHTML = `
    <div class="hero">
      <div class="kicker">GLOSSARY</div>
      <h2>术语表：先把词对上，再谈机制</h2>
      <p>KubeVirt 的中文资料里，同一个英文词常有三四种译法。这里统一给「英文 → 中文 → 一句话解释」，
         正文用的都是这套。</p>
    </div>
    <div class="toolbar">
      <input type="search" id="glQ" placeholder="搜索术语，例如 informer / domain / 迁移">
    </div>
    <div class="gloss" id="glBody"></div>`;

    const draw = () => {
      const q = $("#glQ").value.trim().toLowerCase();
      const list = D.glossary.filter((g) => !q || (g.en + g.cn + g.x).toLowerCase().includes(q));
      $("#glBody").innerHTML =
        list
          .map(
            (g) => `<div class="gcard">
              <div class="en">${esc(g.en)}</div>
              <div class="cn">${esc(g.cn)}</div>
              <div class="x">${esc(g.x)}</div></div>`
          )
          .join("") || `<div class="empty">没有匹配的术语</div>`;
    };
    $("#glQ").oninput = draw;
    draw();
  }

  /* ---------------- 自检清单 ---------------- */
  function renderChecklist() {
    const host = $("#p14");
    if (!host) return;
    const m = D.meta;
    const gateStep = D.steps.find((s) => s.id === "gate") || {};
    const items = [
      ["五个进程各自职责与工作负载类型",
       "源码支撑",
       "kv_content.py / deployments.go",
       "virt-api 与 virt-controller 是 Deployment（副本 2 + 反亲和），virt-handler 是 DaemonSet 且 HostPID=true，virt-launcher 是每 VMI 一个 Pod。"],
      ["virt-controller 选主、virt-api 不选主",
       "源码支撑",
       "watch/application.go / pkg/virt-api/api.go",
       "controller 里有 leaderElector + Lease 锁；api.go 里搜不到 leaderElect 相关符号。"],
      ["主流程共 13 段，其中 4 段属于稳态同步也会走的",
       "源码支撑",
       `data/flow.json（${m.flowVerified}/${m.flowTotal} 校验通过）`,
       "每段都有文件、符号、行号三元组，构建时逐条回读校验。"],
      ["Pod 创建分支内有 " + (gateStep.gateTotal || 0) + " 个提前返回点，其中 " + (gateStep.gateDelayed || 0) + " 个是显式延迟",
       "源码支撑",
       "data/pod_gates.json（scan_pod_gates.py 逐行解析）",
       "这一项最初我手写成「7 道闸门」，脚本解析后修正为实际数量。"],
      ["gRPC 服务端方法叫 SyncVirtualMachine，不是 SyncVMI",
       "源码支撑",
       "cmd-server/server.go:243 / manager.go:1795",
       "两个名字分属不同层：前者是 gRPC 方法，后者是 DomainManager 接口方法。搜错名字会以为没有实现。"],
      ["launcher 的 --qemu-timeout 实际不是固定 240 秒",
       "源码支撑",
       "template.go:generateQemuTimeoutWithJitter",
       "渲染时把 launcher-qemu-timeout 基准值加 0~119 秒随机抖动。"],
      ["feature gate 是运行时查表，不是编译开关",
       "源码支撑",
       "RegisterFeatureGate 调用 + Enabled() 实现",
       `共 ${m.gateCount} 个 gate，${m.gateOn} 个默认开。同一个二进制行为可不同，取决于 CR 里的配置。`],
      ["参数默认值全部来自源码注册语句",
       "源码支撑",
       `data/params.json（${m.flagCount} 个 flag）`,
       "跨包常量（如 disk-memory-limit）保留符号原文，脚本不猜值。"],
      ["memory overhead 显式加到 Pod request 上",
       "源码支撑",
       "template.go:RenderLaunchManifest",
       "先 CalculateMemoryOverhead，再传给 renderLaunchManifest；不算这笔账节点会 OOM。"],
      ["VMI 的 Pending 与 Scheduling 是两个不同阶段",
       "源码支撑",
       "types.go 的 Phase 常量注释 / lifecycle.go:updateStatus",
       "Pending = Pod 还没建出来；Scheduling = Pod 已存在但未被调度。排障入口不同。"],
      ["virt-handler 与 virt-launcher 通过 unix socket 上的 gRPC 通信",
       "源码支撑",
       "cmd-client/client.go / cmd-server/server.go",
       "socket 名 launcher-sock，路径按 podUID 拼；另有 launcher-unresponsive 标记文件用于心跳失败判定。"],
      ["controller 用 expectations 避免重复创建",
       "源码支撑",
       "vmi.go:execute 的三重 SatisfiedExpectations",
       "VMI / Pod / PVC 各一套。不满足时用 AddAfter 兜底重入队，不会永久卡住。"],
      ["「关掉 gate 能省内存/减小二进制」",
       "推断（常见误解）",
       "—",
       "代码里两份分支都存在，关掉只影响执行路径。没有实测过二进制体积差异，此处只是逻辑推断。"],
      ["各闸门返回后多久会重试",
       "未在源码中确认",
       "—",
       "不同闸门的重试方式不一致：有的 return nil（等下次 watch 事件），有的返回 SyncError（走 rate limited 队列），有的显式 AddAfter。正文未逐个断言具体间隔，需要时请按行号自行核对。"],
      ["virt-api 的默认副本数为何是 2",
       "推断",
       "deployments.go:newBaseDeployment",
       "源码只写了 Replicas: 2 并配了反亲和，没有注释解释原因。合理推断是高可用 + 滚动升级不中断 webhook，但源码未明说。"],

      /* ---- m3 存储与配置层 ---- */
      ["VMI 的默认值总入口在 pkg/defaults，不在 staging API 包",
       "源码支撑",
       "pkg/defaults/defaults.go:SetDefaultVirtualMachineInstanceSpec",
       "很多人去 staging/src/kubevirt.io/api/... 里找默认值，那里只有类型定义和常量，没有 SetDefault 实现。"],
      ["只写 volumes 不写 disks 也能启动，因为默认值会补 Disk",
       "源码支撑",
       "pkg/storage/vmispec/defaults.go:SetDefaultVolumeDisk",
       "函数只做一件事：volumes 里有、disks 里没有的，补一个只带 Name 的 Disk 条目。"],
      ["WaitForFirstConsumer 的 PVC 会被当作「可继续」而不是「未就绪」",
       "源码支撑",
       "pkg/virt-controller/watch/vmi/datavolumes.go:areDataVolumesReady",
       "否则会死锁：Pod 等 PVC 绑定，PVC 等 Pod 出现。代码把 wffc 单独返回并参与判断。"],
      ["VM 的后端状态（EFI/TPM）放在名为 persistent-state-for-<vm> 的 PVC 里",
       "源码支撑",
       "pkg/storage/backend-storage/backend-storage.go:PVCPrefix / basePVC",
       "PVCPrefix 常量值是 \"persistent-state-for\"，basePVC 拼成 PVCPrefix + \"-\" + vmi.Name。"],
      ["特性开关的两份注册文件是 active.go / inactive.go",
       "源码支撑",
       "pkg/virt-config/featuregate/active.go / inactive.go",
       "active 是当前可用的 gate，inactive 是已废弃/已 GA 化的。两者都在编译产物里，运行时查表决定行为。"],

      /* ---- m4 协议栈与准入 ---- */
      ["virt-api 一共注册了 48 条 subresource 路由",
       "源码支撑",
       "pkg/virt-api/api.go:composeSubresources（脚本统计 subws.Route 出现次数）",
       "这个数字随版本变化，写在这里是为了让你知道「动作清单」在哪里读，不要当 API 契约。"],
      ["console 不通要查 virt-api 的 Service，而不是 CRD",
       "源码支撑",
       "pkg/virt-api/api.go:composeSubresources + rest/streamer.go:Handle",
       "subresource 走 APIService 聚合，apiserver 只做代理。CRD 层完全没参与。"],
      ["subresource 的 RBAC 资源名带子资源后缀",
       "源码支撑",
       "pkg/virt-api/rest/authorizer.go:generateAccessReview",
       "所以授权要写 virtualmachineinstances/console，只给 virtualmachineinstances 会 403。"],
      ["webhook 校验失败返回 422 而不是 500",
       "源码支撑",
       "pkg/util/webhooks/validating-webhooks/validating-webhook.go",
       "构造 StatusReasonInvalid + Code 422，并把每条违规放进 Details.Causes。"],
      ["mutator 会给 VMI 加 finalizer",
       "源码支撑",
       "pkg/virt-api/webhooks/mutating-webhook/mutators/vmi-mutator.go:Mutate",
       "这是「kubectl delete vmi 后对象还挂在 Terminating」的直接原因。"],
      ["webhook 与 controller 的先后顺序",
       "源码支撑",
       "admission 在写 etcd 前，controller 在 watch 到事件后",
       "这一步区分很重要：webhook 拒绝时对象根本不存在；controller 出错时对象已存在但状态不对。"],

      /* ---- m5 执行引擎 ---- */
      ["VMI spec → domain 的翻译是一条 Configurator 流水线",
       "源码支撑",
       "pkg/virt-launcher/virtwrap/converter/converter.go:Convert_v1_VirtualMachineInstance_To_api_Domain",
       "数字由 tools/scan_configurators.py 数出来：30 个列表项 + 末尾按 HypervisorName 追加的 1 个 = 31。"
       + "这一项最初我手写成「34 个」，脚本数完发现是 31——手写数字就是这么不可靠。"],
      ["Configurator 的顺序有依赖，不能随便调",
       "推断",
       "converter.go 里切片顺序 + 各 Configurator 的副作用",
       "源码没有注释说明顺序约束。这是从「memoryBacking 必须先于 memory」「controllers 要引用已存在的 disk」推断出来的，"
       + "逻辑上成立但源码未明写。"],
      ["SyncVMI 是幂等的：先查已有 domain 再决定 create 还是 update",
       "源码支撑",
       "pkg/virt-launcher/virtwrap/manager.go:lookupOrCreateVirDomain",
       "先 LookupDomainByName，找到就 update，找不到才 define。所以重复同步不会重启 VM。"],
      ["cloud-init 内容是在启动前生成成 ISO 挂上去的",
       "源码支撑",
       "pkg/virt-launcher/virtwrap/manager.go:startDomain → generateCloudInitISO",
       "这解释了为什么改 cloud-init 内容通常要重启 VM：盘在启动时已挂载。"],
      ["KubeVirt 不直接生成 QEMU 命令行",
       "源码支撑",
       "pkg/virt-launcher/virtwrap/cli/libvirt.go:Connection",
       "所有操作都通过 libvirt 的 API。QEMU 命令行由 libvirt 生成，不在 launcher 日志里。"],

      /* ---- m6 高性能路径 ---- */
      ["网络多队列的队列数等于 vCPU 数（上限 256）",
       "源码支撑",
       "pkg/virt-launcher/virtwrap/converter/network/virtio-queues.go:NetworkQueuesCapacity",
       "queueNumber = CalculateRequestedVCPUs(...)，再 cap 到 MultiQueueMaxQueues = 256。"],
      ["不开多队列时 interface 的 driver 是 nil（即不用 vhost）",
       "源码支撑",
       "pkg/virt-launcher/virtwrap/converter/network/configurator.go:newVirtioDriver",
       "只有 queueCount > 0 或需要 IOMMU 时才构造 driver；否则返回 nil。"],
      ["大页必须在 Pod 资源与 domain 两处都声明",
       "源码支撑",
       "services/renderresources.go:WithHugePages + converter/compute/memory_backing.go:MemoryBackingConfigurator",
       "Pod 侧申请 hugepages-2Mi 让调度与 kubelet 认账；domain 侧写 memoryBacking 让 QEMU 真用大页。缺一处都不算生效。"],
      ["IO 线程池上限是 8，取 min(autoThreads, vcpus, 8)",
       "源码支撑",
       "pkg/virt-launcher/virtwrap/converter/iothreads/iothreads.go:AutoPoolSize",
       "常量 AutoThreadPoolMax = 8。三个约束取最小值。"],
      ["CPU 绑核是「Pod QoS + kubelet CPU Manager + handler 传 CPUSet + domain cputune」四段链路",
       "推断（链路拼接）",
       "renderresources.go:WithoutDedicatedCPU / detection.go / vcpu.go:AdjustDomainForTopologyAndCPUSet",
       "每一段都有源码支撑，但源码里没有一处完整描述这条链路。四段串起来是我按调用关系推的，"
       + "中间任何一段失效都会静默退化，这一点代码里也没有断言。"],

      /* ---- m7 资源控制 ---- */
      ["CPU request 会除以 cpuAllocationRatio（默认 10）",
       "源码支撑",
       "pkg/virt-controller/services/renderresources.go:WithoutDedicatedCPU",
       "request = (vcpus + ioThreadCPUs) / ratio；小于 1 核时转成毫核字符串。"],
      ["迁移有两道并发闸：集群级与节点级",
       "源码支撑",
       "pkg/virt-controller/watch/migration/migration.go（两段连续的 if 检查）",
       "超过限制时是 AddWithOpts 延迟重入队，不写失败事件——所以表现是「排队」而不是「失败」。"],
      ["cgroup 配置由 virt-handler 做，不是 launcher 自己做",
       "源码支撑",
       "pkg/virt-handler/cgroup/cgroup.go:NewManagerFromVM + isolation/detector.go",
       "launcher 在容器里看不到宿主上自己的 cgroup 路径也没权限改；handler 有 HostPID 与特权。"],
      ["handler 靠「扫 /proc/*/fd 找谁打开了 launcher socket」来定位进程",
       "源码支撑",
       "pkg/virt-handler/isolation/detector.go:getPid",
       "这是一种反查技巧：socket 路径已知，反查持有者 PID，再拿到 namespace 与 cgroup。"],
      ["有 EvictionStrategy 的 VMI 会自动获得 PDB",
       "源码支撑",
       "pkg/virt-controller/watch/drain/disruptionbudget/disruptionbudget.go",
       "controller 监听 VMI 的 evictionStrategy 并动态维护对应 PDB。自己再建会冲突。"],
      ["EvictionStrategyLiveMigrateIfPossible 的存在理由",
       "推断",
       "staging/types.go 里三个常量 + evacuation controller 行为",
       "源码只有常量与分支，没有注释解释取舍。这是从「LiveMigrate 会阻塞 drain、None 会杀 VM」推断的折中动机。"],

      /* ---- m8 CLI ---- */
      ["virtctl 注册了 35 个子命令",
       "源码支撑",
       "pkg/virtctl/root.go:NewVirtctlCommandFn（脚本数 AddCommand 的参数个数）",
       "以 root.go 的注册表为准，不以文档为准——文档常漏。这个数字也由 scan_configurators.py 数出："
       + "「rootCmd.AddCommand( 到 return rootCmd 之间、非括号的实参行」。我手写时写的是 34，实际 35。"],
      ["start/stop 是 patch spec.running，不是直接调接口",
       "源码支撑",
       "pkg/virtctl/vm/start.go:NewStartCommand",
       "声明式模型：命令只改意图，实际启停由 vm controller 推导。所以命令返回成功 ≠ VM 已启动。"],
      ["ssh/scp 是「建 portforward + exec 本地二进制」",
       "源码支撑",
       "pkg/virtctl/ssh/ssh.go / scp/scp.go",
       "所以本机没装 ssh 客户端时 virtctl ssh 必然失败，与集群无关。"],
      ["virtctl 的 -v 只影响客户端日志",
       "源码支撑",
       "pkg/virtctl/root.go:addVerbosityFlag",
       "服务端日志级别要改各组件自己的配置，两者完全独立。"],

      /* ---- m9 构建与调试 ---- */
      ["所有构建/测试都过 hack/dockerized（固定版本构建容器）",
       "源码支撑",
       "Makefile 的 bazel-test / go-build / go-test 目标 + hack/dockerized",
       "「本地能编、CI 编不过」大多源于绕过了这层包装。"],
      ["功能测试只有一个 Go 入口 TestTests，用例在 ginkgo 里",
       "源码支撑",
       "tests/tests_suite_test.go:TestTests",
       "所以 go test -run 只能全跑或全不跑，筛单个用例要用 ginkgo 的 focus。"],
      ["单测 / 集成 / 功能三层各自能测到什么",
       "推断（分层职责）",
       "Makefile 的 go-test / test-integration / functest",
       "三层目标在 Makefile 里清楚可见，但「每层负责什么」是通用工程判断，源码未写。"
       + "集成层用 envtest（真 apiserver、无 kubelet）这一点是从 test-integration 目标推断的。"],
      ["cluster profiler 默认关闭，需要显式开特性开关",
       "源码支撑",
       "pkg/virt-api/rest/profiler.go:StartClusterProfilerHandler",
       "未开时返回 403 并提示 \"ClusterProfiler\" feature gate must be enabled。"],

      /* ---- 作者自述的设计意图（注释原话）----
         这一档比「源码支撑」更强：不是我从行为反推，是作者自己写下了意图。
         引号里是逐字摘录，可 grep 复核。 */
      ["卷来源是联合体，多个来源不允许同时给",
       "注释说明",
       "schema.go 中 grep “Only one of its members may be specified”",
       "原话：「Only one of its members may be specified.」卷这一处落在 schema.go:949（VolumeSource 定义上方）。"
       + "全文件共出现 12 次——:825 / :832 / :949 / :1017 / :1566 / :1680 / :1689 / :1720 / :1729 / :1740 / :1751 / :1774，"
       + "说明「互斥联合体」是 KubeVirt API 的通用建模惯例，不是卷类型独有的特例。"],
      ["WFFC 卷不会阻塞 Pod 创建（ready 与 wffc 分开返回就是为了这个）",
       "注释说明",
       "datavolumes.go 中 grep “Ready only becomes false if WFFC is also false”",
       "原话：「Ready only becomes false if WFFC is also false.」（基线 datavolumes.go:138）"
       + "这句写在 `ready = ready && (volumeReady || volumeWffc)` 正上方，"
       + "直接说明了为什么 WFFC 要单独作为第二个返回值——"
       + "不这么做，Pod 等 PVC、PVC 等 Pod，WatchForFirstConsumer 场景就死锁。"],
      ["PVC 还没创建不是错误，控制器会等（而不是重试报错）",
       "注释说明",
       "datavolumes.go 中 grep “due to the eventually consistent nature of controllers”",
       "原话：「due to the eventually consistent nature of controllers, CDI or users may need some time to actually crate the PVC. We wait for them to appear.」"
       + "（基线 datavolumes.go:128。原文 \"crate\" 是 upstream 的拼写错误，非本项目引入。）"
       + "这段注释解释了为什么这里发 Event 并返回 informalSyncError，而不是当作失败。"],
      ["API 组版本列表的顺序是有语义的，不能随意重排",
       "注释说明",
       "register.go 中 grep “The preferred group version is the first item in the list”",
       "原话：「The preferred group version is the first item in the list.」（基线 register.go:63 与 :67 各一份）"
       + "GroupVersions 与 SubresourceGroupVersions 上方各有一份同样的话——"
       + "列表首位即首选版本，重排顺序等于改 API 对外行为。"],
    ];

    // 标签允许带括注（如「推断（常见误解）」）。这里按前缀归类，
    // 否则精确匹配失配会静默落到 `|| "b-unk"`，把「推断」错标成「未确认」。
    const clsOf = (label) => {
      if (label.startsWith("源码支撑")) return "b-src";
      if (label.startsWith("注释说明")) return "b-cmt";
      if (label.startsWith("推断")) return "b-inf";
      return "b-unk";
    };
    // 入参是 class 键（b-src / b-cmt / b-inf / b-unk），不是中文标签。
    const count = (clsKey) => items.filter((i) => clsOf(i[1]) === clsKey).length;

    host.innerHTML = `
    <div class="hero">
      <div class="kicker">SELF CHECK</div>
      <h2>自检清单：哪条有源码撑，哪条是我推的</h2>
      <p>这份讲义里所有「结论级」的说法都在下面。你可以逐条去核；标「未在源码中确认」的就是我没找到证据的，
         请不要当事实用。</p>
    </div>
    <div class="cards">
      <div class="card"><div class="n" style="color:var(--ok)">${count("b-src")}</div><div class="l">源码支撑</div><div class="d">能指到具体代码行为</div></div>
      <div class="card"><div class="n" style="color:var(--accent)">${count("b-cmt")}</div><div class="l">注释说明</div><div class="d">作者写在注释里的意图</div></div>
      <div class="card"><div class="n" style="color:var(--infer)">${count("b-inf")}</div><div class="l">推断</div><div class="d">结构合理但源码未明说</div></div>
      <div class="card"><div class="n" style="color:var(--warn)">${count("b-unk")}</div><div class="l">未确认</div><div class="d">没找到，不编</div></div>
    </div>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>结论</th><th>可信度</th><th>依据</th><th>说明</th></tr></thead>
      <tbody>${items
        .map(
          (i) => `<tr>
          <td>${i[0]}</td>
          <td><span class="badge ${clsOf(i[1])}">${i[1]}</span></td>
          <td style="font-family:var(--mono);font-size:11.4px">${esc(i[2])}</td>
          <td>${i[3]}</td></tr>`
        )
        .join("")}</tbody>
    </table></div>

    <h3 class="sec">这份讲义的数据是怎么来的</h3>
    <div class="prose">
      <ul>
        <li><code>tools/scan_kubevirt.py</code> → <code>facts.json</code>：入口行数、9 模块代码体量、
            核心类型、默认值函数、主流程符号是否真实存在、RPC 桥接证据。</li>
        <li><code>tools/scan_flow.py</code> → <code>flow.json</code>：13 段主流程，每段校验文件存在 + 符号真实 + 行号指向。</li>
        <li><code>tools/scan_pod_gates.py</code> → <code>pod_gates.json</code>：逐行解析 <code>sync()</code>
            里 Pod 创建分支的每个提前返回点，数出闸门数量与延迟/保护类型。</li>
        <li><code>tools/scan_params.py</code> → <code>params.json</code>：两种 flag 注册器都抓，
            并把 <code>3 * time.Minute</code> 这类表达式换算成 <code>180s</code>。</li>
        <li><code>tools/scan_gates.py</code> → <code>gates.json</code>：feature gate 的状态、引入版本、注释摘要。</li>
        <li><code>tools/kv_refs.py</code> + <code>tools/build_data.py</code>：引用校验层。
            正文里每个 <code>路径:符号</code> 都在构建时解析成行号，解析不到就构建失败。</li>
      </ul>
      <p>换句话说：<b>这页里的行号，是构建时从源码里读出来的</b>。你 clone 的版本如果不同，行号会漂移，
         但符号名与文件路径仍然有效。发现行号对不上，先 <code>git log -1</code> 对比 commit。</p>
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
    window.addEventListener("hashchange", () => activate(location.hash.slice(1) || "p0"));
    activate(location.hash.slice(1) || "p0");
    // 首页初始化时数据还没渲染完，这里补一次分页
    drawPager("pager", "p0");
  }

  document.readyState === "loading"
    ? document.addEventListener("DOMContentLoaded", boot)
    : boot();
})();