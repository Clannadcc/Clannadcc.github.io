#!/usr/bin/env python3
"""vLLM 课程事实扫描器：纯 AST/正则解析源码 → data/facts.json
不 import vllm（无 torch 环境），全部静态解析。
产出：meta / configParams / envVars / structs / symbols / metrics / routes / kernelLines
"""
import ast
import json
import os
import re
import subprocess
import sys

REPO = os.path.expanduser("~/git/vllm")
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "facts.json")


def rel(path):
    return os.path.relpath(path, REPO)


def read(path):
    with open(os.path.join(REPO, path), encoding="utf-8") as fh:
        return fh.read()


def parse(path):
    return ast.parse(read(path))


# ---------------------------------------------------------------- meta
def scan_meta():
    commit = subprocess.check_output(
        ["git", "-C", REPO, "log", "-1", "--format=%h %ad", "--date=short"],
        text=True).strip()
    py_files = [os.path.join(dp, f) for dp, _, fs in os.walk(os.path.join(REPO, "vllm"))
                for f in fs if f.endswith(".py")]
    py_lines = 0
    for f in py_files:
        try:
            py_lines += sum(1 for _ in open(f, encoding="utf-8", errors="ignore"))
        except OSError:
            pass
    cu_files = [os.path.join(dp, f) for dp, _, fs in os.walk(os.path.join(REPO, "csrc"))
                for f in fs if f.endswith((".cu", ".cpp", ".cuh", ".h"))]
    cu_lines = 0
    for f in cu_files:
        try:
            cu_lines += sum(1 for _ in open(f, encoding="utf-8", errors="ignore"))
        except OSError:
            pass
    return dict(commit=commit, pyFiles=len(py_files), pyLines=py_lines,
                cuFiles=len(cu_files), cuLines=cu_lines)


# ---------------------------------------------------------------- config dataclasses
CONFIG_FILES = [
    "vllm/config/model.py", "vllm/config/cache.py", "vllm/config/parallel.py",
    "vllm/config/scheduler.py", "vllm/config/compilation.py",
    "vllm/config/speculative.py", "vllm/config/offload.py",
    "vllm/config/attention.py", "vllm/config/observability.py",
    "vllm/config/load.py", "vllm/config/lora.py", "vllm/config/vllm.py",
    "vllm/config/kv_transfer.py", "vllm/config/structured_outputs.py",
    "vllm/config/multimodal.py", "vllm/config/profiler.py",
]

TARGET_CLASSES = {
    "ModelConfig", "CacheConfig", "ParallelConfig", "SchedulerConfig",
    "CompilationConfig", "SpeculativeConfig", "UVAOffloadConfig",
    "AttentionConfig", "ObservabilityConfig", "LoadConfig", "LoRAConfig",
    "KVTransferConfig", "StructuredOutputsConfig", "MultiModalConfig",
    "ProfilerConfig",
}


def literal_default(node):
    """把默认值 AST 节点转成可读字符串；转不了返回 None。"""
    if node is None:
        return None
    try:
        v = ast.literal_eval(node)
        return json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
    except Exception:
        pass
    # Field(default=..., default_factory=...)
    if isinstance(node, ast.Call):
        fn = node.func
        name = getattr(fn, "id", getattr(fn, "attr", ""))
        if name == "Field":
            for kw in node.keywords:
                if kw.arg == "default":
                    return literal_default(kw.value)
                if kw.arg == "default_factory":
                    return f"factory:{ast.unparse(kw.value)}"
            return "(Field 无显式 default)"
        return ast.unparse(node)
    if isinstance(node, ast.Attribute):
        return ast.unparse(node)
    return ast.unparse(node)


def field_doc(class_node, field_name, field_lineno):
    """dataclass 字段 docstring：字段定义后紧跟的字符串表达式（PEP 258 风格）。"""
    body = class_node.body
    for i, stmt in enumerate(body):
        if isinstance(stmt, ast.AnnAssign) and getattr(stmt.target, "id", "") == field_name:
            if i + 1 < len(body):
                nxt = body[i + 1]
                if isinstance(nxt, ast.Expr) and isinstance(nxt.value, ast.Constant) \
                        and isinstance(nxt.value.value, str):
                    return " ".join(nxt.value.value.split())
    return ""


