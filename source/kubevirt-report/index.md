---
title: "KubeVirt 虚拟机批量卡死故障报告"
date: 2026-11-09 15:47:00
permalink: page/kubevirt-report/
---

<table>
<thead>
<tr>
<th>项目</th>
<th>内容</th>
</tr>
</thead>
<tbody><tr>
<td>报告日期</td>
<td>2026-11-09</td>
</tr>
<tr>
<td>故障时间</td>
<td>2026-11-06 10:17 – 11:15（三个波次）</td>
</tr>
<tr>
<td>影响集群</td>
<td>UniOS V1 (1.0.2503) &#x2F; Kubernetes v1.31.1 &#x2F; KubeVirt v1.6.2.8</td>
</tr>
<tr>
<td>节点</td>
<td>node01 (172.16.10.11)、node02 (172.16.10.12)、node03 (172.16.10.13)</td>
</tr>
<tr>
<td>命名空间</td>
<td>vm-188e1ac</td>
</tr>
<tr>
<td>影响范围</td>
<td>15 台虚拟机中 7 台卡死，人工重启后恢复</td>
</tr>
<tr>
<td>当前状态</td>
<td>已恢复；根因主链路已定位，存储侧触发源待厂商确认</td>
</tr>
</tbody></table>
<hr>
<h2 id="一、结论摘要"><a href="#一、结论摘要" class="headerlink" title="一、结论摘要"></a>一、结论摘要</h2><p><strong>根因不在 Kubernetes，也不在 KubeVirt。</strong></p>
<p>故障由 <strong>iSCSI 存储连接被对端重置（<code>ret:-104</code>，即 ECONNRESET）</strong> 触发，导致虚拟机磁盘 I&#x2F;O 通道中断；KubeVirt 磁盘默认的 <code>errorPolicy: stop</code> 策略在 I&#x2F;O 出错时<strong>主动暂停整个虚拟机</strong>，表现为彻底卡死、无法登录、不会自愈。随后 CSI 重新挂载卷、qemu 重新打开块设备时与旧持有者冲突，触发内核 <code>VFS: Open an exclusive opened block device</code> 告警。</p>
<p>三个节点同时受影响，原因是<strong>超融合架构</strong>：三个节点既是计算节点又是 iSCSI 存储目标端（<code>xmsServers = 192.168.1.11/12/13</code> 即三个节点自身的存储网 IP），每个卷的三条路径分别指向三个节点，任一节点的存储服务异常会波及全局。</p>
<hr>
<h2 id="二、影响范围"><a href="#二、影响范围" class="headerlink" title="二、影响范围"></a>二、影响范围</h2><h3 id="受影响的-7-台虚拟机"><a href="#受影响的-7-台虚拟机" class="headerlink" title="受影响的 7 台虚拟机"></a>受影响的 7 台虚拟机</h3><table>
<thead>
<tr>
<th>虚拟机</th>
<th>节点</th>
<th>数据盘</th>
<th>重启波次</th>
</tr>
</thead>
<tbody><tr>
<td>i-b029di3l</td>
<td>node01</td>
<td>vol-ywknjjc6 (100Gi)</td>
<td>第一波 ~10:19</td>
</tr>
<tr>
<td>i-6hwhsmfc</td>
<td>node02</td>
<td>vol-v8a512o8 (<strong>500Gi</strong>)</td>
<td>第二波 ~10:58</td>
</tr>
<tr>
<td>i-ju7dfecj</td>
<td>node02</td>
<td>3 × 200Gi</td>
<td>第二波 ~10:58</td>
</tr>
<tr>
<td>i-504e2hx1</td>
<td>node01</td>
<td>vol-beno2c5r (<strong>500Gi</strong>)</td>
<td>第三波 ~11:15</td>
</tr>
<tr>
<td>i-g6k3vm7u</td>
<td>node01</td>
<td>3 × 200Gi</td>
<td>第三波 ~11:12</td>
</tr>
<tr>
<td>i-m37rsd0e</td>
<td>node03</td>
<td>vol-cii9j1kq (<strong>500Gi</strong>)</td>
<td>第三波 ~11:13</td>
</tr>
<tr>
<td>i-usg1goc6</td>
<td>node02</td>
<td>img-vm-irzd49zl (20Gi)</td>
<td>当日 16:12</td>
</tr>
</tbody></table>
<h3 id="未受影响的-8-台"><a href="#未受影响的-8-台" class="headerlink" title="未受影响的 8 台"></a>未受影响的 8 台</h3><p>全部位于 node03，连续运行 17 天无异常。<strong>node03 的内核日志在整个故障窗口内没有任何 iSCSI 异常记录</strong>，与”未受影响”完全一致。</p>
<blockquote><span class="custom-blockquote-svg"><svg width="24" height="24" viewBox="0 0 24 24" fill="" xmlns="http://www.w3.org/2000/svg" data-reactroot="">
<path fill="" d="M22 12C22 6.5 17.5 2 12 2C6.5 2 2 6.5 2 12C2 17.5 6.5 22 12 22C13.8 22 15.5 21.5 17 20.6L22 22L20.7 17C21.5 15.5 22 13.8 22 12Z" undefined="1"></path>
<path fill="" d="M15.97 11.5H16.04C17.12 11.5 18 12.38 18 13.47V13.53C18 14.62 17.12 15.5 16.03 15.5H15.96C14.88 15.5 14 14.62 14 13.53V13.46C14 12.38 14.88 11.5 15.97 11.5Z" undefined="1"></path>
<path fill="" d="M7.97 11.5H8.04C9.12 11.5 10 12.38 10 13.47V13.53C10 14.62 9.12 15.5 8.03 15.5H7.97C6.88 15.5 6 14.62 6 13.53V13.46C6 12.38 6.88 11.5 7.97 11.5Z" undefined="1"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M17 8.5C15.23 8.97 14.07 10.84 14.01 13.27C14 13.33 14 13.4 14 13.47V13.5"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M9 8.5C7.23 8.97 6.07 10.84 6.01 13.27C6 13.33 6 13.4 6 13.47V13.5"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M15.97 11.5H16.04C17.12 11.5 18 12.38 18 13.47V13.53C18 14.62 17.12 15.5 16.03 15.5H15.96C14.88 15.5 14 14.62 14 13.53V13.46C14 12.38 14.88 11.5 15.97 11.5Z"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M7.97 11.5H8.04C9.12 11.5 10 12.38 10 13.47V13.53C10 14.62 9.12 15.5 8.03 15.5H7.97C6.88 15.5 6 14.62 6 13.53V13.46C6 12.38 6.88 11.5 7.97 11.5Z"></path>
</svg>
</span><p>说明：<code>i-m37rsd0e</code> 现在位于 node03，但很可能是在第三波重启后才被调度到该节点，并非故障期间就运行于此。</p></blockquote>
<hr>
<h2 id="三、事件时间线（node01，内核日志）"><a href="#三、事件时间线（node01，内核日志）" class="headerlink" title="三、事件时间线（node01，内核日志）"></a>三、事件时间线（node01，内核日志）</h2><table>
<thead>
<tr>
<th>时刻</th>
<th>事件</th>
<th>判定</th>
</tr>
</thead>
<tbody><tr>
<td>10:17:42</td>
<td>新建 iSCSI 会话（host18&#x2F;19&#x2F;20），登录 target <code>iscsi.4</code></td>
<td>会话已重建过一次</td>
</tr>
<tr>
<td><strong>10:17:44</strong></td>
<td><strong><code>iscsi_target_rx_thread, rx_data failed, ret:-104</code></strong> → <code>connection_reinstatement</code></td>
<td><strong>触发点：连接被 RST</strong></td>
</tr>
<tr>
<td>10:17:44</td>
<td><code>VFS: ... dm-5. current [losetup]. parent [kubelet]</code></td>
<td>CSI 重新挂载卷</td>
</tr>
<tr>
<td>10:18:19</td>
<td><code>VFS: ... dm-5. current [qemu-kvm]. parent [virt-launcher-m]</code></td>
<td>新 VM 启动</td>
</tr>
<tr>
<td>10:57:42</td>
<td><code>VFS: ... dm-9. current [losetup]. parent [kubelet]</code></td>
<td>第二次重新挂载</td>
</tr>
<tr>
<td>10:58:20</td>
<td><code>VFS: ... dm-9. current [qemu-kvm]</code></td>
<td>第二波 VM 启动</td>
</tr>
<tr>
<td>11:13:16</td>
<td>新建会话（host21&#x2F;22&#x2F;23），登录 target <code>iscsi.1</code></td>
<td>会话再次重建</td>
</tr>
<tr>
<td><strong>11:13:18</strong></td>
<td><strong><code>rx_data failed, ret:-104</code></strong></td>
<td><strong>触发点：连接被 RST</strong></td>
</tr>
<tr>
<td>11:13:18</td>
<td><code>VFS: ... dm-15. current [losetup]</code></td>
<td>第三次重新挂载</td>
</tr>
<tr>
<td>11:13:50</td>
<td><code>VFS: ... dm-15. current [qemu-kvm]</code></td>
<td>第三波 VM 启动</td>
</tr>
</tbody></table>
<p><strong>与 Pod 创建时间严格对应</strong>：10:18:19→AGE 指向 10:19；10:58:20→10:58；11:13:50→11:13。</p>
<p>node02 侧同样在两个时刻出现同类告警：</p>
<table>
<thead>
<tr>
<th>时刻</th>
<th>事件</th>
</tr>
</thead>
<tbody><tr>
<td>10:56:46</td>
<td><code>VFS: ... dm-11. current [qemu-kvm]</code>（dm-11 &#x3D; 100G，target <code>iscsi.3</code>）</td>
</tr>
<tr>
<td>11:10:48</td>
<td><code>VFS: ... dm-17. current [qemu-kvm]</code>（dm-17 &#x3D; 100G，target <code>iscsi.4</code>）</td>
</tr>
</tbody></table>
<table>
<thead>
<tr>
<th></th>
<th></th>
<th></th>
</tr>
</thead>
</table>
<blockquote><span class="custom-blockquote-svg"><svg width="24" height="24" viewBox="0 0 24 24" fill="" xmlns="http://www.w3.org/2000/svg" data-reactroot="">
<path fill="" d="M22 12C22 6.5 17.5 2 12 2C6.5 2 2 6.5 2 12C2 17.5 6.5 22 12 22C13.8 22 15.5 21.5 17 20.6L22 22L20.7 17C21.5 15.5 22 13.8 22 12Z" undefined="1"></path>
<path fill="" d="M15.97 11.5H16.04C17.12 11.5 18 12.38 18 13.47V13.53C18 14.62 17.12 15.5 16.03 15.5H15.96C14.88 15.5 14 14.62 14 13.53V13.46C14 12.38 14.88 11.5 15.97 11.5Z" undefined="1"></path>
<path fill="" d="M7.97 11.5H8.04C9.12 11.5 10 12.38 10 13.47V13.53C10 14.62 9.12 15.5 8.03 15.5H7.97C6.88 15.5 6 14.62 6 13.53V13.46C6 12.38 6.88 11.5 7.97 11.5Z" undefined="1"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M17 8.5C15.23 8.97 14.07 10.84 14.01 13.27C14 13.33 14 13.4 14 13.47V13.5"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M9 8.5C7.23 8.97 6.07 10.84 6.01 13.27C6 13.33 6 13.4 6 13.47V13.5"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M15.97 11.5H16.04C17.12 11.5 18 12.38 18 13.47V13.53C18 14.62 17.12 15.5 16.03 15.5H15.96C14.88 15.5 14 14.62 14 13.53V13.46C14 12.38 14.88 11.5 15.97 11.5Z"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M7.97 11.5H8.04C9.12 11.5 10 12.38 10 13.47V13.53C10 14.62 9.12 15.5 8.03 15.5H7.97C6.88 15.5 6 14.62 6 13.53V13.46C6 12.38 6.88 11.5 7.97 11.5Z"></path>
</svg>
</span><p>node02 上未出现 <code>losetup</code> 行，仅因初次排查的 grep 关键字（<code>virt-launcher\|qemu\|oom</code>）将其过滤，不代表不存在。</p></blockquote>
<hr>
<h2 id="四、根因分析"><a href="#四、根因分析" class="headerlink" title="四、根因分析"></a>四、根因分析</h2><h3 id="4-1-因果链"><a href="#4-1-因果链" class="headerlink" title="4.1 因果链"></a>4.1 因果链</h3><figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br><span class="line">4</span><br><span class="line">5</span><br><span class="line">6</span><br><span class="line">7</span><br><span class="line">8</span><br><span class="line">9</span><br><span class="line">10</span><br><span class="line">11</span><br><span class="line">12</span><br><span class="line">13</span><br><span class="line">14</span><br><span class="line">15</span><br><span class="line">16</span><br><span class="line">17</span><br></pre></td><td class="code"><pre><span class="line">iSCSI 会话被对端重置（TCP RST，ret:-104）</span><br><span class="line">        │</span><br><span class="line">        ├─→ 该卷 I/O 通道中断，命令在 SCSI 层阻塞</span><br><span class="line">        │      （replacement_timeout = 120s，即最长阻塞 2 分钟）</span><br><span class="line">        │</span><br><span class="line">        ├─→ qemu 磁盘 I/O 报错</span><br><span class="line">        │      │</span><br><span class="line">        │      └─→ KubeVirt errorPolicy = stop（默认值）</span><br><span class="line">        │             └─→ qemu 主动暂停 domain</span><br><span class="line">        │                    └─→ 现象：VNC 黑屏、SSH/RDP 不通、永不恢复</span><br><span class="line">        │</span><br><span class="line">        └─→ 卷需重新 attach</span><br><span class="line">               └─→ CSI 调用 losetup（parent = kubelet）</span><br><span class="line">                      └─→ qemu 重新打开块设备</span><br><span class="line">                             └─→ 旧持有者尚未释放</span><br><span class="line">                                    └─→ 内核打印 VFS: Open an exclusive opened block device</span><br><span class="line">                                           └─→ 虚拟机重建，Pod AGE 归零</span><br></pre></td></tr></table></figure>

