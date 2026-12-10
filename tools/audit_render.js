#!/usr/bin/env node
/**
 * [kubevirt-internals] 无浏览器环境下的渲染 + 交互审计
 *
 * 为什么需要这个：
 *   本机没有 chromium / playwright，无法截图或跑真实浏览器。
 *   但「页面点了会不会炸」「有没有 undefined / NaN 漏到屏幕上」
 *   「数字和脚本扫出来的是否一致」这几类问题，用 DOM 桩就能查出来。
 *
 * 桩的两条关键经验（都踩过）：
 *   1. <select> 在真实浏览器里默认选中第一个 option，桩若给空串，
 *      筛选类页面会渲染成 0 行，被误判为「页面是空的」。
 *      但 <input type=search> 必须保持空串，否则搜索型页面筛出 0 条。
 *   2. app.js 把内容渲染进子容器（#pBody / #fBody / #gBody / #glBody / #sBody），
 *      只量 section 的 innerHTML 会误判成空页。子容器要单独报告。
 *
 * 用法：  node tools/audit_render.js
 * 前置：  先跑 npx hexo generate（读的是 public/ 下的产物，不是 source/）
 */
const fs = require('fs');
const path = require('path');

const BASE = path.join(__dirname, '../public/course/kubevirt-internals') + '/';

// ---------- DOM 桩 ----------
const store = {};
// 真实浏览器里 <select> 会选中第一个 option。这里按 id 列出哪些是 select。
const SELECT_IDS = new Set(['#gD', '#pS', '#pC', '#fC', '#sSort']);

function makeEl(id) {
  return {
    id,
    innerHTML: '',
    // 真实 DOM 的 textContent 是 DOMString，赋数字会被转成字符串。
    // 桩若原样存数字，`textContent === '2'` 会永远是 false，
    // 测出来的「不相等」全是假阳性。用 getter/setter 保持保真。
    _text: '',
    get textContent() { return this._text; },
    set textContent(v) { this._text = v === null || v === undefined ? '' : String(v); },
    value: SELECT_IDS.has(id) ? 'all' : '',
    dataset: {},
    style: {},
    children: [],
    classList: {
      _s: new Set(),
      add(...c) { c.forEach(x => this._s.add(x)); },
      remove(...c) { c.forEach(x => this._s.delete(x)); },
      toggle(c, v) {
        v === undefined
          ? (this._s.has(c) ? this._s.delete(c) : this._s.add(c))
          : (v ? this._s.add(c) : this._s.delete(c));
      },
      contains(c) { return this._s.has(c); },
    },
    appendChild(c) { this.children.push(c); },
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    getAttribute() { return ''; },
    setAttribute() {},
    focus() {}, blur() {}, scrollIntoView() {},
    closest() { return null; },
  };
}

const PAGE_IDS = ['p0', 'm1', 'm2', 'm3', 'm4', 'm5', 'm6', 'm7', 'm8', 'm9',
                  'p10', 'p11', 'p12', 'p13', 'p14'];
PAGE_IDS.forEach(id => { store['#' + id] = makeEl('#' + id); });

// 事件收集器：app.js 用 document.addEventListener 做事件委托，
// 桩里先记下来，测试时手动 fire。
const docL = {};
const winL = {};

global.window = {
  KV: null,
  matchMedia: () => ({ matches: false }),
  addEventListener(t, f) { (winL[t] = winL[t] || []).push(f); },
  scrollTo() {},
  requestAnimationFrame(f) { f && f(); },
  location: { search: '', hash: '', href: '' },
};
global.document = {
  readyState: 'complete',
  documentElement: { dataset: {} },
  body: { appendChild() {}, innerHTML: '', classList: makeEl('body').classList },
  // 懒创建：app.js 会往大量元素写 innerHTML，返回 null 只会让审计自己报错
  querySelector: s => (store[s] = store[s] || makeEl(s)),
  querySelectorAll: () => [],
  getElementById: id => (store['#' + id] = store['#' + id] || makeEl('#' + id)),
  createElement: () => makeEl('tmp'),
  addEventListener(t, f) { (docL[t] = docL[t] || []).push(f); },
};
global.location = window.location;
global.localStorage = { getItem: () => null, setItem: () => {} };
global.URLSearchParams = class { constructor() {} get() { return null; } };
global.navigator = { clipboard: null };
global.requestAnimationFrame = f => f && f();
global.setInterval = () => 0;
global.clearInterval = () => {};
global.setTimeout = () => 0;
global.clearTimeout = () => {};
global.Node = class {};

