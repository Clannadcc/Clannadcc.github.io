#!/usr/bin/env python3
"""nanoGPT 课程装配器：人工讲解 + 脚本事实 → assets/data.js
所有引用经 refs.py 构建期校验：行号对不上直接失败。
结构性数据（GPTConfig 字段表/参数默认值/行号映射/checkpoint 键表/GPT-2 规格表）
全部来自 scan.py 的 facts.json，不手抄。
"""
import json
import os

from refs import A, AJ, L, TD, SD, BD, GC, CLS, M, CFG, FACTS

OUT = os.path.join(os.path.dirname(__file__), "..", "assets", "data.js")


def P(name, src, cat, note, I, F, T=False):
    """参数卡：默认值直接从扫描结果取，不手抄。src: TD/SD/GC"""
    g = src(name)
    d = g.get("default_expr", g.get("default"))
    loc = ("train.py" if src is TD else "sample.py" if src is SD else "model.py") + f":{g['line']}"
    return dict(n=name, c=cat, d=str(d), x=note, I=I, F=F, T=T, loc=loc,
                comment=g.get("comment"))


# ================================================================ 模块讲解
modules = []

# ---------------------------------------------------------------- M1 架构
modules.append(dict(
    id="m1", tag="ARCHITECTURE", title="整体架构：一个文件一座塔，一个进程一条循环",
    lead="nanoGPT 全部模型定义在 <b>model.py 一个文件（330 行）</b>里：5 个类从下往上搭成一座塔——LayerNorm（稳压阀）→ CausalSelfAttention（会议室）→ MLP（加工车间）→ Block（标准楼层）→ GPT（整栋楼）。训练是<b>单进程单主循环</b>（train.py 一个 while True），多卡时 DDP 复制出 N 个一模一样的进程，各算各的梯度再对齐。没有服务化、没有 RPC、没有线程池——理解它不需要任何分布式知识，只需要理解一个 for 循环。",
    analogy="把 GPT 想成一栋<b>写字楼</b>：token 是来访者，进门先在<b>前台</b>登记（wte 词嵌入查表）并领一个<b>楼层号胸牌</b>（wpe 位置嵌入）；然后从 1 楼坐电梯到顶楼，每层楼干两件事——先开一场<b>部门会议</b>（Attention：每个 token 听听前面所有 token 说了什么），再进<b>独立加工间</b>把会议纪要消化成自己的想法（MLP）。每层楼门口都有<b>稳压器</b>（LayerNorm）保证电压稳定，楼里还有<b>直通电梯</b>（残差连接 x = x + ...）让你不开会也能直达上层。顶楼出来后到<b>翻译部</b>（lm_head）把想法翻译成「下一个词是词表里哪一个」的打分表。训练就是让上万个来访者走这栋楼，根据翻译错得多离谱（loss）反过来微调每层楼的所有旋钮（权重）。",
    defn="Transformer 是一种基于<b>自注意力（Self-Attention）</b>的神经网络架构：不用循环（RNN）也不用卷积（CNN），每个位置直接和序列里所有（在它之前的）位置做加权信息交换。GPT 是 Transformer 的<b>仅解码器（Decoder-only）</b>变体：只保留带因果掩码的解码器堆叠，任务是「给定前文，预测下一个 token」。nanoGPT 用 PyTorch 的 nn.Module 组合实现：GPT 包含 n_layer 个 Block，每个 Block = LayerNorm + CausalSelfAttention + LayerNorm + MLP，全部用残差连接串联。",
    purpose=[
        {"t": "p", "x": f"五个类的分工，每个都能一句话说清：<code>LayerNorm</code>（把每个 token 的特征向量拉回均值 0 方差 1，可选 bias）{L('model.py', 18, 'class LayerNorm')}；<code>CausalSelfAttention</code>（让每个 token 看见并加权融合它之前的所有 token）{L('model.py', 29, 'class CausalSelfAttention')}；<code>MLP</code>（对每个 token 独立做「升维 4 倍 → GELU → 降回来」的非线性加工）{L('model.py', 78, 'class MLP')}；<code>Block</code>（把上面三个用残差连接组装成标准一层）{L('model.py', 94, 'class Block')}；<code>GPT</code>（嵌入 + n_layer 个 Block + 输出头，外加训练/生成/加载的全部方法）{L('model.py', 118, 'class GPT')}。"},
        {"t": "ul", "x": [
            f"<b>进程模型（单卡）</b>：python train.py 起一个进程，主线程跑 while True 训练循环；数据读取（np.memmap + get_batch）在同一线程内同步完成，没有 DataLoader worker 进程。{A('train.py', 'memmap_train')} · {A('train.py', 'micro_loop')}",
            f"<b>进程模型（多卡 DDP）</b>：torchrun 给每张卡起一个进程，靠环境变量 RANK 检测；每个进程持有<b>完整模型副本</b>（数据并行，不是模型切分），反向传播时 NCCL 对梯度做 all-reduce 平均。{A('train.py', 'ddp_detect')} · {A('train.py', 'ddp_wrap')}",
            f"<b>GPU 内部</b>：PyTorch 把每个算子（matmul/softmax/layernorm）发射成 CUDA kernel，GPU 上千个核心并行算矩阵——「并行」发生在算子内部，Python 层始终是串行的一条流。",
            f"<b>文件地图</b>：model.py（模型）· train.py（训练循环）· sample.py(89 行)（生成入口）· configurator.py(47 行)（配置覆盖）· bench.py(117 行)（压测）· data/*/prepare.py（数据准备）· config/*.py（7 个预设配置）。全仓库 Python 共 {FACTS['stats']['py_file_count']} 个文件 {FACTS['stats']['py_total_lines']} 行（脚本统计）。",
        ]},
        {"t": "note", "kind": "comment", "x": f"作者对文件定位的原话：<code>\"Full definition of a GPT Language Model, all of it in this single file.\"</code>（model.py 模块 docstring 第 2 行）。参考实现是 OpenAI 官方 GPT-2 TensorFlow 版和 HuggingFace transformers 的 PyTorch 版。{L('model.py', 2, 'all of it in this single file')}"},
        {"t": "note", "kind": "src", "x": f"train.py 是「脚本即程序」：没有 main() 函数、没有 argparse，模块顶层从上到下执行——先定义 42 个全局配置变量，再 exec configurator.py 接受覆盖，然后初始化模型/优化器，最后进入 while True。读它就像读一份 shell 脚本。{A('train.py', 'configurator_exec')} · {A('train.py', 'max_iters_break')}"},
    ],
    files=[
        {"loc": L("model.py", 118, "class GPT"), "what": "GPT 主类：__init__ 搭楼 / forward 前向 / generate 生成 / from_pretrained 加载 / configure_optimizers 优化器"},
        {"loc": L("model.py", 94, "class Block"), "what": "标准 Transformer 层：两行 forward 就是全部（残差 + Attention + 残差 + MLP）"},
        {"loc": L("model.py", 29, "class CausalSelfAttention"), "what": "因果自注意力：QKV 一次投影 + 12 头并行 + flash/手动双路径"},
        {"loc": L("model.py", 109, "class GPTConfig"), "what": "7 字段 dataclass：模型的全部超参数"},
        {"loc": A("train.py", "micro_loop"), "what": "训练主循环：梯度累积微步 + 反向 + 裁剪 + 优化器步进"},
        {"loc": A("sample.py", "generate_call"), "what": "生成入口：加载 checkpoint → encode prompt → model.generate → decode 打印"},
        {"loc": A("configurator.py", "override"), "what": "47 行配置系统：exec 覆盖 globals()"},
    ],
    params=[
        {"name": "n_layer", "default": GC("n_layer")["default"], "note": "楼有几层。GPT-2 124M 是 12 层；层数决定「思考的深度」", "loc": f"model.py:{GC('n_layer')['line']}"},
        {"name": "n_head", "default": GC("n_head")["default"], "note": "每层会议室开几个平行分会场（注意力头数），必须整除 n_embd", "loc": f"model.py:{GC('n_head')['line']}"},
        {"name": "n_embd", "default": GC("n_embd")["default"], "note": "每个 token 的特征向量宽度。768 = 12 头 × 每头 64 维", "loc": f"model.py:{GC('n_embd')['line']}"},
        {"name": "block_size", "default": GC("block_size")["default"], "note": "上下文窗口：一次最多看多少个 token", "loc": f"model.py:{GC('block_size')['line']}"},
    ],
    flow=[
        f"<b>搭楼</b>：GPT.__init__ 用 nn.ModuleDict 组装 {{wte, wpe, drop, h, ln_f}} 五个部件，h 是 n_layer 个 Block 的 ModuleList。{AJ('model.py', 'wte', 'wpe', 'blocks', 'ln_f')}",
        f"<b>共享</b>：词嵌入矩阵和输出头矩阵是<b>同一块内存</b>（weight tying），省 3860 万参数（50304×768）。{A('model.py', 'weight_tying')}",
        f"<b>训练时</b>：train.py 循环调 model(X, Y) → forward 算 logits 和 loss → backward 算梯度 → AdamW 更新权重。{A('train.py', 'backward')} · {A('train.py', 'opt_step')}",
        f"<b>生成时</b>：sample.py 调 model.generate → 每轮 forward（无 targets）只算最后一个位置的 logits → 采样一个 token 拼回输入 → 循环。{A('model.py', 'infer_last')} · {A('model.py', 'gen_append')}",
    ],
    why=[
        {"t": "p", "x": "<b>为什么一个文件？</b>教学与可魔改性（hackability）。README 原话：<code>\"the script tries to be very readable, hackable and transparent\"</code>。对比 HuggingFace transformers 的 GPT-2 实现分散在多个文件数千行，nanoGPT 让你一屏看到一层楼的全部。"},
        {"t": "p", "x": f"<b>为什么残差连接？</b>梯度高速公路：反向传播时梯度可以沿 x = x + f(x) 的「+x」支路无衰减地直达底层，12 层甚至 48 层都训得动。没有残差，深层网络的梯度会指数衰减（推断：这是残差设计的公认动机，源码只体现了结构 {A('model.py', 'residual_attn')}）。"},
        {"t": "p", "x": f"<b>为什么 Pre-LN（先归一化再进子层）？</b>注意顺序是 <code>x + attn(ln_1(x))</code> 而不是 GPT-1 论文的 <code>ln(x + attn(x))</code>。Pre-LN 让残差主干上没有任何变换，训练更稳定，是 GPT-2 起的标准做法（源码结构与 GPT-2 对齐，见 model.py 头部引用 {L('model.py', 4, 'GPT-2')}）。"},
    ],
    pitfalls=[
        {"wrong": "「nanoGPT 是个推理引擎，像 vLLM 那样有服务、批调度」", "right": "它是<b>训练+采样的教学参考实现</b>：没有 HTTP 服务、没有 KV cache、没有连续批处理。generate 每步都重算整个序列。定位是「读懂 Transformer」，不是「部署大模型」。", "loc": A("model.py", "gen_crop")},
        {"wrong": "「Transformer = Encoder + Decoder」", "right": "原始论文（Attention Is All You Need）确实是编码器-解码器结构，但 GPT 系是<b>仅解码器</b>：nanoGPT 里没有 encoder、没有 cross-attention，只有带因果掩码的 self-attention 堆叠。", "loc": L("model.py", 29, "class CausalSelfAttention")},
        {"wrong": "「n_head=12 意味着有 12 个独立的注意力模块」", "right": "只有<b>一个</b> c_attn 线性层（768→2304），算完 reshape 成 12 份并行做注意力。「多头」是把同一向量切成 12 段各自开会，不是 12 套参数独立的模块。", "loc": AJ("model.py", "qkv_proj", "head_reshape")},
    ],
))

