#!/usr/bin/env python3
"""llama.cpp 课程事实扫描器：纯正则/文本解析 C/C++ 源码 → data/facts.json
不编译、不运行任何目标代码，全部静态解析。
产出：meta / symbols / cliArgs / structs / defaults / routes / quantBlocks / backends / constants
"""
import json
import os
import re
import subprocess

REPO = os.path.expanduser("~/git/llama.cpp")
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "facts.json")

_cache = {}


def lines(path):
    if path not in _cache:
        with open(os.path.join(REPO, path), encoding="utf-8", errors="ignore") as f:
            _cache[path] = f.read().splitlines()
    return _cache[path]


def find_line(path, pattern, start=1, flags=0):
    """返回第一个匹配行的 1-based 行号；找不到返回 None。"""
    rx = re.compile(pattern, flags)
    ls = lines(path)
    for i in range(start - 1, len(ls)):
        if rx.search(ls[i]):
            return i + 1
    return None


def loc(path, pattern, start=1):
    ln = find_line(path, pattern, start)
    if ln is None:
        raise ValueError(f"symbol not found: {path} :: {pattern}")
    return f"{path}:{ln}"


# ---------------------------------------------------------------- meta
def scan_meta():
    commit = subprocess.check_output(
        ["git", "-C", REPO, "log", "-1", "--format=%h %ad", "--date=short"],
        text=True).strip()
    cpp_files, cpp_lines = 0, 0
    for sub in ("src", "ggml/src", "ggml/include", "common", "tools", "include"):
        for dp, _, fs in os.walk(os.path.join(REPO, sub)):
            for f in fs:
                if f.endswith((".c", ".cpp", ".h", ".hpp", ".cu", ".cuh", ".m", ".metal")):
                    cpp_files += 1
                    try:
                        cpp_lines += sum(1 for _ in open(os.path.join(dp, f), encoding="utf-8", errors="ignore"))
                    except OSError:
                        pass
    return dict(commit=commit, cppFiles=cpp_files, cppLines=cpp_lines)