<h3 id="4-2-关键澄清：那行-VFS-日志不是原因"><a href="#4-2-关键澄清：那行-VFS-日志不是原因" class="headerlink" title="4.2 关键澄清：那行 VFS 日志不是原因"></a>4.2 关键澄清：那行 VFS 日志不是原因</h3><p>最初被当作核心线索的 <code>VFS: Open an exclusive opened block device for write</code>，在完整日志中呈现出 <code>current [losetup] / parent [kubelet]</code> 的形态——这是 <strong>CSI 重新挂载卷</strong>的动作。因此该日志是”重启过程的脚印”，是结果而非原因。真正的原因是它前面 35–40 秒的 iSCSI 连接重置。</p>
<h3 id="4-3-三节点同时中招的机制"><a href="#4-3-三节点同时中招的机制" class="headerlink" title="4.3 三节点同时中招的机制"></a>4.3 三节点同时中招的机制</h3><table>
<thead>
<tr>
<th>事实</th>
<th>含义</th>
</tr>
</thead>
<tbody><tr>
<td>日志出现 <code>tpg_iqn: ... tpg_iqn</code> 与 <code>Located Storage Object on initiator try to login</code></td>
<td>本节点运行 iSCSI <strong>target</strong> 服务（<code>xmsd</code> 存储守护进程）</td>
</tr>
<tr>
<td><code>xmsServers = 192.168.1.11/12/13</code></td>
<td>三个”存储网关”就是三个节点自身的存储网 IP</td>
</tr>
<tr>
<td>每个 LUN 有 3 条路径，分别指向 3 个不同节点的 target</td>
<td>三副本、round-robin 读</td>
</tr>
<tr>
<td>架构判定</td>
<td><strong>超融合：计算与存储共节点</strong></td>
</tr>
</tbody></table>
<p>因此：任一节点的 <code>xmsd</code> &#x2F; target 服务异常，会中断所有节点上相关卷的一条路径；若多节点同时受影响，则全局 I&#x2F;O 中断——与虚拟机调度在哪台节点无关。</p>
<hr>
<h2 id="五、已排除的假设"><a href="#五、已排除的假设" class="headerlink" title="五、已排除的假设"></a>五、已排除的假设</h2><table>
<thead>
<tr>
<th>假设</th>
<th>排除依据</th>
<th>可信度</th>
</tr>
</thead>
<tbody><tr>
<td>节点 NotReady 导致 Pod 被驱逐</td>
<td>三节点 kubelet 日志充足（5 万 &#x2F; 20 万 &#x2F; 1.2 万行），无 <code>NotReady</code>、<code>NoExecute</code>、<code>evict</code>、<code>PLEG</code></td>
<td>已排除</td>
</tr>
<tr>
<td>apiserver &#x2F; 网络抖动</td>
<td>kubelet 无 <code>connection refused</code>、<code>context deadline</code>；三节点 State 一直 Ready 96 天</td>
<td>已排除</td>
</tr>
<tr>
<td>节点时钟漂移</td>
<td>三节点 chrony offset 均为纳秒级；node02 的 <code>timedatectl</code> 显示未同步但实际偏差 23 纳秒</td>
<td>已排除</td>
</tr>
<tr>
<td>同一 PV 多重 attach（幽灵 attach）</td>
<td><code>volumeattachment</code> 无重复记录</td>
<td>已排除</td>
</tr>
<tr>
<td>存储路径抖动导致 I&#x2F;O 无限排队</td>
<td><code>multipath.conf</code> 对 <code>UniCloud,SDS_EBS</code> 设备配置 <code>no_path_retry fail</code>，路径全挂时立即失败而非排队</td>
<td>已排除</td>
</tr>
<tr>
<td><code>xmsd</code> 的 smartctl 巡检干扰</td>
<td>每 30 分钟固定时刻执行（10:20:37 &#x2F; 11:20:37 &#x2F; 12:20:37），与故障时刻不重合</td>
<td>已排除</td>
</tr>
<tr>
<td>LVM thin pool 打满</td>
<td>卷为 iSCSI 块设备，非 LVM thin 卷</td>
<td>不适用</td>
</tr>
</tbody></table>
<hr>
<h2 id="六、当前架构与风险配置"><a href="#六、当前架构与风险配置" class="headerlink" title="六、当前架构与风险配置"></a>六、当前架构与风险配置</h2><h3 id="架构"><a href="#架构" class="headerlink" title="架构"></a>架构</h3><table>
<thead>
<tr>
<th>项</th>
<th>值</th>
</tr>
</thead>
<tbody><tr>
<td>存储产品</td>
<td>UniCloud SDS（超融合）</td>
</tr>
<tr>
<td>StorageClass</td>
<td><code>unicloud-sds</code>（镜像另有 <code>unicloud-sds-noflatten</code>）</td>
</tr>
<tr>
<td>Provisioner</td>
<td><code>iscsi.csi.unicloud.com</code></td>
</tr>
<tr>
<td>后端池</td>
<td><code>blockpool</code>，<code>replicated-3</code>（三副本）</td>
</tr>
<tr>
<td>访问模式</td>
<td><strong>RWX + VolumeMode: Block</strong>（为支持迁移）</td>
</tr>
<tr>
<td>数据路径</td>
<td>iSCSI，每卷 3 条路径（3 个 XMS 网关）</td>
</tr>
<tr>
<td>附加特性</td>
<td><code>flatten: &quot;true&quot;</code>（快照链合并开启）</td>
</tr>
</tbody></table>
<h3 id="三项风险配置"><a href="#三项风险配置" class="headerlink" title="三项风险配置"></a>三项风险配置</h3><table>
<thead>
<tr>
<th>#</th>
<th>配置</th>
<th>现状</th>
<th>风险</th>
</tr>
</thead>
<tbody><tr>
<td>1</td>
<td>KubeVirt 磁盘 <code>errorPolicy</code></td>
<td>全部为空 &#x3D; 默认 <strong><code>stop</code></strong></td>
<td><strong>I&#x2F;O 一出错即暂停虚拟机</strong>，从”可恢复故障”变成”必须重启”</td>
</tr>
<tr>
<td>2</td>
<td><code>iscsid.conf</code> <code>node.session.timeo.replacement_timeout</code></td>
<td><strong>120 秒</strong></td>
<td>I&#x2F;O 最长阻塞 2 分钟，超过 guest 的容忍阈值</td>
</tr>
<tr>
<td>3</td>
<td><code>RWX + Block</code> 语义</td>
<td>卷可被多节点同时挂载</td>
<td>与 qemu 的 <code>O_EXCL</code> 独占打开语义冲突，重新挂载时必然告警</td>
</tr>
</tbody></table>
<hr>
<h2 id="七、改进建议"><a href="#七、改进建议" class="headerlink" title="七、改进建议"></a>七、改进建议</h2><h3 id="立即（当日可完成，止血）"><a href="#立即（当日可完成，止血）" class="headerlink" title="立即（当日可完成，止血）"></a>立即（当日可完成，止血）</h3><table>
<thead>
<tr>
<th>措施</th>
<th>责任方</th>
<th>预期效果</th>
</tr>
</thead>
<tbody><tr>
<td>将虚拟机磁盘 <code>errorPolicy</code> 由默认 <code>stop</code> 改为 <code>report</code></td>
<td>虚拟化团队</td>
<td>I&#x2F;O 出错时 guest 收到错误、文件系统转只读，<strong>但机器可登录</strong>；事故形态从”卡死重启”变为”可控降级”</td>
</tr>
<tr>
<td>建立”虚拟机 paused”监控告警</td>
<td>监控团队</td>
<td>在用户投诉前发现</td>
</tr>
</tbody></table>
<h3 id="短期（1-周内）"><a href="#短期（1-周内）" class="headerlink" title="短期（1 周内）"></a>短期（1 周内）</h3><table>
<thead>
<tr>
<th>措施</th>
<th>责任方</th>
<th>预期效果</th>
</tr>
</thead>
<tbody><tr>
<td><code>replacement_timeout</code> 由 120 降至 30</td>
<td>存储团队</td>
<td>I&#x2F;O 阻塞从 2 分钟缩短到 30 秒，多数 guest 可自行恢复</td>
</tr>
<tr>
<td>排查 <code>xmsd</code> 在 10:17、11:13 前后的状态（是否重启 &#x2F; OOM &#x2F; 后端慢）</td>
<td>存储厂商</td>
<td><strong>定位真正的触发源</strong></td>
</tr>
<tr>
<td>核查存储网（192.168.1.0&#x2F;24）的丢包与重传</td>
<td>网络团队</td>
<td><code>-104</code> 是 TCP RST，需区分是链路问题还是 target 主动重置</td>
</tr>
</tbody></table>
<h3 id="中期（1-个月内）"><a href="#中期（1-个月内）" class="headerlink" title="中期（1 个月内）"></a>中期（1 个月内）</h3><table>
<thead>
<tr>
<th>措施</th>
<th>责任方</th>
<th>预期效果</th>
</tr>
</thead>
<tbody><tr>
<td>评估 <code>flatten: &quot;true&quot;</code> 的必要性；对 500Gi 级大卷谨慎开启</td>
<td>存储团队</td>
<td>降低大卷合并时的长时大 I&#x2F;O</td>
</tr>
<tr>
<td>将大容量卷打散到不同 XMS &#x2F; target</td>
<td>存储团队</td>
<td>降低单点影响面</td>
</tr>
<tr>
<td>完善超融合节点的 xmsd 高可用（进程守护 + 优雅重启）</td>
<td>存储厂商</td>
<td>避免 target 服务中断波及全局</td>
</tr>
<tr>
<td>对 <code>xmsServers</code> 三节点做存储网冗余（双上联 &#x2F; 或独立的存储网络交换机）</td>
<td>网络团队</td>
<td>消除单链路风险</td>
</tr>
</tbody></table>
<hr>
<h2 id="八、待确认事项"><a href="#八、待确认事项" class="headerlink" title="八、待确认事项"></a>八、待确认事项</h2><p>以下四项尚未闭环，是后续定位的关键：</p>
<ol>
<li><strong><code>xmsd</code> 在 10:17 与 11:13 前后是否重启或异常</strong><br><code>systemctl show xmsd -p NRestarts,ActiveEnterTimestamp</code>；<code>/var/log/messages-20261108.gz</code> 中 <code>Nov 6 10:xx</code> 段。</li>
<li><strong>node02 &#x2F; node03 是否也在同一分钟出现 <code>rx_data failed</code></strong><br>目前只完整采集了 node01。若三节点时刻对齐，则确认是集群级存储事件。</li>
<li><strong><code>-104</code> 的来源：链路丢包还是 target 主动 RST</strong><br>查看三节点存储网卡的重传计数（<code>netstat -s</code>）与交换机端口日志。</li>
<li><strong>500Gi 大卷与故障的相关性</strong><br>三个 500Gi 卷对应的 3 台虚拟机全部卡死（3&#x2F;3），而 8 台正常的虚拟机最大卷为 200Gi。但样本仅 3 个，且 node02 的 VFS 告警发生在 100G 设备上，<strong>该相关性尚不能作为因果</strong>，需结合第 1 项确认。</li>
</ol>
<hr>
<h2 id="九、附录：关键排查命令"><a href="#九、附录：关键排查命令" class="headerlink" title="九、附录：关键排查命令"></a>九、附录：关键排查命令</h2><figure class="highlight bash"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br><span class="line">4</span><br><span class="line">5</span><br><span class="line">6</span><br><span class="line">7</span><br><span class="line">8</span><br><span class="line">9</span><br><span class="line">10</span><br><span class="line">11</span><br><span class="line">12</span><br><span class="line">13</span><br><span class="line">14</span><br><span class="line">15</span><br><span class="line">16</span><br><span class="line">17</span><br><span class="line">18</span><br><span class="line">19</span><br><span class="line">20</span><br><span class="line">21</span><br><span class="line">22</span><br></pre></td><td class="code"><pre><span class="line"><span class="comment"># 1. 三节点 iSCSI 断连时刻对齐</span></span><br><span class="line"><span class="keyword">for</span> n <span class="keyword">in</span> node01 node02 node03; <span class="keyword">do</span></span><br><span class="line">  <span class="built_in">echo</span> <span class="string">&quot;== <span class="variable">$n</span>&quot;</span></span><br><span class="line">  ssh root@<span class="variable">$n</span> <span class="string">&quot;journalctl -k --since &#x27;2026-11-06 09:00&#x27; --until &#x27;2026-11-06 12:30&#x27; --no-pager \</span></span><br><span class="line"><span class="string">    | grep -E &#x27;rx_data failed|connection_reinstatement|try to login&#x27;&quot;</span></span><br><span class="line"><span class="keyword">done</span></span><br><span class="line"></span><br><span class="line"><span class="comment"># 2. xmsd 状态与日志</span></span><br><span class="line">systemctl show xmsd -p ActiveEnterTimestamp,NRestarts,MemoryCurrent</span><br><span class="line">zgrep -iE <span class="string">&#x27;xmsd&#x27;</span> /var/log/messages-20261108.gz | grep <span class="string">&#x27;Nov  6 1[01]:&#x27;</span> | <span class="built_in">tail</span> -40</span><br><span class="line"></span><br><span class="line"><span class="comment"># 3. 存储网健康</span></span><br><span class="line">ip -s <span class="built_in">link</span> | grep -A3 <span class="string">&#x27;192.168.1&#x27;</span></span><br><span class="line">netstat -s | grep -iE <span class="string">&#x27;segments retransmited|resets&#x27;</span></span><br><span class="line"></span><br><span class="line"><span class="comment"># 4. 磁盘 errorPolicy 现状</span></span><br><span class="line">kubectl -n vm-188e1ac get vmi -o jsonpath=\</span><br><span class="line"><span class="string">&#x27;&#123;range .items[*]&#125;&#123;.metadata.name&#125;&#123;&quot;|&quot;&#125;&#123;range .spec.domain.devices.disks[*]&#125;&#123;.name&#125;&#123;&quot;=&quot;&#125;&#123;.errorPolicy&#125;&#123;&quot; &quot;&#125;&#123;end&#125;&#123;&quot;\n&quot;&#125;&#123;end&#125;&#x27;</span></span><br><span class="line"></span><br><span class="line"><span class="comment"># 5. 一键全链路诊断（下次复现直接运行）</span></span><br><span class="line">./vm-hang-all-in-one.sh --since <span class="string">&quot;2026-11-06 10:30&quot;</span> --<span class="keyword">until</span> <span class="string">&quot;2026-11-06 11:30&quot;</span> \</span><br><span class="line">  --prom http://127.0.0.1:19090 --prom-time <span class="string">&quot;2026-11-06T10:50:00+08:00&quot;</span></span><br></pre></td></tr></table></figure>

