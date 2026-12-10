---
title: "KubeVirt 虚拟机卡死排查"
date: 2026-12-01 15:18:00
permalink: page/kubevirt/
---

<p>2026-11-06 一次生产环境虚拟机集体卡死的完整记录。按「先看现象 → 再定位 → 最后取证」的顺序组织，脚本可以直接拿去用。</p>
<h2 id="文档"><a href="#文档" class="headerlink" title="文档"></a>文档</h2><table>
<thead>
<tr>
<th>文档</th>
<th>什么时候看</th>
</tr>
</thead>
<tbody><tr>
<td><a href="/page/kubevirt-triage/">排查手册</a></td>
<td><strong>先看这个</strong>。从现象到根因的排查路径，每一步给判断依据</td>
</tr>
<tr>
<td><a href="/page/kubevirt-report/">故障报告</a></td>
<td>复盘用。时间线、影响面、根因分析、修复措施</td>
</tr>
<tr>
<td><a href="/page/kubevirt-promql/">PromQL 查询语句</a></td>
<td>定位阶段抄表达式用。按「节点 &#x2F; 虚拟机 &#x2F; 存储 &#x2F; 网络」分组</td>
</tr>
</tbody></table>
<h2 id="六个脚本"><a href="#六个脚本" class="headerlink" title="六个脚本"></a>六个脚本</h2><p>在 <a href="https://github.com/Clannadcc/wiki/tree/main/kubevirt-vm-hang-20261106">wiki 仓库</a> 里，可直接下载：</p>
<table>
<thead>
<tr>
<th>脚本</th>
<th>用途</th>
</tr>
</thead>
<tbody><tr>
<td><code>vm-hang-all-in-one.sh</code></td>
<td>一键跑完整取证，产出可直接贴进报告的目录</td>
</tr>
<tr>
<td><code>vm-hang-triage.sh</code></td>
<td>单机快速分诊：先判断是计算、存储还是网络</td>
</tr>
<tr>
<td><code>cluster-hang-triage.sh</code></td>
<td>集群级分诊：确认是全局故障还是单节点</td>
</tr>
<tr>
<td><code>vm-volume-map.sh</code></td>
<td>虚拟机 → PVC → PV → 后端存储的映射关系</td>
</tr>
<tr>
<td><code>probe-prometheus.sh</code></td>
<td>探测 Prometheus 可达性与指标完整性</td>
</tr>
<tr>
<td><code>prometheus-external-access.yaml</code></td>
<td>临时把 Prometheus 暴露出来（用完记得撤）</td>
</tr>
</tbody></table>
<h2 id="一句话结论"><a href="#一句话结论" class="headerlink" title="一句话结论"></a>一句话结论</h2><blockquote><span class="custom-blockquote-svg"><svg width="24" height="24" viewBox="0 0 24 24" fill="" xmlns="http://www.w3.org/2000/svg" data-reactroot="">
<path fill="" d="M22 12C22 6.5 17.5 2 12 2C6.5 2 2 6.5 2 12C2 17.5 6.5 22 12 22C13.8 22 15.5 21.5 17 20.6L22 22L20.7 17C21.5 15.5 22 13.8 22 12Z" undefined="1"></path>
<path fill="" d="M15.97 11.5H16.04C17.12 11.5 18 12.38 18 13.47V13.53C18 14.62 17.12 15.5 16.03 15.5H15.96C14.88 15.5 14 14.62 14 13.53V13.46C14 12.38 14.88 11.5 15.97 11.5Z" undefined="1"></path>
<path fill="" d="M7.97 11.5H8.04C9.12 11.5 10 12.38 10 13.47V13.53C10 14.62 9.12 15.5 8.03 15.5H7.97C6.88 15.5 6 14.62 6 13.53V13.46C6 12.38 6.88 11.5 7.97 11.5Z" undefined="1"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M17 8.5C15.23 8.97 14.07 10.84 14.01 13.27C14 13.33 14 13.4 14 13.47V13.5"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M9 8.5C7.23 8.97 6.07 10.84 6.01 13.27C6 13.33 6 13.4 6 13.47V13.5"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M15.97 11.5H16.04C17.12 11.5 18 12.38 18 13.47V13.53C18 14.62 17.12 15.5 16.03 15.5H15.96C14.88 15.5 14 14.62 14 13.53V13.46C14 12.38 14.88 11.5 15.97 11.5Z"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M7.97 11.5H8.04C9.12 11.5 10 12.38 10 13.47V13.53C10 14.62 9.12 15.5 8.03 15.5H7.97C6.88 15.5 6 14.62 6 13.53V13.46C6 12.38 6.88 11.5 7.97 11.5Z"></path>
</svg>
</span><p>卡死的直接原因是存储后端 IO 挂起，<code>virt-launcher</code> 进程进入不可中断睡眠（D 状态），导致 QEMU 无法响应。<br>判断依据不是「虚拟机没响应」，而是 <code>ps</code> 里那一列 <code>D</code>——<strong>先看进程状态，再看日志</strong>。</p></blockquote>
<h2 id="三条经验"><a href="#三条经验" class="headerlink" title="三条经验"></a>三条经验</h2><ol>
<li><strong>别急着重启</strong>。D 状态进程杀不掉，重启只会让现场消失，取证窗口一旦关闭就再也拿不到。</li>
<li><strong>先固化时间线</strong>。<code>kubectl get events --sort-by=.lastTimestamp</code> 比任何日志都好用。</li>
<li><strong>区分「卡」和「慢」</strong>。卡死是状态不再推进，慢是推进得慢——两者的排查路径完全不同。</li>
</ol>

