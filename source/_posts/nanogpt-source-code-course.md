---
title: "nanoGPT 源码课 · 330 行读懂 Transformer"
date: 2026-12-09 11:30:00
updated: 2026-12-09 11:33:39
categories:
  - ["源码分析", "AI 基础设施"]
tags:
  - "源码分析"
  - "AI 基础设施"
  - "nanoGPT"
  - "Transformer"
  - "GPT-2"
  - "Attention"
  - "Self-Attention"
  - "PyTorch"
  - "LLM 训练"
comments: true
---

<p>一个 token 从整数 id 进来，到「下一个词是词表里哪一个」的 50304 项打分表出去，中间经过了谁的手？和本站已讲的 vLLM&#x2F;SGLang&#x2F;llama.cpp 不同，这次不看推理引擎的调度魔法，看<strong>被它们优化的那个东西本身</strong>：Transformer。karpathy 的 nanoGPT 把 GPT-2 的全部模型定义压进 <strong>model.py 一个 330 行的文件</strong>——5 个类搭成一座塔：LayerNorm（稳压阀）→ CausalSelfAttention（会议室）→ MLP（加工车间）→ Block（标准楼层）→ GPT（整栋楼）。训练是一个 while True，生成是一个 for 循环，没有服务、没有 RPC、没有 KV cache。读懂这 330 行，attention、多头、因果掩码、残差、weight tying 这些词就不再是黑盒。</p>
<p>这份导读面向「会 C 和 Linux 命令行，但没接触过注意力机制、张量运算、PyTorch、自回归生成」的读者。基线是 <strong>master（commit <code>3adf61e</code>，2025-11-12）</strong>，全部行号由 AST 脚本解析并构建期逐条校验。</p>
<span id="more"></span>

