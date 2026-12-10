---
title: "node02 虚拟机卡死排查手册"
date: 2026-11-06 17:05:00
permalink: page/kubevirt-triage/
---

<blockquote><span class="custom-blockquote-svg"><svg width="24" height="24" viewBox="0 0 24 24" fill="" xmlns="http://www.w3.org/2000/svg" data-reactroot="">
<path fill="" d="M22 12C22 6.5 17.5 2 12 2C6.5 2 2 6.5 2 12C2 17.5 6.5 22 12 22C13.8 22 15.5 21.5 17 20.6L22 22L20.7 17C21.5 15.5 22 13.8 22 12Z" undefined="1"></path>
<path fill="" d="M15.97 11.5H16.04C17.12 11.5 18 12.38 18 13.47V13.53C18 14.62 17.12 15.5 16.03 15.5H15.96C14.88 15.5 14 14.62 14 13.53V13.46C14 12.38 14.88 11.5 15.97 11.5Z" undefined="1"></path>
<path fill="" d="M7.97 11.5H8.04C9.12 11.5 10 12.38 10 13.47V13.53C10 14.62 9.12 15.5 8.03 15.5H7.97C6.88 15.5 6 14.62 6 13.53V13.46C6 12.38 6.88 11.5 7.97 11.5Z" undefined="1"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M17 8.5C15.23 8.97 14.07 10.84 14.01 13.27C14 13.33 14 13.4 14 13.47V13.5"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M9 8.5C7.23 8.97 6.07 10.84 6.01 13.27C6 13.33 6 13.4 6 13.47V13.5"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M15.97 11.5H16.04C17.12 11.5 18 12.38 18 13.47V13.53C18 14.62 17.12 15.5 16.03 15.5H15.96C14.88 15.5 14 14.62 14 13.53V13.46C14 12.38 14.88 11.5 15.97 11.5Z"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M7.97 11.5H8.04C9.12 11.5 10 12.38 10 13.47V13.53C10 14.62 9.12 15.5 8.03 15.5H7.97C6.88 15.5 6 14.62 6 13.53V13.46C6 12.38 6.88 11.5 7.97 11.5Z"></path>
</svg>
</span><p>生成时间：2026-11-06 17:05　节点：node02　命名空间：vm-188e1ac<br>存储栈：HPE CSI（<code>hp-volume-*</code> node plugin）+ device-mapper，盘符形如 <code>/dev/dm-XX</code></p></blockquote>
<hr>
<h2 id="一、已确认的事实"><a href="#一、已确认的事实" class="headerlink" title="一、已确认的事实"></a>一、已确认的事实</h2><h3 id="1-故障不是”持续在发生”，而是三个波次"><a href="#1-故障不是”持续在发生”，而是三个波次" class="headerlink" title="1. 故障不是”持续在发生”，而是三个波次"></a>1. 故障不是”持续在发生”，而是三个波次</h3><p><code>virt-launcher</code> 的 AGE 就是 VM 被重启的时刻（你重启后 pod 重建，AGE 归零）。按当前时间 17:04 反推：</p>
<table>
<thead>
<tr>
<th>virt-launcher pod</th>
<th>AGE</th>
<th>推算重启时刻</th>
</tr>
</thead>
<tbody><tr>
<td><code>i-b029di3l-9bvs2</code></td>
<td>6h45m</td>
<td><strong>10:19</strong></td>
</tr>
<tr>
<td><code>i-ju7dfecj-9ltsx</code></td>
<td>6h6m</td>
<td><strong>10:58</strong></td>
</tr>
<tr>
<td><code>i-g6k3vm7u-7rpdp</code></td>
<td>6h5m</td>
<td><strong>10:59</strong></td>
</tr>
<tr>
<td><code>i-m37rsd0e-qgl5z</code></td>
<td>5h51m</td>
<td><strong>11:13</strong></td>
</tr>
<tr>
<td><code>i-6hwhsmfc-h62w9</code></td>
<td>5h52m</td>
<td><strong>11:12</strong></td>
</tr>
<tr>
<td><code>i-504e2hx1-8hjbf</code></td>
<td>5h49m</td>
<td><strong>11:15</strong></td>
</tr>
<tr>
<td><code>i-usg1goc6-kq2n6</code></td>
<td>98m</td>
<td>15:26（可能是手工操作）</td>
</tr>
</tbody></table>
<p>对应的 <code>hp-volume-*</code> pod AGE 与之一一吻合（5cgk7&#x2F;gb68l&#x2F;wr85p&#x2F;wdndk&#x2F;cc9dz&#x2F;5pgkr），说明是<strong>同一批 VM 整体重建</strong>，不是个别 pod 被驱逐。</p>
<h3 id="2-内核在重启前-1–2-分钟有独占打开告警"><a href="#2-内核在重启前-1–2-分钟有独占打开告警" class="headerlink" title="2. 内核在重启前 1–2 分钟有独占打开告警"></a>2. 内核在重启前 1–2 分钟有独占打开告警</h3><figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br><span class="line">4</span><br></pre></td><td class="code"><pre><span class="line">Nov 06 10:56:46 node02 kernel: VFS: Open an exclusive opened block device for write dm-11.</span><br><span class="line">                             current [1342998 qemu-kvm]. parent [1330699 virt-launcher-m]</span><br><span class="line">Nov 06 11:10:48 node02 kernel: VFS: Open an exclusive opened block device for write dm-17.</span><br><span class="line">                             current [1756710 qemu-kvm]. parent [1750115 virt-launcher-m]</span><br></pre></td></tr></table></figure>