# ---------------------------------------------------------------- symbols（函数/结构体行号映射）
SYMBOLS = [
    # (key, path, regex)
    ("llama_model_load_from_file_impl", "src/llama.cpp", r"^static struct llama_model \* llama_model_load_from_file_impl"),
    ("llama_model_load_from_file", "src/llama.cpp", r"^struct llama_model \* llama_model_load_from_file\("),
    ("llama_model_default_params", "src/llama-model.cpp", r"^llama_model_params llama_model_default_params"),
    ("llama_context_default_params", "src/llama-context.cpp", r"^llama_context_params llama_context_default_params"),
    ("llama_init_from_model", "src/llama-context.cpp", r"^llama_context \* llama_init_from_model"),
    ("llama_sampler_chain_default_params", "src/llama.cpp", r"^struct llama_sampler_chain_params llama_sampler_chain_default_params"),
    ("llama_context_ctor", "src/llama-context.cpp", r"^llama_context::llama_context\("),
    ("ctx_n_ctx_from_model", "src/llama-context.cpp", r"cparams\.n_ctx\s+= params\.n_ctx\s+== 0"),
    ("ctx_n_ctx_pad256", "src/llama-context.cpp", r"cparams\.n_ctx = GGML_PAD\(cparams\.n_ctx, 256\)"),
    ("ctx_n_batch_min", "src/llama-context.cpp", r"cparams\.n_batch = cparams\.causal_attn \? std::min"),
    ("ctx_n_ubatch_min", "src/llama-context.cpp", r"cparams\.n_ubatch = std::min"),
    ("sched_new", "src/llama-context.cpp", r"sched\.reset\(ggml_backend_sched_new\("),
    ("sched_reserve", "src/llama-context.cpp", r"^void llama_context::sched_reserve"),
    ("graph_reserve", "src/llama-context.cpp", r"^ggml_cgraph \* llama_context::graph_reserve"),
    ("decode_ext", "src/llama-context.cpp", r"^int llama_context::decode\(const llama_batch_ext & batch_inp\)"),
    ("decode_compat", "src/llama-context.cpp", r"^int llama_context::decode\(const llama_batch & batch_inp\)"),
    ("decode_api", "src/llama-context.cpp", r"^int32_t llama_decode\("),
    ("process_api", "src/llama-context.cpp", r"^int32_t llama_process\(llama_context"),
    ("decode_n_batch_check", "src/llama-context.cpp", r"n_tokens = %u exceeds n_batch"),
    ("memory_update", "src/llama-context.cpp", r"^bool llama_context::memory_update"),
    ("decode_retry_defrag", "src/llama-context.cpp", r"retrying batch size %d after cache optimization"),
    ("process_ubatch", "src/llama-context.cpp", r"^llm_graph_result \* llama_context::process_ubatch"),
    ("graph_reuse_check", "src/llama-context.cpp", r"if \(!graph_reuse_disable && gf_res_prev_active == res && res->can_reuse"),
    ("build_graph_call", "src/llama-context.cpp", r"gf = model\.build_graph\(gparams\);"),
    ("set_inputs", "src/llama-context.cpp", r"res->set_inputs\(&ubatch\);"),
    ("graph_compute", "src/llama-context.cpp", r"^ggml_status llama_context::graph_compute"),
    ("graph_compute_threads", "src/llama-context.cpp", r"int n_threads\s+= batched \? cparams\.n_threads_batch : cparams\.n_threads;"),
    ("graph_compute_async", "src/llama-context.cpp", r"auto status = ggml_backend_sched_graph_compute_async\(sched\.get\(\), gf\);"),
    ("output_reserve", "src/llama-context.cpp", r"^uint32_t llama_context::output_reserve"),
    ("logits_extract", "src/llama-context.cpp", r"ggml_backend_tensor_get_async\(backend_res, t_logits, logits_out"),
    ("attach_threadpool", "src/llama-context.cpp", r"^void llama_context::attach_threadpool"),
    # model / graph
    ("model_build_graph", "src/llama-model.cpp", r"^ggml_cgraph \* llama_model::build_graph"),
    ("model_load_tensors", "src/llama-model.cpp", r"^bool llama_model_base::load_tensors"),
    ("i_gpu_start", "src/llama-model.cpp", r"const int i_gpu_start = std::max"),
    ("offload_log", "src/llama-model.cpp", r"offloaded %d/%d layers to GPU"),
    ("model_n_gpu_layers", "src/llama-model.cpp", r"^uint32_t llama_model::n_gpu_layers"),
    ("llama_graph_ctor", "src/models/llama.cpp", r"llama_model_llama::graph<embed>::graph\(const llm_graph_params & params\)"),
    ("llama_inp_embd", "src/models/llama.cpp", r"inpL = build_inp_embd\(model\.tok_embd\);"),
    ("llama_build_qkv", "src/models/llama.cpp", r"auto \[Qcur, Kcur, Vcur\] = build_qkv"),
    ("llama_build_rope", "src/models/llama.cpp", r"Qcur = build_rope\(Qcur, inp_pos, il\);"),
    ("llama_build_attn", "src/models/llama.cpp", r"cur = build_attn\(inp_attn,"),
    ("llama_last_layer_rows", "src/models/llama.cpp", r"if \(il == n_layer - 1 && inp_out_ids\)"),
    ("llama_ffn", "src/models/llama.cpp", r"cur = build_ffn\(cur,"),
    ("llama_moe", "src/models/llama.cpp", r"cur = build_moe_ffn\(cur,"),
    ("llama_lm_head", "src/models/llama.cpp", r"cur = build_lora_mm\(model\.output, cur\);"),
    ("graph_build_inp_embd", "src/llama-graph.cpp", r"^ggml_tensor \* llm_graph_context::build_inp_embd"),
    ("graph_build_ffn", "src/llama-graph.cpp", r"^ggml_tensor \* llm_graph_context::build_ffn"),
    ("graph_build_attn_mha", "src/llama-graph.cpp", r"^ggml_tensor \* llm_graph_context::build_attn_mha"),
    ("graph_fa_ext", "src/llama-graph.cpp", r"cur = ggml_flash_attn_ext\(ctx0, q, k, v, kq_mask, kq_scale"),
    ("graph_kq_mulmat", "src/llama-graph.cpp", r"ggml_tensor \* kq = ggml_mul_mat_ext\(ctx0, k, q, k_scale"),
    ("graph_kq_softmax", "src/llama-graph.cpp", r"kq = ggml_soft_max_ext\(ctx0, kq, kq_mask, kq_scale"),
    ("graph_kqv_mulmat", "src/llama-graph.cpp", r"ggml_tensor \* kqv = ggml_mul_mat_ext\(ctx0, v, kq, v_scale"),
    ("graph_attn_kv_set_input", "src/llama-graph.cpp", r"^void llm_graph_input_attn_kv::set_input"),
    ("graph_build_lora_mm", "src/llama-graph.cpp", r"^ggml_tensor \* llm_graph_context::build_lora_mm\("),
    # kv cache
    ("kv_ctor", "src/llama-kv-cache.cpp", r"^llama_kv_cache::llama_kv_cache\("),
    ("kv_init_batch", "src/llama-kv-cache.cpp", r"^llama_memory_context_ptr llama_kv_cache::init_batch"),
    ("kv_prepare", "src/llama-kv-cache.cpp", r"^llama_kv_cache::slot_info_vec_t llama_kv_cache::prepare"),
    ("kv_find_slot", "src/llama-kv-cache.cpp", r"^llama_kv_cache::slot_info llama_kv_cache::find_slot"),
    ("kv_head_reset", "src/llama-kv-cache.cpp", r"if \(head_cur > cells\.get_used\(\) \+ 2\*n_tokens\)"),
    ("kv_apply_ubatch", "src/llama-kv-cache.cpp", r"^void llama_kv_cache::apply_ubatch"),
    ("kv_seq_rm", "src/llama-kv-cache.cpp", r"^bool llama_kv_cache::seq_rm"),
    ("kv_seq_add", "src/llama-kv-cache.cpp", r"^void llama_kv_cache::seq_add"),
    ("kv_seq_cp", "src/llama-kv-cache.cpp", r"^void llama_kv_cache::seq_cp"),
    ("kv_update", "src/llama-kv-cache.cpp", r"^bool llama_kv_cache::update\(llama_context \* lctx, bool do_shift"),
    ("kv_ctx_next", "src/llama-kv-cache.cpp", r"^bool llama_kv_cache_context::next"),
    ("kv_cells_class", "src/llama-kv-cells.h", r"^class llama_kv_cells"),
    # batch
    ("batch_get_one", "src/llama-batch.cpp", r"^struct llama_batch llama_batch_get_one"),
    ("batch_init", "src/llama-batch.cpp", r"^struct llama_batch llama_batch_init"),
    ("batch_allocr_init", "src/llama-batch.cpp", r"^bool llama_batch_allocr::init"),
    ("batch_split_simple", "src/llama-batch.cpp", r"^llama_ubatch llama_batch_allocr::split_simple"),
    ("batch_split_seq", "src/llama-batch.cpp", r"^llama_ubatch llama_batch_allocr::split_seq"),
    ("batch_split_equal", "src/llama-batch.cpp", r"^llama_ubatch llama_batch_allocr::split_equal"),
    # sampler
    ("sampler_chain_init", "src/llama-sampler.cpp", r"^struct llama_sampler \* llama_sampler_chain_init"),
    ("sampler_chain_add", "src/llama-sampler.cpp", r"^void llama_sampler_chain_add"),
    ("sampler_chain_apply", "src/llama-sampler.cpp", r"^static void llama_sampler_chain_apply"),
    ("sampler_sample", "src/llama-sampler.cpp", r"^llama_token llama_sampler_sample\("),
    ("sampler_temp_impl", "src/llama-sampler.cpp", r"^static void llama_sampler_temp_impl"),
    ("sampler_top_k_impl", "src/llama-sampler.cpp", r"^static void llama_sampler_top_k_impl"),
    ("sampler_dist_apply", "src/llama-sampler.cpp", r"^static void llama_sampler_dist_apply"),
    ("sampler_init_dist", "src/llama-sampler.cpp", r"^struct llama_sampler \* llama_sampler_init_dist"),
    ("sampler_init_greedy", "src/llama-sampler.cpp", r"^struct llama_sampler \* llama_sampler_init_greedy"),
    ("sampler_greedy_apply", "src/llama-sampler.cpp", r"^static void llama_sampler_greedy_apply"),
    # vocab
    ("llama_tokenize", "src/llama-vocab.cpp", r"^int32_t llama_tokenize\("),
    ("llama_detokenize", "src/llama-vocab.cpp", r"^int32_t llama_detokenize\("),
    ("vocab_impl_load", "src/llama-vocab.cpp", r"^void llama_vocab::impl::load\("),
    # loader / gguf
    ("loader_ctor", "src/llama-model-loader.cpp", r"^llama_model_loader::llama_model_loader\("),
    ("loader_use_mmap", "src/llama-model-loader.cpp", r"this->use_mmap\s+= load_mode =="),
    ("loader_load_all_data", "src/llama-model-loader.cpp", r"^bool llama_model_loader::load_all_data"),
    ("gguf_init_from_reader", "ggml/src/gguf.cpp", r"^static struct gguf_context \* gguf_init_from_reader"),
    ("gguf_magic_check", "ggml/src/gguf.cpp", r"if \(magic\[i\] != GGUF_MAGIC\[i\]\)"),
    ("gguf_init_from_file", "ggml/src/gguf.cpp", r"^struct gguf_context \* gguf_init_from_file\(const char"),
    ("gguf_ctx_struct", "ggml/src/gguf.cpp", r"^struct gguf_context \{"),
    # ggml core
    ("ggml_mul_mat", "ggml/src/ggml.c", r"^struct ggml_tensor \* ggml_mul_mat\("),
    ("ggml_flash_attn_ext", "ggml/src/ggml.c", r"^struct ggml_tensor \* ggml_flash_attn_ext\("),
    ("ggml_tensor_struct", "ggml/include/ggml.h", r"struct ggml_tensor \{"),
    ("ggml_cgraph_struct", "ggml/src/ggml-impl.h", r"^struct ggml_cgraph \{"),
    ("ggml_default_threads", "ggml/include/ggml.h", r"#define GGML_DEFAULT_N_THREADS"),
    ("ggml_type_enum", "ggml/include/ggml.h", r"enum ggml_type \{"),
    ("ggml_type_count", "ggml/include/ggml.h", r"GGML_TYPE_COUNT\s+="),
    # backend sched
    ("sched_struct", "ggml/src/ggml-backend.cpp", r"^struct ggml_backend_sched \{"),
    ("sched_split_graph", "ggml/src/ggml-backend.cpp", r"^void ggml_backend_sched_split_graph"),
    ("sched_alloc_graph", "ggml/src/ggml-backend.cpp", r"^bool ggml_backend_sched_alloc_graph\("),
    ("sched_compute_async", "ggml/src/ggml-backend.cpp", r"^enum ggml_status ggml_backend_sched_graph_compute_async\(ggml_backend_sched_t sched, struct ggml_cgraph \* graph\) \{"),
    ("sched_compute_splits", "ggml/src/ggml-backend.cpp", r"^static enum ggml_status ggml_backend_sched_compute_splits"),
    ("sched_reserve", "ggml/src/ggml-backend.cpp", r"^bool ggml_backend_sched_reserve\("),
    ("gallocr_reserve", "ggml/src/ggml-alloc.c", r"^static bool ggml_gallocr_reserve_n_impl"),
    # cpu backend
    ("cpu_worker", "ggml/src/ggml-cpu/ggml-cpu.c", r"^static thread_ret_t ggml_graph_compute_thread"),
    ("cpu_barrier", "ggml/src/ggml-cpu/ggml-cpu.c", r"ggml_barrier\(state->threadpool\);"),
    ("cpu_fuse", "ggml/src/ggml-cpu/ggml-cpu.c", r"const int n_fused = ggml_cpu_try_fuse_ops"),
    ("threadpool_new", "ggml/src/ggml-cpu/ggml-cpu.c", r"^struct ggml_threadpool \* ggml_threadpool_new\("),
    ("threadpool_new_impl", "ggml/src/ggml-cpu/ggml-cpu.c", r"^static struct ggml_threadpool \* ggml_threadpool_new_impl"),
    ("cpu_mul_mat", "ggml/src/ggml-cpu/ggml-cpu.c", r"^void ggml_compute_forward_mul_mat\("),
    ("cpu_mul_mat_chunk", "ggml/src/ggml-cpu/ggml-cpu.c", r"^static void ggml_compute_forward_mul_mat_one_chunk"),
    ("cpu_vec_dot_type", "ggml/src/ggml-cpu/ggml-cpu.c", r"enum ggml_type    const vec_dot_type     = type_traits_cpu\[src0->type\]\.vec_dot_type;"),
    ("cpu_sgemm", "ggml/src/ggml-cpu/ggml-cpu.c", r"if \(!llamafile_sgemm\(params,"),
    ("cpu_has_avx2", "ggml/src/ggml-cpu/ggml-cpu.c", r"^int ggml_cpu_has_avx2"),
    ("cpu_has_neon", "ggml/src/ggml-cpu/ggml-cpu.c", r"^int ggml_cpu_has_neon"),
    ("cpu_backend_init", "ggml/src/ggml-cpu/ggml-cpu.cpp", r"^ggml_backend_t ggml_backend_cpu_init"),
    ("cpu_graph_compute", "ggml/src/ggml-cpu/ggml-cpu.cpp", r"^static enum ggml_status ggml_backend_cpu_graph_compute\("),
    ("fattn_vec_dot", "ggml/src/ggml-cpu/ops.cpp", r"ggml_type         const k_vec_dot_type = ggml_get_type_traits_cpu\(k->type\)->vec_dot_type;"),
    ("vec_dot_q4_K_q8_K", "ggml/src/ggml-cpu/quants.c", r"^void ggml_vec_dot_q4_K_q8_K_generic"),
    ("dequant_q4_K", "ggml/src/ggml-quants.c", r"^void dequantize_row_q4_K\("),
    ("quant_q4_K_ref", "ggml/src/ggml-quants.c", r"^void quantize_row_q4_K_ref"),
    ("cuda_init", "ggml/src/ggml-cuda/ggml-cuda.cu", r"^ggml_backend_t ggml_backend_cuda_init"),
    # common
    ("common_init_result", "common/common.cpp", r"^common_init_result::common_init_result\(common_params & params, bool model_only\) :"),
    ("common_model_load", "common/common.cpp", r"llama_model \* model = common_model_load\(params\.model\.get_paths\(\), mparams\);"),
    ("common_sampler_init_loop", "common/common.cpp", r"pimpl->samplers\[i\]\.reset\(common_sampler_init\(model, params\.sampling\)\);"),
    ("common_init_from_params", "common/common.cpp", r"^common_init_result_ptr common_init_from_params"),
    ("common_warmup", "common/common.cpp", r"if \(params\.warmup\) \{"),
    ("common_threadpools", "common/common.cpp", r"threadpool_batch = ggml_threadpool_new_fn\(&tpp_batch\);"),
    ("common_attach_tp", "common/common.cpp", r"llama_attach_threadpool\(ctx, threadpool, threadpool_batch\);"),
    ("common_tokenize", "common/common.cpp", r"^std::vector<llama_token> common_tokenize\("),
    ("common_token_to_piece", "common/common.cpp", r"^std::string common_token_to_piece\(const struct llama_vocab"),
    ("common_sampler_init", "common/sampling.cpp", r"^struct common_sampler \* common_sampler_init\("),
    ("common_sampler_chain_new", "common/sampling.cpp", r"llama_sampler \* chain = llama_sampler_chain_init\(lparams\);"),
    ("common_sampler_top_k", "common/sampling.cpp", r"samplers\.push_back\(llama_sampler_init_top_k\(params\.top_k\)\);"),
    ("common_sampler_temp", "common/sampling.cpp", r"samplers\.push_back\(llama_sampler_init_temp_ext"),
    ("common_sampler_penalties", "common/sampling.cpp", r"samplers\.push_back\(llama_sampler_init_penalties"),
    ("common_sampler_dist", "common/sampling.cpp", r"samplers\.push_back\(greedy \? llama_sampler_init_greedy\(\) : llama_sampler_init_dist"),
    ("common_sampler_chain_add", "common/sampling.cpp", r"llama_sampler_chain_add\(chain, smpl\);"),
    ("common_sampler_sample", "common/sampling.cpp", r"^llama_token common_sampler_sample\(struct common_sampler \* gsmpl, struct llama_context \* ctx, int idx, bool grammar_first\)"),
    ("common_sampler_sync", "common/sampling.cpp", r"llama_synchronize\(ctx\);"),
    ("common_sampler_apply_chain", "common/sampling.cpp", r"llama_sampler_apply\(chain, &cur_p\);"),
    ("common_sampler_accept", "common/sampling.cpp", r"^void common_sampler_accept\(struct common_sampler \* gsmpl, llama_token token, bool is_generated\)"),
    ("arg_parse", "common/arg.cpp", r"^bool common_params_parse\(int argc"),
    ("arg_parse_ex", "common/arg.cpp", r"^static bool common_params_parse_ex"),
    ("arg_env", "common/arg.cpp", r"^bool common_arg::get_value_from_env"),
    # server
    ("srv_routes", "tools/server/server.cpp", r'ctx_http\.post\("/completion"'),
    ("srv_queue_struct", "tools/server/server-queue.h", r"^struct server_queue \{"),
    ("srv_start_loop", "tools/server/server-queue.cpp", r"^void server_queue::start_loop"),
    ("srv_worker_thread", "tools/server/server-queue.cpp", r"worker\.thread = std::thread\(\[this\]\(\) \{ worker_loop\(\); \}\);"),
    ("srv_callback_update", "tools/server/server-queue.cpp", r"callback_update_slots\(\);"),
    ("srv_slot_struct", "tools/server/server-context.cpp", r"^struct server_slot \{"),
    ("srv_update_slots", "tools/server/server-context.cpp", r"^    void update_slots\(\) \{"),
    ("srv_pre_decode", "tools/server/server-context.cpp", r"^    void pre_decode\(\) \{"),
    ("srv_ctx_shift", "tools/server/server-context.cpp", r"slot\.mem\.seq_rm \(slot\.id, n_keep"),
    ("srv_decode", "tools/server/server-context.cpp", r"^    bool decode\(int32_t & n_batch, int32_t off\) \{"),
    ("srv_llama_process", "tools/server/server-context.cpp", r"ret = llama_process\(ctx_tgt, LLAMA_PROCESS_TYPE_DECODE, batch\.view\.get\(\)\);"),
    ("srv_post_decode", "tools/server/server-context.cpp", r"^    void post_decode\(int32_t n_batch_tokens, int32_t off\) \{"),
    ("srv_common_prefix", "tools/server/server-context.cpp", r"n_past = slot\.prompt\.tokens\.get_common_prefix\(input_tokens\);"),
    ("srv_cache_reuse", "tools/server/server-context.cpp", r"if \(can_cache_reuse && n_cache_reuse > 0\) \{"),
    ("srv_process_token", "tools/server/server-context.cpp", r"^    bool process_token\(completion_token_output & result, server_slot & slot\) \{"),
    ("srv_send_partial", "tools/server/server-context.cpp", r"^    void send_partial_response\(server_slot & slot"),
    ("srv_prompt_cache", "tools/server/server-slot-sched.h", r"^struct server_prompt_cache \{"),
    ("srv_slot_similarity", "tools/server/server-slot-sched.cpp", r"if \(slot_prompt_similarity != 0\.0f\) \{"),
    ("srv_slot_lcp", "tools/server/server-slot-sched.cpp", r"selected slot by LCP similarity"),
    ("srv_http_threads", "tools/server/server-http.cpp", r"pimpl->n_threads_http = std::max\(params\.n_parallel \+ 4"),
    ("srv_http_thread_comment", "tools/server/server-http.cpp", r"std::vector<std::thread> threads; // one thread per listener"),
    ("srv_batch_cap_comment", "tools/server/server-context.cpp", r"the update_slots\(\) logic will always submit a maximum of n_batch or n_parallel tokens"),
    # cli
    ("cli_main", "tools/cli/cli.cpp", r"^int llama_cli\(int argc, char \*\* argv\)"),
    ("cli_init", "tools/cli/cli-context.cpp", r"^bool cli_context::init\(\)"),
    ("cli_run", "tools/cli/cli-context.cpp", r"^int cli_context::run\(\)"),
    # state save
    ("state_seq_save", "include/llama.h", r"LLAMA_API size_t llama_state_seq_save_file"),
    ("session_magic", "include/llama.h", r"#define LLAMA_FILE_MAGIC_GGSN"),
    # build
    ("cmake_tests", "CMakeLists.txt", r"option\(LLAMA_BUILD_TESTS"),
    ("cmake_server", "CMakeLists.txt", r"option\(LLAMA_BUILD_SERVER"),
    ("cmake_cuda_depr", "CMakeLists.txt", r"llama_option_depr\(WARNING     LLAMA_CUDA"),
    ("cmake_cuda_graphs", "CMakeLists.txt", r"set\(GGML_CUDA_GRAPHS_DEFAULT ON\)"),
    ("ggml_version", "ggml/CMakeLists.txt", r"set\(GGML_VERSION_MAJOR"),
    ("repack_def", "ggml/src/ggml-cpu/CMakeLists.txt", r"target_compile_definitions\(\$\{GGML_CPU_NAME\} PRIVATE GGML_USE_CPU_REPACK\)"),
    # 补充：server 响应链 / fit / cuda graph / 环境变量
    ("srv_post_completions", "tools/server/server-context.cpp", r"this->post_completions = \[this\]"),
    ("srv_start_loop_ctx", "tools/server/server-context.cpp", r"^void server_context::start_loop"),
    ("srv_res_generator", "tools/server/server-context.cpp", r"^struct server_res_generator : server_res_spipe"),
    ("srv_response_reader", "tools/server/server-queue.h", r"^struct server_response_reader"),
    ("srv_main_loop", "tools/server/server.cpp", r"ctx_server\.start_loop\(\);"),
    ("srv_auto_parallel", "tools/server/server.cpp", r"n_parallel is set to auto, using n_parallel = 4"),
    ("srv_auto_kv_unified", "tools/server/server.cpp", r"params\.kv_unified = true;"),
    ("fit_apply", "common/common.cpp", r"^void common_fit_apply"),
    ("fit_params_fn", "common/fit.cpp", r"^enum common_params_fit_status common_fit_params"),
    ("fit_default", "common/common.h", r"bool    fit_params         = true;"),
    ("cuda_graph_check", "ggml/src/ggml-cuda/ggml-cuda.cu", r"^static bool ggml_cuda_graph_check_compability"),
    ("cuda_graph_capture", "ggml/src/ggml-cuda/ggml-cuda.cu", r"^static void ggml_cuda_graph_evaluate_and_capture"),
    ("cmake_ggml_cuda_graphs", "ggml/CMakeLists.txt", r"option\(GGML_CUDA_GRAPHS "),
    ("env_graph_reuse", "src/llama-context.cpp", r"const char \* LLAMA_GRAPH_REUSE_DISABLE = getenv"),
    ("kv_build_graph_shift", "src/llama-kv-cache.cpp", r"^ggml_cgraph \* llama_kv_cache::build_graph_shift"),
    ("kv_init_batch_split", "src/llama-kv-cache.cpp", r"auto ubatch = n_stream == 1 \? balloc\.split_simple"),
    ("sched_backend_from_cur", "ggml/src/ggml-backend.cpp", r"^static int ggml_backend_sched_backend_id_from_cur"),
    ("sched_supports_op", "ggml/src/ggml-backend.cpp", r"^static void ggml_backend_sched_set_if_supported"),
    ("cli_signal", "tools/cli/cli.cpp", r"^static void signal_handler"),
    ("quantize_main", "tools/quantize/main.cpp", r"^int main"),
    ("bench_main", "tools/llama-bench/main.cpp", r"^int main"),
    ("common_utf8", "tools/server/server-context.cpp", r"bool incomplete = validate_utf8"),
    ("srv_sample_call", "tools/server/server-context.cpp", r"id = common_sampler_sample\(slot\.smpl\.get\(\), slot\.ctx_tgt, tok_idx\);"),
    ("srv_accept_call", "tools/server/server-context.cpp", r"common_sampler_accept\(slot\.smpl\.get\(\), id, true\);"),
    ("srv_token_piece", "tools/server/server-context.cpp", r"result\.text_to_send = common_token_to_piece\(slot\.ctx_tgt"),
    ("model_input_cpu", "src/llama-model.cpp", r"there is very little benefit to offloading the input layer"),
    ("gguf_writer_header", "gguf-py/gguf/gguf_writer.py", r"def write_header_to_file"),
    ("convert_main", "convert_hf_to_gguf.py", r"^def main"),
    ("srv_handle_completions", "tools/server/server-context.cpp", r"handle_completions_impl\("),
    ("arg_threads", "common/arg.cpp", r'\{"-t", "--threads"\}'),
    ("arg_ctx_size", "common/arg.cpp", r'\{"-c", "--ctx-size"\}'),
    ("arg_batch", "common/arg.cpp", r'\{"-b", "--batch-size"\}'),
    ("arg_ubatch", "common/arg.cpp", r'\{"-ub", "--ubatch-size"\}'),
    ("arg_ngl", "common/arg.cpp", r'\{"-ngl", "--gpu-layers", "--n-gpu-layers"\}'),
    ("arg_fa", "common/arg.cpp", r'\{ "-fa", "--flash-attn" \}'),
    ("arg_np", "common/arg.cpp", r'\{"-np", "--parallel"\}, "N",'),
    ("arg_ctk", "common/arg.cpp", r'\{"-ctk", "--cache-type-k"\}'),
    ("arg_ctv", "common/arg.cpp", r'\{"-ctv", "--cache-type-v"\}'),
    ("arg_temp", "common/arg.cpp", r'\{"--temp", "--temperature"\}'),
    ("arg_top_k", "common/arg.cpp", r'\{"--top-k"\}'),
    ("arg_top_p", "common/arg.cpp", r'\{"--top-p"\}'),
    ("arg_min_p", "common/arg.cpp", r'\{"--min-p"\}'),
    ("arg_samplers", "common/arg.cpp", r'\{"--samplers"\}'),
    ("arg_seed", "common/arg.cpp", r'\{"-s", "--seed"\}'),
    ("arg_host", "common/arg.cpp", r'\{"--host"\}'),
    ("arg_port", "common/arg.cpp", r'\{"--port"\}'),
    ("arg_load_mode", "common/arg.cpp", r'\{"-lm", "--load-mode"\}'),
    ("arg_model", "common/arg.cpp", r'\{"-m", "--model"\}'),
    ("arg_jinja", "common/arg.cpp", r'\{"--jinja"\}'),
    ("arg_cache_reuse", "common/arg.cpp", r'\{"--cache-reuse"\}'),
    ("arg_metrics", "common/arg.cpp", r'\{"--metrics"\}'),
    ("arg_no_warmup", "common/arg.cpp", r'\{"--no-warmup"\}'),
    ("arg_ctx_shift", "common/arg.cpp", r'whether to use context shift on infinite text generation'),
    ("arg_fit", "common/arg.cpp", r'\{ "-fit", "--fit" \}'),
    ("arg_repeat_penalty", "common/arg.cpp", r'\{"--repeat-penalty"\}'),
    ("arg_cont_batching", "common/arg.cpp", r'\{"-cb", "--cont-batching"\}'),
    ("arg_n_predict", "common/arg.cpp", r'\{"-n", "--predict", "--n-predict"\}'),
    ("arg_split_mode", "common/arg.cpp", r'\{"-sm", "--split-mode"\}'),
    ("arg_kv_unified", "common/arg.cpp", r'\{"-kvu", "--kv-unified"\}'),
    ("arg_cache_ram", "common/arg.cpp", r'\{"-cram", "--cache-ram"\}'),
    ("arg_ctx_checkpoints", "common/arg.cpp", r'\{"-ctxcp", "--ctx-checkpoints", "--swa-checkpoints"\}'),
    ("arg_swa_full", "common/arg.cpp", r'\{"--swa-full"\}'),
    ("arg_no_kv_offload", "common/arg.cpp", r'\{"-nkvo", "--no-kv-offload"\}'),
    ("arg_threads_http", "common/arg.cpp", r'\{"--threads-http"\}'),
    ("arg_mirostat", "common/arg.cpp", r'\{"--mirostat"\}'),
    ("arg_slot_save", "common/arg.cpp", r'\{"--slot-save-path"\}'),
    ("arg_reasoning", "common/arg.cpp", r'\{"--reasoning-format"\}'),
    ("common_h_swa_full", "common/common.h", r"bool swa_full          = false;"),
    ("kv_unified_comment", "include/llama.h", r"try to disable when n_seq_max > 1 for improved performance"),
    ("swa_full_comment", "include/llama.h", r"NOTE: setting to false when n_seq_max > 1 can cause bad performance"),
    ("exp_comment", "include/llama.h", r"changing the default values of parameters marked as \[EXPERIMENTAL\]"),
    ("n_gpu_layers_comment", "include/llama.h", r"number of layers to store in VRAM, a negative value means all layers"),
    ("threads_todo", "src/llama-context.cpp", r"GGML_DEFAULT_N_THREADS, // TODO: better default"),
    ("ggml_pad_macro", "ggml/include/ggml.h", r"#define GGML_PAD\(x, n\)"),
    ("threadpool_struct", "ggml/src/ggml-cpu/ggml-cpu.c", r"^struct ggml_threadpool \{"),
    ("ggml_barrier_fn", "ggml/src/ggml-cpu/ggml-cpu.c", r"^void ggml_barrier\(struct ggml_threadpool \* tp\)"),
    ("barrier_spin", "ggml/src/ggml-cpu/ggml-cpu.c", r"while \(atomic_load_explicit\(&tp->n_barrier_passed, memory_order_relaxed\) == n_passed\)"),
    ("cpu_relax_pause", "ggml/src/ggml-cpu/ggml-cpu.c", r"_mm_pause\(\);"),
    ("graph_plan", "ggml/src/ggml-cpu/ggml-cpu.c", r"^struct ggml_cplan ggml_graph_plan"),
    ("work_size_cacheline", "ggml/src/ggml-cpu/ggml-cpu.c", r"work_size \+= CACHE_LINE_SIZE\*\(n_threads\);"),
    ("openmp_def", "ggml/src/ggml-cpu/CMakeLists.txt", r"target_compile_definitions\(\$\{GGML_CPU_NAME\} PRIVATE GGML_USE_OPENMP\)"),
    ("blck_16", "ggml/src/ggml-cpu/ggml-cpu.c", r"const int64_t blck_0 = 16;"),
    ("chunk_atomic", "ggml/src/ggml-cpu/ggml-cpu.c", r"atomic_store_explicit\(&params->threadpool->current_chunk, nth"),
    ("current_chunk_decl", "ggml/src/ggml-cpu/ggml-cpu.c", r"atomic_int GGML_CACHE_ALIGN current_chunk;"),
    ("kv_cells_pos", "src/llama-kv-cells.h", r"std::vector<llama_pos> pos;"),
    ("llama_context_struct", "src/llama-context.h", r"^struct llama_context \{"),
    ("llama_model_struct", "src/llama-model.h", r"^struct llama_model \{"),
    ("batch_ext_struct", "src/llama-batch.h", r"^struct llama_batch_ext \{"),
    ("ubatch_struct", "src/llama-batch.h", r"^struct llama_ubatch \{"),
    ("graph_result_class", "src/llama-graph.h", r"^class llm_graph_result \{"),
    ("kv_cache_class", "src/llama-kv-cache.h", r"^class llama_kv_cache"),
]


