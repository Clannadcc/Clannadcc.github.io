---
title: "KubeVirt 虚拟机 PromQL 查询手册"
date: 2026-11-06 17:56:00
permalink: page/kubevirt-promql/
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
</span><p>环境：KubeVirt &#x2F; 命名空间 <code>vm-188e1ac</code> &#x2F; 节点 node02<br>用途：查虚拟机 ID、VM↔节点↔Pod 映射，以及配合 10:19 &#x2F; 10:58 &#x2F; 11:12 卡死排查</p></blockquote>
<hr>
<h2 id="0-先确认数据源（很重要，否则下面全是空结果）"><a href="#0-先确认数据源（很重要，否则下面全是空结果）" class="headerlink" title="0. 先确认数据源（很重要，否则下面全是空结果）"></a>0. 先确认数据源（很重要，否则下面全是空结果）</h2><p>KubeVirt 指标不是默认就被采集的，取决于有没有对应的 ServiceMonitor。先验一下：</p>
<figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br><span class="line">4</span><br><span class="line">5</span><br></pre></td><td class="code"><pre><span class="line"># 有没有 KubeVirt 指标</span><br><span class="line">count(kubevirt_vmi_info)</span><br><span class="line"></span><br><span class="line"># 有没有 kube-state-metrics</span><br><span class="line">count(kube_node_info)</span><br></pre></td></tr></table></figure>

<ul>
<li>两个都 &gt; 0 → 继续往下；</li>
<li><code>kubevirt_vmi_info</code> 为空 → 只能用 kube-state-metrics 那条路（§2），或者让平台补采集；</li>
<li>都为空 → 这个 Prometheus 压根没采这两个 target，需要先配 scrape。</li>
</ul>
<p>指标名对不上时（KubeVirt 版本差异较大），直接拉全量名字列表：</p>
<figure class="highlight bash"><table><tr><td class="gutter"><pre><span class="line">1</span><br></pre></td><td class="code"><pre><span class="line">curl -s <span class="string">&#x27;http://127.0.0.1:19090/api/v1/label/__name__/values&#x27;</span> | <span class="built_in">tr</span> <span class="string">&#x27;,&#x27;</span> <span class="string">&#x27;\n&#x27;</span> | grep -i kubevirt | <span class="built_in">sort</span></span><br></pre></td></tr></table></figure>

<hr>
<h2 id="1-虚拟机-ID-——-四种”ID”要分清"><a href="#1-虚拟机-ID-——-四种”ID”要分清" class="headerlink" title="1. 虚拟机 ID —— 四种”ID”要分清"></a>1. 虚拟机 ID —— 四种”ID”要分清</h2><p>KubeVirt 里说”虚拟机 ID”，可能指四个不同的东西，按需取：</p>
<table>
<thead>
<tr>
<th>想拿什么</th>
<th>取值方式</th>
<th>说明</th>
</tr>
</thead>
<tbody><tr>
<td><strong>VM &#x2F; VMI 名字</strong></td>
<td><code>kubevirt_vmi_info</code> 的 <code>name</code> 标签</td>
<td>最常用，就是你 <code>kubectl get vmi</code> 看到的名字</td>
</tr>
<tr>
<td><strong>VMI UID</strong>（真正的唯一 ID）</td>
<td><code>kube_pod_labels</code> 的 <code>label_kubevirt_io_created_by</code></td>
<td>UUID 形式，重建后变化；提工单&#x2F;对账用这个</td>
</tr>
<tr>
<td><strong>virt-launcher Pod 名</strong></td>
<td><code>kube_pod_labels</code> 的 <code>pod</code> 标签</td>
<td>排查宿主机问题时用它定位</td>
</tr>
<tr>
<td><strong>VM 对象名</strong></td>
<td><code>label_vm_kubevirt_io_name</code></td>
<td>VM 和 VMI 同名时两者一致</td>
</tr>
</tbody></table>
<h3 id="1-1-列出所有虚拟机（名字-节点-状态）"><a href="#1-1-列出所有虚拟机（名字-节点-状态）" class="headerlink" title="1.1 列出所有虚拟机（名字 + 节点 + 状态）"></a>1.1 列出所有虚拟机（名字 + 节点 + 状态）</h3><figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br></pre></td><td class="code"><pre><span class="line">kubevirt_vmi_info&#123;namespace=&quot;vm-188e1ac&quot;&#125;</span><br></pre></td></tr></table></figure>

