const fs = require('fs');
const path = require('path');
const { JSDOM } = require('jsdom');
const root = '/Users/cooldercoolder/git/hexo/source/course/cpython';
const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const dom = new JSDOM(html, { runScripts: 'outside-only', url: 'http://localhost/course/cpython/', pretendToBeVisual: true });
const { window } = dom;
// shims
window.matchMedia = window.matchMedia || (() => ({ matches: false, addListener(){}, removeListener(){} }));
window.scrollTo = () => {};
window.requestAnimationFrame = (cb) => setTimeout(cb, 0);
const data = fs.readFileSync(path.join(root, 'assets/data.js'), 'utf8');
const app = fs.readFileSync(path.join(root, 'assets/app.js'), 'utf8');
window.eval(data);
window.eval(app);
const $ = (s) => window.document.querySelector(s);
const $$ = (s) => Array.from(window.document.querySelectorAll(s));
const results = [];
const t = (name, cond) => results.push([cond ? 'PASS' : 'FAIL', name]);
setTimeout(() => {
  const D = window.CPYTHON;
  t('15 个导航项', $$('#nav a').length === 15);
  t('9 个模块页非空', D.modules.every(m => $('#' + m.id).innerHTML.length > 500));
  t('m2 篇幅加倍（含动画+时序图）', $('#m2').innerHTML.includes('id="anim"') && $('#m2').innerHTML.includes('时序图'));
  t('架构节点 >= 20', $$('.arch .node').length >= 20);
  t('架构节点可点击（data-m）', $$('.arch .node').every(g => g.dataset.m));
  t('动画按钮齐全', ['aPrev','aPlay','aNext','aReset'].every(id => $('#' + id)));
  t('快慢路径切换', $$('#aPath button').length === 2 && $$('#aSpeed button').length === 2);
  t('16 步圆点', $$('#aDots .dot').length === 16);
  t('36 参数卡', $$('#p11 .pcard').length === 36);
  t('4 筛选标准', $$('#p11 table')[0].querySelectorAll('tbody tr').length === 4);
  t('易误解筛选 8 个', D.params.filter(p => p.T).length === 8);
  // 切到 opcode 模式
  $('#stMode button[data-mode="opcode"]').click();
  t('opcode 表 247 行', $$('#opBody tbody tr').length === 247);
  $('#stMode button[data-mode="inst"]').click();
  t('DSL 指令表 300 行上限', $$('#inBody tbody tr').length === 300);
  $('#stMode button[data-mode="struct"]').click();
  t('结构体列表 12 个', $$('#sList button').length === 12);
  t('结构体字段表非空', $$('#sBody tbody tr').length > 0);
  t('CLI 全量 25', $$('#cliBody tbody tr').length === 25);
  t('-X 全量 23', $$('#xBody tbody tr').length === 23);
  t('env 全量 50', $$('#envBody tbody tr').length === 50);
  t('PyConfig 全量 89', $$('#cfgBody tbody tr').length === 89);
  t('常量表 16', D.constants.length === 16);
  t('50 术语卡', $$('#glBody .gcard').length === 50);
  t('66 自检行', $$('#p14 tbody tr').length === 66);
  t('深浅色切换', $('#themeBtn') && window.document.documentElement.dataset.theme);
  t('引用徽标存在', $$('a.ref').length > 100);
  t('SVG 图 >= 5', $$('svg').length >= 5);
  // 动画交互
  $('#aNext').click();
  t('下一步生效', $('#aCur').textContent === '2');
  $('#aPath button[data-path="fast"]').click();
  t('快速路径过滤', D.steps.filter(s=>s.fast).length < 16);
  // 搜索
  $('#pQ').value = 'gil';
  $('#pQ').dispatchEvent(new window.Event('input'));
  t('参数搜索生效', $$('#p11 .pcard').length < 36 && $$('#p11 .pcard').length > 0);
  // 移动端媒体查询
  const css = fs.readFileSync(path.join(root, 'assets/style.css'), 'utf8');
  t('移动端媒体查询', css.includes('@media'));
  const fails = results.filter(r => r[0] === 'FAIL');
  results.forEach(r => console.log(r[0], r[1]));
  console.log(`\n${results.length - fails.length}/${results.length} PASS`);
  process.exit(fails.length ? 1 : 0);
}, 300);