<ul>
<li>10:56:46 → 10:58&#x2F;10:59 两台重启</li>
<li>11:10:48 → 11:12&#x2F;11:13&#x2F;11:15 三台重启</li>
</ul>
<p>**顺序是”先告警、后重启”**，所以它更像故障的前兆&#x2F;伴生现象，而不是重启造成的副作用。这是目前最强的线索。</p>
<h3 id="3-故障窗口"><a href="#3-故障窗口" class="headerlink" title="3. 故障窗口"></a>3. 故障窗口</h3><p><strong>今天 09:30 ~ 11:30</strong>（起点往前放 50 分钟是为了覆盖 10:19 那一波）。</p>
<hr>
<h2 id="二、根因假设（按可能性排序）"><a href="#二、根因假设（按可能性排序）" class="headerlink" title="二、根因假设（按可能性排序）"></a>二、根因假设（按可能性排序）</h2><h3 id="H1：存储路径抖动-dm-设备-I-O-挂起（可能性最高）"><a href="#H1：存储路径抖动-dm-设备-I-O-挂起（可能性最高）" class="headerlink" title="H1：存储路径抖动 &#x2F; dm 设备 I&#x2F;O 挂起（可能性最高）"></a>H1：存储路径抖动 &#x2F; dm 设备 I&#x2F;O 挂起（可能性最高）</h3><p><code>hp-volume</code> 是 HPE CSI 的 node plugin，后端多为 FC&#x2F;iSCSI + dm-multipath。典型链路：</p>
<figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br><span class="line">4</span><br><span class="line">5</span><br></pre></td><td class="code"><pre><span class="line">存储阵列端口抖动 / 路径切换</span><br><span class="line">  → dm-multipath 进入 queue_if_no_path，I/O 全部排队不返回</span><br><span class="line">    → qemu 线程卡在 D 状态</span><br><span class="line">      → Guest 内所有 vCPU 因缺 I/O 完成而停顿 → VM&quot;卡死&quot;</span><br><span class="line">        → 你手工重启 VM → pod 重建 → AGE 归零</span><br></pre></td></tr></table></figure>