def scan_config():
    params = []
    for path in CONFIG_FILES:
        tree = parse(path)
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef) or node.name not in TARGET_CLASSES:
                continue
            for stmt in node.body:
                if not isinstance(stmt, ast.AnnAssign):
                    continue
                name = getattr(stmt.target, "id", None)
                if not name or name.startswith("_"):
                    continue
                typ = ast.unparse(stmt.annotation)
                default = literal_default(stmt.value)
                doc = field_doc(node, name, stmt.lineno)
                params.append(dict(
                    name=name, cls=node.name, type=typ, default=default,
                    doc=doc[:600], loc=f"{path}:{stmt.lineno}"))
    return params


# ---------------------------------------------------------------- constants (DEFAULT_*)
def scan_constants():
    out = []
    pat = re.compile(r"^(DEFAULT_[A-Z_]+|[A-Z_]*BLOCK_SIZE[A-Z_]*)\s*(?::[^=]+)?=\s*(.+)$")
    for path in ["vllm/config/cache.py", "vllm/config/scheduler.py",
                 "vllm/config/compilation.py", "vllm/config/vllm.py",
                 "vllm/config/model.py", "vllm/config/parallel.py"]:
        for i, line in enumerate(read(path).splitlines(), 1):
            m = pat.match(line.strip())
            if m and "def " not in line:
                out.append(dict(name=m.group(1), value=m.group(2).strip(),
                                loc=f"{path}:{i}"))
    return out


# ---------------------------------------------------------------- envs.py
def scan_envs():
    """解析 environment_variables dict 里的 lambda: os.getenv(...)"""
    src = read("vllm/envs.py")
    tree = ast.parse(src)
    envs = []
    for node in ast.walk(tree):
        if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", "") == "environment_variables":
            dic = node.value
            if not isinstance(dic, ast.Dict):
                continue
            for k, v in zip(dic.keys, dic.values):
                if not isinstance(k, ast.Constant):
                    continue
                name = k.value
                default, expr = None, ast.unparse(v)
                # lambda: os.getenv("NAME", default) 或 lambda: bool(int(os.getenv(...)))
                for call in ast.walk(v):
                    if isinstance(call, ast.Call):
                        fn = ast.unparse(call.func)
                        if fn.endswith("os.getenv") or fn.endswith("os.environ.get"):
                            if len(call.args) >= 2:
                                default = literal_default(call.args[1])
                            elif len(call.args) == 1:
                                default = "None"
                            break
                envs.append(dict(name=name, default=default, expr=expr[:200],
                                 loc=f"vllm/envs.py:{k.lineno}"))
    return envs


# ---------------------------------------------------------------- structs (AST fields)
STRUCT_TARGETS = [
    ("vllm/v1/core/kv_cache_utils.py", "KVCacheBlock"),
    ("vllm/v1/engine/__init__.py", "EngineCoreRequest"),
    ("vllm/v1/engine/__init__.py", "EngineCoreOutputs"),
    ("vllm/v1/core/sched/output.py", "NewRequestData"),
    ("vllm/v1/core/sched/output.py", "CachedRequestData"),
    ("vllm/v1/core/sched/output.py", "SchedulerOutput"),
    ("vllm/v1/request.py", "Request"),
    ("vllm/v1/outputs.py", "ModelRunnerOutput"),
]


def scan_structs():
    structs = []
    for path, cls_name in STRUCT_TARGETS:
        try:
            tree = parse(path)
        except FileNotFoundError:
            structs.append(dict(cls=cls_name, loc=path, error="文件不存在", fields=[]))
            continue
        found = False
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == cls_name:
                found = True
                fields = []
                for stmt in node.body:
                    if isinstance(stmt, ast.AnnAssign):
                        name = getattr(stmt.target, "id", None)
                        if not name or name.startswith("_"):
                            continue
                        fields.append(dict(
                            name=name, type=ast.unparse(stmt.annotation)[:120],
                            default=literal_default(stmt.value),
                            doc=field_doc(node, name, stmt.lineno)[:300],
                            line=stmt.lineno))
                # 普通类（非 dataclass）：从 __init__ 签名提取字段
                if not fields:
                    for stmt in node.body:
                        if isinstance(stmt, ast.FunctionDef) and stmt.name == "__init__":
                            args = stmt.args
                            pos = args.posonlyargs + args.args
                            defaults = [None] * (len(pos) - len(args.defaults)) + list(args.defaults)
                            for a, dv in zip(pos, defaults):
                                if a.arg == "self":
                                    continue
                                fields.append(dict(
                                    name=a.arg,
                                    type=ast.unparse(a.annotation)[:120] if a.annotation else "",
                                    default=literal_default(dv),
                                    doc="(来自 __init__ 签名)", line=a.lineno))
                            break
                docstring = ast.get_docstring(node) or ""
                structs.append(dict(cls=cls_name, loc=f"{path}:{node.lineno}",
                                    doc=" ".join(docstring.split())[:400], fields=fields))
                break
        if not found:
            structs.append(dict(cls=cls_name, loc=path, error="类未找到", fields=[]))
    return structs


