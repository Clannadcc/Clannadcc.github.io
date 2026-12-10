#!/usr/bin/env python3
"""CPython 静态扫描器：所有结构性事实由脚本产出，禁止手抄。
输出 data/facts.json：
- meta: 基线 commit/日期/版本/文件规模
- symbols: 关键函数/结构体 路径:行号
- structs: 核心结构体字段表（含条件编译标注）
- opcodes: Include/opcode_ids.h 全量 opcode 编号表
- insts: Python/bytecodes.c DSL 指令定义（inst/macro/pseudo + 栈效果 + specializing 标记）
- cliOptions: usage_help 里的 CLI 选项（含对应环境变量）
- xoptions: usage_xoptions 里的 -X 选项（含条件编译 #ifdef 标注）
- envVars: usage_envvars 里的环境变量（含条件编译标注）
- configSpecs: initconfig.c SPEC() 配置字段
- constants: 关键常量（GC 阈值/GIL 间隔/内存池尺寸/递归限制等）
"""
import json
import os
import re
import subprocess

REPO = os.path.expanduser("~/git/cpython")
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "facts.json")
_cache = {}

def lines(path):
    if path not in _cache:
        with open(os.path.join(REPO, path), encoding="utf-8") as f:
            _cache[path] = f.read().splitlines()
    return _cache[path]

def find_line(path, pattern, start=1, flags=0):
    rx = re.compile(pattern, flags)
    ls = lines(path)
    for i in range(start - 1, len(ls)):
        if rx.search(ls[i]):
            return i + 1
    return None

def loc(path, pattern, start=1):
    n = find_line(path, pattern, start)
    if n is None:
        raise ValueError(f"symbol not found: {path} :: {pattern}")
    return f"{path}:{n}"

def scan_meta():
    commit = subprocess.check_output(["git", "-C", REPO, "log", "-1", "--format=%h"], text=True).strip()
    date = subprocess.check_output(["git", "-C", REPO, "log", "-1", "--format=%ad", "--date=short"], text=True).strip()
    ls = lines("Include/patchlevel.h")
    ver = {}
    for l in ls:
        m = re.match(r"#define (PY_MAJOR_VERSION|PY_MINOR_VERSION|PY_MICRO_VERSION|PY_RELEASE_SERIAL)\s+(\d+)", l)
        if m:
            ver[m.group(1)] = int(m.group(2))
        m = re.match(r"#define PY_RELEASE_LEVEL\s+PY_RELEASE_LEVEL_(\w+)", l)
        if m:
            ver["level"] = m.group(1).lower()
    nfiles = nlines = 0
    for root, dirs, files in os.walk(REPO):
        dirs[:] = [d for d in dirs if d not in (".git", "PCbuild", "Mac", "Doc", "Tools")]
        for f in files:
            if f.endswith((".c", ".h")):
                nfiles += 1
                try:
                    with open(os.path.join(root, f), encoding="utf-8", errors="ignore") as fh:
                        nlines += sum(1 for _ in fh)
                except OSError:
                    pass
    return {
        "repo": "~/git/cpython", "commit": commit, "date": date,
        "version": f'{ver["PY_MAJOR_VERSION"]}.{ver["PY_MINOR_VERSION"]}.{ver["PY_MICRO_VERSION"]}{ver["level"][0]}{ver["PY_RELEASE_SERIAL"]}',
        "cFiles": nfiles, "cLines": nlines,
    }