<p><code>exclusive opened block device</code> 这行正是 qemu 在<strong>重试打开&#x2F;重新认领块设备</strong>时被内核记录下来的，和”上一次 open 还挂在 I&#x2F;O 里没释放”高度吻合。</p>
<p><strong>验证</strong>：<code>01-kernel-window.txt</code> 里应该能看到 <code>blocked for more than 120 seconds</code>、<code>qla2xxx</code>&#x2F;<code>lpfc</code> 的 <code>rport</code> 变化、<code>sd X:Y:Z [sdx] timeout</code>、<code>multipath: path down</code> 之类。</p>
<h3 id="H2：LVM-thin-pool-打满"><a href="#H2：LVM-thin-pool-打满" class="headerlink" title="H2：LVM thin pool 打满"></a>H2：LVM thin pool 打满</h3><p>thin pool 100% 时写入会静默失败或被挂起，VM 表现为”写入卡住 → 整机卡死”。<br><strong>验证</strong>：<code>03-storage.txt</code> 的 <code>data_percent</code>、<code>metadata_percent</code>。</p>
<h3 id="H3：宿主机资源压力（内存-CPU）"><a href="#H3：宿主机资源压力（内存-CPU）" class="headerlink" title="H3：宿主机资源压力（内存&#x2F;CPU）"></a>H3：宿主机资源压力（内存&#x2F;CPU）</h3><p>你之前 grep 过 oom 没命中，但页缓存回收卡住（<code>kswapd</code> 打满）也会让 qemu 变 D 状态。<br><strong>验证</strong>：<code>02-kernel-errors.txt</code> 的 <code>page allocation failure</code>、<code>06-live.txt</code> 的 PSI 值。</p>
<h3 id="H4：同一块盘被两个消费者引用（真双挂载）"><a href="#H4：同一块盘被两个消费者引用（真双挂载）" class="headerlink" title="H4：同一块盘被两个消费者引用（真双挂载）"></a>H4：同一块盘被两个消费者引用（真双挂载）</h3><p>如果 <code>parent</code> 属于<strong>另一个</strong> pod 的 virt-launcher，就是两块 VM 抢同一后端盘，此时任何”卡死”都可能伴随数据损坏。<br><strong>验证</strong>：<code>04-qemu.txt</code> 里 pid → cgroup → pod 的映射。</p>
<blockquote><span class="custom-blockquote-svg"><svg width="24" height="24" viewBox="0 0 24 24" fill="" xmlns="http://www.w3.org/2000/svg" data-reactroot="">
<path fill="" d="M22 12C22 6.5 17.5 2 12 2C6.5 2 2 6.5 2 12C2 17.5 6.5 22 12 22C13.8 22 15.5 21.5 17 20.6L22 22L20.7 17C21.5 15.5 22 13.8 22 12Z" undefined="1"></path>
<path fill="" d="M15.97 11.5H16.04C17.12 11.5 18 12.38 18 13.47V13.53C18 14.62 17.12 15.5 16.03 15.5H15.96C14.88 15.5 14 14.62 14 13.53V13.46C14 12.38 14.88 11.5 15.97 11.5Z" undefined="1"></path>
<path fill="" d="M7.97 11.5H8.04C9.12 11.5 10 12.38 10 13.47V13.53C10 14.62 9.12 15.5 8.03 15.5H7.97C6.88 15.5 6 14.62 6 13.53V13.46C6 12.38 6.88 11.5 7.97 11.5Z" undefined="1"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M17 8.5C15.23 8.97 14.07 10.84 14.01 13.27C14 13.33 14 13.4 14 13.47V13.5"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M9 8.5C7.23 8.97 6.07 10.84 6.01 13.27C6 13.33 6 13.4 6 13.47V13.5"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M15.97 11.5H16.04C17.12 11.5 18 12.38 18 13.47V13.53C18 14.62 17.12 15.5 16.03 15.5H15.96C14.88 15.5 14 14.62 14 13.53V13.46C14 12.38 14.88 11.5 15.97 11.5Z"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M7.97 11.5H8.04C9.12 11.5 10 12.38 10 13.47V13.53C10 14.62 9.12 15.5 8.03 15.5H7.97C6.88 15.5 6 14.62 6 13.53V13.46C6 12.38 6.88 11.5 7.97 11.5Z"></path>
</svg>
</span><p>从日志看 <code>parent [1330699 virt-launcher-m]</code> 与 <code>current [1342998 qemu-kvm]</code> 的 pid 差距（约 1300）符合”同一 pod 内 launcher 先起、qemu 后起”的特征，<strong>大概率是同一 pod 内的重复打开（噪声）</strong>。但必须用 pid→cgroup 确认，不能靠猜。</p></blockquote>
<hr>
<h2 id="三、判定树"><a href="#三、判定树" class="headerlink" title="三、判定树"></a>三、判定树</h2><figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br><span class="line">4</span><br><span class="line">5</span><br><span class="line">6</span><br><span class="line">7</span><br><span class="line">8</span><br><span class="line">9</span><br><span class="line">10</span><br><span class="line">11</span><br><span class="line">12</span><br><span class="line">13</span><br><span class="line">14</span><br><span class="line">15</span><br><span class="line">16</span><br><span class="line">17</span><br><span class="line">18</span><br><span class="line">19</span><br><span class="line">20</span><br></pre></td><td class="code"><pre><span class="line">跑完 vm-hang-triage.sh 后，按顺序看：</span><br><span class="line"></span><br><span class="line">① 01-kernel-window.txt 里 10:50~10:58 和 11:05~11:12 有 &quot;blocked for more than&quot; 吗？</span><br><span class="line">   ├─ 有 → 看被阻塞进程名</span><br><span class="line">   │        ├─ qemu-kvm   → H1，走第四节验证存储路径</span><br><span class="line">   │        ├─ jbd2/xfs*  → 后端盘写不动，仍是 H1</span><br><span class="line">   │        └─ kswapd    → H3</span><br><span class="line">   └─ 没有 → 内核层没有 I/O 挂起的痕迹，转 ②</span><br><span class="line"></span><br><span class="line">② 03-storage.txt 里 multipath -ll 是否有 failed/faulty 路径？dmsetup status 是否有 queue_if_no_path？</span><br><span class="line">   ├─ 有 → H1 / H2</span><br><span class="line">   └─ 没有 → 转 ③</span><br><span class="line"></span><br><span class="line">③ 05-kube.txt 里 kubelet 在窗口内有没有 Unhealthy / Killing / OOMKilled？</span><br><span class="line">   ├─ 有 probe 失败 → 是 kubelet 杀 pod 导致的重启，查&quot;为什么 probe 失败&quot;（通常还是 H1）</span><br><span class="line">   └─ 没有 → 说明 pod 不是被 k8s 杀的，是你手工重启 → 回到 ①，扩大日志窗口</span><br><span class="line"></span><br><span class="line">④ 三个波次都是&quot;多台 VM 同时中招&quot;吗？</span><br><span class="line">   ├─ 是 → 节点级共因（存储/内核/资源），H1/H2/H3</span><br><span class="line">   └─ 否 → 单 VM 问题，查该 VM 的镜像/云盘/快照</span><br></pre></td></tr></table></figure>