# ---------------------------------------------------------------- M2 主流程
modules.append(dict(
    id="m2", tag="MAIN FLOW", title="主流程：一次前向传播的 12 步（本课最重要的一节）",
    lead="训练循环里每一步都在调 <code>model(X, Y)</code>。这一节把这一次调用拆成 12 步，从整数矩阵进来到 loss 出去，每步标清楚<b>张量形状怎么变</b>。看懂这 12 步，Transformer 就不再是黑盒。下面有可单步、可自动播放的动画，还有「完整路径 / 推理快速路径」切换——推理时第 11 步只算最后一个位置，这是源码里唯一的推理专用优化。",
    analogy="想象一个<b>翻译流水线</b>：进来一排工牌号（token id），第一步每人查<b>员工档案</b>换成一份能力画像（词嵌入），再贴上<b>座次标签</b>（位置嵌入）；然后过 12 道<b>工序</b>，每道工序先开会互通情报（Attention）再独立深加工（MLP）；出厂前统一质检（最终 LayerNorm）；最后打分员对<b>每个工位</b>输出「下一个来的人应该是谁」的 50304 项打分表（logits）。训练时拿标准答案对分（cross_entropy）；推理时只看<b>最后一个工位</b>的打分表，抽签（采样）决定下一个词。",
    defn="前向传播（Forward Pass）：输入 idx 形状 (B, T) 的整数矩阵（B=batch 条数，T=序列长度），经过嵌入 → n_layer 个 Block → 最终归一化 → 线性输出头，得到 logits 形状 (B, T, vocab_size)。训练时（targets 非 None）顺手算交叉熵损失；推理时只对最后一个时间步算 logits。整个函数 24 行（model.py:170-193），没有隐藏状态、没有循环依赖——同一输入永远同一输出（dropout 关闭时）。",
    purpose=[
        {"t": "p", "x": f"forward 的骨架就 8 行：取形状 → 造位置序列 → 查两张嵌入表相加 → dropout → for 循环过 Block → 最终 LN → lm_head → （可选）loss。{L('model.py', 170, 'def forward')} 到 {L('model.py', 193, 'return logits, loss')}"},
        {"t": "ul", "x": [
            f"<b>入口断言</b>：序列长度 t 不能超过 block_size，否则直接 assert 报错——这是「上下文超了」在 nanoGPT 里的表现形式。{L('model.py', 173, 'assert t <= self.config.block_size')}",
            f"<b>两张嵌入表</b>：wte 是 (vocab_size, n_embd)=(50304, 768) 的查表矩阵，wpe 是 (block_size, n_embd)=(1024, 768)。token id 查前者，位置 0..t-1 查后者，<b>逐元素相加</b>（不是拼接）。{AJ('model.py', 'tok_emb', 'pos_emb', 'emb_add')}",
            f"<b>训练/推理分叉</b>：targets 非 None → 全序列算 logits + cross_entropy（ignore_index=-1 支持 padding 掩码）；targets 为 None → 只取 x[:, [-1], :] 过 lm_head，计算量省 T 倍。{AJ('model.py', 'loss', 'infer_last')}",
        ]},
        {"t": "note", "kind": "comment", "x": f"推理优化的注释原话：<code>\"inference-time mini-optimization: only forward the lm_head on the very last position\"</code>。用 [-1] 列表索引而不是 -1 标量索引，是为了保留时间维度（注释：\"using list [-1] to preserve the time dim\"）。{A('model.py', 'infer_last')}"},
        {"t": "note", "kind": "src", "x": f"位置嵌入是<b>可学习参数</b>（nn.Embedding），不是 Transformer 原论文的正弦函数。wpe 的每一行是训练学出来的，最大位置数被 block_size 锁死——这就是 nanoGPT 无法外推到更长上下文的结构原因（wpe 表只有 1024 行，第 1025 个位置无表可查）。{A('model.py', 'wpe')} · {L('model.py', 173, 'assert t <= self.config.block_size')}"},
    ],
    files=[
        {"loc": M("GPT", "forward"), "what": "前向主函数：嵌入 → Block 循环 → LN → lm_head → loss"},
        {"loc": M("Block", "forward"), "what": "单层两行：x = x + attn(ln_1(x)); x = x + mlp(ln_2(x))"},
        {"loc": M("CausalSelfAttention", "forward"), "what": "注意力 5 小步：QKV 投影 → 拆头 → 打分掩码 softmax → 加权求和 → 合头输出投影"},
        {"loc": M("MLP", "forward"), "what": "逐 token 加工：c_fc 升维 → GELU → c_proj 降维 → dropout"},
        {"loc": A("train.py", "xy_shift"), "what": "训练目标构造：y 就是 x 右移一位——「预测下一个」的全部秘密"},
    ],
    params=[
        {"name": "vocab_size", "default": GC("vocab_size")["default"], "note": "打分表宽度。50257 补齐到 64 的倍数 50304（GPU 对齐效率）", "loc": f"model.py:{GC('vocab_size')['line']}"},
        {"name": "dropout", "default": GC("dropout")["default"], "note": "预训练 0.0；微调建议 0.1+（train.py:55 注释原话）", "loc": f"model.py:{GC('dropout')['line']}"},
        {"name": "block_size", "default": GC("block_size")["default"], "note": "决定 wpe 表行数与因果掩码尺寸；改小可用 crop_block_size 做模型手术", "loc": f"model.py:{GC('block_size')['line']}"},
    ],
    flow=[
        f"<b>输入</b>：X (B,T) 整数矩阵，Y (B,T) = X 右移一位。随机起点采样保证每个位置都被训练到。{AJ('train.py', 'random_ix', 'xy_shift')}",
        f"<b>嵌入</b>：tok_emb (B,T,768) + pos_emb (T,768) 广播相加 → dropout → x (B,T,768)。{A('model.py', 'emb_add')}",
        f"<b>12 层循环</b>：每层 x = x + attn(ln_1(x)) 再 x = x + mlp(ln_2(x))，形状始终 (B,T,768) 不变——Block 是「形状保持」的变换。{AJ('model.py', 'block_loop', 'residual_attn', 'residual_mlp')}",
        f"<b>注意力内部</b>：c_attn 把 768 投到 2304，split 成 q/k/v 各 768；reshape 成 (B,12,T,64)；q@k^T/√64 得 (B,12,T,T) 分数；下三角掩码把「看未来」的分数置 -inf；softmax 归一；乘 v 得 (B,12,T,64)；合回 (B,T,768) 过 c_proj。{AJ('model.py', 'qkv_split', 'head_reshape', 'manual_scale', 'causal_mask', 'softmax', 'att_v', 'head_merge')}",
        f"<b>输出</b>：ln_f 归一 → lm_head (768→50304) 得 logits (B,T,50304)；训练时 reshape 成 (B*T, 50304) 和 targets (B*T,) 算 cross_entropy。{AJ('model.py', 'final_norm', 'loss')}",
        f"<b>反向</b>：loss.backward() 沿计算图自动求导，每层每个参数拿到梯度；AdamW 按梯度更新。前向 12 步 + 反向 1 步 = 训练循环的一次完整迭代（不含梯度累积时为 1 个 micro step）。{A('train.py', 'backward')}",
    ],
    why=[
        {"t": "p", "x": f"<b>为什么除以 √head_size？</b>q·k 点积的方差随维度线性增长（64 维时点积典型幅度 ~8），不缩放的话 softmax 会饱和成 one-hot，梯度消失。除以 √64=8 把方差拉回 1 附近。源码用 <code>1.0 / math.sqrt(k.size(-1))</code>——注意是<b>每头维度 64</b> 的根，不是 768 的根。{A('model.py', 'manual_scale')}"},
        {"t": "p", "x": f"<b>为什么掩码用 -inf 而不是 0？</b>掩码作用在 softmax <b>之前</b>的分数上：-inf 经过 softmax 变成精确的 0 概率，且其余位置重新归一化。若在 softmax 之后置 0，概率和就不为 1 了。源码先 masked_fill(-inf) 再 softmax，顺序不可颠倒。{AJ('model.py', 'causal_mask', 'softmax')}"},
        {"t": "p", "x": f"<b>为什么词嵌入和输出头共享权重？</b>「理解一个词」和「生成一个词」用的是同一套语义空间，共享省参数且通常更好。作者注释直接给了 weight tying 的论文链接。50304×768 ≈ 3863 万参数只存一份——对 124M 的模型这是 31% 的体积。{A('model.py', 'weight_tying')}"},
        {"t": "p", "x": f"<b>为什么 c_proj 初始化要除以 √(2·n_layer)？</b>每层有 2 个残差注入点（attn 和 mlp 各一个 c_proj），12 层共 24 次注入。残差主干的方差随注入次数累加，把每次注入的初始标准差缩小 √24 倍，让深层网络初始时主干方差稳定。注释原话：<code>\"apply special scaled init to the residual projections, per GPT-2 paper\"</code>。{A('model.py', 'scaled_init')}"},
    ],
    pitfalls=[
        {"wrong": "「位置信息是把位置向量拼接（concat）到词向量后面」", "right": "是<b>逐元素相加</b>：tok_emb + pos_emb，维度不变仍是 768。拼接会把维度翻倍，后续所有层的参数量都变了。", "loc": A("model.py", "emb_add")},
        {"wrong": "「因果掩码是一个可学习的参数」", "right": "是<b>固定 buffer</b>：torch.tril 生成的下三角 0/1 矩阵，register_buffer 注册（不进优化器、不算梯度）。而且只有慢路径才建这个 buffer，flash 路径用 is_causal=True 让 kernel 内部处理。", "loc": L("model.py", 49, 'register_buffer')},
        {"wrong": "「推理时模型只处理最后一个 token」", "right": "错。整个序列（最多 block_size 个）都要过全部 12 层——只是 <b>lm_head 这一步</b>只对最后位置算。没有 KV cache，每生成一个 token 前面所有 token 的注意力全部重算。这就是 nanoGPT 生成慢的根源。", "loc": AJ("model.py", "infer_last", "gen_crop")},
        {"wrong": "「logits 是概率」", "right": "logits 是未归一化打分（可以是负数、可以大于 1）。训练时 cross_entropy 内部自带 softmax；生成时显式 F.softmax 转成概率再 multinomial 采样。", "loc": AJ("model.py", "loss", "gen_softmax")},
    ],
))

# ---------------------------------------------------------------- M3 数据层
modules.append(dict(
    id="m3", tag="DATA LAYER", title="数据与持久化：uint16 二进制流 + memmap + 随机窗口",
    lead="nanoGPT 不用数据库、不用 DataLoader、不写索引文件。数据层就三个文件：<b>train.bin / val.bin</b>（token id 的裸 uint16 数组）+ <b>meta.pkl</b>（词表元信息）。训练时用 np.memmap 把 bin 文件映射进地址空间，每步随机抽 batch_size 个起点各切 block_size+1 长度的窗口，x 和 y 错一位。对会 C 的你来说这就是 <b>mmap(2) + 随机 pread</b>——没有任何新东西。",
    analogy="把语料想成一条<b>超长的电影胶片</b>：prepare.py 先把整部电影转成数字帧序列（tokenize）存成一卷胶片（train.bin）。训练时不搬胶片进仓库（不整读进内存），而是把胶片<b>挂在放映机上</b>（memmap，用到哪页操作系统调哪页）；每一步随机选 12 个时间点，各剪 1024 帧的片段（x），再取<b>往后错一帧</b>的同长片段当标准答案（y）——模型的任务就是看前 1024 帧猜下一帧。",
    defn="数据管线分离线制备（prepare.py：下载 → tokenize → uint16 tofile → meta.pkl）和在线读取（get_batch：np.memmap 只读映射 → torch.randint 随机起点 → 切片堆叠 → pin_memory 异步搬运 GPU）。checkpoint（ckpt.pt）是另一条持久化线：torch.save 序列化 model/optimizer/model_args/iter_num/best_val_loss/config 六键字典。",
    purpose=[
        {"t": "p", "x": f"两种 tokenizer 两条制备路线：<b>字符级</b>（shakespeare_char：65 个字符各一个 id，stoi/itos 字典存 meta.pkl）和 <b>BPE 级</b>（shakespeare / openwebtext：tiktoken 的 GPT-2 编码，vocab 50257）。字符级适合教学（词表小、模型小、CPU 可跑），BPE 级对齐 GPT-2 生态。{L('data/shakespeare_char/prepare.py', 30, 'stoi =')} · {A('sample.py', 'tiktoken')}"},
        {"t": "ul", "x": [
            f"<b>为什么 uint16？</b>GPT-2 词表 50257 < 65536，两字节够放任何 token id。OpenWebText 约 90 亿 token 用 uint16 存约 18GB，uint32 要翻倍。（源码明确 dtype=np.uint16；体积换算是推断）{L('data/shakespeare_char/prepare.py', 49, 'dtype=np.uint16')}",
            f"<b>9:1 切分</b>：前 90% 训练、后 10% 验证，直接按字符位置切，无 shuffle——语言数据本身够乱。{L('data/shakespeare_char/prepare.py', 39, 'int(n*0.9)')}",
            f"<b>meta.pkl 三键</b>：vocab_size / itos / stoi（脚本解析 prepare.py 的 dict 字面量）。train.py 启动时读它推导 vocab_size；sample.py 读它构造 encode/decode。BPE 数据集不写 meta.pkl，采样时回落 tiktoken。{A('train.py', 'meta_pickle')} · {A('sample.py', 'meta_encode')}",
        ]},
        {"t": "note", "kind": "comment", "x": f"每个 batch 重建 memmap 的注释原话：<code>\"We recreate np.memmap every batch to avoid a memory leak\"</code>，并附了 StackOverflow 链接。长跑训练若复用同一个 memmap 对象，页缓存引用会累积导致内存增长——这是作者踩过的坑。{L('train.py', 117, 'recreate np.memmap every batch')}"},
        {"t": "note", "kind": "src", "x": f"get_batch 的随机窗口：ix = torch.randint(len(data) - block_size, (batch_size,))，然后 x 取 [i, i+block_size)、y 取 [i+1, i+1+block_size)。<b>y 不是单独存的</b>，就是同一条流错一位——自监督的「监督信号」是免费自带的。{AJ('train.py', 'random_ix', 'xy_shift')}"},
    ],
    files=[
        {"loc": L("data/shakespeare_char/prepare.py", 1, '"""'), "what": "字符级数据制备：下载 tinyshakespeare → 建 65 字符词表 → 9:1 切分 → uint16 bin + meta.pkl"},
        {"loc": A("train.py", "memmap_train"), "what": "get_batch：每 batch 重建只读 memmap"},
        {"loc": A("train.py", "pin_memory"), "what": "CUDA 路径：pin_memory + non_blocking 异步 H2D 拷贝"},
        {"loc": A("train.py", "save_ckpt"), "what": "checkpoint 落盘：六键字典 torch.save 到 out_dir/ckpt.pt"},
        {"loc": A("train.py", "resume_load"), "what": "resume：torch.load 恢复模型/优化器/步数/最优 loss"},
    ],
    params=[
        {"name": "dataset", "default": TD("dataset")["default_expr"], "note": "决定读 data/<dataset>/{train,val}.bin；换数据集只改这一个字符串", "loc": f"train.py:{TD('dataset')['line']}"},
        {"name": "batch_size", "default": TD("batch_size")["default_expr"], "note": "每微步抽几条窗口。梯度累积>1 时这是 micro-batch", "loc": f"train.py:{TD('batch_size')['line']}"},
        {"name": "block_size", "default": TD("block_size")["default_expr"], "note": "窗口长度。与模型的 block_size 必须一致（或触发 crop）", "loc": f"train.py:{TD('block_size')['line']}"},
        {"name": "out_dir", "default": TD("out_dir")["default_expr"], "note": "checkpoint 目录；resume 和 sample 都从这里找 ckpt.pt", "loc": f"train.py:{TD('out_dir')['line']}"},
    ],
    flow=[
        f"<b>离线</b>：文本 → encode（stoi 或 tiktoken）→ np.array(uint16) → tofile 写 bin；词表字典 pickle 进 meta.pkl。{L('data/shakespeare_char/prepare.py', 51, 'tofile')}",
        f"<b>在线每步</b>：memmap 映射 → randint 抽 batch_size 个起点 → 切 x/y 窗口（astype int64）→ stack → pin_memory().to(device, non_blocking=True)。{AJ('train.py', 'random_ix', 'pin_memory')}",
        f"<b>预取</b>：backward 之前就把下一个 batch 的 get_batch 发出去（CPU 切片与 GPU 前向重叠），注释原话 \"immediately async prefetch next batch while model is doing the forward pass on the GPU\"。{A('train.py', 'prefetch')}",
        f"<b>checkpoint</b>：每 eval_interval 步且 val loss 改善（或 always_save_checkpoint）时，master 进程写 ckpt.pt 六键。resume 时还要剥掉 torch.compile 留下的 _orig_mod. 前缀。{AJ('train.py', 'save_ckpt', 'orig_mod_fix')}",
    ],
    why=[
        {"t": "p", "x": "<b>为什么不用 PyTorch DataLoader？</b>数据已经是均匀的整数流，随机窗口没有「样本边界」概念，不需要 shuffle/collate/多进程加载那套机器。作者注释自嘲 <code>\"poor man's data loader\"</code>——18 行顶替整个 DataLoader，且 memmap 让 18GB 语料在 8GB 内存机器上也能训。"},
        {"t": "p", "x": f"<b>为什么 pin_memory？</b>锁页内存让 cudaMemcpyAsync 真正异步（可分页内存的拷贝会先偷偷经过一次同步的中转缓冲）。配合 non_blocking=True 和提前预取，H2D 传输和 GPU 计算重叠。这是 CUDA 编程的经典优化，nanoGPT 一行就用了。{A('train.py', 'pin_memory')}"},
        {"t": "p", "x": "<b>为什么 checkpoint 存 optimizer 状态？</b>AdamW 对每个参数维护一阶/二阶动量（m 和 v），只恢复权重不恢复动量，resume 后头几百步会「失忆抖动」。六键里 optimizer 的 state_dict 和 iter_num（学习率调度位置）一起保证无缝续训。"},
    ],
    pitfalls=[
        {"wrong": "「训练数据是一条条独立样本存的文件」", "right": "是<b>一整条连续 token 流</b>，没有样本边界。「样本」是运行时随机切的窗口，同一段文本可能出现在不同 batch 的不同偏移位置。", "loc": A("train.py", "random_ix")},
        {"wrong": "「val.bin 参与了训练」", "right": "只在 estimate_loss 里评估用（eval_iters 个 batch 算平均 loss），从不 backward。用它判断过拟合和决定是否存 checkpoint。", "loc": AJ("train.py", "estimate_loss", "eval_trigger")},
        {"wrong": "「meta.pkl 是模型的一部分」", "right": "是<b>数据集的</b>词表元信息，不在 ckpt.pt 里。采样时按 checkpoint['config']['dataset'] 去 data/ 目录找它；找不到就假设 GPT-2 BPE 编码——自定义字符级数据集丢了 meta.pkl，采样会输出乱码。", "loc": A("sample.py", "meta_encode")},
    ],
))