# ---------------- 符号 ----------------
SYMBOLS = [
    # 启动与主流程
    ("Py_Main", "Modules/main.c", r"^Py_Main\("),
    ("pymain_main", "Modules/main.c", r"^pymain_main\("),
    ("pymain_run_python", "Modules/main.c", r"^pymain_run_python\("),
    ("Py_InitializeFromConfig", "Python/pylifecycle.c", r"^Py_InitializeFromConfig\("),
    ("pyinit_core", "Python/pylifecycle.c", r"^pyinit_core\("),
    ("_PyRun_AnyFile", "Python/pythonrun.c", r"^_PyRun_AnyFile\("),
    ("_PyRun_SimpleFile", "Python/pythonrun.c", r"^_PyRun_SimpleFile\("),
    ("_PyRun_File", "Python/pythonrun.c", r"^_PyRun_File\(FILE"),
    ("run_eval_code_obj", "Python/pythonrun.c", r"^run_eval_code_obj\("),
    ("_PyRun_InteractiveLoop", "Python/pythonrun.c", r"^_PyRun_InteractiveLoop\(FILE"),
    ("run_mod", "Python/pythonrun.c", r"^run_mod\("),
    # 编译管线
    ("pymain_init", "Modules/main.c", r"^pymain_init\("),
    ("pyinit_main", "Python/pylifecycle.c", r"^pyinit_main\("),
    ("init_interp_main", "Python/pylifecycle.c", r"^init_interp_main\("),
    ("_PyConfig_ProcessDeferredCmdlineOption", "Python/initconfig.c", r"^_PyConfig_ProcessDeferredCmdlineOption\("),
    ("op_BINARY_OP_ADD_INT", "Python/bytecodes.c", r"pure op\(_BINARY_OP_ADD_INT,"),
    ("op_LOAD_ATTR_INSTANCE_VALUE", "Python/bytecodes.c", r"op\(_LOAD_ATTR_INSTANCE_VALUE,"),
    ("op_INIT_CALL_PY_EXACT_ARGS", "Python/bytecodes.c", r"pure op\(_INIT_CALL_PY_EXACT_ARGS,"),
    ("op_PUSH_FRAME", "Python/bytecodes.c", r"op\(_PUSH_FRAME,"),
    ("inst_LOAD_SMALL_INT", "Python/bytecodes.c", r"inst\(LOAD_SMALL_INT,"),
    ("_PyInterpreterState_SetEvalFrameFunc", "Python/pystate.c", r"^_PyInterpreterState_SetEvalFrameFunc\("),
    ("_Py_Specialize_Resume", "Python/specialize.c", r"^_Py_Specialize_Resume\("),
    ("_PyEvalFramePushAndInit", "Python/ceval.c", r"^_PyEvalFramePushAndInit\("),
    ("_PyThreadState_PushFrame", "Python/pystate.c", r"^_PyThreadState_PushFrame\("),
    ("push_chunk", "Python/pystate.c", r"^push_chunk\("),
    ("_PyThreadState_PopFrame", "Python/pystate.c", r"^_PyThreadState_PopFrame\("),
    ("compiler_mod", "Python/compile.c", r"^compiler_mod\("),
    ("optimize_and_assemble_code_unit", "Python/compile.c", r"^optimize_and_assemble_code_unit\("),
    ("_PyCompile_AstPreprocess", "Python/compile.c", r"^_PyCompile_AstPreprocess\("),
    ("import_find_and_load_with_name", "Python/import.c", r"^import_find_and_load_with_name\("),
    ("import_get_module", "Python/import.c", r"^import_get_module\("),
    ("gc_select_generation", "Python/gc.c", r"^gc_select_generation\("),
    ("deduce_unreachable", "Python/gc.c", r"^deduce_unreachable\("),
    ("check_periodics", "Python/ceval_macros.h", r"^check_periodics\(PyThreadState"),
    ("_PyJit_TryInitializeTracing", "Python/optimizer.c", r"^_PyJit_TryInitializeTracing\("),
    ("_PyJit_FinalizeTracing", "Python/optimizer.c", r"^_PyJit_FinalizeTracing\("),
    ("thread_run", "Modules/_threadmodule.c", r"^thread_run\("),
    ("_thread_start_new_thread", "Modules/_threadmodule.c", r"^_thread_start_new_thread_impl\("),
    ("PyEval_SaveThread", "Python/ceval_gil.c", r"^PyEval_SaveThread\(void\)"),
    ("PyEval_RestoreThread", "Python/ceval_gil.c", r"^PyEval_RestoreThread\("),
    ("_PyType_Lookup", "Objects/typeobject.c", r"^_PyType_Lookup\("),
    ("_PyUnicode_InternInPlace", "Objects/unicodeobject.c", r"^_PyUnicode_InternInPlace\("),
    ("insertion_resize", "Objects/dictobject.c", r"^insertion_resize\("),
    ("builtin_compile", "Python/bltinmodule.c", r"^builtin_compile_impl\("),
    ("_PyMem_MiMalloc", "Objects/obmalloc.c", r"^_PyMem_MiMalloc\("),
    ("_PyObject_MiMalloc", "Objects/obmalloc.c", r"^_PyObject_MiMalloc\("),
    ("_PyGC_ClearAllFreeLists", "Python/gc_gil.c", r"^_PyGC_ClearAllFreeLists\("),
    ("sys_settrace", "Python/sysmodule.c", r"^sys_settrace\("),
    ("monitoring_use_tool_id", "Python/instrumentation.c", r"^monitoring_use_tool_id_impl\("),
    ("gc_freeze", "Modules/gcmodule.c", r"^gc_freeze_impl\("),
    ("bind_tstate", "Python/pystate.c", r"^bind_tstate\("),
    ("_PyEval_LazyImportName", "Python/ceval.c", r"^_PyEval_LazyImportName\("),
    ("_PyTokenizer_Get", "Parser/lexer/lexer.c", r"^_PyTokenizer_Get\("),
    ("PyEval_EvalCode", "Python/ceval.c", r"^PyEval_EvalCode\("),
    ("PyEval_EvalCodeEx", "Python/ceval.c", r"^PyEval_EvalCodeEx\("),
    ("sys_setrecursionlimit", "Python/sysmodule.c", r"^sys_setrecursionlimit_impl\("),
    ("gc_set_threshold", "Modules/gcmodule.c", r"^gc_set_threshold_impl\("),
    ("_PyImport_CheckGILForModule", "Python/import.c", r"^_PyImport_CheckGILForModule\("),
    ("_PyImport_EnableGILAndWarn", "Python/import.c", r"^_PyImport_EnableGILAndWarn\("),
    ("stop_the_world", "Python/pystate.c", r"^stop_the_world\("),
    ("gc_collect_internal_ft", "Python/gc_free_threading.c", r"^gc_collect_internal\("),
    ("gc_collect_main_ft", "Python/gc_free_threading.c", r"^gc_collect_main\("),
    ("pymain_run_command", "Modules/main.c", r"^pymain_run_command\("),
    ("pymain_run_module", "Modules/main.c", r"^pymain_run_module\("),
    ("pymain_run_file", "Modules/main.c", r"^pymain_run_file\(const PyConfig"),
    ("pymain_run_stdin", "Modules/main.c", r"^pymain_run_stdin\("),
    ("_PyTier2Interpreter", "Python/ceval.c", r"^_PyTier2Interpreter\("),
    ("_PyPegen_run_parser", "Parser/pegen.c", r"^_PyPegen_run_parser\("),
    ("_PyParser_ASTFromFile", "Parser/peg_api.c", r"^_PyParser_ASTFromFile\("),
    ("_PyAST_Preprocess", "Python/ast_preprocess.c", r"^_PyAST_Preprocess\("),
    ("_PyAST_Validate", "Python/ast.c", r"^_PyAST_Validate\("),
    ("_PyAST_Compile", "Python/compile.c", r"^_PyAST_Compile\("),
    ("_PyCompile_OptimizeAndAssemble", "Python/compile.c", r"^_PyCompile_OptimizeAndAssemble\("),
    ("_PyCompile_CodeGen", "Python/compile.c", r"^_PyCompile_CodeGen\("),
    ("_PyCompile_Assemble", "Python/compile.c", r"^_PyCompile_Assemble\("),
    ("_PyAssemble_MakeCodeObject", "Python/assemble.c", r"^_PyAssemble_MakeCodeObject\("),
    # 执行引擎
    ("_PyEval_EvalFrameDefault", "Python/ceval.c", r"^_PyEval_EvalFrameDefault\("),
    ("_PyEval_Vector", "Python/ceval.c", r"^_PyEval_Vector\("),
    ("_PyEval_EvalFrame", "Include/internal/pycore_ceval.h", r"_PyEval_EvalFrame\(PyThreadState"),
    ("_PyEval_MatchClass", "Python/ceval.c", r"^_PyEval_MatchClass\("),
    ("_PyFunction_Vectorcall", "Objects/call.c", r"^_PyFunction_Vectorcall\("),
    ("_PyObject_VectorcallTstate", "Include/internal/pycore_call.h", r"_PyObject_VectorcallTstate\("),
    ("_Py_EnterRecursiveCallTstate", "Include/internal/pycore_ceval.h", r"_Py_EnterRecursiveCallTstate\("),
    # 特化与 tier2/JIT
    ("_Py_Specialize_LoadAttr", "Python/specialize.c", r"^_Py_Specialize_LoadAttr\("),
    ("_Py_Specialize_BinaryOp", "Python/specialize.c", r"^_Py_Specialize_BinaryOp\("),
    ("_Py_Specialize_Call", "Python/specialize.c", r"^_Py_Specialize_Call\("),
    ("_PyOptimizer_Optimize", "Python/optimizer.c", r"^_PyOptimizer_Optimize\("),
    ("_Py_uop_analyze_and_optimize", "Python/optimizer_analysis.c", r"^_Py_uop_analyze_and_optimize\("),
    ("_PyJIT_Compile", "Python/jit.c", r"^_PyJIT_Compile\("),
    ("_PyJit_translate_single_bytecode_to_trace", "Python/optimizer.c", r"^_PyJit_translate_single_bytecode_to_trace\("),
    ("make_executor_from_uops", "Python/optimizer.c", r"^make_executor_from_uops\("),
    # GIL 与线程
    ("take_gil", "Python/ceval_gil.c", r"^take_gil\("),
    ("drop_gil", "Python/ceval_gil.c", r"^drop_gil\("),
    ("drop_gil_impl", "Python/ceval_gil.c", r"^drop_gil_impl\("),
    ("_PyEval_AcquireLock", "Python/ceval_gil.c", r"^_PyEval_AcquireLock\("),
    ("_PyThreadState_Attach", "Python/pystate.c", r"^_PyThreadState_Attach\("),
    ("_PyThreadState_Detach", "Python/pystate.c", r"^_PyThreadState_Detach\("),
    ("PyThreadState_New", "Python/pystate.c", r"^PyThreadState_New\("),
    ("PyInterpreterState_New", "Python/pystate.c", r"^PyInterpreterState_New\("),
    ("_PyEval_SetSwitchInterval", "Python/ceval_gil.c", r"void _PyEval_SetSwitchInterval\("),
    ("_PyEval_SignalReceived", "Python/ceval_gil.c", r"^_PyEval_SignalReceived\(void\)"),
    ("_Py_HandlePending", "Python/ceval_gil.c", r"^_Py_HandlePending\("),
    # 对象与内存
    ("_PyObject_Malloc", "Objects/obmalloc.c", r"^_PyObject_Malloc\("),
    ("_PyObject_Free", "Objects/obmalloc.c", r"^_PyObject_Free\("),
    ("pymalloc_alloc", "Objects/obmalloc.c", r"^pymalloc_alloc\("),
    ("pymalloc_free", "Objects/obmalloc.c", r"^pymalloc_free\("),
    ("new_arena", "Objects/obmalloc.c", r"^new_arena\("),
    ("_PyObject_GC_New", "Python/gc.c", r"^_PyObject_GC_New\("),
    ("gc_alloc", "Python/gc.c", r"^gc_alloc\("),
    ("_PyObject_GC_Link", "Python/gc.c", r"^_PyObject_GC_Link\("),
    ("_Py_ScheduleGC", "Python/gc.c", r"^_Py_ScheduleGC\("),
    ("_Py_RunGC", "Python/gc.c", r"^_Py_RunGC\("),
    
    ("PyObject_Init", "Objects/object.c", r"^PyObject_Init\("),
    ("_Py_NewReference", "Objects/object.c", r"^_Py_NewReference\("),
    ("_Py_Dealloc", "Objects/object.c", r"^_Py_Dealloc\("),
    ("Py_INCREF_inline", "Include/refcount.h", r"void Py_INCREF\(PyObject"),
    ("Py_DECREF_inline", "Include/refcount.h", r"void Py_DECREF\(PyObject"),
    # GC
    ("gc_collect_main", "Python/gc.c", r"^gc_collect_main\("),

    ("_PyGC_InitState", "Python/gc.c", r"^_PyGC_InitState\("),
    ("_PyGC_Collect", "Python/gc.c", r"^_PyGC_Collect\("),
    ("_PyGC_CollectNoFail", "Python/gc.c", r"^_PyGC_CollectNoFail\("),
    ("gc_is_collecting", "Python/gc.c", r"^gc_is_collecting\("),
    ("subtract_refs", "Python/gc.c", r"^subtract_refs\("),
    ("move_unreachable", "Python/gc.c", r"^move_unreachable\("),
    ("delete_garbage", "Python/gc.c", r"^delete_garbage\("),
    # import
    ("PyImport_ImportModule", "Python/import.c", r"^PyImport_ImportModule\("),
    ("PyImport_ImportModuleLevelObject", "Python/import.c", r"^PyImport_ImportModuleLevelObject\("),
    ("import_find_and_load", "Python/import.c", r"^import_find_and_load\("),
    ("import_find_extension", "Python/import.c", r"^import_find_extension\("),
    ("import_run_extension", "Python/import.c", r"^import_run_extension\("),
    # 结构体锚点
    ("lazy_import_resolve_impl", "Objects/lazyimportobject.c", r"^lazy_import_resolve_impl\("),
    ("PyUnstable_Object_EnableDeferredRefcount", "Objects/object.c", r"^PyUnstable_Object_EnableDeferredRefcount\("),
    ("_PyType_PreHeaderSize", "Include/internal/pycore_object.h", r"^_PyType_PreHeaderSize\(PyTypeObject"),
    ("_PyEval_ImportName", "Python/ceval.c", r"^_PyEval_ImportName\("),
    ("op_QUICKEN_RESUME", "Python/bytecodes.c", r"tier1 op\(_QUICKEN_RESUME,"),
    ("op_RESUME_CHECK", "Python/bytecodes.c", r"op\(_RESUME_CHECK,"),
    ("macro_RESUME_CHECK_JIT", "Python/bytecodes.c", r"macro\(RESUME_CHECK_JIT\) ="),
    ("op_CHECK_PERIODIC", "Python/bytecodes.c", r"op\(_CHECK_PERIODIC,"),
    ("op_SPECIALIZE_BINARY_OP", "Python/bytecodes.c", r"specializing op\(_SPECIALIZE_BINARY_OP,"),
    ("op_SPECIALIZE_CALL", "Python/bytecodes.c", r"specializing op\(_SPECIALIZE_CALL,"),
    ("op_GUARD_NOS_INT", "Python/bytecodes.c", r"op\(_GUARD_NOS_INT,"),
    ("macro_JUMP_BACKWARD", "Python/bytecodes.c", r"macro\(JUMP_BACKWARD\) ="),
    ("macro_JUMP_BACKWARD_JIT", "Python/bytecodes.c", r"macro\(JUMP_BACKWARD_JIT\) ="),
    ("op_LOAD_GLOBAL_MODULE", "Python/bytecodes.c", r"op\(_LOAD_GLOBAL_MODULE,"),
    ("op_GUARD_GLOBALS_VERSION", "Python/bytecodes.c", r"op\(_GUARD_GLOBALS_VERSION,"),
    ("family_FOR_ITER", "Python/bytecodes.c", r"family\(FOR_ITER,"),
    ("macro_YIELD_VALUE", "Python/bytecodes.c", r"macro\(YIELD_VALUE\) ="),
    ("macro_RETURN_VALUE", "Python/bytecodes.c", r"macro\(RETURN_VALUE\) ="),
    ("macro_STORE_FAST", "Python/bytecodes.c", r"macro\(STORE_FAST\) ="),
    ("inst_IMPORT_FROM", "Python/bytecodes.c", r"inst\(IMPORT_FROM,"),
    ("inst_RESUME_family", "Python/bytecodes.c", r"family\(RESUME, 1\)"),
    ("macro_RESUME", "Python/bytecodes.c", r"macro\(RESUME\) ="),
    ("op_JIT", "Python/bytecodes.c", r"tier1 op\(_JIT,"),
    ("inst_ENTER_EXECUTOR", "Python/bytecodes.c", r"tier1 inst\(ENTER_EXECUTOR,"),
    ("op_START_EXECUTOR", "Python/bytecodes.c", r"tier2 op\(_START_EXECUTOR,"),
    ("op_EXIT_TRACE", "Python/bytecodes.c", r"tier2 op\(_EXIT_TRACE,"),
    ("op_DEOPT", "Python/bytecodes.c", r"tier2 op\(_DEOPT,"),
    ("op_SPECIALIZE_LOAD_ATTR", "Python/bytecodes.c", r"specializing op\(_SPECIALIZE_LOAD_ATTR,"),
    ("macro_LOAD_ATTR", "Python/bytecodes.c", r"macro\(LOAD_ATTR\) ="),
    ("op_GUARD_TYPE_VERSION", "Python/bytecodes.c", r"op\(_GUARD_TYPE_VERSION,"),
    ("family_BINARY_OP", "Python/bytecodes.c", r"family\(BINARY_OP,"),
    ("family_CALL", "Python/bytecodes.c", r"family\(CALL,"),
    ("op_DO_CALL", "Python/bytecodes.c", r"op\(_DO_CALL,"),
    ("macro_CALL", "Python/bytecodes.c", r"macro\(CALL\) ="),
    ("op_RETURN_VALUE", "Python/bytecodes.c", r"op\(_RETURN_VALUE,"),
    ("inst_LOAD_FAST", "Python/bytecodes.c", r"pure inst\(LOAD_FAST,"),
    ("inst_LOAD_FAST_BORROW", "Python/bytecodes.c", r"pure inst \(LOAD_FAST_BORROW,"),
    ("op_YIELD_VALUE", "Python/bytecodes.c", r"op\(_YIELD_VALUE,"),
    ("macro_LOAD_GLOBAL", "Python/bytecodes.c", r"macro\(LOAD_GLOBAL\) ="),
    ("macro_STORE_SUBSCR", "Python/bytecodes.c", r"macro\(STORE_SUBSCR\) ="),
    ("macro_FOR_ITER", "Python/bytecodes.c", r"macro\(FOR_ITER\) ="),
    ("inst_IMPORT_NAME", "Python/bytecodes.c", r"inst\(IMPORT_NAME,"),
    ("op_SPECIALIZE_JUMP_BACKWARD", "Python/bytecodes.c", r"specializing tier1 op\(_SPECIALIZE_JUMP_BACKWARD,"),
    ("inst_LOAD_CONST", "Python/bytecodes.c", r"inst\(LOAD_CONST,"),
    ("struct_PyObject", "Include/object.h", r"^struct _object \{"),
    ("struct_PyVarObject", "Include/object.h", r"^struct PyVarObject \{"),
    ("struct_PyTypeObject", "Include/cpython/object.h", r"^struct _typeobject \{"),
    ("struct_PyCodeObject_macro", "Include/cpython/code.h", r"^#define _PyCode_DEF\(SIZE\)"),
    ("struct_PyInterpreterFrame", "Include/internal/pycore_interpframe_structs.h", r"^struct _PyInterpreterFrame \{"),
    ("struct_PyThreadState", "Include/cpython/pystate.h", r"^struct _ts \{"),
    ("struct_PyInterpreterState", "Include/internal/pycore_interp_structs.h", r"^struct _is \{"),
    ("struct_pyruntimestate", "Include/internal/pycore_runtime_structs.h", r"^struct pyruntimestate \{"),
    ("struct_gil_runtime_state", "Include/internal/pycore_gil.h", r"^struct _gil_runtime_state \{"),
    ("struct_gc_runtime_state", "Include/internal/pycore_interp_structs.h", r"^struct _gc_runtime_state \{"),
    ("struct_PyExecutorObject", "Include/internal/pycore_optimizer.h", r"^typedef struct _PyExecutorObject \{"),
    ("struct_pool_header", "Include/internal/pycore_obmalloc.h", r"^struct pool_header \{"),
    ("struct_arena_object", "Include/internal/pycore_obmalloc.h", r"^struct arena_object \{"),
    ("struct_dictkeysobject", "Include/internal/pycore_dict.h", r"^struct _dictkeysobject \{"),
    ("struct_PyLongObject", "Include/cpython/longintrepr.h", r"^struct _longobject \{"),
    ("struct_PyASCIIObject", "Include/cpython/unicodeobject.h", r"^typedef struct \{"),
    # 配置与 CLI
    ("usage_help", "Python/initconfig.c", r"^static const char usage_help\[\]"),
    ("usage_xoptions", "Python/initconfig.c", r"^static const char usage_xoptions\[\]"),
    ("usage_envvars", "Python/initconfig.c", r"^static const char usage_envvars\[\]"),
    ("config_parse_cmdline", "Python/initconfig.c", r"_PyOS_GetOpt_Init\(&getopt"),
    ("PyConfig_SPEC", "Python/initconfig.c", r"SPEC\(xoptions"),
]

