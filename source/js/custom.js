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

  // 4. 「网站资讯」卡片的访客数 / 访问量兜底
  //
  // 背景：这两项由第三方计数器回填（当前用 Vercount，见 _config.butterfly.yml
  // 的 CDN.option.busuanzi）。模板里把 spinner 直接写在 #busuanzi_value_* 内部：
  //
  //   <div class="item-count" id="busuanzi_value_site_uv"><i class="fa-spinner"></i></div>
  //
  // 而计数器失败时（超时 / 被广告拦截器拦掉 / 服务挂掉）执行的是
  // `document.getElementById('busuanzi_container_site_uv').style.display='none'`——
  // 这个 id 在 Butterfly 的模板里**根本不存在**，所以隐藏逻辑空转，
  // spinner 会永远转下去。访问者看到的就是「一直在加载」。
  //
  // 这里不去补那个 container（补了等于让计数器把整行隐藏掉，访问者连
  // 「本站访客数」这个词都看不到）。改为自己加一层超时：到点还没数字，
  // 就把 spinner 换成「—」。宁可显示「暂时取不到」，也不要给一个转不完的动画。
  document.addEventListener('DOMContentLoaded', function () {
    var vals = ['site_uv', 'site_pv', 'page_pv']
      .map(function (k) { return document.getElementById('busuanzi_value_' + k); })
      .filter(Boolean);
    if (!vals.length) return;

    // 8s 是权衡：Vercount 实测响应 0.9~13s。太快会误杀慢但成功的请求，
    // 太慢访问者已经走了。超时只改显示，不阻止后续回填——
    // 计数器晚些时候真拿到数据，仍会覆盖掉「—」。
    var DEADLINE = 8000;

    setTimeout(function () {
      vals.forEach(function (el) {
        // 逐项判断：某个指标拿到了数字就保留，只把没拿到的那项换成「—」。
        // 不能用「有一个数字就全部跳过」——UV 成功、PV 失败时会把 PV 漏掉。
        if (/\d/.test(el.textContent)) return;
        el.textContent = '—';
        el.title = '访问统计暂时取不到（计数器服务无响应或被浏览器拦截）';
        el.style.opacity = '.55';
      });
    }, DEADLINE);
  });
})();