# ---------------------------------------------------------------- symbols (def/class line map)
SYMBOL_TARGETS = {
    "vllm/entrypoints/cli/serve.py": ["ServeSubcommand"],
    "vllm/entrypoints/launchers/api_server/entry.py": ["run_server", "build_async_engine_client", "run_server_worker"],
    "vllm/entrypoints/openai/chat_completion/serving.py": ["OpenAIServingChat", "create_chat_completion"],
    "vllm/v1/engine/async_llm.py": ["AsyncLLM", "add_request", "generate", "output_handler"],
    "vllm/v1/engine/input_processor.py": ["InputProcessor", "process_inputs"],
    "vllm/v1/engine/output_processor.py": ["OutputProcessor", "process_outputs"],
    "vllm/v1/engine/core_client.py": ["InprocClient", "SyncMPClient", "AsyncMPClient", "MPClient"],
    "vllm/v1/engine/core.py": ["EngineCore", "EngineCoreProc", "run_engine_core", "run_busy_loop", "step", "process_input_sockets", "process_output_sockets", "DPEngineCoreProc"],
    "vllm/v1/engine/utils.py": ["CoreEngineProcManager", "launch_core_engines"],
    "vllm/v1/core/sched/scheduler.py": ["Scheduler", "schedule", "update_from_output", "_preempt_request"],
    "vllm/v1/core/sched/request_queue.py": ["FCFSRequestQueue", "PriorityRequestQueue"],
    "vllm/v1/core/sched/async_scheduler.py": ["AsyncScheduler"],
    "vllm/v1/core/kv_cache_manager.py": ["KVCacheManager", "get_computed_blocks", "allocate_slots"],
    "vllm/v1/core/block_pool.py": ["BlockPool", "get_new_blocks", "touch", "free_blocks", "cache_full_blocks"],
    "vllm/v1/core/kv_cache_utils.py": ["FreeKVCacheBlockQueue", "hash_block_tokens"],
    "vllm/v1/core/kv_cache_coordinator.py": ["KVCacheCoordinator", "HybridKVCacheCoordinator", "get_kv_cache_coordinator"],
    "vllm/v1/core/single_type_kv_cache_manager.py": ["FullAttentionManager", "SlidingWindowManager", "MambaManager"],
    "vllm/v1/executor/abstract.py": ["Executor", "get_class", "collective_rpc"],
    "vllm/v1/executor/uniproc_executor.py": ["UniProcExecutor"],
    "vllm/v1/executor/multiproc_executor.py": ["MultiprocExecutor", "WorkerProc", "make_worker_process", "worker_busy_loop"],
    "vllm/distributed/device_communicators/shm_broadcast.py": ["ShmRingBuffer", "MessageQueue"],
    "vllm/v1/worker/gpu_worker.py": ["Worker", "determine_available_memory", "execute_model", "initialize_from_config"],
    "vllm/v1/worker/gpu/model_runner.py": ["GPUModelRunner", "execute_model", "sample_tokens", "prepare_inputs", "capture_model"],
    "vllm/v1/worker/gpu/block_table.py": ["BlockTables", "compute_slot_mappings", "gather_block_tables"],
    "vllm/v1/worker/gpu/cudagraph_utils.py": ["CudaGraphManager", "capture", "dispatch", "run_fullgraph"],
    "vllm/v1/worker/gpu/sample/sampler.py": ["Sampler"],
    "vllm/v1/attention/backends/flash_attn.py": ["FlashAttentionImpl", "forward"],
    "vllm/platforms/cuda.py": ["get_attn_backend_cls"],
    "vllm/compilation/backends.py": ["VllmBackend", "split_graph"],
    "vllm/compilation/wrapper.py": ["TorchCompileWithNoGuardsWrapper"],
    "vllm/engine/arg_utils.py": ["EngineArgs", "add_cli_args", "get_kwargs", "create_engine_config"],
    "vllm/v1/metrics/loggers.py": ["PrometheusStatLogger", "StatLoggerBase", "LoggingStatLogger"],
    "vllm/v1/kv_offload/base.py": ["OffloadingManager", "OffloadingWorker"],
    "vllm/v1/kv_offload/cpu/manager.py": ["CPUOffloadingManager"],
    "vllm/v1/worker/gpu/spec_decode/ngram/speculator.py": ["_ngram_scan_kernel"],
    "vllm/v1/worker/gpu/spec_decode/rejection_sampler.py": ["RejectionSampler"],
}


