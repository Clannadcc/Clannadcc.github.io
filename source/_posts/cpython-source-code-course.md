---
title: "CPython 源码课 · 一行 print 的 16 步诞生记"
date: 2026-12-08 20:00:00
updated: 2026-12-09 10:11:53
categories:
  - ["源码分析", "编程语言运行时"]
tags:
  - "源码分析"
  - "CPython"
  - "Python"
  - "解释器"
  - "GIL"
  - "字节码"
  - "JIT"
  - "free-threading"
comments: true
---

<p>一行 <code>print(&quot;hello&quot;)</code>，从 <code>python hello.py</code> 敲下去到字符出现在终端，中间经过了谁的手？CPython 的答案是<strong>一个进程、四级套娃、两条流水线</strong>：<strong>启动层</strong>（main.c + initconfig.c）把 CLI&#x2F;env 合并成 PyConfig，初始化 runtime → interpreter → thread state；<strong>编译期</strong>五步把源码变成 PyCodeObject（tokenize → PEG parse → AST 预处理 → codegen → CFG 优化 + assemble）；<strong>执行期</strong> ceval 主循环一条条吃 16-bit code unit，纯 Python 调用<strong>内联压帧不进 C 递归</strong>，热循环被特化和 Tier 2 JIT 逐级加速；全程由 pymalloc 三层分配器、引用计数 + 三代 GC、GIL 协作调度托底。</p>
<p>这份导读面向「会 C 和 Linux 命令行，但没接触过解释器内部」的读者，覆盖<strong>源码、原理、运维、优化</strong>四项。基线是 <strong>main（commit <code>d25d85c</code>，3.16.0a2，2026-12-08）</strong>——free-threading、Tier 2 优化器、lazy import 都是新东西，旧博客里「字节码就是 switch 大循环」「GIL 每 100 条指令切换」早已过时，本课全部按新源码核对。</p>
<span id="more"></span>