def scan_symbols():
    out = {}
    for key, path, pat in SYMBOLS:
        try:
            out[key] = loc(path, pat)
        except ValueError:
            out[key] = None
    missing = [k for k, v in out.items() if not v]
    if missing:
        raise ValueError("unresolved symbols: " + ", ".join(missing))
    return out

# ---------------- 结构体字段 ----------------
def parse_struct_fields(path, start_line, end_pat=r"^\};|^\}"):
    ls = lines(path)
    fields = []
    depth = 0
    cond = []
    for i in range(start_line - 1, len(ls)):
        l = ls[i]
        stripped = l.strip()
        if i > start_line - 1 and re.match(end_pat, l):
            break
        if stripped.startswith("#if"):
            cond.append(stripped)
            continue
        if stripped.startswith("#else"):
            if cond:
                cond[-1] = "#else of " + cond[-1]
            continue
        if stripped.startswith("#endif"):
            if cond:
                cond.pop()
            continue
        depth += l.count("{") - l.count("}")
        # 字段行：类型 名字; 或 类型 名字[N]; 取行尾注释
        m = re.match(r"\s*(?:const\s+)?[A-Za-z_][\w\s\*]*?([A-Za-z_]\w*)\s*(\[[^\]]*\])?\s*;\s*(.*)$", l)
        if m and not stripped.startswith(("//", "/*", "*", "typedef", "return")) and depth >= 0:
            name = m.group(1)
            if name in ("struct", "union", "return", "else"):
                continue
            typ = l[: m.start(1)].strip()
            if not typ or typ.startswith("#"):
                continue
            comment = m.group(3)
            cm = re.search(r"/\*(.*?)\*/|//\s*(.*)$", comment)
            note = (cm.group(1) or cm.group(2) or "").strip() if cm else ""
            fields.append({
                "name": name + (m.group(2) or ""), "type": typ, "note": note,
                "line": i + 1, "cond": " | ".join(cond) if cond else "",
            })
    return fields