def scan_symbols():
    out = {}
    for key, path, pattern in SYMBOLS:
        out[key] = loc(path, pattern)
    return out


# ---------------------------------------------------------------- CLI 参数全量（arg.cpp add_opt 解析）
def scan_cli_args():
    src = "\n".join(lines("common/arg.cpp"))
    ls = lines("common/arg.cpp")
    args = []
    # 逐个 add_opt(common_arg( ... )) 块：用括号配平截取
    i = 0
    starts = [m.start() for m in re.finditer(r"add_opt\(common_arg\(", src)]
    # 行号索引
    line_of = []
    off = 0
    for ln in ls:
        line_of.append(off)
        off += len(ln) + 1

    def to_line(pos):
        import bisect
        return bisect.bisect_right(line_of, pos)

    for st in starts:
        depth = 0
        j = st + len("add_opt(")
        # 从 common_arg( 开始配平
        k = src.index("common_arg(", st) + len("common_arg(")
        depth = 1
        p = k
        in_str = None
        while p < len(src) and depth > 0:
            c = src[p]
            if in_str:
                if c == "\\":
                    p += 2
                    continue
                if c == in_str:
                    in_str = None
            elif c in "\"'":
                in_str = c
            elif c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
            p += 1
        ctor_body = src[k:p - 1]
        # 尾部链式调用（到 add_opt 收尾）
        tail_end = src.find("));", p)
        tail = src[p:tail_end if tail_end > 0 else p + 400]
        # 提取 args 列表 {"-c", "--ctx-size"}
        m = re.match(r"\s*\{([^}]*)\}", ctor_body)
        flags = re.findall(r'"([^"]+)"', m.group(1)) if m else []
        if not flags:
            continue
        # 负向参数组（第二组花括号，如 {"--no-warmup"}）
        rest = ctor_body[m.end():]
        m2 = re.match(r"\s*,\s*\{([^}]*)\}", rest)
        flags_neg = re.findall(r'"([^"]+)"', m2.group(1)) if m2 else []
        flags = flags + flags_neg
        # 提取 help：string_format("...") 或裸 "..."
        hm = re.search(r'string_format\(\s*"((?:[^"\\]|\\.)*)"', ctor_body)
        if hm:
            help_txt = hm.group(1)
        else:
            # 第三构造参数：跳过 value_hint（若有）
            strs = re.findall(r'(?<![\w])"((?:[^"\\]|\\.)*)"', ctor_body[m.end():] if m else ctor_body)
            help_txt = ""
            for s in strs:
                if len(s) > 8 and not s.startswith("%"):
                    help_txt = s
                    break
        # env
        em = re.search(r'\.set_env\("([^"]+)"\)', tail)
        env = em.group(1) if em else None
        # examples
        exm = re.search(r"\.set_examples\(\{([^}]*)\}", tail)
        examples = re.findall(r"LLAMA_EXAMPLE_(\w+)", exm.group(1)) if exm else ["COMMON(default)"]
        # 采样/投机标记
        is_sampling = ".set_sampling()" in tail
        args.append(dict(
            flags=flags,
            help=help_txt.replace("\\n", " ").replace('\\"', '"'),
            env=env,
            examples=examples,
            sampling=is_sampling,
            loc=f"common/arg.cpp:{to_line(st)}",
        ))
    return args