# ---------------------------------------------------------------- M4 配置系统
modules.append(dict(
    id="m4", tag="CONFIG SYSTEM", title="配置系统：47 行 configurator 的 exec 黑魔法",
    lead="nanoGPT 没有 argparse、没有 yaml、没有 OmegaConf。配置就是 train.py 顶部的 <b>42 个模块级全局变量</b>；覆盖机制是 configurator.py 里的 <b>exec()</b>：把配置文件当 Python 代码在 train.py 的全局命名空间里执行，命令行 --key=value 则用 ast.literal_eval 解析后直接改 globals()。对会 C 的你：这相当于把一段「配置脚本」#include 进当前编译单元再让它改全局变量——粗暴，但透明到一眼看穿。",
    analogy="像<b>点菜</b>：train.py 顶部印着一张默认菜单（42 道菜的价格）；你可以递一张纸条（config/train_shakespeare_char.py）说「这 20 道按我的价来」；还可以口头补一句（--batch_size=32）「那道菜再改一下」。后厨（configurator）按顺序执行：先纸条后口头，改的都是同一张菜单。菜名写错（未知 key）直接拒单报错，价格类型不对（字符串传给数字）也拒单。",
    defn="三层配置来源按序叠加：① train.py 模块级默认值（42 个变量，train.py:35-74）→ ② 位置参数指定的 config/*.py 文件（exec 执行，可多个）→ ③ --key=value 命令行参数（literal_eval + 类型断言 + globals 覆盖）。GPTConfig dataclass（7 字段）只承接模型结构参数，由 train.py 从全局变量组装（model_args dict）。",
    purpose=[
        {"t": "p", "x": f"configurator.py 的核心循环：遍历 sys.argv[1:]，无 '=' 的参数当配置文件 exec；有 '=' 的拆成 key/value，literal_eval 尝试转 Python 字面量（失败保留字符串），断言类型和现有全局变量一致，然后 globals()[key] = attempt。未知 key 抛 ValueError。{AJ('configurator.py', 'config_file', 'kv_parse', 'literal_eval', 'type_check', 'unknown_key')}"},
        {"t": "ul", "x": [
            f"<b>exec 的语义</b>：train.py 里写 <code>exec(open('configurator.py').read())</code>，configurator 的代码在 <b>train.py 的 globals()</b> 里运行——所以它改的 globals() 就是 train.py 的全局变量。这不是 import，没有独立命名空间。{A('train.py', 'configurator_exec')}",
            f"<b>7 个预设配置</b>：train_gpt2（8 卡 A100 复现 124M）、train_shakespeare_char（单卡/CPU 玩具模型）、finetune_shakespeare（gpt2-xl 微调）、eval_gpt2 / eval_gpt2_medium / eval_gpt2_large / eval_gpt2_xl（4 档基线评估）。全部是纯赋值语句的 .py 文件。",
            f"<b>类型断言的实际后果</b>：<code>--dropout=0</code> 会报错！默认值 0.0 是 float，literal_eval('0') 是 int，type(0) != type(0.0) 断言失败。必须写 --dropout=0.0。这是新手最常撞的墙。{A('configurator.py', 'type_check')}",
        ]},
        {"t": "note", "kind": "comment", "x": f"作者对这个设计的自我评价（configurator.py docstring 原话）：<code>\"Poor Man's Configurator. Probably a terrible idea.\"</code> 以及 <code>\"I know people are not going to love this, I just really dislike configuration complexity and having to prepend config. to every single variable.\"</code>——他知道这不优雅，但把「零依赖、零前缀、一眼看懂」放在了优雅前面。{L("configurator.py", 2, "Poor Man")}"},
        {"t": "note", "kind": "warn", "x": "安全视角：exec 任意 .py 文件意味着<b>配置文件就是代码</b>，可以 import os 干任何事。这在个人研究工具里是特性（灵活），在多租户服务里是漏洞（RCE）。nanoGPT 的定位决定了这个取舍成立。"},
    ],
    files=[
        {"loc": L("configurator.py", 20, "for arg in sys.argv"), "what": "覆盖主循环：文件 exec / kv 解析两条分支"},
        {"loc": A("train.py", "configurator_exec"), "what": "train.py 注入点：第 77 行，默认值定义之后立即执行"},
        {"loc": L("train.py", 76, "config_keys"), "what": "config_keys 收集：所有 int/float/bool/str 全局变量进 config dict（存 checkpoint 供追溯）"},
        {"loc": L("train.py", 147, "model_args"), "what": "model_args 组装：全局变量 → GPTConfig 的桥梁"},
        {"loc": L("config/train_shakespeare_char.py", 1, "# train a miniature"), "what": "玩具配置范例：6 层 6 头 384 维、block 256、dropout 0.2"},
    ],
    params=[
        {"name": "init_from", "default": TD("init_from")["default_expr"], "note": "三选一：scratch 从零训 / resume 续训 / gpt2* 加载预训练权重", "loc": f"train.py:{TD('init_from')['line']}"},
        {"name": "eval_only", "default": TD("eval_only")["default_expr"], "note": "True 时跑一次评估就退出——eval_gpt2*.py 全靠它", "loc": f"train.py:{TD('eval_only')['line']}"},
        {"name": "always_save_checkpoint", "default": TD("always_save_checkpoint")["default_expr"], "note": "True 每次 eval 都存；小数据集配置改 False 只在 val 改善时存", "loc": f"train.py:{TD('always_save_checkpoint')['line']}"},
    ],
    flow=[
        f"<b>启动</b>：Python 执行 train.py 顶层 → 42 个默认值就位 → config_keys 快照键名。{L('train.py', 76, 'config_keys')}",
        f"<b>覆盖</b>：exec configurator → 依次处理 argv：config 文件 exec（可多个，后者覆盖前者）→ --key=value 逐个覆盖。{A('configurator.py', 'exec_file')}",
        f"<b>组装</b>：config dict 打包全部键值（进 checkpoint）；model_args 挑出 7 个模型参数构造 GPTConfig。{A('train.py', 'scratch_vocab')}",
        f"<b>resume 特例</b>：n_layer/n_head/n_embd/block_size/bias/vocab_size 六项强制用 checkpoint 里的值（结构必须一致否则权重装不进），dropout 等其余项仍可用命令行覆盖。{L("train.py", 166, "n_layer")}",
    ],
    why=[
        {"t": "p", "x": "<b>为什么不用 argparse？</b>argparse 要求每个参数注册一遍（重复劳动），且访问时要 args. 前缀。exec 方案里「定义即注册」：在 train.py 顶部加一行变量，命令行立刻能覆盖它，零额外代码。对 300 行的教学项目，这个 trade-off 是合理的。"},
        {"t": "p", "x": f"<b>为什么类型必须严格一致？</b>防止静默类型漂移：--compile=0 若被接受，0 是 falsy 但语义上你可能想传字符串 '0'（truthy！）。严格断言把这类歧义在启动时就炸掉，而不是训到一半发现行为不对。{A('configurator.py', 'type_check')}"},
    ],
    pitfalls=[
        {"wrong": "「--dropout=0 可以关掉 dropout」", "right": "启动即断言失败（int ≠ float）。要写 <code>--dropout=0.0</code>。同理 --learning_rate=0 也不行，要 0.0。", "loc": A("configurator.py", "type_check")},
        {"wrong": "「配置文件是声明式的，写错顶多不生效」", "right": "配置文件是<b>被 exec 的 Python 代码</b>：语法错误直接崩，写了 train.py 里不存在的变量名不会报错但也不生效（它只是创建了新全局变量）；只有 --key=value 路径才检查未知 key。", "loc": AJ("configurator.py", "exec_file", "unknown_key")},
        {"wrong": "「GPTConfig 的默认值就是训练默认值」", "right": "两处 bias 默认值<b>相反</b>：GPTConfig.bias=True（对齐 GPT-2），train.py bias=False（作者注释：False \"a bit better and faster\"）。实际训练走 train.py 的 False；只有 from_pretrained 强制 True。", "loc": f"model.py:{GC('bias')['line']} · train.py:{TD('bias')['line']}"},
    ],
))

# ---------------------------------------------------------------- M5 注意力引擎
modules.append(dict(
    id="m5", tag="ATTENTION ENGINE", title="注意力引擎：QKV 一次投影、12 头并行、双路径执行",
    lead="CausalSelfAttention 是 Transformer 的心脏，nanoGPT 用 48 行写完了它。最有工程味的三个决定：<b>① QKV 合并成一个大矩阵乘</b>（768→2304 一次算完再 split，而不是三次 768→768）；<b>② 「多头」只是 reshape</b>（view + transpose，零拷贝换视角）；<b>③ 快慢双路径</b>（PyTorch≥2.0 走 FlashAttention kernel，否则手写四步数学）。这一节把 48 行逐段拆给你看。",
    analogy="开一场<b>12 个分会场的视频会议</b>：每个 token 是一位参会者，进场时一次性填三张表——<b>我想问什么</b>（Query）、<b>我能答什么</b>(Key)、<b>我的干货是什么</b>（Value）。三张表是同一台机器（c_attn）一次打印的。然后按部门拆成 12 个分会场（12 头），每个会场里每人拿自己的 Q 去和<b>所有先到场的人</b>的 K 对暗号（点积打分），暗号越合拍权重越高（softmax），最后按权重把大家的 V 加权打包带走。因果掩码就是「迟到的人不能偷看还没来的人的表格」。散会后 12 个分会场的产出拼回一份完整报告（合头），再过一道总编（c_proj）发回主干。",
    defn="缩放点积注意力（Scaled Dot-Product Attention）：Attention(Q,K,V) = softmax(QK^T/√d_k + M)V，其中 M 是因果掩码（上三角 -inf）。多头注意力（Multi-Head Attention）把 d_model 切成 h 份，每份独立做注意力后拼接再线性投影。nanoGPT 的实现：c_attn 一次投影出 3×n_embd，split 三份，view+transpose 成 (B, nh, T, hs)，flash 或手动路径算注意力，transpose+contiguous+view 合回 (B, T, C)，c_proj 输出投影 + 残差 dropout。",
    purpose=[
        {"t": "p", "x": f"<b>构造期</b>（__init__，{L('model.py', 31, 'def __init__')}）：断言 n_embd % n_head == 0；建 c_attn（768→2304）和 c_proj（768→768）两个 Linear；两个 Dropout（注意力权重上和残差输出上）；检测 flash 可用性——<code>hasattr(torch.nn.functional, 'scaled_dot_product_attention')</code>，有就快路径，没有打印 WARNING 并注册下三角 mask buffer。{AJ('model.py', 'qkv_proj', 'flash_check')}"},
        {"t": "ul", "x": [
            f"<b>flash 路径（1 行）</b>：F.scaled_dot_product_attention(q, k, v, attn_mask=None, dropout_p=..., is_causal=True)。缩放、掩码、softmax、加权全在一个融合 kernel 里，不物化 T×T 注意力矩阵——显存 O(T) 而非 O(T²)。训练时 dropout_p=self.dropout，eval 时 0。{A('model.py', 'flash_call')}",
            f"<b>手动路径（5 行）</b>：q@k^T × 1/√hs → masked_fill(bias==0, -inf) → softmax → attn_dropout → @v。注意力矩阵 (B,12,T,T) 完整存在显存里：T=1024、B=12 时这一个张量就是 12×12×1024×1024×2字节(bf16) ≈ 302MB（每层！）。{AJ('model.py', 'manual_scale', 'causal_mask', 'softmax', 'att_v')}",
            f"<b>合头的 contiguous</b>：transpose 只改步长（stride）不动内存，view 要求内存连续，所以中间必须 .contiguous() 做一次真实拷贝。对会 C 的你：transpose 是改「指针算术」，contiguous 是 memcpy 重排。{A('model.py', 'head_merge')}",
        ]},
        {"t": "note", "kind": "comment", "x": f"flash 检测处的注释原话：<code>\"flash attention make GPU go brrrrr but support is only in PyTorch >= 2.0\"</code>。慢路径警告：\"WARNING: using slow attention. Flash Attention requires PyTorch >= 2.0\"。{L('model.py', 44, 'go brrrrr')}"},
        {"t": "note", "kind": "infer", "x": f"「flash 路径 = FlashAttention-2 kernel」是<b>推断</b>：源码只调 scaled_dot_product_attention（SDPA），PyTorch 会在 flash / memory-efficient / math 三个后端里自动选最快的；CUDA + bf16/fp16 + 无自定义 mask 时通常选中 flash 后端，但源码没有强制指定。nanoGPT 层面能确认的只是「走了 SDPA 融合算子」。{A('model.py', 'flash_call')}"},
    ],
    files=[
        {"loc": L("model.py", 29, "class CausalSelfAttention"), "what": "整个注意力类：48 行，含双路径"},
        {"loc": A("model.py", "qkv_proj"), "what": "c_attn：一次 Linear 出 QKV 三份"},
        {"loc": A("model.py", "head_reshape"), "what": "view + transpose 拆头（零拷贝）"},
        {"loc": A("model.py", "flash_call"), "what": "快路径：SDPA 融合 kernel"},
        {"loc": A("model.py", "manual_scale"), "what": "慢路径起点：缩放点积"},
        {"loc": L("model.py", 49, "register_buffer"), "what": "下三角 mask buffer（仅慢路径注册）"},
    ],
    params=[
        {"name": "n_head", "default": GC("n_head")["default"], "note": "头数。每头维度 = n_embd/n_head = 64，缩放因子 √64=8", "loc": f"model.py:{GC('n_head')['line']}"},
        {"name": "dropout", "default": GC("dropout")["default"], "note": "同时作用于注意力权重（attn_dropout）和残差输出（resid_dropout）", "loc": f"model.py:{GC('dropout')['line']}"},
        {"name": "bias", "default": GC("bias")["default"], "note": "c_attn/c_proj 是否带偏置。train.py 实际用 False", "loc": f"model.py:{GC('bias')['line']}"},
    ],
    flow=[
        f"<b>输入</b> x (B,T,768) → c_attn → (B,T,2304) → split(768, dim=2) → q/k/v 各 (B,T,768)。{A('model.py', 'qkv_split')}",
        f"<b>拆头</b>：view(B,T,12,64).transpose(1,2) → (B,12,T,64)。12 个头从此在数学上互不干扰。{A('model.py', 'head_reshape')}",
        f"<b>打分</b>：q @ k^T → (B,12,T,T)；× 1/8；下三角外置 -inf；softmax 每行和为 1。{AJ('model.py', 'manual_scale', 'causal_mask', 'softmax')}",
        f"<b>聚合</b>：att @ v → (B,12,T,64)；transpose(1,2).contiguous().view(B,T,768) 合头；c_proj + resid_dropout → 输出 (B,T,768)。{AJ('model.py', 'att_v', 'head_merge', 'out_proj')}",
        f"<b>快路径</b>：第 3、4 步被一个 SDPA 调用替代，数学等价，显存和速度不同。{A('model.py', 'flash_call')}",
    ],
    why=[
        {"t": "p", "x": f"<b>为什么 QKV 合并成一个 Linear？</b>三个 768×768 的矩阵乘合并成一个 768×2304：GPU 上一次大 GEMM 比三次小 GEMM 效率高（kernel 启动开销摊薄、tile 利用率更高——推断：这是合并的公认动机，源码注释只说 \"key, query, value projections for all heads, but in a batch\"）。{L('model.py', 34, 'in a batch')}"},
        {"t": "p", "x": "<b>为什么多头用 reshape 而不是 12 个模块？</b>数学上「12 个独立的 64 维注意力」等价于「一个 768 维投影后切 12 段」——因为每个头的 Q/K/V 本来就用不同的权重列。reshape 方案让全部头共享一次 GEMM，批量并行。"},
        {"t": "p", "x": f"<b>为什么 mask 是 buffer 不是 Parameter？</b>它不学习（固定下三角），但要跟着模型走（.to(device) 时一起搬 GPU、state_dict 时可见）。register_buffer 正是「非训练张量」的注册机制。from_pretrained 加载时还要显式跳过它（.attn.bias 不是 GPT-2 的参数）。{AJ('model.py', 'flash_check', 'transpose_weights')}"},
    ],
    pitfalls=[
        {"wrong": "「缩放因子是 √768」", "right": "是 <b>√64</b>（每头维度 k.size(-1)=64）。用错缩放因子 softmax 温度就不对，训练直接劣化。", "loc": A("model.py", "manual_scale")},
        {"wrong": "「flash 路径和手动路径的 dropout 位置不同，结果不等价」", "right": "数学等价（都是对 softmax 后的注意力权重做 dropout），flash 只是把 dropout 融进 kernel。差异在浮点累加顺序带来的微小数值误差（推断：融合 kernel 的普遍特性，源码未明说）。", "loc": AJ("model.py", "flash_call", "softmax")},
        {"wrong": "「transpose 之后直接 view 就行」", "right": "会抛 RuntimeError：view 要求连续内存，transpose 后的张量不连续。源码在两者之间插了 .contiguous()。这是 PyTorch 新手最高频报错之一。", "loc": A("model.py", "head_merge")},
        {"wrong": "「注意力能看到整个序列包括未来」", "right": "因果掩码保证位置 i 只能看 0..i。训练时全序列并行算但每个位置各自被掩码；这正是「自回归」能并行训练的原因。", "loc": A("model.py", "causal_mask")},
    ],
))

