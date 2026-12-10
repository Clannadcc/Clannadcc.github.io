/* ============================================================
   vLLM 全景源码课 · 渲染与交互
   数据全部来自 assets/data.js（由 tools/build_data.py 生成，
   行号经 refs.py 构建期校验）
   ============================================================ */
(function () {
  const D = window.VLLM;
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
    { id: "m3", idx: "03", nav: "KV Cache 分页", group: null },
    { id: "m4", idx: "04", nav: "协议栈：两层方言", group: "深入" },
    { id: "m5", idx: "05", nav: "GPU 执行引擎", group: null },
    { id: "m6", idx: "06", nav: "高性能路径", group: null },
    { id: "m7", idx: "07", nav: "调度与资源控制", group: null },
    { id: "m8", idx: "08", nav: "CLI 与运维", group: null },
    { id: "m9", idx: "09", nav: "构建与调试", group: null },
    { id: "p10", idx: "10", nav: "数据结构浏览器", group: "工具" },
    { id: "p11", idx: "11", nav: "参数手册", group: null },
    { id: "p12", idx: "12", nav: "指标与端点总表", group: null },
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
    const saved = qp || localStorage.getItem("vllm-theme");
    const dark = qp ? qp === "dark" : saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    updateThemeBtn();
    $("#themeBtn").onclick = () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("vllm-theme", next);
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
        vLLM · LLM 推理引擎 · 源码导读 · main ${esc(m.commit)}
      </div>
      <h2>一个 Prompt 怎么变成流式 token？<br>两个进程 + 一套「显存虚拟内存」的完整答案</h2>
      <p>这份报告面向「会 C 和 Linux 命令行、懂一点操作系统，但没接触过 LLM 推理引擎」的读者。不要求你改代码，只要求读完能在大脑里放一张图：一条 <code>curl /v1/chat/completions</code>，从发出到第一个 token 出现在屏幕上，中间经过了谁的手、KV 显存怎么管、卡在哪一环该看哪里。</p>
      <div class="meta-row">
        <span class="pill">commit <b>${esc(m.commit)}</b>（${esc(m.date)}）</span>
        <span class="pill">Python <b>${fmt(m.pyFiles)}</b> 文件 / <b>${fmt(m.pyLines)}</b> 行</span>
        <span class="pill">CUDA/C++ <b>${fmt(m.cuFiles)}</b> 文件 / <b>${fmt(m.cuLines)}</b> 行</span>
        <span class="pill">V1 引擎（V0 已移除）</span>
      </div>
    </div>

    <h3 class="sec">全景图 <span class="sub">点击任意方块，跳到讲它的那一节</span></h3>
    <div class="arch-wrap">${archSVG()}</div>
    <p class="arch-tip">蓝色箭头 = 一个请求的去程（02 节动画走的路线）；灰色虚线 = 输出回程与观测路径。TP=1 时 GPU worker 内嵌在引擎进程里。</p>
    <p class="scroll-hint">← 图可左右滑动 →</p>

    <div class="cards">
      <div class="card"><div class="n">${m.stepCount}</div><div class="l">主流程步数</div><div class="d">从 curl 到流式 token，可单步回放、切快慢路径。</div></div>
      <div class="card"><div class="n">${m.symbolCount}</div><div class="l">已校验符号</div><div class="d">每个引用指向真实文件行，构建时逐条校验。</div></div>
      <div class="card"><div class="n">${m.paramCount}</div><div class="l">策展参数</div><div class="d">按影响大/常调/易误解筛出，另有 ${m.configCount} 个 config 字段全量表。</div></div>
      <div class="card"><div class="n">${m.metricCount}</div><div class="l">Prometheus 指标</div><div class="d">脚本从 loggers.py 抓取，含真实指标名与行号。</div></div>
    </div>

    <h3 class="sec">和你已学知识的连接点</h3>
    <div class="prose">
      <ul>
        <li><b>OS 页表 → KV Cache 分页</b>：block table 就是页表，slot_mapping 就是地址翻译，LRU 驱逐就是页面回收。03 节全程用这个类比。</li>
        <li><b>DPDK 大页/无锁环 → 共享内存 MessageQueue</b>：executor→worker 的广播通道是 POSIX shm 环形缓冲区，忙时自旋闲时唤醒——和 DPDK rte_ring 同构。01/05 节。</li>
        <li><b>内核 CFS → 连续批处理调度器</b>：token 预算=时间片，waiting/running=就绪队列，抢占=调度器回收。07 节。</li>
        <li><b>HAMi 显存记账 → gpu_memory_utilization</b>：HAMi 管「容器能用多少显存」，vLLM 管「这些显存里多少给 KV cache」。两门课正好衔接。</li>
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
      <p>每条结论后面跟着一个蓝色小徽标，形如 <code>scheduler.py:744</code>。点一下复制完整路径。行号不是手抄的：<code>tools/scan.py</code> 用 AST 解析源码生成 <code>facts.json</code>（446 个 config 字段、350 个环境变量、8 个结构体、43 个指标），<code>tools/build_data.py</code> 装配时逐个校验，行号对不上直接构建失败。</p>
      <p><b>关于「宏和条件编译」</b>：Python 侧没有 <code>#ifdef</code>，行为分支靠运行时配置与平台分派（platforms/cuda.py 等）；C++/CUDA 侧的真宏在 05 节讲 kernel 寻址时说明（如 ROCm kernel 的 BLOCK_SIZE 模板参数）。</p>
      <p><b>版本警告</b>：当前 main 比多数博客新——block_size 默认 64（非 16）、util 默认 0.92/1.0（非 0.9）、swap_space/VLLM_ATTENTION_BACKEND/VLLM_TORCH_PROFILER_DIR 已删除、api_server.py 已成弃用壳。本课程全部以本 commit 为准，14 节自检清单逐条标注。</p>
    </div>

    <h3 class="sec">建议的读法</h3>
    <div class="prose">
      <ul>
        <li><b>第一遍（30 分钟）</b>：看完这页的图，走一遍 02 节 15 步动画。不要停、不要点引用，先建立「谁先后」的时间感。</li>
        <li><b>第二遍（按需）</b>：想懂显存管理 → 03；请求卡住/OOM → 07+08；关心为什么快 → 06；想懂进程间怎么说话 → 01+04。</li>
        <li><b>第三遍（动手时）</b>：打开 11 节参数手册，按「易误解」筛一遍。vLLM 的坑一半在参数语义：util 不是 0.9、auto 不总是 bf16、swap_space 已删除、dev 端点有隐藏开关。</li>
      </ul>
    </div>
    <div class="pager" id="pager"></div>
    <div class="footer">数据来源：本地仓库 <code>${esc(m.repo)}</code>，HEAD <code>${esc(m.commit)}</code>（${esc(m.date)}）。生成脚本见 <code>course/vllm/tools/</code>。</div>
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
    <svg class="arch" viewBox="0 0 920 620" role="img" aria-label="vLLM 全景架构图">
      <defs>
        <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--line-2)"/>
        </marker>
        <marker id="ahg" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--accent)"/>
        </marker>
      </defs>

      <rect class="zone" x="180" y="26" width="330" height="270" rx="14"/>
      <text class="zone-label" x="196" y="46">API server 进程（asyncio）</text>
      <rect class="zone" x="540" y="26" width="360" height="270" rx="14"/>
      <text class="zone-label" x="556" y="46">EngineCore 进程（busy loop）</text>
      <rect class="zone" x="180" y="330" width="720" height="260" rx="14"/>
      <text class="zone-label" x="884" y="350" text-anchor="end">GPU 侧 · TP=1 内嵌 / TP&gt;1 独立 worker 进程</text>

      ${n(20, 60, 136, 58, "curl / SDK", "OpenAI 格式", "m4")}
      ${n(20, 170, 136, 58, "Prometheus", "/metrics 抓取", "m8")}

      ${n(196, 60, 140, 62, "FastAPI 路由", "/v1/chat/completions", "m4")}
      ${n(196, 140, 140, 62, "renderer 线程池", "template+tokenize", "m2")}
      ${n(196, 220, 140, 62, "AsyncLLM", "add_request/generate", "m1")}
      ${n(356, 60, 138, 62, "OutputProcessor", "增量 detokenize", "m2")}
      ${n(356, 140, 138, 62, "AsyncMPClient", "ZMQ ROUTER/PULL", "m4")}
      ${n(356, 220, 138, 62, "每请求队列", "SSE 流式", "m2")}

      ${n(556, 60, 150, 62, "IO 线程 ×2", "ZMQ+msgpack 收发", "m1")}
      ${n(556, 140, 150, 62, "Scheduler", "预算/抢占/FCFS", "m7")}
      ${n(556, 220, 150, 62, "KVCacheManager", "BlockPool+hash 链", "m3")}
      ${n(726, 60, 158, 62, "busy loop 主线程", "step() 四连", "m2")}
      ${n(726, 140, 158, 62, "Executor", "uni / mp / ray", "m5")}
      ${n(726, 220, 158, 62, "DPCoordinator", "DP>1 时才有", "m1")}

      ${n(196, 366, 170, 66, "GPUModelRunner", "持久 buffer+Triton 拼批", "m5")}
      ${n(196, 452, 170, 66, "block table", "slot_mapping kernel", "m3")}
      ${n(396, 366, 170, 66, "CUDA Graph", "FULL / PIECEWISE", "m6")}
      ${n(396, 452, 170, 66, "torch.compile", "切图+fusion pass", "m6")}
      ${n(596, 366, 170, 66, "Attention 后端", "FA varlen+block_table", "m5")}
      ${n(596, 452, 170, 66, "KV 显存", "num_blocks × 64 token", "m3")}
      ${n(796, 366, 96, 66, "Sampler", "top_k/top_p", "m5")}
      ${n(796, 452, 96, 66, "NCCL", "TP allreduce", "m5")}

      <path class="arrow hot" d="M156 89 H190" marker-end="url(#ahg)"/>
      <text class="alabel" x="158" y="82">HTTP</text>
      <path class="arrow hot" d="M266 122 V136" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M266 202 V216" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M336 251 C 350 251, 350 180, 352 172" marker-end="url(#ahg)"/>
      <text class="alabel" x="338" y="230">ADD</text>
      <path class="arrow hot" d="M494 171 H550" marker-end="url(#ahg)"/>
      <text class="alabel" x="496" y="164">ZMQ ipc://</text>
      <path class="arrow hot" d="M631 122 V136" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M706 171 H720" marker-end="url(#ahg)"/>
      <text class="alabel" x="700" y="132">step()</text>
      <path class="arrow hot" d="M631 202 V216" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M805 202 V 330 H 281 V 362" marker-end="url(#ahg)"/>
      <text class="alabel" x="500" y="324">SchedulerOutput（TP=1 同进程 / TP>1 shm MQ）</text>
      <path class="arrow hot" d="M281 432 V448" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M366 399 H390" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M566 399 H590" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M681 432 V448" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M766 399 H790" marker-end="url(#ahg)"/>
      <path class="arrow" d="M844 432 V448" marker-end="url(#ah)"/>
      <path class="arrow" d="M796 399 C 700 399, 660 300, 640 286" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="660" y="310">token ids 回程</text>
      <path class="arrow" d="M556 91 H 500" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="500" y="84">PUSH→PULL</text>
      <path class="arrow" d="M425 122 V136" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <path class="arrow" d="M425 202 V216" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <path class="arrow" d="M356 251 C 200 251, 120 180, 96 122" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="120" y="200">SSE data:</text>
      <path class="arrow" d="M156 199 C 170 199, 176 120, 190 100" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="158" y="150">/metrics</text>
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
      ${m.id === "m3" ? seqSVGKV() : ""}
      ${m.id === "m5" ? seqSVGWorker() : ""}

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
    <h3 class="sec">时序图 <span class="sub">两个进程的接力（简化）</span></h3>
    <div class="seq"><svg viewBox="0 0 860 330">
      ${["curl", "FastAPI", "AsyncLLM", "ZMQ", "EngineCore", "Scheduler", "GPU"].map((a, i) => {
        const x = 60 + i * 125;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="310" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M60 50 H185" marker-end="url(#ahg)"/><text x="70" y="44">1 POST /v1/chat/completions</text>
      <path class="hot" d="M185 80 H310" marker-end="url(#ahg)"/><text x="190" y="74">2-3 tokenize→EngineCoreRequest</text>
      <path class="hot" d="M310 110 H435" marker-end="url(#ahg)"/><text x="316" y="104">4 ADD (msgpack)</text>
      <path class="hot" d="M435 140 H560" marker-end="url(#ahg)"/><text x="440" y="134">5 IO 线程入队</text>
      <path class="hot" d="M560 170 H685" marker-end="url(#ahg)"/><text x="566" y="164">6-7 schedule: 前缀+预算</text>
      <path class="hot" d="M685 200 H810" marker-end="url(#ahg)"/><text x="690" y="194">8-12 forward+sample</text>
      <path class="hot" d="M810 230 H560" marker-end="url(#ahg)"/><text x="600" y="224">13 update_from_output</text>
      <path class="hot" d="M560 260 H310" marker-end="url(#ahg)"/><text x="340" y="254">14 outputs→detokenize</text>
      <path class="hot" d="M310 290 H60" marker-end="url(#ahg)"/><text x="100" y="284">15 SSE data: {token}</text>
    </svg></div>`;
  }

  function seqSVGKV() {
    return `
    <h3 class="sec">前缀缓存命中路径 <span class="sub">零拷贝共享</span></h3>
    <div class="seq"><svg viewBox="0 0 860 240">
      ${["请求 A", "请求 B", "hash 链查询", "BlockPool", "free 队列", "GPU KV 显存"].map((a, i) => {
        const x = 80 + i * 145;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="220" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M80 55 H370" marker-end="url(#ahg)"/><text x="86" y="49">A: 系统提示词+问题 → 逐块 hash</text>
      <path class="hot" d="M370 85 H515" marker-end="url(#ahg)"/><text x="376" y="79">分配块 7,8,9（ref_cnt=1）</text>
      <path class="hot" d="M225 115 H370" marker-end="url(#ahg)"/><text x="230" y="109">B: 相同系统提示词 → 同 hash</text>
      <path class="hot" d="M370 145 H515" marker-end="url(#ahg)"/><text x="376" y="139">命中块 7,8 → touch（ref_cnt=2）</text>
      <path class="hot" d="M515 175 H660" marker-end="url(#ahg)"/><text x="520" y="169">O(1) 从 free 队列摘除</text>
      <path d="M660 205 H805" marker-end="url(#ah)"/><text x="666" y="199">A/B 读同一物理块，零拷贝</text>
    </svg></div>`;
  }

  function seqSVGWorker() {
    return `
    <h3 class="sec">TP>1 时的三条通道 <span class="sub">控制面 / 数据面 / 唤醒</span></h3>
    <div class="seq"><svg viewBox="0 0 860 240">
      ${["Executor", "shm MQ", "Worker 0", "Worker 1", "NCCL", "ZMQ"].map((a, i) => {
        const x = 80 + i * 145;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="220" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M80 55 H225" marker-end="url(#ahg)"/><text x="86" y="49">enqueue(scheduler_output) 写一次</text>
      <path class="hot" d="M225 85 H370" marker-end="url(#ahg)"/><text x="230" y="79">dequeue 全体可读</text>
      <path class="hot" d="M225 115 H515" marker-end="url(#ahg)"/><text x="300" y="109">dequeue（同一份数据）</text>
      <path class="hot" d="M370 145 H660" marker-end="url(#ahg)"/><text x="400" y="139">每层 allreduce（激活张量）</text>
      <path class="hot" d="M660 175 H370" marker-end="url(#ahg)"/><text x="400" y="169">聚合结果</text>
      <path d="M805 205 H225" marker-end="url(#ah)"/><text x="400" y="199">仅空闲超时后发唤醒通知</text>
    </svg></div>`;
  }

  /* ---------------- 15 步动画 ---------------- */
  function flowAnimHTML() {
    return `
    <h3 class="sec">分步动画 <span class="sub">${D.meta.stepCount} steps · 可单步 / 自动 / 切快慢路径</span></h3>
    <div class="anim" id="anim">
      <div class="anim-head">
        <div class="t">第 <b id="aCur">1</b> / ${D.meta.stepCount} 步 · <span id="aPhase">前端·接单</span></div>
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
      <p style="font-size:12px;color:var(--ink-3);margin:8px 0 0">「快速路径」= 跳过纯编排步骤，只看有状态变更的关键步；灰色圆点是被跳过的步骤。首 token 走完整 15 步（TTFT），后续 token 循环 6→15（ITL）。</p>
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
      <h2>八个结构体，装下一个请求的一生</h2>
      <p>只列与「请求怎么走」「KV 怎么管」直接相关的结构体。字段名、类型、行号由脚本 AST 解析源码生成，不是手抄。Request 是普通类，字段取自 __init__ 签名。</p>
    </div>
    <div class="split">
      <div class="tlist" id="sList"></div>
      <div>
        <div class="toolbar"><input type="search" id="sQ" placeholder="在字段名与类型里搜索，例如 block_hash / token / ref_cnt"></div>
        <div id="sBody"></div>
      </div>
    </div>
    <h3 class="sec">经典 paged kernel 寻址 <span class="sub">ROCm 版保留 · 脚本定位行号</span></h3>
    <div class="prose"><p>CUDA 版 attention_kernels.cu 已删除，但 ROCm 移植版保留了经典寻址逻辑，适合理解「block table 怎么查」：</p></div>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>代码</th><th>作用</th><th>位置</th></tr></thead>
      <tbody>${D.kernelLines.map((k) => `<tr><td><code style="font-size:11px">${esc(k.code)}</code></td><td>${esc(k.what)}</td><td>${refBadge(k.loc)}</td></tr>`).join("")}</tbody>
    </table></div>`;
    const list = $("#sList");
    list.innerHTML = D.structs.map((s, i) =>
      `<button data-i="${i}" class="${i === 0 ? "on" : ""}">${s.cls}<small>${s.fields.length} fields</small></button>`).join("");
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
    const rows = s.fields.filter((f) => !q || f.name.toLowerCase().includes(q) || (f.type || "").toLowerCase().includes(q));
    $("#sBody").innerHTML = `
      <div class="pcard">
        <div class="top"><span class="nm">class ${s.cls}</span><span class="cp">${refBadge(s.loc)}</span></div>
        <div class="x">${s.note}${s.doc ? `<br><span style="color:var(--ink-3);font-size:12px">docstring: ${esc(s.doc.slice(0, 200))}</span>` : ""}</div>
      </div>
      <div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>字段</th><th>类型</th><th>默认值</th><th>行号</th></tr></thead>
        <tbody>${rows.map((f) =>
          `<tr><td><code>${esc(f.name)}</code></td><td style="font-family:var(--mono);font-size:11.8px">${esc(f.type || "")}</td><td style="font-family:var(--mono);font-size:11.6px;color:var(--ok)">${esc(f.default == null ? "—" : String(f.default).slice(0, 40))}</td><td>${refBadge(s.loc.split(":")[0] + ":" + f.line)}</td></tr>`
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
      <h2>${D.params.length} 个值得看的参数，和 ${D.configCount} 个能查的</h2>
      <p>上方是策展表：按「影响大 / 常调 / 易误解」筛出来。下方是全部 config dataclass 字段（脚本 AST 解析，含类型与 docstring）和 ${D.envCount} 个环境变量。</p>
    </div>

    <h3 class="sec">筛选标准 <span class="sub">为什么是这些，不是全部</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>标准</th><th>含义</th></tr></thead>
      <tbody>${D.criteria.map((c) => `<tr><td>${c.k}</td><td>${c.x}</td></tr>`).join("")}</tbody>
    </table></div>
    <div class="prose"><p>被排除的典型：纯路径类、只影响日志格式的、实验性未稳定的。共同点：改了不出事，但也解决不了问题。</p></div>

    <div class="toolbar">
      <input type="search" id="pQ" placeholder="搜索参数名或说明，例如 memory / prefix / eager">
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

    <h3 class="sec">config 字段全量表 <span class="sub">${D.configCount} fields · AST 解析 · 含 docstring</span></h3>
    <div class="toolbar">
      <input type="search" id="cQ" placeholder="搜索字段名或说明，例如 block / watermark / cudagraph">
      <select id="cC"><option value="all">全部 config 类</option>${[...new Set(D.configParams.map((p) => p.cls))].map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}</select>
      <span class="cnt" id="cCnt"></span>
    </div>
    <div id="cBody"></div>

    <h3 class="sec">环境变量全量表 <span class="sub">${D.envCount} vars · lambda 惰性求值</span></h3>
    <div class="toolbar">
      <input type="search" id="eQ" placeholder="搜索环境变量，例如 PROFILER / DEV_MODE / PRECOMPILED">
      <span class="cnt" id="eCnt"></span>
    </div>
    <div id="eBody"></div>`;

    $("#pQ").oninput = (e) => { ps.q = e.target.value.trim().toLowerCase(); drawParams(); };
    $("#pC").onchange = (e) => { ps.c = e.target.value; drawParams(); };
    $("#pS").onchange = (e) => { ps.sort = e.target.value; drawParams(); };
    $("#pTrap").onclick = () => {
      ps.trap = !ps.trap;
      $("#pTrap").classList.toggle("on", ps.trap);
      drawParams();
    };
    $("#cQ").oninput = () => drawConfig();
    $("#cC").onchange = () => drawConfig();
    $("#eQ").oninput = (e) => drawEnvs(e.target.value.trim().toLowerCase());
    drawParams(); drawConfig(); drawEnvs("");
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

  function drawConfig() {
    const q = $("#cQ").value.trim().toLowerCase();
    const c = $("#cC").value;
    const list = D.configParams.filter((p) =>
      (c === "all" || p.cls === c) &&
      (!q || (p.name + p.doc + p.cls + p.type).toLowerCase().includes(q)));
    $("#cCnt").textContent = `${list.length} / ${D.configParams.length}`;
    const rows = list.slice(0, 200).map((p) => `<tr>
      <td><code>${esc(p.name)}</code></td>
      <td style="font-family:var(--mono);font-size:11.4px;color:var(--ink-3)">${esc(p.cls)}</td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ok)">${esc(p.default == null ? "—" : String(p.default).slice(0, 36))}</td>
      <td style="font-size:12px">${esc(p.doc.slice(0, 110))}${p.doc.length > 110 ? "…" : ""}</td>
      <td>${refBadge(p.loc)}</td></tr>`).join("");
    $("#cBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>字段</th><th>config 类</th><th>默认值</th><th>docstring（截断）</th><th>位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="5"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>
      ${list.length > 200 ? `<p style="font-size:12px;color:var(--ink-3)">仅显示前 200 条，共 ${list.length} 条。用搜索缩小范围。</p>` : ""}`;
  }

  function drawEnvs(q) {
    const list = D.envVars.filter((e) => !q || (e.name + (e.default || "")).toLowerCase().includes(q));
    $("#eCnt").textContent = `${list.length} / ${D.envVars.length}`;
    const rows = list.slice(0, 200).map((e) => `<tr>
      <td><code>${esc(e.name)}</code></td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ok)">${esc(e.default == null ? "—" : String(e.default).slice(0, 40))}</td>
      <td>${refBadge(e.loc)}</td></tr>`).join("");
    $("#eBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>环境变量</th><th>默认值</th><th>定义位置</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="3"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>
      ${list.length > 200 ? `<p style="font-size:12px;color:var(--ink-3)">仅显示前 200 条，共 ${list.length} 条。用搜索缩小范围。</p>` : ""}`;
  }

  /* ---------------- 指标与端点总表 ---------------- */
  function renderMetrics() {
    $("#p12").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">METRICS & ENDPOINTS</div>
      <h2>${D.metrics.length} 个指标 + ${D.routes.length} 个端点：运维看这里</h2>
      <p>脚本从 vllm/v1/metrics/loggers.py 抓取的真实指标名（注意 kv_cache_usage_perc 不是旧名 gpu_cache_usage_perc），以及 entrypoints 下全部路由注册点。</p>
    </div>
    <h3 class="sec">Prometheus 指标 <span class="sub">vllm:* · 标签 model_name + engine</span></h3>
    <div class="toolbar"><input type="search" id="mQ" placeholder="搜索指标，例如 kv_cache / first_token / preemption"><span class="cnt" id="mCnt"></span></div>
    <div id="mBody"></div>
    <h3 class="sec">HTTP 端点 <span class="sub">脚本扫描 @router 注册</span></h3>
    <div class="toolbar"><input type="search" id="rQ" placeholder="搜索端点，例如 health / sleep / profile"><span class="cnt" id="rCnt"></span></div>
    <div id="rBody"></div>
    <div class="note warn"><span class="tag">注意</span>/sleep /wake_up /collective_rpc /reset_prefix_cache 等 dev 端点仅 VLLM_SERVER_DEV_MODE=1 时注册，注册时打印安全警告。生产暴露有安全风险。</div>`;
    const drawM = () => {
      const q = $("#mQ").value.trim().toLowerCase();
      const list = D.metrics.filter((m) => !q || m.name.toLowerCase().includes(q));
      $("#mCnt").textContent = `${list.length} / ${D.metrics.length}`;
      $("#mBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>指标名</th><th>定义位置</th></tr></thead>
        <tbody>${list.map((m) => `<tr><td><code style="color:var(--accent-ink)">${esc(m.name)}</code></td><td>${refBadge(m.loc)}</td></tr>`).join("")}</tbody>
      </table></div>`;
    };
    const drawR = () => {
      const q = $("#rQ").value.trim().toLowerCase();
      const list = D.routes.filter((r) => !q || (r.path + r.method).toLowerCase().includes(q));
      $("#rCnt").textContent = `${list.length} / ${D.routes.length}`;
      $("#rBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>方法</th><th>路径</th><th>注册位置</th></tr></thead>
        <tbody>${list.map((r) => `<tr><td><code>${esc(r.method)}</code></td><td><code style="color:var(--accent-ink)">${esc(r.path)}</code></td><td>${refBadge(r.loc)}</td></tr>`).join("")}</tbody>
      </table></div>`;
    };
    $("#mQ").oninput = drawM;
    $("#rQ").oninput = drawR;
    drawM(); drawR();
  }

  /* ---------------- 术语表 ---------------- */
  function renderGlossary() {
    $("#p13").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">GLOSSARY</div>
      <h2>术语表：先把词对上，再谈机制</h2>
      <p>统一「英文 → 中文 → 一句话解释」，正文用的都是这套。特别注意 prefill/decode 在 V1 调度器里不是「阶段」而是「token 追赶进度」。</p>
    </div>
    <div class="toolbar"><input type="search" id="glQ" placeholder="搜索术语，例如 KV / 抢占 / CUDA / 分页"></div>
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
        <li><code>tools/scan.py</code>：AST 解析源码产出 <code>data/facts.json</code> —— ${D.meta.symbolCount} 个符号行号、${D.meta.configCount} 个 config 字段（含类型/docstring/默认值）、${D.meta.envCount} 个环境变量、${D.meta.structCount} 个结构体字段表、${D.meta.metricCount} 个指标、${D.meta.routeCount} 个路由、kernel 寻址行。</li>
        <li><code>tools/refs.py</code>：引用校验层。每个 R() 要求符号在扫描结果里；每个 L() 读真实文件确认该行包含预期文本。</li>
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
    renderMetrics();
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