# ---------------------------------------------------------------- 结构体字段表
def parse_struct_fields(path, start_line, end_pat=r"^\};|^\s*\};"):
    """从 struct 开头行解析成员字段（名称/类型/行号/行尾注释）。"""
    ls = lines(path)
    fields = []
    depth = 0
    i = start_line  # 0-based index of line after "{"
    end_rx = re.compile(end_pat)
    while i < len(ls):
        raw = ls[i]
        if end_rx.match(raw) and depth == 0:
            break
        depth += raw.count("{") - raw.count("}")
        s = raw.strip()
        # 跳过注释/空行/嵌套结构
        if not s or s.startswith("//") or s.startswith("/*") or s.startswith("*"):
            i += 1
            continue
        m = re.match(
            r"^(?:const\s+)?((?:enum\s+|struct\s+|unsigned\s+)?[A-Za-z_][\w:<>,\s\*&]*?)\s+([a-z_]\w*)\s*(\[[^\]]*\])?\s*(=\s*[^;]+)?;\s*(?://\s*(.*))?$",
            s)
        if m and depth <= 1 and "(" not in s.split("//")[0]:
            typ = m.group(1).strip()
            name = m.group(2)
            arr = m.group(3) or ""
            default = (m.group(4) or "").lstrip("= ").strip()
            comment = m.group(5) or ""
            if typ in ("return", "GGML_ASSERT", "static_assert"):
                i += 1
                continue
            fields.append(dict(name=name + arr, type=typ, line=i + 1,
                               default=default, comment=comment))
        i += 1
    return fields