STRUCTS = [
    ("PyObject", "Include/object.h", "struct_PyObject", "每个 Python 对象的头：引用计数 + 类型指针。两种条件编译布局（GIL 版 / free-threading 版）都收录"),
    ("PyVarObject", "Include/object.h", "struct_PyVarObject", "变长对象头：PyObject + ob_size（list/tuple/str 的元素数）"),
    ("PyTypeObject", "Include/cpython/object.h", "struct_PyTypeObject", "类型对象：一切皆对象的『类』本体，tp_* 槽位就是方法表"),
    ("PyCodeObject", "Include/cpython/code.h", "struct_PyCodeObject_macro", "编译产物：字节码 + 常量表 + 名字表 + 自适应指令缓存都在这个宏里"),
    ("_PyInterpreterFrame", "Include/internal/pycore_interpframe_structs.h", "struct_PyInterpreterFrame", "3.11+ 内部帧：在数据栈上分配，不再堆分配 PyFrameObject"),
    ("PyThreadState", "Include/cpython/pystate.h", "struct_PyThreadState", "每 OS 线程一份：当前帧链、异常状态、递归深度、GIL 请求"),
    ("_gc_runtime_state", "Include/internal/pycore_interp_structs.h", "struct_gc_runtime_state", "GC 状态：分代链表 + 阈值 + 增量收集游标（GIL/free-threading 两种布局）"),
    ("_gil_runtime_state", "Include/internal/pycore_gil.h", "struct_gil_runtime_state", "GIL 本体：locked 标志 + 切换间隔 + 条件变量"),
    ("_PyExecutorObject", "Include/internal/pycore_optimizer.h", "struct_PyExecutorObject", "Tier 2 执行器：uop 线性 trace + 出口，JIT 的输入"),
    ("pool_header", "Include/internal/pycore_obmalloc.h", "struct_pool_header", "pymalloc 池头：4KB 池的空闲块链表"),
    ("arena_object", "Include/internal/pycore_obmalloc.h", "struct_arena_object", "pymalloc arena：1MB（64位）大块，管理 256 个池"),
    ("_dictkeysobject", "Include/internal/pycore_dict.h", "struct_dictkeysobject", "dict 共享键表：PEP 412 key-sharing 的核心"),
]

