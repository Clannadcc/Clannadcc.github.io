/* ============================================================
   NVIDIA k8s-device-plugin 全景源码课 · 渲染与交互
   数据全部来自 assets/data.js（由 tools/build_data.py 生成，
   行号构建期逐条读源码校验）
   ============================================================ */
(function () {
  const D = window.NVDP;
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
    { id: "m2", idx: "02", nav: "主流程：14 步接力", group: null },
    { id: "m3", idx: "03", nav: "配置存储层", group: null },
    { id: "m4", idx: "04", nav: "协议栈：四种方言", group: "深入" },
    { id: "m5", idx: "05", nav: "设备发现与 MIG", group: null },
    { id: "m6", idx: "06", nav: "高性能路径：选卡", group: null },
    { id: "m7", idx: "07", nav: "资源控制与共享", group: null },
    { id: "m8", idx: "08", nav: "CLI 与运维", group: null },
    { id: "m9", idx: "09", nav: "构建与测试", group: null },
    { id: "p10", idx: "10", nav: "数据结构浏览器", group: "工具" },
    { id: "p11", idx: "11", nav: "参数手册", group: null },
    { id: "p12", idx: "12", nav: "环境变量总表", group: null },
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
    const saved = qp || localStorage.getItem("nvidia-dp-theme");
    const dark = qp ? qp === "dark" : saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    updateThemeBtn();
    $("#themeBtn").onclick = () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("nvidia-dp-theme", next);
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
        NVIDIA k8s-device-plugin · K8s GPU 设备插件 · 源码导读 · ${esc(m.version)}
      </div>
      <h2>官方为什么「不分半张卡」？<br>四个二进制 + 一套 gRPC 协议的完整答案</h2>
      <p>这份报告面向「会 C 和 Linux 命令行、用过 kubectl，但没接触过 K8s 设备插件机制」的读者。不要求你改代码，只要求读完能在大脑里放一张图：一个写着 <code>nvidia.com/gpu: 1</code> 的 Pod，从 DaemonSet 启动注册到容器里 CUDA 真正看到卡，中间经过了谁的手、配置存在哪、卡在哪一环该看哪里。它是 <a href="/course/hami/index.html">HAMi 课</a> 的前传——先看官方怎么做整卡分配与三种共享，再看 HAMi 怎么加「半张卡」。</p>
      <div class="meta-row">
        <span class="pill">版本 <b>${esc(m.version)}</b></span>
        <span class="pill">commit <b>${esc(m.head)}</b>（${esc(m.date)}）</span>
        <span class="pill"><b>${fmt(m.goFiles)}</b> 个 Go 文件 / <b>${fmt(m.goLoc)}</b> 行（不含 vendor/测试）</span>
        <span class="pill">测试文件 <b>${m.testFiles}</b> 个</span>
      </div>
    </div>

    <h3 class="sec">全景图 <span class="sub">点击任意方块，跳到讲它的那一节</span></h3>
    <div class="arch-wrap">${archSVG()}</div>
    <p class="arch-tip">绿色箭头 = 一个 GPU Pod 的分配路径（02 节动画走的路线）；虚线 = 配置/标签等辅助路径。</p>
    <p class="scroll-hint">← 图可左右滑动 →</p>

    <div class="cards">
      <div class="card"><div class="n">${m.binaries.length}</div><div class="l">二进制</div><div class="d">device-plugin / GFD / mps-daemon / config-manager，共享一套配置代码。</div></div>
      <div class="card"><div class="n">${m.stepCount}</div><div class="l">主流程步数</div><div class="d">从启动注册到容器看到卡，可单步回放、可切快慢路径。</div></div>
      <div class="card"><div class="n">${m.symbolCount}</div><div class="l">已校验锚点</div><div class="d">每个引用指向真实文件行，构建时逐条读源码校验。</div></div>
      <div class="card"><div class="n">${m.paramCount}</div><div class="l">策展参数</div><div class="d">按影响大/常调/易误解筛出，另有 ${m.flagCount} 个 flag 全量表。</div></div>
    </div>

    <h3 class="sec">四种共享模式，一张表看懂</h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>模式</th><th>显存隔离</th><th>算力隔离</th><th>本质</th></tr></thead>
      <tbody>
        <tr><td><b>整卡</b>（默认）</td><td>独占</td><td>独占</td><td>kubelet 账本按卡计数</td></tr>
        <tr><td><b>time-slicing</b></td><td style="color:var(--warn)">无</td><td style="color:var(--warn)">无</td><td>同一张卡上报 N 个副本（::0..N-1），数字游戏</td></tr>
        <tr><td><b>MPS</b></td><td style="color:var(--ok)">有</td><td style="color:var(--ok)">有</td><td>control daemon 设显存均分 + 线程百分比</td></tr>
        <tr><td><b>MIG</b></td><td style="color:var(--ok)">硬件级</td><td style="color:var(--ok)">硬件级</td><td>驱动/硬件分区，插件只负责发现</td></tr>
      </tbody>
    </table></div>

    <h3 class="sec">三种可信度，全文都标了</h3>
    <div class="legend">
      <span><span class="badge b-src">源码明确</span> 代码里能直接读到的行为</span>
      <span><span class="badge b-cmt">注释原话</span> 作者写在注释里的意图</span>
      <span><span class="badge b-inf">推断</span> 由代码结构推出，但源码没有明说</span>
      <span><span class="badge b-unk">未确认</span> 没在源码里找到，不编</span>
    </div>
    <div class="prose">
      <p>每条结论后面跟着一个绿色小徽标，形如 <code>server.go:357</code>。点一下复制完整路径。行号不是手抄的：<code>tools/scan.py</code> 扫描源码生成 <code>data/*.json</code>（flag 默认值、结构体字段表、常量、锚点行号），<code>tools/build_data.py</code> 装配时对每个行级引用读真实文件核对预期文本，对不上直接构建失败。</p>
      <p><b>关于「宏和条件编译」</b>：本仓库是纯 Go，几乎不用 build tag（唯一一处是 <code>internal/dependencies</code> 的 <code>//go:build dependencies</code> 工具清单）。平台差异（NVML/Tegra/WSL）不靠 <code>#ifdef</code>，靠运行时 <code>device-discovery-strategy</code> 分派 + 接口注入；测试差异靠 moq 生成的 mock。09 节展开。</p>
    </div>

    <h3 class="sec">建议的读法</h3>
    <div class="prose">
      <ul>
        <li><b>第一遍（30 分钟）</b>：看完这页的图，走一遍 02 节 14 步动画。不要停、不要点引用，先建立「谁先后」的时间感。</li>
        <li><b>第二遍（按需）</b>：资源不出现 → 02+05+08；共享/限额对不上 → 07；配置热切换 → 03；多卡训练选卡 → 06。</li>
        <li><b>第三遍（动手时）</b>：打开 11 节参数手册，按「易误解」筛一遍。这个项目的坑一半在参数语义：replicas 不切显存、failRequestsGreaterThanOne 两侧默认不对称、resources 自定义写了白写。</li>
      </ul>
    </div>
    <div class="pager" id="pager"></div>
    <div class="footer">数据来源：本地仓库 <code>${esc(m.repo)}</code>，HEAD <code>${esc(m.head)}</code>（${esc(m.date)}）。生成脚本见 <code>course/nvidia-device-plugin/tools/</code>。姊妹篇：<a href="/course/hami/index.html">HAMi 全景源码课</a> · <a href="/course/kubernetes-internals/index.html">Kubernetes 内部机制</a>。</div>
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
    <svg class="arch" viewBox="0 0 920 620" role="img" aria-label="NVIDIA device plugin 全景架构图">
      <defs>
        <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--line-2)"/>
        </marker>
        <marker id="ahg" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--accent)"/>
        </marker>
      </defs>

      <rect class="zone" x="20" y="26" width="250" height="250" rx="14"/>
      <text class="zone-label" x="36" y="46">control plane</text>
      <rect class="zone" x="300" y="26" width="600" height="560" rx="14"/>
      <text class="zone-label" x="884" y="46" text-anchor="end">GPU node · DaemonSet 每节点一份</text>

      ${n(40, 70, 210, 62, "kube-apiserver", "node capacity / label", "m8")}
      ${n(40, 170, 210, 80, "kube-scheduler", "只看扩展资源数字", "m2")}

      ${n(320, 70, 180, 80, "kubelet", "设备账本 + checkpoint", "m2")}
      ${n(530, 70, 170, 80, "容器运行时", "containerd + hook/CDI", "m4")}
      ${n(730, 70, 150, 80, "业务容器", "CUDA 应用", "m4")}

      ${n(320, 200, 250, 96, "nvidia-device-plugin", "gRPC: ListAndWatch/Allocate", "m2")}
      ${n(600, 200, 130, 96, "config-manager", "label→symlink→HUP", "m3")}
      ${n(760, 200, 120, 96, "GFD", "节点标签", "m8")}

      ${n(320, 340, 250, 70, "internal/rm", "DeviceMap · 选卡算法", "m5")}
      ${n(600, 340, 280, 70, "mps-control-daemon（可选）", "显存均分 + 线程百分比", "m7")}

      ${n(320, 450, 250, 64, "NVML (libnvidia-ml)", "设备发现唯一来源", "m5")}
      ${n(600, 450, 280, 64, "GPU 硬件 / 驱动", "整卡 · MIG 分区 · Xid 事件", "m7")}

      <path class="hot" d="M445 150 V200" marker-end="url(#ahg)"/>
      <text x="452" y="180">注册+Allocate (unix sock)</text>
      <path class="hot" d="M250 210 H320" marker-end="url(#ahg)"/>
      <text x="256" y="202">capacity</text>
      <path class="hot" d="M145 170 V132" marker-end="url(#ahg)"/>
      <text x="152" y="156">watch</text>
      <path class="hot" d="M500 110 H530" marker-end="url(#ahg)"/>
      <path class="hot" d="M700 110 H730" marker-end="url(#ahg)"/>
      <text x="608" y="102">env/mount/CDI</text>
      <path d="M600 248 H570" marker-end="url(#ah)"/>
      <text x="576" y="240">SIGHUP</text>
      <path d="M820 200 V132 H250" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text x="700" y="126">NodeFeature CR / 标签</text>
      <path d="M445 296 V340" marker-end="url(#ah)"/>
      <path d="M445 410 V450" marker-end="url(#ah)"/>
      <path d="M445 514 V540 H740 V514" marker-end="url(#ah)"/>
      <path d="M740 410 V450" marker-end="url(#ah)"/>
      <text x="748" y="436">nvidia-smi -c / echo pipe</text>
      <path d="M600 482 H570" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text x="576" y="474">Xid 事件</text>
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
      <div class="lead-box"><div class="k">技术定义</div><p>${m.defn}</p></div>

      <h3 class="sec">作用是什么 <span class="sub">why it exists</span></h3>
      <div class="prose">${m.purpose.map(block).join("")}</div>

      ${m.id === "m2" ? flowAnimHTML() + seqSVG() : ""}
      ${m.id === "m7" ? seqSVGCore() : ""}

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
    <h3 class="sec">时序图 <span class="sub">启动段 + 分配段的接力（简化）</span></h3>
    <div class="seq"><svg viewBox="0 0 860 340">
      ${["kubelet", "device-plugin", "internal/rm", "NVML", "runtime", "容器"].map((a, i) => {
        const x = 70 + i * 150;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="320" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M370 50 H520" marker-end="url(#ahg)"/><text x="376" y="44">3-4 枚举+副本展开</text>
      <path class="hot" d="M220 80 H70" marker-end="url(#ahg)"/><text x="76" y="74">6 Register</text>
      <path class="hot" d="M70 110 H220" marker-end="url(#ahg)"/><text x="76" y="104">7 ListAndWatch 全量</text>
      <path class="hot" d="M70 150 H220" marker-end="url(#ahg)"/><text x="76" y="144">9 GetPreferredAllocation</text>
      <path class="hot" d="M220 180 H370" marker-end="url(#ahg)"/><text x="226" y="174">拓扑对齐/贪心堆</text>
      <path class="hot" d="M70 220 H220" marker-end="url(#ahg)"/><text x="76" y="214">10-11 Allocate(IDs)+校验</text>
      <path class="hot" d="M220 250 H70" marker-end="url(#ahg)"/><text x="76" y="244">12 env/mount/CDI</text>
      <path class="hot" d="M70 280 H670" marker-end="url(#ahg)"/><text x="300" y="274">13 CreateContainer(envs...)</text>
      <path class="hot" d="M670 310 H820" marker-end="url(#ahg)"/><text x="676" y="304">14 CUDA 看到卡</text>
    </svg></div>`;
  }

  function seqSVGCore() {
    return `
    <h3 class="sec">MPS 两条控制路径 <span class="sub">daemon 设限额 vs 插件发挂载</span></h3>
    <div class="seq"><svg viewBox="0 0 860 240">
      ${["mps-daemon", "nvidia-smi", "mps-control", "device-plugin", "业务容器 CUDA"].map((a, i) => {
        const x = 80 + i * 175;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="220" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M80 55 H255" marker-end="url(#ahg)"/><text x="86" y="49">-c EXCLUSIVE_PROCESS</text>
      <path class="hot" d="M80 85 H430" marker-end="url(#ahg)"/><text x="86" y="79">nvidia-cuda-mps-control -d</text>
      <path class="hot" d="M80 115 H430" marker-end="url(#ahg)"/><text x="86" y="109">echo set_default_device_pinned_mem_limit / thread %</text>
      <path class="hot" d="M605 150 H780" marker-end="url(#ahg)"/><text x="611" y="144">Allocate: CUDA_MPS_PIPE_DIRECTORY + pipe/shm 挂载</text>
      <path d="M780 185 H430" marker-end="url(#ah)"/><text x="440" y="179">CUDA 进程经 pipe 连 MPS server（限额生效）</text>
    </svg></div>`;
  }

  /* ---------------- 14 步动画 ---------------- */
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
      <h2>十八个结构体，装下整个插件</h2>
      <p>只列与「请求怎么走」「配置怎么存」「选卡怎么算」直接相关的结构体。字段名与行号由脚本从源码解析，不是手抄。</p>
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
      <p>上方是策展表：按「影响大 / 常调 / 易误解」筛出来。下方是四个二进制的全部命令行 flag（脚本从 cmd/*/main.go 抓取，含默认值与环境变量等价物）。</p>
    </div>

    <h3 class="sec">筛选标准 <span class="sub">为什么是这些，不是全部</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>标准</th><th>含义</th></tr></thead>
      <tbody>${D.criteria.map((c) => `<tr><td>${c.k}</td><td>${c.x}</td></tr>`).join("")}</tbody>
    </table></div>
    <div class="prose"><p>被排除的典型：纯路径微调类（cdi-hook-path 的别名）、只影响日志/时间戳的（no-timestamp）、以及 IMEX 这类仅 GB200 场景才碰的。共同点：多数集群一辈子不改。</p></div>

    <div class="toolbar">
      <input type="search" id="pQ" placeholder="搜索参数名或说明，例如 replicas / mps / strategy">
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

    <h3 class="sec">四个二进制全量 flag <span class="sub">${D.allFlags.length} flags · 脚本抓取</span></h3>
    <div class="toolbar">
      <input type="search" id="fQ" placeholder="搜索 flag 名或环境变量，例如 mig / socket / health">
      <select id="fB"><option value="all">全部二进制</option>${D.meta.binaries.map((b) => `<option value="${esc(b)}">${esc(b)}</option>`).join("")}</select>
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
    $("#fQ").oninput = () => drawFlags();
    $("#fB").onchange = () => drawFlags();
    drawParams(); drawFlags();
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

  function drawFlags() {
    const q = ($("#fQ").value || "").trim().toLowerCase();
    const bin = $("#fB").value || "all";
    const list = D.allFlags.filter((f) =>
      (bin === "all" || f.bin === bin) &&
      (!q || (f.n + f.env).toLowerCase().includes(q)));
    $("#fCnt").textContent = `${list.length} / ${D.allFlags.length}`;
    const rows = list.map((f) => `<tr>
      <td><code>--${esc(f.n)}</code></td>
      <td style="font-size:11.4px;color:var(--ink-3)">${esc(f.bin)}</td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ok)">${esc(f.d)}</td>
      <td style="font-family:var(--mono);font-size:11.2px;color:var(--ink-3)">${esc(f.env || "-")}</td>
      <td>${refBadge(f.loc)}</td></tr>`).join("");
    $("#fBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>flag</th><th>二进制</th><th>默认值</th><th>环境变量</th><th>定义位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="5"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>`;
  }

  /* ---------------- 环境变量总表 ---------------- */
  function renderEnvs() {
    $("#p12").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">ENVIRONMENT</div>
      <h2>环境变量：这个项目的「跨进程协议」</h2>
      <p>设备插件不写数据库、不发 HTTP——它跟容器运行时、CUDA、运维之间的全部「协议」就是环境变量与文件路径。谁写、谁读、什么时候生效，对照 04/07 节。</p>
    </div>
    <div class="toolbar"><input type="search" id="anQ" placeholder="搜索环境变量，例如 MPS / HEALTH / VISIBLE"><span class="cnt" id="anCnt"></span></div>
    <div id="anBody"></div>
    <h3 class="sec">关键文件路径 <span class="sub">另一个「协议」维度</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>路径</th><th>作用</th><th>来源</th></tr></thead>
      <tbody>
        <tr><td><code>/var/lib/kubelet/device-plugins/</code></td><td>插件 socket 目录 + kubelet.sock + checkpoint</td><td>${refBadge("vendor/k8s.io/kubelet/pkg/apis/deviceplugin/v1beta1/constants.go:30")}</td></tr>
        <tr><td><code>/var/run/cdi/</code></td><td>CDI spec 输出目录</td><td>${refBadge("internal/cdi/cdi.go:41")}</td></tr>
        <tr><td><code>/proc/driver/nvidia/capabilities/</code></td><td>MIG GI/CI access 授权文件</td><td>${refBadge("internal/rm/nvml_devices.go:33")}</td></tr>
        <tr><td><code>/mps/&lt;资源名&gt;/pipe|log</code></td><td>MPS daemon 容器内根目录（host 侧=--mps-root）</td><td>${refBadge("cmd/mps-control-daemon/mps/root.go:26")}</td></tr>
        <tr><td><code>/var/run/nvidia-container-devices/</code></td><td>volume-mounts 方言的容器内暗号路径</td><td>${refBadge("internal/plugin/server.go:51")}</td></tr>
        <tr><td><code>/etc/kubernetes/node-feature-discovery/features.d/gfd</code></td><td>GFD 文件输出（NFD 消费）</td><td>${refBadge("cmd/gpu-feature-discovery/main.go:84")}</td></tr>
      </tbody>
    </table></div>`;
    const draw = () => {
      const q = $("#anQ").value.trim().toLowerCase();
      const list = D.envs.filter((a) => !q || (a.n + a.w + a.x).toLowerCase().includes(q));
      $("#anCnt").textContent = `${list.length} / ${D.envs.length}`;
      $("#anBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>环境变量</th><th>谁写→谁读</th><th>作用</th><th>源码</th></tr></thead>
        <tbody>${list.map((a) => `<tr><td><code>${esc(a.n)}</code></td><td>${esc(a.w)}</td><td>${esc(a.x)}</td><td>${refBadge(a.loc)}</td></tr>`).join("")}</tbody>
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
      <p>统一「英文 → 中文 → 一句话解释」，正文用的都是这套。特别注意 time-slicing 在本项目语境（副本数字游戏）与 GPU 驱动时间片调度的区别。</p>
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
        <li><code>tools/scan.py</code>：扫仓库产出 <code>data/*.json</code> —— ${D.meta.symbolCount} 个符号锚点行号、${D.allFlags.length} 个 flag 注册（含默认值表达式求值）、${D.structs.length} 个结构体字段表、常量表与仓库基线。</li>
        <li><code>tools/build_data.py</code>：人工讲解 + 脚本事实装配成 <code>assets/data.js</code>。每个行级引用 R(path, line, expect) 构建时读真实源码，该行必须包含预期文本；任一引用对不上，构建直接失败。</li>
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
    renderEnvs();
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