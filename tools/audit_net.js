#!/usr/bin/env node
/**
 * [ovn-kube-ovn] 无浏览器环境下的渲染 + 交互审计
 *
 * 为什么需要这个：本机没有 chromium / playwright，无法截图或跑真实浏览器。
 * 但「页面点了会不会炸」「有没有 undefined / NaN 漏到屏幕上」「动画步进与筛选
 * 会不会越界」这几类问题，用 DOM 桩就能查出来。
 *
 * 桩的三条关键经验（都踩过）：
 *   1. document.addEventListener 必须真的收集并派发——动画与 tab 全靠事件委托，
 *      不派发就只测到静态渲染，交互路径一行没覆盖。
 *   2. 委托 handler 里第一件事是 e.target.closest(...)，桩的 target 必须有它，
 *      否则第一个 handler（复制徽标）就抛 TypeError，后面的全不执行。
 *   3. $$() 默认走 document.querySelectorAll，不是元素上的。
 *      想验「当前 tab 高亮」得把子按钮挂到 document 上，挂在元素上验证不了。
 *
 * 断言口径：徽标按设计只显示「仓库 · 路径最后两段:行号」，不含符号名。
 * 断言时用 data-full 里的完整 loc，别去正文里找符号名。
 *
 * 用法：  node tools/audit_net.js
 * 前置：  python3 tools/build_net.py（读的是 source/ 下的产物，不依赖 hexo generate）
 */
const path=require('path');
const fs=require('fs');
const BASE=path.join(__dirname,'../source/course/ovn-kube-ovn')+'/';
const SELECT_IDS=new Set(['#pM','#pR','#fC']);
const els={};
const docHandlers={};
const mk=(id)=>({id,innerHTML:'',_t:'',get textContent(){return this._t},set textContent(v){this._t=v==null?'':String(v)},
 dataset:{},style:{},value:SELECT_IDS.has(id)?'all':'',_disabled:false,
 classList:{_s:new Set(),add(...c){c.forEach(x=>this._s.add(x))},remove(...c){c.forEach(x=>this._s.delete(x))},
   toggle(c,v){v===undefined?(this._s.has(c)?this._s.delete(c):this._s.add(c)):(v?this._s.add(c):this._s.delete(c))},contains(c){return this._s.has(c)}},
 appendChild(c){(this.children=this.children||[]).push(c)},children:[],
 addEventListener(ev,f){(docHandlers['el:'+id+':'+ev]=docHandlers['el:'+id+':'+ev]||[]).push(f)},
 querySelector(){return null},querySelectorAll(){return []},getAttribute(){return ''},closest(){return null},
 onclick:null,oninput:null,onchange:null,
 get disabled(){return this._disabled},set disabled(v){this._disabled=!!v}});
const winHandlers={};
global.window={matchMedia:()=>({matches:false}),scrollTo(){},
  addEventListener(ev,f){(winHandlers[ev]=winHandlers[ev]||[]).push(f)}};
global.location={hash:'#m2',search:''};
// document 级委托：app.js 的动画/tab 全靠它，桩必须真的派发
global.document={documentElement:{dataset:{}},readyState:'complete',
  addEventListener(ev,f){(docHandlers[ev]=docHandlers[ev]||[]).push(f)},
  createElement:mk,body:{appendChild(){},innerHTML:''},
  querySelector(s){return els[s]||(els[s]=mk(s))},querySelectorAll(){return []},
  getElementById(id){return els['#'+id]||(els['#'+id]=mk(id))}};
global.navigator={clipboard:null};
global.localStorage={getItem(){return null},setItem(){}};
global.requestAnimationFrame=(f)=>f();
let tickFn=null; global.setInterval=(f)=>{tickFn=f;return 1};global.clearInterval=()=>{tickFn=null};
global.setTimeout=()=>0;global.clearTimeout=()=>{};
global.URLSearchParams=class{constructor(){return {get(){return null}}}};
eval(fs.readFileSync(BASE+'assets/data.js','utf8'));
eval(fs.readFileSync(BASE+'assets/app.js','utf8'));

