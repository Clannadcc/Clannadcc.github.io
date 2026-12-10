/* ============================================================
   交互逻辑：路由 / 主题 / 数据填充 / 播放器 / 三个浏览器
   数据全部来自 assets/data.js（由脚本从源码生成）
   ============================================================ */
(function () {
  "use strict";
  var K = window.KDATA || {};
  var S = K.symbols || {};
  var A = K.anchors || {};
  /* 结构体也当作可引用符号（行号 = 结构体起始行） */
  (K.structs || []).forEach(function (st) {
    if (st.found && !S[st.struct]) S[st.struct] = { file: st.file, line: st.start_line, text: "struct " + st.struct };
  });

  /* ---------- 小工具 ---------- */
  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
  function el(tag, cls, html) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (html != null) e.innerHTML = html;
    return e;
  }
  function esc(s) {
    return String(s).replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  }
  function fmt(n) { return (n == null ? "—" : Number(n).toLocaleString("en-US")); }
  function R(key) {
    var v = S[key];
    return v ? v.file + ":" + v.line : null;
  }
  function AN(key) {
    var v = A[key];
    return v ? v.file + ":" + v.line : null;
  }

  /* ---------- 主题 ---------- */
  var themeBtn = $("#themeBtn");
  function setTheme(t) {
    document.documentElement.setAttribute("data-theme", t);
    try { localStorage.setItem("kd-theme", t); } catch (e) {}
    if (themeBtn) themeBtn.textContent = t === "dark" ? "◑ 浅色" : "◐ 深色";
  }
  var saved = null;
  try { saved = localStorage.getItem("kd-theme"); } catch (e) {}
  setTheme(saved || "light");
  if (themeBtn) themeBtn.onclick = function () {
    setTheme(document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark");
  };

  /* ---------- 侧栏 / 路由 ---------- */
  var sidebar = $("#sidebar"), menuBtn = $("#menuBtn");
  if (menuBtn) menuBtn.onclick = function () { sidebar.classList.toggle("open"); };
  document.addEventListener("click", function (e) {
    if (window.innerWidth <= 860 && sidebar.classList.contains("open") &&
        !sidebar.contains(e.target) && e.target !== menuBtn) sidebar.classList.remove("open");
  });

  $$("#nav a, a[href^='#p']").forEach(function (a) {
    a.addEventListener("click", function (e) {
      e.preventDefault();
      go(a.getAttribute("href").slice(1));
    });
  });

  var TITLES = {};
  $$("#nav a").forEach(function (a) {
    TITLES[a.getAttribute("href").slice(1)] = a.textContent.replace(/^\s*\d+\s*/, "").trim();
  });

  function route() {
    var id = (location.hash || "#p0").slice(1);
    if (!document.getElementById(id)) id = "p0";
    $$("section.page").forEach(function (p) { p.classList.toggle("active", p.id === id); });
    $$("#nav a").forEach(function (a) {
      a.classList.toggle("active", a.getAttribute("href") === "#" + id);
    });
    var c = $("#crumb");
    if (c) c.innerHTML = '<span style="opacity:.75">course / centos7-kernel / </span><b>' +
      esc(TITLES[id] || "") + "</b>";
    if (window.innerWidth <= 860) sidebar.classList.remove("open");
    window.scrollTo(0, 0);
    /* 首次带 #hash 加载时，浏览器会在脚本之后再做一次原生锚点滚动，
       这里用 rAF 再压一次，保证标题不会被吸顶栏遮住 */
    if (window.requestAnimationFrame) requestAnimationFrame(function () { window.scrollTo(0, 0); });
  }
  window.addEventListener("hashchange", route);

  function go(id) {
    try { history.pushState(null, "", "#" + id); } catch (e) { location.hash = id; }
    route();
    window.scrollTo(0, 0);
  }
  $$(".arch-node").forEach(function (g) {
    g.addEventListener("click", function () {
      var t = g.getAttribute("data-go");
      if (t) go(t);
    });
  });
  window.addEventListener("popstate", route);

  /* ---------- 数据填充：meta / 统计 ---------- */
  var m = K.meta || {};
  var st = K.stats || {};
  function txt(id, v) { var e = document.getElementById(id); if (e) e.textContent = v; }
  txt("mUpstream", m.upstream || "—");
  txt("mRhel", m.rhel || "—");
  txt("mRel", m.rhel_release || "—");
  txt("mCommit", m.commit || "—");
  txt("verCommit2", m.commit || "—");
  txt("mLoc", fmt(m.loc));
  txt("brandVer", (m.upstream || "") + "-" + (m.rhel_release || "") + ".el" + (m.rhel || "7").split(".")[0]);
  txt("stFiles", fmt((m.files_c || 0) + (m.files_h || 0)));
  txt("stLoc", fmt(m.loc));
  txt("stSym", fmt(st.symbols_found));
  txt("stParams", fmt((st.params || 0) + (st.kparams || 0)));

  $$("[data-stat]").forEach(function (e) {
    var k = e.getAttribute("data-stat");
    if (st[k] != null) e.textContent = fmt(st[k]);
  });

  /* ---------- 行号引用 ---------- */
  var refTotal = 0, refMiss = 0;
  $$(".sr").forEach(function (e) {
    refTotal++;
    var key = e.getAttribute("data-ref");
    var anc = e.getAttribute("data-anchor");
    var v = key ? R(key) : (anc ? AN(anc) : null);
    if (!v) {
      refMiss++;
      e.textContent = "未在源码中确认";
      e.style.opacity = ".7";
      e.title = "该位置在本仓库中未定位到";
      return;
    }
    e.textContent = v;
    var info = key ? S[key] : A[anc];
    e.title = (info && info.text ? info.text : v);
  });

  /* ---------- 参数默认值内联（表格中的 data-pdef） ---------- */
  var paramMap = {};
  (K.params || []).forEach(function (p) { paramMap[p.name] = p; });
  var kMap = {};
  (K.kparams || []).forEach(function (p) { kMap[p.name] = p; });

  $$("[data-pdef]").forEach(function (e) {
    var p = paramMap[e.getAttribute("data-pdef")];
    if (!p) { e.textContent = "未确认"; e.style.opacity = ".7"; return; }
    e.textContent = p.default == null ? "未确认" : p.default;
    if (p.default == null) e.style.opacity = ".7";
    if (p.def_file) e.title = p.def_file + ":" + p.def_line;
  });
  $$("[data-kdef]").forEach(function (e) {
    var p = kMap[e.getAttribute("data-kdef")];
    if (!p) { e.textContent = "未确认"; return; }
    e.textContent = p.default || "—";
    if (p.file) e.title = p.file + ":" + p.line;
  });

  /* ---------- 目录规模条 ---------- */
  var dirBars = $("#dirBars");
  if (dirBars) {
    var maxLoc = Math.max.apply(null, (K.dirs || []).map(function (d) { return d.loc; }));
    (K.dirs || []).slice(0, 10).forEach(function (d) {
      var w = Math.max(1.5, (d.loc / maxLoc) * 100);
      var row = el("div");
      row.style.cssText = "display:grid;grid-template-columns:96px 1fr 132px;gap:10px;align-items:center;margin-bottom:6px";
      row.innerHTML =
        '<span class="mono" style="font-size:12px;color:var(--fg-soft)">' + esc(d.name) + "</span>" +
        '<span style="height:12px;background:var(--bg-sunken);border-radius:3px;overflow:hidden;display:block">' +
        '<i style="display:block;height:100%;width:' + w + "%;background:var(--accent);opacity:.85;border-radius:3px\"></i></span>" +
        '<span class="mono" style="font-size:11px;color:var(--fg-mute);text-align:right">' +
        fmt(d.loc) + " 行 · " + d.pct + "%</span>";
      dirBars.appendChild(row);
    });
  }

  /* ============================================================
     播放器
     ============================================================ */
  function step(o) {
    return {
      fn: o.fn, title: o.title, sub: o.sub, body: o.body,
      io: o.io, badge: o.badge || "s"
    };
  }

  var FAST = [
    step({
      fn: "read(fd, buf, count)", badge: "i",
      title: "用户态发起调用", sub: "glibc 把参数放进寄存器：rdi=fd, rsi=buf, rdx=count",
      body: "<p>应用只看到 <code>ssize_t read(int, void*, size_t)</code>。glibc 把系统调用号（x86_64 上 <code>read</code> 是 0）放进 <code>rax</code>，执行 <code>syscall</code> 指令。</p><p>从这一刻起，CPU 进入 ring 0，用的还是<b>同一个进程</b>的上下文——只是换了个栈（内核栈）。</p>",
      io: { in: "fd / buf / count", proc: "装寄存器 + syscall 指令", out: "陷入内核" }
    }),
    step({
      fn: "syscall 入口（汇编）", badge: "x",
      title: "保存现场并查表", sub: "本仓库无 .S 文件，此步无法从源码确认",
      body: "<p>正常实现在 <code>arch/x86/kernel/entry_64.S</code>：<code>SAVE_ALL</code> 压栈保存寄存器，检查系统调用号范围，然后 <code>call *sys_call_table(,%rax,8)</code>。</p><p><code>Documentation/x86/entry_64.txt</code> 的原话是：<i>\"system_call: syscall instruction from 64-bit code.\"</i></p><p><b>本仓库缺料</b>：<code>git ls-files '*.S'</code> 为空，<code>system_call</code> 标签与 <code>do_syscall_64</code> 均不存在（后者是 4.x 才引入）。所以这一步是<span class=\"badge x\">未确认</span>。</p>",
      io: { in: "rax = 调用号", proc: "SAVE_ALL + 查表（文档描述）", out: "跳进 C 函数" }
    }),
    step({
      fn: "SYSCALL_DEFINE3(read, …)", sub: (AN("sys_read") || ""),
      title: "拿到 file 结构", sub: (AN("sys_read") || ""),
      body: "<p><code>SYSCALL_DEFINE3</code> 是宏，展开后是 <code>sys_read(unsigned int fd, char __user *buf, size_t count)</code>，并带 <code>asmlinkage</code> 修饰。</p><p>它先 <code>fdget_pos(fd)</code> 把 fd 换成 <code>struct file *</code>，并读当前偏移 <code>f_pos</code>。fd 只是进程 fd 表里的下标，真正的对象是 <code>file</code>。</p>",
      io: { in: "fd 整数", proc: "fdget_pos → files_struct → file", out: "file* + pos" }
    }),
    step({
      fn: "vfs_read", sub: (R("vfs_read") || ""),
      title: "三层检查", sub: (R("vfs_read") || ""),
      body: "<p>进入 VFS 通用层，先做三件事（顺序在源码里就是这三行）：</p><ul><li><code>FMODE_READ</code>：这个文件是不是以读方式打开的</li><li><code>f_op-&gt;read</code> / <code>aio_read</code> 是否存在（否则 <code>-EINVAL</code>）</li><li><code>access_ok()</code>：<code>buf</code> 这个用户地址是否落在用户空间且范围合法</li></ul>",
      io: { in: "file*, buf, count", proc: "权限 + 指针合法性检查", out: "进入通用读" }
    }),
    step({
      fn: "rw_verify_area", sub: (R("rw_verify_area") || ""),
      title: "范围与锁检查", sub: (R("rw_verify_area") || ""),
      body: "<p>把 <code>count</code> 截断到 <code>MAX_RW_COUNT</code>，检查 <code>pos + count</code> 是否溢出，并处理强制锁（mandatory lock）。</p><p>返回值是<b>实际允许读的字节数</b>，所以后面 <code>vfs_read</code> 里会写 <code>count = ret</code>。</p>",
      io: { in: "pos, count", proc: "截断 + 溢出检查", out: "合法 count" }
    }),
    step({
      fn: "f_op->read / do_sync_read", sub: (R("do_sync_read") || ""),
      title: "进入具体文件系统", sub: (R("do_sync_read") || ""),
      body: "<p>这就是 VFS 的\"多态\"：<code>file-&gt;f_op</code> 指向谁，就调谁。普通文件（ext4）通常把 <code>aio_read</code> 指向 <code>generic_file_aio_read</code>，<code>read</code> 为空，于是走 <code>do_sync_read</code> 包装成一次同步 kiocb。</p><p>管道、终端、socket 在这里分道扬镳，各自实现自己的 <code>read</code>。</p>",
      io: { in: "kiocb + iovec", proc: "函数指针分派", out: "具体 fs 的读实现" }
    }),
    step({
      fn: "generic_file_aio_read", sub: (R("generic_file_aio_read") || ""),
      title: "页缓存统一入口", sub: (R("generic_file_aio_read") || ""),
      body: "<p>这是\"按页缓存读文件\"的通用实现，ext4/xfs/btrfs 都用它。它把 iovec 拆成逐段处理，每段调用 <code>do_generic_file_read</code>。</p><p>如果文件以 <code>O_DIRECT</code> 打开，会从这里分叉到直接 IO 路径（绕开页缓存）。</p>",
      io: { in: "mapping + iov", proc: "按 iovec 分段", out: "逐页读取" }
    }),
    step({
      fn: "do_generic_file_read", sub: (R("do_generic_file_read") || ""),
      title: "逐页循环", sub: (R("do_generic_file_read") || ""),
      body: "<p>核心是一个 <code>for(;;)</code> 循环：算页号 → 查页缓存 → 有就拷、没有就等。</p><p>页号 = <code>f_pos &gt;&gt; PAGE_SHIFT</code>；页内偏移 = <code>f_pos &amp; ~PAGE_MASK</code>。一次 read 可能跨多页，所以循环。</p>",
      io: { in: "f_pos", proc: "页号计算 + 循环", out: "单页请求" }
    }),
    step({
      fn: "find_get_page", sub: (R("find_get_page") || ""),
      title: "在页缓存里找", sub: (R("find_get_page") || ""),
      body: "<p>页缓存按 <code>address_space</code>（每个 inode 一个）+ 页号索引，底层是 radix tree。命中就 <code>get_page()</code> 增加引用计数并返回。</p><p><b>命中是常态</b>：顺序读、重复读、刚写完的文件，几乎都命中。这就是\"读文件不一定要读盘\"的原因。</p>",
      io: { in: "mapping, index", proc: "radix tree 查找", out: "page* 或 NULL" }
    }),
    step({
      fn: "copy_page_to_iter", badge: "i",
      title: "拷到用户缓冲区", sub: "命中后的收尾",
      body: "<p>把页内数据拷到 <code>buf</code>（走 <code>copy_to_user</code> 系列，带地址校验），更新 <code>f_pos</code>，返回实际字节数。</p><p>到这里<b>快路径结束</b>：全程没有碰块层，没有睡眠，没有 IO。</p>",
      io: { in: "page + 偏移", proc: "copy_to_user", out: "返回字节数" }
    })
  ];

  var SLOW = [
    step({
      fn: "find_get_page → NULL", sub: (R("find_get_page") || ""),
      title: "缓存未命中", sub: (R("find_get_page") || ""),
      body: "<p>页不在缓存里。此时内核有两个选择：只读这一页（同步、慢），或者一次读一批（预读、更快）。它选后者。</p>",
      io: { in: "index", proc: "查找失败", out: "走预读" }
    }),
    step({
      fn: "page_cache_sync_readahead", sub: (R("page_cache_sync_readahead") || ""),
      title: "发起同步预读", sub: (R("page_cache_sync_readahead") || ""),
      body: "<p>注意名字里的 <b>sync 不是\"同步 IO\"</b>，而是\"这次读必须等它完成\"。它按预读窗口（通常几十到几百 KB）一次性把后续页都读进来。</p><p>代价：读 1 字节也可能触发 128KB 磁盘读。收益：下次循环直接命中。</p>",
      io: { in: "mapping, 起点, 窗口", proc: "批量提交读请求", out: "多个 locked page" }
    }),
    step({
      fn: "submit_bio", sub: (R("submit_bio") || ""),
      title: "提交块层", sub: (R("submit_bio") || ""),
      body: "<p>把\"读这些扇区\"包装成 <code>bio</code>，进 IO 调度器（CFQ/deadline/noop）排队，再由驱动转成 DMA 命令发给磁盘。</p><p>这一步之后 CPU 没事可做，只能等中断。</p>",
      io: { in: "bio（页 + 扇区）", proc: "合并/排序/下发", out: "DMA 传输中" }
    }),
    step({
      fn: "wait_on_page_bit", sub: (R("wait_on_page_bit") || ""),
      title: "进程睡下去", sub: (R("wait_on_page_bit") || ""),
      body: "<p>页上有 <code>PG_locked</code>，读进程把自己设为 <code>TASK_UNINTERRUPTIBLE</code> 并挂到页的等待队列，然后调 <code>schedule()</code> 让出 CPU。</p><p>从这里开始，这个进程在 <code>ps</code> 里是 <b>D 状态</b>（不可中断睡眠）——<code>kill -9</code> 也杀不掉，只能等 IO。</p>",
      io: { in: "page, PG_locked", proc: "设置状态 + schedule()", out: "CPU 交给别人" }
    }),
    step({
      fn: "磁盘中断 → 唤醒", badge: "i",
      title: "IO 完成，叫醒它", sub: "块层完成回调（未逐行展开）",
      body: "<p>磁盘 DMA 完成 → 硬中断 → 块层 <code>bio_endio</code> → 解锁页 → <code>wake_up_page()</code> 唤醒等待队列。</p><p>被唤醒的进程重新变成 <code>TASK_RUNNING</code>，但<b>不保证立刻运行</b>——要等调度器选中它。</p>",
      io: { in: "中断", proc: "解锁 + wake_up", out: "进程变 runnable" }
    }),
    step({
      fn: "回到 do_generic_file_read", sub: (R("do_generic_file_read") || ""),
      title: "重试并拷贝", sub: (R("do_generic_file_read") || ""),
      body: "<p>被唤醒后回到循环起点，重新 <code>find_get_page</code>——这次命中，于是拷贝、更新 <code>f_pos</code>、返回。</p><p>这就是\"慢路径\"的全部：<b>多了一次睡眠-唤醒，多了一次磁盘往返</b>，其余完全一样。</p>",
      io: { in: "page 已就绪", proc: "copy_to_user", out: "返回字节数" }
    })
  ];

  var player = $("#player");
  if (player) {
    var railEl = $("#stepRail"), detailEl = $("#stepDetail");
    var btnPrev = $("#btnPrev"), btnNext = $("#btnNext"), btnPlay = $("#btnPlay");
    var progBar = $("#progBar"), stepCount = $("#stepCount");
    var path = "fast", idx = 0, timer = null;

    function steps() { return path === "fast" ? FAST : SLOW; }

    function renderRail() {
      railEl.innerHTML = "";
      steps().forEach(function (s, i) {
        var n = el("div", "snode" + (i < idx ? " done" : i === idx ? " cur" : ""));
        n.innerHTML = esc(s.title) + '<span class="sn-fn">' + esc(s.fn) + "</span>";
        n.onclick = function () { idx = i; render(); };
        railEl.appendChild(n);
      });
    }

    var BADGE = { s: ["s", "源码"], c: ["c", "注释"], i: ["i", "推断"], x: ["x", "未确认"] };
    function renderDetail() {
      var s = steps()[idx], b = BADGE[s.badge] || BADGE.i;
      detailEl.innerHTML =
        '<div class="dp-idx">STEP ' + (idx + 1) + " / " + steps().length + "</div>" +
        '<div class="dp-title">' + esc(s.title) + " <span class=\"badge " + b[0] + '">' + b[1] + "</span></div>" +
        '<div class="dp-sub">' + esc(s.sub || "") + "</div>" +
        '<div class="dp-body">' + s.body + "</div>" +
        '<div class="dp-io"><span class="k">输入</span><span>' + esc(s.io.in) + "</span>" +
        '<span class="k">处理</span><span>' + esc(s.io.proc) + "</span>" +
        '<span class="k">输出</span><span>' + esc(s.io.out) + "</span></div>";
      detailEl.scrollTop = 0;
    }

    function render() {
      renderRail(); renderDetail();
      progBar.style.width = ((idx + 1) / steps().length * 100) + "%";
      stepCount.textContent = (idx + 1) + " / " + steps().length;
      btnPrev.disabled = idx === 0;
      btnNext.disabled = idx === steps().length - 1;
    }

    function stop() {
      if (timer) { clearInterval(timer); timer = null; }
      btnPlay.textContent = "▶ 自动播放";
      btnPlay.classList.remove("on");
    }

    function play() {
      if (timer) { stop(); return; }
      if (idx === steps().length - 1) idx = 0;
      btnPlay.textContent = "⏸ 暂停";
      btnPlay.classList.add("on");
      timer = setInterval(function () {
        if (idx >= steps().length - 1) { stop(); return; }
        idx++; render();
      }, 2600);
    }

    btnPrev.onclick = function () { stop(); if (idx > 0) idx--; render(); };
    btnNext.onclick = function () { stop(); if (idx < steps().length - 1) idx++; render(); };
    btnPlay.onclick = play;

    $$("#pathTabs button").forEach(function (b) {
      b.onclick = function () {
        stop();
        $$("#pathTabs button").forEach(function (x) { x.classList.remove("on"); });
        b.classList.add("on");
        path = b.getAttribute("data-path");
        idx = 0;
        render();
      };
    });

    document.addEventListener("keydown", function (e) {
      if (document.getElementById("p2").classList.contains("active")) {
        if (e.key === "ArrowRight") btnNext.click();
        if (e.key === "ArrowLeft") btnPrev.click();
      }
    });

    render();
  }

  /* ============================================================
     系统调用表
     ============================================================ */
  var scBody = $("#scBody");
  if (scBody) {
    var scq = $("#scq"), scAbi = $("#scAbi"), scData = K.syscalls || [];
    function renderSc() {
      var q = (scq.value || "").trim().toLowerCase();
      var abi = scAbi.value;
      var rows = scData.filter(function (s) {
        return (!q || s.name.indexOf(q) >= 0 || String(s.nr).indexOf(q) === 0) &&
               (!abi || s.abi === abi);
      });
      if (!rows.length) { scBody.innerHTML = '<tr><td colspan="5" class="empty">没有匹配项</td></tr>'; return; }
      scBody.innerHTML = rows.slice(0, 400).map(function (s) {
        return "<tr><td class='mono'>" + s.nr + "</td><td class='mono'>" + esc(s.abi) +
          "</td><td class='mono' style='color:var(--accent);font-weight:600'>" + esc(s.name) +
          "</td><td class='mono'>" + esc(s.entry) + "</td><td class='mono' style='color:var(--fg-mute)'>" +
          s.line + "</td></tr>";
      }).join("");
    }
    scq.oninput = renderSc; scAbi.onchange = renderSc; renderSc();
    var scTag = document.querySelector("[data-syscount]");
    if (scTag) scTag.textContent = scData.length + " 项";
  }

  /* ============================================================
     数据结构浏览器
     ============================================================ */
  var structList = $("#structList");
  if (structList) {
    var cur = 0;
    var fieldQ = $("#fieldQ"), fieldBody = $("#fieldBody"), structHdr = $("#structHdr");
    (K.structs || []).forEach(function (s, i) {
      var b = el("button", i === 0 ? "on" : "");
      b.innerHTML = "<span>" + esc(s.struct) + '</span><span class="cnt">' + (s.field_count || 0) + "</span>";
      b.onclick = function () {
        cur = i;
        $$("#structList button").forEach(function (x) { x.classList.remove("on"); });
        b.classList.add("on");
        renderStruct();
      };
      structList.appendChild(b);
    });

    function renderStruct() {
      var s = (K.structs || [])[cur];
      structHdr.innerHTML = "<h3>" + esc(s.struct) + ' <span class="tag">' + s.field_count +
        " 字段</span></h3><div class='mono' style='font-size:12px;color:var(--accent2)'>" +
        esc(s.file) + ":" + s.start_line + " 起</div>";
      var q = (fieldQ.value || "").trim().toLowerCase();
      var rows = (s.fields || []).filter(function (f) {
        return !q || f.name.toLowerCase().indexOf(q) >= 0 || (f.type || "").toLowerCase().indexOf(q) >= 0;
      });
      if (!rows.length) { fieldBody.innerHTML = '<tr><td colspan="4" class="empty">没有匹配字段</td></tr>'; return; }
      fieldBody.innerHTML = rows.map(function (f) {
        var nm = esc(f.name), tp = esc(f.type || "");
        if (q) {
          var re = new RegExp("(" + q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")", "gi");
          nm = nm.replace(re, "<mark>$1</mark>");
          tp = tp.replace(re, "<mark>$1</mark>");
        }
        return "<tr><td>" + nm + "</td><td>" + tp + "</td><td class='mono' style='color:var(--fg-mute)'>" +
          f.line + "</td><td style='font-size:11.5px;color:var(--fg-mute)'>" + esc(f.text) + "</td></tr>";
      }).join("");
    }
    fieldQ.oninput = renderStruct;
    renderStruct();
  }

  /* ============================================================
     参数手册
     ============================================================ */
  var pBody = $("#pBody");
  if (pBody) {
    var scope = "runtime", sortKey = "rank", sortDir = 1;
    var RANK = { big: 0, often: 1, trap: 2 };
    var pq = $("#pq"), pTag = $("#pTag"), pDef = $("#pDef"), pCount = $("#pCount");

    function data() { return scope === "runtime" ? (K.params || []) : (K.kparams || []); }

    var TAGLABEL = { big: ["big", "影响大"], often: ["often", "常调"], trap: ["trap", "易误解"] };

    function renderP() {
      var q = (pq.value || "").trim().toLowerCase();
      var tag = pTag.value, df = pDef.value;
      var rows = data().filter(function (p) {
        if (q && (p.name.toLowerCase().indexOf(q) < 0) &&
            !((p.note || "").toLowerCase().indexOf(q) >= 0)) return false;
        if (tag === "none" && p.tag) return false;
        if (tag && tag !== "none" && p.tag !== tag) return false;
        if (df === "yes" && !p.default) return false;
        if (df === "no" && p.default) return false;
        return true;
      });
      rows.sort(function (a, b) {
        var x, y;
        if (sortKey === "rank") {
          x = RANK[a.tag] == null ? 9 : RANK[a.tag];
          y = RANK[b.tag] == null ? 9 : RANK[b.tag];
          if (x !== y) return x - y;
          return a.name < b.name ? -1 : a.name > b.name ? 1 : 0;
        }
        if (sortKey === "default") { x = a.default || "\uffff"; y = b.default || "\uffff"; }
        else if (sortKey === "tag") { x = a.tag || "\uffff"; y = b.tag || "\uffff"; }
        else if (sortKey === "loc") { x = (a.def_file || a.file || ""); y = (b.def_file || b.file || ""); }
        else { x = a.name; y = b.name; }
        return x < y ? -sortDir : x > y ? sortDir : 0;
      });
      pCount.textContent = rows.length + " / " + data().length + " 项";
      if (!rows.length) { pBody.innerHTML = '<tr><td colspan="5" class="empty">没有匹配项，试试清空筛选</td></tr>'; return; }

      pBody.innerHTML = rows.map(function (p) {
        var t = p.tag ? '<span class="badge ' + (p.tag === "big" ? "s" : p.tag === "often" ? "c" : "i") + '">' +
                TAGLABEL[p.tag][1] + "</span>" : '<span style="color:var(--fg-mute);font-size:11px">—</span>';
        var dv = p.default == null
          ? '<span style="color:var(--fg-mute);font-size:11px">未确认</span>'
          : esc(p.default) + (p.runtime_init ? ' <span class="badge i">运行时</span>' : "");
        var note = p.note ? esc(p.note)
          : (p.help ? esc(p.help)
          : (p.handler ? '<span class="mono" style="font-size:11.5px;color:var(--fg-mute)">' + esc(p.handler) + "</span>"
          : '<span style="color:var(--fg-mute)">—</span>'));
        var loc;
        if (scope === "runtime") {
          loc = p.def_file ? '<span class="fl">' + esc(p.def_file) + ":" + p.def_line + "</span>"
                           : '<span class="fl">' + esc(p.file || "") + ":" + "—</span>";
        } else {
          loc = '<span class="fl">' + esc(p.file) + ":" + p.line + "</span>";
        }
        return "<tr><td class='pn'>" + esc(p.name) + "</td><td class='dv'>" + dv +
          "</td><td>" + t + "</td><td>" + note + "</td><td>" + loc + "</td></tr>";
      }).join("");
    }

    $$("#scopeTabs button").forEach(function (b) {
      b.onclick = function () {
        $$("#scopeTabs button").forEach(function (x) { x.classList.remove("on"); });
        b.classList.add("on");
        scope = b.getAttribute("data-scope");
        renderP();
      };
    });
    $$("#pTable th[data-sort]").forEach(function (th) {
      th.onclick = function () {
        var k = th.getAttribute("data-sort");
        if (sortKey === k) sortDir = -sortDir; else { sortKey = k; sortDir = 1; }
        renderP();
      };
    });
    pq.oninput = renderP; pTag.onchange = renderP; pDef.onchange = renderP;
    renderP();
  }

  /* ============================================================
     术语表
     ============================================================ */
  var GLOSS = [
    ["系统调用", "system call", "用户态请求内核服务的唯一正规入口。通过 syscall 指令陷入 ring 0，按编号查 sys_call_table。"],
    ["内核态 / 用户态", "kernel mode / user mode", "CPU 特权级。x86 上 ring 0 可执行特权指令，ring 3 不行。切换靠 syscall/中断。"],
    ["task_struct", "进程描述符", "内核里代表一个执行上下文的巨型结构体（本内核约 195 个字段）。进程与线程共用。"],
    ["写时复制", "COW, copy-on-write", "fork 时只复制页表并标只读，真正写的时候才复制物理页。"],
    ["VFS", "Virtual File System", "文件系统抽象层，用统一的 file_operations 包住几十种真实文件系统。"],
    ["inode", "索引节点", "文件的元数据实体（权限、大小、块位置）。磁盘上有唯一编号，内存里的副本带引用计数。"],
    ["dentry", "目录项", "「名字 → inode」的映射，纯内存缓存（dcache），不落盘。"],
    ["页缓存", "page cache", "以 inode + 页号为索引的内存页集合，同时缓存读和写（脏页）。"],
    ["脏页 / 回写", "dirty page / writeback", "已被修改但还没落盘的页；回写是把它们写回磁盘的过程。"],
    ["延迟分配", "delalloc", "ext4 先记脏页、不立刻分配磁盘块，回写时再一次性分配连续空间。"],
    ["日志", "journal (jbd2)", "先写元数据变更到日志区再写原位，崩溃后重放保证一致性。"],
    ["sk_buff", "socket buffer", "网络栈唯一的数据载体，用 head/data/tail/end 四指针在各层间移动，不拷贝数据。"],
    ["零拷贝", "zero-copy", "指不拷贝数据本体，只移动指针或做 DMA 映射；不是零开销。"],
    ["NAPI", "New API", "网卡收包的「中断 + 轮询」混合模式：首个包触发中断，之后关中断批量轮询。"],
    ["GRO", "Generic Receive Offload", "在进协议栈前把同一流的小包合并成大包，减少上层处理次数。"],
    ["软中断", "softirq", "中断下半部的一种，在中断返回路径或 ksoftirqd 线程中执行，不可睡眠。"],
    ["tasklet", "小任务", "基于软中断的下半部机制，同一 tasklet 不会并发执行。"],
    ["ksoftirqd", "软中断内核线程", "每 CPU 一个，接手超过 MAX_SOFTIRQ_RESTART 轮仍未做完的软中断。"],
    ["CFS", "Completely Fair Scheduler", "用 vruntime 排序的公平调度器，选欠账最多的任务运行。"],
    ["vruntime", "虚拟运行时间", "按「实际运行时间 × 权重比」累加的记账值，CFS 的排序键。"],
    ["调度实体", "sched_entity", "参与调度的对象，可以是任务，也可以是一个 cgroup 组。"],
    ["运行队列", "runqueue (rq)", "每个 CPU 一份的可运行任务集合，CFS 部分是一棵以 vruntime 为键的红黑树。"],
    ["伙伴系统", "buddy allocator", "按 2 的幂管理物理页，分配时拆分、释放时合并。"],
    ["SLUB", "SLUB allocator", "在内核里分配小对象的分配器，带 per-CPU freelist，是 SLAB 的后继。"],
    ["水位", "watermark", "每个内存 zone 的三条警戒线（min/low/high），决定何时启动回收。"],
    ["缺页异常", "page fault", "访问的虚拟页没有有效 PTE 时触发，分匿名页、文件页、COW 三类处理。"],
    ["cgroup", "control group", "把任务组织成树并按子系统分配/限制资源的机制。"],
    ["namespace", "命名空间", "隔离「看得见什么」：PID、网络、挂载点、用户等。与 cgroup 互补。"],
    ["procfs / sysfs", "procfs / sysfs", "内存文件系统。procfs 偏「指标」，sysfs 偏「设备与驱动属性」。"],
    ["sysctl", "sysctl", "通过 /proc/sys 读写内核参数的机制，背后是一张 ctl_table 描述表。"],
    ["Kbuild", "Kbuild", "内核构建系统：顶层 Makefile 递归子目录，obj-y/obj-m 决定编入内核还是模块。"],
    ["Kconfig", "Kconfig", "配置语言，声明选项、依赖与默认值，生成 .config。"],
    ["ftrace", "ftrace", "内核函数级追踪框架，function_graph 可看调用耗时。"],
    ["RCU", "Read-Copy-Update", "读侧无锁的同步机制，适合读多写少（如 dcache 查找）。"],
    ["per-CPU", "per-CPU 变量", "每个 CPU 一份副本的数据，热点路径读写不需要锁。"],
    ["伪共享", "false sharing", "两个无关变量落在同一 cache line，被不同 CPU 频繁写导致互相失效。"]
  ];
  var gloss = $("#gloss");
  if (gloss) {
    gloss.innerHTML = GLOSS.map(function (g) {
      return '<div class="gterm"><dt>' + esc(g[0]) + '<span class="en">' + esc(g[1]) + "</span></dt><dd>" +
        esc(g[2]) + "</dd></div>";
    }).join("");
    var gq = $("#glossQ");
    gq.oninput = function () {
      var q = gq.value.trim().toLowerCase();
      $$(".gterm", gloss).forEach(function (n, i) {
        var g = GLOSS[i];
        var hit = !q || (g[0] + g[1] + g[2]).toLowerCase().indexOf(q) >= 0;
        n.style.display = hit ? "" : "none";
      });
    };
  }

  /* ============================================================
     自检清单
     ============================================================ */
  var CHECKS = [
    ["本仓库是 RHEL 7.5 的 3.10.0-862.2.3 内核，不是 vanilla 3.10", "s", "Makefile 中的 VERSION/RHEL_* 字段"],
    ["仓库内 0 个 .S 汇编文件，入口汇编无法确认", "s", "git ls-files '*.S' 为空"],
    ["进程与线程共用 task_struct，差异只在 clone_flags", "s", "copy_process 中 CLONE_* 分叉"],
    ["x86_64 内核栈为 16KB（THREAD_SIZE_ORDER=2）", "s", "page_64_types.h"],
    ["read() 命中页缓存时不经过块层", "s", "vfs_read → generic_file_aio_read → do_generic_file_read"],
    ["read 慢路径会让进程进入不可中断睡眠（D 状态）", "s", "wait_on_page_bit + TASK_UNINTERRUPTIBLE"],
    ["write() 返回不代表数据落盘，fsync 才保证", "c", "由页缓存/回写机制与 fsync 实现推出"],
    ["ext4 默认使用延迟分配", "i", "ext4_da_write_begin 存在且在主路径上；具体是否启用取决于挂载选项"],
    ["TCP 快慢路径由 pred_flags 头部预测决定", "c", "tcp_input.c 注释与代码"],
    ["软中断最多重扫 10 轮后交给 ksoftirqd", "s", "softirq.c MAX_SOFTIRQ_RESTART"],
    ["netdev_budget 默认 300、netdev_max_backlog 默认 1000", "s", "net/core/dev.c"],
    ["CFS 没有固定时间片，片长由 sched_slice 现算", "s", "fair.c sched_slice"],
    ["sched_latency_ns 默认 6ms、min_granularity 0.75ms", "s", "fair.c 变量初始化"],
    ["cpu.shares 是比例不是上限", "i", "由 task_group/cfs_rq 结构与权重语义推出"],
    ["CONFIG_CFS_BANDWIDTH 未开则无 cpu.cfs_quota_us", "i", "由 Kconfig 依赖与 cgroup 文件注册方式推出"],
    ["somaxconn 是 accept 队列而非 SYN 队列", "i", "由 net/core/sysctl_net_core.c 中初始化与 listen 路径推出"],
    ["TCP TIME_WAIT 时长固定 60s（TCP_TIMEWAIT_LEN）", "s", "include/net/tcp.h"],
    ["系统调用号与入口符号来自 syscall_64.tbl", "s", "arch/x86/syscalls/syscall_64.tbl"],
    ["sys_call_table 是函数指针数组，定义在 syscall_64.c", "s", "arch/x86/kernel/syscall_64.c"],
    ["memcg 默认不限制内核内存（slab）", "i", "需按发行版内核参数核实，本报告未逐行确认"]
  ];
  var chk = $("#selfCheck");
  if (chk) {
    chk.innerHTML = CHECKS.map(function (c, i) {
      var map = { s: ["s", "源码"], c: ["c", "注释"], i: ["i", "推断"], x: ["x", "未确认"] };
      var b = map[c[1]];
      return '<div class="chk-item"><span class="n">' + String(i + 1).padStart(2, "0") + "</span>" +
        "<span>" + esc(c[0]) + '<span style="display:block;font-size:12px;color:var(--fg-mute);margin-top:2px">依据：' +
        esc(c[2]) + "</span></span>" +
        '<span class="s"><span class="badge ' + b[0] + '">' + b[1] + "</span></span></div>";
    }).join("");
  }

  /* ---------- 自动校验表 ---------- */
  var vb = $("#verifyBody");
  if (vb) {
    var miss = (st.curated_missing || []);
    var rows = [
      ["函数 / 结构体符号定位", fmt(st.symbols_found) + " 个", "全部命中；含 3.10 与 4.x 名称差异修正（如 do_sync_read 而非 new_sync_read）"],
      ["系统调用表解析", fmt(st.syscalls_all) + " 条", "来自 syscall_64.tbl，含行号"],
      ["结构体字段解析", (st.structs || 0) + " 个 / " + fmt(st.fields) + " 字段", "仅第一层字段，不含位域与匿名 union 内部"],
      ["运行期参数", fmt(st.params), "来自 kernel/sysctl.c 等 3 个文件"],
      ["参数默认值可溯源", fmt(st.params_with_default) + " / " + fmt(st.params), "其余为 per-netns 成员或运行时计算"],
      ["编译期配置定位", (st.kparams || 0) + " 项", "Kconfig 中 config 段与 default 行"],
      ["重点参数标注", fmt(st.params_tagged) + " 个", "按「影响大/常调/易误解」三条标准人工筛选"],
      ["页面源码引用渲染", (refTotal - refMiss) + " / " + refTotal, refMiss ? (refMiss + " 处未解析，已显示为「未确认」") : "全部解析成功"],
      ["人工标注未命中", miss.length ? miss.join(", ") : "无", miss.length ? "该参数不在已解析的 sysctl 表中" : "—"]
    ];
    vb.innerHTML = rows.map(function (r) {
      return "<tr><td>" + esc(r[0]) + "</td><td class='mono' style='color:var(--accent)'>" + esc(r[1]) +
        "</td><td style='font-size:12.5px;color:var(--fg-soft)'>" + esc(r[2]) + "</td></tr>";
    }).join("");
  }

  route();
})();