def scan_structs(symbols):
    out = []
    for name, path, key, desc in STRUCTS:
        start = int(symbols[key].rsplit(":", 1)[1])
        fields = parse_struct_fields(path, start + 1)
        if len(fields) < 2:
            raise ValueError(f"struct {name}: too few fields ({len(fields)})")
        out.append({"name": name, "path": path, "line": start, "desc": desc, "fields": fields})
    return out

# ---------------- opcode 表 ----------------
def scan_opcodes():
    out = []
    for i, l in enumerate(lines("Include/opcode_ids.h")):
        m = re.match(r"#define ([A-Z][A-Z0-9_]+)\s+(\d+)\s*$", l)
        if m:
            out.append({"name": m.group(1), "id": int(m.group(2)), "line": i + 1})
    # 哨兵剔除
    out = [o for o in out if not o["name"].endswith(("_COUNT",))]
    return out

# ---------------- bytecodes.c DSL ----------------
def scan_insts():
    ls = lines("Python/bytecodes.c")
    out = []
    cur_family = None
    family_spec = False
    for i, l in enumerate(ls):
        fm = re.match(r"\s*family\((\w+)", l)
        if fm:
            cur_family = fm.group(1)
            family_spec = False
        # specializing op(_SPECIALIZE_X, ...) 归属当前 family
        sm = re.match(r"\s*specializing op\((_\w+),\s*\(([^)]*)\)\)", l)
        if sm:
            family_spec = True
            out.append({"kind": "spec_op", "name": sm.group(1), "stack": sm.group(2).strip(), "family": cur_family or "", "line": i + 1, "specializing": True})
            continue
        # op(_X, (stack)) 普通微操作
        om = re.match(r"\s*op\((_\w+),\s*\(([^)]*)\)\)", l)
        if om:
            out.append({"kind": "op", "name": om.group(1), "stack": om.group(2).strip(), "family": cur_family or "", "line": i + 1, "specializing": False})
            continue
        # inst(NAME, (stack)) 完整指令
        im = re.match(r"\s*inst\((\w+),\s*\(([^)]*)\)\)", l)
        if im:
            out.append({"kind": "inst", "name": im.group(1), "stack": im.group(2).strip(), "family": cur_family or "", "line": i + 1, "specializing": False})
            continue
        # pseudo(NAME, (stack)) 伪指令
        pm = re.match(r"\s*pseudo\((\w+),\s*\(([^)]*)\)\)", l)
        if pm:
            out.append({"kind": "pseudo", "name": pm.group(1), "stack": pm.group(2).strip(), "family": "", "line": i + 1, "specializing": False})
            continue
        # macro(NAME) = ... 组合指令（可跨行，取首行）
        mm = re.match(r"\s*macro\((\w+)\)", l)
        if mm:
            out.append({"kind": "macro", "name": mm.group(1), "stack": "", "family": cur_family or "", "line": i + 1, "specializing": family_spec})
            continue
    # inst 若其 family 有 specializing op，标记之
    spec_families = {o["family"] for o in out if o["kind"] == "spec_op"}
    for o in out:
        if o["kind"] in ("inst", "macro") and o["family"] in spec_families:
            o["specializing"] = True
    return out