<hr>
<h2 id="四、存储路径的专项检查（H1-深挖）"><a href="#四、存储路径的专项检查（H1-深挖）" class="headerlink" title="四、存储路径的专项检查（H1 深挖）"></a>四、存储路径的专项检查（H1 深挖）</h2><figure class="highlight bash"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br><span class="line">4</span><br><span class="line">5</span><br><span class="line">6</span><br><span class="line">7</span><br><span class="line">8</span><br><span class="line">9</span><br><span class="line">10</span><br><span class="line">11</span><br><span class="line">12</span><br><span class="line">13</span><br><span class="line">14</span><br><span class="line">15</span><br><span class="line">16</span><br></pre></td><td class="code"><pre><span class="line"><span class="comment"># 1. 路径是否在窗口内发生过 down/up</span></span><br><span class="line">journalctl -k --since <span class="string">&quot;today 09:30&quot;</span> --<span class="keyword">until</span> <span class="string">&quot;today 11:30&quot;</span> --no-pager \</span><br><span class="line">  | grep -iE <span class="string">&quot;rport|port_state|link down|link up|path.*(down|fail)|rejecting I/O|sd [0-9]&quot;</span></span><br><span class="line"></span><br><span class="line"><span class="comment"># 2. 当前路径健康度</span></span><br><span class="line">multipath -ll | grep -E <span class="string">&quot;^[0-9a-f]|failed|faulty|active|ghost&quot;</span></span><br><span class="line"><span class="built_in">cat</span> /sys/class/fc_host/host*/port_state</span><br><span class="line"></span><br><span class="line"><span class="comment"># 3. dm 设备是否带 queue_if_no_path（意味着无路径时永不返回）</span></span><br><span class="line">dmsetup table | grep -c queue_if_no_path</span><br><span class="line">dmsetup status | grep -E <span class="string">&quot;queue_if_no_path|suspended&quot;</span></span><br><span class="line"></span><br><span class="line"><span class="comment"># 4. 关键超时参数（决定&quot;卡多久&quot;）</span></span><br><span class="line">grep -hE <span class="string">&quot;no_path_retry|fast_io_fail_tmo|dev_loss_tmo|polling_interval&quot;</span> \</span><br><span class="line">     /etc/multipath.conf /etc/multipath/conf.d/* 2&gt;/dev/null</span><br><span class="line">sysctl kernel.hung_task_timeout_secs</span><br></pre></td></tr></table></figure>

<p><strong>判读</strong>：如果 <code>queue_if_no_path</code> 存在且 <code>no_path_retry</code> 是 <code>queue</code>（无限重试），那么只要所有路径短暂全 down，qemu 的 I&#x2F;O 就会无限挂起 → VM 卡死，这就是完整闭环。</p>
<hr>
<h2 id="五、加固建议（验证根因后执行，不要提前动）"><a href="#五、加固建议（验证根因后执行，不要提前动）" class="headerlink" title="五、加固建议（验证根因后执行，不要提前动）"></a>五、加固建议（验证根因后执行，不要提前动）</h2><table>
<thead>
<tr>
<th>层</th>
<th>措施</th>
<th>作用</th>
</tr>
</thead>
<tbody><tr>
<td>multipath</td>
<td><code>no_path_retry 30</code>（或 15）、<code>fast_io_fail_tmo 5</code>、<code>dev_loss_tmo 60</code>、<code>polling_interval 5</code></td>
<td>无路径时 I&#x2F;O 在限定时间后返回错误，而不是无限挂起，VM 不会”假死”</td>
</tr>
<tr>
<td>qemu&#x2F;KubeVirt</td>
<td>磁盘 <code>errorPolicy: report</code>（默认），慎用 <code>enospace</code>&#x2F;<code>retry</code></td>
<td>让 I&#x2F;O 错误快速上抛而不是长时间重试</td>
</tr>
<tr>
<td>KubeVirt</td>
<td>VM 加 <code>watchdog</code> 设备 + <code>action: reset</code></td>
<td>Guest 内检测到卡死可自愈（但无法解决 I&#x2F;O 挂起）</td>
</tr>
<tr>
<td>KubeVirt</td>
<td><code>RunStrategy: Always</code> + 监控</td>
<td>VM 异常退出时自动拉起</td>
</tr>
<tr>
<td>监控</td>
<td>采 <code>node_disk_io_time_seconds_total</code>、<code>multipath path state</code>、<code>/proc/pressure/io</code></td>
<td>提前发现路径抖动</td>
</tr>
<tr>
<td>内核</td>
<td>保留 <code>hung_task_panic=0</code> 但开启 <code>sysrq</code>，<code>kernel.hung_task_timeout_secs=120</code></td>
<td>便于下次留证</td>
</tr>
</tbody></table>
<hr>
<h2 id="六、下次复现时（重要）"><a href="#六、下次复现时（重要）" class="headerlink" title="六、下次复现时（重要）"></a>六、下次复现时（重要）</h2><p>卡死发生时<strong>不要急着重启 VM</strong>，先跑：</p>
<figure class="highlight bash"><table><tr><td class="gutter"><pre><span class="line">1</span><br></pre></td><td class="code"><pre><span class="line">./vm-hang-triage.sh --live --sysrq</span><br></pre></td></tr></table></figure>

