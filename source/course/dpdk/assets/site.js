/* shared helpers: theme, code blocks, sorting, search */
(function () {
  'use strict';

  var THEME_KEY = 'dpdk-report-theme';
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

  // nav highlight by filename
  function markNav() {
    var file = location.pathname.split('/').pop() || 'index.html';
    var links = document.querySelectorAll('.nav a');
    for (var i = 0; i < links.length; i++) {
      var href = links[i].getAttribute('href');
      if (href === file) links[i].classList.add('on');
    }
  }

  // code blocks: fold toggle + copy path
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
          var txt = path;
          if (navigator.clipboard) {
            navigator.clipboard.writeText(txt).then(function () {
              copy.textContent = '已复制';
              setTimeout(function () { copy.textContent = '复制路径'; }, 1400);
            });
          } else {
            var ta = document.createElement('textarea');
            ta.value = txt; document.body.appendChild(ta); ta.select();
            try { document.execCommand('copy'); copy.textContent = '已复制'; } catch (e) {}
            document.body.removeChild(ta);
            setTimeout(function () { copy.textContent = '复制路径'; }, 1400);
          }
        };
        head.appendChild(copy);
      })(blocks[i]);
    }
  }

  // generic sortable table: <th class="sortable" data-key="i">
  window.makeSortable = function (table) {
    var ths = table.querySelectorAll('th.sortable');
    Array.prototype.forEach.call(ths, function (th) {
      th.addEventListener('click', function () {
        var idx = Array.prototype.indexOf.call(th.parentNode.children, th);
        var numeric = th.hasAttribute('data-numeric');
        var asc = !th.classList.contains('asc');
        Array.prototype.forEach.call(ths, function (o) {
          o.classList.remove('asc', 'desc');
        });
        th.classList.add(asc ? 'asc' : 'desc');

        var tbody = table.querySelector('tbody');
        var rows = Array.prototype.slice.call(tbody.children).filter(function (r) {
          return !r.classList.contains('detail-row');
        });
        rows.sort(function (a, b) {
          function val(r) {
            var cell = r.children[idx];
            if (!cell) return '';
            return cell.getAttribute('data-sort') || cell.textContent.trim();
          }
          var av = val(a), bv = val(b);
          if (numeric) {
            var an = parseFloat(av.replace(/[^\d.\-]/g, '')) || 0;
            var bn = parseFloat(bv.replace(/[^\d.\-]/g, '')) || 0;
            return asc ? an - bn : bn - an;
          }
          return asc ? av.localeCompare(bv, 'zh') : bv.localeCompare(av, 'zh');
        });
        rows.forEach(function (r) { tbody.appendChild(r); });
      });
    });
  };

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
  });
})();