# ---------------- CLI / -X / env ----------------
def _strip_markup(s):
    return re.sub(r"#\w+\{([^{}]*)\}", r"\1", s)

def _collect_block(start_key, symbols, item_rx):
    ls = lines("Python/initconfig.c")
    start = int(symbols[start_key].rsplit(":", 1)[1])
    items = []
    cond = []
    cur = None
    for i in range(start, len(ls)):
        l = ls[i]
        if l.strip() == ";":
            break
        st = l.strip()
        if st.startswith("#if"):
            cond.append(st.replace("#ifdef ", "").replace("#if defined(", "").rstrip(")"))
            continue
        if st.startswith("#endif"):
            if cond:
                cond.pop()
            continue
        # 字符串行
        sm = re.match(r'"(.*)"', st)
        if not sm:
            continue
        text = sm.group(1).replace('\\n', '')
        m = re.match(item_rx, text)
        if m:
            if cur:
                items.append(cur)
            cur = {"raw": text, "line": i + 1, "cond": " | ".join(cond) if cond else ""}
        elif cur is not None:
            cur["raw"] += " " + text
    if cur:
        items.append(cur)
    return items

def scan_cli_options(symbols):
    items = _collect_block("usage_help", symbols, r"#(?:s|L)\{(-[\w?]+|--[\w-]+)\}")
    out = []
    for it in items:
        raw = it["raw"]
        m = re.match(r"#(?:s|L)\{(-[\w?]+|--[\w-]+)\}\s*(#b\{[^}]*\})?\s*:?\s*(.*)", raw)
        if not m:
            continue
        flag, arg, rest = m.groups()
        rest = _strip_markup(rest)
        env = re.search(r"\b(PYTHON[A-Z_]+)\b", raw)
        out.append({"flag": flag, "arg": (arg or "").replace("#b{", "").rstrip("}"), "help": rest.strip(), "env": env.group(1) if env else "", "line": it["line"], "cond": it["cond"]})
    return out