STRUCTS = [
    ("llama_batch", "include/llama.h", r"typedef struct llama_batch \{"),
    ("llama_model_params", "include/llama.h", r"struct llama_model_params \{"),
    ("llama_context_params", "include/llama.h", r"struct llama_context_params \{"),
    ("ggml_tensor", "ggml/include/ggml.h", r"struct ggml_tensor \{"),
    ("ggml_cgraph", "ggml/src/ggml-impl.h", r"struct ggml_cgraph \{"),
    ("gguf_context", "ggml/src/gguf.cpp", r"struct gguf_context \{"),
]


def scan_structs():
    out = []
    for name, path, pat in STRUCTS:
        ln = find_line(path, pat)
        if ln is None:
            raise ValueError(f"struct not found {name}")
        fields = parse_struct_fields(path, ln)  # ln is 1-based line of "{"; index ln == next line
        out.append(dict(name=name, loc=f"{path}:{ln}", fields=fields))
    return out


# ---------------------------------------------------------------- 默认值（初始化列表逐项解析）
def scan_default_params(fn_key, symbols):
    path, ln = symbols[fn_key].rsplit(":", 1)
    ln = int(ln)
    ls = lines(path)
    out = []
    i = ln  # 0-based next line
    while i < len(ls):
        s = ls[i].strip()
        if s.startswith("};") or s.startswith("return result"):
            break
        m = re.match(r"/\*\.(\w+)\s*=\*/\s*(.+?),?\s*(//.*)?$", s)
        if m:
            out.append(dict(name=m.group(1), value=m.group(2).rstrip(","),
                            comment=(m.group(3) or "").lstrip("/ "),
                            loc=f"{path}:{i+1}"))
        i += 1
    return out


