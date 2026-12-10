#!/usr/bin/env python3
"""扫描 SGLang v1.0.0 仓库，产出 data/facts.json。
- server_args 字段（arg_groups/fields/*.py 的 A[T, help]/A[T, Arg(...)] 声明，ast 解析）
- REMOVED_FLAGS（v1.0.0 移除参数表）
- attention backend 注册表（attention_registry.py 装饰器）
- ForwardMode / 调度策略 choices / 投机算法等枚举
- 关键符号（def/class 行号）与结构体字段（Req/ReqKvInfo/TreeNode/ForwardBatch/ServerArgs...）
- HTTP 路由表（http_server.py @app.xxx 装饰器）
所有行号来自真实文件，不手抄。"""
import ast
import json
import os
import re

HOME = os.path.expanduser("~")
REPO = os.path.join(HOME, "git/sglang-tar")
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "facts.json")


def lines_of(path):
    with open(os.path.join(REPO, path), encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def text_of(path):
    with open(os.path.join(REPO, path), encoding="utf-8", errors="replace") as f:
        return f.read()


# ---------------- server_args 字段（ast） ----------------
def _const_str(node):
    """把 ast 节点还原成字符串（支持 Str / BinOp(+) / JoinedStr 里的常量部分）。"""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        l, r = _const_str(node.left), _const_str(node.right)
        if l is not None and r is not None:
            return l + r
    if isinstance(node, ast.JoinedStr):
        parts = []
        for v in node.values:
            if isinstance(v, ast.Constant):
                parts.append(str(v.value))
            else:
                parts.append("{…}")
        return "".join(parts)
    return None


def _default_repr(node):
    if node is None:
        return "(required)"
    if isinstance(node, ast.Constant):
        return repr(node.value) if isinstance(node.value, str) else str(node.value)
    try:
        return ast.unparse(node)
    except Exception:
        return "(expr)"


def scan_arg_fields():
    """arg_groups/fields/*.py：name: A[T, "help"|Arg(...)] = default"""
    base = "python/sglang/srt/arg_groups/fields"
    out = []
    for fn in sorted(os.listdir(os.path.join(REPO, base))):
        if not fn.endswith(".py") or fn == "__init__.py":
            continue
        path = f"{base}/{fn}"
        src = text_of(path)
        tree = ast.parse(src)
        ns = fn[:-3]
        for cls in ast.walk(tree):
            if not isinstance(cls, ast.ClassDef):
                continue
            # namespace 名从 _NS_PATH 取
            for stmt in cls.body:
                if isinstance(stmt, ast.Assign) and any(
                    isinstance(t, ast.Name) and t.id == "_NS_PATH" for t in stmt.targets
                ):
                    v = _const_str(stmt.value)
                    if v:
                        ns = v
            for stmt in cls.body:
                if not isinstance(stmt, ast.AnnAssign) or not isinstance(stmt.target, ast.Name):
                    continue
                name = stmt.target.id
                ann = stmt.annotation
                bare = not (isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name) and ann.value.id == "A")
                if bare:
                    # 裸注解字段（如 reasoning_parser: Optional[str] = None）：CLI 在 server_args.add_cli_args 手动注册
                    out.append({
                        "n": name, "flag": "--" + name.replace("_", "-"), "ns": ns,
                        "type": ast.unparse(ann), "default": _default_repr(stmt.value),
                        "help": "(CLI registered manually in server_args.add_cli_args)",
                        "choices": None, "aliases": [], "no_cli": False,
                        "internal": name.startswith("_"),
                        "loc": f"{path}:{stmt.lineno}",
                    })
                    continue
                # A[T, meta]：slice 是 Tuple
                sl = ann.slice
                if not isinstance(sl, ast.Tuple) or len(sl.elts) < 2:
                    continue
                typ = ast.unparse(sl.elts[0])
                meta = sl.elts[1]
                help_txt, choices, aliases, no_cli = "", None, [], False
                # Literal["a","b"] 类型本身就是 choices
                if isinstance(sl.elts[0], ast.Subscript) and isinstance(sl.elts[0].value, ast.Name) and sl.elts[0].value.id == "Literal":
                    el = sl.elts[0].slice
                    elts = el.elts if isinstance(el, ast.Tuple) else [el]
                    choices = [_const_str(e) for e in elts]
                s = _const_str(meta)
                if s is not None:
                    help_txt = s
                elif isinstance(meta, ast.Call) and isinstance(meta.func, ast.Name) and meta.func.id == "Arg":
                    for kw in meta.keywords:
                        if kw.arg == "help":
                            help_txt = _const_str(kw.value) or "(dynamic help)"
                        elif kw.arg == "choices":
                            if isinstance(kw.value, ast.List):
                                choices = [_const_str(e) for e in kw.value.elts]
                            elif isinstance(kw.value, ast.Name):
                                choices = [f"<{kw.value.id}>"]
                        elif kw.arg == "aliases":
                            if isinstance(kw.value, ast.List):
                                aliases = [_const_str(e) for e in kw.value.elts]
                        elif kw.arg == "no_cli":
                            no_cli = isinstance(kw.value, ast.Constant) and kw.value.value is True
                out.append({
                    "n": name, "flag": "--" + name.replace("_", "-"), "ns": ns,
                    "type": typ, "default": _default_repr(stmt.value),
                    "help": help_txt.strip(), "choices": choices, "aliases": aliases,
                    "no_cli": no_cli, "internal": name.startswith("_"),
                    "loc": f"{path}:{stmt.lineno}",
                })
    if len(out) < 300:
        raise ValueError(f"arg fields too few: {len(out)}")
    return out