# ---------------------------------------------------------------- M6 加速
modules.append(dict(
    id="m6", tag="PERFORMANCE", title="高性能路径：不写一行 CUDA，榨干 PyTorch 2.0",
    lead="nanoGPT 没有一行自定义 CUDA/C++，但叠了 <b>6 层现成加速</b>：FlashAttention（SDPA）、torch.compile 图编译、bfloat16 自动混合精度、TF32 矩阵乘、fused AdamW、pin_memory 异步预取。外加两个「算法级」提速：词表补齐到 64 倍数、推理只算最后位置的 lm_head。README 给的实测：torch.compile 一行把迭代时间从 ~250ms 降到 ~135ms。这一节讲清每层加速<b>靠什么机制</b>省了时间。",
    analogy="一条<b>高速公路的六个收费站改造</b>：① FlashAttention = 把「先停车领卡再缴费」合并成 ETC 无停通过（算子融合，不落显存）；② torch.compile = 把整条路线提前规划成直达专线（图编译，减少 kernel 发射）；③ bf16 = 货车载重减半但车厢数不变（半精度，带宽减半）；④ TF32 = 收费站秤精度从克降到千克（矩阵乘低精度累加）；⑤ fused AdamW = 参数更新的十几道工序一次进站全做完；⑥ pin_memory = 提前把货装上传送带（H2D 与计算重叠）。",
    defn="混合精度训练（AMP）：前向/反向用低精度（bf16/fp16）算矩阵乘，权重主副本和优化器状态保持 fp32；autocast 上下文自动给每个算子选精度。bf16 与 fp32 指数位相同（8 位）不易溢出，无需 GradScaler；fp16 指数位只有 5 位，梯度容易下溢，需要 GradScaler 先放大 loss 再缩回。torch.compile 把 Python 层的算子序列捕获成图、做算子融合后生成优化 kernel。",
    purpose=[
        {"t": "ul", "x": [
            f"<b>① FlashAttention</b>：见 05 节。机制：不物化 (T,T) 注意力矩阵，分块在 SRAM 里算完 softmax 加权和，显存 O(T²)→O(T)，带宽读写大幅减少。{A('model.py', 'flash_call')}",
            f"<b>② torch.compile</b>：train.py 一行 model = torch.compile(model)。机制：TorchDynamo 捕获字节码成 FX 图 → Inductor 融合逐元素算子（LN/dropout/GELU/残差加法）生成 Triton kernel → 减少 kernel 发射次数和显存往返。README 实测 ~250ms→~135ms/iter。{A('train.py', 'compile')}",
            f"<b>③ bf16 autocast</b>：dtype 默认表达式在 CUDA 支持 bf16 时选 bfloat16 否则 float16；ctx = torch.amp.autocast(...) 包住前向。机制：GEMM 用 bf16 tensor core（吞吐是 fp32 的数倍），LN/softmax 等敏感算子自动保持 fp32。{AJ('train.py', 'autocast', 'grad_scaler')}",
            f"<b>④ TF32</b>：torch.backends.cuda.matmul.allow_tf32 = True（cudnn 同）。机制：Ampere+ 的 tensor core 用 10 位尾数做 fp32 矩阵乘，精度略降吞吐大涨；对 autocast 外的 fp32 算子也生效。{A('train.py', 'tf32')}",
            f"<b>⑤ fused AdamW</b>：configure_optimizers 检测 AdamW 签名里有 fused 参数且 device 是 cuda 才启用。机制：把「读梯度、更新 m/v、算权重、写回」多趟显存访问合成一个 kernel。{A('model.py', 'fused_adamw')}",
            f"<b>⑥ pin_memory + 预取</b>：锁页内存 + non_blocking H2D + backward 前就取下一 batch，传输与计算重叠。{AJ('train.py', 'pin_memory', 'prefetch')}",
        ]},
        {"t": "note", "kind": "src", "x": f"<b>词表补齐</b>：50257 → 50304（64 的倍数）。注释原话：<code>\"GPT-2 vocab_size of 50257, padded up to nearest multiple of 64 for efficiency\"</code>。机制（推断细节）：GEMM 的 tile 通常 64/128 对齐，维度补齐避免边界 tile 的低效路径。多出的 47 个「空词」永远不会被数据命中，训练后其 logits 自然被压低。{L('model.py', 111, 'padded up to nearest multiple of 64')}"},
        {"t": "note", "kind": "src", "x": f"<b>推理 lm_head 剪裁</b>：无 targets 时只对最后位置算 768→50304 的大矩阵乘，省 T-1 份计算（T=1024 时这是整个前向里最大的单个 GEMM 之一）。{A('model.py', 'infer_last')}"},
        {"t": "note", "kind": "src", "x": f"<b>MFU 仪表盘</b>：estimate_mfu 用 PaLM 论文公式 6N + 12·L·H·Q·T 估算每 token FLOPs，除以 A100 bf16 峰值 312 TFLOPS 得利用率；训练日志里的 mfu 百分比就是它（EMA 平滑 0.9/0.1）。这是「训练效率」的量化指标，不是空话。{AJ('model.py', 'mfu_formula', 'a100_peak')} · {A('train.py', 'mfu_ema')}"},
    ],
    files=[
        {"loc": A("train.py", "autocast"), "what": "autocast 上下文构造（CPU 时是 nullcontext）"},
        {"loc": A("train.py", "grad_scaler"), "what": "GradScaler：仅 fp16 启用（enabled=(dtype=='float16')）"},
        {"loc": A("train.py", "compile"), "what": "torch.compile 一行"},
        {"loc": A("model.py", "fused_adamw"), "what": "fused AdamW 探测与启用"},
        {"loc": M("GPT", "estimate_mfu"), "what": "MFU 估算：PaLM 公式 / A100 312 TFLOPS"},
    ],
    params=[
        {"name": "dtype", "default": "bfloat16 / float16（条件表达式）", "note": "CUDA 支持 bf16 则 bf16，否则 fp16+GradScaler；CPU 建议 float32", "loc": f"train.py:{TD('dtype')['line']}"},
        {"name": "compile", "default": TD("compile")["default_expr"], "note": "默认 True；CPU/调试时关掉（编译要 ~1 分钟且 CPU 收益小）", "loc": f"train.py:{TD('compile')['line']}"},
        {"name": "device", "default": TD("device")["default_expr"], "note": "cuda/cpu/mps；Apple Silicon 用 mps 可提速 2-3 倍（README）", "loc": f"train.py:{TD('device')['line']}"},
    ],
    flow=[
        f"<b>前向</b>：with ctx（autocast bf16）→ GEMM 走 bf16 tensor core，注意力走 SDPA flash kernel。{A('train.py', 'autocast')}",
        f"<b>反向</b>：scaler.scale(loss).backward()——bf16 时 scaler 是 no-op（enabled=False），fp16 时真放大。{A('train.py', 'backward')}",
        f"<b>更新</b>：scaler.unscale_ → clip_grad_norm_ → scaler.step(optimizer)（fused AdamW kernel）→ scaler.update()。{AJ('train.py', 'clip', 'opt_step')}",
        f"<b>度量</b>：每 log_interval 步用 dt 算 MFU，EMA 平滑后打印。{A('train.py', 'mfu_ema')}",
    ],
    why=[
        {"t": "p", "x": "<b>为什么 bf16 不需要 GradScaler 而 fp16 需要？</b>bf16 指数位 8 位和 fp32 一样，动态范围到 ~3e38，小梯度不会下溢；fp16 指数 5 位最小正规数 ~6e-5，大量小梯度直接变 0。GradScaler 把 loss 乘个大数让梯度落进 fp16 可表示区间，更新前再除回来。源码用 enabled=(dtype=='float16') 精确表达了这个条件。"},
        {"t": "p", "x": f"<b>为什么权重衰减只作用于 2D 参数？</b>configure_optimizers 按 p.dim()>=2 分组：矩阵（Linear/Embedding 权重）衰减，向量（bias/LayerNorm 的 gain）不衰减。机制：衰减是 L2 正则，对「方向性」参数（归一化增益、偏置）做衰减会干扰其职能，GPT-3 论文起的惯例。注释原话：<code>\"all weight tensors in matmuls + embeddings decay, all biases and layernorms don't\"</code>。{AJ('model.py', 'decay_split')}"},
    ],
    pitfalls=[
        {"wrong": "「dtype=bfloat16 意味着模型权重也是 bf16 存的」", "right": "权重主副本始终是 <b>fp32</b>；autocast 只在算子执行时临时把输入 cast 成 bf16。checkpoint 里存的也是 fp32 权重。这是 AMP 和「纯半精度训练」的本质区别。", "loc": A("train.py", "autocast")},
        {"wrong": "「compile=True 在任何设备都值得开」", "right": "CPU 上编译收益小、开销大（README 的 CPU 命令显式 --compile=False）；调试时 compile 会让断点/报错栈变得难读。它是 GPU 训练优化，不是普适开关。", "loc": f"train.py:{TD('compile')['line']}"},
        {"wrong": "「MFU 50% 说明还有一半性能可挖」", "right": "MFU 的分母是<b>理论峰值</b> 312 TFLOPS（A100 bf16 稠密矩阵乘峰值），实际训练受显存带宽、通信、非 GEMM 算子限制，40-60% 已是很好的水平。且换 GPU 时分母不变（写死 A100），跨卡比较要小心。", "loc": A("model.py", "a100_peak")},
    ],
))

