/* ============================================================
   FlashInfer × FlashAttention 全景源码课 · 渲染与交互
   数据全部来自 assets/data.js（由 tools/build_data.py 生成，
   行号经 refs.py 构建期校验）
   ============================================================ */
(function () {
  const D = window.FI;
  if (!D) return;

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  /* ---------------- 引用徽标（双仓库） ---------------- */
  const REPO_NAME = { fi: "flashinfer", fa: "flash-attention" };
  function refBadge(loc) {
    if (!loc) return "";
    // loc 形如 fi:include/...:123 或 fa:hopper/...:45
    const colon = loc.indexOf(":");
    const prefix = colon === 2 ? loc.slice(0, 2) : "";
    const rest = prefix ? loc.slice(3) : loc;
    const i = rest.lastIndexOf(":");
    const line = i > 0 ? rest.slice(i + 1) : "";
    const p = i > 0 ? rest.slice(0, i) : rest;
    const seg = p.split("/");
    const short = seg.slice(-2).join("/");
    const tag = prefix ? `<span class="repo ${prefix}">${prefix}</span>` : "";
    return `<a class="ref" href="javascript:void(0)" data-full="${esc(loc)}" title="${esc(REPO_NAME[prefix] || "")}/${esc(rest)}（点击复制）">${tag}${esc(short)}${line ? ":" + esc(line) : ""}</a>`;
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
    { id: "m1", idx: "01", nav: "架构与线程模型", group: "分层" },
    { id: "m2", idx: "02", nav: "主流程：16 步接力", group: null },
    { id: "m3", idx: "03", nav: "KV 页表与 JIT 缓存", group: null },
    { id: "m4", idx: "04", nav: "API 协议栈", group: "深入" },
    { id: "m5", idx: "05", nav: "两条 kernel 数据通路", group: null },
    { id: "m6", idx: "06", nav: "FA3 高性能路径", group: null },
    { id: "m7", idx: "07", nav: "split 调度与资源控制", group: null },
    { id: "m8", idx: "08", nav: "CLI 与运维", group: null },
    { id: "m9", idx: "09", nav: "构建与调试", group: null },
    { id: "p10", idx: "10", nav: "数据结构浏览器", group: "工具" },
    { id: "p11", idx: "11", nav: "参数手册", group: null },
    { id: "p12", idx: "12", nav: "Tile 表·宏·常量·CLI", group: null },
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
    const saved = qp || localStorage.getItem("fi-theme");
    const dark = qp ? qp === "dark" : saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    updateThemeBtn();
    $("#themeBtn").onclick = () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("fi-theme", next);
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
        FlashInfer ${esc(m.fiVersion)} × FlashAttention ${esc(m.fa3Version)} · Kernel 层源码导读
      </div>
      <h2>Prefill 和 Decode 为什么要两套 kernel？<br>从 online softmax 到 warp specialization 的完整答案</h2>
      <p>这份报告面向「会 C 和 Linux 命令行、懂一点操作系统，但没接触过 GPU attention kernel」的读者。不要求你改代码，只要求读完能在大脑里放一张图：一次 <code>wrapper.plan()</code> + <code>wrapper.run()</code>，从 CPU 二分搜索到 GPU 寄存器里的 online softmax，中间经过了谁的手、prefill 和 decode 各自卡在哪一环、该看哪个文件。</p>
      <div class="meta-row">
        <span class="pill">flashinfer <b>${esc(m.fiCommit)}</b>（${esc(m.fiDate)}）</span>
        <span class="pill">flash-attention <b>${esc(m.faCommit)}</b>（${esc(m.faDate)}）</span>
        <span class="pill">FI 手写 CUDA <b>${fmt(m.fiIncludeFiles)}</b> 文件 / <b>${fmt(m.fiIncludeLines)}</b> 行</span>
        <span class="pill">FA hopper <b>${fmt(m.faHopperFiles)}</b> 文件 / <b>${fmt(m.faHopperLines)}</b> 行</span>
      </div>
    </div>

    <h3 class="sec">全景图 <span class="sub">点击任意方块，跳到讲它的那一节</span></h3>
    <div class="arch-wrap">${archSVG()}</div>
    <p class="arch-tip">蓝色箭头 = 一次调用的去程（02 节动画走的路线）；灰色虚线 = split 合并回程。左半 FlashInfer（fi 徽标），右半 FlashAttention FA3（fa 徽标）。</p>
    <p class="scroll-hint">← 图可左右滑动 →</p>

    <div class="cards">
      <div class="card"><div class="n">${m.stepCount}</div><div class="l">主流程步数</div><div class="d">prefill + decode 双通路，可单步回放、切快慢路径。</div></div>
      <div class="card"><div class="n">${m.symbolCount}</div><div class="l">已校验符号</div><div class="d">每个引用指向真实文件行，构建时逐条校验。</div></div>
      <div class="card"><div class="n">${m.paramCount}</div><div class="l">策展参数</div><div class="d">按影响大/常调/易误解筛出，另有 ${m.pyParamCount} 个 API 参数全量表。</div></div>
      <div class="card"><div class="n">${m.tileCount}</div><div class="l">FA3 tile 分支</div><div class="d">tile_size_fwd_sm90 全部 return 分支，脚本解析非手抄。</div></div>
    </div>

    <h3 class="sec">和你已学知识的连接点</h3>
    <div class="prose">
      <ul>
        <li><b>OS 页表 → KV 分页</b>：indptr/indices/last_page_len 就是页表三件套，uint_fastdiv 就是 TLB 加速的地址翻译。03 节全程用这个类比。</li>
        <li><b>流水线 CPU → cp.async 双缓冲 / FA3 warp specialization</b>：取指-执行重叠的 GPU 版；FA3 更进一步把「搬运」和「计算」分给不同 warp 组，像专职传菜员和大厨。05/06 节。</li>
        <li><b>ccache → JIT URI 缓存</b>：按配方哈希存编译产物，参数没变直接取现成的。03/09 节。</li>
        <li><b>vLLM 课程 → 本课程</b>：vLLM 讲「请求怎么走到 attention 门口」，本课程讲「门里面 kernel 怎么算」。两门课正好衔接。</li>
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
      <p>每条结论后面跟着一个小徽标，形如 <span class="repo fi">fi</span><code>decode.cuh:436</code> 或 <span class="repo fa">fa</span><code>heuristics.h:53</code>。点一下复制完整路径。行号不是手抄的：<code>tools/scan.py</code> 静态解析两个仓库生成 <code>facts.json</code>（${m.symbolCount} 个符号、${m.pyParamCount} 个 API 参数、${m.structCount} 个结构体、${m.envCount} 个环境变量、${m.tileCount} 条 tile 分支、${m.macroCount} 个宏体），<code>tools/build_data.py</code> 装配时逐个校验，行号对不上直接构建失败。</p>
      <p><b>关于「宏和条件编译」</b>：DISPATCH 宏的实际展开体在 12 节全文展示（脚本抓取）；kMaxSmemPerBlockOptin 的 __CUDA_ARCH__ 条件、FLASHINFER_CUDA_CALL 的 NDEBUG 分支、ldmatrix 的架构宏都在 05/09 节说明实际展开成什么。</p>
      <p><b>版本警告</b>：当前 main 比多数博客新——掩码哨兵已从 -5e4 改为 IEEE -inf、FA3 head_dim 白名单收紧、decode 的 use_tensor_cores 路径直接借用 prefill kernel、FlashInfer 出现 trtllm-gen/cudnn 等多 backend。本课程全部以本 commit 为准，14 节自检清单逐条标注。</p>
    </div>

    <h3 class="sec">建议的读法</h3>
    <div class="prose">
      <ul>
        <li><b>第一遍（30 分钟）</b>：看完这页的图，走一遍 02 节 16 步动画。不要停、不要点引用，先建立「谁先后」的时间感。</li>
        <li><b>第二遍（按需）</b>：想懂为什么快 → 05+06；decode 吞吐上不去 → 07；首次调用慢/编译报错 → 09+08；想懂 KV 怎么寻址 → 03。</li>
        <li><b>第三遍（动手时）</b>：打开 11 节参数手册，按「易误解」筛一遍。kernel 库的坑一半在参数语义：num_splits=0 不是关、causal 默认 False、改 window 会触发重新编译、use_tensor_cores 换的是 kernel 不是开关。</li>
      </ul>
    </div>
    <div class="pager" id="pager"></div>
    <div class="footer">数据来源：本地仓库 <code>${esc(m.fiRepo)}</code>（${esc(m.fiCommit)}）与 <code>${esc(m.faRepo)}</code>（${esc(m.faCommit)}）。生成脚本见 <code>course/flashinfer/tools/</code>。</div>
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
    <svg class="arch" viewBox="0 0 920 640" role="img" aria-label="FlashInfer × FlashAttention 全景架构图">
      <defs>
        <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--line-2)"/>
        </marker>
        <marker id="ahg" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--accent)"/>
        </marker>
      </defs>

      <rect class="zone" x="180" y="26" width="350" height="280" rx="14"/>
      <text class="zone-label" x="196" y="46">Host · Python Wrapper + JIT（flashinfer）</text>
      <rect class="zone" x="560" y="26" width="340" height="280" rx="14"/>
      <text class="zone-label" x="576" y="46">Host · C++ 发射层</text>
      <rect class="zone" x="180" y="340" width="720" height="270" rx="14"/>
      <text class="zone-label" x="884" y="360" text-anchor="end">GPU · kernel 执行</text>

      ${n(20, 70, 136, 60, "宿主引擎", "vLLM / SGLang", "m1")}
      ${n(20, 190, 136, 60, "CLI 运维", "python -m flashinfer", "m8")}

      ${n(196, 62, 150, 62, "plan()", "批次形状 → 调度计划", "m2")}
      ${n(196, 142, 150, 62, "scheduler.cuh", "占用率+二分搜索", "m7")}
      ${n(196, 222, 150, 62, "JIT 缓存", "URI → cached_ops/.so", "m9")}
      ${n(366, 62, 148, 62, "run()", "q + paged KV", "m4")}
      ${n(366, 142, 148, 62, "tvm_ffi", "plan/run C ABI", "m4")}
      ${n(366, 222, 148, 62, "Jinja 模板", ".cu 渲染 → nvcc", "m9")}

      ${n(576, 62, 150, 62, "DISPATCH 宏", "运行时→constexpr", "m9")}
      ${n(576, 142, 150, 62, "Params 结构体", "39/82 字段宽接口", "m4")}
      ${n(576, 222, 150, 62, "paged_kv_t", "页表三件套", "m3")}
      ${n(746, 62, 138, 62, "FA3 torch 算子", "TORCH_LIBRARY fwd", "m4")}
      ${n(746, 142, 138, 62, "启发式", "split/pack_gqa", "m6")}
      ${n(746, 222, 138, 62, "tile 查表", "tile_size_fwd_sm90", "m6")}

      ${n(196, 376, 170, 66, "prefill kernel", "mma 流水 + online softmax", "m5")}
      ${n(196, 462, 170, 66, "KV 双缓冲", "cp.async wait_group<1>", "m5")}
      ${n(396, 376, 170, 66, "decode kernel", "向量点积 + split-KV", "m5")}
      ${n(396, 462, 170, 66, "MergeStates", "(o,m,d) 合并", "m2")}
      ${n(596, 376, 170, 66, "FA3 producer WG", "TMA 搬运", "m6")}
      ${n(596, 462, 170, 66, "FA3 consumer WG", "WGMMA + softmax 交错", "m6")}
      ${n(796, 376, 96, 66, "state_t", "o · m · d", "m5")}
      ${n(796, 462, 96, 66, "Combine", "FA3 split 合并", "m6")}

      <path class="arrow hot" d="M156 100 H190" marker-end="url(#ahg)"/>
      <text class="alabel" x="158" y="92">plan/run</text>
      <path class="arrow hot" d="M271 124 V138" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M271 204 V218" marker-end="url(#ahg)"/>
      <text class="alabel" x="276" y="214">miss 才编译</text>
      <path class="arrow hot" d="M346 93 H360" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M440 124 V138" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M514 173 H570" marker-end="url(#ahg)"/>
      <text class="alabel" x="516" y="166">.so 调用</text>
      <path class="arrow hot" d="M651 124 V138" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M651 204 V218" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M815 124 V138" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M815 204 V218" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M651 284 V330 H281 V372" marker-end="url(#ahg)"/>
      <text class="alabel" x="380" y="324">cudaLaunchKernel（grid 由 plan 决定）</text>
      <path class="arrow hot" d="M815 284 V316 H681 V372" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M281 442 V458" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M366 409 H390" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M481 442 V458" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M681 442 V458" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M766 409 H790" marker-end="url(#ahg)"/>
      <path class="arrow" d="M566 495 H790" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="600" y="488">tmp_v/tmp_s → 合并</text>
      <path class="arrow" d="M396 495 C 300 495, 250 320, 240 288" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="210" y="330">o + lse 回程</text>
      <path class="arrow" d="M156 220 C 170 220, 180 250, 190 253" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="158" y="248">缓存管理</text>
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
      ${m.id === "m6" ? seqSVGFA3() : ""}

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
    <h3 class="sec">时序图 <span class="sub">plan 一次、run 多次的接力（简化）</span></h3>
    <div class="seq"><svg viewBox="0 0 860 330">
      ${["宿主引擎", "Wrapper.plan", "scheduler", "JIT/.so", "DISPATCH", "GPU kernel", "MergeStates"].map((a, i) => {
        const x = 60 + i * 125;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="310" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M60 50 H185" marker-end="url(#ahg)"/><text x="70" y="44">1 indptr/indices/形状</text>
      <path class="hot" d="M185 80 H310" marker-end="url(#ahg)"/><text x="190" y="74">2-3 占用率+二分搜索</text>
      <path class="hot" d="M310 110 H185" marker-end="url(#ahg)"/><text x="190" y="104">4-5 调度表+valid mask</text>
      <path class="hot" d="M60 140 H435" marker-end="url(#ahg)"/><text x="70" y="134">6 run(q, kv) → URI 查缓存</text>
      <path class="hot" d="M435 170 H560" marker-end="url(#ahg)"/><text x="440" y="164">7 DISPATCH 选模板实例</text>
      <path class="hot" d="M560 200 H685" marker-end="url(#ahg)"/><text x="566" y="194">8-15 tile 循环/点积</text>
      <path class="hot" d="M685 230 H810" marker-end="url(#ahg)"/><text x="690" y="224">16 tmp_v/tmp_s（split 时）</text>
      <path class="hot" d="M810 260 H60" marker-end="url(#ahg)"/><text x="300" y="254">o + lse 写回宿主显存</text>
      <path d="M60 290 H435" marker-end="url(#ah)" stroke-dasharray="4 3"/><text x="70" y="284">下一步 decode：plan 复用，直接 run</text>
    </svg></div>`;
  }

  function seqSVGKV() {
    return `
    <h3 class="sec">页表地址翻译 <span class="sub">一个 token 的 KV 怎么找到</span></h3>
    <div class="seq"><svg viewBox="0 0 860 240">
      ${["逻辑位置", "divmod", "indices", "stride 计算", "KV 池", "smem/寄存器"].map((a, i) => {
        const x = 80 + i * 145;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="220" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M80 55 H225" marker-end="url(#ahg)"/><text x="86" y="49">packed_page_iter（token 序号）</text>
      <path class="hot" d="M225 85 H370" marker-end="url(#ahg)"/><text x="230" y="79">page_size.divmod → (page_iter, entry)</text>
      <path class="hot" d="M370 115 H515" marker-end="url(#ahg)"/><text x="376" y="109">__ldg(indices[page_iter]) → 物理页号</text>
      <path class="hot" d="M515 145 H660" marker-end="url(#ahg)"/><text x="520" y="139">页号×stride_page + head×stride_h + entry×stride_n</text>
      <path class="hot" d="M660 175 H805" marker-end="url(#ahg)"/><text x="666" y="169">cp.async / 128bit 向量加载</text>
      <path d="M370 205 H225" marker-end="url(#ah)" stroke-dasharray="4 3"/><text x="230" y="199">越界 → protective 返回 0（graph 空转 CTA）</text>
    </svg></div>`;
  }

  function seqSVGFA3() {
    return `
    <h3 class="sec">FA3 warp specialization <span class="sub">搬运与计算的乒乓</span></h3>
    <div class="seq"><svg viewBox="0 0 860 240">
      ${["producer WG", "TMA", "smem pipeline", "consumer WG0", "consumer WG1", "O/LSE"].map((a, i) => {
        const x = 80 + i * 145;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="220" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M80 55 H225" marker-end="url(#ahg)"/><text x="86" y="49">单线程发起整块 tile DMA</text>
      <path class="hot" d="M225 85 H370" marker-end="url(#ahg)"/><text x="230" y="79">K(n)/V(n) 入缓冲（kStages=2）</text>
      <path class="hot" d="M370 115 H515" marker-end="url(#ahg)"/><text x="376" y="109">WGMMA QK(n) → softmax(n)</text>
      <path class="hot" d="M370 145 H660" marker-end="url(#ahg)"/><text x="430" y="139">barrier pingpong：WG1 同时算另一 tile</text>
      <path class="hot" d="M515 175 H660" marker-end="url(#ahg)"/><text x="520" y="169">gemm1(n+1) 交错（IntraWGOverlap）</text>
      <path d="M660 205 H805" marker-end="url(#ah)"/><text x="666" y="199">归一化写回（Split 时进 Combine）</text>
    </svg></div>`;
  }

  /* ---------------- 16 步动画 ---------------- */
  function flowAnimHTML() {
    return `
    <h3 class="sec">分步动画 <span class="sub">${D.meta.stepCount} steps · 可单步 / 自动 / 切快慢路径</span></h3>
    <div class="anim" id="anim">
      <div class="anim-head">
        <div class="t">第 <b id="aCur">1</b> / ${D.meta.stepCount} 步 · <span id="aPhase">Host·规划</span></div>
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
      <p style="font-size:12px;color:var(--ink-3);margin:8px 0 0">「快速路径」= 跳过纯编排步骤，只看有状态变更的关键步。第 1-7 步 prefill/decode 共享；8-14 是 prefill 专属（GEMM 流水）；15-16 是 decode 专属（点积 + 合并）。</p>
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
      <h2>十个结构体，装下一次 attention 的全部输入</h2>
      <p>只列与「kernel 怎么寻址」「状态怎么合并」「参数怎么传」直接相关的结构体。字段名、类型、行号由脚本解析源码生成，不是手抄。fi = flashinfer，fa = flash-attention。</p>
    </div>
    <div class="split">
      <div class="tlist" id="sList"></div>
      <div>
        <div class="toolbar"><input type="search" id="sQ" placeholder="在字段名与类型里搜索，例如 indptr / stride / sm_scale"></div>
        <div id="sBody"></div>
      </div>
    </div>
    <h3 class="sec">关键常量行 <span class="sub">脚本定位 · 含条件编译实际取值</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>代码</th><th>作用</th><th>位置</th></tr></thead>
      <tbody>${D.constants.map((k) => `<tr><td><code style="font-size:11px">${esc(k.code)}</code></td><td>${esc(k.note)}</td><td>${refBadge(k.loc)}</td></tr>`).join("")}</tbody>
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
        <div class="top"><span class="nm">struct ${s.cls}</span><span class="cp">${refBadge(s.loc)}</span></div>
        <div class="x">${s.note}</div>
      </div>
      <div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>字段</th><th>类型</th><th>默认值</th><th>行号</th></tr></thead>
        <tbody>${rows.map((f) =>
          `<tr><td><code>${esc(f.name)}</code></td><td style="font-family:var(--mono);font-size:11.8px">${esc(f.type || "")}</td><td style="font-family:var(--mono);font-size:11.6px;color:var(--ok)">${esc(f.default == null ? "—" : String(f.default).slice(0, 40))}</td><td>${refBadge(s.loc.slice(0, s.loc.lastIndexOf(":")) + ":" + f.line)}</td></tr>`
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
      <h2>${D.params.length} 个值得看的参数，和 ${D.pyParamCount} 个能查的</h2>
      <p>上方是策展表：按「影响大 / 常调 / 易误解」筛出来。下方是 10 个核心 API 的全部参数（脚本 AST 解析签名，含类型与 docstring）和 ${D.envCount} 个环境变量。</p>
    </div>

    <h3 class="sec">筛选标准 <span class="sub">为什么是这些，不是全部</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>标准</th><th>含义</th></tr></thead>
      <tbody>${D.criteria.map((c) => `<tr><td>${c.k}</td><td>${c.x}</td></tr>`).join("")}</tbody>
    </table></div>
    <div class="prose"><p>被排除的典型：纯输出控制类（return_softmax_lse）、只影响日志的、实验性未稳定的。共同点：改了不出事，但也解决不了问题。</p></div>

    <div class="toolbar">
      <input type="search" id="pQ" placeholder="搜索参数名或说明，例如 split / tensor / graph">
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

    <h3 class="sec">API 参数全量表 <span class="sub">${D.pyParamCount} params · AST 解析签名 · 含 docstring</span></h3>
    <div class="toolbar">
      <input type="search" id="cQ" placeholder="搜索参数名或说明，例如 window / descale / indptr">
      <select id="cC"><option value="all">全部 API</option>${[...new Set(D.pyParams.map((p) => p.api))].map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}</select>
      <span class="cnt" id="cCnt"></span>
    </div>
    <div id="cBody"></div>

    <h3 class="sec">环境变量全量表 <span class="sub">${D.envCount} vars · JIT/缓存/调试</span></h3>
    <div class="toolbar">
      <input type="search" id="eQ" placeholder="搜索环境变量，例如 JIT / CUBIN / ARCH">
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
    const list = D.pyParams.filter((p) =>
      (c === "all" || p.api === c) &&
      (!q || (p.name + (p.doc || "") + p.api + (p.type || "")).toLowerCase().includes(q)));
    $("#cCnt").textContent = `${list.length} / ${D.pyParams.length}`;
    const rows = list.slice(0, 200).map((p) => `<tr>
      <td><code>${esc(p.name)}</code></td>
      <td style="font-family:var(--mono);font-size:11.4px;color:var(--ink-3)">${esc(p.api)}</td>
      <td style="font-family:var(--mono);font-size:11.6px;color:var(--ok)">${esc(p.default == null ? (p.required ? "必填" : "—") : String(p.default).slice(0, 36))}</td>
      <td style="font-size:12px">${esc((p.doc || "").slice(0, 110))}${(p.doc || "").length > 110 ? "…" : ""}</td>
      <td>${refBadge(p.loc)}</td></tr>`).join("");
    $("#cBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>参数</th><th>API</th><th>默认值</th><th>docstring（截断）</th><th>位置</th></tr></thead>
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

  /* ---------------- Tile 表·宏·CLI ---------------- */
  function renderTiles() {
    $("#p12").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">TILES · MACROS · CLI</div>
      <h2>查表页：tile 尺寸、宏展开、CLI 命令</h2>
      <p>全部由脚本从源码解析：tile_size_fwd_sm90 的 ${D.tileTable.length} 条 return 分支、${D.macros.length} 个 DISPATCH/错误处理宏的完整宏体、${D.cli.length} 个 CLI 子命令注册点。不是手抄。</p>
    </div>
    <h3 class="sec">FA3 tile 尺寸查表 <span class="sub">tile_size_fwd_sm90 → (kBlockM, kBlockN, IntraWGOverlap 相关, RS)</span></h3>
    <div class="prose"><p>host 侧按 (headdim, headdim_v, causal, local, dtype, paged_non_TMA, softcap) 查这张表选 tile。返回四元组里后两个 bool 控制 IntraWGOverlap 与 RS（寄存器操作数）变体。注意 16-bit headdim≤64 的三个子分支按 headdim_v 分流（MLA 形状 512/256 特殊处理）。</p></div>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>dtype</th><th>headdim 条件</th><th>返回 {kBlockM, kBlockN, …}</th><th>位置</th></tr></thead>
      <tbody>${D.tileTable.map((t) => `<tr><td>${esc(t.dtype)}</td><td>${esc(t.headdim)}</td><td><code style="font-size:11.6px">{${esc(t.expr)}}</code></td><td>${refBadge(t.loc)}</td></tr>`).join("")}</tbody>
    </table></div>

    <h3 class="sec">宏的实际展开 <span class="sub">运行时值 → 编译期常量的 if-else 链</span></h3>
    <div class="prose"><p>DISPATCH 宏不是代码简写，是性能机制：每个分支里常量是 constexpr，nvcc 完全展开循环、最优分配寄存器。下面是脚本抓取的完整宏体（反斜杠续行已保留）。</p></div>
    ${D.macros.map((m) => `
      <div class="pcard">
        <div class="top"><span class="nm">${esc(m.name)}</span><span class="cp">${refBadge(m.loc)}</span></div>
        <div class="x">${esc(m.note)}</div>
        <pre class="macro">${esc(m.body)}</pre>
      </div>`).join("")}

    <h3 class="sec">CLI 子命令 <span class="sub">python -m flashinfer &lt;cmd&gt; · click 注册点</span></h3>
    <div class="toolbar"><input type="search" id="cliQ" placeholder="搜索命令，例如 cache / cubin / module"><span class="cnt" id="cliCnt"></span></div>
    <div id="cliBody"></div>`;
    const drawCli = () => {
      const q = $("#cliQ").value.trim().toLowerCase();
      const list = D.cli.filter((c) => !q || c.name.toLowerCase().includes(q));
      $("#cliCnt").textContent = `${list.length} / ${D.cli.length}`;
      $("#cliBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>命令</th><th>注册位置</th></tr></thead>
        <tbody>${list.map((c) => `<tr><td><code style="color:var(--accent-ink)">${esc(c.name)}</code></td><td>${refBadge(c.loc)}</td></tr>`).join("")}</tbody>
      </table></div>`;
    };
    $("#cliQ").oninput = drawCli;
    drawCli();
  }

  /* ---------------- 术语表 ---------------- */
  function renderGlossary() {
    $("#p13").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">GLOSSARY</div>
      <h2>术语表：先把词对上，再谈机制</h2>
      <p>统一「英文 → 中文 → 一句话解释」，正文用的都是这套。特别注意 prefill/decode 是两种 kernel 数据通路，不是同一 kernel 的两个参数。</p>
    </div>
    <div class="toolbar"><input type="search" id="glQ" placeholder="搜索术语，例如 softmax / TMA / 分页 / warp"></div>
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
        <li><code>tools/scan.py</code>：静态解析两个仓库产出 <code>data/facts.json</code> —— ${D.meta.symbolCount} 个符号行号、${D.meta.pyParamCount} 个 API 参数（AST 解析签名默认值/docstring）、${D.meta.envCount} 个环境变量、${D.meta.structCount} 个结构体字段表、${D.meta.tileCount} 条 tile 分支、${D.meta.macroCount} 个宏体、${D.meta.cliCount} 个 CLI 命令。</li>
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
    renderTiles();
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