<p><code>--sysrq</code> 会把所有 D 状态进程的内核调用栈打出来，那里面直接就有 <code>qemu → dm_io → scsi_dispatch_cmd → ...</code> 或 <code>blk_mq</code> 的阻塞点，一眼就能定位是存储路径还是别的。重启之后现场就没了，这是目前最缺的一块证据。</p>
<hr>
<h1 id="七、三个节点同时卡死（2026-11-09-更新）"><a href="#七、三个节点同时卡死（2026-11-09-更新）" class="headerlink" title="七、三个节点同时卡死（2026-11-09 更新）"></a>七、三个节点同时卡死（2026-11-09 更新）</h1><h2 id="7-1-结论先行：不是-k8s-kubevirt"><a href="#7-1-结论先行：不是-k8s-kubevirt" class="headerlink" title="7.1 结论先行：不是 k8s &#x2F; kubevirt"></a>7.1 结论先行：不是 k8s &#x2F; kubevirt</h2><table>
<thead>
<tr>
<th>理由</th>
<th>说明</th>
</tr>
</thead>
<tbody><tr>
<td>控制面解耦</td>
<td>已运行的 QEMU 不依赖 apiserver &#x2F; etcd &#x2F; virt-handler，控制面全挂 VM 照跑</td>
</tr>
<tr>
<td>组件职责</td>
<td>kubevirt 组件只管”变更动作”（开机&#x2F;迁移&#x2F;关机），不参与 guest 的 I&#x2F;O 路径</td>
</tr>
<tr>
<td>同步性</td>
<td>单个软件 bug 很难在同一时刻命中三个节点；同步中招 &#x3D; 有共享依赖</td>
</tr>
</tbody></table>
<p><strong>唯一例外</strong>：如果 VM 是被 k8s 驱逐&#x2F;重建的（<code>Killing</code>、<code>Evicted</code>、<code>NotReady</code> 事件），那才是 k8s 侧原因——但那属于”被重启”，不是”guest 卡死”。两者必须分清。</p>
<h2 id="7-2-第一步：分叉判定"><a href="#7-2-第一步：分叉判定" class="headerlink" title="7.2 第一步：分叉判定"></a>7.2 第一步：分叉判定</h2><figure class="highlight bash"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br></pre></td><td class="code"><pre><span class="line">kubectl get events -A --sort-by=.lastTimestamp \</span><br><span class="line">  | grep -iE <span class="string">&#x27;NotReady|Evict|Killing|FailedAttach|FailedMount|Unhealthy|Preempt&#x27;</span></span><br><span class="line">kubectl get nodes -o wide</span><br></pre></td></tr></table></figure>