// ---------- 加载 ----------
const fails = [];
try { eval(fs.readFileSync(BASE + 'assets/data.js', 'utf8')); }
catch (e) { fails.push('data.js: ' + e.message); }
try { eval(fs.readFileSync(BASE + 'assets/app.js', 'utf8')); }
catch (e) { fails.push('app.js: ' + e.message); }
if (fails.length) {
  console.log('!! 加载失败\n   ' + fails.join('\n   '));
  process.exit(1);
}

const fire = (map, type, ev) => {
  (map[type] || []).forEach(f => {
    try { f(ev); } catch (e) { console.log(`   !! ${type} 处理器异常: ${e.message}`); }
  });
};
const q = s => document.querySelector(s);
const html = s => q(s).innerHTML;
const noCL = { add() {}, remove() {}, toggle() {}, contains() { return false; } };
// 点击桩必须带 closest：app.js 用 closest 做事件委托，
// 缺了它会连累所有处理器抛异常（而异常被捕获后只打印，容易淹没真问题）。
const clickId = id => fire(docL, 'click', {
  target: { id, classList: noCL, dataset: {}, style: {}, closest: () => null },
  preventDefault() {},
});
const clickEl = el => fire(docL, 'click', {
  target: Object.assign({ classList: noCL, dataset: {}, style: {}, innerHTML: '', closest: () => null }, el),
  preventDefault() {},
});

let problems = 0;
const bad = msg => { console.log('!! ' + msg); problems++; };

// ---------- 1. 页面渲染完整性 ----------
console.log('=== 1. 页面渲染 ===');
function balance(h, name) {
  for (const t of ['div', 'ul', 'ol', 'table', 'tr', 'td', 'section', 'span', 'p']) {
    const a = (h.match(new RegExp('<' + t + '\\b', 'g')) || []).length;
    const b = (h.match(new RegExp('</' + t + '>', 'g')) || []).length;
    if (a !== b) bad(`${name} <${t}> 不平衡: ${a} 开 / ${b} 闭`);
  }
  for (const b of ['[object Object]', 'NaN', 'undefined']) {
    if (h.includes(b)) {
      const i = h.indexOf(b);
      bad(`${name} 含「${b}」: ...${h.slice(Math.max(0, i - 50), i + 30).replace(/\s+/g, ' ')}...`);
    }
  }
}

let total = 0;
PAGE_IDS.forEach(id => {
  const h = html('#' + id);
  total += h.length;
  balance(h, id);
  console.log(`   ${id.padEnd(4)} ${String(h.length).padStart(6)}`);
});
console.log(`   合计 ${total} 字符`);

// 子容器单独报告：有些页只渲染骨架，内容在子容器里
console.log('\n   渲染进子容器的主机:');
Object.keys(store).forEach(k => {
  const el = store[k];
  if (!el || !el.innerHTML || el.innerHTML.length < 200) return;
  if (PAGE_IDS.includes(k.replace('#', ''))) return;
  if (k === '#nav') return;
  console.log(`   ${k.padEnd(12)} ${String(el.innerHTML.length).padStart(6)}`);
});

// ---------- 2. 引用徽标 ----------
console.log('\n=== 2. 引用徽标（data-full）===');
let gBadge = 0, gAbnormal = 0;
['m1', 'm2', 'm3', 'm4', 'm5', 'm6', 'm7', 'm8', 'm9'].forEach(id => {
  const bs = [...html('#' + id).matchAll(/data-full="([^"]+)"/g)].map(m => m[1]);
  const noLine = bs.filter(b => !/:\d+$/.test(b));
  // 根目录文件（Makefile 之类）本来就没斜杠，不算异常
  const noPath = bs.filter(b => !b.includes('/') && !/^[A-Z][\w.-]*:\d+$/.test(b));
  gBadge += bs.length;
  gAbnormal += noLine.length + noPath.length;
  console.log(`   ${id.padEnd(4)} ${String(bs.length).padStart(3)} 条  无行号 ${noLine.length}  无路径 ${noPath.length}`);
  noLine.forEach(b => bad(`${id} 缺行号: ${b}`));
  noPath.forEach(b => bad(`${id} 缺路径: ${b}`));
});
console.log(`   合计 ${gBadge} 条，异常 ${gAbnormal}`);

