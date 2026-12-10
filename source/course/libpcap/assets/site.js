/* libpcap 源码学习报告：主题、导航、代码块、排序、参数手册、结构浏览器、步骤播放器 */
(function () {
  'use strict';

  var THEME_KEY = 'libpcap-course-theme';
  var root = document.documentElement;

  function applyTheme(t) {
    root.setAttribute('data-theme', t);
    var b = document.getElementById('themeBtn');
    if (b) b.textContent = t === 'dark' ? '浅色模式' : '深色模式';
  }

  window.toggleTheme = function () {
    var next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
    try { localStorage.setItem(THEME_KEY, next); } catch (e) {}
    applyTheme(next);
  };

  function markNav() {
    var file = location.pathname.split('/').pop() || 'index.html';
    var links = document.querySelectorAll('.nav a');
    for (var i = 0; i < links.length; i++) {
      if (links[i].getAttribute('href') === file) links[i].classList.add('on');
    }
  }

  function initSrcBlocks() {
    var blocks = document.querySelectorAll('.src');
    for (var i = 0; i < blocks.length; i++) {
      (function (box) {
        var head = box.querySelector('.src-h');
        if (!head) return;
        var pathEl = head.querySelector('.path');
        var path = pathEl ? pathEl.textContent.trim() : '';

        var fold = document.createElement('button');
        fold.textContent = box.classList.contains('folded') ? '展开' : '折叠';
        fold.onclick = function () {
          box.classList.toggle('folded');
          fold.textContent = box.classList.contains('folded') ? '展开' : '折叠';
        };
        head.appendChild(fold);

        var copy = document.createElement('button');
        copy.textContent = '复制路径';
        copy.onclick = function () {
          if (navigator.clipboard) {
            navigator.clipboard.writeText(path).then(function () {
              copy.textContent = '已复制';
              setTimeout(function () { copy.textContent = '复制路径'; }, 1400);
            });
          }
        };
        head.appendChild(copy);
      })(blocks[i]);
    }
  }

  window.makeSortable = function (table) {
    var ths = table.querySelectorAll('th.sortable');
    Array.prototype.forEach.call(ths, function (th) {
      th.addEventListener('click', function () {
        var idx = Array.prototype.indexOf.call(th.parentNode.children, th);
        var numeric = th.hasAttribute('data-numeric');
        var asc = !th.classList.contains('asc');
        Array.prototype.forEach.call(ths, function (o) { o.classList.remove('asc', 'desc'); });
        th.classList.add(asc ? 'asc' : 'desc');

        var tbody = table.querySelector('tbody');
        var rows = Array.prototype.slice.call(tbody.children).filter(function (r) {
          return !r.classList.contains('detail-row') && !r.hidden;
        });
        rows.sort(function (a, b) {
          function val(r) {
            var cell = r.children[idx];
            if (!cell) return '';
            return cell.getAttribute('data-sort') || cell.textContent.trim();
          }
          var av = val(a), bv = val(b);
          if (numeric) {
            var an = parseFloat(String(av).replace(/[^\d.\-]/g, '')) || 0;
            var bn = parseFloat(String(bv).replace(/[^\d.\-]/g, '')) || 0;
            return asc ? an - bn : bn - an;
          }
          return asc ? String(av).localeCompare(String(bv), 'zh') : String(bv).localeCompare(String(av), 'zh');
        });
        rows.forEach(function (r) { tbody.appendChild(r); });
      });
    });
  };

  /* ---------------- 参数手册 ---------------- */
  function confClass(c) {
    if (c === '源码明确') return 'src';
    if (c === '注释说明') return 'note';
    if (c === '推断') return 'inf';
    return 'unk';
  }

  function initParams() {
    var body = document.getElementById('paramBody');
    if (!body || !window.PCAP) return;
    var data = window.PCAP.params;
    var state = { q: '', tags: {}, conf: '' };

    var search = document.getElementById('pSearch');
    var confSel = document.getElementById('pConf');
    var count = document.getElementById('pCount');
    var pills = document.querySelectorAll('.pill[data-tag]');

    Array.prototype.forEach.call(pills, function (pl) {
      var tag = pl.getAttribute('data-tag');
      var n = data.filter(function (d) { return d.tags.indexOf(tag) >= 0; }).length;
      var span = pl.querySelector('i');
      if (span) span.textContent = n;
    });

    function match(d) {
      if (state.conf && d.confidence !== state.conf) return false;
      for (var k in state.tags) {
        if (state.tags[k] && d.tags.indexOf(k) < 0) return false;
      }
      if (!state.q) return true;
      var q = state.q.toLowerCase();
      return [d.zh, d.en, d.api, d.field, d.meaning, d.default].join(' ').toLowerCase().indexOf(q) >= 0;
    }

    function render() {
      var rows = data.filter(match);
      body.innerHTML = rows.map(function (d) {
        var tagHtml = d.tags.map(function (t) {
          var cls = t === '影响大' ? 'src' : (t === '常调' ? 'note' : 'inf');
          return '<span class="conf ' + cls + '">' + t + '</span>';
        }).join(' ');
        return '<tr class="prow">' +
          '<td><b>' + d.zh + '</b><div style="font-size:11.5px;color:var(--ink-3)">' + d.en + '</div></td>' +
          '<td class="mono">' + d.api + '</td>' +
          '<td class="mono">' + d.default + '</td>' +
          '<td>' + tagHtml + '</td>' +
          '<td><span class="conf ' + confClass(d.confidence) + '">' + d.confidence + '</span></td>' +
          '</tr>' +
          '<tr class="detail-row" hidden><td colspan="5"><div style="padding:2px 0 6px">' +
          '<div><b>含义：</b>' + d.meaning + '</div>' +
          '<div style="margin-top:6px"><b>易误解：</b>' + d.misread + '</div>' +
          (d.extra ? '<div style="margin-top:6px"><b>补充：</b>' + d.extra + '</div>' : '') +
          '<div style="margin-top:6px"><b>默认值出处：</b><span class="cite f">' + (d.cite || '未在源码中确认') + '</span></div>' +
          '</div></td></tr>';
      }).join('');
      if (count) count.textContent = rows.length + ' / ' + data.length + ' 项';

      Array.prototype.forEach.call(body.querySelectorAll('tr.prow'), function (tr) {
        tr.style.cursor = 'pointer';
        tr.addEventListener('click', function () {
          var nx = tr.nextElementSibling;
          if (nx && nx.classList.contains('detail-row')) nx.hidden = !nx.hidden;
        });
      });
    }

    if (search) search.addEventListener('input', function () { state.q = this.value.trim(); render(); });
    if (confSel) confSel.addEventListener('change', function () { state.conf = this.value; render(); });
    Array.prototype.forEach.call(pills, function (pl) {
      pl.addEventListener('click', function () {
        var tag = pl.getAttribute('data-tag');
        state.tags[tag] = !state.tags[tag];
        pl.classList.toggle('on', !!state.tags[tag]);
        render();
      });
    });
    render();
  }

  /* ---------------- 结构体浏览器 ---------------- */
  function initStructs() {
    var list = document.getElementById('structList');
    var main = document.getElementById('structMain');
    if (!list || !main || !window.PCAP) return;
    var structs = window.PCAP.structs;
    var order = ['pcap', 'pcap_linux', 'pcap_pkthdr', 'bpf_program', 'bpf_insn', 'pcap_if'];
    var names = order.filter(function (n) { return structs[n]; });

    function show(name) {
      var s = structs[name];
      if (!s) return;
      Array.prototype.forEach.call(list.querySelectorAll('.t'), function (el) {
        el.classList.toggle('on', el.getAttribute('data-n') === name);
      });
      var rows = s.fields.map(function (f) {
        return '<tr>' +
          '<td class="mono">' + f.line + '</td>' +
          '<td class="mono">' + f.type.replace(/</g, '&lt;') + '</td>' +
          '<td class="mono"><b>' + f.name + '</b></td>' +
          '<td class="mono" style="color:var(--ink-3)">' + (f.cond ? f.cond : '—') + '</td>' +
          '</tr>';
      }).join('');
      main.innerHTML =
        '<div style="display:flex;flex-wrap:wrap;gap:8px;align-items:baseline">' +
        '<h3 style="margin:0">struct ' + s.name + '</h3>' +
        '<span class="cite f">' + s.file + ':' + s.start_line + '-' + s.end_line + '</span>' +
        '<span class="count">' + s.fields.length + ' 个字段</span></div>' +
        '<p style="font-size:12.5px;color:var(--ink-3);margin:8px 0 0">字段表由脚本解析源码生成；“条件编译”列显示该字段实际生效的宏条件。</p>' +
        '<div class="table-wrap" style="max-height:420px;overflow:auto"><table><thead><tr>' +
        '<th style="width:56px">行号</th><th>类型</th><th style="width:190px">字段</th><th>条件编译</th>' +
        '</tr></thead><tbody>' + rows + '</tbody></table></div>';
    }

    list.innerHTML = names.map(function (n) {
      return '<div class="t" data-n="' + n + '">' + n + '<i>' + structs[n].fields.length + '</i></div>';
    }).join('');
    Array.prototype.forEach.call(list.querySelectorAll('.t'), function (el) {
      el.addEventListener('click', function () { show(el.getAttribute('data-n')); });
    });
    show(names[0]);
  }

  /* ---------------- 术语表 ---------------- */
  function initGlossary() {
    var body = document.getElementById('glossBody');
    if (!body || !window.PCAP) return;
    var data = window.PCAP.glossary;
    var q = document.getElementById('gSearch');
    function render() {
      var kw = (q && q.value || '').trim().toLowerCase();
      var rows = data.filter(function (g) {
        if (!kw) return true;
        return (g.en + g.zh + g.desc).toLowerCase().indexOf(kw) >= 0;
      });
      body.innerHTML = rows.map(function (g) {
        return '<tr><td><b>' + g.en + '</b><div style="font-size:11.5px;color:var(--ink-3)">' + g.zh + '</div></td>' +
          '<td>' + g.desc + '</td><td class="mono"><span class="cite f">' + g.cite + '</span></td></tr>';
      }).join('');
      var c = document.getElementById('gCount');
      if (c) c.textContent = rows.length + ' / ' + data.length + ' 条';
    }
    if (q) q.addEventListener('input', render);
    render();
  }

  /* ---------------- 分步播放器（快/慢路径） ---------------- */
  function initPlayer() {
    var host = document.getElementById('player');
    if (!host || !window.STEPS) return;
    var SPEED = window.STEPS;
    var mode = 'slow';
    var idx = 0;
    var timer = null;

    var stagesEl = host.querySelector('.stages');
    var detailEl = host.querySelector('.detail');
    var prevBtn = host.querySelector('[data-act="prev"]');
    var nextBtn = host.querySelector('[data-act="next"]');
    var playBtn = host.querySelector('[data-act="play"]');
    var barEl = host.querySelector('.progress i');
    var pipeEl = document.getElementById('pipe');
    var speedBtns = host.querySelectorAll('.seg button[data-speed]');

    function steps() { return SPEED[mode]; }

    function paint() {
      var list = steps();
      stagesEl.innerHTML = list.map(function (s, i) {
        var cls = 'stage' + (i === idx ? ' on' : (i < idx ? ' done' : ''));
        return '<div class="' + cls + '" data-i="' + i + '">' +
          '<div class="stage-no">' + (i + 1) + '</div>' +
          '<div><div class="stage-t">' + s.t + '</div><div class="stage-s">' + (s.s || '') + '</div></div></div>';
      }).join('');
      Array.prototype.forEach.call(stagesEl.querySelectorAll('.stage'), function (el) {
        el.addEventListener('click', function () { idx = +el.getAttribute('data-i'); stop(); paint(); });
      });

      var s = list[idx];
      detailEl.innerHTML = '<div class="where">' + (s.where || '') + '</div><h4>' + s.t + '</h4>' + s.body;
      if (barEl) barEl.style.width = ((idx + 1) / list.length * 100) + '%';
      if (prevBtn) prevBtn.disabled = idx === 0;
      if (nextBtn) nextBtn.disabled = idx === list.length - 1;
      if (pipeEl && s.pipe) {
        Array.prototype.forEach.call(pipeEl.children, function (el, i) {
          el.className = s.pipe.indexOf(i) >= 0 ? 'hit' : '';
        });
      }
      var st = stagesEl.querySelector('.stage.on');
      if (st && st.scrollIntoView && window.innerWidth < 900) {
        st.scrollIntoView({ block: 'nearest', inline: 'center' });
      }
    }

    function stop() {
      if (timer) { clearInterval(timer); timer = null; }
      if (playBtn) playBtn.textContent = '自动播放';
    }

    function play() {
      if (timer) { stop(); return; }
      if (idx === steps().length - 1) { idx = 0; paint(); }
      if (playBtn) playBtn.textContent = '暂停';
      timer = setInterval(function () {
        if (idx >= steps().length - 1) { stop(); return; }
        idx++; paint();
      }, mode === 'slow' ? 3200 : 2400);
    }

    if (prevBtn) prevBtn.addEventListener('click', function () { stop(); if (idx > 0) { idx--; paint(); } });
    if (nextBtn) nextBtn.addEventListener('click', function () { stop(); if (idx < steps().length - 1) { idx++; paint(); } });
    if (playBtn) playBtn.addEventListener('click', play);
    Array.prototype.forEach.call(speedBtns, function (b) {
      b.addEventListener('click', function () {
        mode = b.getAttribute('data-speed');
        Array.prototype.forEach.call(speedBtns, function (o) { o.classList.toggle('on', o === b); });
        idx = 0; stop(); paint();
      });
    });
    document.addEventListener('keydown', function (e) {
      if (e.target && /input|select|textarea/i.test(e.target.tagName)) return;
      if (e.key === 'ArrowRight' && idx < steps().length - 1) { stop(); idx++; paint(); }
      if (e.key === 'ArrowLeft' && idx > 0) { stop(); idx--; paint(); }
    });
    paint();
  }

  document.addEventListener('DOMContentLoaded', function () {
    var saved = null;
    try { saved = localStorage.getItem(THEME_KEY); } catch (e) {}
    var q = /[?&]theme=(dark|light)/.exec(location.search);
    if (q) saved = q[1];
    applyTheme(saved === 'dark' ? 'dark' : 'light');
    markNav();
    initSrcBlocks();
    var t = document.querySelector('table[data-sortable]');
    if (t) window.makeSortable(t);
    initParams();
    initStructs();
    initGlossary();
    initPlayer();
  });
})();