def scan_xoptions(symbols):
    items = _collect_block("usage_xoptions", symbols, r"#s\{-X\} #L\{([\w-]+)\}")
    out = []
    for it in items:
        raw = it["raw"]
        m = re.match(r"#s\{-X\} #L\{([\w-]+)\}(#b\{[^}]*\})?\s*:?\s*(.*)", raw)
        if not m:
            continue
        name, arg, rest = m.groups()
        env = re.search(r"#e\{(PYTHON[A-Z_]+)\}", raw)
        out.append({"name": name, "arg": (arg or "").replace("#b{", "").rstrip("}"), "help": _strip_markup(rest).strip(), "env": env.group(1) if env else "", "line": it["line"], "cond": it["cond"]})
    return out

def scan_env_vars(symbols):
    items = _collect_block("usage_envvars", symbols, r"#E\{(PYTHON[A-Z_0-9]+)\}")
    out = []
    for it in items:
        raw = it["raw"]
        m = re.match(r"#E\{(PYTHON[A-Z_0-9]+)\}\s*:?\s*(.*)", raw)
        if not m:
            continue
        name, rest = m.groups()
        out.append({"name": name, "help": _strip_markup(rest).strip(), "line": it["line"], "cond": it["cond"]})
    return out

def scan_config_specs():
    out = []
    for i, l in enumerate(lines("Python/initconfig.c")):
        m = re.match(r"\s*SPEC\((\w+),\s*(\w+),\s*(\w+)", l)
        if m:
            out.append({"name": m.group(1), "type": m.group(2), "visibility": m.group(3), "line": i + 1})
    return out