// ---------- 3. 占位符残留 ----------
console.log('\n=== 3. 占位符残留 ===');
const all = PAGE_IDS.map(id => html('#' + id)).join('\n');
['{CFG}', '{LIST}', '{CMD}', '{RT}', '{TF}', 'TODO', 'FIXME', 'lorem']
  .forEach(k => {
    const n = all.split(k).length - 1;
    if (n) bad(`残留 ${k} × ${n}`);
    else console.log(`   ${k.padEnd(8)} 0`);
  });

// ---------- 4. 自检页可信度标注 ----------
console.log('\n=== 4. 自检页 ===');
const p14 = html('#p14');
const cnts = {};
['b-src', 'b-cmt', 'b-inf', 'b-unk'].forEach(c => {
  cnts[c] = (p14.split(`class="badge ${c}"`).length - 1);
});
const cards = [...p14.matchAll(/<div class="n"[^>]*>(\d+)<\/div><div class="l">([^<]+)</g)].map(m => [m[2], +m[1]]);
const cardSum = cards.reduce((a, c) => a + c[1], 0);
const rowCnt = cnts['b-src'] + cnts['b-cmt'] + cnts['b-inf'] + cnts['b-unk'];
console.log('   ' + cards.map(c => `${c[0]}=${c[1]}`).join('  '));
console.log(`   卡片合计 ${cardSum} / 表格行 ${rowCnt}`);
if (cardSum !== rowCnt) bad(`自检卡片合计 ${cardSum} ≠ 表格行数 ${rowCnt}`);
if (cnts['b-cmt'] === 0) bad('「注释说明」档为空——注释原话是比源码支撑更硬的证据，不该一条都没有');