<table>
<thead>
<tr>
<th>现象</th>
<th>判定</th>
<th>排查方向</th>
</tr>
</thead>
<tbody><tr>
<td>有 Killing &#x2F; Evicted &#x2F; NotReady</td>
<td>k8s 侧驱逐</td>
<td>节点网络、NTP 时间漂移、apiserver&#x2F;etcd 抖动</td>
</tr>
<tr>
<td>无事件，pod 一直 Running，guest 不响应</td>
<td>非 k8s</td>
<td>共享存储 &#x2F; FC &#x2F; iSCSI &#x2F; 宿主机内核</td>
</tr>
</tbody></table>
<h2 id="7-3-共因嫌疑排序（三节点同时命中）"><a href="#7-3-共因嫌疑排序（三节点同时命中）" class="headerlink" title="7.3 共因嫌疑排序（三节点同时命中）"></a>7.3 共因嫌疑排序（三节点同时命中）</h2><table>
<thead>
<tr>
<th>#</th>
<th>共因</th>
<th>典型内核证据</th>
</tr>
</thead>
<tbody><tr>
<td>1</td>
<td>共享存储阵列 &#x2F; FC 交换机</td>
<td>同分钟出现 <code>rport</code> 变化、<code>rejecting I/O</code>、<code>sd X:Y:Z timeout</code></td>
</tr>
<tr>
<td>2</td>
<td>dm-multipath 全路径 down + <code>queue_if_no_path</code></td>
<td><code>no available path</code>，I&#x2F;O 无限排队 → qemu D 状态</td>
</tr>
<tr>
<td>3</td>
<td>iSCSI 会话超时 &#x2F; 网关抖动</td>
<td><code>iscsi: session ... timeout</code></td>
</tr>
<tr>
<td>4</td>
<td>节点时间漂移</td>
<td><code>timedatectl</code> 未同步 → 证书&#x2F;心跳异常 → 三节点 NotReady</td>
</tr>
<tr>
<td>5</td>
<td>宿主机内核同批 bug &#x2F; 内存回收卡死</td>
<td><code>blocked for more than</code>、kswapd 卡住</td>
</tr>
</tbody></table>
<h2 id="7-4-决定性判据：故障时刻是否落在同一分钟"><a href="#7-4-决定性判据：故障时刻是否落在同一分钟" class="headerlink" title="7.4 决定性判据：故障时刻是否落在同一分钟"></a>7.4 决定性判据：故障时刻是否落在同一分钟</h2><blockquote><span class="custom-blockquote-svg"><svg width="24" height="24" viewBox="0 0 24 24" fill="" xmlns="http://www.w3.org/2000/svg" data-reactroot="">
<path fill="" d="M22 12C22 6.5 17.5 2 12 2C6.5 2 2 6.5 2 12C2 17.5 6.5 22 12 22C13.8 22 15.5 21.5 17 20.6L22 22L20.7 17C21.5 15.5 22 13.8 22 12Z" undefined="1"></path>
<path fill="" d="M15.97 11.5H16.04C17.12 11.5 18 12.38 18 13.47V13.53C18 14.62 17.12 15.5 16.03 15.5H15.96C14.88 15.5 14 14.62 14 13.53V13.46C14 12.38 14.88 11.5 15.97 11.5Z" undefined="1"></path>
<path fill="" d="M7.97 11.5H8.04C9.12 11.5 10 12.38 10 13.47V13.53C10 14.62 9.12 15.5 8.03 15.5H7.97C6.88 15.5 6 14.62 6 13.53V13.46C6 12.38 6.88 11.5 7.97 11.5Z" undefined="1"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M17 8.5C15.23 8.97 14.07 10.84 14.01 13.27C14 13.33 14 13.4 14 13.47V13.5"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M9 8.5C7.23 8.97 6.07 10.84 6.01 13.27C6 13.33 6 13.4 6 13.47V13.5"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M15.97 11.5H16.04C17.12 11.5 18 12.38 18 13.47V13.53C18 14.62 17.12 15.5 16.03 15.5H15.96C14.88 15.5 14 14.62 14 13.53V13.46C14 12.38 14.88 11.5 15.97 11.5Z"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M7.97 11.5H8.04C9.12 11.5 10 12.38 10 13.47V13.53C10 14.62 9.12 15.5 8.03 15.5H7.97C6.88 15.5 6 14.62 6 13.53V13.46C6 12.38 6.88 11.5 7.97 11.5Z"></path>
</svg>
</span><p>同分钟命中 → 共性依赖（阵列&#x2F;交换机）实锤<br>时间分散 → 资源压力或单点问题</p></blockquote>
<p>用 <code>cluster-hang-triage.sh</code> 一次采集所有节点并输出对齐表：</p>
<figure class="highlight bash"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br></pre></td><td class="code"><pre><span class="line">./cluster-hang-triage.sh --nodes <span class="string">&quot;node01 node02 node03&quot;</span> --since <span class="string">&quot;-4 days&quot;</span></span><br><span class="line"><span class="comment"># 关键输出：04-common-minutes.txt（同分钟多节点命中表）、06-kube.txt（是否 k8s 驱逐）</span></span><br></pre></td></tr></table></figure>

<h2 id="7-5-时间漂移单独检查（周末无人值守最常见）"><a href="#7-5-时间漂移单独检查（周末无人值守最常见）" class="headerlink" title="7.5 时间漂移单独检查（周末无人值守最常见）"></a>7.5 时间漂移单独检查（周末无人值守最常见）</h2><figure class="highlight bash"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br></pre></td><td class="code"><pre><span class="line"><span class="keyword">for</span> n <span class="keyword">in</span> node01 node02 node03; <span class="keyword">do</span></span><br><span class="line">  <span class="built_in">echo</span> <span class="string">&quot;== <span class="variable">$n</span>&quot;</span>; ssh root@<span class="variable">$n</span> <span class="string">&#x27;date -Is; timedatectl | grep -iE &quot;synchronized|NTP&quot;&#x27;</span></span><br><span class="line"><span class="keyword">done</span></span><br></pre></td></tr></table></figure>

