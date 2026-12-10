/* ============================================================
   CPython 源码课 · 渲染与交互
   数据全部来自 assets/data.js（由 tools/build_data.py 生成，
   行号经 refs.py 构建期校验）
   ============================================================ */
(function () {
  const D = window.CPYTHON;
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
    { id: "m1", idx: "01", nav: "架构：一个进程四级套娃", group: "分层" },
    { id: "m2", idx: "02", nav: "主流程：print 的 16 步", group: null },
    { id: "m3", idx: "03", nav: "对象与内存：引用计数+GC", group: null },
    { id: "m4", idx: "04", nav: "C API 与 import 机制", group: "深入" },
    { id: "m5", idx: "05", nav: "执行引擎：ceval 与帧栈", group: null },
    { id: "m6", idx: "06", nav: "高性能：特化·Tier2·JIT", group: null },
    { id: "m7", idx: "07", nav: "GIL 调度·GC 预算·护栏", group: null },
    { id: "m8", idx: "08", nav: "命令行与运维", group: null },
    { id: "m9", idx: "09", nav: "构建、测试与调试", group: null },
    { id: "p10", idx: "10", nav: "结构体与指令浏览器", group: "工具" },
    { id: "p11", idx: "11", nav: "参数手册", group: null },
    { id: "p12", idx: "12", nav: "事实表与全量选项", group: null },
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
    const saved = qp || localStorage.getItem("cpython-theme");
    const dark = qp ? qp === "dark" : saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    updateThemeBtn();
    $("#themeBtn").onclick = () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("cpython-theme", next);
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
        CPython main ${esc(m.commit)} · ${esc(m.version)} · 源码 + 原理 + 运维 + 优化 · 全景贯通
      </div>
      <h2>一行 print 怎么跑起来？<br>从 python 命令到解释器退出的 16 步之旅</h2>
      <p>这份报告面向「会 C 和 Linux 命令行，但没接触过解释器内部」的读者。不要求你改代码，只要求读完能在大脑里放一张图：一个进程里四级状态怎么套娃（runtime → interpreter → thread state → frame）、源码怎么五步变成字节码、ceval 主循环怎么一条条吃指令、纯 Python 调用为什么不进 C 递归、特化和 JIT 怎么把热循环变快、GIL 怎么在安全点交接、卡在哪一环该拧哪个旋钮。基线是 2026-12-08 的 main（3.16.0a2）——free-threading、Tier 2 优化器、lazy import 都是新东西，旧博客里的「字节码就是 switch 大循环」「GIL 每 100 条指令切换」早已过时，本课全部按新源码核对。</p>
      <div class="meta-row">
        <span class="pill">CPython <b>${esc(m.commit)}</b> · ${esc(m.version)} · ${esc(m.date)}</span>
        <span class="pill">C/H <b>${fmt(m.cFiles)}</b> 个文件 · <b>${fmt(m.cLines)}</b> 行</span>
        <span class="pill">opcode <b>${m.opcodeCount}</b> · DSL 指令 <b>${m.instCount}</b></span>
        <span class="pill">CLI <b>${m.cliCount}</b> · -X <b>${m.xoptionCount}</b> · env <b>${m.envCount}</b></span>
      </div>
    </div>

    <h3 class="sec">全景图 <span class="sub">点击任意方块，跳到讲它的那一节</span></h3>
    <div class="arch-wrap">${archSVG()}</div>
    <p class="arch-tip">蓝色箭头 = 一行 print 的数据路径（02 节动画走的路线）；虚线 = 控制/内存路径。左边是「编译期」五步流水线（源码 → 字节码，一次性），右边是「执行期」ceval 主循环（每条指令重复），底下是全程托底的内存与 GIL 层。全部在<b>同一个进程</b>里，状态按四级套娃组织。</p>
    <p class="scroll-hint">← 图可左右滑动 →</p>

    <div class="cards">
      <div class="card"><div class="n">4</div><div class="l">级状态套娃</div><div class="d">runtime → interpreter → thread → frame，各管各的。</div></div>
      <div class="card"><div class="n">${m.stepCount}</div><div class="l">主流程步数</div><div class="d">从 python 命令到退出，可单步回放、切快慢路径。</div></div>
      <div class="card"><div class="n">${m.symbolCount}</div><div class="l">已校验符号</div><div class="d">每个引用指向真实文件行，构建时逐条校验。</div></div>
      <div class="card"><div class="n">${m.paramCount}</div><div class="l">策展参数</div><div class="d">按影响大/常调/易误解筛出，另有 ${m.cliCount + m.xoptionCount + m.envCount} 个全量表。</div></div>
    </div>

    <h3 class="sec">三大块各管什么 <span class="sub">一句话分工</span></h3>
    <div class="prose">
      <ul>
        <li><b>编译期（Parser/ + Python/compile.c 等）</b>：tokenize → PEG parse → AST 预处理 → codegen → CFG 优化 + assemble，产出 PyCodeObject。字节码是 16-bit code unit（8-bit opcode + 8-bit oparg），不是你以为的「一条指令一个 int」。</li>
        <li><b>执行期（Python/ceval.c + bytecodes.c）</b>：_PyEval_EvalFrameDefault 主循环吃指令。指令实现写在 bytecodes.c 的 DSL 里（inst/macro/op），代码生成器展开成 generated_cases.c.h。纯 Python 调用内联压帧，不进 C 递归——这是 3.11+ 快起来的关键之一。</li>
        <li><b>托底层（Objects/ + Python/gc.c + ceval_gil.c）</b>：pymalloc 三层分配器（arena/pool/block）、引用计数 + 三代 GC、GIL 协作式调度。free-threading 构建下换成偏置引用计数 + QSBR + mimalloc，是另一套世界。</li>
      </ul>
    </div>

    <h3 class="sec">三种可信度，全文都标了</h3>
    <div class="legend">
      <span><span class="badge b-src">源码明确</span> 代码里能直接读到的行为</span>
      <span><span class="badge b-cmt">注释原话</span> 作者写在注释/InternalDocs 里的意图</span>
      <span><span class="badge b-inf">推断</span> 由代码结构推出，但源码没有明说</span>
      <span><span class="badge b-unk">未确认</span> 没在源码里找到，不编</span>
    </div>
    <div class="prose">
      <p>每条结论后面跟着一个蓝色小徽标，形如 <code>ceval.c:1238</code>。点一下复制完整路径。行号不是手抄的：<code>tools/scan.py</code> 用正则/括号配平解析源码生成 <code>facts.json</code>（${m.opcodeCount} 个 opcode、${m.instCount} 条 DSL 指令、${m.symbolCount} 个符号行号、${m.structCount} 个结构体 ${D.structs.reduce((a, s) => a + s.fields.length, 0)} 个字段、${m.cliCount} 个 CLI / ${m.xoptionCount} 个 -X / ${m.envCount} 个环境变量 / ${m.configCount} 个 PyConfig 字段），<code>tools/build_data.py</code> 装配时经 <code>refs.py</code> 逐个校验，行号对不上直接构建失败。</p>
      <p><b>关于「基线很新」</b>：这一版和你看过的旧教程差异不小——GIL 切换间隔默认 <b>5ms</b>（不是「每 100 条指令」）、纯 Python 调用<b>内联压帧</b>不进 C 递归、特化有 <b>16 个家族</b>、Tier 2 优化器 + copy-and-patch JIT 已进主线、free-threading（无 GIL）构建是正式选项、3.14 删了 dict 延迟跟踪、3.15 加了 lazy import。正文把这些「旧认知陷阱」逐个标出。</p>
    </div>

    <h3 class="sec">建议的读法</h3>
    <div class="prose">
      <ul>
        <li><b>第一遍（40 分钟）</b>：看完这页的图，走一遍 02 节 16 步动画。不要停、不要点引用，先建立「谁在哪层、先后顺序」的时间感：启动期铺路（1-4），编译期五步（5-9），执行期主循环（10-16）。</li>
        <li><b>第二遍（按需）</b>：想懂为什么 Python 调用不爆 C 栈 → 05 内联压帧；为什么热循环越跑越快 → 06 特化 + JIT；多线程为什么没变快 → 07 GIL；内存涨/回收慢 → 03 + 07；import 慢 → 04 + 08（-X importtime）。</li>
        <li><b>第三遍（动手时）</b>：打开 11 节参数手册，按「易误解」筛一遍。这套栈的坑一半在「构建决定选项存在性」：-X gil/tlbc 只在 free-threading 构建有、pystats 要 Py_STATS、showrefcount 要 Py_DEBUG——标准构建里它们根本不存在。</li>
      </ul>
    </div>
    <div class="pager" id="pager"></div>
    <div class="footer">数据来源：本地仓库 <code>~/git/cpython</code>（main，commit ${esc(m.commit)}，${esc(m.version)}，浅克隆）。生成脚本见 <code>course/cpython/tools/</code>：scan.py（静态扫描）→ refs.py（引用校验）→ build_data.py（装配）。</div>
    `;
  }

  /* ---------------- 架构图（四级套娃 + 编译/执行流水线） ---------------- */
  function archSVG() {
    const n = (x, y, w, h, label, sub, mod) => `
      <g class="node" data-m="${mod}" data-name="${esc(label)}">
        <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="9"/>
        <text x="${x + w / 2}" y="${y + (sub ? h / 2 - 2 : h / 2 + 5)}" text-anchor="middle">${label}</text>
        ${sub ? `<text class="sub" x="${x + w / 2}" y="${y + h / 2 + 14}" text-anchor="middle">${sub}</text>` : ""}
      </g>`;
    return `
    <svg class="arch" viewBox="0 0 920 720" role="img" aria-label="CPython 四级状态与编译执行流水线架构图">
      <defs>
        <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--line-2)"/>
        </marker>
        <marker id="ahg" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--accent)"/>
        </marker>
      </defs>

      <rect class="zone" x="20" y="26" width="880" height="120" rx="14"/>
      <text class="zone-label" x="36" y="46">启动层 · Modules/main.c + Python/initconfig.c（进程级，一次）</text>
      <rect class="zone" x="20" y="174" width="430" height="330" rx="14"/>
      <text class="zone-label" x="36" y="194">编译期 · 源码 → PyCodeObject（五步，每模块一次）</text>
      <rect class="zone" x="470" y="174" width="430" height="330" rx="14"/>
      <text class="zone-label" x="486" y="194">执行期 · ceval 主循环（每条指令重复）</text>
      <rect class="zone" x="20" y="532" width="880" height="160" rx="14"/>
      <text class="zone-label" x="36" y="552">托底层 · 对象 / 内存 / GIL（全程）</text>

      ${n(40, 60, 150, 60, "python CLI", "25 选项 + env", "m8")}
      ${n(220, 60, 170, 60, "PyConfig 合并", "CLI > env > 默认", "m8")}
      ${n(420, 60, 180, 60, "Py_Initialize", "runtime→interp→tstate", "m1")}
      ${n(630, 60, 130, 60, "启动四分支", "-c/-m/file/REPL", "m2")}
      ${n(790, 60, 94, 60, "pyc 缓存", "magic+mtime", "m4")}

      ${n(40, 210, 180, 54, "tokenize", "字符 → token 流", "m2")}
      ${n(250, 210, 180, 54, "PEG parser", "token → AST", "m2")}
      ${n(40, 280, 180, 54, "AST 预处理", "常量折叠/docstring", "m2")}
      ${n(250, 280, 180, 54, "codegen", "AST → 指令序列", "m2")}
      ${n(40, 350, 180, 54, "CFG 优化", "跳板消除/死代码", "m2")}
      ${n(250, 350, 180, 54, "assemble", "→ PyCodeObject", "m2")}
      ${n(40, 424, 390, 54, "字节码 = 16-bit code unit（8-bit opcode + 8-bit oparg）· 247 opcode · 448 DSL 指令", "", "m5")}

      ${n(490, 210, 180, 54, "压帧 _PyFrame", "每线程数据栈", "m5")}
      ${n(700, 210, 180, 54, "ceval 主循环", "computed goto 分派", "m5")}
      ${n(490, 280, 180, 54, "指令实现", "bytecodes.c DSL", "m5")}
      ${n(700, 280, 180, 54, "stackref 求值栈", "tagged pointer", "m5")}
      ${n(490, 350, 180, 54, "特化守卫", "DEOPT_IF 回退", "m6")}
      ${n(700, 350, 180, 54, "Tier2 / JIT", "copy-and-patch", "m6")}
      ${n(490, 424, 390, 54, "纯 Python 调用内联压帧（不进 C 递归）· C 调用走 vectorcall · 检查点查 eval_breaker", "", "m5")}

      ${n(40, 566, 180, 54, "PyObject 头", "引用计数+类型", "m3")}
      ${n(250, 566, 180, 54, "pymalloc 三层", "arena/pool/block", "m3")}
      ${n(460, 566, 180, 54, "三代 GC", "阈值(2000,10,10)", "m7")}
      ${n(670, 566, 214, 54, "GIL 协作调度", "eval_breaker 5ms", "m7")}
      ${n(40, 636, 844, 40, "free-threading 构建：偏置引用计数 + 每对象临界区 + QSBR + mimalloc 四堆（另一套世界，-X gil 控制）", "", "m3")}

      <path class="arrow hot" d="M190 90 H214" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M390 90 H414" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M600 90 H624" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M760 90 H784" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M700 120 C 700 160, 130 170, 130 204" marker-end="url(#ahg)"/>
      <text class="alabel" x="150" y="160">读源码（无 pyc 时）</text>
      <path class="arrow hot" d="M220 237 H244" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M340 264 C 340 272, 130 272, 130 274" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M220 307 H244" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M340 334 C 340 342, 130 342, 130 344" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M220 377 H244" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M430 377 C 460 377, 470 240, 484 237" marker-end="url(#ahg)"/>
      <text class="alabel" x="436" y="300">code 对象</text>
      <path class="arrow hot" d="M670 237 H694" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M790 264 V 274" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M700 307 H676" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M580 334 V 344" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M670 377 H694" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M790 350 C 790 320, 790 280, 790 268" marker-end="url(#ahg)"/>
      <text class="alabel" x="800" y="310">热循环升级</text>
      <path class="arrow" d="M580 424 V 560" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="588" y="500">分配/回收对象</text>
      <path class="arrow" d="M790 424 C 790 480, 777 520, 777 560" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="800" y="500">检查点让 GIL</text>
      <path class="arrow" d="M130 478 V 560" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="138" y="520">code 也是对象</text>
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
      ${m.id === "m5" ? seqSVGCeval() : ""}
      ${m.id === "m6" ? seqSVGJIT() : ""}
      ${m.id === "m7" ? seqSVGGIL() : ""}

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
    <h3 class="sec">时序图 <span class="sub">一行 print 的编译与执行接力（简化）</span></h3>
    <div class="seq"><svg viewBox="0 0 860 340">
      ${["python CLI", "initconfig", "编译器", "ceval 主循环", "builtin print", "GIL/GC"].map((a, i) => {
        const x = 60 + i * 150;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="320" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M60 50 H210" marker-end="url(#ahg)"/><text x="70" y="44">1 argv + PYTHON* env</text>
      <path class="hot" d="M210 80 H360" marker-end="url(#ahg)"/><text x="220" y="74">2-4 初始化 → 选路 → pyc 探测</text>
      <path class="hot" d="M360 110 H360" marker-end="url(#ahg)"/><text x="240" y="104">5-9 tokenize→PEG→AST→codegen→assemble</text>
      <path class="hot" d="M360 140 H510" marker-end="url(#ahg)"/><text x="370" y="134">10 PyCodeObject → 压帧进主循环</text>
      <path class="hot" d="M510 170 H510" marker-end="url(#ahg)"/><text x="400" y="164">11-12 RESUME → LOAD_NAME → LOAD_CONST → CALL</text>
      <path class="hot" d="M510 200 H660" marker-end="url(#ahg)"/><text x="516" y="194">13 _DO_CALL → vectorcall</text>
      <path class="hot" d="M660 230 H510" marker-end="url(#ahg)"/><text x="516" y="224">14 builtin_print 写 stdout → RETURN 弹帧</text>
      <path class="hot" d="M510 260 H810" marker-end="url(#ahg)"/><text x="560" y="254">15 检查点：eval_breaker（GIL/信号/GC）</text>
      <path class="hot" d="M510 290 H210" marker-end="url(#ahg)"/><text x="280" y="284">16 INTERPRETER_EXIT → Py_FinalizeEx</text>
      <path class="hot" d="M210 315 H60" marker-end="url(#ahg)"/><text x="70" y="309">flush stdio → 退出码</text>
    </svg></div>`;
  }

  function seqSVGCeval() {
    return `
    <h3 class="sec">一条指令的一生 <span class="sub">DSL → 生成代码 → 分派 → 执行</span></h3>
    <div class="seq"><svg viewBox="0 0 860 250">
      ${["bytecodes.c DSL", "代码生成器", "generated_cases.c.h", "ceval 分派", "指令体"].map((a, i) => {
        const x = 80 + i * 175;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="230" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M80 55 H255" marker-end="url(#ahg)"/><text x="86" y="49">inst/macro/op + 栈效果声明（构建时）</text>
      <path class="hot" d="M255 85 H430" marker-end="url(#ahg)"/><text x="260" y="79">展开成 switch case / computed goto label</text>
      <path class="hot" d="M430 115 H605" marker-end="url(#ahg)"/><text x="436" y="109">取 next code unit → opcode 查表跳转</text>
      <path class="hot" d="M605 145 H780" marker-end="url(#ahg)"/><text x="610" y="139">stackref 出入栈 · DEOPT_IF 守卫 · DISPATCH</text>
      <path d="M780 175 H605" marker-end="url(#ah)"/><text x="610" y="169">特化失败 → 回退通用版 + backoff 计数</text>
      <path d="M605 205 H430" marker-end="url(#ah)"/><text x="436" y="199">检查点（RESUME/回跳）→ eval_breaker 有事才处理</text>
    </svg></div>`;
  }

  function seqSVGJIT() {
    return `
    <h3 class="sec">热循环升级之路 <span class="sub">特化 → Tier2 → executor → JIT</span></h3>
    <div class="seq"><svg viewBox="0 0 860 250">
      ${["通用指令", "特化守卫", "JUMP_BACKWARD_JIT", "Tier2 优化器", "executor/JIT"].map((a, i) => {
        const x = 80 + i * 175;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="230" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M80 55 H255" marker-end="url(#ahg)"/><text x="86" y="49">跑够次数 → _SPECIALIZE_* 换特化变体</text>
      <path class="hot" d="M255 85 H430" marker-end="url(#ahg)"/><text x="260" y="79">回跳变热 → JUMP_BACKWARD_JIT 触发</text>
      <path class="hot" d="M430 115 H605" marker-end="url(#ahg)"/><text x="436" y="109">translate 成 trace → uop 分析优化</text>
      <path class="hot" d="M605 145 H780" marker-end="url(#ahg)"/><text x="610" y="139">make_executor → ENTER_EXECUTOR 直跑</text>
      <path d="M780 175 H255" marker-end="url(#ah)"/><text x="380" y="169">EXIT_IF 守卫失败 → side exit 回 Tier1（deopt 才重建）</text>
      <path d="M605 205 H430" marker-end="url(#ah)"/><text x="436" y="199">适应度预算 FITNESS_INITIAL=2500 用完 → 弃用</text>
    </svg></div>`;
  }

  function seqSVGGIL() {
    return `
    <h3 class="sec">GIL 的一次交接 <span class="sub">请求让出，不是抢占</span></h3>
    <div class="seq"><svg viewBox="0 0 860 250">
      ${["线程 B（等待）", "take_gil", "eval_breaker", "线程 A（持有）", "drop_gil"].map((a, i) => {
        const x = 80 + i * 175;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="230" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M80 55 H255" marker-end="url(#ahg)"/><text x="86" y="49">COND_TIMED_WAIT 5ms 超时</text>
      <path class="hot" d="M255 85 H430" marker-end="url(#ahg)"/><text x="260" y="79">给 A 的 eval_breaker 置 DROP 位</text>
      <path class="hot" d="M430 115 H605" marker-end="url(#ahg)"/><text x="436" y="109">A 在 check_periodics 看到 → _Py_HandlePending</text>
      <path class="hot" d="M605 145 H780" marker-end="url(#ahg)"/><text x="610" y="139">drop_gil：locked=0 + signal</text>
      <path class="hot" d="M780 175 H255" marker-end="url(#ahg)"/><text x="380" y="169">B 抢锁成功；A 等 last_holder 变 B 才返回</text>
      <path d="M605 205 H430" marker-end="url(#ah)"/><text x="436" y="199">长 C 调用无检查点 → 间隔只是「鼓励」不强制</text>
    </svg></div>`;
  }

  /* ---------------- 16 步动画 ---------------- */
  function flowAnimHTML() {
    return `
    <h3 class="sec">分步动画 <span class="sub">${D.meta.stepCount} steps · 可单步 / 自动 / 切快慢路径</span></h3>
    <div class="anim" id="anim">
      <div class="anim-head">
        <div class="t">第 <b id="aCur">1</b> / ${D.meta.stepCount} 步 · <span id="aPhase">启动期</span></div>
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
      <p style="font-size:12px;color:var(--ink-3);margin:8px 0 0">「快速路径」= 只看有状态变更的关键步，跳过纯编排步骤（灰色圆点）。前 4 步（启动期）只在启动走一次；5-9 是编译期（每模块一次，有 pyc 缓存时跳过）；10-16 是执行期，函数调用会重复 10-14 的压帧/弹帧循环。</p>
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

  /* ---------------- 结构体与指令浏览器 ---------------- */
  const st = { mode: "struct", sel: 0, q: "", kind: "all" };

  function renderStructs() {
    const host = $("#p10");
    host.innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">DATA STRUCTURES &amp; INSTRUCTIONS</div>
      <h2>${D.structs.length} 个核心结构体 + ${D.opcodes.length} 个 opcode + ${D.insts.length} 条 DSL 指令</h2>
      <p>结构体：PyObject（对象头）、PyTypeObject（类型）、PyCodeObject（字节码容器）、_PyInterpreterFrame（帧）、PyThreadState（线程状态）、GIL/GC 运行时、pymalloc 的 pool/arena。指令：opcode_ids.h 的 ${D.opcodes.length} 个编号 + bytecodes.c 的 ${D.insts.length} 条 DSL 定义（inst/macro/op/pseudo/spec_op 五类，含栈效果与特化家族）。每个字段名、类型、行号、条件编译标注都由脚本从源码解析，不是手抄。</p>
    </div>
    <div class="seg" id="stMode" style="margin-bottom:14px">
      <button data-mode="struct" class="on">结构体（${D.structs.length}）</button>
      <button data-mode="opcode">opcode 编号（${D.opcodes.length}）</button>
      <button data-mode="inst">DSL 指令（${D.insts.length}）</button>
    </div>
    <div id="stHost"></div>`;
    $("#stMode").onclick = (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      st.mode = b.dataset.mode; st.sel = 0; st.q = ""; st.kind = "all";
      $$("#stMode button").forEach((x) => x.classList.toggle("on", x === b));
      drawMode();
    };
    drawMode();
  }

  function drawMode() {
    if (st.mode === "struct") drawStructMode();
    else if (st.mode === "opcode") drawOpcodeMode();
    else drawInstMode();
  }

  function drawStructMode() {
    $("#stHost").innerHTML = `
    <div class="split">
      <div class="tlist" id="sList"></div>
      <div>
        <div class="toolbar"><input type="search" id="sQ" placeholder="在字段名与类型里搜索，例如 ob_refcnt / localsplus / gil"></div>
        <div id="sBody"></div>
      </div>
    </div>`;
    const list = $("#sList");
    list.innerHTML = D.structs.map((s, i) =>
      `<button data-i="${i}" class="${i === st.sel ? "on" : ""}">${s.name}<small>${s.fields.length} fields</small></button>`).join("");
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
        <div class="top"><span class="nm">struct ${esc(s.name)}</span><span class="cp">${refBadge(s.path + ":" + s.line)}</span></div>
        <div class="x">${esc(s.desc || "")}</div>
      </div>
      <div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>字段</th><th>类型</th><th>注释 / 条件编译</th><th>行号</th></tr></thead>
        <tbody>${rows.map((f) =>
          `<tr><td><code>${esc(f.name)}</code></td><td style="font-family:var(--mono);font-size:11.8px">${esc(f.type)}</td><td style="font-size:12.2px;color:var(--ink-2)">${esc(f.note || "")}${f.cond ? ` <span class="sc trap" style="font-size:10.5px">${esc(f.cond)}</span>` : ""}</td><td>${refBadge(s.path + ":" + f.line)}</td></tr>`
        ).join("") || `<tr><td colspan="4"><div class="empty">没有匹配的字段</div></td></tr>`}</tbody>
      </table></div>
      <p style="font-size:12.4px;color:var(--ink-3)">共 ${s.fields.length} 个字段，按源码顺序。条件编译字段（#if/#ifdef）标了实际展开条件——同一结构体在 GIL 版与 free-threading 版布局不同。点行号复制路径。</p>`;
  }

  function drawOpcodeMode() {
    $("#stHost").innerHTML = `
    <div class="toolbar">
      <input type="search" id="opQ" placeholder="搜索 opcode，例如 CALL / LOAD / BINARY / JUMP">
      <span class="cnt" id="opCnt"></span>
    </div>
    <div id="opBody"></div>
    <p style="font-size:12.4px;color:var(--ink-3)">来源 Include/opcode_ids.h。opcode 是 8-bit 编号，与 8-bit oparg 拼成 16-bit code unit。带 INSTRUMENTED_ 前缀的是监控插桩变体； pseudo 指令（如 ENTRY）不占编号。</p>`;
    $("#opQ").oninput = drawOpcodes;
    drawOpcodes();
  }

  function drawOpcodes() {
    const q = ($("#opQ").value || "").trim().toLowerCase();
    const list = D.opcodes.filter((o) => !q || o.name.toLowerCase().includes(q));
    $("#opCnt").textContent = `${list.length} / ${D.opcodes.length}`;
    $("#opBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>opcode</th><th>编号</th><th>位置</th></tr></thead>
      <tbody>${list.map((o) => `<tr><td><code>${esc(o.name)}</code></td><td style="font-family:var(--mono);color:var(--ok)">${o.id}</td><td>${refBadge("Include/opcode_ids.h:" + o.line)}</td></tr>`).join("") || `<tr><td colspan="3"><div class="empty">没有匹配</div></td></tr>`}</tbody>
    </table></div>`;
  }

  function drawInstMode() {
    const kinds = ["all", ...new Set(D.insts.map((i) => i.kind))];
    $("#stHost").innerHTML = `
    <div class="toolbar">
      <input type="search" id="inQ" placeholder="搜索指令名或家族，例如 CALL / LOAD_ATTR / BINARY_OP">
      <select id="inK">${kinds.map((k) => `<option value="${k}">${k === "all" ? "全部类型" : k}</option>`).join("")}</select>
      <span class="cnt" id="inCnt"></span>
    </div>
    <div id="inBody"></div>
    <p style="font-size:12.4px;color:var(--ink-3)">来源 Python/bytecodes.c。inst=独立指令；macro=多指令组合；op=特化变体（pure op 无副作用）；pseudo=伪指令（汇编期展开）；spec_op=特化入口。family 列标出它属于哪个特化家族。</p>`;
    $("#inQ").oninput = drawInsts;
    $("#inK").onchange = drawInsts;
    drawInsts();
  }

  function drawInsts() {
    const q = ($("#inQ").value || "").trim().toLowerCase();
    const k = $("#inK").value;
    const list = D.insts.filter((i) =>
      (k === "all" || i.kind === k) &&
      (!q || (i.name + " " + (i.family || "")).toLowerCase().includes(q)));
    $("#inCnt").textContent = `${list.length} / ${D.insts.length}`;
    const rows = list.slice(0, 300).map((i) => `<tr>
      <td><code>${esc(i.name)}</code></td>
      <td><span class="sc ${i.kind === "op" ? "hi" : ""}">${esc(i.kind)}</span></td>
      <td style="font-family:var(--mono);font-size:11.4px;color:var(--ink-2)">${esc(i.stack || "—")}</td>
      <td style="font-size:11.8px">${esc(i.family || "—")}</td>
      <td>${refBadge("Python/bytecodes.c:" + i.line)}</td></tr>`).join("");
    $("#inBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>指令</th><th>类型</th><th>栈效果</th><th>特化家族</th><th>位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="5"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>
      ${list.length > 300 ? `<p style="font-size:12px;color:var(--ink-3)">仅显示前 300 条，共 ${list.length} 条。用搜索缩小范围。</p>` : ""}`;
  }

  /* ---------------- 参数手册 ---------------- */
  const ps = { q: "", c: "all", trap: false, sort: "impact" };
  function renderParams() {
    const comps = ["all", ...new Set(D.params.map((p) => p.c))];
    $("#p11").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">PARAMETERS</div>
      <h2>${D.params.length} 个值得看的参数，和 ${D.meta.cliCount + D.meta.xoptionCount + D.meta.envCount} 个能查的</h2>
      <p>上方是策展表：按「影响大 / 常调 / 易误解」筛出来。特别注意标「条件编译」的参数——-X gil/tlbc 只在 free-threading 构建存在、pystats 要 Py_STATS、showrefcount/presite 要 Py_DEBUG，标准构建里它们根本不存在。全量 ${D.meta.cliCount} 个 CLI + ${D.meta.xoptionCount} 个 -X + ${D.meta.envCount} 个环境变量（含 help 原文与条件编译标注）在 12 节，全部由脚本解析。</p>
    </div>

    <h3 class="sec">筛选标准 <span class="sub">为什么是这些，不是全部</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>标准</th><th>含义</th></tr></thead>
      <tbody>${D.criteria.map((c) => `<tr><td>${c.k}</td><td>${c.x}</td></tr>`).join("")}</tbody>
    </table></div>

    <div class="toolbar">
      <input type="search" id="pQ" placeholder="搜索参数名或说明，例如 gil / dev / importtime / path">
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
          ${p.cond ? `<span class="sc trap">需 ${esc(p.cond)}</span>` : ""}
          ${p.env ? `<span class="sc">env ${esc(p.env)}</span>` : ""}
          <span class="sp" style="flex:1"></span>
          ${refBadges(p.loc)}
        </div>
      </div>`).join("") || `<div class="empty">没有符合条件的参数</div>`;
  }

  /* ---------------- 事实表与全量选项 ---------------- */
  function renderAnnos() {
    $("#p12").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">FACTS &amp; FULL TABLES</div>
      <h2>${D.meta.cliCount} 个 CLI + ${D.meta.xoptionCount} 个 -X + ${D.meta.envCount} 个环境变量 + ${D.meta.configCount} 个 PyConfig 字段</h2>
      <p>全部由脚本从 main ${esc(D.meta.commit)}（${esc(D.meta.version)}）源码解析：initconfig.c 的 usage_help / usage_xoptions / usage_envvars 字符串块（含 #ifdef 条件编译标注）、SPEC() 宏配置字段、关键常量宏定义原值。行号构建期校验。</p>
    </div>

    <h3 class="sec">关键常量 <span class="sub">宏定义原值 · 决定行为的硬数字</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>常量</th><th>值</th><th>含义</th><th>位置</th></tr></thead>
      <tbody>${D.constants.map((c) => `<tr><td><code>${esc(c.name)}</code></td><td style="font-family:var(--mono);color:var(--ok)">${esc(String(c.value))}</td><td style="font-size:12px;color:var(--ink-2)">${esc(c.desc || "")}</td><td>${refBadge(c.path + ":" + c.line)}</td></tr>`).join("")}</tbody>
    </table></div>

    <h3 class="sec">CLI 选项全量 <span class="sub">${D.meta.cliCount} 个 · 脚本解析 usage_help</span></h3>
    <div class="toolbar">
      <input type="search" id="cliQ" placeholder="搜索 CLI，例如 -X / -c / -m / isolated">
      <span class="cnt" id="cliCnt"></span>
    </div>
    <div id="cliBody"></div>

    <h3 class="sec">-X 选项全量 <span class="sub">${D.meta.xoptionCount} 个 · 实现特定旋钮（含条件编译）</span></h3>
    <div class="toolbar">
      <input type="search" id="xQ" placeholder="搜索 -X，例如 dev / gil / importtime / tracemalloc">
      <span class="cnt" id="xCnt"></span>
    </div>
    <div id="xBody"></div>

    <h3 class="sec">环境变量全量 <span class="sub">${D.meta.envCount} 个 · PYTHON* 兜底层</span></h3>
    <div class="toolbar">
      <input type="search" id="envQ" placeholder="搜索环境变量，例如 PATH / HOME / UNBUFFERED / MALLOC">
      <span class="cnt" id="envCnt"></span>
    </div>
    <div id="envBody"></div>

    <h3 class="sec">PyConfig 字段全量 <span class="sub">${D.meta.configCount} 个 · SPEC() 宏 · 嵌入 API 的配置面</span></h3>
    <div class="toolbar">
      <input type="search" id="cfgQ" placeholder="搜索配置字段，例如 path / utf8 / isolated / gil">
      <select id="cfgV">
        <option value="all">全部可见性</option>
        <option value="PUBLIC">PUBLIC</option>
        <option value="READ_ONLY">READ_ONLY</option>
        <option value="INIT_ONLY">INIT_ONLY</option>
      </select>
      <span class="cnt" id="cfgCnt"></span>
    </div>
    <div id="cfgBody"></div>`;
    $("#cliQ").oninput = drawCli;
    $("#xQ").oninput = drawX;
    $("#envQ").oninput = drawEnv;
    $("#cfgQ").oninput = drawCfg;
    $("#cfgV").onchange = drawCfg;
    drawCli(); drawX(); drawEnv(); drawCfg();
  }

  function condTag(cond) {
    return cond ? `<span class="sc trap" style="font-size:10.5px">${esc(cond)}</span>` : "—";
  }

  function drawCli() {
    const q = ($("#cliQ").value || "").trim().toLowerCase();
    const list = D.cliOptions.filter((f) => !q || (f.flag + " " + (f.help || "") + " " + (f.env || "")).toLowerCase().includes(q));
    $("#cliCnt").textContent = `${list.length} / ${D.cliOptions.length}`;
    $("#cliBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>flag</th><th>help 原文</th><th>环境变量</th><th>条件</th><th>位置</th></tr></thead>
      <tbody>${list.map((f) => `<tr>
        <td style="font-family:var(--mono);font-size:11.4px">${esc(f.flag + (f.arg || ""))}</td>
        <td style="font-size:12px;color:var(--ink-2)">${esc((f.help || "—").replace(/\s+/g, " "))}</td>
        <td style="font-family:var(--mono);font-size:11px;color:var(--ink-3)">${esc(f.env || "—")}</td>
        <td>${condTag(f.cond)}</td>
        <td>${refBadge("Python/initconfig.c:" + f.line)}</td></tr>`).join("") || `<tr><td colspan="5"><div class="empty">没有匹配</div></td></tr>`}</tbody>
    </table></div>`;
  }

  function drawX() {
    const q = ($("#xQ").value || "").trim().toLowerCase();
    const list = D.xoptions.filter((f) => !q || (f.name + " " + (f.help || "") + " " + (f.env || "")).toLowerCase().includes(q));
    $("#xCnt").textContent = `${list.length} / ${D.xoptions.length}`;
    $("#xBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>-X 选项</th><th>help 原文</th><th>环境变量</th><th>条件编译</th><th>位置</th></tr></thead>
      <tbody>${list.map((f) => `<tr>
        <td style="font-family:var(--mono);font-size:11.4px">-X ${esc(f.name + (f.arg || ""))}</td>
        <td style="font-size:12px;color:var(--ink-2)">${esc((f.help || "—").replace(/\s+/g, " "))}</td>
        <td style="font-family:var(--mono);font-size:11px;color:var(--ink-3)">${esc(f.env || "—")}</td>
        <td>${condTag(f.cond)}</td>
        <td>${refBadge("Python/initconfig.c:" + f.line)}</td></tr>`).join("") || `<tr><td colspan="5"><div class="empty">没有匹配</div></td></tr>`}</tbody>
    </table></div>
    <p style="font-size:12px;color:var(--ink-3)">标 Py_GIL_DISABLED 的只在 free-threading 构建存在；Py_STATS / Py_DEBUG 同理。标准构建里这些选项会被拒绝（unknown option）。</p>`;
  }

  function drawEnv() {
    const q = ($("#envQ").value || "").trim().toLowerCase();
    const list = D.envVars.filter((f) => !q || (f.name + " " + (f.help || "")).toLowerCase().includes(q));
    $("#envCnt").textContent = `${list.length} / ${D.envVars.length}`;
    $("#envBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>环境变量</th><th>help 原文</th><th>条件编译</th><th>位置</th></tr></thead>
      <tbody>${list.map((f) => `<tr>
        <td style="font-family:var(--mono);font-size:11.4px">${esc(f.name)}</td>
        <td style="font-size:12px;color:var(--ink-2)">${esc((f.help || "—").replace(/\s+/g, " "))}</td>
        <td>${condTag(f.cond)}</td>
        <td>${refBadge("Python/initconfig.c:" + f.line)}</td></tr>`).join("") || `<tr><td colspan="4"><div class="empty">没有匹配</div></td></tr>`}</tbody>
    </table></div>`;
  }

  function drawCfg() {
    const q = ($("#cfgQ").value || "").trim().toLowerCase();
    const v = $("#cfgV").value;
    const list = D.configSpecs.filter((f) =>
      (v === "all" || f.visibility === v) &&
      (!q || (f.name + " " + f.type).toLowerCase().includes(q)));
    $("#cfgCnt").textContent = `${list.length} / ${D.configSpecs.length}`;
    $("#cfgBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>字段</th><th>类型</th><th>可见性</th><th>位置</th></tr></thead>
      <tbody>${list.map((f) => `<tr>
        <td><code>${esc(f.name)}</code></td>
        <td style="font-family:var(--mono);font-size:11.4px">${esc(f.type)}</td>
        <td><span class="sc ${f.visibility === "PUBLIC" ? "hi" : ""}">${esc(f.visibility)}</span></td>
        <td>${refBadge("Python/initconfig.c:" + f.line)}</td></tr>`).join("") || `<tr><td colspan="4"><div class="empty">没有匹配</div></td></tr>`}</tbody>
    </table></div>
    <p style="font-size:12px;color:var(--ink-3)">PUBLIC=稳定 API 可读写；READ_ONLY=初始化后只读；INIT_ONLY=仅初始化期可设。嵌入 CPython（Py_InitializeFromConfig）时这就是你的配置面。</p>`;
  }

  /* ---------------- 术语表 ---------------- */
  function renderGlossary() {
    $("#p13").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">GLOSSARY</div>
      <h2>术语表：先把词对上，再谈机制</h2>
      <p>统一「英文 → 中文 → 一句话解释」，正文用的都是这套。特别注意：GIL 是 interpreter 级不是进程级、特化不是 JIT、frame 在数据栈不在 C 栈、free-threading 是构建选项不是运行时开关。</p>
    </div>
    <div class="toolbar"><input type="search" id="glQ" placeholder="搜索术语，例如 GIL / 特化 / 帧 / QSBR"></div>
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
      <p>全部「结论级」说法都在下面，可逐条去核。标「推断」的由代码结构推出但源码未明说；没找到证据的不编。</p>
    </div>
    <div class="cards">
      <div class="card"><div class="n" style="color:var(--ok)">${count("源码支撑")}</div><div class="l">源码支撑</div><div class="d">能指到具体代码行为</div></div>
      <div class="card"><div class="n" style="color:var(--accent)">${count("注释原话")}</div><div class="l">注释原话</div><div class="d">作者写在注释/InternalDocs 里的意图</div></div>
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
        <li><code>tools/scan.py</code>：正则/括号配平解析源码产出 <code>data/facts.json</code> —— ${D.meta.opcodeCount} 个 opcode 编号、${D.meta.instCount} 条 DSL 指令（五类 + 栈效果 + 特化家族）、${D.meta.symbolCount} 个符号行号、${D.structs.length} 个结构体 ${D.structs.reduce((a, s) => a + s.fields.length, 0)} 个字段（含条件编译标注）、${D.meta.cliCount} 个 CLI / ${D.meta.xoptionCount} 个 -X / ${D.meta.envCount} 个环境变量 / ${D.meta.configCount} 个 PyConfig 字段、${D.constants.length} 个关键常量。</li>
        <li><code>tools/refs.py</code>：引用校验层。R() 要求符号在扫描结果里；L() 读真实文件确认该行包含预期文本；CONST()/XOPT()/ENV()/CLI()/CFG()/OP() 要求常量/选项/opcode 存在。</li>
        <li><code>tools/build_data.py</code>：人工讲解 + 脚本事实装配成 <code>assets/data.js</code>；任一引用对不上，构建直接失败。</li>
      </ul>
      <p><b>页面里的行号是构建时从源码读出来的。</b>你 clone 的版本不同行号会漂移，但符号名和文件路径仍然有效。基线：main（commit ${esc(D.meta.commit)}，${esc(D.meta.version)}，${esc(D.meta.date)}）。</p>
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