// ---------- 5. 动画交互 ----------
console.log('\n=== 5. 主流程动画 ===');
window.location.hash = '#m2';
fire(winL, 'hashchange', { newURL: 'http://x/#m2' });
const dots = () => (html('#aDots').match(/class="dot/g) || []).length;
const cur = () => q('#aCur').textContent;
const fill = () => q('#aFill').style.width;
console.log(`   进度点 ${dots()} / 当前 ${cur()} / 进度 ${fill()}`);
if (dots() !== 13) bad(`进度点应为 13，实际 ${dots()}`);

clickId('aNext');
if (cur() !== '2') bad(`下一步后应为 2，实际 ${cur()}`);
clickId('aPrev');
if (cur() !== '1') bad(`上一步后应回到 1，实际 ${cur()}`);
for (let k = 0; k < 20; k++) clickId('aNext');
if (cur() !== '13') bad(`点到底应为 13，实际 ${JSON.stringify(cur())} (码点 ${[...cur()].map(c=>c.codePointAt(0))})`);
if (!fill().startsWith('100')) bad(`到底进度应为 100%，实际 ${fill()}`);
clickId('aReset');
if (cur() !== '1') bad(`重置后应为 1，实际 ${JSON.stringify(cur())} (码点 ${[...cur()].map(c=>c.codePointAt(0))})`);
console.log('   下一步/上一步/到底/重置 均正常');

// ---------- 6. 参数手册 ----------
console.log('\n=== 6. 参数手册 ===');
const pCards = () => (html('#pBody').match(/class="pcard"/g) || []).length;
const pNames = () => [...html('#pBody').matchAll(/class="nm">([^<]+)/g)].map(m => m[1]);
console.log(`   总数 ${pCards()} / ${q('#pCnt').textContent}`);
if (pCards() !== 52) bad(`参数卡片应为 52，实际 ${pCards()}`);

const pQ = q('#pQ');
pQ.value = 'virt-launcher';
pQ.oninput({ target: pQ });
console.log(`   搜 virt-launcher: ${pCards()}`);
if (pCards() >= 52) bad('搜索没生效');
pQ.value = '';
pQ.oninput({ target: pQ });

const pS = q('#pS');
pS.value = 'name';
pS.onchange({ target: pS });
const firstName = pNames()[0];
console.log(`   按名排序首项: ${firstName}`);
if (!firstName || !firstName.startsWith('--a')) bad(`按名排序首项异常: ${firstName}`);
pS.value = 'impact';
pS.onchange({ target: pS });

const pTrap = q('#pTrap');
pTrap.onclick({ target: pTrap });
const trapCnt = pCards();
console.log(`   只看易误解: ${trapCnt}`);
if (trapCnt === 52 || trapCnt === 0) bad(`易误解筛选异常: ${trapCnt}`);
pTrap.onclick({ target: pTrap });

// ---------- 7. flag 表 / gate 表 / 术语表 ----------
console.log('\n=== 7. 其他表 ===');
const rows = s => (html(s).match(/<tr>/g) || []).length - 1;
console.log(`   flag 表 ${rows('#fBody')} 行`);
if (rows('#fBody') !== 87) bad(`flag 应为 87 行，实际 ${rows('#fBody')}`);
const fQ = q('#fQ');
fQ.value = 'migration';
fQ.oninput({ target: fQ });
console.log(`   搜 migration: ${rows('#fBody')} 行`);
if (rows('#fBody') === 0) bad('flag 搜索无结果');
fQ.value = '';
fQ.oninput({ target: fQ });

console.log(`   gate 表 ${rows('#gBody')} 行`);
if (rows('#gBody') !== 93) bad(`gate 应为 93 行，实际 ${rows('#gBody')}`);
const gD = q('#gD');
gD.value = 'Alpha';
gD.onchange({ target: gD });
console.log(`   筛 Alpha: ${rows('#gBody')} 行 / ${q('#gCnt').textContent}`);
if (rows('#gBody') !== 35) bad(`Alpha gate 应为 35，实际 ${rows('#gBody')}`);
gD.value = 'all';
gD.onchange({ target: gD });

const gCards = () => (html('#glBody').match(/class="gcard"/g) || []).length;
console.log(`   术语表 ${gCards()} 张`);
if (gCards() !== 30) bad(`术语应为 30 张，实际 ${gCards()}`);
const glQ = q('#glQ');
glQ.value = 'migration';
glQ.oninput({ target: glQ });
console.log(`   搜 migration: ${gCards()} 张`);
glQ.value = '';
glQ.oninput({ target: glQ });

// ---------- 8. 结构体浏览器 / 主题 ----------
console.log('\n=== 8. 结构体浏览器 / 主题 ===');
const sRows = rows('#sBody');
console.log(`   字段行 ${sRows}（首个结构体 VirtualMachineInstanceSpec = 25）`);
if (sRows !== 25) bad(`首个结构体应为 25 字段，实际 ${sRows}`);

const themeBtn = q('#themeBtn');
themeBtn.onclick({});
const t1 = document.documentElement.dataset.theme;
themeBtn.onclick({});
const t2 = document.documentElement.dataset.theme;
console.log(`   主题切换: ${t1} → ${t2}`);
if (!t1 || t1 === t2) bad('主题切换无效');

// ---------- 9. 点击不炸 ----------
console.log('\n=== 9. 点击路径 ===');
clickEl({ id: '', closest: s => (s === 'a.ref' ? { getAttribute: () => 'pkg/virt-handler/vm.go:264', classList: noCL } : null) });
clickEl({ id: '', closest: s => (s === '.arch .node' ? { dataset: { m: 'm1', name: 'virt-handler' }, classList: noCL, style: {}, innerHTML: '' } : null) });
console.log('   引用徽标 / 架构图节点 均无异常');

// ---------- 汇总 ----------
console.log('\n' + '='.repeat(46));
if (problems) {
  console.log(`发现 ${problems} 处问题（见上方 !! 行）`);
  process.exit(1);
} else {
  console.log('全部通过');
}