# ---------------------------------------------------------------- common_params 关键默认值（common.h 声明处）
COMMON_DEFAULTS = [
    ("n_ctx", "common/common.h", r"int32_t n_ctx\s+="),
    ("n_batch", "common/common.h", r"int32_t n_batch\s+=\s+2048"),
    ("n_ubatch", "common/common.h", r"int32_t n_ubatch\s+=\s+512"),
    ("n_parallel", "common/common.h", r"int32_t n_parallel\s+="),
    ("n_gpu_layers", "common/common.h", r"int32_t n_gpu_layers\s+= -1;\s+// number of layers to store in VRAM, -1 is auto"),
    ("n_predict", "common/common.h", r"int32_t n_predict\s+="),
    ("port", "common/common.h", r"int32_t port\s+="),
    ("hostnames", "common/common.h", r"std::vector<std::string> hostnames ="),
    ("cont_batching", "common/common.h", r"bool cont_batching\s+="),
    ("ctx_shift", "common/common.h", r"bool ctx_shift\s+="),
    ("cache_prompt", "common/common.h", r"bool\s+cache_prompt\s+="),
    ("n_cache_reuse", "common/common.h", r"int32_t n_cache_reuse\s+="),
    ("n_ctx_checkpoints", "common/common.h", r"int32_t n_ctx_checkpoints\s+="),
    ("cache_ram_mib", "common/common.h", r"int32_t cache_ram_mib\s+="),
    ("slot_prompt_similarity", "common/common.h", r"float slot_prompt_similarity\s+="),
    ("warmup", "common/common.h", r"bool warmup\s+="),
    ("kv_unified", "common/common.h", r"bool kv_unified\s+="),
    ("cache_type_k", "common/common.h", r"ggml_type cache_type_k ="),
    ("cache_type_v", "common/common.h", r"ggml_type cache_type_v ="),
    ("flash_attn_type", "common/common.h", r"enum llama_flash_attn_type   flash_attn_type"),
    ("top_k", "common/common.h", r"int32_t top_k\s+="),
    ("top_p", "common/common.h", r"float   top_p\s+="),
    ("min_p", "common/common.h", r"float   min_p\s+="),
    ("temp", "common/common.h", r"float   temp\s+="),
    ("penalty_repeat", "common/common.h", r"float   penalty_repeat\s+="),
    ("n_prev", "common/common.h", r"int32_t n_prev\s+="),
    ("mirostat", "common/common.h", r"int32_t mirostat\s+="),
]