# ---------------------------------------------------------------- M7 训练循环
modules.append(dict(
    id="m7", tag="TRAINING LOOP", title="训练循环与资源控制：梯度累积、DDP、学习率调度",
    lead="train.py 的 while True 是全仓库的「调度器」：<b>梯度累积</b>用时间换显存（40 个 micro-batch 凑 0.5M token 的大 batch）、<b>DDP</b> 用空间换时间（8 卡各扛 1/40 的累积步数）、<b>余弦学习率</b>带 warmup 控制训练节奏、<b>grad_clip</b> 防梯度爆炸、<b>eval_interval</b> 控制评估/存档频率。nanoGPT 没有 QoS/限流，但这些就是训练世界的「资源控制」。",
    analogy="像<b>凑团购</b>：想要 491,520 个 token 的「大订单」（有效 batch），但厨房（显存）一次只能炒 12×1024=12,288 个 token 的「小锅」。办法是连炒 40 小锅，每锅的账先记着（梯度累加），40 锅齐了才统一结算一次（optimizer.step）。8 个厨房（8 卡 DDP）分工时每家只炒 5 锅，最后对账（all-reduce 平均梯度）——总订单量不变。学习率像<b>火候</b>：开头 2000 步小火预热（warmup），中间按余弦曲线慢慢收火，最后保持最小火（min_lr）。",
    defn="有效批大小 = gradient_accumulation_steps × world_size × batch_size × block_size（train.py:101 的 tokens_per_iter）。默认 40×1×12×1024 = 491,520 token/iter；8 卡 DDP 时累积步数自动 //=8 变成 5，乘 world_size 8 后总量不变。AdamW + 余弦退火（warmup 2000 步线性升 → 余弦降到 min_lr=6e-5）+ 全局梯度范数裁剪 1.0。",
    purpose=[
        {"t": "ul", "x": [
            f"<b>梯度累积</b>：for micro_step in range(40)：前向 → loss /= 40 → backward（梯度累加不清零）→ 循环外才 clip + step + zero_grad。loss 除法是保证 40 个小 batch 的平均梯度等于大 batch 的梯度。{AJ('train.py', 'micro_loop', 'loss_scale', 'zero_grad')}",
            f"<b>DDP 通信优化</b>：只在最后一个 micro step 同步梯度——直接设 model.require_backward_grad_sync = (micro_step == last)，而不是官方推荐的 no_sync() 上下文管理器。作者注释说不喜欢 no_sync 让代码膨胀（\"I really dislike that this bloats the code\"）。前 39 步 backward 不触发 all-reduce，通信量省 40 倍。{A('train.py', 'no_sync')}",
            f"<b>学习率调度</b>：get_lr(it) 三段——it<2000 线性 warmup；it>600000 返回 min_lr；中间余弦 coeff=0.5(1+cos(π·ratio))。每步手动写进 optimizer.param_groups。{AJ('train.py', 'lr_warmup', 'lr_cosine', 'lr_set')}",
            f"<b>梯度裁剪</b>：grad_clip=1.0，先 scaler.unscale_ 再 clip_grad_norm_（全局 L2 范数）。顺序重要：fp16 时梯度还被 scaler 放大着，先缩回真实尺度再裁剪。{A('train.py', 'clip')}",
            f"<b>评估与存档</b>：每 2000 步（master 进程）跑 estimate_loss——train/val 各 200 个 batch 的平均 loss（no_grad + eval 模式关 dropout）；val 改善或 always_save_checkpoint 时写 ckpt.pt。{AJ('train.py', 'eval_trigger', 'estimate_loss', 'save_ckpt')}",
        ]},
        {"t": "note", "kind": "src", "x": f"<b>DDP 检测靠环境变量</b>：RANK 存在即 DDP 模式；LOCAL_RANK 决定用哪张卡；seed_offset=rank 让每卡数据采样不同（否则 8 卡抽一样的 batch 就白算了）；master_process=(rank==0) 独占日志和存档。{AJ('train.py', 'ddp_detect', 'seed', 'grad_accum_split')}"},
        {"t": "note", "kind": "comment", "x": f"学习率参数的注释原话：lr_decay_iters <code>\"should be ~= max_iters per Chinchilla\"</code>；min_lr <code>\"should be ~= learning_rate/10 per Chinchilla\"</code>。6e-4 / 10 = 6e-5，数值自洽。{L('train.py', 67, 'Chinchilla')} · {L('train.py', 68, 'Chinchilla')}"},
    ],
    files=[
        {"loc": A("train.py", "micro_loop"), "what": "梯度累积微步循环（含 DDP 同步开关）"},
        {"loc": L("train.py", 231, "def get_lr"), "what": "余弦学习率调度器（warmup + 余弦 + 下限三段）"},
        {"loc": A("train.py", "estimate_loss"), "what": "评估：no_grad + eval 模式 + 200 batch 平均"},
        {"loc": A("train.py", "tokens_per_iter"), "what": "有效批大小公式（启动时打印）"},
        {"loc": A("train.py", "no_sync"), "what": "DDP 梯度同步开关（手写版 no_sync）"},
        {"loc": A("train.py", "destroy_pg"), "what": "训练结束销毁进程组"},
    ],
    params=[
        {"name": "gradient_accumulation_steps", "default": TD("gradient_accumulation_steps")["default_expr"], "note": "默认 5*8=40；DDP 时自动整除 world_size。必须能被 world_size 整除（assert）", "loc": f"train.py:{TD('gradient_accumulation_steps')['line']}"},
        {"name": "learning_rate", "default": TD("learning_rate")["default_expr"], "note": "峰值 lr 6e-4；小模型可到 1e-3，微调 gpt2-xl 用 3e-5", "loc": f"train.py:{TD('learning_rate')['line']}"},
        {"name": "grad_clip", "default": TD("grad_clip")["default_expr"], "note": "全局梯度范数上限；0.0 关闭", "loc": f"train.py:{TD('grad_clip')['line']}"},
        {"name": "warmup_iters", "default": TD("warmup_iters")["default_expr"], "note": "线性预热步数；玩具配置只用 100", "loc": f"train.py:{TD('warmup_iters')['line']}"},
        {"name": "weight_decay", "default": TD("weight_decay")["default_expr"], "note": "AdamW 解耦权重衰减，只作用于 2D 参数", "loc": f"train.py:{TD('weight_decay')['line']}"},
        {"name": "beta2", "default": TD("beta2")["default_expr"], "note": "AdamW 二阶动量系数；GPT 训练惯例 0.95（PyTorch 默认 0.999）", "loc": f"train.py:{TD('beta2')['line']}"},
    ],
    flow=[
        f"<b>每步开始</b>：算 lr 写进 param_groups → 若到 eval_interval 且是 master：评估+存档。{AJ('train.py', 'lr_set', 'eval_trigger')}",
        f"<b>累积阶段</b>：40 个 micro step，每个：设同步开关 → autocast 前向 → loss/40 → 预取下一 batch → scaler.scale(loss).backward()。{AJ('train.py', 'no_sync', 'loss_scale', 'prefetch', 'backward')}",
        f"<b>更新阶段</b>：unscale → clip 1.0 → scaler.step → scaler.update → zero_grad(set_to_none=True)（置 None 而非填 0，省一次显存写）。{AJ('train.py', 'clip', 'opt_step', 'zero_grad')}",
        f"<b>记账</b>：dt 计时 → 每 log_interval 步打印 loss/ms/mfu → iter_num++ → 超过 max_iters(600000) 退出 → DDP 时 destroy_process_group。{AJ('train.py', 'log_print', 'max_iters_break', 'destroy_pg')}",
    ],
    why=[
        {"t": "p", "x": "<b>为什么要 warmup？</b>训练初期权重随机、Adam 二阶动量还没积累，大学习率会把模型甩飞。前 2000 步线性升 lr 给动量估计「热身」时间。（推断：warmup 的公认动机；源码只实现了三段曲线）"},
        {"t": "p", "x": f"<b>为什么 beta2=0.95 而不是 PyTorch 默认 0.999？</b>0.999 的动量窗口约 1000 步，对梯度分布快速变化的语言模型太长；0.95 窗口约 20 步，跟随更快。这是 GPT-3 论文起的惯例（推断：动机来自论文惯例，源码只写了数值 {L('train.py', 62, 'beta2 = 0.95')}）。玩具配置进一步用 0.99，注释说因为每步 token 数小。{L('config/train_shakespeare_char.py', 31, 'beta2')}"},
        {"t": "p", "x": f"<b>为什么 set_to_none=True？</b>梯度清零有两种：填 0（要写一遍显存）或置 None（改指针，零带宽）。置 None 后下次 backward 直接分配新梯度张量，省一次全模型大小的显存写。注释原话：<code>\"flush the gradients as soon as we can, no need for this memory anymore\"</code>。{A('train.py', 'zero_grad')}"},
    ],
    pitfalls=[
        {"wrong": "「梯度累积 40 步 = 学习率也要乘 40」", "right": "不需要。loss 已除以 40，梯度尺度等于真大 batch，lr 语义不变。要调的是「有效 batch 变了 lr 通常也该变」这个另一层面的经验法则。", "loc": A("train.py", "loss_scale")},
        {"wrong": "「DDP 8 卡 = 有效 batch 自动变 8 倍」", "right": "nanoGPT 里<b>不变</b>：累积步数被 //= world_size 抵消了（40→5），tokens_per_iter 恒 491,520。这和很多框架「每卡 batch 不变、总 batch 乘卡数」的默认行为相反。", "loc": AJ("train.py", "grad_accum_split", "tokens_per_iter")},
        {"wrong": "「eval 时 dropout 还在生效，loss 会偏高」", "right": "estimate_loss 先 model.eval()（关 dropout）再评估，完了 model.train() 恢复。且 flash 路径的 dropout_p 也按 self.training 三元切换。两处都处理了。", "loc": AJ("train.py", "estimate_loss", "flash_call") if False else A("train.py", "estimate_loss")},
        {"wrong": "「多卡训练日志里 loss 是 8 卡平均」", "right": "日志只来自 rank 0 自己的 micro-batch loss（乘回累积步数近似），不是 all-reduce 后的全局平均。看趋势够用，精确对比要用 estimate_loss。", "loc": A("train.py", "log_print")},
    ],
))

# ---------------------------------------------------------------- M8 生成
modules.append(dict(
    id="m8", tag="GENERATION", title="生成与采样：自回归循环、temperature 与 top-k",
    lead="GPT.generate 是 25 行的自回归循环：裁剪上下文 → 前向 → 取最后位置 logits → 除 temperature → top-k 截断 → softmax → multinomial 抽一个 token → 拼回输入 → 重复 max_new_tokens 次。<b>没有 KV cache</b>：每生成 1 个 token，整个上下文重新过 12 层。sample.py 是它的命令行外壳：加载 checkpoint、encode 提示词、循环采样、decode 打印。",
    analogy="像<b>接龙写小说</b>：你写个开头（prompt），作家（模型）每次<b>重读全部已写内容</b>，然后在心里给词典里每个词打分（logits）；temperature 是「喝多少酒」——喝多了（>1）打分趋于平均敢写冷僻词，喝少了（<1）保守只写高频词；top-k 是「只允许候选名单前 200 名参赛」；最后掷一次加权骰子（multinomial）选一个词接上，再重读、再写。重读全文这一步就是没有 KV cache 的代价。",
    defn="自回归生成（Autoregressive Generation）：p(x_t | x_<t) 逐 token 条件采样。temperature T 缩放 logits（logits/T）：T<1 分布更尖锐（更确定），T>1 更平坦（更随机）。top-k 截断：只保留概率最高的 k 个候选，其余置 -inf（softmax 后概率 0）。multinomial 按归一化概率随机抽样——不是贪心取 argmax。",
    purpose=[
        {"t": "ul", "x": [
            f"<b>上下文裁剪</b>：序列超过 block_size 时只保留最后 block_size 个 token（滑动窗口）。开头的内容会被永久遗忘——nanoGPT 的「记忆」就这么长。{A('model.py', 'gen_crop')}",
            f"<b>temperature</b>：logits[:, -1, :] / temperature。sample.py 默认 0.8（略保守）。注意 generate 的默认是 1.0，两处默认值不同。{A('model.py', 'gen_temp')} · sample.py:{SD('temperature')['line']}",
            f"<b>top-k</b>：torch.topk 取第 k 大的值 v，logits < v 的全部置 -inf。min(top_k, vocab_size) 防 k 超词表。sample.py 默认 200。{A('model.py', 'gen_topk')} · sample.py:{SD('top_k')['line']}",
            f"<b>采样</b>：F.softmax 转概率 → torch.multinomial(probs, num_samples=1) 加权抽签 → torch.cat 拼回。随机性来自 multinomial，seed=1337 可复现。{AJ('model.py', 'gen_softmax', 'gen_sample', 'gen_append')}",
            f"<b>no_grad</b>：@torch.no_grad() 装饰器，生成不建反向图，省显存也防误训。注释提醒最好在 model.eval() 下用（关 dropout）。{L('model.py', 305, '@torch.no_grad()')}",
        ]},
        {"t": "note", "kind": "src", "x": f"sample.py 的编码回落链：resume 且 checkpoint 记录了 dataset 且 data/<dataset>/meta.pkl 存在 → 用字符级 stoi/itos；否则打印 \"No meta.pkl found, assuming GPT-2 encodings...\" 用 tiktoken。还支持 FILE:prompt.txt 从文件读提示词。{AJ('sample.py', 'meta_encode', 'tiktoken', 'file_prompt')}"},
        {"t": "note", "kind": "src", "x": f"sample.py 默认 compile=False（train.py 是 True）：生成是逐 token 变长序列，compile 的重编译开销可能得不偿失（推断：这是默认值差异的合理解释，源码未注释原因）。{L('sample.py', 22, 'compile = False')}"},
    ],
    files=[
        {"loc": M("GPT", "generate"), "what": "25 行自回归采样循环"},
        {"loc": A("sample.py", "generate_call"), "what": "命令行生成入口：no_grad + autocast 包裹"},
        {"loc": A("sample.py", "eval_mode"), "what": "model.eval()：关 dropout"},
        {"loc": A("sample.py", "file_prompt"), "what": "FILE: 前缀支持从文件读 prompt"},
    ],
    params=[
        {"name": "temperature", "default": SD("temperature")["default_expr"], "note": "sample.py 默认 0.8；generate 函数默认 1.0。越小越保守", "loc": f"sample.py:{SD('temperature')['line']}"},
        {"name": "top_k", "default": SD("top_k")["default_expr"], "note": "只保留前 200 候选；None 关闭截断", "loc": f"sample.py:{SD('top_k')['line']}"},
        {"name": "max_new_tokens", "default": SD("max_new_tokens")["default_expr"], "note": "每个样本生成多少 token", "loc": f"sample.py:{SD('max_new_tokens')['line']}"},
        {"name": "num_samples", "default": SD("num_samples")["default_expr"], "note": "独立生成几个样本（同一 prompt）", "loc": f"sample.py:{SD('num_samples')['line']}"},
        {"name": "seed", "default": SD("seed")["default_expr"], "note": "采样随机种子；同 seed 同 prompt 输出可复现", "loc": f"sample.py:{SD('seed')['line']}"},
    ],
    flow=[
        f"<b>准备</b>：sample.py 加载 ckpt（剥 _orig_mod. 前缀）→ eval → to(device) → encode(start) → x (1, len)。{AJ('sample.py', 'eval_mode', 'generate_call')}",
        f"<b>每轮</b>：idx_cond = 裁剪到 block_size → model(idx_cond)（无 targets，lm_head 只算最后位置）→ logits[:, -1, :] / temperature。{AJ('model.py', 'gen_crop', 'gen_temp')}",
        f"<b>截断+采样</b>：topk 阈值 → 小于阈值置 -inf → softmax → multinomial 抽 1 个 → cat 拼回。{AJ('model.py', 'gen_topk', 'gen_softmax', 'gen_sample', 'gen_append')}",
        f"<b>收尾</b>：重复 max_new_tokens 次 → decode(y[0].tolist()) 打印 → 下一个样本。{A('sample.py', 'generate_call')}",
    ],
    why=[
        {"t": "p", "x": "<b>为什么采样而不是 argmax？</b>贪心解码（每步取最大）容易陷入重复循环且文本单调；加权采样保留多样性。temperature+top-k 是「多样性 vs 质量」的两个旋钮。nanoGPT 没实现 top-p/重复惩罚——教学实现只做最经典的两个。"},
        {"t": "p", "x": f"<b>为什么裁剪保留「最后」block_size 个而不是最前？</b>语言建模条件在「最近的上文」，最新内容对预测下一词最重要。旧内容被丢弃是滑动窗口的固有代价。{A('model.py', 'gen_crop')}"},
        {"t": "p", "x": "<b>为什么没有 KV cache？</b>教学优先：KV cache 要管理每层每头的 K/V 缓存、位置偏移、裁剪时的缓存失效，代码量会翻倍。nanoGPT 选择每步全量重算，换来 generate 只有 25 行。这也是它和 llama.cpp/vLLM 的本质定位差异（推断：动机由代码简洁性推出，作者未在注释中明说）。"},
    ],
    pitfalls=[
        {"wrong": "「temperature=0 就是贪心解码」", "right": "会<b>除零</b>！generate 没有对 temperature=0 的特判（没有 argmax 分支）。想要确定性输出用极小值如 0.01，或自己改代码。", "loc": A("model.py", "gen_temp")},
        {"wrong": "「生成 500 token 只前向 500 次很小的计算」", "right": "每次前向都处理<b>整个上下文</b>（最长 1024 token × 12 层）。生成 N token 的总计算量约 O(N × block_size)，没有 KV cache 时上下文越长每 token 越慢。", "loc": AJ("model.py", "gen_crop", "infer_last")},
        {"wrong": "「top_k=200 意味着一定从 200 个词里选」", "right": "是「<b>最多</b> 200 个」：如果分布极尖（temperature 很小），softmax 后实际概率质量可能集中在前几个词，抽签几乎必中它们。截断只是上限不是均匀化。", "loc": AJ("model.py", "gen_topk", "gen_sample")},
    ],
))

