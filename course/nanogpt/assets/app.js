/* ============================================================
   nanoGPT 源码课 · 渲染与交互
   数据全部来自 assets/data.js（由 tools/build_data.py 生成，
   行号经 refs.py 构建期校验）
   ============================================================ */
(function () {
  const D = window.NANOGPT;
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
    return `<a class="ref" href="javascript:void(0)" data-full="${esc(loc)}" title="${esc(loc)}（点击复制路径）">${esc(p)}${/^\d+$/.test(line) ? ":" + esc(line) : (line ? ":" + esc(line) : "")}</a>`;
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
    { id: "m1", idx: "01", nav: "架构：一个文件一座塔", group: "分层" },
    { id: "m2", idx: "02", nav: "主流程：前向 12 步", group: null },
    { id: "m3", idx: "03", nav: "数据：bin + memmap", group: null },
    { id: "m4", idx: "04", nav: "配置：exec 黑魔法", group: null },
    { id: "m5", idx: "05", nav: "注意力引擎（心脏）", group: "深入" },
    { id: "m6", idx: "06", nav: "高性能：6 层加速", group: null },
    { id: "m7", idx: "07", nav: "训练循环与 DDP", group: null },
    { id: "m8", idx: "08", nav: "生成与采样", group: null },
    { id: "m9", idx: "09", nav: "命令行与调试", group: null },
    { id: "p10", idx: "10", nav: "数据结构浏览器", group: "工具" },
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
    const saved = qp || localStorage.getItem("nanogpt-theme");
    const dark = qp ? qp === "dark" : saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    updateThemeBtn();
    $("#themeBtn").onclick = () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("nanogpt-theme", next);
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
        karpathy/nanoGPT master ${esc(m.commit)} · Transformer 架构 + 源码 · 全景贯通
      </div>
      <h2>330 行读懂 Transformer：<br>一个 token 穿过 GPT 大楼的 12 步之旅</h2>
      <p>这份报告面向「会 C 和 Linux 命令行，但没接触过注意力机制、张量运算、PyTorch、自回归生成」的读者。不要求你改代码，只要求读完能在大脑里放一张图：token 怎么查表变成向量（嵌入）、怎么在 12 层楼里开会（Attention）和加工（MLP）、怎么变成「下一个词」的打分表（lm_head）、训练怎么根据打分错误反过来调权重（loss + backward）、生成怎么掷骰子接龙（采样）。nanoGPT 是 karpathy 写的极简 GPT-2 复现：<b>模型全部在一个 330 行的文件里</b>，是读懂 Transformer 最短的一条路——读懂它，vLLM/llama.cpp/SGLang 这些推理引擎优化的对象就不再是黑盒。</p>
      <div class="meta-row">
        <span class="pill">nanoGPT <b>${esc(m.commit)}</b> · ${esc(m.date)}</span>
        <span class="pill">Python <b>${m.pyFiles}</b> 个文件 · <b>${fmt(m.pyLines)}</b> 行</span>
        <span class="pill">model.py <b>330</b> 行 · train.py <b>336</b> 行</span>
        <span class="pill">锚点 <b>${m.anchorCount}</b> · 策展参数 <b>${m.paramCount}</b> · 术语 <b>${m.glossaryCount}</b></span>
      </div>
    </div>

    <h3 class="sec">全景图 <span class="sub">点击任意方块，跳到讲它的那一节</span></h3>
    <div class="arch-wrap">${archSVG()}</div>
    <p class="arch-tip">蓝色箭头 = 一次前向传播的数据路径（02 节动画走的路线）；虚线 = 权重/配置路径。左塔是 model.py 的五个类，右侧是训练/生成两个入口脚本。全部在<b>同一个进程</b>里，多卡时 DDP 复制整个进程。</p>
    <p class="scroll-hint">← 图可左右滑动 →</p>

    <div class="cards">
      <div class="card"><div class="n">5</div><div class="l">类搭成一座塔</div><div class="d">LayerNorm → Attention → MLP → Block → GPT，全在 model.py。</div></div>
      <div class="card"><div class="n">${m.stepCount}</div><div class="l">前向传播步数</div><div class="d">从整数矩阵到 loss/采样，可单步回放、切训练/推理路径。</div></div>
      <div class="card"><div class="n">${m.anchorCount}</div><div class="l">已校验源码锚点</div><div class="d">每个引用指向真实文件行，构建时逐条校验。</div></div>
      <div class="card"><div class="n">${m.paramCount}</div><div class="l">策展参数</div><div class="d">按影响大/常调/易误解筛出，另有 42 个全量表。</div></div>
    </div>

    <h3 class="sec">先建立心智模型：一栋写字楼</h3>
    <div class="prose">
      <ul>
        <li><b>token 是来访者</b>：进门先查档案换能力画像（wte 词嵌入），领座次胸牌（wpe 位置嵌入），两者<b>相加</b>不是拼接。</li>
        <li><b>12 层楼是 12 个 Block</b>：每层先开部门会议（Attention：听前面所有人说话），再独立深加工（MLP）。楼里有直通电梯（残差 x = x + ...），门口有稳压器（LayerNorm）。</li>
        <li><b>顶楼翻译部是 lm_head</b>：把 768 维想法翻译成 50304 项「下一词打分表」。它和进门档案柜<b>共用同一块内存</b>（weight tying）。</li>
        <li><b>训练是对答案调旋钮</b>：打分表 vs 标准答案（右移一位的输入）算交叉熵，反向传播给每个旋钮一个调整量，AdamW 执行调整。重复 60 万步。</li>
        <li><b>生成是掷骰子接龙</b>：打分表 ÷ temperature → top-k 截断 → softmax → 加权抽签 → 拼回输入再来一轮。没有 KV cache，每轮重读全文。</li>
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
      <p>每条结论后面跟着一个蓝色小徽标，形如 <code>model.py:67</code>。点一下复制完整路径。行号不是手抄的：<code>tools/scan.py</code> 用 AST/正则解析源码生成 <code>facts.json</code>（GPTConfig 字段表、42 个训练配置、94 个锚点、checkpoint 键表、GPT-2 四档规格表），<code>tools/build_data.py</code> 装配时经 <code>refs.py</code> 逐个校验——读真实文件确认该行包含预期文本，对不上直接构建失败。</p>
      <p><b>和你已读课程的关系</b>：本站的 llama.cpp / vLLM / SGLang 课讲的都是「怎么把 Transformer 跑得快」，本课讲「Transformer 本身是什么」。先读本课建立模型心智，再读引擎课看优化，顺序最顺。</p>
    </div>

    <h3 class="sec">建议的读法</h3>
    <div class="prose">
      <ul>
        <li><b>第一遍（30 分钟）</b>：看完这页的图，走一遍 02 节 12 步动画（先完整路径再推理路径）。不要停、不要点引用，先建立「张量形状怎么一路变」的空间感：(B,T) 整数 → (B,T,768) 向量 → 12 层不变形 → (B,T,50304) 打分。</li>
        <li><b>第二遍（按需）</b>：想懂注意力为什么是心脏 → 05；为什么训练快 → 06 六层加速；显存不够怎么办 → 07 梯度累积；输出乱码/太随机 → 08 采样；参数写错启动就崩 → 04 配置系统。</li>
        <li><b>第三遍（动手时）</b>：打开 11 节参数手册按「易误解」筛一遍。这套代码的坑一半在默认值：bias 三处不一致、--dropout=0 类型断言、DDP 自动整除累积步数、temperature=0 除零、resume 强制覆盖结构参数。</li>
      </ul>
    </div>
    <div class="pager" id="pager"></div>
    <div class="footer">数据来源：本地仓库 <code>~/git/nanoGPT</code>（master，commit ${esc(m.commit)}，浅克隆）。生成脚本见 <code>course/nanogpt/tools/</code>：scan.py（AST 扫描）→ refs.py（引用校验）→ build_data.py（装配）。</div>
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
    <svg class="arch" viewBox="0 0 920 660" role="img" aria-label="nanoGPT 全景架构图">
      <defs>
        <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--line-2)"/>
        </marker>
        <marker id="ahg" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--accent)"/>
        </marker>
      </defs>

      <rect class="zone" x="20" y="26" width="560" height="500" rx="14"/>
      <text class="zone-label" x="36" y="46">model.py · 330 行 · GPT 大楼（前向数据流自下而上）</text>
      <rect class="zone" x="610" y="26" width="290" height="240" rx="14"/>
      <text class="zone-label" x="626" y="46">train.py · 训练入口</text>
      <rect class="zone" x="610" y="294" width="290" height="232" rx="14"/>
      <text class="zone-label" x="626" y="314">sample.py · 生成入口</text>
      <rect class="zone" x="20" y="554" width="880" height="86" rx="14"/>
      <text class="zone-label" x="36" y="574">数据与配置 · 磁盘</text>

      ${n(40, 460, 240, 50, "输入 idx (B,T)", "整数 token id · 12×1024", "m2")}
      ${n(40, 388, 115, 50, "wte 词嵌入", "50304×768 查表", "m2")}
      ${n(170, 388, 115, 50, "wpe 位置嵌入", "1024×768 查表", "m2")}
      ${n(320, 388, 240, 50, "相加 + dropout", "x (B,T,768)", "m2")}

      ${n(40, 180, 520, 180, "", "", null)}
      <text class="zone-label" x="56" y="202">Block × 12（每层参数独立，形状保持）</text>
      ${n(56, 216, 120, 44, "ln_1", "LayerNorm", "m5")}
      ${n(196, 216, 160, 44, "Attention", "QKV·12头·因果掩码", "m5")}
      ${n(376, 216, 168, 44, "x = x + attn(...)", "残差汇入", "m2")}
      ${n(56, 296, 120, 44, "ln_2", "LayerNorm", "m5")}
      ${n(196, 296, 160, 44, "MLP", "768→3072→GELU→768", "m5")}
      ${n(376, 296, 168, 44, "x = x + mlp(...)", "残差汇入", "m2")}

      ${n(40, 116, 160, 44, "ln_f 最终归一", "LayerNorm", "m2")}
      ${n(230, 116, 180, 44, "lm_head 输出头", "768→50304 打分", "m2")}
      ${n(440, 116, 120, 44, "logits", "(B,T,50304)", "m2")}
      ${n(40, 62, 520, 34, "weight tying：wte.weight === lm_head.weight（同一块内存，省 38.6M 参数）", "", "m2")}

      ${n(630, 60, 250, 44, "get_batch", "memmap 随机窗口 · y=x右移", "m3")}
      ${n(630, 118, 250, 44, "while True 训练循环", "梯度累积40 · autocast bf16", "m7")}
      ${n(630, 176, 250, 44, "backward → clip → AdamW", "fused · 余弦lr · MFU", "m6")}
      ${n(630, 228, 250, 30, "DDP：torchrun N 进程 · NCCL all-reduce", "", "m7")}

      ${n(630, 328, 250, 44, "加载 ckpt / GPT-2 权重", "剥 _orig_mod. · Conv1D 转置", "m9")}
      ${n(630, 386, 250, 44, "generate 自回归循环", "裁剪→前向→温度→top-k→抽签", "m8")}
      ${n(630, 444, 250, 44, "decode 打印", "meta.pkl 字符级 / tiktoken BPE", "m8")}

      ${n(40, 588, 200, 40, "train.bin / val.bin", "uint16 裸流 · mmap", "m3")}
      ${n(270, 588, 150, 40, "meta.pkl", "vocab_size/stoi/itos", "m3")}
      ${n(450, 588, 160, 40, "ckpt.pt", "六键 checkpoint", "m3")}
      ${n(640, 588, 240, 40, "config/*.py + --key=value", "configurator exec 覆盖", "m4")}

      <path class="arrow hot" d="M160 460 V 444" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M280 413 H 314" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M440 388 V 366" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M176 238 H 190" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M356 238 H 370" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M176 318 H 190" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M356 318 H 370" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M460 296 V 266" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M120 180 V 166" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M200 138 H 224" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M410 138 H 434" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M755 104 V 112" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M755 162 V 170" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M630 140 C 590 140, 580 138, 566 138" marker-end="url(#ahg)"/>
      <text class="alabel" x="574" y="130">model(X,Y)</text>
      <path class="arrow hot" d="M755 372 V 380" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M755 430 V 438" marker-end="url(#ahg)"/>
      <path class="arrow hot" d="M630 408 C 590 408, 580 300, 566 260" marker-end="url(#ahg)"/>
      <text class="alabel" x="574" y="330">每 token 全量前向</text>
      <path class="arrow" d="M140 588 C 140 560, 700 560, 730 108" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="330" y="556">memmap 读取</text>
      <path class="arrow" d="M530 588 V 532" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="538" y="560">权重存取</text>
      <path class="arrow" d="M760 588 C 760 560, 760 300, 760 262" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="768" y="286">exec 覆盖 globals</text>
      <path class="arrow" d="M98 388 C 98 300, 60 120, 90 96" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="26" y="240" transform="rotate(-90 26 240)">共享权重</text>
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

      ${m.id === "m2" ? flowAnimHTML() + seqSVGForward() : ""}
      ${m.id === "m5" ? seqSVGAttn() : ""}
      ${m.id === "m7" ? seqSVGTrain() : ""}
      ${m.id === "m8" ? seqSVGGen() : ""}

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

  /* ---------------- 时序图 ---------------- */
  function seqSVGForward() {
    return `
    <h3 class="sec">时序图 <span class="sub">训练一步：train.py 与 model.py 的接力</span></h3>
    <div class="seq"><svg viewBox="0 0 860 300">
      ${["train.py 循环", "get_batch", "GPT.forward", "Block ×12", "lm_head + loss", "backward/AdamW"].map((a, i) => {
        const x = 70 + i * 145;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="280" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M70 55 H215" marker-end="url(#ahg)"/><text x="80" y="49">1 抽随机窗口 (memmap)</text>
      <path class="hot" d="M215 85 H70" marker-end="url(#ahg)"/><text x="80" y="79">X,Y (12,1024) pin_memory→GPU</text>
      <path class="hot" d="M70 115 H360" marker-end="url(#ahg)"/><text x="120" y="109">2-3 model(X,Y)：嵌入相加</text>
      <path class="hot" d="M360 145 H505" marker-end="url(#ahg)"/><text x="366" y="139">4-9 每层：LN→Attn→残差→LN→MLP→残差</text>
      <path class="hot" d="M505 175 H360" marker-end="url(#ahg)"/><text x="366" y="169">x (12,1024,768) 形状不变</text>
      <path class="hot" d="M360 205 H650" marker-end="url(#ahg)"/><text x="420" y="199">10-11 ln_f → lm_head → logits</text>
      <path class="hot" d="M650 235 H795" marker-end="url(#ahg)"/><text x="656" y="229">12 loss.backward()</text>
      <path class="hot" d="M795 265 H70" marker-end="url(#ahg)"/><text x="300" y="259">clip → scaler.step(AdamW) → zero_grad → 下一步（×600,000）</text>
    </svg></div>`;
  }

  function seqSVGAttn() {
    return `
    <h3 class="sec">注意力内部的形状之旅 <span class="sub">快慢路径在第 3-4 步分叉</span></h3>
    <div class="seq"><svg viewBox="0 0 860 260">
      ${["x (B,T,768)", "c_attn 投影", "split + 拆头", "打分/掩码/softmax", "聚合 + 合头"].map((a, i) => {
        const x = 85 + i * 172;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="240" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M85 55 H257" marker-end="url(#ahg)"/><text x="91" y="49">(B,T,768) → (B,T,2304) 一次 GEMM</text>
      <path class="hot" d="M257 85 H429" marker-end="url(#ahg)"/><text x="263" y="79">split 3 份 → view/transpose → (B,12,T,64)</text>
      <path class="hot" d="M429 115 H601" marker-end="url(#ahg)"/><text x="435" y="109">慢：q@k^T/8 → mask(-inf) → softmax</text>
      <path d="M429 145 H601" marker-end="url(#ah)"/><text x="435" y="139">快：SDPA(is_causal=True) 一个融合 kernel</text>
      <path class="hot" d="M601 175 H773" marker-end="url(#ahg)"/><text x="607" y="169">att@v → (B,12,T,64)</text>
      <path class="hot" d="M773 205 H85" marker-end="url(#ahg)"/><text x="300" y="199">transpose+contiguous+view → (B,T,768) → c_proj → dropout → 残差汇入</text>
    </svg></div>`;
  }

  function seqSVGTrain() {
    return `
    <h3 class="sec">梯度累积 + DDP 的一轮 <span class="sub">40 个 micro step 才结算一次（8 卡时每卡 5 个）</span></h3>
    <div class="seq"><svg viewBox="0 0 860 260">
      ${["lr 调度", "micro step 1..39", "micro step 40", "NCCL all-reduce", "clip + AdamW"].map((a, i) => {
        const x = 85 + i * 172;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="240" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M85 55 H257" marker-end="url(#ahg)"/><text x="91" y="49">get_lr(iter)：warmup→余弦→min_lr</text>
      <path class="hot" d="M257 85 H257" marker-end="url(#ahg)"/><text x="91" y="79">前向→loss/40→预取→backward（梯度累加，不同步）</text>
      <path class="hot" d="M257 115 H429" marker-end="url(#ahg)"/><text x="263" y="109">require_backward_grad_sync=True</text>
      <path class="hot" d="M429 145 H601" marker-end="url(#ahg)"/><text x="435" y="139">最后一步 backward 触发梯度平均</text>
      <path class="hot" d="M601 175 H773" marker-end="url(#ahg)"/><text x="607" y="169">unscale → clip 1.0 → step</text>
      <path class="hot" d="M773 205 H85" marker-end="url(#ahg)"/><text x="300" y="199">zero_grad(set_to_none) → iter++ → 每 2000 步 eval+存档</text>
    </svg></div>`;
  }

  function seqSVGGen() {
    return `
    <h3 class="sec">生成一个 token 的一轮 <span class="sub">重复 max_new_tokens 次，无 KV cache</span></h3>
    <div class="seq"><svg viewBox="0 0 860 260">
      ${["idx 序列", "裁剪上下文", "全量前向", "温度 + top-k", "softmax + 抽签"].map((a, i) => {
        const x = 85 + i * 172;
        return `<text class="actor" x="${x}" y="20" text-anchor="middle">${a}</text>
                <line x1="${x}" y1="30" x2="${x}" y2="240" stroke-dasharray="3 3"/>`;
      }).join("")}
      <path class="hot" d="M85 55 H257" marker-end="url(#ahg)"/><text x="91" y="49">len > block_size? 取最后 1024 个</text>
      <path class="hot" d="M257 85 H429" marker-end="url(#ahg)"/><text x="263" y="79">12 层全部重算（这就是慢的根源）</text>
      <path class="hot" d="M429 115 H601" marker-end="url(#ahg)"/><text x="435" y="109">logits[:,-1,:] / 0.8 → 前200名外置 -inf</text>
      <path class="hot" d="M601 145 H773" marker-end="url(#ahg)"/><text x="607" y="139">softmax → multinomial 抽 1 个</text>
      <path class="hot" d="M773 175 H85" marker-end="url(#ahg)"/><text x="300" y="169">torch.cat 拼回 idx → 下一轮（重读全文）</text>
      <path d="M85 205 H773" marker-end="url(#ah)"/><text x="300" y="199">循环结束 → decode(y[0]) → 打印一段样本</text>
    </svg></div>`;
  }

  /* ---------------- 12 步动画 ---------------- */
  function flowAnimHTML() {
    return `
    <h3 class="sec">分步动画 <span class="sub">${D.meta.stepCount} steps · 可单步 / 自动 / 切训练·推理路径</span></h3>
    <div class="anim" id="anim">
      <div class="anim-head">
        <div class="t">第 <b id="aCur">1</b> / ${D.meta.stepCount} 步 · <span id="aPhase">准备</span></div>
        <div class="seg" id="aPath">
          <button data-path="normal" class="on">训练完整路径</button>
          <button data-path="fast">推理关键路径</button>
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
      <p style="font-size:12px;color:var(--ink-3);margin:8px 0 0">「推理关键路径」= 只看有实质计算/状态变更的关键步（虚线圆点），跳过纯编排步骤。注意第 11 步的分叉：训练全序列算 logits + loss；推理只算最后位置，然后走采样接龙（第 12 步），第 2-12 步每生成一个 token 重复一轮。第 4-9 步（一个 Block 内部）实际重复 12 次。</p>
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

  /* ---------------- 数据结构浏览器 ---------------- */
  const st = { sel: 0, q: "" };
  function structList() {
    const out = [];
    out.push({
      name: "GPTConfig", loc: "model.py:109", kind: "dataclass",
      note: "模型的全部超参数（7 字段）。train.py 从全局变量组装 model_args 后构造它。",
      fields: D.gptconfig.map((f) => ({ name: f.name, type: f.type, line: f.line, comment: (f.default ? "默认 " + f.default : "") + (f.comment ? " · " + f.comment : "") })),
    });
    D.classes.filter((c) => c.name !== "GPTConfig").forEach((c) => {
      const members = D.initMembers[c.name] || [];
      out.push({
        name: c.name, loc: `model.py:${c.line}`, kind: "class",
        note: (c.doc || "") + ` · 方法：` + c.methods.map((m) => m.name).join(", "),
        fields: members.map((m) => ({ name: "self." + m.name, type: m.rhs, line: m.line, comment: m.comment || "" })),
      });
    });
    out.push({
      name: "ckpt.pt 键表", loc: "train.py:277", kind: "checkpoint",
      note: "torch.save 的六键字典。resume 全靠它：权重+优化器动量+结构参数+步数+最优loss+全量配置。",
      fields: D.checkpointKeys.map((k) => ({ name: k.key, type: k.value_expr, line: k.line, comment: "" })),
    });
    out.push({
      name: "meta.pkl 键表", loc: "data/shakespeare_char/prepare.py:55", kind: "dataset meta",
      note: "字符级数据集的词表元信息。train.py 读 vocab_size，sample.py 读 stoi/itos。BPE 数据集没有此文件。",
      fields: D.metaKeys.map((k) => ({ name: k.key, type: k.value_expr, line: k.line, comment: "" })),
    });
    return out;
  }
  const STRUCTS = structList();

  function renderStructs() {
    const host = $("#p10");
    host.innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">DATA STRUCTURES</div>
      <h2>GPTConfig + 5 个类的成员 + 2 张持久化键表</h2>
      <p>nanoGPT 没有 C 结构体，它的「数据结构」是 PyTorch 模块的成员张量和两个序列化字典。每个成员名、赋值表达式、行号都由 AST 脚本从源码解析，不是手抄。看 CausalSelfAttention 的成员就明白注意力需要什么家当；看 ckpt.pt 键表就明白续训需要恢复什么。</p>
    </div>
    <div class="split">
      <div class="tlist" id="sList"></div>
      <div>
        <div class="toolbar"><input type="search" id="sQ" placeholder="在成员名与表达式里搜索，例如 c_attn / wte / optimizer"></div>
        <div id="sBody"></div>
      </div>
    </div>
    <h3 class="sec">GPT-2 四档规格表 <span class="sub">from_pretrained 的 dict 字面量 · AST 解析</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>变体</th><th>n_layer</th><th>n_head</th><th>n_embd</th><th>参数量（注释）</th><th>行号</th></tr></thead>
      <tbody>${D.pretrainedVariants.map((v) =>
        `<tr><td><code>${esc(v.variant)}</code></td><td>${v.n_layer}</td><td>${v.n_head}</td><td>${v.n_embd}</td><td>${esc(v.params_comment || "")}</td><td>${refBadge("model.py:" + v.line)}</td></tr>`
      ).join("")}</tbody>
    </table></div>
    <div class="prose"><p>四档共同强制：vocab_size=50257、block_size=1024、bias=True（加载官方权重的硬约束，model.py:222-225）。只有 dropout 允许覆盖。</p></div>`;
    const list = $("#sList");
    list.innerHTML = STRUCTS.map((s, i) =>
      `<button data-i="${i}" class="${i === 0 ? "on" : ""}">${s.name}<small>${s.fields.length} 项 · ${s.kind}</small></button>`).join("");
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
    const rows = s.fields.filter((f) => !q || f.name.toLowerCase().includes(q) || String(f.type).toLowerCase().includes(q));
    const base = s.loc.split(":")[0];
    $("#sBody").innerHTML = `
      <div class="pcard">
        <div class="top"><span class="nm">${esc(s.kind)} ${esc(s.name)}</span><span class="cp">${refBadge(s.loc)}</span></div>
        ${s.note ? `<div class="x">${esc(s.note)}</div>` : ""}
      </div>
      <div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>成员 / 键</th><th>类型 / 赋值表达式</th><th>注释</th><th>行号</th></tr></thead>
        <tbody>${rows.map((f) =>
          `<tr><td><code>${esc(f.name)}</code></td><td style="font-family:var(--mono);font-size:11.8px">${esc(f.type)}</td><td style="font-size:12.2px;color:var(--ink-2)">${esc(f.comment || "")}</td><td>${refBadge(base + ":" + f.line)}</td></tr>`
        ).join("") || `<tr><td colspan="4"><div class="empty">没有匹配的成员</div></td></tr>`}</tbody>
      </table></div>
      <p style="font-size:12.4px;color:var(--ink-3)">共 ${s.fields.length} 项，按源码顺序。点行号复制路径。类的 forward 等方法行号见 12 节符号表。</p>`;
  }

  /* ---------------- 参数手册 ---------------- */
  const ps = { q: "", c: "all", trap: false, sort: "impact" };
  function renderParams() {
    const comps = ["all", ...new Set(D.params.map((p) => p.c))];
    $("#p11").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">PARAMETERS</div>
      <h2>${D.params.length} 个值得看的参数</h2>
      <p>按「影响大 / 常调 / 易误解」三个标准策展。默认值全部由脚本从源码 AST 解析（GPTConfig 字段 / train.py 与 sample.py 模块级变量），不手抄。全量 42 个 train.py 全局变量和 7 个配置文件的覆盖项在 12 节。</p>
    </div>

    <h3 class="sec">筛选标准 <span class="sub">为什么是这些，不是全部</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>标准</th><th>含义</th></tr></thead>
      <tbody>${D.criteria.map((c) => `<tr><td>${c.k}</td><td>${c.x}</td></tr>`).join("")}</tbody>
    </table></div>

    <div class="toolbar">
      <input type="search" id="pQ" placeholder="搜索参数名或说明，例如 lr / batch / dropout / top">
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
        ${p.comment ? `<div class="x" style="font-size:12px;color:var(--ink-3)">源码注释：${esc(p.comment)}</div>` : ""}
        <div class="scores">
          <span class="sc ${p.I === 3 ? "hi" : ""}">影响 ${p.I}/3</span>
          <span class="sc">常调 ${p.F}/3</span>
          ${p.T ? `<span class="sc trap">易误解</span>` : ""}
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
      <h2>train.py 全量 ${D.trainGlobals.length} 个全局变量 + 7 个配置文件 + 符号行号表</h2>
      <p>全部由 AST 脚本从 master ${esc(D.meta.commit)} 源码解析：模块级 Assign 的默认值表达式与行尾注释、config/*.py 的覆盖项、6 个类及其方法的行号。行号构建期校验。</p>
    </div>

    <h3 class="sec">train.py 全局变量全量 <span class="sub">含派生变量（tokens_per_iter / ctx 等）</span></h3>
    <div class="toolbar">
      <input type="search" id="fQ" placeholder="搜索变量，例如 lr / eval / dtype">
      <span class="cnt" id="fCnt"></span>
    </div>
    <div id="fBody"></div>

    <h3 class="sec">sample.py 全局变量 <span class="sub">${D.sampleGlobals.length} 个</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>变量</th><th>默认值表达式</th><th>注释</th><th>位置</th></tr></thead>
      <tbody>${D.sampleGlobals.map((g) => `<tr><td><code>${esc(g.name)}</code></td><td style="font-family:var(--mono);color:var(--ok);font-size:11.6px">${esc(g.default_expr)}</td><td style="font-size:12px;color:var(--ink-2)">${esc(g.comment || "")}</td><td>${refBadge("sample.py:" + g.line)}</td></tr>`).join("")}</tbody>
    </table></div>

    <h3 class="sec">7 个预设配置文件 <span class="sub">config/*.py 覆盖项 · AST 解析</span></h3>
    <div class="toolbar">
      <select id="cfgSel">${D.configFiles.map((c, i) => `<option value="${i}">${esc(c.file)}（${c.overrides.length} 项覆盖）</option>`).join("")}</select>
    </div>
    <div id="cfgBody"></div>

    <h3 class="sec">类与方法行号表 <span class="sub">model.py 6 个类 · AST 解析</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>类</th><th>行范围</th><th>方法</th><th>行号</th></tr></thead>
      <tbody>${D.classes.map((c) =>
        c.methods.map((m, i) => `<tr>${i === 0 ? `<td rowspan="${c.methods.length || 1}"><code>${esc(c.name)}</code></td><td rowspan="${c.methods.length || 1}">${c.line}-${c.end}</td>` : ""}<td><code>${esc(m.name)}</code></td><td>${refBadge("model.py:" + m.line)}</td></tr>`).join("") ||
        `<tr><td><code>${esc(c.name)}</code></td><td>${c.line}-${c.end}</td><td colspan="2">dataclass（无方法）</td></tr>`
      ).join("")}</tbody>
    </table></div>

    <h3 class="sec">仓库文件清单 <span class="sub">${D.meta.pyFiles} 个 Python 文件 · ${D.meta.pyLines} 行</span></h3>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>文件</th><th>行数</th></tr></thead>
      <tbody>${D.pyFiles.map((f) => `<tr><td><code>${esc(f.path)}</code></td><td style="font-family:var(--mono)">${f.lines}</td></tr>`).join("")}</tbody>
    </table></div>`;
    $("#fQ").oninput = () => drawGlobals();
    $("#cfgSel").onchange = () => drawCfg();
    drawGlobals(); drawCfg();
  }

  function drawGlobals() {
    const q = $("#fQ").value.trim().toLowerCase();
    const list = D.trainGlobals.filter((g) => !q || (g.name + g.default_expr + (g.comment || "")).toLowerCase().includes(q));
    $("#fCnt").textContent = `${list.length} / ${D.trainGlobals.length}`;
    $("#fBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>变量</th><th>默认值表达式</th><th>注释</th><th>位置</th></tr></thead>
      <tbody>${list.map((g) => `<tr><td><code>${esc(g.name)}</code></td><td style="font-family:var(--mono);color:var(--ok);font-size:11.6px">${esc(g.default_expr)}</td><td style="font-size:12px;color:var(--ink-2)">${esc(g.comment || "")}</td><td>${refBadge("train.py:" + g.line)}</td></tr>`).join("") || `<tr><td colspan="4"><div class="empty">没有匹配</div></td></tr>`}</tbody>
    </table></div>`;
  }

  function drawCfg() {
    const c = D.configFiles[+$("#cfgSel").value];
    $("#cfgBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>覆盖项</th><th>值</th><th>注释</th><th>位置</th></tr></thead>
      <tbody>${c.overrides.map((o) => `<tr><td><code>${esc(o.name)}</code></td><td style="font-family:var(--mono);color:var(--ok);font-size:11.6px">${esc(o.value)}</td><td style="font-size:12px;color:var(--ink-2)">${esc(o.comment || "")}</td><td>${refBadge(c.file + ":" + o.line)}</td></tr>`).join("")}</tbody>
    </table></div>`;
  }

  /* ---------------- 术语表 ---------------- */
  function renderGlossary() {
    $("#p13").innerHTML = `
    <div class="hero">
      <div style="font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700">GLOSSARY</div>
      <h2>术语表：先把词对上，再谈机制</h2>
      <p>统一「英文 → 中文 → 一句话解释」，正文用的都是这套。特别注意：多头是 reshape 不是多模块、位置嵌入是可学习表、nanoGPT 没有 KV cache、temperature=0 会崩、AMP 权重主副本是 fp32。</p>
    </div>
    <div class="toolbar"><input type="search" id="glQ" placeholder="搜索术语，例如 attention / 掩码 / 采样 / DDP"></div>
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
      <p>全部「结论级」说法都在下面，可逐条去核。标「推断」的由代码结构推出但源码未明说；没找到证据的不编。</p>
    </div>
    <div class="cards">
      <div class="card"><div class="n" style="color:var(--ok)">${count("源码支撑")}</div><div class="l">源码支撑</div><div class="d">能指到具体代码行为</div></div>
      <div class="card"><div class="n" style="color:var(--accent)">${count("注释说明")}</div><div class="l">注释说明</div><div class="d">作者写在注释里的意图（引原话）</div></div>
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
        <li><code>tools/scan.py</code>：AST + 正则解析源码产出 <code>data/facts.json</code> —— GPTConfig 7 字段、42 个 train 全局变量、94 个源码锚点、5 个类的 __init__ 成员表、checkpoint/meta 键表、GPT-2 四档规格表、7 个配置文件覆盖项、15 个文件行数统计。</li>
        <li><code>tools/refs.py</code>：引用校验层。A() 要求锚点在扫描结果里；L() 读真实文件确认该行包含预期文本；TD()/SD()/GC() 要求默认值存在。</li>
        <li><code>tools/build_data.py</code>：人工讲解 + 脚本事实装配成 <code>assets/data.js</code>；任一引用对不上，构建直接失败（本次构建修正了 8 处行号漂移后才通过）。</li>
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