const A=(s)=>els[s]||{innerHTML:'',textContent:'',style:{},disabled:false};
let fail=0;
const ok=(c,m)=>{ console.log((c?'  ok  ':'  FAIL')+'  '+m); if(!c) fail++; };
const leak=(h)=>/undefined|NaN|\[object Object\]/.test(h);
const fire=(ev,target)=>{
  // 所有 handler 都先调 e.target.closest(...)，桩必须保证它存在。
  // 缺了就会在第一个 handler（复制徽标）里抛 TypeError，后面的 handler 全不执行。
  if(!target.closest) target.closest=()=>null;
  if(!target.classList) target.classList={_s:new Set(),add(){},remove(){},toggle(){},contains(){return false}};
  (docHandlers[ev]||[]).forEach(f=>f({target}));
};
const btn=(props,closestSel)=>({id:'',dataset:props.dataset||{},classList:{_s:new Set(),add(x){this._s.add(x)},remove(x){this._s.delete(x)},toggle(x,v){v?this._s.add(x):this._s.delete(x)},contains(x){return this._s.has(x)}},className:props.className||'',
  _closest:(s)=>closestSel?{dataset:props.dataset||{},classList:{toggle(){}},closest:()=>null}:null});

console.log('[1] 动画初始渲染（boot 已 activate m2）');
const dots=(A('#aDots').innerHTML.match(/class="dot/g)||[]).length;
ok(dots===15,`aDots 15 个点（实际 ${dots}）`);
ok(A('#aCur').textContent==='1',`aCur=1（实际 ${A('#aCur').textContent}）`);
ok(A('#aPhase').textContent==='触发',`aPhase=触发（实际 ${A('#aPhase').textContent}）`);
ok(A('#aFill').style.width==='0%',`aFill 0%（实际 ${A('#aFill').style.width}）`);
ok(A('#aPrev').disabled===true,'aPrev 禁用');
ok(A('#aNext').disabled===false,'aNext 可用');
const phases=(A('#aPhases').innerHTML.match(/class="phase/g)||[]).length;
ok(phases===9,`aPhases 9 个阶段（实际 ${phases}）`);
const card1=A('#aCard').innerHTML;
ok(card1.includes('调 CNI 插件')&&card1.includes('kubelet'),'第 1 段 = kubelet 调 CNI 插件');
ok(!leak(card1),'aCard 无泄漏');
ok(card1.includes('cmd/cni/cni.go:42'),'第 1 段带源码徽标');
ok(/class="phase on"/.test(A('#aPhases').innerHTML),'当前阶段高亮');

console.log('[2] 步进');
const next=A('#aNext');
fire('click',{id:'aNext'});
ok(A('#aCur').textContent==='2',`点下一步 → 第 2 段（实际 ${A('#aCur').textContent}）`);
ok(A('#aCard').innerHTML.includes('PrepareOnly'),'第 2 段内容正确');
ok(A('#aFill').style.width!=='0%',`aFill 前进（${A('#aFill').style.width}）`);
ok(A('#aPrev').disabled===false,'aPrev 解除禁用');
// 走到最后
let guard=0;
while(A('#aNext').disabled===false && guard++<30) fire('click',{id:'aNext'});
ok(A('#aCur').textContent==='15',`走到第 15 段（实际 ${A('#aCur').textContent}）`);
ok(A('#aNext').disabled===true,'末段 aNext 禁用');
ok(A('#aFill').style.width==='100%',`aFill 100%（实际 ${A('#aFill').style.width}）`);
ok(A('#aCard').innerHTML.includes('Geneve'),'第 15 段 = Geneve 隧道');
ok(A('#aCard').innerHTML.includes('fast-tag'),'第 15 段带「稳态也走」标记');
ok(!leak(A('#aCard').innerHTML),'末段无泄漏');
// 上一步
fire('click',{id:'aPrev'});
ok(A('#aCur').textContent==='14',`上一步 → 14（实际 ${A('#aCur').textContent}）`);
ok(A('#aCard').innerHTML.includes('ovs:lib/dpif.c:1025'),'第 14 段徽标 = ovs:lib/dpif.c:1025');

console.log('[3] 重置');
fire('click',{id:'aReset'});
ok(A('#aCur').textContent==='1',`重置 → 第 1 段（实际 ${A('#aCur').textContent}）`);
ok(A('#aFill').style.width==='0%','aFill 归零');

console.log('[4] 快路径筛选');
const pathBtn=(p)=>({id:'',dataset:{path:p},className:'',classList:{_s:new Set(),add(x){this._s.add(x)},remove(x){this._s.delete(x)},toggle(x,v){v?this._s.add(x):this._s.delete(x)},contains(x){return this._s.has(x)}},
  closest:(s)=>s==='#aPath button'?{dataset:{path:p},classList:{toggle(){}}}:null});
fire('click',pathBtn('fast'));
const dim=(A('#aDots').innerHTML.match(/class="dot [^"]*skip/g)||[]).length;
ok(dim===13,`快路径下 13 个点变灰（实际 ${dim}）`);
ok(A('#aCur').textContent==='14',`快路径首段 = 第 14 段（实际 ${A('#aCur').textContent}）`);
ok(A('#aNext').disabled===false,'快路径 aNext 可用');
guard=0; while(A('#aNext').disabled===false && guard++<10) fire('click',{id:'aNext'});
ok(A('#aCur').textContent==='15',`快路径末段 = 15（实际 ${A('#aCur').textContent}）`);
ok(A('#aNext').disabled===true,'快路径末段 aNext 禁用');
fire('click',pathBtn('normal'));
ok(A('#aCur').textContent==='1','切回全流程回到第 1 段');
ok((A('#aDots').innerHTML.match(/skip/g)||[]).length===0,'全流程无变灰点');

console.log('[5] 点圆点跳段');
fire('click',{id:'',className:'dot',classList:{contains(){return true}},dataset:{i:'7'},closest:()=>null});
ok(A('#aCur').textContent==='8',`点第 8 个圆点 → 第 8 段（实际 ${A('#aCur').textContent}）`);
ok(A('#aCard').innerHTML.includes('ovn:northd/lflow-mgr.c:288')&&A('#aCard').innerHTML.includes('ovn-northd'),'第 8 段 = northd 编译（徽标 lflow-mgr.c:288）');
// 快路径下点一个被跳过的点：应该跳不过去
fire('click',pathBtn('fast'));
fire('click',{id:'',className:'dot',classList:{contains(){return true}},dataset:{i:'2'},closest:()=>null});
ok(A('#aCur').textContent==='14',`快路径下点被跳过的第 3 段 → 位置不变（实际 ${A('#aCur').textContent}）`);
fire('click',pathBtn('normal'));

console.log('[6] 自动播放');
fire('click',{id:'aReset'});
fire('click',{id:'aPlay'});
ok(A('#aPlay').textContent.includes('暂停'),`播放中按钮显示暂停（实际 ${A('#aPlay').textContent}）`);
ok(typeof tickFn==='function','定时器已装');
if(tickFn){ tickFn(); }
ok(A('#aCur').textContent==='2',`tick 一次 → 第 2 段（实际 ${A('#aCur').textContent}）`);
fire('click',{id:'aPlay'});
ok(A('#aPlay').textContent.includes('自动播放'),'再点一次停止');
ok(tickFn===null,'定时器已清');
// 播到最后会自动停
fire('click',{id:'aReset'});
fire('click',{id:'aPlay'});
guard=0; while(tickFn && guard++<30) tickFn();
ok(A('#aCur').textContent==='15'&&tickFn===null,`播到末段自动停（段=${A('#aCur').textContent}, timer=${tickFn}）`);

console.log('[7] 速度切换');
fire('click',{id:'aReset'});
const spBtn=(s)=>({id:'',dataset:{speed:s},className:'',classList:{_s:new Set(),add(x){this._s.add(x)},remove(x){this._s.delete(x)},toggle(x,v){v?this._s.add(x):this._s.delete(x)},contains(x){return this._s.has(x)}},
  closest:(s2)=>s2==='#aSpeed button'?{dataset:{speed:s},classList:{toggle(){}}}:null});
fire('click',spBtn('fast'));
ok(true,'速度切换不抛错');

console.log('[8] 切页停播');
fire('click',{id:'aPlay'});
ok(tickFn!==null,'播放中');
(winHandlers['hashchange']||[]).forEach(f=>f());
// hash 仍是 m2（桩里没改），所以不会停；这里改 hash 再触发
location.hash='#m1';
(winHandlers['hashchange']||[]).forEach(f=>f());
ok(tickFn===null,'切到 m1 后定时器已清');

console.log('[9] 全量注册表 tab（handler 挂在 #fTab 元素上，非 document 委托）');
// app.js 用 $$("#fTab button") 给当前 tab 加 on 类。真实 DOM 里 #fTab 有 3 个子 button，
// 桩必须提供 querySelectorAll 返回它们，否则 on 类的切换验证不了。
const tabBtns=['ovsOtherConfig','ovnOptions','kubeovnFlags'].map(t=>({dataset:{tab:t},
  classList:{_s:new Set(),add(x){this._s.add(x)},remove(x){this._s.delete(x)},
    toggle(x,v){v?this._s.add(x):this._s.delete(x)},contains(x){return this._s.has(x)}}}));
// app.js 的 $$ 默认走 document.querySelectorAll，不是元素上的。桩要在 document 上挂钩。
global.document.querySelectorAll=(sel)=>sel==='#fTab button'?tabBtns:[];
const clickTab=(t)=>{
  const b=tabBtns.find(x=>x.dataset.tab===t);
  els['#fTab'].onclick({target:{closest:()=>b}});
};
const before=A('#fCnt').textContent;
clickTab('ovnOptions');
ok(A('#fCnt').textContent==='53 / 53',`切 OVN 选项 53（实际 ${A('#fCnt').textContent}）`);
ok(A('#fBody').innerHTML.includes('ovnsb-db'),'含 ovnsb-db');
ok(A('#fC').innerHTML.includes('ovn-northd'),'组件下拉已重建');
ok(tabBtns[1].classList.contains('on')&&!tabBtns[0].classList.contains('on'),'on 类移到 OVN 选项');
ok(A('#fBody').innerHTML.includes('OVN_DAEMON_LONG_OPTIONS')||A('#fBody').innerHTML.includes('long_options'),'宏来源列有内容');
clickTab('kubeovnFlags');
ok(A('#fCnt').textContent==='126 / 126',`切 kube-ovn 126（实际 ${A('#fCnt').textContent}）`);
ok(tabBtns[2].classList.contains('on')&&!tabBtns[1].classList.contains('on'),'on 类移到 kube-ovn');
clickTab('ovsOtherConfig');
ok(A('#fCnt').textContent===before,'切回 other_config 复原');
ok(tabBtns[0].classList.contains('on'),'on 类回到 other_config');
// 搜索框在切 tab 后仍绑定同一个 redrawFlags
const fQ=els['#fQ'];
fQ.value='max'; fQ.oninput({target:fQ});
ok(!A('#fCnt').textContent.startsWith('136 / 136'),`other_config 搜 max 收窄（${A('#fCnt').textContent}）`);
fQ.value=''; fQ.oninput({target:fQ});
// 组件下拉在 ovnOptions 下能筛
clickTab('ovnOptions');
const fC=els['#fC']; fC.value='ovn-northd'; fC.onchange({target:fC});
ok(A('#fCnt').textContent==='15 / 53',`OVN 筛 northd = 15（实际 ${A('#fCnt').textContent}）`);
fC.value='all'; fC.onchange({target:fC});
clickTab('ovsOtherConfig');

console.log('[10] 全景图节点点击');
const node=(m,name)=>({dataset:{m,name},classList:{_s:new Set(),add(x){this._s.add(x)},remove(x){this._s.delete(x)},toggle(x,v){v?this._s.add(x):this._s.delete(x)},contains(x){return this._s.has(x)}},
  closest:(s)=>s==='.arch .node'?{dataset:{m,name},classList:{add(){},remove(){},toggle(){}},closest:()=>null}:null});
const h0=location.hash;
fire('click',node('m5','ovn-northd'));
ok(location.hash==='#m5',`点 ovn-northd → #m5（实际 ${location.hash}）`);
fire('mouseover',node('m6','datapath'));
ok(A('#crumb').innerHTML.includes('datapath'),`悬停更新面包屑（${A('#crumb').innerHTML}）`);
ok(A('#crumb').innerHTML.includes('06'),'面包屑带节号');

console.log();
console.log(fail?('!! '+fail+' 项失败'):'OK: 动画与交互全部通过');
process.exit(fail?1:0);