def scan_removed_flags():
    src = text_of("python/sglang/srt/server_args.py")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "REMOVED_FLAGS" for t in node.targets
        ):
            out = []
            for k, v in zip(node.value.keys, node.value.values):
                out.append({"flag": _const_str(k), "note": _const_str(v),
                            "loc": f"python/sglang/srt/server_args.py:{k.lineno}"})
            return out
    raise KeyError("REMOVED_FLAGS not found")


# ---------------- attention backend 注册表 ----------------
def scan_attn_backends():
    path = "python/sglang/srt/layers/attention/attention_registry.py"
    out = []
    for i, ln in enumerate(lines_of(path), 1):
        m = re.match(r'^@register_attention_backend\("([\w\-]+)"\)', ln)
        if m:
            out.append({"name": m.group(1), "loc": f"{path}:{i}"})
    if len(out) < 8:
        raise ValueError(f"attn backends too few: {len(out)}")
    return out


# ---------------- ForwardMode 枚举 ----------------
def scan_forward_modes():
    path = "python/sglang/srt/model_executor/forward_mode.py"
    out = []
    comment = []
    for i, ln in enumerate(lines_of(path), 1):
        s = ln.strip()
        if s.startswith("#"):
            comment.append(s.lstrip("# ").strip())
        m = re.match(r"^(\w+) = auto\(\)", s)
        if m:
            out.append({"name": m.group(1), "comment": " ".join(comment), "loc": f"{path}:{i}"})
            comment = []
        elif s and not s.startswith("#"):
            comment = []
    if len(out) < 6:
        raise ValueError("forward modes too few")
    return out


# ---------------- HTTP 路由 ----------------
def scan_routes():
    path = "python/sglang/srt/entrypoints/http_server.py"
    out = []
    lines = lines_of(path)
    for i, ln in enumerate(lines, 1):
        m = re.match(r'^@app\.(get|post|put|delete|api_route)\(\s*"([^"]+)"', ln)
        method, rpath = (m.group(1), m.group(2)) if m else (None, None)
        if not m:
            # 多行装饰器：@app.api_route(\n    "/generate",
            mm = re.match(r'^@app\.(get|post|put|delete|api_route)\(\s*$', ln)
            if mm:
                for j in range(i, min(i + 3, len(lines))):
                    pm = re.match(r'^\s*"([^"]+)"', lines[j])
                    if pm:
                        method, rpath = mm.group(1), pm.group(1)
                        break
        if method and rpath:
            # 向下找函数名
            fn = ""
            for j in range(i, min(i + 8, len(lines))):
                fm = re.match(r"^(?:async )?def (\w+)", lines[j])
                if fm:
                    fn = fm.group(1)
                    break
            out.append({"method": method.upper(), "path": rpath, "fn": fn,
                        "loc": f"{path}:{i}"})
    if len(out) < 25:
        raise ValueError(f"routes too few: {len(out)}")
    return out


