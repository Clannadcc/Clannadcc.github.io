/* ============================================================
   SGLang 源码课 · 渲染与交互
   数据全部来自 assets/data.js（由 tools/build_data.py 生成，
   行号经 refs.py 构建期校验）
   ============================================================ */
(function () {
  const D = window.SGLANG;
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
    { id: "m1", idx: "01", nav: "进程模型：三进程流水线", group: "分层" },
    { id: "m2", idx: "02", nav: "主流程：一条请求的 20 步", group: null },
    { id: "m3", idx: "03", nav: "RadixAttention 与显存池", group: null },
    { id: "m4", idx: "04", nav: "HTTP 与 OpenAI 协议栈", group: "深入" },
    { id: "m5", idx: "05", nav: "ModelRunner 与 attention", group: null },
    { id: "m6", idx: "06", nav: "高性能：overlap·graph·投机", group: null },
    { id: "m7", idx: "07", nav: "调度与资源控制", group: null },
    { id: "m8", idx: "08", nav: "server_args 与运维", group: null },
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
    const saved = qp || localStorage.getItem("sglang-theme");
    const dark = qp ? qp === "dark" : saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    updateThemeBtn();
    $("#themeBtn").onclick = () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("sglang-theme", next);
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
        SGLang v1.0.0 · 源码 + 原理 + 运维 + 优化 · 全景贯通
      </div>
      <h2>一条 /generate 请求怎么变成 token？<br>从 HTTP 进来到 GPU 再流出去的 20 步之旅</h2>
      <p>这份报告面向「会 C 和 Linux 命令行，但没接触过 LLM 推理引擎」的读者。不要求你改代码，只要求读完能在大脑里放一张图：一条请求怎么在三个进程间接力（HTTP→Tokenizer→Scheduler→Detokenizer）、RadixAttention 怎么让相同前缀免算、显存怎么被两级池管理、GPU 上的 forward 怎么被 CUDA graph 和 overlap 调度加速、卡在哪一环该看哪个参数。基线是 v1.0.0——参数体系、缓存实现、投机 worker 都刚经历大重构，旧博客里一半的函数名已经对不上了，本课全部按新源码核对。</p>
      <div class="meta-row">
        <span class="pill">SGLang <b>${esc(m.version)}</b> · ${esc(m.commit)}</span>
        <span class="pill">srt <b>${fmt(m.pyFiles)}</b> 个 .py · <b>${fmt(m.pyLoc)}</b> 行</span>
        <span class="pill">参数字段 <b>${m.allArgCount}</b> · CLI <b>${m.cliArgCount}</b></span>
        <span class="pill">attention 后端 <b>${m.attnCount}</b> · HTTP 路由 <b>${m.routeCount}</b></span>
      </div>
    </div>

    <h3 class="sec">全景图 <span class="sub">点击任意方块，跳到讲它的那一节</span></h3>
    <div class="arch-wrap">${archSVG()}</div>
    <p class="arch-tip">蓝色箭头 = 一条请求的数据路径（02 节动画走的路线）；虚线 = 加载/控制路径。上层是主进程（HTTP+Tokenizer），中层是 Scheduler 子进程（调度+GPU），下层是显存与执行机制，右侧是 Detokenizer 回程。</p>
    <p class="scroll-hint">← 图可左右滑动 →</p>

    <div class="cards">
      <div class="card"><div class="n">3</div><div class="l">进程流水线</div><div class="d">主进程 / Scheduler / Detokenizer，ZMQ ipc:// 串接。</div></div>
      <div class="card"><div class="n">${m.stepCount}</div><div class="l">主流程步数</div><div class="d">从 POST /generate 到 SSE 帧，可单步回放。</div></div>
      <div class="card"><div class="n">${m.symbolCount}</div><div class="l">已校验引用</div><div class="d">每个引用指向真实文件行，构建时逐条校验。</div></div>
      <div class="card"><div class="n">${m.paramCount}</div><div class="l">策展参数</div><div class="d">按影响大/常调/易误解筛出，另有 ${m.allArgCount} 个字段全量表。</div></div>
    </div>

    <h3 class="sec">三个进程各管什么 <span class="sub">一句话分工</span></h3>
    <div class="prose">
      <ul>
        <li><b>主进程（HTTP + Engine + TokenizerManager）</b>：FastAPI 收请求，tokenize 文本，给每条请求建一个 ReqState（里面有个 asyncio.Event）。发完 ZMQ 就去接待下一条请求，绝不等 GPU。结果回来时批量 event.set() 唤醒等待的协程，SSE 推给客户端。</li>
        <li><b>Scheduler 子进程（内嵌 ModelRunner，管 GPU）</b>：死循环「收请求→匹配前缀→组 batch→forward→采样→回传」。RadixAttention 缓存、两级显存池、准入预算、retract 回收都在这。TP>1 时每个 rank 一个进程，rank0 收请求后 broadcast 保证决策一致。</li>
        <li><b>DetokenizerManager 子进程</b>：把 token id 增量解码回文本（处理多字节字符边界），独立进程避免 CPU 开销拖累调度循环。</li>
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
      <p>每条结论后面跟着一个蓝色小徽标，形如 <code>scheduler.py:5354</code>。点一下复制完整路径。行号不是手抄的：<code>tools/scan.py</code> 用 ast 解析源码生成 <code>facts.json</code>（563 个参数字段、130 个符号、51 个类、80 条路由、24 个 attention 后端），<code>tools/build_data.py</code> 装配时逐个校验，行号对不上直接构建失败。</p>
      <p><b>关于「v1.0 重构」</b>：这一版改动很大——参数字段拆到 <code>arg_groups/fields/</code>（很多默认值是 None，启动时按硬件推导）、缓存接口 <code>cache_finished_req</code> 已删（改 <code>checkpoint</code>）、默认缓存换成 UnifiedRadixCache（Rust 树核心）、EAGLE v1 已删、8 个旧 flag 移除会直接报错、bench 工具搬家。正文把这些「旧认知陷阱」逐个标出。</p>
    </div>

    <h3 class="sec">建议的读法</h3>
    <div class="prose">
      <ul>
        <li><b>第一遍（40 分钟）</b>：看完这页的图，走一遍 02 节 20 步动画。不要停、不要点引用，先建立「谁在哪个进程、先后顺序」的时间感：加载期铺路，运行期跑车。</li>
        <li><b>第二遍（按需）</b>：想懂为什么相同 prompt 第二次快 → 03；请求排队/被退回 → 07；TTFT/ITL 调优 → 06+07；OOM → 03+08；部署连不上 → 04+08。</li>
        <li><b>第三遍（动手时）</b>：打开 11 节参数手册，按「易误解」筛一遍。这套栈的坑一半在参数语义：schedule_policy 默认 fcfs 不是 lpm、mem_fraction_static 是推导值、host 默认只监听本机、--disable-cuda-graph 已移除。</li>
      </ul>
    </div>
    <div class="pager" id="pager"></div>
    <div class="footer">数据来源：本地仓库 <code>~/git/sglang-tar</code>（v1.0.0，commit ${esc(m.commit)}，tarball 提取）。生成脚本见 <code>course/sglang/tools/</code>：scan.py（ast 扫描）→ refs.py（引用校验）→ build_data.py（装配）。</div>
    `;
  }

  /* ---------------- 架构图（三进程全景） ---------------- */
  function archSVG() {
    const n = (x, y, w, h, label, sub, mod) => `
      <g class="node" data-m="${mod}" data-name="${esc(label)}">
        <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="9"/>
        <text x="${x + w / 2}" y="${y + (sub ? h / 2 - 2 : h / 2 + 5)}" text-anchor="middle">${label}</text>
        ${sub ? `<text class="sub" x="${x + w / 2}" y="${y + h / 2 + 14}" text-anchor="middle">${sub}</text>` : ""}
      </g>`;
    return `
    <svg class="arch" viewBox="0 0 920 660" role="img" aria-label="SGLang 三进程架构图">
      <defs>
        <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--line-2)"/>
        </marker>
        <marker id="ahg" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--accent)"/>
        </marker>
      </defs>

      <rect class="zone" x="20" y="26" width="880" height="150" rx="14"/>
      <text class="zone-label" x="36" y="46">主进程 · FastAPI + Engine + TokenizerManager（async 协程世界）</text>
      <rect class="zone" x="20" y="204" width="880" height="180" rx="14"/>
      <text class="zone-label" x="36" y="224">Scheduler 子进程（每 TP rank 一个）· 调度循环 + GPU</text>
      <rect class="zone" x="20" y="412" width="880" height="130" rx="14"/>
      <text class="zone-label" x="36" y="432">显存与执行机制 · 加载期建好，运行期每步都用</text>
      <rect class="zone" x="20" y="570" width="880" height="70" rx="14"/>
      <text class="zone-label" x="36" y="590">Detokenizer 子进程 · 回程</text>

      ${n(40, 60, 150, 60, "客户端", "POST /generate", "m4")}
      ${n(220, 60, 160, 60, "FastAPI 路由", "/generate · /v1/chat", "m4")}
      ${n(410, 60, 180, 60, "TokenizerManager", "tokenize + ReqState", "m2")}
      ${n(620, 60, 130, 60, "ReqState.event", "asyncio.Event", "m2")}
      ${n(780, 60, 104, 60, "SSE 输出", "data: 帧", "m4")}
      ${n(40, 132, 844, 30, "launch_server（http_server.py:3231）· Engine._launch_subprocesses · PortArgs（ZMQ ipc://）", "", "m1")}

      ${n(40, 240, 150, 60, "recv_requests", "rank0 收+broadcast", "m1")}
      ${n(220, 240, 150, 60, "waiting_queue", "Req 排队（免费）", "m7")}
      ${n(400, 240, 180, 60, "SchedulePolicy", "match_prefix+准入", "m7")}
      ${n(610, 240, 140, 60, "ScheduleBatch", "prepare_for_*", "m2")}
      ${n(780, 240, 104, 60, "Sampler", "logits→token", "m5")}
      ${n(40, 316, 190, 54, "event_loop_overlap", "CPU/GPU 重叠", "m6")}
      ${n(260, 316, 170, 54, "ModelRunner", "_forward_raw 三级分派", "m5")}
      ${n(460, 316, 160, 54, "attention backend", "fa3/flashinfer…24 个", "m5")}
      ${n(650, 316, 234, 54, "stream_output", "BatchTokenIDOutput → ZMQ", "m2")}

      ${n(40, 448, 180, 62, "RadixAttention 树", "UnifiedRadixCache·Rust", "m3")}
      ${n(250, 448, 170, 62, "req_to_token 池", "请求→槽位索引", "m3")}
      ${n(450, 448, 160, 62, "token_to_kv 池", "MHA/MLA KV 数值", "m3")}
      ${n(640, 448, 120, 62, "CUDA graph", "decode 按 bs 档", "m6")}
      ${n(790, 448, 94, 62, "EAGLE", "草稿+验证", "m6")}

      ${n(40, 596, 200, 34, "handle_batch_token_id_out · 增量 detokenize → BatchStrOutput → ZMQ 回主进程", "", "m2")}
      ${n(280, 596, 200, 34, "watchdog（300s 卡死自杀）· /metrics（prometheus Mount）", "", "m8")}
      ${n(520, 596, 364, 34, "server_args：563 字段 + 28 hook 推导 · REMOVED_FLAGS 8 项", "", "m8")}

      <path class="arrow hot" d="M190 90 H214" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M380 90 H404" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M500 120 C 500 180, 115 200, 115 234" marker-end="url(#ahg)"/>
      <text class="alabel" x="130" y="192">ZMQ PUSH（token ids）</text>
      <path class="arrow hot" d="M190 270 H214" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M370 270 H394" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M580 270 H604" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M680 300 V 310" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M750 270 H774" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M832 300 C 832 316, 780 316, 767 316" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M767 370 C 767 420, 200 560, 160 590" marker-end="url(#ahg)"/>
      <text class="alabel" x="420" y="556">ZMQ PUSH（token ids）</text>
      <path class="arrow hot" d="M240 613 C 400 640, 660 200, 685 126" marker-end="url(#ahg)"/>
      <text class="alabel" x="660" y="180">ZMQ → event.set()</text>
      <path class="arrow hot" d="M750 90 H774" marker-end="url(#ahg)"/>
      <path class="arrow" d="M490 316 C 490 400, 130 420, 130 442" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="140" y="410">match_prefix / checkpoint</text>
      <path class="arrow" d="M540 370 V 442" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="546" y="410">读写 KV</text>
      <path class="arrow" d="M345 370 C 400 420, 660 420, 695 442" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="620" y="410">replay</text>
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
      ${m.id === "m6" ? seqSVGOverlap() : ""}
      ${m.id === "m3" ? seqSVGRadix() : ""}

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
    <h3 class="sec">时序图 <span class="sub">三进程接力（运行期简化）</span></h3>
    <div class="seq"><svg viewBox="0 0 860 340">
      ${["客户端", "FastAPI", "TokenizerMgr", "Scheduler", "GPU", "Detokenizer"].map((a, i) => {
        const x = 60 + i * 150;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="320" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M60 50 H210" marker-end="url(#ahg)"/><text x="70" y="44">11 POST /generate</text>
      <path class="hot" d="M210 80 H360" marker-end="url(#ahg)"/><text x="220" y="74">12 tokenize + ReqState</text>
      <path class="hot" d="M360 110 H510" marker-end="url(#ahg)"/><text x="370" y="104">13 ZMQ PUSH</text>
      <path class="hot" d="M510 140 H510" marker-end="url(#ahg)"/><text x="516" y="134">14-16 recv → 排队 → 匹配前缀 → 准入</text>
      <path class="hot" d="M510 170 H660" marker-end="url(#ahg)"/><text x="516" y="164">17-18 ForwardBatch → forward</text>
      <path class="hot" d="M660 200 H510" marker-end="url(#ahg)"/><text x="516" y="194">19 logits → sample → checkpoint</text>
      <path class="hot" d="M510 230 H810" marker-end="url(#ahg)"/><text x="560" y="224">19 stream_output（ZMQ）</text>
      <path class="hot" d="M810 260 H360" marker-end="url(#ahg)"/><text x="480" y="254">20 BatchStrOutput（ZMQ）</text>
      <path class="hot" d="M360 290 H210" marker-end="url(#ahg)"/><text x="220" y="284">event.set() 唤醒协程</text>
      <path class="hot" d="M210 315 H60" marker-end="url(#ahg)"/><text x="70" y="309">SSE data: 帧（decode 每步重复 16-20）</text>
    </svg></div>`;
  }

  function seqSVGOverlap() {
    return `
    <h3 class="sec">overlap：CPU 与 GPU 的错位接力 <span class="sub">先发射本批，再处理上一批</span></h3>
    <div class="seq"><svg viewBox="0 0 860 250">
      ${["CPU 调度", "GPU forward", "FutureMap", "结果处理"].map((a, i) => {
        const x = 100 + i * 220;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="230" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M100 55 H320" marker-end="url(#ahg)"/><text x="106" y="49">run_batch(N) 发射（不等完成）</text>
      <path class="hot" d="M320 85 H540" marker-end="url(#ahg)"/><text x="326" y="79">forward 末尾 publish：新 token 写入 GPU buffer</text>
      <path class="hot" d="M100 115 H760" marker-end="url(#ahg)"/><text x="330" y="109">pop_and_process：处理 batch N-1 的结果（GPU 同时在算 N）</text>
      <path class="hot" d="M100 145 H320" marker-end="url(#ahg)"/><text x="106" y="139">组 batch N+1（input 依赖 N 的 output）</text>
      <path class="hot" d="M540 175 H320" marker-end="url(#ahg)"/><text x="330" y="169">resolve：forward 开头 device 端直接读，免 D2H 等待</text>
      <path d="M100 205 H760" marker-end="url(#ah)"/><text x="330" y="199">CPU 侧 seq_lens 走 pinned 副本 + 私有 D2H stream（异步）</text>
    </svg></div>`;
  }

  function seqSVGRadix() {
    return `
    <h3 class="sec">前缀复用：一条请求在树里的旅程 <span class="sub">命中免算，算完插树</span></h3>
    <div class="seq"><svg viewBox="0 0 860 250">
      ${["新请求", "radix tree", "KV 池", "forward", "树（更新）"].map((a, i) => {
        const x = 80 + i * 175;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="230" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M80 55 H255" marker-end="url(#ahg)"/><text x="86" y="49">match_prefix(token_ids)</text>
      <path class="hot" d="M255 85 H430" marker-end="url(#ahg)"/><text x="260" y="79">命中前缀的 KV 槽位直接复用（pin 住）</text>
      <path class="hot" d="M80 115 H605" marker-end="url(#ahg)"/><text x="300" y="109">只把未命中 suffix 送 forward</text>
      <path class="hot" d="M605 145 H430" marker-end="url(#ahg)"/><text x="436" y="139">新算的 KV 写入池</text>
      <path class="hot" d="M430 175 H780" marker-end="url(#ahg)"/><text x="500" y="169">checkpoint：新前缀插树（必要时分裂节点）</text>
      <path d="M780 205 H255" marker-end="url(#ah)"/><text x="380" y="199">显存压力 → evict 按 LRU 从叶子级联淘汰（被锁的不动）</text>
    </svg></div>`;
  }

  /* ---------------- 20 步动画 ---------------- */
  function flowAnimHTML() {
    return `
    <h3 class="sec">分步动画 <span class="sub">${D.meta.stepCount} steps · 可单步 / 自动 / 切快慢路径</span></h3>
    <div class="anim" id="anim">
      <div class="anim-head">
        <div class="t">第 <b id="aCur">1</b> / ${D.meta.stepCount} 步 · <span id="aPhase">加载</span></div>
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
      <p style="font-size:12px;color:var(--ink-3);margin:8px 0 0">「快速路径」= 只看有状态变更的关键步，跳过纯编排步骤（灰色圆点）。前 10 步（加载期）只在启动走一次；后 10 步（运行期）每条请求都走，decode 阶段每生成 1 token 重复 16-20 步。</p>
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

  /* ---------------- 结构体浏览器 ---------------- */
  const st = { sel: 0, q: "" };
  function renderStructs() {
    const host = $("#p10");
    host.innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">DATA STRUCTURES</div>
      <h2>${D.structs.length} 个类，装下请求的全部状态</h2>
      <p>调度侧（Req/ReqKvInfo/ScheduleBatch/PrefillAdder）、缓存侧（TreeNode/RadixCache/UnifiedRadixCache/两级池）、GPU 侧（ForwardBatch/ModelRunner/attention backend）、消息类（TokenizedGenerateReqInput/BatchTokenIDOutput/BatchStrOutput）。只列与「数据怎么走」「状态存在哪」直接相关的字段（大类做了策展筛选）。字段名与行号由脚本 ast 解析，不是手抄。</p>
    </div>
    <div class="split">
      <div class="tlist" id="sList"></div>
      <div>
        <div class="toolbar"><input type="search" id="sQ" placeholder="在字段名与类型里搜索，例如 req_pool / seq_lens / cache"></div>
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
        <div class="top"><span class="nm">class ${esc(s.type)}</span><span class="cp">${refBadge(s.loc)}</span></div>
        <div class="x">${s.note}</div>
      </div>
      <div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>字段</th><th>类型</th><th>默认值</th><th>行号</th></tr></thead>
        <tbody>${rows.map((f) =>
          `<tr><td><code>${esc(f.name)}</code></td><td style="font-family:var(--mono);font-size:11.8px">${esc(f.type)}</td><td style="font-size:12.2px;color:var(--ink-2)">${esc(f.comment || "")}</td><td>${refBadge(s.loc.split(":")[0] + ":" + f.line)}</td></tr>`
        ).join("") || `<tr><td colspan="4"><div class="empty">没有匹配的字段</div></td></tr>`}</tbody>
      </table></div>
      <p style="font-size:12.4px;color:var(--ink-3)">共 ${s.fields.length} 个字段（策展筛选后），按源码顺序。点行号复制路径。</p>`;
  }

  /* ---------------- 参数手册 ---------------- */
  const ps = { q: "", c: "all", trap: false, sort: "impact" };
  function renderParams() {
    const comps = ["all", ...new Set(D.params.map((p) => p.c))];
    $("#p11").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">PARAMETERS</div>
      <h2>${D.params.length} 个值得看的参数，和 ${D.meta.allArgCount} 个能查的</h2>
      <p>上方是策展表：按「影响大 / 常调 / 易误解」筛出来。特别注意标「推导」的参数——声明默认值是 None，真实值由启动 hook 按你的硬件/模型算出来，不同机器不一样，查实际值用 /get_server_info。全量 ${D.meta.allArgCount} 个字段（含 help 原文与 choices）在 12 节，全部由脚本 ast 解析。</p>
    </div>

    <h3 class="sec">筛选标准 <span class="sub">为什么是这些，不是全部</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>标准</th><th>含义</th></tr></thead>
      <tbody>${D.criteria.map((c) => `<tr><td>${c.k}</td><td>${c.x}</td></tr>`).join("")}</tbody>
    </table></div>
    <div class="prose"><p>被排除的典型：特定新硬件才生效且默认已最优的、纯调试日志格式类、以及废弃兼容字段。共同点：普通部署改了不出事，但也解决不了问题。</p></div>

    <div class="toolbar">
      <input type="search" id="pQ" placeholder="搜索参数名或说明，例如 mem_fraction / radix / speculative">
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
        ${p.choices ? `<div style="font-size:11.5px;color:var(--ink-3);font-family:var(--mono);margin:0 0 6px">choices: ${esc(Array.isArray(p.choices) ? p.choices.join(" / ") : p.choices)}</div>` : ""}
        <div class="scores">
          <span class="sc ${p.I === 3 ? "hi" : ""}">影响 ${p.I}/3</span>
          <span class="sc">常调 ${p.F}/3</span>
          ${p.T ? `<span class="sc trap">易误解</span>` : ""}
          ${p.derived ? `<span class="sc trapd">推导型默认值</span>` : ""}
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
      <h2>事实表 + ${D.meta.allArgCount} 个参数字段 + ${D.meta.routeCount} 条路由 + ${D.meta.attnCount} 个 attention 后端</h2>
      <p>全部由脚本从 v1.0.0 源码 ast 解析：arg_groups/fields/*.py 的字段声明（含 help 原文）、http_server.py 的路由装饰器、attention_registry.py 的注册表、forward_mode.py 的枚举。行号构建期校验。</p>
    </div>

    <h3 class="sec">事实表 <span class="sub">关键机制与数值，都有源码出处</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>事实</th><th>数值/说明</th><th>来源</th><th>可信度</th></tr></thead>
      <tbody>${D.facts.map((h) => `<tr>
        <td><b>${esc(h.k)}</b></td><td>${esc(h.v)}</td>
        <td>${refBadges(h.loc)}</td>
        <td><span class="badge ${h.c === "源码明确" ? "b-src" : h.c === "注释原话" ? "b-cmt" : "b-inf"}">${esc(h.c)}</span></td></tr>`).join("")}</tbody>
    </table></div>

    <h3 class="sec">已移除的旧 flag <span class="sub">${D.removedFlags.length} 个 · 启动即报错，不是静默忽略</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>旧 flag</th><th>替代/说明</th><th>位置</th></tr></thead>
      <tbody>${D.removedFlags.map((r) => `<tr><td><code>${esc(r.flag)}</code></td><td>${esc(r.note)}</td><td>${refBadge(r.loc)}</td></tr>`).join("")}</tbody>
    </table></div>

    <h3 class="sec">ServerArgs 全量字段 <span class="sub">${D.meta.allArgCount} 个 · 脚本 ast 解析 arg_groups/fields/</span></h3>
    <div class="toolbar">
      <input type="search" id="fQ" placeholder="搜索参数，例如 radix / speculative / disagg / mem">
      <select id="fNs"><option value="all">全部 namespace</option>${[...new Set(D.allArgs.map((a) => a.ns))].map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}</select>
      <span class="cnt" id="fCnt"></span>
    </div>
    <div id="fBody"></div>

    <h3 class="sec">HTTP 路由全量 <span class="sub">${D.meta.routeCount} 条 · 脚本抓取装饰器</span></h3>
    <div class="toolbar">
      <input type="search" id="rQ" placeholder="搜索路由，例如 health / profile / cache">
      <span class="cnt" id="rCnt"></span>
    </div>
    <div id="rBody"></div>

    <h3 class="sec">attention 后端注册表 <span class="sub">${D.meta.attnCount} 个 · @register_attention_backend</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>后端名</th><th>注册位置</th></tr></thead>
      <tbody>${D.attnBackends.map((b) => `<tr><td><code>${esc(b.name)}</code></td><td>${refBadge(b.loc)}</td></tr>`).join("")}</tbody>
    </table></div>

    <h3 class="sec">ForwardMode 枚举 <span class="sub">${D.meta.fmodeCount} 个 · forward_mode.py（v1.0 已搬家）</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>模式</th><th>源码注释</th><th>位置</th></tr></thead>
      <tbody>${D.forwardModes.map((m) => `<tr><td><code>${esc(m.name)}</code></td><td style="font-size:12.2px">${esc(m.comment || "—")}</td><td>${refBadge(m.loc)}</td></tr>`).join("")}</tbody>
    </table></div>`;
    $("#fQ").oninput = () => drawArgs();
    $("#fNs").onchange = () => drawArgs();
    $("#rQ").oninput = (e) => drawRoutes(e.target.value.trim().toLowerCase());
    drawArgs(); drawRoutes("");
  }

  function drawArgs() {
    const q = $("#fQ").value.trim().toLowerCase();
    const ns = $("#fNs").value;
    const list = D.allArgs.filter((f) =>
      (ns === "all" || f.ns === ns) &&
      (!q || (f.n + (f.help || "") + (f.flag || "")).toLowerCase().includes(q)));
    $("#fCnt").textContent = `${list.length} / ${D.allArgs.length}`;
    const rows = list.slice(0, 250).map((f) => `<tr>
      <td><code>${esc(f.n)}</code>${f.no_cli ? `<span class="ns-tag">内部</span>` : ""}</td>
      <td style="font-family:var(--mono);font-size:11.2px;color:var(--ink-3)">${esc(f.flag || "—")}</td>
      <td style="font-size:12px;color:var(--ink-2)">${esc(f.help || "—")}${f.choices ? `<br><span style="font-family:var(--mono);font-size:10.8px;color:var(--ink-3)">choices: ${esc(Array.isArray(f.choices) ? f.choices.join("/") : f.choices)}</span>` : ""}</td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ok)">${esc(f.default || "—")}</td>
      <td>${refBadge(f.loc)}</td></tr>`).join("");
    $("#fBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>字段</th><th>CLI flag</th><th>help 原文 / choices</th><th>声明默认值</th><th>位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="5"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>
      ${list.length > 250 ? `<p style="font-size:12px;color:var(--ink-3)">仅显示前 250 条，共 ${list.length} 条。用搜索或 namespace 缩小范围。</p>` : ""}
      <p style="font-size:12px;color:var(--ink-3)">注意「声明默认值」列：None 不代表没有默认——很多由启动 hook 按硬件推导，见 11 节策展表的「推导型默认值」标记。</p>`;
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
      <p style="font-size:12px;color:var(--ink-3)">/metrics 不在此表——它是 Mount 的 prometheus ASGI 子应用（server_utils.py:67），不是 @app 路由。</p>`;
  }

  /* ---------------- 术语表 ---------------- */
  function renderGlossary() {
    $("#p13").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">GLOSSARY</div>
      <h2>术语表：先把词对上，再谈机制</h2>
      <p>统一「英文 → 中文 → 一句话解释」，正文用的都是这套。特别注意 prefill 在源码里叫 EXTEND、retract 不是请求失败、KV 池是两级索引、默认缓存已是 UnifiedRadixCache。</p>
    </div>
    <div class="toolbar"><input type="search" id="glQ" placeholder="搜索术语，例如 TTFT / radix / 投机 / overlap"></div>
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
        <li><code>tools/scan.py</code>：ast 解析源码产出 <code>data/facts.json</code> —— ${D.meta.allArgCount} 个参数字段（含 help/choices/默认值）、130 个符号行号、51 个类的字段表、${D.meta.routeCount} 条路由、${D.meta.attnCount} 个 attention 后端、${D.meta.fmodeCount} 个 ForwardMode、${D.removedFlags.length} 个移除 flag。</li>
        <li><code>tools/refs.py</code>：引用校验层。R()/C() 要求符号/类在扫描结果里；L() 读真实文件确认该行包含预期文本；P() 要求参数字段存在。</li>
        <li><code>tools/build_data.py</code>：人工讲解 + 脚本事实装配成 <code>assets/data.js</code>；任一引用对不上，构建直接失败。本课共 ${D.meta.symbolCount} 条已校验引用。</li>
      </ul>
      <p><b>页面里的行号是构建时从源码读出来的。</b>你 clone 的版本不同行号会漂移，但符号名和文件路径仍然有效。基线：v1.0.0（commit ${esc(D.meta.commit)}）。</p>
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