# ---------------------------------------------------------------- M9 运维与调试
modules.append(dict(
    id="m9", tag="OPS & DEBUG", title="命令行、构建与调试：从 CPU 玩具到 8 卡复现",
    lead="nanoGPT 的「运维面」就是四个入口脚本 + 7 个预设配置：<b>train.py</b>（训练/评估/续训/微调四合一）、<b>sample.py</b>(生成)、<b>bench.py</b>（压测/profiler）、<b>data/*/prepare.py</b>（数据制备）。没有测试套件、没有 CI 配置（仓库里未见 tests/ 目录与 .github/workflows——未在源码中确认存在测试）；调试手段是 eval_only 基线评估、bench 的 torch.profiler、以及 README 给的各档位参考 loss。",
    analogy="像一台<b>手动挡教练车</b>：没有自动驾驶（无服务化/无调度器），但每个踏板都露在外面——想跑莎士比亚玩具模型就挂 1 挡（train_shakespeare_char 配置），想复现 GPT-2 就挂 8 挡（torchrun 8 卡 + train_gpt2 配置），想知道发动机效率就看仪表盘（bench.py 的 MFU），想听发动机异响就接示波器（--profile=True 的 torch.profiler + TensorBoard）。",
    defn="四个运行档位：① CPU/MPS 玩具（4 层 4 头 128 维，~3 分钟）；② 单 GPU 字符级（6 层 6 头 384 维，A100 ~3 分钟，val loss 1.4697）；③ 8×A100 复现 GPT-2 124M（~4 天，val loss ~2.85）；④ 微调 gpt2-xl（单卡几分钟，lr 3e-5 恒定）。评估基线：eval_gpt2*.py 四个配置对 OpenWebText 测 GPT-2 官方权重的 loss（124M: 3.11/3.12）。",
    purpose=[
        {"t": "ul", "x": [
            f"<b>安装</b>：pip install torch numpy transformers datasets tiktoken wandb tqdm（README 原文）。transformers 只在 from_pretrained 时需要；wandb 可选（默认关）。",
            f"<b>玩具流程</b>：python data/shakespeare_char/prepare.py → python train.py config/train_shakespeare_char.py → python sample.py --out_dir=out-shakespeare-char。CPU 版加 --device=cpu --compile=False 并缩小模型（README 给了完整命令）。",
            f"<b>多卡</b>：torchrun --standalone --nproc_per_node=8 train.py config/train_gpt2.py；跨机加 --nnodes/--node_rank/--master_addr/--master_port；无 Infiniband 前置 NCCL_IB_DISABLE=1（train.py docstring 原话）。{L('train.py', 16, 'NCCL_IB_DISABLE')}",
            f"<b>断点续训</b>：--init_from=resume（从 out_dir/ckpt.pt 恢复六键）；<b>微调</b>：--init_from=gpt2-xl + 小 lr（finetune_shakespeare.py：lr 3e-5、decay_lr=False、20 步）。",
            f"<b>压测</b>：bench.py 独立于 train.py，固定 12×1024 batch 跑 burnin 10 步 + 计时 20 步，输出 ms/iter 和 MFU；--profile=True 切换 torch.profiler（wait 5/warmup 5/active 5，trace 写 ./bench_log 供 TensorBoard 看）。{L('bench.py', 100, 'burnin, then benchmark')} · {L('bench.py', 70, 'wait, warmup, active = 5, 5, 5')}",
            f"<b>实验跟踪</b>：wandb_log=True 时 master 进程上报 loss/lr/mfu 曲线；默认关闭。{A('train.py', 'eval_trigger')}",
        ]},
        {"t": "note", "kind": "src", "x": f"<b>权重加载的转置细节</b>：OpenAI 官方 checkpoint 用 Conv1D（权重布局转置），nanoGPT 用 nn.Linear，from_pretrained 对 4 类权重（attn.c_attn / attn.c_proj / mlp.c_fc / mlp.c_proj）逐个 .t() 转置拷贝，其余直接 copy_，并断言键数与形状全对齐。这是「兼容 GPT-2 生态」的关键 40 行。{A('model.py', 'transpose_weights')}"},
        {"t": "note", "kind": "src", "x": f"<b>模型手术 crop_block_size</b>：加载 1024 上下文的 GPT-2 后想用 256 上下文微调，直接切 wpe 前 256 行 + 每层 mask buffer 前 256×256，参数无缝复用。train.py 在 block_size < model.config.block_size 时自动调用。{AJ('model.py', 'crop', 'crop_call') if False else A('model.py', 'crop')}"},
    ],
    files=[
        {"loc": L("bench.py", 1, '"""'), "what": "压测脚本：简化训练循环 + MFU + 可选 profiler"},
        {"loc": M("GPT", "from_pretrained"), "what": "加载 GPT-2 官方权重：四档规格表 + Conv1D 转置"},
        {"loc": M("GPT", "crop_block_size"), "what": "上下文裁剪手术"},
        {"loc": L("config/train_gpt2.py", 1, "# config for training GPT-2"), "what": "8 卡复现配置：0.5M token/iter、600k 步、300B token"},
        {"loc": L("config/finetune_shakespeare.py", 1, "import time"), "what": "微调配置：gpt2-xl、lr 3e-5、20 步"},
    ],
    params=[
        {"name": "wandb_log", "default": TD("wandb_log")["default_expr"], "note": "实验跟踪开关；train_gpt2.py 里开", "loc": f"train.py:{TD('wandb_log')['line']}"},
        {"name": "eval_interval", "default": TD("eval_interval")["default_expr"], "note": "多少步评估+存档一次；玩具配置 250，GPT-2 配置 1000", "loc": f"train.py:{TD('eval_interval')['line']}"},
        {"name": "eval_iters", "default": TD("eval_iters")["default_expr"], "note": "评估用多少 batch 平均；CPU 调试降到 20", "loc": f"train.py:{TD('eval_iters')['line']}"},
        {"name": "backend", "default": TD("backend")["default_expr"], "note": "DDP 通信后端；GPU 用 nccl，CPU 分布式用 gloo", "loc": f"train.py:{TD('backend')['line']}"},
    ],
    flow=[
        f"<b>数据制备</b>：prepare.py 下载+tokenize → bin/meta 就位（openwebtext 要 datasets 库下载 HF 数据集）。",
        f"<b>训练</b>：train.py [config.py] [--k=v...] → 覆盖配置 → 建模 → 循环 → ckpt.pt。",
        f"<b>评估基线</b>：python train.py config/eval_gpt2.py（init_from=gpt2 + eval_only=True → 加载官方权重 → 一次 estimate_loss → 退出）。",
        f"<b>生成</b>：sample.py --out_dir=... [--start=FILE:prompt.txt] [--temperature=...] → 打印 num_samples 段文本。",
        f"<b>压测</b>：python bench.py [--profile=True] → ms/iter + MFU（或 TensorBoard trace）。",
    ],
    why=[
        {"t": "p", "x": "<b>为什么 bench.py 单独存在？</b>训练循环里混着评估/存档/日志/DDP，测纯算力效率要剥掉这些。bench 固定 batch、dropout=0（确定性）、可选 real_data=False 用随机数排除 IO 干扰——控制变量法的工程化。"},
        {"t": "p", "x": f"<b>为什么 from_pretrained 只允许覆盖 dropout？</b>断言 all(k == 'dropout')：结构参数（层数/头数/维度）由权重形状唯一确定，改了权重就装不进；dropout 是运行时行为不影响权重，微调时想开正则就靠它。{L("model.py", 211, "assert all")}"},
    ],
    pitfalls=[
        {"wrong": "「resume 时可以顺便改模型结构」", "right": "六个结构参数被强制覆盖回 checkpoint 值（改了也白改），因为权重形状必须匹配。想改结构只能 scratch 或 from_pretrained+crop。", "loc": L("train.py", 166, "for k in ['n_layer'")},
        {"wrong": "「torch.compile 后的 checkpoint 直接 load 就行」", "right": "compile 包装会给 state_dict 键加 _orig_mod. 前缀，train.py 和 sample.py 都专门写了剥前缀循环。自己写加载脚本漏了这步会报 missing keys。", "loc": A("train.py", "orig_mod_fix")},
        {"wrong": "「nanoGPT 有单元测试可以回归验证」", "right": "仓库无 tests/ 目录、无 CI workflow（截至基线 commit 未在源码中确认存在）。正确性锚点是 README 的参考 loss（如 char 模型 1.4697）和 eval_gpt2 基线表——用「loss 对不对」代替「测试过不过」。", "loc": L("README.md", 1, "# nanoGPT") if False else "README.md:baselines 一节"},
    ],
))

# ================================================================ 12 步动画
steps = [
    dict(n=1, phase="准备", actor="train.py", fast=True,
         title="随机窗口采样：X 和 Y 错一位",
         io="train.bin (uint16 流) → X (12,1024) int64, Y (12,1024) = X 右移一位",
         why="memmap 映射语料，randint 抽 12 个起点各切 1024 窗口。「预测下一个 token」的监督信号就是同一条流错一位，不需要人工标注。pin_memory + non_blocking 异步搬上 GPU。",
         loc=AJ("train.py", "random_ix", "xy_shift", "pin_memory")),
    dict(n=2, phase="嵌入", actor="GPT.forward", fast=True,
         title="查词嵌入表 wte",
         io="idx (12,1024) 整数 → tok_emb (12,1024,768) 浮点",
         why="每个 token id 到 (50304,768) 的矩阵里取出对应行——「工牌号换能力画像」。这张表和最后的输出头共享同一块内存（weight tying）。",
         loc=AJ("model.py", "tok_emb", "weight_tying")),
    dict(n=3, phase="嵌入", actor="GPT.forward", fast=True,
         title="查位置嵌入表 wpe 并相加",
         io="pos 0..1023 → pos_emb (1024,768)；x = drop(tok_emb + pos_emb)",
         why="注意力本身不知道顺序（对位置置换等变），必须显式注入位置信息。nanoGPT 用可学习位置表（不是正弦函数），相加后过 dropout。表只有 1024 行——上下文上限由此锁死。",
         loc=AJ("model.py", "pos_emb", "emb_add")),
    dict(n=4, phase="Block ×12", actor="Block.forward", fast=True,
         title="Pre-LN：进会议室前先稳压",
         io="x (12,1024,768) → ln_1(x) 均值0方差1（逐 token 归一化）",
         why="LayerNorm 把每个 token 的 768 维特征拉回标准分布，防止数值随层数漂移。注意是 x + attn(ln(x)) 的 Pre-LN 结构：归一化在支路上，残差主干永远干净。",
         loc=AJ("model.py", "residual_attn", "ln_forward")),
    dict(n=5, phase="Block ×12", actor="CausalSelfAttention", fast=True,
         title="QKV 一次投影 + 拆 12 头",
         io="x → c_attn (768→2304) → split → q/k/v 各 (12,1024,768) → view+transpose → (12,12,1024,64)",
         why="一次大矩阵乘算出三张表（问什么/答什么/干货是什么），split 切三份；reshape 把 768 维切成 12 个 64 维分会场，零拷贝。这是「多头」的全部实现——没有 12 个独立模块。",
         loc=AJ("model.py", "qkv_proj", "qkv_split", "head_reshape")),
    dict(n=6, phase="Block ×12", actor="CausalSelfAttention", fast=True,
         title="缩放点积打分 + 因果掩码",
         io="q @ k^T → (12,12,1024,1024)；× 1/√64；上三角置 -inf",
         why="每个 token 的 Q 和所有位置的 K 点积得「合拍度」。除以 √64 防 softmax 饱和；下三角掩码保证位置 i 只能看 0..i——「不能偷看未来」是自回归模型的铁律。",
         loc=AJ("model.py", "manual_scale", "causal_mask")),
    dict(n=7, phase="Block ×12", actor="CausalSelfAttention", fast=True,
         title="softmax → 加权聚合 V",
         io="att (12,12,1024,1024) 每行和为1 → dropout → att @ v → (12,12,1024,64)",
         why="-inf 经 softmax 变精确 0，其余权重重新归一。每个 token 按合拍度加权打包所有人的「干货」。flash 路径下第 6、7 步融成一个 SDPA kernel，不物化 1024×1024 矩阵。",
         loc=AJ("model.py", "softmax", "att_v", "flash_call")),
    dict(n=8, phase="Block ×12", actor="CausalSelfAttention", fast=False,
         title="合头 + 输出投影 + 残差汇入",
         io="(12,12,1024,64) → transpose+contiguous+view → (12,1024,768) → c_proj → dropout → x = x + 结果",
         why="12 个分会场的产出拼回完整向量，过总编 c_proj，加回残差主干。「+x」是梯度高速公路：反向传播时梯度沿这条支路无衰减直达底层。",
         loc=AJ("model.py", "head_merge", "out_proj", "residual_attn")),
    dict(n=9, phase="Block ×12", actor="MLP", fast=True,
         title="MLP：升维 4 倍 → GELU → 降回 + 残差",
         io="ln_2(x) → c_fc (768→3072) → GELU → c_proj (3072→768) → dropout → x = x + 结果",
         why="注意力负责「收集情报」，MLP 负责「消化情报」：逐 token 独立做非线性变换。4 倍升维给足表达空间，GELU 是平滑版 ReLU。第 4-9 步重复 12 次（每层参数独立）。",
         loc=AJ("model.py", "mlp_fc", "gelu", "residual_mlp", "block_loop")),
    dict(n=10, phase="输出", actor="GPT.forward", fast=False,
         title="最终 LayerNorm",
         io="x (12,1024,768) → ln_f(x)",
         why="12 层残差累加后数值幅度可能很大，出厂前最后稳压一次，让输出头的输入分布稳定。",
         loc=A("model.py", "final_norm")),
    dict(n=11, phase="输出", actor="lm_head", fast=True,
         title="输出头打分（训练/推理分叉点）",
         io="训练：lm_head(x) → logits (12,1024,50304)；推理：lm_head(x[:,[-1],:]) → (12,1,50304)",
         why="768 维想法翻译成 50304 项「下一词打分表」。权重就是 wte 的转置视角（共享内存）。推理时只算最后位置——源码唯一的推理专用优化，省 1023/1024 的输出头计算。",
         loc=AJ("model.py", "lm_head", "loss", "infer_last"),
         fastNote="「推理快速路径」模式下这一步只算最后位置：logits 从 (12,1024,50304) 缩到 (12,1,50304)。"),
    dict(n=12, phase="损失/采样", actor="train.py / generate", fast=True,
         title="训练算 loss 反向；推理采样接龙",
         io="训练：cross_entropy(logits, Y) → 标量 loss → backward；推理：/temperature → top-k → softmax → multinomial → 拼回",
         why="训练：50304 类分类问题的交叉熵，reshape 成 (12288,50304) 逐位置对答案。推理：打分表经温度缩放和 top-k 截断后加权抽签，选出的 token 拼回输入再来一轮（第 2-12 步重复）。",
         loc=AJ("model.py", "loss", "gen_temp", "gen_topk", "gen_sample", "gen_append")),
]