<p>在 <code>/graph</code> 里切到 <strong>Table</strong> 视图，就能看到 <code>name</code> &#x2F; <code>node</code> &#x2F; <code>phase</code> &#x2F; <code>kubevirt_os</code> 几列。只想看名字和节点：</p>
<figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br></pre></td><td class="code"><pre><span class="line">sort by (name) (</span><br><span class="line">  kubevirt_vmi_info&#123;namespace=&quot;vm-188e1ac&quot;&#125;</span><br><span class="line">)</span><br></pre></td></tr></table></figure>

<p>只要名字列表：</p>
<figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br></pre></td><td class="code"><pre><span class="line">group by (name) (kubevirt_vmi_info&#123;namespace=&quot;vm-188e1ac&quot;&#125;)</span><br></pre></td></tr></table></figure>

<h3 id="1-2-拿-VM-的-UID（唯一-ID）"><a href="#1-2-拿-VM-的-UID（唯一-ID）" class="headerlink" title="1.2 拿 VM 的 UID（唯一 ID）"></a>1.2 拿 VM 的 UID（唯一 ID）</h3><figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br></pre></td><td class="code"><pre><span class="line">kube_pod_labels&#123;namespace=&quot;vm-188e1ac&quot;, label_kubevirt_io_created_by!=&quot;&quot;&#125;</span><br></pre></td></tr></table></figure>

<p>结果的 <code>label_kubevirt_io_created_by</code> 就是 VMI 的 UID。用 Table 视图看得最清楚。</p>
<h3 id="1-3-按-VM-名字精确查一台"><a href="#1-3-按-VM-名字精确查一台" class="headerlink" title="1.3 按 VM 名字精确查一台"></a>1.3 按 VM 名字精确查一台</h3><figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br></pre></td><td class="code"><pre><span class="line">kubevirt_vmi_info&#123;namespace=&quot;vm-188e1ac&quot;, name=&quot;你的虚拟机名&quot;&#125;</span><br></pre></td></tr></table></figure>

<h3 id="1-4-只查”正在运行”的"><a href="#1-4-只查”正在运行”的" class="headerlink" title="1.4 只查”正在运行”的"></a>1.4 只查”正在运行”的</h3><figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br></pre></td><td class="code"><pre><span class="line">kubevirt_vmi_info&#123;namespace=&quot;vm-188e1ac&quot;, phase=&quot;Running&quot;&#125;</span><br></pre></td></tr></table></figure>

<h3 id="1-5-各状态数量"><a href="#1-5-各状态数量" class="headerlink" title="1.5 各状态数量"></a>1.5 各状态数量</h3><figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br></pre></td><td class="code"><pre><span class="line">kubevirt_vmi_phase_count&#123;namespace=&quot;vm-188e1ac&quot;&#125;</span><br></pre></td></tr></table></figure>

<hr>
<h2 id="2-VM-↔-节点-↔-virt-launcher-Pod-三张表对齐"><a href="#2-VM-↔-节点-↔-virt-launcher-Pod-三张表对齐" class="headerlink" title="2. VM ↔ 节点 ↔ virt-launcher Pod 三张表对齐"></a>2. VM ↔ 节点 ↔ virt-launcher Pod 三张表对齐</h2><h3 id="2-1-VM-→-节点"><a href="#2-1-VM-→-节点" class="headerlink" title="2.1 VM → 节点"></a>2.1 VM → 节点</h3><figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br></pre></td><td class="code"><pre><span class="line">kubevirt_vmi_info&#123;namespace=&quot;vm-188e1ac&quot;&#125;</span><br></pre></td></tr></table></figure>

<p>（<code>node</code> 标签），或聚合成节点维度：</p>
<figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br></pre></td><td class="code"><pre><span class="line">count by (node) (kubevirt_vmi_info&#123;namespace=&quot;vm-188e1ac&quot;&#125;)</span><br></pre></td></tr></table></figure>

<h3 id="2-2-Pod-→-VM（kube-state-metrics-路径，不依赖-KubeVirt-指标）"><a href="#2-2-Pod-→-VM（kube-state-metrics-路径，不依赖-KubeVirt-指标）" class="headerlink" title="2.2 Pod → VM（kube-state-metrics 路径，不依赖 KubeVirt 指标）"></a>2.2 Pod → VM（kube-state-metrics 路径，不依赖 KubeVirt 指标）</h3><figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br><span class="line">4</span><br><span class="line">5</span><br></pre></td><td class="code"><pre><span class="line">kube_pod_labels&#123;</span><br><span class="line">  namespace=&quot;vm-188e1ac&quot;,</span><br><span class="line">  pod=~&quot;virt-launcher-.*&quot;,</span><br><span class="line">  label_vm_kubevirt_io_name!=&quot;&quot;</span><br><span class="line">&#125;</span><br></pre></td></tr></table></figure>

<p>Table 视图里三列直接对上：<code>pod</code>（virt-launcher-xxx）、<code>label_vm_kubevirt_io_name</code>（VM 名）、<code>label_kubevirt_io_node</code>（节点）。</p>
<h3 id="2-3-哪些-pod-最近重启过（对应-10-19-10-58-11-12-那批）"><a href="#2-3-哪些-pod-最近重启过（对应-10-19-10-58-11-12-那批）" class="headerlink" title="2.3 哪些 pod 最近重启过（对应 10:19 &#x2F; 10:58 &#x2F; 11:12 那批）"></a>2.3 哪些 pod 最近重启过（对应 10:19 &#x2F; 10:58 &#x2F; 11:12 那批）</h3><figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br><span class="line">4</span><br><span class="line">5</span><br><span class="line">6</span><br><span class="line">7</span><br><span class="line">8</span><br></pre></td><td class="code"><pre><span class="line"># 重启次数 &gt; 0</span><br><span class="line">kube_pod_container_status_restarts_total&#123;namespace=&quot;vm-188e1ac&quot;, container=&quot;compute&quot;&#125; &gt; 0</span><br><span class="line"></span><br><span class="line"># pod 启动时间（Unix 时间戳，换算后就是 AGE 的起点）</span><br><span class="line">kube_pod_start_time&#123;namespace=&quot;vm-188e1ac&quot;, pod=~&quot;virt-launcher-.*&quot;&#125;</span><br><span class="line"></span><br><span class="line"># 用启动时间算出&quot;几小时前启动的&quot;，直接对比 5-6 小时</span><br><span class="line">(time() - kube_pod_start_time&#123;namespace=&quot;vm-188e1ac&quot;, pod=~&quot;virt-launcher-.*&quot;&#125;) / 3600</span><br></pre></td></tr></table></figure>

<p>最后一条特别有用：<strong>结果在 5~7 之间的，就是今天上午那批卡死重启的 VM</strong>，比手工算 AGE 准。</p>
<hr>
<h2 id="3-卡死时段（09-00–12-00）专用查询"><a href="#3-卡死时段（09-00–12-00）专用查询" class="headerlink" title="3. 卡死时段（09:00–12:00）专用查询"></a>3. 卡死时段（09:00–12:00）专用查询</h2><p>把 <code>name</code> 换成具体 VM，或去掉只看全局。</p>
<h3 id="3-1-vCPU-延迟（卡死最灵敏的指标）"><a href="#3-1-vCPU-延迟（卡死最灵敏的指标）" class="headerlink" title="3.1 vCPU 延迟（卡死最灵敏的指标）"></a>3.1 vCPU 延迟（卡死最灵敏的指标）</h3><figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br></pre></td><td class="code"><pre><span class="line"># vCPU 等待延迟，卡死时会飙高</span><br><span class="line">rate(kubevirt_vmi_vcpu_delay_seconds_total&#123;namespace=&quot;vm-188e1ac&quot;&#125;[5m])</span><br></pre></td></tr></table></figure>

<h3 id="3-2-存储-IOPS-是否归零（配合-dm-11-dm-17-的线索）"><a href="#3-2-存储-IOPS-是否归零（配合-dm-11-dm-17-的线索）" class="headerlink" title="3.2 存储 IOPS 是否归零（配合 dm-11 &#x2F; dm-17 的线索）"></a>3.2 存储 IOPS 是否归零（配合 dm-11 &#x2F; dm-17 的线索）</h3><figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br></pre></td><td class="code"><pre><span class="line">rate(kubevirt_vmi_storage_iops_read_total&#123;namespace=&quot;vm-188e1ac&quot;&#125;[5m])</span><br><span class="line">rate(kubevirt_vmi_storage_iops_write_total&#123;namespace=&quot;vm-188e1ac&quot;&#125;[5m])</span><br></pre></td></tr></table></figure>

<blockquote><span class="custom-blockquote-svg"><svg width="24" height="24" viewBox="0 0 24 24" fill="" xmlns="http://www.w3.org/2000/svg" data-reactroot="">
<path fill="" d="M22 12C22 6.5 17.5 2 12 2C6.5 2 2 6.5 2 12C2 17.5 6.5 22 12 22C13.8 22 15.5 21.5 17 20.6L22 22L20.7 17C21.5 15.5 22 13.8 22 12Z" undefined="1"></path>
<path fill="" d="M15.97 11.5H16.04C17.12 11.5 18 12.38 18 13.47V13.53C18 14.62 17.12 15.5 16.03 15.5H15.96C14.88 15.5 14 14.62 14 13.53V13.46C14 12.38 14.88 11.5 15.97 11.5Z" undefined="1"></path>
<path fill="" d="M7.97 11.5H8.04C9.12 11.5 10 12.38 10 13.47V13.53C10 14.62 9.12 15.5 8.03 15.5H7.97C6.88 15.5 6 14.62 6 13.53V13.46C6 12.38 6.88 11.5 7.97 11.5Z" undefined="1"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M17 8.5C15.23 8.97 14.07 10.84 14.01 13.27C14 13.33 14 13.4 14 13.47V13.5"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M9 8.5C7.23 8.97 6.07 10.84 6.01 13.27C6 13.33 6 13.4 6 13.47V13.5"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M15.97 11.5H16.04C17.12 11.5 18 12.38 18 13.47V13.53C18 14.62 17.12 15.5 16.03 15.5H15.96C14.88 15.5 14 14.62 14 13.53V13.46C14 12.38 14.88 11.5 15.97 11.5Z"></path>
<path stroke-linejoin="round" stroke-linecap="round" stroke-miterlimit="10" stroke-width="2" stroke="" d="M7.97 11.5H8.04C9.12 11.5 10 12.38 10 13.47V13.53C10 14.62 9.12 15.5 8.03 15.5H7.97C6.88 15.5 6 14.62 6 13.53V13.46C6 12.38 6.88 11.5 7.97 11.5Z"></path>
</svg>
</span><p>判读：正常虚拟机持续有写 IOPS。<strong>如果某台 VM 的写 IOPS 在 10:56 和 11:10 前后突然掉到 0 并持续</strong>，就是 qemu 卡在 I&#x2F;O 上、写不下去的直接证据——这和内核那条 <code>exclusive opened block device</code> 完全吻合。</p></blockquote>
<h3 id="3-3-存储吞吐"><a href="#3-3-存储吞吐" class="headerlink" title="3.3 存储吞吐"></a>3.3 存储吞吐</h3><figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br></pre></td><td class="code"><pre><span class="line">rate(kubevirt_vmi_storage_read_traffic_bytes_total&#123;namespace=&quot;vm-188e1ac&quot;&#125;[5m])</span><br><span class="line">rate(kubevirt_vmi_storage_write_traffic_bytes_total&#123;namespace=&quot;vm-188e1ac&quot;&#125;[5m])</span><br></pre></td></tr></table></figure>

<h3 id="3-4-内存-是否被-balloon-回收异常"><a href="#3-4-内存-是否被-balloon-回收异常" class="headerlink" title="3.4 内存 &#x2F; 是否被 balloon 回收异常"></a>3.4 内存 &#x2F; 是否被 balloon 回收异常</h3><figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br></pre></td><td class="code"><pre><span class="line">kubevirt_vmi_memory_resident_bytes&#123;namespace=&quot;vm-188e1ac&quot;&#125;</span><br><span class="line">kubevirt_vmi_memory_available_bytes&#123;namespace=&quot;vm-188e1ac&quot;&#125;</span><br></pre></td></tr></table></figure>

<h3 id="3-5-网络是否断（排除”网络不通”被误判成卡死）"><a href="#3-5-网络是否断（排除”网络不通”被误判成卡死）" class="headerlink" title="3.5 网络是否断（排除”网络不通”被误判成卡死）"></a>3.5 网络是否断（排除”网络不通”被误判成卡死）</h3><figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br></pre></td><td class="code"><pre><span class="line">rate(kubevirt_vmi_network_receive_bytes_total&#123;namespace=&quot;vm-188e1ac&quot;&#125;[5m])</span><br><span class="line">rate(kubevirt_vmi_network_transmit_bytes_total&#123;namespace=&quot;vm-188e1ac&quot;&#125;[5m])</span><br></pre></td></tr></table></figure>

<h3 id="3-6-节点侧：是不是整个节点-I-O-挂了"><a href="#3-6-节点侧：是不是整个节点-I-O-挂了" class="headerlink" title="3.6 节点侧：是不是整个节点 I&#x2F;O 挂了"></a>3.6 节点侧：是不是整个节点 I&#x2F;O 挂了</h3><figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br></pre></td><td class="code"><pre><span class="line">rate(node_pressure_io_stalled_seconds_total[5m])</span><br><span class="line">rate(node_disk_io_time_seconds_total[5m])</span><br><span class="line">rate(node_disk_write_time_seconds_total[5m]) / rate(node_disk_writes_completed_total[5m])</span><br></pre></td></tr></table></figure>

<hr>
<h2 id="4-一句话定位：卡死到底是”VM-自己”还是”节点-存储”"><a href="#4-一句话定位：卡死到底是”VM-自己”还是”节点-存储”" class="headerlink" title="4. 一句话定位：卡死到底是”VM 自己”还是”节点&#x2F;存储”"></a>4. 一句话定位：卡死到底是”VM 自己”还是”节点&#x2F;存储”</h2><p>按顺序在 09:00–12:00 窗口看：</p>
<ol>
<li>§3.6 节点 I&#x2F;O 时间是否打满 → 打满 → 主机&#x2F;存储问题，不是单台 VM；</li>
<li>§3.2 多台 VM 的写 IOPS 是否<strong>同时</strong>归零 → 同时 → 共因（存储路径）；</li>
<li>§3.1 vCPU delay 是否飙高但 IOPS 正常 → CPU 争抢，查节点 load；</li>
<li>全部正常但 VM 就是不动 → 上宿主机抓 <code>sysrq-w</code>（见 <code>vm-hang-triage.sh --live --sysrq</code>）。</li>
</ol>
<hr>
<h2 id="5-可加的告警表达式"><a href="#5-可加的告警表达式" class="headerlink" title="5. 可加的告警表达式"></a>5. 可加的告警表达式</h2><figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br><span class="line">4</span><br><span class="line">5</span><br><span class="line">6</span><br><span class="line">7</span><br><span class="line">8</span><br><span class="line">9</span><br><span class="line">10</span><br><span class="line">11</span><br></pre></td><td class="code"><pre><span class="line"># VM 写 IOPS 归零超过 3 分钟（疑似 I/O 挂起）</span><br><span class="line">sum by (namespace, name) (</span><br><span class="line">  rate(kubevirt_vmi_storage_iops_write_total&#123;namespace=&quot;vm-188e1ac&quot;&#125;[3m])</span><br><span class="line">) == 0</span><br><span class="line">and on (namespace, name)</span><br><span class="line">sum by (namespace, name) (</span><br><span class="line">  rate(kubevirt_vmi_storage_iops_write_total&#123;namespace=&quot;vm-188e1ac&quot;&#125;[3m] offset 5m)</span><br><span class="line">) &gt; 0</span><br><span class="line"></span><br><span class="line"># virt-launcher 重启</span><br><span class="line">increase(kube_pod_container_status_restarts_total&#123;namespace=&quot;vm-188e1ac&quot;, container=&quot;compute&quot;&#125;[10m]) &gt; 0</span><br></pre></td></tr></table></figure>

<hr>
<h2 id="6-用法提示"><a href="#6-用法提示" class="headerlink" title="6. 用法提示"></a>6. 用法提示</h2><ul>
<li>查到的 <code>name</code> 直接拿去 <code>kubectl -n vm-188e1ac get vmi &lt;name&gt; -o yaml</code> 看详情；</li>
<li>想从 VM 反查 dm 设备：先拿 <code>pod</code> 名，再在 node02 上<br><code>ps -eo pid,args | grep &lt;pod 内的 qemu&gt;</code> 或按 <code>/proc/&lt;pid&gt;/cmdline</code> 里的 <code>file=/dev/dm-XX</code> 对；</li>
<li><code>/graph</code> 里切换 <strong>Graph &#x2F; Table</strong>：找 ID 用 Table，看趋势用 Graph；</li>
<li>时间范围一定要手动选 <code>09:00</code>–<code>12:00</code>，默认是最近 1 小时，看不到今天上午的现场。</li>
</ul>