# ---------------- 符号扫描 ----------------
SYMS = {
    # 请求链路
    "python/sglang/srt/entrypoints/engine.py": [
        "_launch_subprocesses", "_launch_scheduler_processes", "_launch_detokenizer_subprocesses", "async_generate", "generate", "shutdown", "init_tokenizer_manager",
    ],
    "python/sglang/srt/entrypoints/http_server.py": [
        "launch_server", "generate_request", "health_generate", "flush_cache", "get_server_info", "openai_v1_chat_completions", "openai_v1_completions",
    ],
    "python/sglang/srt/managers/tokenizer_manager.py": [
        "generate_request", "_send_one_request", "handle_loop", "_handle_batch_output", "_init_req_state", "_tokenize_one_request",
        "_dispatch_to_scheduler", "_wait_one_response",
    ],
    "python/sglang/srt/managers/scheduler.py": [
        "event_loop_normal", "event_loop_overlap", "process_input_requests",
        "handle_generate_request", "get_next_batch_to_run", "get_new_batch_prefill",
        "update_running_batch", "run_batch", "process_batch_result", "run_scheduler_process",
        "ingest_requests", "_handle_generate_request", "init_soft_watchdog",
    ],
    "python/sglang/srt/managers/scheduler_components/request_receiver.py": ["recv_requests"],
    "python/sglang/srt/managers/scheduler_components/batch_result_processor.py": [
        "process_batch_result_prefill", "process_batch_result_decode",
    ],
    "python/sglang/srt/managers/schedule_batch.py": [
        "init_next_round_input", "prepare_for_extend", "prepare_for_decode", "filter_batch", "merge_batch", "retract_decode", "check_decode_mem",
    ],
    "python/sglang/srt/managers/schedule_policy.py": [
        "calc_priority", "add_one_req", "add_chunked_req", "_compute_prefix_matches", "_sort_by_longest_prefix",
    ],
    "python/sglang/srt/managers/detokenizer_manager.py": [
        "event_loop", "trim_matched_stop", "handle_batch_token_id_out", "run_detokenizer_process",
    ],
    # 缓存与显存
    "python/sglang/srt/mem_cache/radix_cache.py": [
        "match_prefix", "insert", "evict", "checkpoint", "inc_lock_ref", "dec_lock_ref", "pretty_print", "total_size", "evictable_size", "protected_size", "_split_node", "_match_prefix_helper", "_insert_helper", "_delete_leaf",
    ],
    "python/sglang/srt/mem_cache/memory_pool.py": [
        "alloc", "free", "get_key_buffer", "get_value_buffer", "set_kv_buffer", "available_size",
    ],
    "python/sglang/srt/mem_cache/allocator/paged.py": ["alloc"],
    "python/sglang/srt/mem_cache/common.py": ["match_kv_cache"],
    "python/sglang/srt/arg_groups/speculative_hook.py": ["_auto_choose_speculative_params", "handle_speculative_decoding"],
    "python/sglang/srt/arg_groups/overrides.py": ["_page_size_default"],
    "python/sglang/srt/managers/incremental_detokenize.py": ["build_detokenize_header"],
    "python/sglang/srt/layers/attention/flashattention_backend.py": ["init_forward_metadata", "forward_extend", "forward_decode"],
    "python/sglang/srt/model_executor/runner/eager_runner.py": ["execute", "_execute_decode", "_execute_extend"],
    # 执行引擎
    "python/sglang/srt/model_executor/model_runner.py": [
        "initialize", "load_model", "init_attention_backends", "init_cuda_graphs", "forward", "_forward_raw",
        "alloc_memory_pool",
    ],
    "python/sglang/srt/model_executor/forward_batch_info.py": [
        "init_new", "prepare_for_decode",
    ],
    "python/sglang/srt/layers/sampler.py": ["forward"],
    "python/sglang/srt/mem_cache/kv_cache_configurator.py": [
        "configure", "_profile_available_bytes", "_apply_token_constraints", "resolve_max_num_reqs", "_init_pools",
    ],
    "python/sglang/srt/mem_cache/registry.py": [
        "default_radix_cache_factory", "create_unified_radix_cache", "register_radix_cache_backend",
    ],
    "python/sglang/srt/mem_cache/unified_radix_cache.py": [
        "match_prefix", "insert", "evict", "checkpoint", "checkpoint_into_tree",
    ],
    "python/sglang/srt/arg_groups/memory_hook.py": ["handle_gpu_memory_settings", "adjust_mem_fraction_for_vlm"],
    "python/sglang/srt/arg_groups/model_override_base.py": ["get_default_attn_backend"],
    "python/sglang/srt/arg_groups/cuda_graph_hook.py": ["generate_decode_cuda_graph_batch_sizes"],
    "python/sglang/srt/arg_groups/pipeline.py": ["run_resolution_pipeline"],
    "python/sglang/srt/model_executor/runner/decode_cuda_graph_runner.py": ["can_run_graph", "capture", "execute"],
    "python/sglang/srt/model_executor/runner_backend/full_cuda_graph_backend.py": ["replay"],
    "python/sglang/srt/managers/tp_worker.py": ["forward_batch_generation", "init_attention_backends", "init_cuda_graphs"],
    "python/sglang/srt/speculative/eagle_worker_common.py": ["run_eagle_verify"],
    "python/sglang/srt/batch_overlap/two_batch_overlap.py": ["compute_split_seq_index"],
    "python/sglang/srt/sampling/sampling_batch_info.py": ["from_schedule_batch"],
    "python/sglang/srt/distributed/parallel_state.py": ["initialize_model_parallel", "init_distributed_environment"],
    "python/sglang/srt/compilation/compile.py": ["install_torch_compiled"],
    "python/sglang/srt/model_executor/model_runner_components/cuda_graph_setup.py": ["capture_cuda_graphs"],
    "python/sglang/srt/model_executor/model_runner_components/attention_backend_setup.py": [
        "build_attention_backends", "resolve_attention_backend_strs",
    ],
    "python/sglang/srt/speculative/eagle_worker_v2.py": ["draft", "verify", "draft_extend"],
    "python/sglang/srt/managers/overlap_utils.py": ["publish", "resolve_seq_lens_cpu"],
    "python/sglang/srt/entrypoints/server_utils.py": ["add_prometheus_middleware"],
    "python/sglang/srt/managers/scheduler_components/invariant_checker.py": ["create_scheduler_watchdog"],
    "python/sglang/srt/managers/scheduler_components/output_streamer.py": ["stream_output"],
    "python/sglang/srt/sampling/sampling_batch_info.py": ["from_schedule_batch"],
    "python/sglang/srt/entrypoints/openai/serving_chat.py": ["handle_request"],

}