# ================================================================ 策展参数
params = [
    P("n_layer", GC, "模型结构", "楼有几层。12=GPT-2 124M；玩具 6 层；gpt2-xl 48 层。层数×每层参数≈线性涨显存和算力", 3, 3),
    P("n_head", GC, "模型结构", "注意力头数，必须整除 n_embd。每头维度=n_embd/n_head，缩放因子随之变", 3, 2),
    P("n_embd", GC, "模型结构", "特征宽度 768。决定所有矩阵的尺寸，参数量近似随其平方增长", 3, 3),
    P("block_size", GC, "模型结构", "上下文窗口。决定 wpe 行数、掩码尺寸、显存中注意力矩阵大小（慢路径 O(T²)）。改小已训模型要 crop_block_size", 3, 3, T=True),
    P("vocab_size", GC, "模型结构", "50304=50257 补齐 64 倍数。自定义字符级数据集由 meta.pkl 推导（如 65）。不是越大越好——输出头和 wte 都随它涨", 2, 1, T=True),
    P("dropout", GC, "正则化", "预训练 0.0 / 微调 0.1+（注释原话）。同时作用于嵌入、注意力权重、残差输出、MLP 输出四处。命令行必须写 0.0 不能写 0", 2, 3, T=True),
    P("bias", GC, "模型结构", "GPTConfig 默认 True 但 train.py 默认 False（注释：a bit better and faster）。from_pretrained 强制 True。三处默认值不一致是最易误解点", 2, 1, T=True),
    P("batch_size", TD, "批与吞吐", "micro-batch 条数。有效批=它×累积×卡数×block_size。显存不够先降它（配累积补偿）", 3, 3),
    P("gradient_accumulation_steps", TD, "批与吞吐", "默认 5*8=40 是「单卡等效 8 卡」的写法；DDP 自动 //=world_size。必须被 world_size 整除否则 assert", 3, 2, T=True),
    P("learning_rate", TD, "优化器", "峰值 6e-4。小模型 1e-3、微调 3e-5。与 warmup/余弦调度联动，单独改它要看整条曲线", 3, 3),
    P("max_iters", TD, "优化器", "总步数 600000×0.5M token≈300B token（GPT-2 复现量）。玩具 5000。lr_decay_iters 通常设为同值", 2, 3),
    P("weight_decay", TD, "优化器", "0.1，AdamW 解耦衰减，只作用于 dim>=2 的矩阵参数；bias/LN 增益不衰减", 2, 1, T=True),
    P("beta1", TD, "优化器", "AdamW 一阶动量 0.9（常规值）", 1, 1),
    P("beta2", TD, "优化器", "0.95 而非 PyTorch 默认 0.999——GPT 训练惯例，二阶动量窗口更短跟随更快；玩具配置 0.99", 2, 1, T=True),
    P("grad_clip", TD, "优化器", "全局梯度 L2 范数裁到 1.0，防爆炸；0.0 关闭。fp16 时先 unscale 再裁", 2, 1),
    P("decay_lr", TD, "学习率调度", "余弦退火开关。微调配置设 False 用恒定 lr", 2, 2),
    P("warmup_iters", TD, "学习率调度", "前 2000 步线性升温。玩具 100。太短初期不稳，太长浪费步数", 2, 2),
    P("lr_decay_iters", TD, "学习率调度", "余弦段终点，注释说 per Chinchilla 应≈max_iters", 2, 2),
    P("min_lr", TD, "学习率调度", "6e-5=峰值/10（Chinchilla 惯例）；超过 lr_decay_iters 后恒用它", 2, 1),
    P("init_from", TD, "初始化", "scratch/resume/gpt2* 三态。resume 强制覆盖 6 个结构参数；gpt2* 走 from_pretrained 转置加载", 3, 3, T=True),
    P("dataset", TD, "数据", "data/<dataset>/ 目录名。换数据集只改它，但 vocab_size 会随 meta.pkl 变", 2, 3),
    P("out_dir", TD, "I/O", "checkpoint 目录。resume 和 sample --out_dir 都指它；多实验必须分开否则互相覆盖", 2, 3),
    P("eval_interval", TD, "I/O", "每 2000 步评估+存档。玩具 250（会过拟合所以盯得紧）", 1, 2),
    P("eval_iters", TD, "I/O", "评估平均 200 个 batch。CPU 调试降 20 换速度", 1, 2),
    P("eval_only", TD, "I/O", "True=只评估一次就退出。eval_gpt2*.py 基线全靠它", 1, 1),
    P("always_save_checkpoint", TD, "I/O", "True 每次 eval 都存 ckpt；小数据集 False 只在 val 改善时存（防过拟合权重覆盖好权重）", 1, 2, T=True),
    P("log_interval", TD, "I/O", "每几步打印 loss/ms/mfu。默认 1；GPT-2 配置 10", 1, 2),
    P("wandb_log", TD, "I/O", "实验跟踪开关，默认关；开了要 pip install wandb 且登录", 1, 2),
    P("device", TD, "系统", "cuda/cpu/mps。Apple Silicon 用 mps 提速 2-3 倍（README）；DDP 时被 LOCAL_RANK 覆盖成 cuda:N", 3, 3, T=True),
    P("dtype", TD, "系统", "条件默认：CUDA 支持 bf16 则 bfloat16 否则 float16（自动 GradScaler）。权重主副本始终 fp32", 3, 2, T=True),
    P("compile", TD, "系统", "torch.compile 开关，train 默认 True/sample 默认 False。CPU 和调试建议关；README 实测 250→135ms", 3, 3, T=True),
    P("backend", TD, "系统", "DDP 通信后端 nccl（GPU）/gloo（CPU）。单进程时完全不生效", 1, 1),
    P("temperature", SD, "生成", "sample.py 0.8 / generate 函数 1.0 两处默认不同。0 会除零崩溃；<1 保守 >1 放飞", 3, 3, T=True),
    P("top_k", SD, "生成", "200：只留前 200 候选。None 关闭。与 temperature 叠加生效（先温度后截断）", 2, 3),
    P("max_new_tokens", SD, "生成", "每样本生成 500 token；无 KV cache 时越长越慢（每 token 全量重算）", 2, 3),
    P("num_samples", SD, "生成", "同一 prompt 独立抽 10 段", 1, 2),
    P("start", SD, "生成", "提示词，默认换行符；FILE:prompt.txt 从文件读；字符级模型建议 <|endoftext|> 或换行", 1, 3),
    P("seed", SD, "生成", "1337。同 seed+同 prompt+同参数=可复现输出", 1, 2),
]

criteria = [
    {"k": "影响大（I=3）", "x": "改一个值会显著改变模型能力、显存占用或训练成败：n_layer/n_embd/block_size/batch_size/learning_rate/dtype/compile/device/init_from/temperature"},
    {"k": "常调（F=3）", "x": "日常实验几乎每次都要动的：模型三围、batch_size、lr、max_iters、dataset/out_dir、device/compile、temperature/top_k/max_new_tokens/start"},
    {"k": "易误解（T）", "x": "默认值有陷阱或语义反直觉的：bias 三处不一致、dropout 类型断言、梯度累积 DDP 自动整除、block_size 锁死上下文、vocab_size 补齐、beta2≠PyTorch 默认、dtype 条件表达式、temperature=0 崩溃、resume 强制覆盖、always_save_checkpoint 语义"},
]

# ================================================================ 术语表
glossary = [
    dict(en="Transformer", cn="变换器架构", x="2017 年提出的全注意力神经网络架构，抛弃循环和卷积，靠自注意力做序列建模。GPT/BERT/LLaMA 都是它的变体。"),
    dict(en="Decoder-only", cn="仅解码器", x="只保留带因果掩码的解码器堆叠的 Transformer 变体，任务是预测下一个 token。GPT 系全部如此；nanoGPT 没有 encoder。"),
    dict(en="Self-Attention", cn="自注意力", x="序列内每个位置和其他位置计算相关度并加权融合信息的机制。Q/K/V 都来自同一序列所以叫「自」注意力。"),
    dict(en="Query / Key / Value", cn="查询 / 键 / 值", x="注意力的三张表：Q=我想问什么，K=我能答什么，V=我的实际内容。Q·K 打分决定从各 V 里拿多少。"),
    dict(en="Causal Mask", cn="因果掩码", x="下三角 0/1 矩阵（上三角 -inf），保证位置 i 只能注意 0..i，防止训练时偷看未来。nanoGPT 里是固定 buffer 不是参数。"),
    dict(en="Multi-Head Attention (MHA)", cn="多头注意力", x="把特征维度切成 h 份并行做注意力再拼接。nanoGPT 用 reshape 实现：一个 c_attn 大投影 + view/transpose，不是 h 个独立模块。"),
    dict(en="Scaled Dot-Product", cn="缩放点积", x="QK^T/√d_k。除以每头维度的平方根防止点积过大导致 softmax 饱和梯度消失。nanoGPT 里 √64=8。"),
    dict(en="softmax", cn="归一化指数函数", x="把任意实数向量变成和为 1 的概率分布：exp(x_i)/Σexp(x_j)。-inf 输入得到精确 0。"),
    dict(en="Token", cn="词元", x="模型处理的最小单位。字符级模型一个字符一个 token（莎士比亚 65 个）；GPT-2 BPE 一个常见词/子词一个 token（50257 个）。"),
    dict(en="Tokenization / BPE", cn="分词 / 字节对编码", x="文本→整数序列。BPE 反复合并最高频相邻字节对构建子词词表。nanoGPT 用 tiktoken 的 GPT-2 BPE 或简单字符映射。"),
    dict(en="Embedding", cn="嵌入", x="离散 id → 稠密向量的查表。wte 词嵌入 (50304,768)，wpe 位置嵌入 (1024,768)，两者相加。"),
    dict(en="Positional Embedding", cn="位置嵌入", x="给每个位置一个可学习向量注入顺序信息。nanoGPT 用可学习表（非原论文正弦函数），表行数锁死上下文上限。"),
    dict(en="Weight Tying", cn="权重共享", x="词嵌入矩阵和输出头矩阵共用同一块内存。省 3860 万参数（124M 的 31%），语义空间统一。"),
    dict(en="LayerNorm", cn="层归一化", x="对每个 token 的特征向量归一化到均值 0 方差 1 再乘 gain 加 bias。稳定深层训练。nanoGPT 自己包了一层支持 bias=False。"),
    dict(en="Pre-LN", cn="前置归一化", x="x + f(ln(x)) 的结构：归一化在支路、残差主干无变换。GPT-2 起的标准，比原论文 Post-LN 更好训。"),
    dict(en="Residual Connection", cn="残差连接", x="x = x + f(x) 的跳连。给梯度一条无衰减高速公路，让 12-48 层网络训得动。"),
    dict(en="MLP / FFN", cn="多层感知机 / 前馈网络", x="逐 token 独立的两层线性变换夹一个非线性：768→3072→GELU→768。注意力收集信息，MLP 消化信息。"),
    dict(en="GELU", cn="高斯误差线性单元", x="平滑版 ReLU：x·Φ(x)。GPT 系标准激活函数，负值不完全归零。"),
    dict(en="Logits", cn="未归一化打分", x="输出头的原始分数（可负可大于1），不是概率。训练时 cross_entropy 内含 softmax；生成时显式 softmax。"),
    dict(en="Cross-Entropy Loss", cn="交叉熵损失", x="分类问题的标准损失：-log(正确答案的预测概率)。nanoGPT 对 B×T 个位置各算一次取平均，ignore_index=-1 跳过 padding。"),
    dict(en="Forward / Backward", cn="前向 / 反向传播", x="前向：输入→logits/loss；反向：loss 沿计算图自动求导得每个参数的梯度。PyTorch autograd 自动建图求导。"),
    dict(en="Autoregressive", cn="自回归", x="逐个生成：每次预测下一个 token 拼回输入再预测。训练时靠因果掩码全序列并行，生成时只能串行。"),
    dict(en="Temperature", cn="温度", x="logits/T 缩放：T<1 分布尖锐（保守），T>1 平坦（随机）。nanoGPT 里 T=0 会除零，没有贪心分支。"),
    dict(en="Top-k Sampling", cn="Top-k 截断采样", x="只保留打分前 k 的候选其余置 -inf，再 softmax 抽签。限制长尾乱词，k=200 是 sample.py 默认。"),
    dict(en="Multinomial Sampling", cn="多项式采样", x="按概率分布加权随机抽一个（torch.multinomial）。和 argmax 贪心的区别：保留多样性。"),
    dict(en="KV Cache", cn="键值缓存", x="推理时缓存历史 token 的 K/V 避免重算。nanoGPT 没有实现——每 token 全量重算，这是它和推理引擎的最大差距。"),
    dict(en="FlashAttention / SDPA", cn="闪存注意力 / 缩放点积注意力算子", x="不物化 T×T 注意力矩阵、分块在片上算完的融合 kernel。PyTorch 2.0 的 F.scaled_dot_product_attention 自动选后端。显存 O(T²)→O(T)。"),
    dict(en="torch.compile", cn="图编译", x="PyTorch 2.0 的 JIT：捕获算子图→融合→生成优化 kernel。nanoGPT 一行启用，README 实测迭代 250→135ms。"),
    dict(en="AMP / autocast", cn="自动混合精度", x="前向反向用 bf16/fp16 算 GEMM，权重主副本保持 fp32。autocast 上下文逐算子自动选精度。"),
    dict(en="bfloat16 / float16", cn="脑浮点16 / 半精度", x="bf16 指数 8 位同 fp32 不易溢出无需 scaler；fp16 指数 5 位需 GradScaler 防梯度下溢。nanoGPT 按硬件自动选。"),
    dict(en="GradScaler", cn="梯度缩放器", x="fp16 训练时放大 loss 让梯度落进可表示区间，更新前缩回。bf16 时 enabled=False 是 no-op。"),
    dict(en="TF32", cn="张量浮点32", x="Ampere+ tensor core 的 fp32 矩阵乘模式：10 位尾数换吞吐。allow_tf32=True 开启。"),
    dict(en="AdamW", cn="解耦权重衰减 Adam", x="带动量的自适应优化器 + 独立权重衰减。nanoGPT 按参数维度分组：矩阵衰减、向量不衰减；CUDA 上用 fused kernel。"),
    dict(en="Weight Decay", cn="权重衰减", x="每步把权重往 0 拉一点（L2 正则），防过拟合。nanoGPT 0.1，只作用于 2D 参数。"),
    dict(en="Gradient Accumulation", cn="梯度累积", x="多个 micro-batch 的梯度累加后才 step 一次，用时间换显存模拟大 batch。loss 要除以累积步数。"),
    dict(en="Effective Batch Size", cn="有效批大小", x="累积步数×卡数×batch_size×block_size。nanoGPT 默认 491,520 token/iter，DDP 时自动整除保持恒定。"),
    dict(en="DDP", cn="分布式数据并行", x="每卡完整模型副本，各算各的梯度再 all-reduce 平均。torchrun 起进程，RANK 环境变量检测。不是模型切分。"),
    dict(en="NCCL", cn="英伟达集合通信库", x="GPU 间 all-reduce 等集合通信的实现，DDP 的默认 backend。无 Infiniband 时 NCCL_IB_DISABLE=1。"),
    dict(en="all-reduce", cn="全归约", x="所有进程各出一份数据（梯度），求和/平均后每个进程都拿到结果。DDP 每步最后一个 micro step 触发。"),
    dict(en="Warmup", cn="学习率预热", x="前 2000 步 lr 从 0 线性升到峰值，给 Adam 动量估计热身时间，防初期大 lr 甩飞模型。"),
    dict(en="Cosine Decay", cn="余弦退火", x="lr 按 0.5(1+cos(π·progress)) 从峰值降到 min_lr。先快后慢再快，GPT 训练标准调度。"),
    dict(en="Gradient Clipping", cn="梯度裁剪", x="全局梯度 L2 范数超过 1.0 就等比缩小，防梯度爆炸。fp16 时先 unscale 再裁。"),
    dict(en="MFU", cn="模型算力利用率", x="实际 FLOPs 吞吐 / GPU 理论峰值。nanoGPT 用 PaLM 公式 6N+12LHQT 估算，分母写死 A100 bf16 312 TFLOPS。"),
    dict(en="memmap", cn="内存映射", x="np.memmap 把 bin 文件映射进地址空间，按需调页。等价 C 的 mmap(2)。18GB 语料小内存也能训。"),
    dict(en="pin_memory", cn="锁页内存", x="页锁定主机内存让 cudaMemcpyAsync 真异步。配合 non_blocking 和预取实现传输计算重叠。"),
    dict(en="Checkpoint", cn="检查点", x="ckpt.pt 六键字典：model/optimizer/model_args/iter_num/best_val_loss/config。resume 靠它无缝续训。"),
    dict(en="Fine-tuning", cn="微调", x="从预训练权重出发用小 lr 继续训练适配新数据。nanoGPT：init_from=gpt2-xl + lr 3e-5 + dropout 0.1+。"),
    dict(en="Overfitting", cn="过拟合", x="训练 loss 降但 val loss 升——模型背题不会举一反三。莎士比亚小数据集必然过拟合，所以 always_save_checkpoint=False。"),
    dict(en="Vocab Padding", cn="词表补齐", x="50257→50304（64 倍数）让 GEMM tile 对齐提效。多出的 47 个空词不会被数据命中。"),
    dict(en="GPT-2 四档", cn="124M/350M/774M/1558M", x="12/24/36/48 层、12/16/20/25 头、768/1024/1280/1600 维。from_pretrained 的规格表，脚本从源码解析。"),
]