def scan_common_defaults():
    out = []
    for name, path, pat in COMMON_DEFAULTS:
        ln = find_line(path, pat)
        if ln is None:
            raise ValueError(f"default not found: {name}")
        s = lines(path)[ln - 1].strip()
        m = re.search(r"=\s*([^;]+);", s)
        val = m.group(1).strip() if m else "?"
        cm = re.search(r"//\s*(.*)$", s)
        out.append(dict(name=name, value=val, comment=cm.group(1) if cm else "",
                        loc=f"{path}:{ln}"))
    return out


def scan_sampler_order():
    """common.h 默认采样器顺序（声明序）。"""
    ln = find_line("common/common.h", r"std::vector<enum common_sampler_type> samplers = \{")
    ls = lines("common/common.h")
    order = []
    i = ln  # next line index
    while i < len(ls):
        s = ls[i].strip()
        if s.startswith("};"):
            break
        m = re.match(r"COMMON_SAMPLER_TYPE_(\w+),", s)
        if m:
            order.append(m.group(1))
        i += 1
    return dict(order=order, loc=f"common/common.h:{ln}")


# ---------------------------------------------------------------- server 路由
def scan_routes():
    out = []
    for path in ("tools/server/server.cpp",):
        for i, s in enumerate(lines(path)):
            m = re.search(r'ctx_http\.(get|post|del)\s*\("([^"]+)",\s*ex_wrapper\(routes\.(\w+)\)\)', s)
            if m:
                out.append(dict(method=m.group(1).upper(), path=m.group(2),
                                fn=m.group(3), loc=f"{path}:{i+1}"))
    return out