<p>三个节点时间差超过几秒就要警惕：kubelet 证书轮换、ServiceAccount token、etcd 心跳都依赖时钟。</p>
<h2 id="7-6-确认是存储后的修复"><a href="#7-6-确认是存储后的修复" class="headerlink" title="7.6 确认是存储后的修复"></a>7.6 确认是存储后的修复</h2><figure class="highlight bash"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br><span class="line">4</span><br><span class="line">5</span><br><span class="line">6</span><br><span class="line">7</span><br><span class="line">8</span><br><span class="line">9</span><br></pre></td><td class="code"><pre><span class="line"><span class="comment"># 1. 看是否无限重试（这是&quot;卡死&quot;而非&quot;报错&quot;的根因）</span></span><br><span class="line">dmsetup table | grep -c queue_if_no_path</span><br><span class="line">grep -hE <span class="string">&quot;no_path_retry|fast_io_fail_tmo|dev_loss_tmo&quot;</span> /etc/multipath.conf /etc/multipath/conf.d/*</span><br><span class="line"></span><br><span class="line"><span class="comment"># 2. 改成有界重试（三节点统一，需重载 multipathd）</span></span><br><span class="line"><span class="comment">#    no_path_retry      30      # 最多重试 30 次后返回错误，而不是永久排队</span></span><br><span class="line"><span class="comment">#    fast_io_fail_tmo   5       # 5 秒内快速失败，让上层感知</span></span><br><span class="line"><span class="comment">#    dev_loss_tmo       60      # 设备丢失 60 秒后移除</span></span><br><span class="line">systemctl reload multipathd</span><br></pre></td></tr></table></figure>

<p>改完后，路径全断时 guest 会收到 I&#x2F;O 错误（可以重试&#x2F;告警），而不是静默挂死——这是把”不可观测的卡死”变成”可观测的故障”的关键一步。</p>
<hr>
<h2 id="7-7-现场复核（11-09-15-16）：修正——不是存储全链路故障"><a href="#7-7-现场复核（11-09-15-16）：修正——不是存储全链路故障" class="headerlink" title="7.7 现场复核（11-09 15:16）：修正——不是存储全链路故障"></a>7.7 现场复核（11-09 15:16）：修正——不是存储全链路故障</h2><h3 id="实测分布"><a href="#实测分布" class="headerlink" title="实测分布"></a>实测分布</h3><table>
<thead>
<tr>
<th>分组</th>
<th>数量</th>
<th>节点分布</th>
</tr>
</thead>
<tbody><tr>
<td>受影响（3d4h &#x2F; 2d23h，手工重启）</td>
<td>7 台</td>
<td>node01 × 3、node02 × 3、node03 × 1</td>
</tr>
<tr>
<td><strong>未受影响（17d，一直在跑）</strong></td>
<td>8 台</td>
<td><strong>全部在 node03</strong></td>
</tr>
</tbody></table>
<h3 id="关键推论：否定”共享阵列-FC-全链路”假设"><a href="#关键推论：否定”共享阵列-FC-全链路”假设" class="headerlink" title="关键推论：否定”共享阵列 &#x2F; FC 全链路”假设"></a>关键推论：否定”共享阵列 &#x2F; FC 全链路”假设</h3><p>node03 上那 8 台 VM 在<strong>同一个故障窗口（11&#x2F;06 10:15–11:20）毫发无损</strong>。如果根因是存储阵列、FC 交换机或 iSCSI 网关这类三节点共享的基础设施，它们没有理由幸存。</p>
<p><strong>所以故障是”选择性命中”的</strong>——命中的是特定的 VM &#x2F; 特定的卷，而不是整个存储栈。</p>
<h3 id="关于-hp-volume-pod-的更正"><a href="#关于-hp-volume-pod-的更正" class="headerlink" title="关于 hp-volume pod 的更正"></a>关于 hp-volume pod 的更正</h3><p><code>hp-volume-*</code> <strong>不是存储网关</strong>。describe 结果：</p>
<figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br><span class="line">4</span><br></pre></td><td class="code"><pre><span class="line">container: hotplug-disk</span><br><span class="line">command: /bin/sh -c /usr/bin/container-disk --copy-path /path/hp</span><br><span class="line">image: virt-launcher:v1.6.2.8-amd64</span><br><span class="line">Volumes: vol-ywknjjc6 (PVC), hotplug-disks (EmptyDir)</span><br></pre></td></tr></table></figure>