def scan_symbols():
    syms = {}
    for path, names in SYMBOL_TARGETS.items():
        try:
            tree = parse(path)
        except FileNotFoundError:
            for n in names:
                syms[f"{path}:{n}"] = None
            continue
        found = {}

        def walk(node, prefix=""):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    key = child.name
                    if key not in found:  # 顶层优先，先序遍历
                        found[key] = child.lineno
                    walk(child, prefix + child.name + ".")
        walk(tree)
        for n in names:
            line = found.get(n)
            syms[f"{path}:{n}"] = f"{path}:{line}" if line else None
    return syms


# ---------------------------------------------------------------- metrics / routes / kernel
def scan_metrics():
    src = read("vllm/v1/metrics/loggers.py")
    out = []
    pat = re.compile(r'name\s*=\s*"(vllm:[a-z_0-9]+)"')
    for i, line in enumerate(src.splitlines(), 1):
        m = pat.search(line)
        if m:
            out.append(dict(name=m.group(1), loc=f"vllm/v1/metrics/loggers.py:{i}"))
    # 去重保序
    seen, uniq = set(), []
    for m in out:
        if m["name"] not in seen:
            seen.add(m["name"])
            uniq.append(m)
    return uniq


def scan_routes():
    out = []
    pat = re.compile(r'@router\.(get|post|put|delete)\(\s*"([^"]+)"')
    for dp, _, fs in os.walk(os.path.join(REPO, "vllm/entrypoints")):
        for f in fs:
            if not f.endswith(".py"):
                continue
            p = os.path.join(dp, f)
            for i, line in enumerate(open(p, encoding="utf-8"), 1):
                m = pat.search(line)
                if m:
                    out.append(dict(method=m.group(1).upper(), path=m.group(2),
                                    loc=f"{rel(p)}:{i}"))
    return out


def scan_kernel():
    """ROCm paged attention kernel 的关键寻址行（regex 定位真实行号）"""
    path = "csrc/rocm/attention_kernels.cuh"
    out = []
    pats = [
        (r"const int\* block_table = block_tables", "取本序列的 block table 行"),
        (r"physical_block_number\s*=", "逻辑块号→物理块号（查表）"),
        (r"block_idx\s*=.*token_idx\s*/\s*BLOCK_SIZE", "token 位置→逻辑块号"),
        (r"k_ptr\s*=\s*k_cache\s*\+\s*physical_block_number", "物理块基址计算"),
        (r"physical_block_offset\s*=", "块内偏移"),
    ]
    for i, line in enumerate(read(path).splitlines(), 1):
        for pat, what in pats:
            if re.search(pat, line):
                out.append(dict(code=line.strip()[:160], what=what, loc=f"{path}:{i}"))
    return out


def main():
    facts = dict(
        meta=scan_meta(),
        configParams=scan_config(),
        constants=scan_constants(),
        envVars=scan_envs(),
        structs=scan_structs(),
        symbols=scan_symbols(),
        metrics=scan_metrics(),
        routes=scan_routes(),
        kernelLines=scan_kernel(),
    )
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(facts, fh, ensure_ascii=False, indent=1)
    print(f"facts.json written: {len(facts['configParams'])} config params, "
          f"{len(facts['envVars'])} env vars, {len(facts['structs'])} structs, "
          f"{sum(1 for v in facts['symbols'].values() if v)} symbols resolved, "
          f"{len(facts['metrics'])} metrics, {len(facts['routes'])} routes, "
          f"{len(facts['kernelLines'])} kernel lines")
    missing = [k for k, v in facts["symbols"].items() if not v]
    if missing:
        print("UNRESOLVED SYMBOLS:", *missing, sep="\n  ")


if __name__ == "__main__":
    main()