# 同名符号取指定行（抽象基类与实现同名的情况）
SYMS_LINE_OVERRIDE = {
    "forward_batch_generation": ("python/sglang/srt/managers/tp_worker.py", 624),
    "logits_forward": ("python/sglang/srt/layers/logits_processor.py", 657),
    "hybrid_forward_decode": ("python/sglang/srt/layers/attention/hybrid_attn_backend.py", 202),
}


def scan_symbols():
    out = {}
    for path, names in SYMS.items():
        if not names:
            continue
        full = os.path.join(REPO, path)
        if not os.path.exists(full):
            raise FileNotFoundError(path)
        lines = lines_of(path)
        pats = {n: re.compile(rf"^\s*(?:async )?def {re.escape(n)}\(") for n in names}
        for i, ln in enumerate(lines, 1):
            for n, p in pats.items():
                if n in out:
                    continue
                if p.match(ln):
                    out[n] = {"loc": f"{path}:{i}"}
        missing = [n for n in names if n not in out]
        if missing:
            raise KeyError(f"{path} missing symbols: {missing}")
    for n, (path, line) in SYMS_LINE_OVERRIDE.items():
        real = {"logits_forward": "forward", "hybrid_forward_decode": "forward_decode"}.get(n, n)
        if n in out or n in ("logits_forward", "hybrid_forward_decode"):
            ln = lines_of(path)[line - 1]
            if real not in ln:
                raise ValueError(f"override {n} {path}:{line} lacks name: {ln!r}")
            out[n] = {"loc": f"{path}:{line}"}
    return out