# ---------------------------------------------------------------- 量化块（ggml-common.h）
def scan_quant_blocks():
    path = "ggml/src/ggml-common.h"
    ls = lines(path)
    out = []
    for i, s in enumerate(ls):
        m = re.match(r"\} (block_\w+);", s.strip())
        if not m:
            continue
        name = m.group(1)
        # 向上找 typedef struct { 和 #define QKxxx
        start = i
        while start > 0 and "typedef struct" not in ls[start]:
            start -= 1
        qk = None
        j = start - 1
        while j >= 0 and j > start - 8:
            qm = re.match(r"#define (QK\w+) (\d+)", ls[j].strip())
            if qm:
                qk = (qm.group(1), int(qm.group(2)))
                break
            j -= 1
        # 注释（typedef 前几行）
        comments = []
        j = start - 1
        while j >= 0 and ls[j].strip().startswith("//"):
            comments.insert(0, ls[j].strip().lstrip("/ "))
            j -= 1
        # static_assert 尺寸表达式
        size_expr = None
        if i + 1 < len(ls) and "static_assert" in ls[i + 1]:
            sm = re.search(r"sizeof\(%s\) == (.*?)," % name, ls[i + 1])
            if sm:
                size_expr = sm.group(1)
        fields = parse_struct_fields(path, start + 1, end_pat=r"^\}")
        out.append(dict(name=name, qk=qk[1] if qk else None, qk_name=qk[0] if qk else None,
                        comments=comments, size_expr=size_expr,
                        loc=f"{path}:{start+1}", fields=fields))
    return out


# ---------------------------------------------------------------- 后端目录与 ggml 类型
def scan_backends():
    base = os.path.join(REPO, "ggml/src")
    out = []
    for d in sorted(os.listdir(base)):
        if d.startswith("ggml-") and os.path.isdir(os.path.join(base, d)):
            out.append(d[len("ggml-"):])
    return out


def scan_ggml_types():
    path = "ggml/include/ggml.h"
    ln = find_line(path, r"enum ggml_type \{")
    ls = lines(path)
    out = []
    i = ln
    while i < len(ls):
        s = ls[i].strip()
        m = re.match(r"(GGML_TYPE_\w+)\s*=\s*(\d+),", s)
        if m and m.group(1) == "GGML_TYPE_COUNT":
            i += 1
            continue
        if m:
            cm = re.search(r"//\s*(.*)$", s)
            out.append(dict(name=m.group(1), value=int(m.group(2)),
                            comment=cm.group(1) if cm else "", loc=f"{path}:{i+1}"))
        if s.startswith("};"):
            break
        i += 1
    return out


# ---------------------------------------------------------------- 关键常量
CONSTANTS = [
    ("GGML_DEFAULT_N_THREADS", "ggml/include/ggml.h", r"#define GGML_DEFAULT_N_THREADS\s+(\d+)"),
    ("GGUF_VERSION", "ggml/include/gguf.h", r"#define GGUF_VERSION (\d+)"),
    ("GGUF_DEFAULT_ALIGNMENT", "ggml/include/gguf.h", r"#define GGUF_DEFAULT_ALIGNMENT (\d+)"),
    ("LLAMA_MAX_SEQ", "src/llama-cparams.h", r"#define LLAMA_MAX_SEQ (\d+)"),
    ("QK_K", "ggml/src/ggml-common.h", r"#define QK_K (\d+)"),
    ("K_SCALE_SIZE", "ggml/src/ggml-common.h", r"#define K_SCALE_SIZE (\d+)"),
]


def scan_constants():
    out = []
    for name, path, pat in CONSTANTS:
        ln = find_line(path, pat)
        if ln is None:
            raise ValueError(f"constant not found {name}")
        m = re.search(pat, lines(path)[ln - 1])
        out.append(dict(name=name, value=int(m.group(1)), loc=f"{path}:{ln}"))
    # GGUF_MAGIC 是字符串
    ln = find_line("ggml/include/gguf.h", r'#define GGUF_MAGIC\s+"GGUF"')
    out.append(dict(name="GGUF_MAGIC", value="GGUF", loc=f"ggml/include/gguf.h:{ln}"))
    return out


# ---------------------------------------------------------------- main
def main():
    symbols = scan_symbols()
    facts = dict(
        meta=scan_meta(),
        symbols=symbols,
        cliArgs=scan_cli_args(),
        structs=scan_structs(),
        modelDefaults=scan_default_params("llama_model_default_params", symbols),
        contextDefaults=scan_default_params("llama_context_default_params", symbols),
        commonDefaults=scan_common_defaults(),
        samplerOrder=scan_sampler_order(),
        routes=scan_routes(),
        quantBlocks=scan_quant_blocks(),
        backends=scan_backends(),
        ggmlTypes=scan_ggml_types(),
        constants=scan_constants(),
    )
    facts["meta"].update(
        symbolCount=len(symbols),
        cliArgCount=len(facts["cliArgs"]),
        structCount=len(facts["structs"]),
        routeCount=len(facts["routes"]),
        quantBlockCount=len(facts["quantBlocks"]),
        backendCount=len(facts["backends"]),
        ggmlTypeCount=len(facts["ggmlTypes"]),
    )
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(facts, f, ensure_ascii=False, indent=1)
    print(f"OK -> {OUT}")
    print(f"  symbols={len(symbols)} cliArgs={len(facts['cliArgs'])} structs={len(facts['structs'])}")
    print(f"  routes={len(facts['routes'])} quantBlocks={len(facts['quantBlocks'])} backends={len(facts['backends'])}")
    print(f"  modelDefaults={len(facts['modelDefaults'])} contextDefaults={len(facts['contextDefaults'])} commonDefaults={len(facts['commonDefaults'])}")


if __name__ == "__main__":
    main()