<p>它是<strong>每卷一个、与 VM 同生命周期的卷准备辅助 pod</strong>，挂载该 VM 的 PVC。之前”数据路径跨节点”的猜想不成立。</p>
<h3 id="新的头号假设：按卷发生的选择性事件"><a href="#新的头号假设：按卷发生的选择性事件" class="headerlink" title="新的头号假设：按卷发生的选择性事件"></a>新的头号假设：按卷发生的选择性事件</h3><p>命中特征：特定时刻（10:56:46、11:10:48）+ 特定卷 + 块设备被再次独占打开。最可能是存储侧的<strong>按卷操作</strong>在那一刻动了这些盘：</p>
<ol>
<li>快照 &#x2F; 备份任务（平台 CBS 备份策略最典型）</li>
<li>云盘热挂载 &#x2F; 卸载（<code>hotplug-disk</code> 容器正是干这个的）</li>
<li>卷扩容 &#x2F; 克隆</li>
<li>冷迁移或在线迁移</li>
</ol>
<p><strong>验证方式</strong>：用 Prometheus 回看 <code>kubevirt_vmi_info</code> 在 11&#x2F;06 10:50 的实例值，拿重启前的真实节点分布（详见下方命令），再对照平台侧的备份&#x2F;快照任务记录。</p>
<h3 id="待查异常项"><a href="#待查异常项" class="headerlink" title="待查异常项"></a>待查异常项</h3><ul>
<li><code>os-kubevirt-set-cronjob</code> 在 kubevirt 命名空间<strong>每 2 分钟执行一次</strong>（schedule number 29903470&#x2F;29903472 差值为 2）。需确认它做什么，是否触碰 VMI 对象。</li>
<li>15 台 VM 只有 14 个 hp-volume pod，存在一对一缺口，需确认哪台没有、为什么。</li>
</ul>
<hr>
<h2 id="7-8-存储底座更正（11-09-15-21）：是-unicloud-sds，不是-FC-阵列"><a href="#7-8-存储底座更正（11-09-15-21）：是-unicloud-sds，不是-FC-阵列" class="headerlink" title="7.8 存储底座更正（11-09 15:21）：是 unicloud-sds，不是 FC&#x2F;阵列"></a>7.8 存储底座更正（11-09 15:21）：是 unicloud-sds，不是 FC&#x2F;阵列</h2><h3 id="实测事实"><a href="#实测事实" class="headerlink" title="实测事实"></a>实测事实</h3><table>
<thead>
<tr>
<th>项</th>
<th>实际值</th>
</tr>
</thead>
<tbody><tr>
<td>StorageClass</td>
<td><code>unicloud-sds</code>（另有 <code>unicloud-sds-noflatten</code> 给镜像用）</td>
</tr>
<tr>
<td>AccessModes</td>
<td><strong>RWX</strong>（全部卷）</td>
</tr>
<tr>
<td>VolumeMode</td>
<td><strong>Block</strong></td>
</tr>
<tr>
<td>后端</td>
<td>平台自研分布式块存储（SDS），非 HPE 阵列 &#x2F; 非 FC</td>
</tr>
</tbody></table>
<p><strong>结论：第七节 7.1–7.6 里所有关于 FC &#x2F; multipath &#x2F; <code>no_path_retry</code> 的建议全部作废</strong>，那是基于 <code>hp-volume</code> 名字的误判。</p>
<h3 id="结构性冲突（新的核心假设）"><a href="#结构性冲突（新的核心假设）" class="headerlink" title="结构性冲突（新的核心假设）"></a>结构性冲突（新的核心假设）</h3><p><code>RWX</code> + <code>Block</code> + qemu 独占打开，这三者组合本身是脆弱的：</p>
<ul>
<li>RWX 允许多个节点同时挂同一块盘；</li>
<li>但 qemu 给 guest 挂块设备时要 <code>O_EXCL</code> 独占写，防止两个写入者损坏数据；</li>
<li>只要出现任何”第二个打开者”——残留 attach、备份挂载、<code>hp-volume</code> 卷准备、另一节点未清理的旧 attach——内核就打印<br><code>VFS: Open an exclusive opened block device for write</code>。</li>
</ul>
<p><strong>这正好解释了 10:56:46 和 11:10:48 那两条日志。</strong> 它们不是”某进程在抢盘”，而是”RWX 多挂语义与 qemu 独占语义撞车”的表征。</p>
<h3 id="新的排查维度"><a href="#新的排查维度" class="headerlink" title="新的排查维度"></a>新的排查维度</h3><p>既然用的是分布式存储，<strong>k8s 节点维度不再有意义</strong>——卷落在哪些 OSD &#x2F; 存储节点上、走哪条数据路径，才是相关性所在。node01&#x2F;node02 中招多很可能只是卷的后端位置恰好重合。</p>
<p>需要转向：</p>
<ol>
<li><code>unicloud-sds</code> 的 provisioner 是谁、有没有 CRD 能查卷的后端分布；</li>
<li>11&#x2F;06 10:50–11:15 SDS 侧有没有告警、慢卷、OSD&#x2F;存储节点重启、数据重建；</li>
<li>当天有没有卷生命周期操作（<code>unicloud-sds-noflatten</code> 的存在说明 SDS 有 flatten&#x2F;快照链；<code>img-vm-irzd49zl</code> 20Gi 建于 11&#x2F;06 前后）；</li>
<li>每个卷的 <code>volumeattachment</code> 是否有残留多重挂载。</li>
</ol>