# ---------------- 类与结构体 ----------------
CLASSES = [
    ("python/sglang/srt/managers/schedule_batch.py", "Req"),
    ("python/sglang/srt/managers/schedule_batch.py", "ReqKvInfo"),
    ("python/sglang/srt/managers/schedule_batch.py", "ScheduleBatch"),
    ("python/sglang/srt/mem_cache/radix_cache.py", "TreeNode"),
    ("python/sglang/srt/mem_cache/radix_cache.py", "RadixCache"),
    ("python/sglang/srt/mem_cache/radix_cache.py", "RadixKey"),
    ("python/sglang/srt/model_executor/forward_batch_info.py", "ForwardBatch"),
    ("python/sglang/srt/model_executor/forward_mode.py", "ForwardMode"),
    ("python/sglang/srt/managers/schedule_policy.py", "PrefillAdder"),
    ("python/sglang/srt/managers/schedule_policy.py", "SchedulePolicy"),
    ("python/sglang/srt/managers/io_struct.py", "TokenizedGenerateReqInput"),
    ("python/sglang/srt/managers/io_struct.py", "BatchTokenIDOutput"),
    ("python/sglang/srt/managers/io_struct.py", "BatchStrOutput"),
    ("python/sglang/srt/managers/tokenizer_manager.py", "TokenizerManager"),
    ("python/sglang/srt/managers/scheduler.py", "Scheduler"),
    ("python/sglang/srt/model_executor/model_runner.py", "ModelRunner"),
    ("python/sglang/srt/mem_cache/memory_pool.py", "ReqToTokenPool"),
    ("python/sglang/srt/mem_cache/memory_pool.py", "MHATokenToKVPool"),
    ("python/sglang/srt/mem_cache/memory_pool.py", "MLATokenToKVPool"),
    ("python/sglang/srt/mem_cache/unified_radix_cache.py", "UnifiedRadixCache"),
    ("python/sglang/srt/managers/overlap_utils.py", "FutureMap"),
    ("python/sglang/srt/layers/sampler.py", "Sampler"),
    ("python/sglang/srt/speculative/eagle_worker_v2.py", "EAGLEWorkerV2"),
    ("python/sglang/srt/server_args.py", "PortArgs"),
    ("python/sglang/srt/managers/schedule_policy.py", "CacheAwarePolicy"),
    ("python/sglang/srt/managers/schedule_policy.py", "CacheAgnosticPolicy"),
    ("python/sglang/srt/sampling/sampling_batch_info.py", "SamplingBatchInfo"),
    ("python/sglang/srt/model_executor/cuda_graph_config.py", "CudaGraphConfig"),
    ("python/sglang/srt/speculative/eagle_info.py", "EagleVerifyInput"),
    ("python/sglang/srt/speculative/eagle_info.py", "EagleDraftInput"),
    ("python/sglang/srt/managers/tokenizer_manager.py", "ReqState"),
    ("python/sglang/srt/sampling/sampling_params.py", "SamplingParams"),
    ("python/sglang/srt/managers/io_struct.py", "GenerateReqInput"),
    ("python/sglang/srt/entrypoints/openai/serving_chat.py", "OpenAIServingChat"),
    ("python/sglang/srt/managers/scheduler_components/new_token_ratio_tracker.py", "NewTokenRatioTracker"),
    ("python/sglang/srt/managers/scheduler_components/output_streamer.py", "SchedulerOutputStreamer"),
    ("python/sglang/srt/managers/tp_worker.py", "TpModelWorker"),
    ("python/sglang/srt/layers/attention/flashinfer_backend.py", "FlashInferAttnBackend"),
    ("python/sglang/srt/layers/attention/flashattention_backend.py", "FlashAttentionBackend"),
    ("python/sglang/srt/layers/attention/triton_backend.py", "TritonAttnBackend"),
    ("python/sglang/srt/mem_cache/allocator/paged.py", "PagedTokenToKVPoolAllocator"),
    ("python/sglang/srt/mem_cache/allocator/token.py", "TokenToKVPoolAllocator"),
    ("python/sglang/srt/model_executor/runner/decode_cuda_graph_runner.py", "DecodeCudaGraphRunner"),
    ("python/sglang/srt/layers/logits_processor.py", "LogitsProcessor"),
    ("python/sglang/srt/layers/logits_processor.py", "LogitsProcessorOutput"),
    ("python/sglang/srt/layers/attention/hybrid_attn_backend.py", "HybridAttnBackend"),
    ("python/sglang/srt/disaggregation/mode.py", "DisaggregationMode"),
    ("python/sglang/srt/disaggregation/prefill.py", "PrefillBootstrapQueue"),
    ("python/sglang/srt/disaggregation/decode.py", "DecodePreallocQueue"),
    ("python/sglang/srt/disaggregation/mooncake/conn.py", "MooncakeKVSender"),
    ("python/sglang/srt/distributed/parallel_state.py", "GroupCoordinator"),
]


