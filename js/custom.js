/* custom.js —— 三件小事，都不依赖第三方库 */
(function () {
  'use strict';

  // 1. 外部链接统一新窗口打开（hexo 的 external_link 只处理 markdown 语法生成的链接）
  document.addEventListener('DOMContentLoaded', function () {
    var host = location.hostname;
    document.querySelectorAll('#article-container a[href^="http"]').forEach(function (a) {
      try {
        if (new URL(a.href).hostname !== host) {
          a.target = '_blank';
          a.rel = 'noopener noreferrer';
        }
      } catch (e) {
        /* 非法 URL 忽略 */
      }
    });

    // 2. 表格外层包一层容器，让"表格横向滚动"的样式只在表格上生效，
    //    不会把整个 #article-container 变成滚动区
    document.querySelectorAll('#article-container table').forEach(function (t) {
      if (t.parentNode && t.parentNode.classList.contains('table-wrap')) return;
      var wrap = document.createElement('div');
      wrap.className = 'table-wrap';
      wrap.style.cssText = 'overflow-x:auto;-webkit-overflow-scrolling:touch;margin:1em 0;';
      t.parentNode.insertBefore(wrap, t);
      wrap.appendChild(t);
      t.style.display = 'table';
      t.style.width = '100%';
      t.style.overflowX = 'visible';
    });
  });

  // 3. 文章页右上角显示阅读进度细线（纯 CSS 变量驱动，避免重复 reflow）
  document.addEventListener('DOMContentLoaded', function () {
    if (!document.querySelector('#article-container')) return;
    var bar = document.createElement('div');
    bar.id = 'reading-progress';
    bar.style.cssText =
      'position:fixed;top:0;left:0;height:2px;width:0;z-index:9999;' +
      'background:linear-gradient(90deg,#24c6dc,#5433ff);transition:width .08s linear;';
    document.body.appendChild(bar);

    var ticking = false;
    function update() {
      var el = document.querySelector('#article-container');
      if (el) {
        var rect = el.getBoundingClientRect();
        var total = rect.height - window.innerHeight;
        var done = total > 0 ? Math.min(1, Math.max(0, -rect.top / total)) : 0;
        bar.style.width = (done * 100).toFixed(2) + '%';
      }
      ticking = false;
    }
    window.addEventListener(
      'scroll',
      function () {
        if (!ticking) {
          ticking = true;
          requestAnimationFrame(update);
        }
      },
      { passive: true }
    );
    update();
  });
})();