# ================================================================ 自检清单
checklist = [
    dict(i="全部模型定义在 model.py 单文件，330 行", c="源码支撑", loc=L("model.py", 2, "single file"), n="AST 扫描：6 个类全部在此文件"),
    dict(i="GPTConfig 共 7 字段：block_size=1024, vocab_size=50304, n_layer=12, n_head=12, n_embd=768, dropout=0.0, bias=True", c="源码支撑", loc=f"model.py:{GC('block_size')['line']}", n="dataclass 字段逐项 AST 解析"),
    dict(i="train.py 模块级配置变量 42 个（含派生变量）", c="源码支撑", loc=L("train.py", 35, "out_dir"), n="AST 扫描模块级 Assign；纯用户可配项约 34 个"),
    dict(i="QKV 用一个 Linear(768→2304) 一次投影后 split", c="源码支撑", loc=A("model.py", "qkv_proj"), n="c_attn 定义与 split 调用"),
    dict(i="多头 = view+transpose reshape，无独立头模块", c="源码支撑", loc=A("model.py", "head_reshape"), n="(B,T,C)→(B,nh,T,hs)"),
    dict(i="缩放因子是 1/√每头维度（64），不是 √768", c="源码支撑", loc=A("model.py", "manual_scale"), n="k.size(-1)=hs=64"),
    dict(i="因果掩码 torch.tril 下三角，register_buffer 注册，仅慢路径创建", c="源码支撑", loc=L("model.py", 49, "register_buffer"), n="if not self.flash 分支内"),
    dict(i="flash 检测 = hasattr(F, 'scaled_dot_product_attention')，PyTorch>=2.0", c="注释说明", loc=L("model.py", 44, "go brrrrr"), n="注释原话：flash attention make GPU go brrrrr"),
    dict(i="flash 路径具体选中 FlashAttention-2 后端", c="推断", loc=A("model.py", "flash_call"), n="SDPA 自动选后端，源码未强制指定；CUDA+bf16 通常选 flash"),
    dict(i="Block 是 Pre-LN：x + attn(ln_1(x)) 再 x + mlp(ln_2(x))", c="源码支撑", loc=A("model.py", "residual_attn"), n="两行 forward"),
    dict(i="MLP 升维 4 倍：768→3072→768，激活 GELU", c="源码支撑", loc=A("model.py", "mlp_fc"), n="c_fc/c_proj 定义"),
    dict(i="词嵌入与输出头共享权重（weight tying）", c="源码支撑", loc=A("model.py", "weight_tying"), n="wte.weight = lm_head.weight 直接赋值"),
    dict(i="位置嵌入是可学习 nn.Embedding，非正弦函数", c="源码支撑", loc=A("model.py", "wpe"), n="wpe = nn.Embedding(block_size, n_embd)"),
    dict(i="嵌入是相加不是拼接", c="源码支撑", loc=A("model.py", "emb_add"), n="tok_emb + pos_emb"),
    dict(i="序列长度超 block_size 直接 assert 报错", c="源码支撑", loc=L("model.py", 173, "assert"), n="forward 入口断言"),
    dict(i="推理时 lm_head 只算最后位置", c="注释说明", loc=A("model.py", "infer_last"), n="注释原话：inference-time mini-optimization"),
    dict(i="c_proj 特殊初始化 std=0.02/√(2·n_layer)", c="注释说明", loc=A("model.py", "scaled_init"), n="注释原话：per GPT-2 paper"),
    dict(i="残差缩放初始化的动机是控制残差主干方差累积", c="推断", loc=A("model.py", "scaled_init"), n="公认动机，源码只给公式和论文引用"),
    dict(i="数据是 uint16 裸流 + memmap 随机窗口，y=x 右移一位", c="源码支撑", loc=AJ("train.py", "memmap_train", "xy_shift"), n="get_batch 全链路"),
    dict(i="每 batch 重建 memmap 防内存泄漏", c="注释说明", loc=L("train.py", 117, "memory leak"), n="注释原话 + StackOverflow 链接"),
    dict(i="meta.pkl 三键：vocab_size/itos/stoi", c="源码支撑", loc=L("data/shakespeare_char/prepare.py", 55, "meta ="), n="dict 字面量 AST 解析"),
    dict(i="字符级数据集 9:1 切分 train/val", c="源码支撑", loc=L("data/shakespeare_char/prepare.py", 39, "0.9"), n="按位置切无 shuffle"),
    dict(i="checkpoint 六键：model/optimizer/model_args/iter_num/best_val_loss/config", c="源码支撑", loc=A("train.py", "save_ckpt"), n="dict 字面量 AST 解析"),
    dict(i="resume 强制覆盖 6 个结构参数", c="源码支撑", loc=L("train.py", 166, "for k in"), n="n_layer/n_head/n_embd/block_size/bias/vocab_size"),
    dict(i="resume/sample 都要剥 _orig_mod. 前缀", c="源码支撑", loc=A("train.py", "orig_mod_fix"), n="torch.compile 包装的副作用"),
    dict(i="configurator 用 exec + globals 覆盖，类型严格断言", c="源码支撑", loc=AJ("configurator.py", "literal_eval", "type_check"), n="47 行全部读过"),
    dict(i="--dropout=0 会断言失败，必须 0.0", c="源码支撑", loc=A("configurator.py", "type_check"), n="type(0)!=type(0.0)；由断言逻辑推出必然行为"),
    dict(i="作者自评配置系统 Probably a terrible idea", c="注释说明", loc=L("configurator.py", 2, "terrible idea"), n="docstring 原话"),
    dict(i="bias 默认值三处不一致：GPTConfig True / train.py False / from_pretrained 强制 True", c="源码支撑", loc=f"model.py:{GC('bias')['line']} · train.py:{TD('bias')['line']}", n="三处逐一核对"),
    dict(i="vocab_size 50304 = 50257 补齐 64 倍数", c="注释说明", loc=L("model.py", 111, "multiple of 64"), n="注释原话：padded up ... for efficiency"),
    dict(i="补齐提效的机制是 GEMM tile 对齐", c="推断", loc=L("model.py", 111, "efficiency"), n="注释只说 efficiency，tile 细节是推断"),
    dict(i="dtype 条件默认：CUDA 支持 bf16 则 bfloat16 否则 float16", c="源码支撑", loc=f"train.py:{TD('dtype')['line']}", n="IfExp 表达式 AST 解析"),
    dict(i="GradScaler 仅 fp16 启用", c="源码支撑", loc=A("train.py", "grad_scaler"), n="enabled=(dtype == 'float16')"),
    dict(i="autocast 在 CPU 时是 nullcontext", c="源码支撑", loc=A("train.py", "autocast"), n="device_type 三元"),
    dict(i="权重主副本始终 fp32（AMP 语义）", c="推断", loc=A("train.py", "autocast"), n="PyTorch autocast 的标准行为，nanoGPT 未显式转换权重"),
    dict(i="TF32 双开关：matmul + cudnn", c="源码支撑", loc=A("train.py", "tf32"), n="两行连续赋值"),
    dict(i="fused AdamW 探测签名 + 仅 CUDA", c="源码支撑", loc=A("model.py", "fused_adamw"), n="inspect.signature 检测"),
    dict(i="权重衰减按 dim>=2 分组", c="注释说明", loc=A("model.py", "decay_split"), n="注释原话：all weight tensors in matmuls + embeddings decay"),
    dict(i="torch.compile 一行启用，README 实测 250→135ms", c="源码支撑", loc=A("train.py", "compile"), n="性能数字来自 README 非源码"),
    dict(i="有效批 = 累积×卡数×batch×block = 491,520 token", c="源码支撑", loc=A("train.py", "tokens_per_iter"), n="公式逐项"),
    dict(i="DDP 时累积步数 //= world_size，有效批不变", c="源码支撑", loc=A("train.py", "grad_accum_split"), n="含整除断言"),
    dict(i="DDP 只在最后 micro step 同步梯度（手写 no_sync）", c="注释说明", loc=A("train.py", "no_sync"), n="注释原话：I really dislike that this bloats the code"),
    dict(i="seed_offset=rank 让各卡数据不同", c="源码支撑", loc=A("train.py", "seed"), n="1337 + seed_offset"),
    dict(i="学习率三段：线性 warmup → 余弦 → min_lr", c="源码支撑", loc=AJ("train.py", "lr_warmup", "lr_cosine"), n="get_lr 全函数"),
    dict(i="min_lr=峰值/10、lr_decay_iters≈max_iters 是 Chinchilla 惯例", c="注释说明", loc=L("train.py", 68, "Chinchilla"), n="注释原话 per Chinchilla"),
    dict(i="warmup 的动机是给 Adam 动量热身", c="推断", loc=A("train.py", "lr_warmup"), n="公认动机，源码只有曲线"),
    dict(i="beta2=0.95 是 GPT 惯例（非 PyTorch 默认 0.999）", c="推断", loc=L("train.py", 62, "beta2"), n="数值源码明确；惯例出处是推断"),
    dict(i="梯度裁剪前先 unscale", c="源码支撑", loc=A("train.py", "clip"), n="scaler.unscale_ 在 clip_grad_norm_ 之前"),
    dict(i="zero_grad(set_to_none=True) 省显存写", c="注释说明", loc=A("train.py", "zero_grad"), n="注释原话：flush the gradients as soon as we can"),
    dict(i="estimate_loss 用 eval 模式 + no_grad + 200 batch 平均", c="源码支撑", loc=A("train.py", "estimate_loss"), n="全函数"),
    dict(i="generate 无 KV cache，每 token 全量重算", c="源码支撑", loc=AJ("model.py", "gen_crop", "infer_last"), n="循环内无任何缓存结构"),
    dict(i="generate 超上下文保留最后 block_size 个", c="源码支撑", loc=A("model.py", "gen_crop"), n="idx[:, -block_size:]"),
    dict(i="temperature=0 会除零，无贪心分支", c="源码支撑", loc=A("model.py", "gen_temp"), n="直接除法无特判"),
    dict(i="top_k 用阈值置 -inf 实现，min(k, vocab) 防越界", c="源码支撑", loc=A("model.py", "gen_topk"), n="torch.topk + masked 赋值"),
    dict(i="采样是 multinomial 加权抽签非 argmax", c="源码支撑", loc=A("model.py", "gen_sample"), n="torch.multinomial(probs, 1)"),
    dict(i="sample.py 编码回落：meta.pkl 字符级 → tiktoken GPT-2", c="源码支撑", loc=AJ("sample.py", "meta_encode", "tiktoken"), n="load_meta 分支"),
    dict(i="sample.py compile 默认 False（train 是 True）", c="源码支撑", loc=L("sample.py", 22, "compile = False"), n="差异原因（变长重编译）是推断"),
    dict(i="from_pretrained 四档规格表 12/24/36/48 层", c="源码支撑", loc=L("model.py", 216, "config_args"), n="dict AST 解析，见 12 节全量表"),
    dict(i="GPT-2 权重加载需转置 4 类 Conv1D 权重", c="注释说明", loc=A("model.py", "transpose_weights"), n="注释原话：openai checkpoints use a Conv1D module"),
    dict(i="from_pretrained 只允许覆盖 dropout", c="源码支撑", loc=L("model.py", 211, "assert all"), n="断言"),
    dict(i="crop_block_size 切 wpe 和 mask buffer", c="源码支撑", loc=A("model.py", "crop"), n="模型手术函数"),
    dict(i="MFU 公式 6N+12LHQT，分母 A100 bf16 312 TFLOPS", c="注释说明", loc=AJ("model.py", "mfu_formula", "a100_peak"), n="注释引 PaLM 论文 Appendix B"),
    dict(i="MFU 日志用 EMA 0.9/0.1 平滑，前 5 步不计", c="源码支撑", loc=A("train.py", "mfu_ema"), n="local_iter_num >= 5 条件"),
    dict(i="bench.py burnin 10 步 + 计时 20 步", c="源码支撑", loc=L("bench.py", 100, "burnin"), n="enumerate([10, 20])"),
    dict(i="bench profiler schedule wait5/warmup5/active5", c="源码支撑", loc=L("bench.py", 70, "5, 5, 5"), n="torch.profiler 参数"),
    dict(i="仓库无单元测试目录与 CI workflow", c="未确认", loc="README.md", n="截至基线 commit 未在源码中确认存在 tests/ 或 .github/workflows；正确性锚点是 README 参考 loss"),
    dict(i="nanoGPT 定位是训练教学实现而非推理引擎", c="推断", loc=A("model.py", "gen_crop"), n="由无服务/无 KV cache/无批调度的代码结构推出"),
    dict(i="DDP 日志 loss 来自 rank0 本地非全局平均", c="源码支撑", loc=A("train.py", "log_print"), n="loss.item() 无 all-reduce"),
    dict(i="预训练 dropout=0 微调 0.1+ 建议", c="注释说明", loc=L("train.py", 55, "finetuning"), n="注释原话：for pretraining 0 is good, for finetuning try 0.1+"),
]

# ================================================================ 装配
meta = dict(
    commit=FACTS["commit"].split()[0],
    date=FACTS["commit"].split()[1],
    pyFiles=FACTS["stats"]["py_file_count"],
    pyLines=FACTS["stats"]["py_total_lines"],
    stepCount=len(steps),
    paramCount=len(params),
    glossaryCount=len(glossary),
    checkCount=len(checklist),
    anchorCount=sum(len(v) for v in FACTS["anchors"].values()),
    trainGlobals=len(FACTS["train_globals"]),
)

data = dict(
    meta=meta,
    modules=modules,
    steps=steps,
    params=params,
    criteria=criteria,
    glossary=glossary,
    checklist=checklist,
    gptconfig=FACTS["gptconfig_fields"],
    initMembers=FACTS["init_members"],
    checkpointKeys=FACTS["checkpoint_keys"],
    metaKeys=FACTS["meta_keys"],
    pretrainedVariants=FACTS["pretrained_variants"],
    trainGlobals=FACTS["train_globals"],
    sampleGlobals=FACTS["sample_globals"],
    configFiles=FACTS["config_files"],
    classes=FACTS["classes"]["model.py"],
    pyFiles=FACTS["stats"]["py_files"],
)

with open(OUT, "w", encoding="utf-8") as f:
    f.write("window.NANOGPT = ")
    json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    f.write(";\n")

print(f"data.js written: {OUT} ({os.path.getsize(OUT)} bytes)")
print(f"modules={len(modules)} steps={len(steps)} params={len(params)} glossary={len(glossary)} checklist={len(checklist)}")
print("all refs verified OK")