<h2 id="基线"><a href="#基线" class="headerlink" title="基线"></a>基线</h2><table>
<thead>
<tr>
<th>项目</th>
<th>数值</th>
</tr>
</thead>
<tbody><tr>
<td>CPython</td>
<td><code>~/git/cpython</code> · main · commit <code>d25d85c</code> · <strong>3.16.0a2</strong> · <strong>1,141 个 C&#x2F;H 文件 &#x2F; 1,065,923 行</strong></td>
</tr>
<tr>
<td>指令体系</td>
<td><strong>247 个 opcode 编号</strong> + <strong>448 条 DSL 指令</strong>（inst&#x2F;macro&#x2F;op&#x2F;pseudo&#x2F;spec_op 五类，含栈效果与特化家族）</td>
</tr>
<tr>
<td>配置体系</td>
<td><strong>25 个 CLI 选项</strong> + <strong>23 个 -X 选项</strong> + <strong>50 个环境变量</strong> + <strong>89 个 PyConfig 字段</strong>（脚本解析，含条件编译标注）</td>
</tr>
<tr>
<td>关键符号</td>
<td><strong>195 个函数行号</strong>，12 个核心结构体 213 个字段表，16 个关键常量，全部脚本定位、构建期逐条校验</td>
</tr>
</tbody></table>
<p><strong>在线课程</strong>：<a href="/course/cpython/index.html">CPython 源码课</a>（交互式：四级套娃 + 编译&#x2F;执行流水线可点击架构图、16 步主流程动画（含快慢路径切换）、12 个结构体 + 247 opcode + 448 DSL 指令浏览器、36 个策展参数 + 全量选项表、50 条术语表、66 条自检清单）</p>
<h2 id="先建立心智模型：一家有翻译车间的自动化工厂"><a href="#先建立心智模型：一家有翻译车间的自动化工厂" class="headerlink" title="先建立心智模型：一家有翻译车间的自动化工厂"></a>先建立心智模型：一家有翻译车间的自动化工厂</h2><ul>
<li><strong>四级套娃是厂房的四级门禁</strong>：<code>pyruntimestate</code>（整个厂区：分配器、信号）、<code>PyInterpreterState</code>（一个车间：modules 字典、builtins、GIL、GC 状态）、<code>PyThreadState</code>（一个工人：当前帧、异常状态）、<code>_PyInterpreterFrame</code>（工人手里正在做的一件活）。GIL 是<strong>车间级</strong>的锁，不是厂区级——这是子解释器能并行的根基。</li>
<li><strong>编译期是翻译车间</strong>：源码（人话）→ token（词）→ AST（句法树）→ 指令序列（工单草稿）→ CFG 优化（删冗余工序）→ PyCodeObject（正式工单）。字节码是 <strong>16-bit code unit</strong>（8-bit opcode + 8-bit oparg），不是「一条指令一个 int」。有 pyc 缓存时整个车间跳过。</li>
<li><strong>执行期是流水线</strong>：ceval 主循环按工单一条条执行。指令实现写在 <code>bytecodes.c</code> 的 DSL 里，构建时代码生成器展开成 <code>generated_cases.c.h</code>。纯 Python 调用<strong>内联压帧</strong>——新帧压进每线程数据栈，主循环直接跳进去执行，不进 C 递归，这是 3.11+ 快起来的关键之一。</li>
<li><strong>托底层是水电煤</strong>：pymalloc 三层分配器（arena&#x2F;pool&#x2F;block，≤512 字节走小对象快路径）、引用计数为主 + 三代 GC 收循环、GIL 在安全点协作交接（默认 5ms 间隔，只是「鼓励」不强制）。free-threading 构建下换成偏置引用计数 + QSBR + mimalloc，是另一套世界。</li>
</ul>
<h2 id="最容易踩的六个旧认知陷阱"><a href="#最容易踩的六个旧认知陷阱" class="headerlink" title="最容易踩的六个旧认知陷阱"></a>最容易踩的六个旧认知陷阱</h2><ol>
<li><strong>「GIL 每 100 条指令切换一次」——Python 2 的事。</strong> 现在是<strong>时间间隔</strong>（默认 5ms，<code>DEFAULT_INTERVAL=5000</code> 微秒，ceval_gil.c:147），且是<strong>协作式让出</strong>：等待线程给持有者的 eval_breaker 置 DROP 位，持有者在检查点（check_periodics）才让出。注释明说「encourages a defined switching period… doesn’t enforce it」（ceval_gil.c:33）——长 C 调用可以占 GIL 远超间隔。</li>
<li><strong>「Python 函数调用会进 C 递归，深递归爆 C 栈」——3.11 前的事。</strong> 纯 Python 调用满足三条件时 <code>_DO_CALL</code> 走 <code>DISPATCH_INLINED</code>：新帧压进每线程数据栈（<code>_PY_DATA_STACK_CHUNK_SIZE=16*1024</code>，不够翻倍），主循环直接跳进去，<strong>不增加 C 栈深度</strong>。生成器&#x2F;协程帧嵌在对象里，也不占 C 栈。</li>
<li><strong>「字节码是一个 switch 大循环」——过时。</strong> 指令实现写在 <code>Python/bytecodes.c</code> 的 DSL（InternalDocs&#x2F;interpreter.md:11 原话「a DSL」），构建时生成 <code>generated_cases.c.h</code>；分派用 computed goto 或 <code>_Py_TAIL_CALL_INTERP</code> 尾调用，不是朴素 switch。求值栈元素是 <code>_PyStackRef</code> tagged pointer（低 3 位标 borrowed&#x2F;immortal&#x2F;tagged-int）。</li>
<li><strong>「特化就是 JIT」——两回事。</strong> 特化是 Tier 1：通用指令跑够次数换成带守卫的特化变体（16 个家族，CALL 21 变体、BINARY_OP 16 变体），守卫失败 <code>DEOPT_IF</code> 回退 + backoff 计数。JIT 是 Tier 2：<code>JUMP_BACKWARD_JIT</code> 触发 → 翻译成 trace → uop 优化 → <code>make_executor</code> → copy-and-patch 生成机器码（build 时 LLVM stencil + 运行时 memcpy&#x2F;patch），适应度预算 <code>FITNESS_INITIAL=2500</code> 用完即弃。</li>
<li><strong>「free-threading 是运行时开关」——构建选项。</strong> <code>-X gil</code> 只在 <code>Py_GIL_DISABLED</code> 构建存在；标准构建里这个选项直接被拒。FT 下引用计数变偏置式（ob_ref_local 非原子 + ob_ref_shared 原子）、回收走 QSBR 静默态、GC 仍要 stop_the_world、分配器强制 mimalloc 四堆。</li>
<li><strong>「GC 计数超阈值立刻收集」——错。</strong> <code>_Py_ScheduleGC</code> 只置 eval_breaker 位，等解释器到检查点才 <code>_Py_RunGC</code>。三代阈值 (2000,10,10) 里 gen1&#x2F;gen2 是<strong>次数</strong>不是对象数；还有 25% 启发式（long_lived_pending &lt; long_lived_total&#x2F;4 才升代）。3.14 已删除 dict 延迟跟踪（gc.c:1572 注释原话「removed the lazy dict tracking machinery entirely」）。</li>
</ol>
<h2 id="课程的九个模块"><a href="#课程的九个模块" class="headerlink" title="课程的九个模块"></a>课程的九个模块</h2><ol>
<li><strong>整体架构</strong>——四级套娃：pyruntimestate → PyInterpreterState → PyThreadState → _PyInterpreterFrame；GIL 是 interpreter 级（interp-&gt;ceval.gil）</li>
<li><strong>主流程：16 步</strong>——CLI&#x2F;env 合并→初始化→启动四分支→pyc 探测→tokenize→PEG→AST 预处理→codegen→CFG+assemble→压帧→RESUME+LOAD_NAME→LOAD_CONST+CALL→_DO_CALL→builtin_print+RETURN→检查点→INTERPRETER_EXIT，可单步动画、可切快慢路径</li>
<li><strong>对象与内存</strong>——PyObject 头两种条件编译布局、pymalloc 三层（512&#x2F;arena 2^18&#x2F;pool 2^14）、小整数 -5..1024 缓存、immortal 对象（3ULL&lt;&lt;30）</li>
<li><strong>C API 与 import</strong>——C 快路径查 sys.modules + Python importlib 查找加载、pyc magic+mtime&#x2F;hash、3.15 lazy import 代理、vectorcall 协议</li>
<li><strong>执行引擎</strong>——bytecodes.c DSL 五类指令、computed goto&#x2F;尾调用分派、_PyStackRef、帧压数据栈、内联调用三条件</li>
<li><strong>高性能路径</strong>——16 特化家族 + backoff 计数器（MAX_BACKOFF&#x3D;6）、Tier 2 uop 优化器、copy-and-patch JIT、side exit vs deopt</li>
<li><strong>资源控制</strong>——GIL 交接时序（take_gil→DROP 位→check_periodics→drop_gil）、GC 预算与 25% 启发式、递归护栏（默认 1000）、FT 的 QSBR</li>
<li><strong>CLI 与运维</strong>——25 CLI + 23 -X + 50 env 三层合并（CLI &gt; env &gt; 默认）；条件编译选项的存在性陷阱（gil&#x2F;tlbc 需 FT、pystats 需 Py_STATS、showrefcount 需 Py_DEBUG）</li>
<li><strong>构建测试调试</strong>——configure 选项（–disable-gil&#x2F;–with-mimalloc）、DSL 代码生成、InternalDocs 地图、-X dev&#x2F;importtime&#x2F;tracemalloc 排障三件套</li>
</ol>
<h2 id="行号是脚本读出来的，不是手抄的"><a href="#行号是脚本读出来的，不是手抄的" class="headerlink" title="行号是脚本读出来的，不是手抄的"></a>行号是脚本读出来的，不是手抄的</h2><p><code>tools/scan.py</code> 用正则&#x2F;括号配平解析源码生成 <code>facts.json</code>（247 个 opcode、448 条 DSL 指令、195 个符号行号、12 个结构体 213 个字段、25 CLI&#x2F;23 -X&#x2F;50 env&#x2F;89 PyConfig 字段、16 个关键常量）；<code>tools/build_data.py</code> 装配讲解时经 <code>refs.py</code> 逐条校验——行号对不上<strong>直接构建失败</strong>。每条结论标三种可信度：<strong>源码支撑 39 条 &#x2F; 注释原话 23 条 &#x2F; 推断 4 条</strong>（共 66 条自检清单），注释原话大量引自 InternalDocs&#x2F;*.md（interpreter&#x2F;compiler&#x2F;frames&#x2F;stackrefs&#x2F;jit&#x2F;qsbr&#x2F;garbage_collector），推断注明推理依据，查不到的明写「未在源码中确认」，不编。</p>
<h2 id="与已有文章的边界"><a href="#与已有文章的边界" class="headerlink" title="与已有文章的边界"></a>与已有文章的边界</h2><p>本站已有 <a href="/course/linux1/index.html">Linux 1.0 源码课</a>（C 语言读内核的方法论）与 AI 推理三部曲（<a href="/course/llama-cpp/index.html">llama.cpp</a>、<a href="/course/vllm/index.html">vLLM</a>、<a href="/course/sglang/index.html">SGLang</a>）。本课补上<strong>编程语言运行时视角</strong>：同样是 C 写的大型系统，CPython 展示的是「虚拟机」这一层——字节码分派、帧管理、特化&#x2F;JIT、GC 与 GIL。与 Linux 1.0 课在「读 C 的方法论」上衔接（先心智模型后代码细节、行号脚本校验）；与 AI 课在「解释器&#x2F;虚拟机」层互补——vLLM 的 torch.compile、llama.cpp 的图缓存，和 CPython 的特化&#x2F;JIT 是同一类「热路径逐级加速」思想在不同栈的投影。</p>