<h2 id="基线"><a href="#基线" class="headerlink" title="基线"></a>基线</h2><table>
<thead>
<tr>
<th>项目</th>
<th>数值</th>
</tr>
</thead>
<tbody><tr>
<td>nanoGPT</td>
<td><code>~/git/nanoGPT</code> · master · commit <code>3adf61e</code> · <strong>15 个 Python 文件 &#x2F; 1,220 行</strong></td>
</tr>
<tr>
<td>模型定义</td>
<td><code>model.py</code> <strong>330 行</strong>：6 个类（LayerNorm &#x2F; CausalSelfAttention &#x2F; MLP &#x2F; Block &#x2F; GPTConfig &#x2F; GPT）</td>
</tr>
<tr>
<td>训练循环</td>
<td><code>train.py</code> 336 行 · 42 个模块级配置变量 · 一个 while True</td>
</tr>
<tr>
<td>配置系统</td>
<td><code>configurator.py</code> <strong>47 行</strong> exec 黑魔法 + 7 个预设配置文件</td>
</tr>
<tr>
<td>关键锚点</td>
<td><strong>94 个源码行号</strong>，AST&#x2F;正则定位，构建期逐条校验（本次修正 8 处漂移后通过）</td>
</tr>
</tbody></table>
<p><strong>在线课程</strong>：<a href="/course/nanogpt/index.html">nanoGPT 源码课</a>（交互式：GPT 大楼可点击架构图、前向传播 12 步动画（训练&#x2F;推理路径切换）、注意力形状之旅时序图、GPTConfig + 5 个类成员 + checkpoint&#x2F;meta 键表浏览器、38 个策展参数 + 42 个全量变量、50 条术语表、69 条自检清单）</p>
<h2 id="先建立心智模型：一栋写字楼"><a href="#先建立心智模型：一栋写字楼" class="headerlink" title="先建立心智模型：一栋写字楼"></a>先建立心智模型：一栋写字楼</h2><ul>
<li><strong>token 是来访者</strong>：进门查档案换能力画像（wte 词嵌入 50304×768 查表），领座次胸牌（wpe 位置嵌入 1024×768），两者<strong>相加</strong>不是拼接（model.py:179）。</li>
<li><strong>12 层楼是 12 个 Block</strong>：每层先开会（Attention：每个 token 听前面所有 token 说话），再独立深加工（MLP：768→3072→GELU→768）。门口有稳压器（LayerNorm），楼里有直通电梯（残差 <code>x = x + f(x)</code>，model.py:104-105）——电梯就是梯度高速公路，12 层训得动全靠它。</li>
<li><strong>顶楼翻译部是 lm_head</strong>：768 维想法 → 50304 项打分表。它和进门档案柜<strong>共用同一块内存</strong>（weight tying，model.py:138），省 3860 万参数——124M 模型的 31%。</li>
<li><strong>训练是对答案调旋钮</strong>：标准答案就是输入右移一位（train.py:125），交叉熵打分错误 → backward → AdamW 调权重，重复 60 万步。</li>
<li><strong>生成是掷骰子接龙</strong>：打分 ÷ temperature → top-k 截断 → softmax → multinomial 抽签 → 拼回输入重读全文再来一轮（model.py:312-328）。没有 KV cache，这是它和推理引擎的本质定位差异。</li>
</ul>
<h2 id="这一课最容易踩的六个认知陷阱"><a href="#这一课最容易踩的六个认知陷阱" class="headerlink" title="这一课最容易踩的六个认知陷阱"></a>这一课最容易踩的六个认知陷阱</h2><ol>
<li><strong>「多头注意力 &#x3D; 12 个独立模块」——错。</strong> 只有一个 <code>c_attn</code> Linear（768→2304），一次投影 split 三份，view+transpose 拆成 12 个 64 维分会场（model.py:35,56-59）。「多头」是 reshape，零拷贝换视角。</li>
<li><strong>「缩放因子是 √768」——错。</strong> 是 <strong>√64</strong>（每头维度），<code>1.0 / math.sqrt(k.size(-1))</code>（model.py:67）。用错缩放 softmax 温度就不对。</li>
<li><strong>「位置信息拼接在词向量后面」——错。</strong> 逐元素相加，维度不变。且 nanoGPT 的位置嵌入是<strong>可学习表</strong>不是原论文正弦函数——表只有 1024 行，这就是它无法外推更长上下文的结构原因。</li>
<li><strong>「推理时只处理最后一个 token」——错。</strong> 整个序列都要过 12 层，只是 <strong>lm_head 这一步</strong>只算最后位置（model.py:190，注释原话 “inference-time mini-optimization”）。没有 KV cache，每生成 1 token 全部重算。</li>
<li><strong>「–dropout&#x3D;0 能关 dropout」——启动即崩。</strong> configurator 的类型断言 <code>type(attempt) == type(globals()[key])</code>（configurator.py:42）：默认 0.0 是 float，你传 0 是 int，断言失败。必须写 <code>--dropout=0.0</code>。同类陷阱：<code>temperature=0</code> 会<strong>除零</strong>（generate 没有贪心分支，model.py:318）。</li>
<li><strong>「bias 有个统一默认值」——三处不一致。</strong> GPTConfig.bias&#x3D;<strong>True</strong>（对齐 GPT-2，model.py:116）、train.py bias&#x3D;<strong>False</strong>（注释：a bit better and faster，train.py:56）、from_pretrained 强制 <strong>True</strong>（model.py:225）。实际训练走 False。</li>
</ol>
<h2 id="课程的九个模块"><a href="#课程的九个模块" class="headerlink" title="课程的九个模块"></a>课程的九个模块</h2><ol>
<li><strong>整体架构</strong>——一个文件五个类、单进程单循环；DDP 是复制进程不是切模型</li>
<li><strong>主流程：前向 12 步</strong>——(B,T) 整数 → 嵌入相加 → 12 层形状保持变换 → ln_f → lm_head → loss&#x2F;采样，可单步动画、切训练&#x2F;推理路径，每步标张量形状</li>
<li><strong>数据层</strong>——uint16 裸流 + np.memmap（等价 C 的 mmap）+ 随机窗口；y&#x3D;x 右移一位，监督信号免费自带；每 batch 重建 memmap 防内存泄漏（注释原话）</li>
<li><strong>配置系统</strong>——47 行 exec 黑魔法：配置文件是被执行的 Python 代码，作者自评 “Probably a terrible idea”；灵活与 RCE 的一体两面</li>
<li><strong>注意力引擎</strong>——48 行逐段拆：QKV 合并投影、reshape 拆头、-inf 掩码、flash&#x2F;手动双路径（SDPA 融合 kernel 不物化 T×T 矩阵）</li>
<li><strong>高性能六层</strong>——FlashAttention、torch.compile（README 实测 250→135ms&#x2F;iter）、bf16 autocast、TF32、fused AdamW、pin_memory 预取；外加词表补齐 64 倍数、推理 lm_head 剪裁。每层说清<strong>靠什么机制</strong>省时间</li>
<li><strong>训练循环与资源控制</strong>——梯度累积 40 微步凑 0.5M token 大 batch；DDP 自动 &#x2F;&#x2F;&#x3D;world_size 保持有效批恒定；手写 no_sync 只在最后微步 all-reduce；warmup+余弦 lr；MFU 仪表盘（PaLM 公式 &#x2F; A100 312 TFLOPS）</li>
<li><strong>生成与采样</strong>——25 行自回归循环：裁剪→前向→温度→top-k→softmax→multinomial；为什么没有 KV cache（教学优先）</li>
<li><strong>命令行与调试</strong>——CPU 玩具 3 分钟 &#x2F; 单卡字符级 &#x2F; 8×A100 复现 GPT-2 四天 &#x2F; gpt2-xl 微调；bench.py 压测与 profiler；GPT-2 权重加载的 Conv1D 转置细节</li>
</ol>
<h2 id="行号是脚本读出来的，不是手抄的"><a href="#行号是脚本读出来的，不是手抄的" class="headerlink" title="行号是脚本读出来的，不是手抄的"></a>行号是脚本读出来的，不是手抄的</h2><p><code>tools/scan.py</code> 用 AST 解析 <code>~/git/nanoGPT</code> 生成 <code>facts.json</code>（GPTConfig 7 字段、42 个 train 全局变量、94 个锚点、5 个类的 <code>__init__</code> 成员表、checkpoint&#x2F;meta 键表、GPT-2 四档规格表、7 个配置文件覆盖项）；<code>tools/build_data.py</code> 装配讲解时经 <code>refs.py</code> 逐条校验——读真实文件确认该行包含预期文本，对不上直接构建失败。每条结论标三种可信度（源码明确&#x2F;注释原话&#x2F;推断），查不到的写「未在源码中确认」（如：仓库无单元测试目录，正确性锚点是 README 参考 loss）。69 条结论级说法在自检清单里可逐条去核。</p>
<h2 id="与已有文章的边界"><a href="#与已有文章的边界" class="headerlink" title="与已有文章的边界"></a>与已有文章的边界</h2><p>本站已有 <a href="/course/llama-cpp/index.html">llama.cpp</a>、<a href="/course/vllm/index.html">vLLM</a>、<a href="/course/sglang/index.html">SGLang</a> 三门推理引擎课——它们讲「怎么把 Transformer 跑得快」（KV cache、连续批处理、量化、PagedAttention）。本课讲「<strong>Transformer 本身是什么</strong>」：被那些引擎优化的模型结构、被 KV cache 缓存的 K&#x2F;V 到底是什么、被量化的权重矩阵长什么样。建议先读本课建立模型心智，再读引擎课看优化——顺序最顺。</p>