# ---------------- 常量 ----------------
CONSTANTS = [
    ("DEFAULT_INTERVAL", "Python/ceval_gil.c", r"^#define DEFAULT_INTERVAL\s+(\d+)", "GIL 默认切换间隔（微秒）= 5ms"),
    ("SMALL_REQUEST_THRESHOLD", "Include/internal/pycore_obmalloc.h", r"^#define SMALL_REQUEST_THRESHOLD\s+(\d+)", "pymalloc 接管的最大请求字节数"),
    ("ARENA_BITS", "Include/internal/pycore_obmalloc.h", r"^#define ARENA_BITS\s+(\d+)", "arena 大小位数"),
    ("POOL_BITS", "Include/internal/pycore_obmalloc.h", r"^#define POOL_BITS\s+(\d+)", "池大小位数"),
    ("NUM_GENERATIONS", "Include/internal/pycore_interp_structs.h", r"^#define NUM_GENERATIONS\s+(\d+)", "GC 分代数"),
    ("GC_THRESHOLD_GEN0", "Include/internal/pycore_interp_structs.h", r"\{ \.threshold = (\d+), \},", "GIL 版 gen0 阈值（GC_GENERATION_INIT 第一项）"),
    ("GC_THRESHOLD_GEN1", "Include/internal/pycore_interp_structs.h", r"\{ \.threshold = (\d+), \},", "GIL 版 gen1 阈值"),
    ("FT_YOUNG_THRESHOLD", "Python/gc_free_threading.c", r"gcstate->young\.threshold = (\d+);", "free-threading 版 young 阈值"),
    ("DATA_STACK_CHUNK_SIZE", "Include/cpython/pystate.h", r"#define _PY_DATA_STACK_CHUNK_SIZE \((\d+\*\d+)\)", "每线程数据栈 chunk 初始大小"),
    ("NSMALLPOSINTS", "Include/internal/pycore_runtime_structs.h", r"#define _PY_NSMALLPOSINTS\s+(\d+)", "小整数缓存正数个数"),
    ("NSMALLNEGINTS", "Include/internal/pycore_runtime_structs.h", r"#define _PY_NSMALLNEGINTS\s+(\d+)", "小整数缓存负数个数"),
    ("IMMORTAL_INITIAL_REFCNT", "Include/refcount.h", r"#define _Py_IMMORTAL_INITIAL_REFCNT \((.+?)\)$", "immortal 对象引用计数初值（64位分支）"),
    ("IMMORTAL_MINIMUM_REFCNT", "Include/refcount.h", r"#define _Py_IMMORTAL_MINIMUM_REFCNT \((.+?)\)$", "immortal 判定下限（64位分支）"),
    ("MAX_BACKOFF", "Include/internal/pycore_backoff.h", r"#define MAX_BACKOFF\s+(\d+)", "特化失败指数退避上限"),
    ("FITNESS_INITIAL", "Include/internal/pycore_uop.h", r"#define FITNESS_INITIAL\s+(\d+)", "tier2 trace 初始适应度预算"),
]

def scan_constants():
    out = []
    gen_hits = []
    for i, l in enumerate(lines("Include/internal/pycore_interp_structs.h")):
        m = re.search(r"\{ \.threshold = (\d+), \},", l)
        if m:
            gen_hits.append((i + 1, int(m.group(1))))
    for name, path, pat, desc in CONSTANTS:
        if name in ("GC_THRESHOLD_GEN0", "GC_THRESHOLD_GEN1"):
            idx = 0 if name.endswith("GEN0") else 1
            ln, val = gen_hits[idx]
            out.append({"name": name, "value": val, "path": path, "line": ln, "desc": desc})
            continue
        n = find_line(path, pat)
        if n is None:
            raise ValueError(f"constant not found: {name}")
        m = re.search(pat, lines(path)[n - 1])
        out.append({"name": name, "value": m.group(1), "path": path, "line": n, "desc": desc})
    # Python 层递归限制默认值
    n = find_line("Include/internal/pycore_ceval.h", r"#\s*define Py_DEFAULT_RECURSION_LIMIT\s+(\d+)")
    if n:
        m = re.search(r"(\d+)", lines("Include/internal/pycore_ceval.h")[n - 1])
        out.append({"name": "Py_DEFAULT_RECURSION_LIMIT", "value": m.group(1), "path": "Include/internal/pycore_ceval.h", "line": n, "desc": "sys.getrecursionlimit() 默认值"})
    return out

def main():
    meta = scan_meta()
    symbols = scan_symbols()
    facts = {
        "meta": meta,
        "symbols": symbols,
        "structs": scan_structs(symbols),
        "opcodes": scan_opcodes(),
        "insts": scan_insts(),
        "cliOptions": scan_cli_options(symbols),
        "xoptions": scan_xoptions(symbols),
        "envVars": scan_env_vars(symbols),
        "configSpecs": scan_config_specs(),
        "constants": scan_constants(),
    }
    facts["meta"].update({
        "symbolCount": len(symbols),
        "opcodeCount": len(facts["opcodes"]),
        "instCount": len(facts["insts"]),
        "cliCount": len(facts["cliOptions"]),
        "xoptionCount": len(facts["xoptions"]),
        "envCount": len(facts["envVars"]),
        "configCount": len(facts["configSpecs"]),
        "structCount": sum(len(s["fields"]) for s in facts["structs"]),
    })
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(facts, f, ensure_ascii=False, indent=1)
    print(f"OK -> {OUT}")
    print(f"  {meta['version']} {meta['commit']} · {meta['cFiles']} files / {meta['cLines']} lines")
    print(f"  symbols={len(symbols)} structs={len(facts['structs'])}({facts['meta']['structCount']} fields) opcodes={len(facts['opcodes'])} insts={len(facts['insts'])}")
    print(f"  cli={len(facts['cliOptions'])} xopts={len(facts['xoptions'])} env={len(facts['envVars'])} config={len(facts['configSpecs'])} constants={len(facts['constants'])}")

if __name__ == "__main__":
    main()