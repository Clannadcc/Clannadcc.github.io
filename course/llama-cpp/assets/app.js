/* ============================================================
   llama.cpp 源码课 · 渲染与交互
   数据全部来自 assets/data.js（由 tools/build_data.py 生成，
   行号经 refs.py 构建期校验）
   ============================================================ */
(function () {
  const D = window.LLAMACPP;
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
    { id: "m1", idx: "01", nav: "架构：一个进程三层世界", group: "分层" },
    { id: "m2", idx: "02", nav: "主流程：token 的 16 步", group: null },
    { id: "m3", idx: "03", nav: "GGUF 与 mmap 加载", group: null },
    { id: "m4", idx: "04", nav: "HTTP 协议栈与采样链", group: "深入" },
    { id: "m5", idx: "05", nav: "GGML 张量执行引擎", group: null },
    { id: "m6", idx: "06", nav: "高性能：量化直算·SIMD", group: null },
    { id: "m7", idx: "07", nav: "KV 池·批预算·连续批处理", group: null },
    { id: "m8", idx: "08", nav: "命令行与运维", group: null },
    { id: "m9", idx: "09", nav: "构建、测试与调试", group: null },
    { id: "p10", idx: "10", nav: "结构体与量化块浏览器", group: "工具" },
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
    const saved = qp || localStorage.getItem("llamacpp-theme");
    const dark = qp ? qp === "dark" : saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    updateThemeBtn();
    $("#themeBtn").onclick = () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("llamacpp-theme", next);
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
        llama.cpp master ${esc(m.commit)} · 源码 + 原理 + 运维 + 优化 · 全景贯通
      </div>
      <h2>一个 token 怎么诞生？<br>从 HTTP 进来到 SSE 流出去的 16 步之旅</h2>
      <p>这份报告面向「会 C 和 Linux 命令行，但没接触过 LLM 推理引擎」的读者。不要求你改代码，只要求读完能在大脑里放一张图：一个进程里三层库怎么分工（tools/common → libllama → libggml）、GGUF 权重怎么 mmap 零拷贝就位、KV cache 怎么按格子管理、量化权重怎么不解压直接点积、采样链怎么把 logits 变成 token、卡在哪一环该看哪个参数。基线是 2026-12-08 的 master——采样链默认值、加载模式参数、server 端口都和你看过的旧博客不一样了，本课全部按新源码核对。</p>
      <div class="meta-row">
        <span class="pill">llama.cpp <b>${esc(m.commit)}</b> · ${esc(m.date)}</span>
        <span class="pill">C/C++ <b>${fmt(m.cppFiles)}</b> 个文件 · <b>${fmt(m.cppLines)}</b> 行</span>
        <span class="pill">CLI 参数 <b>${m.cliArgCount}</b> · HTTP 路由 <b>${m.routeCount}</b></span>
        <span class="pill">硬件后端 <b>${m.backendCount}</b> · 量化块 <b>${m.quantBlockCount}</b></span>
      </div>
    </div>

    <h3 class="sec">全景图 <span class="sub">点击任意方块，跳到讲它的那一节</span></h3>
    <div class="arch-wrap">${archSVG()}</div>
    <p class="arch-tip">蓝色箭头 = 一个 token 的数据路径（02 节动画走的路线）；虚线 = 加载/控制路径。上层是应用层（HTTP/CLI），中层是 libllama（KV+图+采样），下层是 libggml（张量+多后端执行）。全部在<b>同一个进程</b>里。</p>
    <p class="scroll-hint">← 图可左右滑动 →</p>

    <div class="cards">
      <div class="card"><div class="n">1</div><div class="l">进程 · 三层库</div><div class="d">tools/common → libllama → libggml，函数调用不跨进程。</div></div>
      <div class="card"><div class="n">${m.stepCount}</div><div class="l">主流程步数</div><div class="d">从 POST 到 SSE 帧，可单步回放、切快慢路径。</div></div>
      <div class="card"><div class="n">${m.symbolCount}</div><div class="l">已校验符号</div><div class="d">每个引用指向真实文件行，构建时逐条校验。</div></div>
      <div class="card"><div class="n">${m.paramCount}</div><div class="l">策展参数</div><div class="d">按影响大/常调/易误解筛出，另有 ${m.cliArgCount} 个全量表。</div></div>
    </div>

    <h3 class="sec">三层各管什么 <span class="sub">一句话分工</span></h3>
    <div class="prose">
      <ul>
        <li><b>应用层（tools/ + common/）</b>：server 的 httplib 线程池接单，tokenize 翻译，task 入队；worker 线程跑推理循环；结果从 result 队列流回 HTTP 线程写 SSE。cli/quantize/bench 等工具同层。</li>
        <li><b>libllama（src/）</b>：llama_model（权重+词表，只读可共享）、llama_context（KV cache+计算图+输出缓冲）、llama_sampler（采样链）。decode 的全部编排在这层。</li>
        <li><b>libggml（ggml/）</b>：张量即图节点，backend scheduler 按算子支持度把图切给 CPU 线程池 / CUDA / Metal 等 19 个后端。量化矩阵乘在这里直接点积不解压。</li>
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
      <p>每条结论后面跟着一个蓝色小徽标，形如 <code>llama-context.cpp:2152</code>。点一下复制完整路径。行号不是手抄的：<code>tools/scan.py</code> 用正则/括号配平解析源码生成 <code>facts.json</code>（368 个 CLI 参数、270 个符号、6 个结构体字段表、27 个量化块、42 条路由），<code>tools/build_data.py</code> 装配时经 <code>refs.py</code> 逐个校验，行号对不上直接构建失败。</p>
      <p><b>关于「基线很新」</b>：这一版和你看过的旧教程差异不小——server 默认端口 <b>9931</b>（不是 8080）、采样默认 top_k=40/top_p=0.95/min_p=0.05/temp=0.8、加载模式重构成 <code>--load-mode</code>、<code>llama_decode</code> 标了 DEPRECATED（新入口 <code>llama_process</code>）、新增 <code>--fit</code> 显存自适应（默认开）。正文把这些「旧认知陷阱」逐个标出。</p>
    </div>

    <h3 class="sec">建议的读法</h3>
    <div class="prose">
      <ul>
        <li><b>第一遍（40 分钟）</b>：看完这页的图，走一遍 02 节 16 步动画。不要停、不要点引用，先建立「谁在哪层、先后顺序」的时间感：启动期铺路（1-5），prefill 记账（6-11），decode 循环跑车（12-16）。</li>
        <li><b>第二遍（按需）</b>：想懂为什么第二次提问快 → 07 前缀缓存；为什么量化模型反而快 → 06 量化直算；OOM/上下文不够 → 07+08；部署连不上 → 04+08（host/port）；输出乱码或不停 → 04 采样链。</li>
        <li><b>第三遍（动手时）</b>：打开 11 节参数手册，按「易误解」筛一遍。这套栈的坑一半在参数语义：port 默认 9931、ngl 从尾部数、swa-full 两层默认打架、fit 会真改参数、采样三件套默认叠加。</li>
      </ul>
    </div>
    <div class="pager" id="pager"></div>
    <div class="footer">数据来源：本地仓库 <code>~/git/llama.cpp</code>（master，commit ${esc(m.commit)}，浅克隆）。生成脚本见 <code>course/llama-cpp/tools/</code>：scan.py（静态扫描）→ refs.py（引用校验）→ build_data.py（装配）。</div>
    `;
  }

  /* ---------------- 架构图（单进程三层全景） ---------------- */
  function archSVG() {
    const n = (x, y, w, h, label, sub, mod) => `
      <g class="node" data-m="${mod}" data-name="${esc(label)}">
        <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="9"/>
        <text x="${x + w / 2}" y="${y + (sub ? h / 2 - 2 : h / 2 + 5)}" text-anchor="middle">${label}</text>
        ${sub ? `<text class="sub" x="${x + w / 2}" y="${y + h / 2 + 14}" text-anchor="middle">${sub}</text>` : ""}
      </g>`;
    return `
    <svg class="arch" viewBox="0 0 920 700" role="img" aria-label="llama.cpp 单进程三层架构图">
      <defs>
        <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--line-2)"/>
        </marker>
        <marker id="ahg" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--accent)"/>
        </marker>
      </defs>

      <rect class="zone" x="20" y="26" width="880" height="150" rx="14"/>
      <text class="zone-label" x="36" y="46">应用层 · tools/server（httplib 线程池 + queue worker 线程）</text>
      <rect class="zone" x="20" y="204" width="880" height="180" rx="14"/>
      <text class="zone-label" x="36" y="224">libllama · llama_context::decode（worker 线程内）</text>
      <rect class="zone" x="20" y="412" width="880" height="150" rx="14"/>
      <text class="zone-label" x="36" y="432">libggml · 张量图与多后端执行（ggml 线程池 / GPU）</text>
      <rect class="zone" x="20" y="590" width="880" height="80" rx="14"/>
      <text class="zone-label" x="36" y="610">存储与加载 · 启动期一次</text>

      ${n(40, 60, 140, 60, "客户端", "POST /v1/chat", "m4")}
      ${n(210, 60, 160, 60, "httplib 路由", "42 条 · 线程池", "m4")}
      ${n(400, 60, 160, 60, "tokenize + task", "queue_tasks 入队", "m2")}
      ${n(590, 60, 150, 60, "槽位调度", "LCP 相似度选槽", "m7")}
      ${n(770, 60, 114, 60, "SSE 输出", "queue_results", "m4")}
      ${n(40, 132, 844, 30, "server_queue worker 线程：update_slots() 死循环 · pre_decode → decode → post_decode（server-context.cpp:3540）", "", "m1")}

      ${n(40, 240, 150, 60, "batch 切分", "n_batch→ubatch", "m2")}
      ${n(220, 240, 160, 60, "KV find_slot", "环形找格子", "m7")}
      ${n(410, 240, 170, 60, "建图 / 复用", "can_reuse 判定", "m5")}
      ${n(610, 240, 130, 60, "logits 拷回", "async get", "m2")}
      ${n(770, 240, 114, 60, "采样链", "9 器 + dist", "m4")}
      ${n(40, 316, 190, 54, "KV cache 池", "cells 账本 · seq_rm/add", "m7")}
      ${n(260, 316, 170, 54, "llama_model", "权重只读 · 多 ctx 共享", "m3")}
      ${n(460, 316, 160, 54, "图结果缓存", "gf_res_prev 复用", "m5")}
      ${n(650, 316, 234, 54, "accept → 下一轮 decode（每槽 1 token 混批）", "", "m2")}

      ${n(40, 448, 180, 62, "backend sched", "supports_op 切 split", "m5")}
      ${n(250, 448, 170, 62, "CPU 线程池", "barrier 逐节点", "m6")}
      ${n(450, 448, 160, 62, "量化直算", "Q4_K×Q8_K vec_dot", "m6")}
      ${n(640, 448, 120, 62, "CUDA/Metal", "graph replay", "m6")}
      ${n(790, 448, 94, 62, "gallocr", "内存复用", "m5")}
      ${n(40, 522, 844, 28, "19 个后端目录：cpu / cuda / metal / vulkan / hip / sycl / rpc / opencl / cann / hexagon / webgpu …（ggml/src/）", "", "m9")}

      ${n(40, 622, 200, 36, "GGUF 文件 · 魔数+KV+张量目录+数据区", "", "m3")}
      ${n(270, 622, 180, 36, "mmap 零拷贝 · page cache", "", "m3")}
      ${n(480, 622, 180, 36, "--fit 显存自适应 · ngl 分层", "", "m8")}
      ${n(690, 622, 194, 36, "quantize / bench / perplexity 工具", "", "m8")}

      <path class="arrow hot" d="M180 90 H204" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M370 90 H394" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M560 90 H584" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M665 120 C 665 180, 115 200, 115 234" marker-end="url(#ahg)"/>
      <text class="alabel" x="140" y="192">worker 线程取 task</text>
      <path class="arrow hot" d="M190 270 H214" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M380 270 H404" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M495 300 C 495 380, 130 400, 130 442" marker-end="url(#ahg)"/>
      <text class="alabel" x="150" y="398">graph_compute_async</text>
      <path class="arrow hot" d="M220 479 H244" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M420 479 H444" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M610 479 H634" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M700 448 C 700 380, 675 320, 675 306" marker-end="url(#ahg)"/>
      <text class="alabel" x="706" y="392">logits 就绪</text>
      <path class="arrow hot" d="M740 270 H764" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M827 300 V 310" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M767 370 C 767 400, 827 180, 827 126" marker-end="url(#ahg)"/>
      <text class="alabel" x="836" y="200">result 入队→SSE</text>
      <path class="arrow hot" d="M740 90 H764" marker-end="url(#ahg)"/>
      <path class="arrow" d="M300 316 V 306" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <path class="arrow" d="M135 316 C 135 300, 300 300, 300 306" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="150" y="302">读写 KV</text>
      <path class="arrow" d="M345 370 V 442" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="352" y="410">权重张量</text>
      <path class="arrow" d="M140 622 C 140 560, 345 420, 345 376" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="60" y="560">mmap 加载（启动期）</text>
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
      ${m.id === "m5" ? seqSVGGraph() : ""}
      ${m.id === "m6" ? seqSVGQuant() : ""}
      ${m.id === "m7" ? seqSVGRing() : ""}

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
    <h3 class="sec">时序图 <span class="sub">单进程内的线程接力（decode 循环简化）</span></h3>
    <div class="seq"><svg viewBox="0 0 860 340">
      ${["客户端", "httplib 线程", "queue", "worker 线程", "ggml 执行", "采样链"].map((a, i) => {
        const x = 60 + i * 150;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="320" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M60 50 H210" marker-end="url(#ahg)"/><text x="70" y="44">6 POST /v1/chat</text>
      <path class="hot" d="M210 80 H360" marker-end="url(#ahg)"/><text x="220" y="74">tokenize + task 入队</text>
      <path class="hot" d="M360 110 H510" marker-end="url(#ahg)"/><text x="370" y="104">7-9 选槽·前缀匹配·KV 找格</text>
      <path class="hot" d="M510 140 H660" marker-end="url(#ahg)"/><text x="516" y="134">10-11 建图/复用 → 分片执行</text>
      <path class="hot" d="M660 170 H510" marker-end="url(#ahg)"/><text x="516" y="164">logits 异步拷回</text>
      <path class="hot" d="M510 200 H810" marker-end="url(#ahg)"/><text x="560" y="194">12 synchronize → 采样链</text>
      <path class="hot" d="M810 230 H510" marker-end="url(#ahg)"/><text x="560" y="224">13-15 token → detokenize → accept</text>
      <path class="hot" d="M510 260 H360" marker-end="url(#ahg)"/><text x="370" y="254">14 result 入队</text>
      <path class="hot" d="M360 290 H210" marker-end="url(#ahg)"/><text x="220" y="284">recv() 取帧</text>
      <path class="hot" d="M210 315 H60" marker-end="url(#ahg)"/><text x="70" y="309">SSE data: 帧（16 每 token 重复 8-15）</text>
    </svg></div>`;
  }

  function seqSVGGraph() {
    return `
    <h3 class="sec">一张图的诞生与执行 <span class="sub">建图≠执行，中间隔着调度器</span></h3>
    <div class="seq"><svg viewBox="0 0 860 250">
      ${["build_*（写说明书）", "cgraph", "backend sched", "CPU 线程池", "GPU 队列"].map((a, i) => {
        const x = 80 + i * 175;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="230" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M80 55 H255" marker-end="url(#ahg)"/><text x="86" y="49">ggml_mul_mat 等只建节点（惰性）</text>
      <path class="hot" d="M255 85 H430" marker-end="url(#ahg)"/><text x="260" y="79">alloc_graph：supports_op 选后端 + 切 split</text>
      <path class="hot" d="M430 115 H605" marker-end="url(#ahg)"/><text x="436" y="109">CPU split：逐节点执行 + barrier</text>
      <path class="hot" d="M430 145 H780" marker-end="url(#ahg)"/><text x="500" y="139">GPU split：kernel 发射（可 graph replay）</text>
      <path d="M605 175 H430" marker-end="url(#ah)"/><text x="436" y="169">跨 split 自动插 tensor copy + event 同步</text>
      <path d="M255 205 H80" marker-end="url(#ah)"/><text x="90" y="199">拓扑不变 → can_reuse 直接重跑（跳过建图）</text>
    </svg></div>`;
  }

  function seqSVGQuant() {
    return `
    <h3 class="sec">量化直算数据流 <span class="sub">权重不解压，激活临时压缩</span></h3>
    <div class="seq"><svg viewBox="0 0 860 250">
      ${["Q4_K 权重", "type_traits 查表", "F32 激活", "Q8_K work buf", "vec_dot SIMD"].map((a, i) => {
        const x = 80 + i * 175;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="230" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M80 55 H255" marker-end="url(#ahg)"/><text x="86" y="49">src0->type=Q4_K → vec_dot_type=Q8_K</text>
      <path class="hot" d="M430 85 H605" marker-end="url(#ahg)"/><text x="436" y="79">from_float 批量压缩（只转小头）</text>
      <path class="hot" d="M605 115 H780" marker-end="url(#ahg)"/><text x="610" y="109">16×16 tiling 逐块整数点积</text>
      <path class="hot" d="M80 145 H780" marker-end="url(#ahg)"/><text x="300" y="139">权重块直接进点积（4.5bit/权重搬运，不反量化）</text>
      <path d="M780 175 H430" marker-end="url(#ah)"/><text x="480" y="169">累加 × d·dmin 缩放 → F32 输出</text>
      <path d="M255 205 H80" marker-end="url(#ah)"/><text x="86" y="199">连续内存时 llamafile_sgemm 接管整个算子</text>
    </svg></div>`;
  }

  function seqSVGRing() {
    return `
    <h3 class="sec">KV 格子的环形生命周期 <span class="sub">找格→记账→碎片→整理</span></h3>
    <div class="seq"><svg viewBox="0 0 860 250">
      ${["ubatch 到来", "find_slot", "cells 账本", "prepare 预演", "整理/重试"].map((a, i) => {
        const x = 80 + i * 175;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="230" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M80 55 H255" marker-end="url(#ahg)"/><text x="86" y="49">从 head 环形搜索连续空格</text>
      <path class="hot" d="M255 85 H430" marker-end="url(#ahg)"/><text x="260" y="79">head 前空闲过多 → 回头从头找（减碎片）</text>
      <path class="hot" d="M430 115 H605" marker-end="url(#ahg)"/><text x="436" y="109">多 ubatch 全部预演成功才 apply 写账本</text>
      <path d="M605 145 H430" marker-end="url(#ah)"/><text x="436" y="139">失败回滚（保存 cells 副本）</text>
      <path class="hot" d="M605 175 H780" marker-end="url(#ahg)"/><text x="610" y="169">FAILED_PREPARE → memory_update(true)</text>
      <path d="M780 205 H255" marker-end="url(#ah)"/><text x="380" y="199">K-shift 重旋转后重试一次；再失败报错</text>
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
      <p style="font-size:12px;color:var(--ink-3);margin:8px 0 0">「快速路径」= 只看有状态变更的关键步，跳过纯编排步骤（灰色圆点）。前 5 步（启动期）只在启动走一次；6-11 是 prefill；12-16 是 decode 循环，每生成 1 token 重复一轮（混批时每槽各 1 token）。</p>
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

  /* ---------------- 结构体与量化块浏览器 ---------------- */
  const st = { sel: 0, q: "" };
  function structList() {
    // 6 个核心结构体 + 27 个量化块，统一浏览
    const core = D.structs.map((s) => ({
      name: s.name, loc: s.loc, kind: "struct",
      note: "", fields: s.fields.map((f) => ({ name: f.name, type: f.type, line: f.line, comment: f.comment || f.default || "" })),
    }));
    const quant = D.quantBlocks.map((b) => ({
      name: b.name, loc: b.loc, kind: "quant",
      note: (b.comments || []).join("；") + (b.qk ? `（块大小 ${b.qk}）` : "") + (b.size_expr ? ` · sizeof = ${b.size_expr}` : ""),
      fields: b.fields.map((f) => ({ name: f.name, type: f.type, line: f.line, comment: f.comment || "" })),
    }));
    return core.concat(quant);
  }
  const STRUCTS = structList();

  function renderStructs() {
    const host = $("#p10");
    host.innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">DATA STRUCTURES</div>
      <h2>${D.structs.length} 个核心结构体 + ${D.quantBlocks.length} 个量化块布局</h2>
      <p>核心结构体：llama_batch（输入契约）、llama_model_params / llama_context_params（配置）、ggml_tensor / ggml_cgraph（张量与图）、gguf_context（文件头）。量化块：block_q4_0 到 block_nvfp4 的字节级布局——每个字段名、类型、行号、注释都由脚本从源码解析，不是手抄。理解 nb（字节步长）和量化块，就理解了 ggml 的一半。</p>
    </div>
    <div class="split">
      <div class="tlist" id="sList"></div>
      <div>
        <div class="toolbar"><input type="search" id="sQ" placeholder="在字段名与类型里搜索，例如 ne / qs / scales / n_ctx"></div>
        <div id="sBody"></div>
      </div>
    </div>`;
    const list = $("#sList");
    list.innerHTML = STRUCTS.map((s, i) =>
      `<button data-i="${i}" class="${i === 0 ? "on" : ""}">${s.kind === "quant" ? "▪ " : ""}${s.name}<small>${s.fields.length} fields</small></button>`).join("");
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
    const s = STRUCTS[st.sel];
    const q = st.q;
    const rows = s.fields.filter((f) => !q || f.name.toLowerCase().includes(q) || f.type.toLowerCase().includes(q));
    $("#sBody").innerHTML = `
      <div class="pcard">
        <div class="top"><span class="nm">${s.kind === "quant" ? "quant block" : "struct"} ${esc(s.name)}</span><span class="cp">${refBadge(s.loc)}</span></div>
        ${s.note ? `<div class="x">${esc(s.note)}</div>` : ""}
      </div>
      <div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>字段</th><th>类型</th><th>注释</th><th>行号</th></tr></thead>
        <tbody>${rows.map((f) =>
          `<tr><td><code>${esc(f.name)}</code></td><td style="font-family:var(--mono);font-size:11.8px">${esc(f.type)}</td><td style="font-size:12.2px;color:var(--ink-2)">${esc(f.comment || "")}</td><td>${refBadge(s.loc.split(":")[0] + ":" + f.line)}</td></tr>`
        ).join("") || `<tr><td colspan="4"><div class="empty">没有匹配的字段</div></td></tr>`}</tbody>
      </table></div>
      <p style="font-size:12.4px;color:var(--ink-3)">共 ${s.fields.length} 个字段，按源码顺序。点行号复制路径。量化块的 union 成员（d/dmin 与 dm）脚本取聚合视图。</p>`;
  }

  /* ---------------- 参数手册 ---------------- */
  const ps = { q: "", c: "all", trap: false, sort: "impact" };
  function renderParams() {
    const comps = ["all", ...new Set(D.params.map((p) => p.c))];
    $("#p11").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">PARAMETERS</div>
      <h2>${D.params.length} 个值得看的参数，和 ${D.meta.cliArgCount} 个能查的</h2>
      <p>上方是策展表：按「影响大 / 常调 / 易误解」筛出来。特别注意标「推导」的参数——--fit 默认开，未显式设置的 ngl/n_ctx 会按你的显存推导，不同机器不一样，查实际值看启动日志或 /props。全量 ${D.meta.cliArgCount} 个参数定义（含 help 原文与 env 名）在 12 节，全部由脚本解析。</p>
    </div>

    <h3 class="sec">筛选标准 <span class="sub">为什么是这些，不是全部</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>标准</th><th>含义</th></tr></thead>
      <tbody>${D.criteria.map((c) => `<tr><td>${c.k}</td><td>${c.x}</td></tr>`).join("")}</tbody>
    </table></div>

    <div class="toolbar">
      <input type="search" id="pQ" placeholder="搜索参数名或说明，例如 ctx / threads / cache / top">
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
          ${p.derived ? `<span class="sc trapd">fit 推导型</span>` : ""}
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
      <h2>默认值事实表 + ${D.meta.cliArgCount} 个 CLI 参数 + ${D.meta.routeCount} 条路由 + ${D.meta.backendCount} 个后端</h2>
      <p>全部由脚本从 master ${esc(D.meta.commit)} 源码解析：llama_model_default_params / llama_context_default_params 初始化列表逐项、common.h 声明默认值、arg.cpp 的 add_opt 块（括号配平）、server.cpp 路由注册。行号构建期校验。</p>
    </div>

    <h3 class="sec">libllama 裸 API 默认值 <span class="sub">llama_context_default_params() · 初始化列表逐项解析</span></h3>
    <div class="toolbar">
      <input type="search" id="xdQ" placeholder="搜索，例如 n_ctx / type_k / flash / swa">
      <span class="cnt" id="xdCnt"></span>
    </div>
    <div id="xdBody"></div>

    <h3 class="sec">llama_model_default_params() <span class="sub">模型加载默认值</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>字段</th><th>默认值</th><th>位置</th></tr></thead>
      <tbody>${D.modelDefaults.map((p) => `<tr><td><code>${esc(p.name)}</code></td><td style="font-family:var(--mono);color:var(--ok)">${esc(p.value)}</td><td>${refBadge(p.loc)}</td></tr>`).join("")}</tbody>
    </table></div>

    <h3 class="sec">common 层关键默认值 <span class="sub">server/cli 实际起点（与裸 API 不同！）</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>字段</th><th>默认值</th><th>注释</th><th>位置</th></tr></thead>
      <tbody>${D.commonDefaults.map((p) => `<tr><td><code>${esc(p.name)}</code></td><td style="font-family:var(--mono);color:var(--ok)">${esc(p.value)}</td><td style="font-size:12px;color:var(--ink-2)">${esc(p.comment)}</td><td>${refBadge(p.loc)}</td></tr>`).join("")}</tbody>
    </table></div>
    <div class="prose"><p><b>两层默认值会打架</b>：例如 swa_full 在 common 层是 false、libllama 层是 true；n_ctx 在 common 层是 0（取模型值）、libllama 层是 512。走 server/cli 时以 common 层为准，再被 CLI/env/--fit 覆盖。</p></div>

    <h3 class="sec">采样链默认顺序 <span class="sub">common.h 声明序 + 链尾 dist/greedy</span></h3>
    <div class="prose"><p>${D.samplerOrder.order.map((o, i) => `<code>${i + 1}.${esc(o)}</code>`).join(" → ")} → <code>dist/greedy</code> ${refBadge(D.samplerOrder.loc)}</p></div>

    <h3 class="sec">CLI 参数全量 <span class="sub">${D.meta.cliArgCount} 个 · 脚本解析 arg.cpp add_opt 块</span></h3>
    <div class="toolbar">
      <input type="search" id="fQ" placeholder="搜索参数，例如 cache / threads / lora / spec">
      <span class="cnt" id="fCnt"></span>
    </div>
    <div id="fBody"></div>

    <h3 class="sec">HTTP 路由全量 <span class="sub">${D.meta.routeCount} 条 · 脚本抓取注册表</span></h3>
    <div class="toolbar">
      <input type="search" id="rQ" placeholder="搜索路由，例如 health / slots / chat">
      <span class="cnt" id="rCnt"></span>
    </div>
    <div id="rBody"></div>

    <h3 class="sec">硬件后端目录 <span class="sub">${D.meta.backendCount} 个 · ggml/src/ 目录扫描</span></h3>
    <div class="prose"><p>${D.backends.map((b) => `<code>${esc(b)}</code>`).join(" · ")}</p></div>

    <h3 class="sec">ggml 数据类型 <span class="sub">${D.meta.ggmlTypeCount} 个 · enum ggml_type 解析</span></h3>
    <div class="toolbar">
      <input type="search" id="tQ" placeholder="搜索类型，例如 Q4 / IQ / F16">
      <span class="cnt" id="tCnt"></span>
    </div>
    <div id="tBody"></div>

    <h3 class="sec">关键常量 <span class="sub">宏定义原值</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>常量</th><th>值</th><th>位置</th></tr></thead>
      <tbody>${D.constants.map((c) => `<tr><td><code>${esc(c.name)}</code></td><td style="font-family:var(--mono);color:var(--ok)">${esc(String(c.value))}</td><td>${refBadge(c.loc)}</td></tr>`).join("")}</tbody>
    </table></div>`;
    $("#xdQ").oninput = () => drawXDefaults();
    $("#fQ").oninput = () => drawArgs();
    $("#rQ").oninput = (e) => drawRoutes(e.target.value.trim().toLowerCase());
    $("#tQ").oninput = () => drawTypes();
    drawXDefaults(); drawArgs(); drawRoutes(""); drawTypes();
  }

  function drawXDefaults() {
    const q = $("#xdQ").value.trim().toLowerCase();
    const list = D.contextDefaults.filter((p) => !q || (p.name + p.value + p.comment).toLowerCase().includes(q));
    $("#xdCnt").textContent = `${list.length} / ${D.contextDefaults.length}`;
    $("#xdBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>字段</th><th>默认值</th><th>注释</th><th>位置</th></tr></thead>
      <tbody>${list.map((p) => `<tr><td><code>${esc(p.name)}</code></td><td style="font-family:var(--mono);color:var(--ok)">${esc(p.value)}</td><td style="font-size:12px;color:var(--ink-2)">${esc(p.comment)}</td><td>${refBadge(p.loc)}</td></tr>`).join("") || `<tr><td colspan="4"><div class="empty">没有匹配</div></td></tr>`}</tbody>
    </table></div>`;
  }

  function drawArgs() {
    const q = $("#fQ").value.trim().toLowerCase();
    const list = D.cliArgs.filter((f) =>
      !q || (f.flags.join(" ") + (f.help || "") + (f.env || "")).toLowerCase().includes(q));
    $("#fCnt").textContent = `${list.length} / ${D.cliArgs.length}`;
    const rows = list.slice(0, 250).map((f) => `<tr>
      <td style="font-family:var(--mono);font-size:11.4px">${esc(f.flags.join(", "))}</td>
      <td style="font-size:12px;color:var(--ink-2)">${esc(f.help || "—")}</td>
      <td style="font-family:var(--mono);font-size:11px;color:var(--ink-3)">${esc(f.env || "—")}</td>
      <td>${refBadge(f.loc)}</td></tr>`).join("");
    $("#fBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>flag</th><th>help 原文（含 default）</th><th>环境变量</th><th>位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="4"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>
      ${list.length > 250 ? `<p style="font-size:12px;color:var(--ink-3)">仅显示前 250 条，共 ${list.length} 条。用搜索缩小范围。</p>` : ""}
      <p style="font-size:12px;color:var(--ink-3)">help 里的 default 是「common 层声明默认」，可能被 --fit 推导覆盖；负向 flag（--no-xxx）与正向同组。</p>`;
  }

  function drawRoutes(q) {
    const list = D.routes.filter((r) => !q || (r.path + r.fn).toLowerCase().includes(q));
    $("#rCnt").textContent = `${list.length} / ${D.routes.length}`;
    const rows = list.map((r) => `<tr>
      <td><code>${esc(r.method)}</code></td>
      <td><code>${esc(r.path)}</code></td>
      <td style="font-family:var(--mono);font-size:11.6px">${esc(r.fn)}</td>
      <td>${refBadge(r.loc)}</td></tr>`).join("");
    $("#rBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>方法</th><th>路径</th><th>处理函数</th><th>位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="4"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>
      <p style="font-size:12px;color:var(--ink-3)">此表为 server_routes 注册的路由；/tools、/cors-proxy、/models（router 模式）等条件注册路由不在此表。</p>`;
  }

  function drawTypes() {
    const q = $("#tQ").value.trim().toLowerCase();
    const list = D.ggmlTypes.filter((t) => !q || (t.name + t.comment).toLowerCase().includes(q));
    $("#tCnt").textContent = `${list.length} / ${D.ggmlTypes.length}`;
    $("#tBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>类型</th><th>枚举值</th><th>注释</th><th>位置</th></tr></thead>
      <tbody>${list.map((t) => `<tr><td><code>${esc(t.name)}</code></td><td style="font-family:var(--mono)">${t.value}</td><td style="font-size:12px;color:var(--ink-2)">${esc(t.comment)}</td><td>${refBadge(t.loc)}</td></tr>`).join("") || `<tr><td colspan="4"><div class="empty">没有匹配</div></td></tr>`}</tbody>
    </table></div>`;
  }

  /* ---------------- 术语表 ---------------- */
  function renderGlossary() {
    $("#p13").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">GLOSSARY</div>
      <h2>术语表：先把词对上，再谈机制</h2>
      <p>统一「英文 → 中文 → 一句话解释」，正文用的都是这套。特别注意：prefill 在 llama.cpp 里就是 n_tokens>1 的 decode、KV 按「格子」管理、量化直算不是解压、accept 与 sample 是两步。</p>
    </div>
    <div class="toolbar"><input type="search" id="glQ" placeholder="搜索术语，例如 KV / 量化 / 采样 / mmap"></div>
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
        <li><code>tools/scan.py</code>：正则/括号配平解析源码产出 <code>data/facts.json</code> —— ${D.meta.cliArgCount} 个 CLI 参数（含 help/env）、${D.meta.symbolCount} 个符号行号、${D.structs.length} 个结构体字段表、${D.quantBlocks.length} 个量化块布局、${D.meta.routeCount} 条路由、${D.meta.ggmlTypeCount} 个数据类型、三组默认值初始化列表。</li>
        <li><code>tools/refs.py</code>：引用校验层。R() 要求符号在扫描结果里；L() 读真实文件确认该行包含预期文本；CD()/MD()/XD()/ARG() 要求默认值/参数存在。</li>
        <li><code>tools/build_data.py</code>：人工讲解 + 脚本事实装配成 <code>assets/data.js</code>；任一引用对不上，构建直接失败。</li>
      </ul>
      <p><b>页面里的行号是构建时从源码读出来的。</b>你 clone 的版本不同行号会漂移，但符号名和文件路径仍然有效。基线：master（commit ${esc(D.meta.commit)}，${esc(D.meta.date)}）。</p>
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