def scan_classes():
    """类定义行号 + __init__ 里 self.x 赋值字段 / dataclass 注解字段。"""
    out = {}
    for path, name in CLASSES:
        lines = lines_of(path)
        tree = ast.parse(text_of(path))
        found = None
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == name:
                found = node
                break
        if found is None:
            raise KeyError(f"class {name} not in {path}")
        fields = []
        # dataclass 注解字段
        for stmt in found.body:
            if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                d = _default_repr(stmt.value) if stmt.value else ""
                fields.append({"n": stmt.target.id, "type": ast.unparse(stmt.annotation),
                               "default": d, "loc": f"{path}:{stmt.lineno}"})
        # __init__ self.x = 赋值
        for stmt in found.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)) and stmt.name == "__init__":
                for sub in ast.walk(stmt):
                    if isinstance(sub, ast.Assign):
                        for t in sub.targets:
                            if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self":
                                if not any(f["n"] == t.attr for f in fields):
                                    fields.append({"n": t.attr, "type": "", "default": "",
                                                   "loc": f"{path}:{sub.lineno}"})
        out[name] = {"loc": f"{path}:{found.lineno}", "fields": fields,
                     "bases": [ast.unparse(b) for b in found.bases]}
    return out


# ---------------- choices 常量展开 ----------------
def scan_choices():
    """choices.py 里的关键常量列表（ATTENTION_BACKEND_CHOICES 等）。"""
    path = "python/sglang/srt/arg_groups/choices.py"
    tree = ast.parse(text_of(path))
    want = {"ATTENTION_BACKEND_CHOICES", "RADIX_EVICTION_POLICY_CHOICES", "LOAD_FORMAT_CHOICES",
            "QUANTIZATION_CHOICES", "DISAGG_TRANSFER_BACKEND_CHOICES", "GRAMMAR_BACKEND_CHOICES",
            "KV_CACHE_DTYPE_CHOICES"}
    out = {}
    tuples = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and isinstance(node.value, (ast.List, ast.Tuple)):
                    vals = [_const_str(e) for e in node.value.elts]
                    tuples[t.id] = [v for v in vals if v]
                    if t.id in want:
                        out[t.id] = {"values": tuples[t.id], "loc": f"{path}:{node.lineno}"}
                elif (isinstance(t, ast.Name) and t.id in want and isinstance(node.value, ast.Call)
                      and isinstance(node.value.func, ast.Name) and node.value.func.id == "list"
                      and node.value.args and isinstance(node.value.args[0], ast.Name)
                      and node.value.args[0].id in tuples):
                    out[t.id] = {"values": tuples[node.value.args[0].id], "loc": f"{path}:{node.lineno}"}
    missing = want - set(out)
    if missing:
        out["_missing"] = sorted(missing)
    return out


def resolve_choice_refs(fields, choices):
    """把 argFields 里 choices=["<NAME>"] 的引用替换成 choices.py 的真实值列表。"""
    for a in fields:
        if a["choices"] and len(a["choices"]) == 1 and a["choices"][0].startswith("<"):
            name = a["choices"][0][1:-1]
            if name in choices:
                a["choices"] = choices[name]["values"]
                a["choices_loc"] = choices[name]["loc"]
    return fields


def main():
    facts = {
        "baseline": {"repo": "sgl-project/sglang", "tag": "v1.0.0",
                     "commit": "168f85b3a1d85935da845cef2dd7fdd777329db1"},
        "argFields": scan_arg_fields(),
        "removedFlags": scan_removed_flags(),
        "attnBackends": scan_attn_backends(),
        "forwardModes": scan_forward_modes(),
        "routes": scan_routes(),
        "symbols": scan_symbols(),
        "classes": scan_classes(),
        "choices": scan_choices(),
    }
    facts["argFields"] = resolve_choice_refs(facts["argFields"], facts["choices"])
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(facts, f, ensure_ascii=False, indent=1)
    pub = [a for a in facts["argFields"] if not a["internal"] and not a["no_cli"]]
    print(f"OK: argFields={len(facts['argFields'])} (public CLI {len(pub)}), "
          f"removed={len(facts['removedFlags'])}, attnBackends={len(facts['attnBackends'])}, "
          f"forwardModes={len(facts['forwardModes'])}, routes={len(facts['routes'])}, "
          f"symbols={len(facts['symbols'])}, classes={len(facts['classes'])}, "
          f"choices={len(facts['choices'])}")


if __name__ == "__main__":
    main()