<hr>
<h2 id="十、一句话总结"><a href="#十、一句话总结" class="headerlink" title="十、一句话总结"></a>十、一句话总结</h2><p><strong>不是 K8s 的问题，也不是 KubeVirt 的 bug。是 iSCSI 存储连接被重置，叠加 KubeVirt 默认的 <code>errorPolicy: stop</code> 策略，把一次本可自愈的 I&#x2F;O 抖动放大成了必须重启的虚拟机卡死。</strong></p>
<hr>
<h2 id="附录-B：iSCSI-会话重置（ret-104）的成因清单"><a href="#附录-B：iSCSI-会话重置（ret-104）的成因清单" class="headerlink" title="附录 B：iSCSI 会话重置（ret:-104）的成因清单"></a>附录 B：iSCSI 会话重置（<code>ret:-104</code>）的成因清单</h2><blockquote><span class="custom-blockquote-svg"><svg width="24" height="24" viewBox="0 0 24 24" fill="" xmlns="http://www.w3.org/2000/svg" data-reactroot="">
<path fill="" d="M22 12C22 6.5 17.5 2 12 2C6.5 2 2 6.5 2 12C2 17.5 6.5 22 12 22C13.8 22 15.5 21.5 17 20.6L22 22L20.7 17C21.5 15.5 22 13.8 22 12Z" undefined="1"></path>
<path fill="" d="M15.97 11.5H16.04C17.12 11.5 18 12.38 18 13.47V13.53C18 14.62 17.12 15.5 16.03 15.5H15.96C14.88 15.5 14 14.62 14 13.53V13.46C14 12.38 14.88 11.5 15.97 11.5Z" undefined="1"></path>
<path fill="" d="M7.97 11.5H8.04C9.12 11.5 10 12.38 10 13.47V13.53C10 14.62 9.12 15.5 8.03 15.5H7.97C6.88 15.5 6 14.62 6 13.53V13.46C6 12.38 6.88 11.5 7.97 11.5Z" undefined="1"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M17 8.5C15.23 8.97 14.07 10.84 14.01 13.27C14 13.33 14 13.4 14 13.47V13.5"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M9 8.5C7.23 8.97 6.07 10.84 6.01 13.27C6 13.33 6 13.4 6 13.47V13.5"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M15.97 11.5H16.04C17.12 11.5 18 12.38 18 13.47V13.53C18 14.62 17.12 15.5 16.03 15.5H15.96C14.88 15.5 14 14.62 14 13.53V13.46C14 12.38 14.88 11.5 15.97 11.5Z"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M7.97 11.5H8.04C9.12 11.5 10 12.38 10 13.47V13.53C10 14.62 9.12 15.5 8.03 15.5H7.97C6.88 15.5 6 14.62 6 13.53V13.46C6 12.38 6.88 11.5 7.97 11.5Z"></path>
</svg>
</span><p>供存储厂商排查时对照使用。</p></blockquote>
<h3 id="B-1-日志方向的准确含义"><a href="#B-1-日志方向的准确含义" class="headerlink" title="B.1 日志方向的准确含义"></a>B.1 日志方向的准确含义</h3><p><code>ret:-104</code> &#x3D; <code>ECONNRESET</code>，即收到了 TCP RST。</p>
<p>但需注意：这条日志由 <strong>target 侧的 <code>iscsi_target_rx_thread</code></strong> 打出，说明是<strong>该节点作为 target 端</strong>在读取数据时发现连接已被重置。RST 究竟由谁发出（initiator、中间设备、还是本机协议栈），<strong>必须通过抓包确认</strong>，不能仅凭该行日志判定方向。</p>
<p>在超融合架构下 initiator 与 target 可能位于同一节点或相邻节点，两端都在同一套 192.168.1.0&#x2F;24 存储网内，方向判断尤其需要抓包佐证。</p>
<h3 id="B-2-成因分类（按本环境可能性排序）"><a href="#B-2-成因分类（按本环境可能性排序）" class="headerlink" title="B.2 成因分类（按本环境可能性排序）"></a>B.2 成因分类（按本环境可能性排序）</h3><table>
<thead>
<tr>
<th>类别</th>
<th>具体原因</th>
<th>典型伴随日志</th>
</tr>
</thead>
<tbody><tr>
<td><strong>A. target 侧存储服务异常</strong></td>
<td><code>xmsd</code> 重启 &#x2F; OOM &#x2F; 崩溃 &#x2F; 升级</td>
<td><code>xmsd</code> 的 ActiveEnterTimestamp 变化、<code>NRestarts</code> 增加</td>
</tr>
<tr>
<td><strong>B. 卷状态变更</strong></td>
<td>flatten 合并、扩容、快照、克隆、LUN 重新导出</td>
<td>target 侧 <code>tpg</code> &#x2F; <code>configfs</code> 重载、<code>Located Storage Object</code> 重新登录</td>
</tr>
<tr>
<td><strong>C. target 后端响应超时</strong></td>
<td>tcmu 用户态后端（xmsd）命令超时，target 主动断开</td>
<td><code>abort</code>、<code>task timeout</code>、<code>tcmu</code> 报错</td>
</tr>
<tr>
<td><strong>D. 会话 &#x2F; 登录冲突</strong></td>
<td>CSI 并发 attach、同一 initiator 重复登录、ISID 冲突</td>
<td>断连前后紧邻 <code>try to login</code> 记录、<code>duplicate</code> &#x2F; <code>conflict</code></td>
</tr>
<tr>
<td><strong>E. initiator 侧主动关闭</strong></td>
<td><code>iscsid</code> 重启、CSI detach 时 <code>iscsiadm -m node -u</code>、进程异常退出</td>
<td><code>iscsid</code> 的启停记录</td>
</tr>
<tr>
<td><strong>F. 网络中间设备 &#x2F; 链路</strong></td>
<td>交换机端口 flap、防火墙&#x2F;NAT 会话表老化主动发 RST、网卡硬件重置</td>
<td>target 侧无任何日志，仅 <code>netstat -s</code> 的 resets 增长</td>
</tr>
<tr>
<td><strong>G. 内核 &#x2F; 驱动缺陷</strong></td>
<td>定制内核（<code>5.10.0-136.12.0.86.4.nos1</code>）中定制 iSCSI target 实现的并发问题</td>
<td>无可解释日志的随机 RST</td>
</tr>
</tbody></table>
<h3 id="B-3-一个强线索：登录后-2-秒即断"><a href="#B-3-一个强线索：登录后-2-秒即断" class="headerlink" title="B.3 一个强线索：登录后 2 秒即断"></a>B.3 一个强线索：登录后 2 秒即断</h3><p>日志显示 <code>10:17:42</code> 完成登录，<code>10:17:44</code> 即出现 <code>rx_data failed, ret:-104</code>；<code>11:13:16</code> 登录、<code>11:13:18</code> 断开。<strong>新建连接仅存活约 2 秒</strong>，这一特征可排除”网络慢速超时”（那通常是数十秒到数分钟），高度指向：</p>
<ul>
<li>target 侧<strong>主动拒绝或立即拆除</strong>连接（类别 A &#x2F; B &#x2F; C &#x2F; D）；</li>
<li>或双方存在登录冲突，一方把另一方踢掉（类别 D）。</li>
</ul>
<h3 id="B-4-判别方法"><a href="#B-4-判别方法" class="headerlink" title="B.4 判别方法"></a>B.4 判别方法</h3><figure class="highlight bash"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br><span class="line">4</span><br><span class="line">5</span><br><span class="line">6</span><br><span class="line">7</span><br><span class="line">8</span><br><span class="line">9</span><br><span class="line">10</span><br><span class="line">11</span><br><span class="line">12</span><br><span class="line">13</span><br><span class="line">14</span><br><span class="line">15</span><br><span class="line">16</span><br><span class="line">17</span><br></pre></td><td class="code"><pre><span class="line"><span class="comment"># A/C：target 后端是否异常</span></span><br><span class="line">journalctl -k --since <span class="string">&#x27;&lt;窗口&gt;&#x27;</span> --no-pager | grep -iE <span class="string">&#x27;tcmu|abort|task.*timeout|iscsi_target|configfs&#x27;</span></span><br><span class="line">systemctl show xmsd -p ActiveEnterTimestamp,NRestarts</span><br><span class="line"></span><br><span class="line"><span class="comment"># D：是否存在登录冲突</span></span><br><span class="line">journalctl -k --since <span class="string">&#x27;&lt;窗口&gt;&#x27;</span> --no-pager | grep -iE <span class="string">&#x27;try to login|duplicate|conflict|ISID&#x27;</span></span><br><span class="line"></span><br><span class="line"><span class="comment"># E：initiator 是否重启过</span></span><br><span class="line">journalctl -u iscsid --since <span class="string">&#x27;&lt;窗口&gt;&#x27;</span> --no-pager | grep -iE <span class="string">&#x27;start|stop|exit&#x27;</span></span><br><span class="line"></span><br><span class="line"><span class="comment"># F：TCP 层</span></span><br><span class="line">netstat -s | grep -iE <span class="string">&#x27;resets|retransmit|timeouts&#x27;</span></span><br><span class="line">ss -tan | grep 3260 | awk <span class="string">&#x27;&#123;print $1&#125;&#x27;</span> | <span class="built_in">sort</span> | <span class="built_in">uniq</span> -c</span><br><span class="line"></span><br><span class="line"><span class="comment"># 复现时抓包（判断 RST 方向，最关键）</span></span><br><span class="line">tcpdump -i &lt;存储网卡&gt; -s0 -w /tmp/iscsi.pcap <span class="string">&#x27;tcp port 3260&#x27;</span></span><br><span class="line">tcpdump -r /tmp/iscsi.pcap <span class="string">&#x27;tcp[tcpflags] &amp; tcp-rst != 0&#x27;</span> -nn | <span class="built_in">head</span> -20</span><br></pre></td></tr></table></figure>

<h3 id="B-5-抓包判读规则"><a href="#B-5-抓包判读规则" class="headerlink" title="B.5 抓包判读规则"></a>B.5 抓包判读规则</h3><table>
<thead>
<tr>
<th>抓包结果</th>
<th>结论</th>
</tr>
</thead>
<tbody><tr>
<td>RST 由 target（192.168.1.11&#x2F;12&#x2F;13）发出</td>
<td>target 侧主动断开 → 类别 A &#x2F; B &#x2F; C</td>
</tr>
<tr>
<td>RST 由 initiator（本节点存储 IP）发出</td>
<td>initiator 主动关闭 → 类别 D &#x2F; E</td>
</tr>
<tr>
<td>双方均未发 RST，而是中间设备发</td>
<td>网络设备问题 → 类别 F</td>
</tr>
<tr>
<td>只有重传直至超时，无 RST</td>
<td>链路丢包 → 与 <code>-104</code> 不符，需重新核对日志</td>
</tr>
</tbody></table>

