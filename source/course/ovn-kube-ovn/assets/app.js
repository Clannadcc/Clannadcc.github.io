/* ============================================================
   三层云原生网络（OVS → OVN → Kube-OVN）· 渲染与交互
   数据全部来自 assets/data.js（由 tools/build_net.py 生成）
   ============================================================ */
(function () {
  const D = window.NET;
  if (!D) {
    document.body.innerHTML =
      '<div style="padding:40px;font-family:monospace;color:#c00">' +
      'data.js 未加载。请先在站点根目录运行 python3 tools/build_net.py</div>';
    return;
  }

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const esc = (s) =>
    String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  // 仓库键 -> 展示名。侧栏、参数卡片、结构体列表三处都要用，
  // 放在最前面声明，免得 buildNav（boot 里第一个跑的）引用到后面才初始化的 const。
  const REPO_LABEL = { ovs: "OVS", ovn: "OVN", "kube-ovn": "Kube-OVN" };

  /* ---------------- 行内格式化 ----------------
     正文用反引号标代码、用 ** 标重点（net_content 里 211 处反引号、3 处双星号）。
     必须先按反引号切段：`<rate>` 这类占位符就在反引号里，
     若先全局转义再替换，代码段里的尖括号会变成 &lt; 而代码段外的正常 HTML 反而被吃掉。 */
  const fmt = (s) => {
    if (s == null) return "";
    return String(s)
      .split("`")
      .map((part, i) => {
        if (i % 2 === 1) return "<code>" + esc(part) + "</code>";
        return part
          .split("**")
          .map((p, j) => (j % 2 === 1 ? "<b>" + esc(p) + "</b>" : esc(p)))
          .join("");
      })
      .join("");
  };

  /* ---------------- 引用徽标 ----------------
     net 的 loc 是 `repo:path:line`，比 KubeVirt 多一段仓库名。
     三个仓库里有同名文件（都有 lib/、都有 README），所以仓库名必须显示出来，
     否则读者拿着徽标去 grep 会找错仓库。路径仍然只显示最后两段，太长没法读。 */
  function refBadge(loc) {
    if (!loc) return "";
    const i = loc.lastIndexOf(":");
    const line = i > 0 ? loc.slice(i + 1) : "";
    const head = i > 0 ? loc.slice(0, i) : loc;
    const ci = head.indexOf(":");
    const repo = ci > 0 ? head.slice(0, ci) : "";
    const p = ci > 0 ? head.slice(ci + 1) : head;
    const short = p.split("/").slice(-2).join("/");
    const label = (repo ? repo + " · " : "") + short + (line ? ":" + line : "");
    return `<a class="ref" href="javascript:void(0)" data-full="${esc(loc)}" title="${esc(loc)}（点击复制）">${esc(label)}</a>`;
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

  /* ---------------- 侧栏与路由 ---------------- */
  function buildNav() {
    $("#nav").innerHTML = D.sections
      .map((s) => {
        const g = s.group ? `<div class="nav-group">${s.group}</div>` : "";
        return `${g}<a href="#${s.id}" data-id="${s.id}"><span class="idx">${s.idx}</span>${s.nav}</a>`;
      })
      .join("");
    // 侧栏版本号从数据里取，不写在 index.html 里——仓库一更新就会与正文 commit 不符。
    const v = $("#ver");
    if (v) {
      v.textContent = ["ovs", "ovn", "kube-ovn"]
        .map((k) => `${REPO_LABEL[k]} ${D.meta.repos[k].version}`)
        .join(" · ");
    }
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
    const saved = localStorage.getItem("net-theme");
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
      localStorage.setItem("net-theme", next);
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
    const fmtN = (n) => n.toLocaleString("en-US");
    const totalFiles = Object.values(m.overall).reduce((a, x) => a + x.files, 0);
    const totalLines = Object.values(m.overall).reduce((a, x) => a + x.lines, 0);
    const repoLine = ["ovs", "ovn", "kube-ovn"]
      .map((k) => `${k} ${m.repos[k].version} @ ${m.repos[k].head}`)
      .join(" · ");

    $("#p0").innerHTML = `
    <div class="hero">
      <div class="kicker">networking · 源码导读 · 三层递进</div>
      <h2>同一件事，三层各做一遍，<br>放在一起才看得出「为什么要分层」</h2>
      <p>这份讲义面向「会 C 与 Linux 命令行、能读 Go、但没系统读过 OVS / OVN / Kube-OVN」的读者。
         九个模块，每一节都按 <b>数据面 OVS → 控制面 OVN → 编排面 Kube-OVN</b> 的顺序讲同一件事，
         不要求你改源码，只要求读完能回答：包在哪一层被决定去向、在哪一层被真正转发、卡住了该看哪个进程。</p>
      <div class="meta-row">
        <span class="pill"><b>${fmtN(totalFiles)}</b> 个源文件</span>
        <span class="pill"><b>${fmtN(totalLines)}</b> 行代码</span>
        <span class="pill">九模块</span>
        <span class="pill">主流程 <b>${m.counts.steps}</b> 段</span>
        <span class="pill"><b>${m.counts.crds}</b> 个 CRD</span>
      </div>
    </div>

    <h3 class="sec">全景图 <span class="sub">点任意方块，跳到讲它的那一节</span></h3>
    <div class="arch-wrap">${archSVG()}</div>
    <p class="arch-tip">自上而下就是三层：编排面决定「谁进网、拿什么地址」，控制面决定「这个包该不该过、往哪过」，
       数据面只管「按表转发」。<b>蓝色实线</b>是写路径（意图一路往下落），<b>虚线</b>是读/订阅方向。</p>
    <p class="scroll-hint">← 图可左右滑动 →</p>

    <div class="cards">
      <div class="card"><div class="n">3</div><div class="l">个仓库</div>
        <div class="d">OVS 4.0.90 / OVN 26.09.90 / Kube-OVN v1.18.0。三层各是一个独立代码库、独立发版节奏。</div></div>
      <div class="card"><div class="n">${m.counts.steps}</div><div class="l">段主流程</div>
        <div class="d">从 kubelet 调 CNI 到包真的出去，三层各做了一步。每段的路径与行号在构建时回读确认。</div></div>
      <div class="card"><div class="n">${m.counts.structs}</div><div class="l">个结构体</div>
        <div class="d">从 upcall 线程数组到 CNIPlan，全是排障时要读的字段，字段名与行号由脚本解析。</div></div>
      <div class="card"><div class="n">${m.counts.ovsOtherConfig + m.counts.ovnOptions + m.counts.kubeovnFlags}</div><div class="l">个可调项</div>
        <div class="d">OVS 的 other_config ${m.counts.ovsOtherConfig} 个、OVN 命令行 ${m.counts.ovnOptions} 个、Kube-OVN flag ${m.counts.kubeovnFlags} 个，全部脚本抓取。</div></div>
    </div>

    <h3 class="sec">三种可信度，全文都标了</h3>
    <div class="legend">
      <span><span class="badge b-src">源码明确</span> 代码里能直接读到的行为</span>
      <span><span class="badge b-cmt">注释原话</span> 作者写在注释里的意图</span>
      <span><span class="badge b-inf">推断</span> 由结构推出，源码没明说</span>
      <span><span class="badge b-unk">未确认</span> 没找到，不编</span>
    </div>
    <div class="prose">
      <p>每条引用后面跟着一个蓝色小徽标，形如 <code>ovs · bridge.c:117</code>。
         仓库名一定要带上：三个仓库里都有 <code>lib/</code>、都有 README，不标仓库名会 grep 错地方。
         点一下复制完整路径，方便直接 <code>sed -n '117p'</code> 去看。</p>
      <p>这些行号不是手抄的：<code>tools/scan_net.py</code> 扫源码生成结构性事实，
         <code>tools/build_net.py</code> 在装配时逐条回读文件确认该行确实存在，
         <b>对不上就构建失败、不出页面</b>。第 13 节的自检清单列出了哪些结论有源码撑、哪些是我推的。</p>
      <p><b>关于「为什么每节都要讲三层」</b>：分层不是为了凑篇幅。同一件事在三层的做法完全不同——
         比如限速，OVS 用 policing 与 htb 队列，OVN 用 meter，Kube-OVN 只写 OVS 的表而不碰 OVN 的 QoS；
         只看一层就会得出「Kube-OVN 的限速就是 OVS 的限速」这种对了一半的结论。</p>
    </div>

    <h3 class="sec">建议的读法</h3>
    <div class="prose">
      <ul>
        <li><b>第一遍（约 40 分钟）</b>：看完这页的图，走一遍 02 节的 ${m.counts.steps} 段动画。
            不要停，不要点引用。目标是建立「谁先后、谁在等谁」的时间感。</li>
        <li><b>第二遍（按需）</b>：遇到问题回来查。Pod 起不来 → 02 的 CNI 段 + 03；
            起来了但 ping 不通 → 05 + 06；被限速卡住 → 07；想改配置不知改哪 → 03 + 08。</li>
        <li><b>第三遍（动手前）</b>：打开 11 节参数手册，按「易误解」筛一遍。
            线上事故里相当一部分是参数理解错了——比如名字里带 rate 的单位是 bit/ms 而不是 bit/s。</li>
      </ul>
    </div>

    <div class="pager" id="pager"></div>
    <div class="footer">
      数据来源：本地三个仓库 —— ${esc(repoLine)}。<br>
      生成脚本见 <code>tools/</code>：<code>scan_net.py</code>（事实采集）、
      <code>net_refs.py</code>（引用解析）、<code>net_content.py</code>（人工撰写）、
      <code>build_net.py</code>（装配 + 校验）。行号随 commit 漂移，符号名与文件路径相对稳定。
    </div>`;

    drawPager("pager", "p0");
  }

  /* ---------------- 三层全景图 ---------------- */
  function archSVG() {
    const n = (x, y, w, h, label, sub, mod) => `
      <g class="node" data-m="${mod}" data-name="${esc(label)}">
        <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="9"/>
        <text x="${x + w / 2}" y="${y + (sub ? h / 2 - 2 : h / 2 + 5)}" text-anchor="middle">${esc(label)}</text>
        ${sub ? `<text class="sub" x="${x + w / 2}" y="${y + h / 2 + 14}" text-anchor="middle">${esc(sub)}</text>` : ""}
      </g>`;
    const zone = (y, h, label, right) => `
      <rect class="zone" x="24" y="${y}" width="892" height="${h}" rx="14"/>
      <text class="zone-label" x="40" y="${y + 20}">${label}</text>
      ${right ? `<text class="zone-label" x="900" y="${y + 20}" text-anchor="end">${right}</text>` : ""}`;

    return `
    <svg class="arch" viewBox="0 0 940 700" role="img" aria-label="OVS / OVN / Kube-OVN 三层全景架构图">
      <defs>
        <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--line-2)"/>
        </marker>
        <marker id="ahb" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--accent)"/>
        </marker>
      </defs>

      ${zone(18, 78, "k8s · 集群状态", "唯一真相")}
      ${n(44, 38, 250, 44, "kube-apiserver", "Pod / Subnet / VPC 对象", "m4")}
      ${n(320, 38, 250, 44, "etcd", "经 apiserver 读写", "m3")}

      ${zone(122, 160, "编排面 · Kube-OVN", "谁进网、拿哪个地址")}
      ${n(44, 166, 206, 64, "kube-ovn-controller", "IPAM · 写 annotation · 写 NB", "m2")}
      ${n(280, 166, 206, 64, "kube-ovn-cni daemon", "算 CNIPlan · 每节点一个", "m2")}
      ${n(516, 166, 176, 64, "CNI 插件", "只执行 plan", "m2")}
      ${n(722, 166, 176, 64, "kubectl-ko", "exec 进容器跑 nbctl", "m8")}

      ${zone(312, 176, "控制面 · OVN", "这个包该不该过、往哪过")}
      ${n(44, 368, 160, 64, "NB", "意图 · 39 表 252 列", "m3")}
      ${n(234, 368, 170, 64, "ovn-northd", "编译成 Logical_Flow", "m5")}
      ${n(434, 368, 160, 64, "SB", "编译结果 · 39 表 223 列", "m3")}
      ${n(624, 368, 274, 64, "ovn-controller", "翻成 OpenFlow · 建 Geneve 隧道", "m5")}

      ${zone(518, 164, "数据面 · OVS", "按表转发，不思考")}
      ${n(44, 574, 180, 64, "ovsdb-server", "存配置 · 19 表 190 列", "m3")}
      ${n(254, 574, 190, 64, "ovs-vswitchd", "算 OpenFlow 语义 · 管 upcall", "m1")}
      ${n(474, 574, 180, 64, "datapath", "内核流表 / dpif-netdev", "m6")}
      ${n(684, 574, 214, 64, "网卡 / 隧道", "Geneve 出对端主机", "m6")}

      <!-- 编排面内部：插件向 daemon 要 plan -->
      <path class="arrow" d="M516 198 H492" marker-end="url(#ah)"/>
      <text class="alabel" x="468" y="190">Add</text>
      <!-- controller 写 NB -->
      <path class="arrow hot" d="M147 230 V 362" marker-end="url(#ahb)"/>
      <text class="alabel" x="154" y="300">写 LSP / ACL / NAT</text>
      <!-- daemon 等 controller 的 annotation -->
      <path class="arrow" d="M250 230 V 244 H 200 V 236" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="206" y="262">等 annotation</text>
      <!-- 插件往 OVS 加端口 -->
      <path class="arrow hot" d="M604 230 V 500 H 344 V 568" marker-end="url(#ahb)"/>
      <text class="alabel" x="440" y="492">add-port 写 OVSDB</text>

      <!-- NB → northd → SB -->
      <path class="arrow" d="M204 400 H 228" marker-end="url(#ah)"/>
      <path class="arrow hot" d="M404 400 H 428" marker-end="url(#ahb)"/>
      <text class="alabel" x="372" y="392">编译</text>
      <!-- SB → controller -->
      <path class="arrow" d="M594 400 H 618" marker-end="url(#ah)"/>
      <text class="alabel" x="596" y="392">订阅</text>

      <!-- controller → vswitchd（OpenFlow）与 → ovsdb-server -->
      <path class="arrow hot" d="M700 432 V 500 H 349 V 568" marker-end="url(#ahb)"/>
      <text class="alabel" x="530" y="492">OpenFlow FlowMod</text>
      <path class="arrow" d="M760 432 V 508 H 134 V 568" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="136" y="500">写 tunnel / iface</text>

      <!-- vswitchd → datapath → 网卡 -->
      <path class="arrow hot" d="M444 606 H 468" marker-end="url(#ahb)"/>
      <path class="arrow" d="M654 606 H 678" marker-end="url(#ah)"/>
      <text class="alabel" x="646" y="598">收发</text>
      <!-- upcall 回程 -->
      <path class="arrow" d="M512 574 V 552 H 380 V 574" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="430" y="546">首包 upcall</text>

      <!-- apiserver → controller -->
      <path class="arrow" d="M169 82 V 160" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="176" y="112">watch Pod</text>
      <path class="arrow" d="M383 82 V 100 H 600 V 160" marker-end="url(#ah)" stroke-dasharray="4 3"/>
      <text class="alabel" x="606" y="112">watch CRD</text>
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
  function qaHTML(list) {
    // qa 的键是 q/a，不能走 block()：block() 只认 p/h/ul/note。
    // KubeVirt 那套把块类型标记和文本一起塞进 {t, x} 两个键，
    // 键名与标记撞车，block() 匹配不到任何 case，整段渲染成空 div。
    return list
      .map((it) => `<h4 class="mini">${fmt(it.q)}</h4>${it.a.map((p) => `<p>${fmt(p)}</p>`).join("")}`)
      .join("");
  }

  function renderModules() {
    D.modules.forEach((m) => {
      const host = document.getElementById(m.id);
      if (!host) return;
      const vol = D.meta.volume;
      const volLine = ["ovs", "ovn", "kube-ovn"]
        .map((r) => `${r} ${(vol[r][m.id] || {}).lines || 0}`)
        .join(" · ");

      host.innerHTML = `
      <div class="hero">
        <div class="kicker">${m.id.toUpperCase()} · ${esc(m.tag)}</div>
        <h2>${fmt(m.title)}</h2>
        <p>${fmt(m.lead)}</p>
        <div class="meta-row">
          <span class="pill">本节涉及代码（行）<b>${esc(volLine)}</b></span>
        </div>
      </div>

      <div class="analogy"><div class="k">生活化类比</div><p>${fmt(m.analogy)}</p></div>
      <div class="lead-box"><div class="k">技术定义</div><p>${fmt(m.def)}</p></div>

      <h3 class="sec">作用是什么 <span class="sub">why it exists</span></h3>
      <div class="prose">${qaHTML(m.purpose)}</div>

      ${m.id === "m2" ? flowAnimHTML() : ""}

      <h3 class="sec">关键文件与函数 <span class="sub">where to read</span></h3>
      <ul class="files">
        ${m.files.map((f) => `<li>${refBadge(f.loc)}<span class="w">${fmt(f.what)}</span></li>`).join("")}
      </ul>

      <h3 class="sec">关键参数与默认值 <span class="sub">what to tune</span></h3>
      <div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>参数</th><th>默认值</th><th>为什么重要</th><th>来源</th></tr></thead>
        <tbody>${m.params
          .map(
            (p) => `<tr>
              <td><code>${esc(p.name)}</code></td>
              <td><code style="color:var(--ok)">${esc(p.default)}</code></td>
              <td>${fmt(p.note)}</td>
              <td>${refBadge(p.loc)}</td></tr>`
          )
          .join("")}</tbody>
      </table></div>

      <h3 class="sec">调用链 / 数据流 <span class="sub">in → process → out</span></h3>
      <div class="prose"><ul>${m.flow.map((f, i) => `<li><b>${i + 1}.</b> ${fmt(f)}</li>`).join("")}</ul></div>

      <h3 class="sec">为什么这样设计 <span class="sub">motivation</span></h3>
      <div class="prose">${qaHTML(m.why)}</div>

      <h3 class="sec">常见误区 <span class="sub">common traps</span></h3>
      <div class="pit">
        ${m.pitfalls
          .map(
            (p) => `<div class="row">
              <div class="wrong"><span class="lab">误区</span>${fmt(p.wrong)}</div>
              <div class="right"><span class="lab">实际</span>${fmt(p.right)}${p.loc ? "<br>" + refBadge(p.loc) : ""}</div>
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
    const fastN = D.steps.filter((s) => s.fast).length;
    return `
    <h3 class="sec">分步动画 <span class="sub">${n} 段 · 单步 / 自动 / 快慢路径</span></h3>
    <div class="anim" id="anim">
      <div class="anim-head">
        <div class="t">第 <b id="aCur">1</b> / ${n} 段 · <span id="aPhase">触发</span></div>
        <div class="seg" id="aPath">
          <button data-path="normal" class="on">全流程 ${n} 段</button>
          <button data-path="fast">只留快路径 ${fastN} 段</button>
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
      前 ${n - fastN} 段是「Pod 刚创建」的一次性流程：建网卡、分配地址、写 NB、编译流表、下发 OpenFlow。
      最后 ${fastN} 段是<b>包已经在跑</b>时的稳态：datapath 直接命中流表不再上送，跨主机走 Geneve 隧道。
      日常排障看的其实是后 ${fastN} 段——「流表装没装上」比「Pod 怎么起来的」更常出问题。</div>`;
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
      if (!s) return;
      const skipNote =
        this.path === "fast" && !s.fast
          ? `<div class="note warn" style="margin:10px 0 0"><span class="tag">注意</span>快路径不经过这一步。</div>`
          : "";

      $("#aCard").innerHTML = `
        <div class="h">
          <span class="no">${s.n}</span>
          <span class="actor">${esc(s.actor)}</span>
          ${s.fast ? `<span class="fast-tag">稳态也走</span>` : ""}
          <h5>${esc(s.title)}</h5>
        </div>
        <div class="io">${fmt(s.io)}</div>
        <div class="why">${fmt(s.why)}</div>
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
    const totalFields = D.structs.reduce((a, s) => a + s.fields.length, 0);
    const cFields = D.structs.filter((s) => s.lang === "c").reduce((a, s) => a + s.fields.length, 0);
    const goFields = D.structs.filter((s) => s.lang === "go").reduce((a, s) => a + s.fields.length, 0);

    host.innerHTML = `
    <div class="hero">
      <div class="kicker">DATA STRUCTURES</div>
      <h2>${D.structs.length} 个结构体，装下三层各自的「状态」</h2>
      <p>这里不列全部字段，只列与「线程怎么分」「流表怎么存」「排障看哪个计数」直接相关的。
         C 侧 ${cFields} 个字段、Go 侧 ${goFields} 个字段，合计 ${totalFields} 个，
         字段名与行号由 <code>scan_net.py</code> 从源码解析，不是手抄。</p>
      <div class="meta-row">
        <span class="pill">OVS <b>${D.structs.filter((s) => s.repo === "ovs").length}</b> 个</span>
        <span class="pill">OVN <b>${D.structs.filter((s) => s.repo === "ovn").length}</b> 个</span>
        <span class="pill">Kube-OVN <b>${D.structs.filter((s) => s.repo === "kube-ovn").length}</b> 个</span>
      </div>
    </div>
    <div class="split">
      <div class="tlist" id="sList"></div>
      <div>
        <div class="toolbar">
          <input type="search" id="sQ" placeholder="在字段名与类型里搜索，例如 handler / flow / plan / netns">
        </div>
        <div id="sBody"></div>
      </div>
    </div>`;

    $("#sList").innerHTML = D.structs
      .map(
        (s, i) => `<button data-i="${i}" class="${i === 0 ? "on" : ""}">${esc(s.name)}
          <small>${REPO_LABEL[s.repo] || s.repo} · ${s.fields.length} 个字段</small></button>`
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
      (f) => !q || f.name.toLowerCase().includes(q) || f.type.toLowerCase().includes(q)
    );
    $("#sBody").innerHTML = `
      <div class="pcard">
        <div class="top">
          <span class="nm">${s.lang === "go" ? "type" : "struct"} ${esc(s.name)}</span>
          <span class="dv">${REPO_LABEL[s.repo] || s.repo}</span>
          <span class="cp">${refBadge(s.loc)}</span>
        </div>
        <div class="x">${fmt(s.note)}</div>
      </div>
      <div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>字段</th><th>类型</th><th>行号</th></tr></thead>
        <tbody>${
          rows
            .map(
              (f) => `<tr>
                <td><code>${esc(f.name)}</code></td>
                <td style="font-family:var(--mono);font-size:11.6px">${esc(f.type)}</td>
                <td>${refBadge(f.loc)}</td></tr>`
            )
            .join("") || `<tr><td colspan="3"><div class="empty">没有匹配的字段</div></td></tr>`
        }</tbody>
      </table></div>
      <p style="font-size:12.2px;color:var(--ink-3)">
        展示 ${rows.length} / ${s.fields.length} 个字段，按源码顺序。点行号复制路径。
        ${s.skipped ? `另有 ${s.skipped} 个字段被脚本跳过（函数指针或内嵌匿名结构，类型无法单行解析）。` : ""}
      </p>`;
  }

  /* ---------------- 参数手册 ---------------- */
  const ps = { q: "", m: "all", repo: "all", hitOnly: false };

  function renderParams() {
    const host = $("#p11");
    if (!host) return;
    const R = D.registries;
    const hitN = D.curated.filter((p) => p.hit).length;

    host.innerHTML = `
    <div class="hero">
      <div class="kicker">PARAMETERS</div>
      <h2>${D.curated.length} 个值得看的参数，和 ${R.ovsOtherConfig.length + R.ovnOptions.length + R.kubeovnFlags.length} 个能查的</h2>
      <p>上面是策展表：九个模块正文里手写的那 ${D.curated.length} 条，按「影响大 / 常调 / 易误解」三条标准筛出来的。
         下面是全量表：脚本把三张注册表全抓了下来，含默认值原表达式。</p>
    </div>

    <h3 class="sec">筛选标准 <span class="sub">为什么是这些，不是全部</span></h3>
    <div class="prose"><p>三层加起来可调的项有几百个，但生产上真正会动的不到两成。筛选用三条标准：</p></div>
    <div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>标准</th><th>含义</th></tr></thead>
      <tbody>${D.criteria.map((c) => `<tr><td><b>${esc(c.k)}</b></td><td>${fmt(c.x)}</td></tr>`).join("")}</tbody>
    </table></div>
    <div class="prose">
      <p>被排除的典型：纯路径类（只影响装在哪）、只影响日志前缀的、以及只在特定集成场景才用到的。
         它们的共同点是：改了不出事，但也解决不了问题。</p>
      <p><b>关于「命中注册表」这个标记</b>：策展表里有 ${hitN} 条能在脚本抓到的注册表里按名字找到，
         另外 ${D.curated.length - hitN} 条找不到——这不是错误。后者大多<b>根本不是 flag</b>：
         它们是 manpage 里的选项、<code>configure.ac</code> 里的编译开关、
         Chassis <code>external_ids</code> 里的键、<code>vswitch.xml</code> 里的 Port 列
         （<code>ingress_policing_rate</code> 这类）。区分这两类很重要：
         前者改配置文件或命令行，后者改数据库或重新编译。</p>
    </div>

    <div class="toolbar">
      <input type="search" id="pQ" placeholder="搜索参数名或说明，例如 thread / cache / rate / timeout">
      <select id="pM"><option value="all">全部模块</option>${D.modules
        .map((m) => `<option value="${m.id}">${m.id.toUpperCase()} ${esc(m.nav)}</option>`)
        .join("")}</select>
      <select id="pR">
        <option value="all">全部三层</option>
        <option value="ovs">OVS</option>
        <option value="ovn">OVN</option>
        <option value="kube-ovn">Kube-OVN</option>
      </select>
      <span class="cnt" id="pCnt"></span>
    </div>
    <div class="chips">
      <span class="chip" id="pHit">只看注册表里有的（${hitN}）</span>
    </div>
    <div id="pBody"></div>

    <h3 class="sec">全量注册表 <span class="sub">脚本抓取 · 逐条核过行号</span></h3>
    <div class="seg" id="fTab" style="margin-bottom:10px">
      <button data-tab="ovsOtherConfig" class="on">OVS other_config ${R.ovsOtherConfig.length}</button>
      <button data-tab="ovnOptions">OVN 命令行选项 ${R.ovnOptions.length}</button>
      <button data-tab="kubeovnFlags">Kube-OVN flag ${R.kubeovnFlags.length}</button>
    </div>
    <div class="toolbar">
      <input type="search" id="fQ" placeholder="搜索名字，例如 thread / cache / addr">
      <select id="fC"><option value="all">全部组件</option></select>
      <span class="cnt" id="fCnt"></span>
    </div>
    <div id="fBody"></div>

    <div class="note warn"><span class="tag">注意</span>
      <code>ovsOtherConfig</code> 里有重名键：<code>max-rate</code> 在 Interface / Port / Queue 三处各出现一次，
      <code>min-rate</code>、<code>dscp</code>、<code>hw-offload-priority</code> 各出现两次。
      它们<b>不是重复项</b>，是不同表里的同名列——改之前先确认改的是哪张表。
      默认值一栏为空表示 <code>vswitch.xml</code> 的描述文本里没写「default is …」，不代表没有默认值。</div>`;

    $("#pQ").oninput = (e) => {
      ps.q = e.target.value.trim().toLowerCase();
      drawParams();
    };
    $("#pM").onchange = (e) => {
      ps.m = e.target.value;
      drawParams();
    };
    $("#pR").onchange = (e) => {
      ps.repo = e.target.value;
      drawParams();
    };
    $("#pHit").onclick = () => {
      ps.hitOnly = !ps.hitOnly;
      $("#pHit").classList.toggle("on", ps.hitOnly);
      drawParams();
    };

    let tab = "ovsOtherConfig";
    const fillComps = () => {
      const comps = [...new Set(R[tab].map((f) => f.c).filter(Boolean))];
      $("#fC").innerHTML =
        `<option value="all">全部组件</option>` +
        comps.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
      $("#fC").value = "all";
    };
    const redrawFlags = () => drawFlags(tab, $("#fQ").value.trim().toLowerCase(), $("#fC").value);
    fillComps();
    $("#fQ").oninput = redrawFlags;
    $("#fC").onchange = redrawFlags;
    $("#fTab").onclick = (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      $$("#fTab button").forEach((x) => x.classList.toggle("on", x === b));
      tab = b.dataset.tab;
      fillComps();
      redrawFlags();
    };

    drawParams();
    redrawFlags();
  }

  function drawParams() {
    const list = D.curated.filter((p) => {
      if (ps.m !== "all" && p.m !== ps.m) return false;
      if (ps.repo !== "all" && p.repo !== ps.repo) return false;
      if (ps.hitOnly && !p.hit) return false;
      if (ps.q) {
        const hay = (p.n + p.x + p.d + p.m + p.repo).toLowerCase();
        if (!hay.includes(ps.q)) return false;
      }
      return true;
    });

    $("#pCnt").textContent = `${list.length} / ${D.curated.length}`;
    $("#pBody").innerHTML =
      list
        .map((p) => {
          const tag = p.hit
            ? `<span class="sc hi">注册表内</span>`
            : `<span class="sc trap">文档 / 编译期 / external_ids</span>`;
          return `<div class="pcard">
        <div class="top">
          <span class="nm">${esc(p.n)}</span>
          <span class="dv">${esc(p.d)}</span>
          <span class="cp">${REPO_LABEL[p.repo] || p.repo} · ${p.m.toUpperCase()}</span>
        </div>
        <div class="x">${fmt(p.x)}</div>
        <div class="scores">
          ${tag}
          <span style="flex:1"></span>
          ${refBadge(p.loc)}
        </div>
      </div>`;
        })
        .join("") || `<div class="empty">没有符合条件的参数</div>`;
  }

  function drawFlags(tab, q, c) {
    const all = D.registries[tab];
    const list = all.filter((f) => (c === "all" || f.c === c) && (!q || f.n.toLowerCase().includes(q)));
    $("#fCnt").textContent = `${list.length} / ${all.length}`;

    let head, row;
    if (tab === "ovsOtherConfig") {
      head = `<tr><th>键</th><th>默认值（文档原文）</th><th>说明</th><th>定义位置</th></tr>`;
      row = (f) => `<tr>
        <td><code>${esc(f.n)}</code></td>
        <td style="font-family:var(--mono);font-size:11.4px;color:var(--ok)">${esc(f.d || "—")}</td>
        <td style="font-size:11.8px;color:var(--ink-3)">${esc(f.x.length > 220 ? f.x.slice(0, 220) + "…" : f.x)}</td>
        <td>${refBadge(f.loc)}</td></tr>`;
    } else if (tab === "ovnOptions") {
      head = `<tr><th>选项</th><th>组件</th><th>来自宏</th><th>定义位置</th></tr>`;
      row = (f) => `<tr>
        <td><code>--${esc(f.n)}</code></td>
        <td style="font-family:var(--mono);font-size:11.6px">${esc(f.c)}</td>
        <td style="font-family:var(--mono);font-size:11.4px;color:var(--ink-3)">${esc(f.via || "本文件 long_options[]")}</td>
        <td>${refBadge(f.loc)}</td></tr>`;
    } else {
      head = `<tr><th>flag</th><th>类型</th><th>默认值</th><th>组件</th><th>定义位置</th></tr>`;
      row = (f) => `<tr>
        <td><code>--${esc(f.n)}</code></td>
        <td style="font-family:var(--mono);font-size:11.6px;color:var(--ink-3)">${esc(f.k)}</td>
        <td style="font-family:var(--mono);font-size:11.6px;color:var(--ok)">${esc(f.d)}</td>
        <td style="font-family:var(--mono);font-size:11.6px">${esc(f.c)}</td>
        <td>${refBadge(f.loc)}</td></tr>`;
    }

    const rows = list.slice(0, 200).map(row).join("");
    $("#fBody").innerHTML = `<div class="tbl-wrap"><table class="tbl">
      <thead>${head}</thead>
      <tbody>${rows || `<tr><td colspan="5"><div class="empty">没有匹配</div></td></tr>`}</tbody></table></div>
      ${list.length > 200 ? `<p style="font-size:12px;color:var(--ink-3)">仅显示前 200 条，共 ${list.length} 条。用搜索缩小范围。</p>` : ""}`;
  }

  /* ---------------- 术语表 ---------------- */
  function renderGlossary() {
    const host = $("#p12");
    if (!host) return;
    host.innerHTML = `
    <div class="hero">
      <div class="kicker">GLOSSARY</div>
      <h2>术语表：先把词对上，再谈机制</h2>
      <p>网络领域的中文资料里，同一个英文词常有三四种译法（datapath 有时叫数据面、有时叫数据路径）。
         这里统一给「英文 → 中文 → 一句话解释」，正文用的都是这套。</p>
    </div>
    <div class="toolbar">
      <input type="search" id="glQ" placeholder="搜索术语，例如 upcall / lflow / Chassis / CRD">
      <span class="cnt" id="glCnt"></span>
    </div>
    <div class="gloss" id="glBody"></div>`;

    const draw = () => {
      const q = $("#glQ").value.trim().toLowerCase();
      const list = D.glossary.filter((g) => !q || (g.en + g.cn + g.x).toLowerCase().includes(q));
      $("#glCnt").textContent = `${list.length} / ${D.glossary.length}`;
      $("#glBody").innerHTML =
        list
          .map(
            (g) => `<div class="gcard">
              <div class="en">${esc(g.en)}</div>
              <div class="cn">${esc(g.cn)}</div>
              <div class="x">${fmt(g.x)}</div></div>`
          )
          .join("") || `<div class="empty">没有匹配的术语</div>`;
    };
    $("#glQ").oninput = draw;
    draw();
  }

  /* ---------------- 自检清单 ---------------- */
  function renderChecklist() {
    const host = $("#p13");
    if (!host) return;
    // 标签允许带括注（如「推断（常见误解）」）。按前缀归类，
    // 否则精确匹配失配会静默落到 b-unk，把「推断」错标成「未确认」。
    const clsOf = (label) => {
      if (label.startsWith("源码支撑")) return "b-src";
      if (label.startsWith("注释说明")) return "b-cmt";
      if (label.startsWith("推断")) return "b-inf";
      return "b-unk";
    };
    const count = (clsKey) => D.checklist.filter((i) => clsOf(i.label) === clsKey).length;

    const basisHTML = (c) => {
      if (c.locs && c.locs.length) return c.locs.map(refBadge).join(" ");
      if (c.kind === "file") return `<code>${esc(c.basis)}</code>`;
      return esc(c.basis);
    };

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
      <tbody>${D.checklist
        .map(
          (c) => `<tr>
          <td>${fmt(c.claim)}</td>
          <td><span class="badge ${clsOf(c.label)}">${esc(c.label)}</span></td>
          <td style="font-family:var(--mono);font-size:11.4px">${basisHTML(c)}</td>
          <td>${fmt(c.note)}</td></tr>`
        )
        .join("")}</tbody>
    </table></div>

    <h3 class="sec">这份讲义的数据是怎么来的</h3>
    <div class="prose">
      <ul>
        <li><code>tools/scan_net.py</code> → <code>data/facts.json</code>：三仓库基线（commit / 版本 / 日期）、
            九模块代码体量、OVSDB schema 的表列数、${D.crds.length} 个 CRD、OVS other_config ${D.registries.ovsOtherConfig.length} 个、
            OVN 命令行选项 ${D.registries.ovnOptions.length} 个（宏展开后）、Kube-OVN flag ${D.registries.kubeovnFlags.length} 个、
            ${D.structs.length} 个结构体的字段与行号、ctl 子命令表、autotest 用例数。</li>
        <li><code>tools/net_content.py</code>：人工撰写的讲解层。九个模块、${D.steps.length} 段动画步骤、
            结构体注释、${D.checklist.length} 条自检清单。正文里<b>不写行号</b>，
            只写 <code>repo:path:符号</code> 或 <code>repo:path::#子串</code>。</li>
        <li><code>tools/net_refs.py</code>：引用解析层。C 与 Go 两套正则按「严格 → 宽松」优先级逐条扫全文件，
            先命中者胜——不能对每行依次试所有正则，否则函数原型会先于定义体命中。</li>
        <li><code>tools/build_net.py</code>：装配 + 校验。引用解析、三层齐全性、结构体注释与扫描结果的一一对应、
            schema 与命令表的路径存在性，<b>任一失败就退出码 1、不写 data.js</b>。</li>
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
    renderGlossary();
    renderChecklist();
    initAnim();
    initArch();
    window.addEventListener("hashchange", () => activate(location.hash.slice(1) || "p0"));
    activate(location.hash.slice(1) || "p0");
    drawPager("pager", "p0");
  }

  document.readyState === "loading"
    ? document.addEventListener("DOMContentLoaded", boot)
    : boot();
})();
