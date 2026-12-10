#!/usr/bin/env python3
"""FlashInfer × FlashAttention 课程事实扫描器：纯 AST/正则解析源码 → data/facts.json
不 import flashinfer / flash_attn（无 torch/CUDA 环境），全部静态解析。
产出：meta / symbols / structs / pyParams / envVars / cliCommands / tileTable / constants
所有行号都是脚本从源码定位的，禁止手抄。
"""
import ast
import json
import os
import re
import subprocess

FI = os.path.expanduser("~/git/flashinfer")
FA = os.path.expanduser("~/git/flash-attention")
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "facts.json")


def read(repo, path):
    with open(os.path.join(repo, path), encoding="utf-8") as fh:
        return fh.read()


def lines(repo, path):
    return read(repo, path).splitlines()


def git_meta(repo):
    return subprocess.check_output(
        ["git", "-C", repo, "log", "-1", "--format=%h|%ad|%s", "--date=short"],
        text=True).strip().split("|")


def count_tree(repo, subdirs, exts, exclude_parts=()):
    n_files = n_lines = 0
    for sub in subdirs:
        for dp, _, fs in os.walk(os.path.join(repo, sub)):
            if any(x in dp for x in exclude_parts):
                continue
            for f in fs:
                if f.endswith(exts):
                    n_files += 1
                    try:
                        n_lines += sum(1 for _ in open(os.path.join(dp, f),
                                                       encoding="utf-8", errors="ignore"))
                    except OSError:
                        pass
    return n_files, n_lines


# ---------------------------------------------------------------- meta
def scan_meta():
    fi_commit, fi_date, fi_subj = git_meta(FI)
    fa_commit, fa_date, fa_subj = git_meta(FA)
    fi_cu = count_tree(FI, ["include/flashinfer"], (".cuh", ".h"))
    # csrc 排除 generated（机器生成 kernel）
    fi_csrc_files = []
    for dp, _, fs in os.walk(os.path.join(FI, "csrc")):
        if "generated" in dp:
            continue
        for f in fs:
            if f.endswith((".cu", ".cuh", ".h", ".cpp")):
                fi_csrc_files.append(os.path.join(dp, f))
    fi_csrc_lines = sum(sum(1 for _ in open(f, encoding="utf-8", errors="ignore"))
                        for f in fi_csrc_files)
    fi_py = count_tree(FI, ["flashinfer"], (".py",),
                       exclude_parts=("/experimental/", "_backend", "jit-cache"))
    fa_hopper = count_tree(FA, ["hopper"], (".h", ".hpp", ".cu", ".cpp"),
                           exclude_parts=("/instantiations",))
    fa_inst = len(os.listdir(os.path.join(FA, "hopper/instantiations")))
    fa_py = count_tree(FA, ["flash_attn"], (".py",))
    fi_ver = read(FI, "version.txt").strip()
    fa2_ver = re.search(r'__version__ = "([^"]+)"', read(FA, "flash_attn/__init__.py")).group(1)
    fa3_ver = re.search(r'__version__ = "([^"]+)"', read(FA, "hopper/__init__.py")).group(1)
    return dict(
        fiCommit=fi_commit, fiDate=fi_date, fiSubject=fi_subj, fiVersion=fi_ver,
        faCommit=fa_commit, faDate=fa_date, fa2Version=fa2_ver, fa3Version=fa3_ver,
        fiIncludeFiles=fi_cu[0], fiIncludeLines=fi_cu[1],
        fiCsrcFiles=len(fi_csrc_files), fiCsrcLines=fi_csrc_lines,
        fiPyFiles=fi_py[0], fiPyLines=fi_py[1],
        faHopperFiles=fa_hopper[0], faHopperLines=fa_hopper[1], faInstFiles=fa_inst,
        faPyFiles=fa_py[0], faPyLines=fa_py[1],
    )


# ---------------------------------------------------------------- symbols
# (key, repo, path, regex)：regex 匹配定义行（取第一个命中）
SYMBOLS = [
    # ---- FlashInfer CUDA 核心 ----
    ("fi:state_t", FI, "include/flashinfer/attention/state.cuh", r"^struct state_t"),
    ("fi:state_t.merge", FI, "include/flashinfer/attention/state.cuh", r"void merge\(const vec_t"),
    ("fi:state_t.get_lse", FI, "include/flashinfer/attention/state.cuh", r"float get_lse\(\)"),
    ("fi:state_t.normalize", FI, "include/flashinfer/attention/state.cuh", r"void normalize\(\)"),
    ("fi:math.ptx_exp2", FI, "include/flashinfer/math.cuh", r"float ptx_exp2\(float x\)"),
    ("fi:math.log2e", FI, "include/flashinfer/math.cuh", r"constexpr float log2e_f"),
    ("fi:math.inf", FI, "include/flashinfer/math.cuh", r"constexpr float inf ="),
    ("fi:math.shfl_xor_sync", FI, "include/flashinfer/math.cuh", r"float shfl_xor_sync\(float x"),
    ("fi:KernelTraits", FI, "include/flashinfer/attention/prefill.cuh", r"^struct KernelTraits"),
    ("fi:KernelTraits.CTA_TILE_KV", FI, "include/flashinfer/attention/prefill.cuh", r"CTA_TILE_KV = NUM_MMA_KV \* NUM_WARPS_KV \* 16"),
    ("fi:KernelTraits.NUM_THREADS", FI, "include/flashinfer/attention/prefill.cuh", r"NUM_THREADS = NUM_WARPS_Q \* NUM_WARPS_KV \* WARP_SIZE"),
    ("fi:KernelTraits.IsInvalid", FI, "include/flashinfer/attention/prefill.cuh", r"static constexpr bool IsInvalid\(\)"),
    ("fi:KernelTraits.MaskFillValue", FI, "include/flashinfer/attention/prefill.cuh", r"static constexpr DTypeQKAccum MaskFillValue ="),
    ("fi:SharedStorageQKVO", FI, "include/flashinfer/attention/prefill.cuh", r"^struct SharedStorageQKVO"),
    ("fi:get_num_warps_q", FI, "include/flashinfer/attention/prefill.cuh", r"constexpr uint32_t get_num_warps_q"),
    ("fi:get_num_warps_kv", FI, "include/flashinfer/attention/prefill.cuh", r"constexpr uint32_t get_num_warps_kv"),
    ("fi:get_num_mma_q", FI, "include/flashinfer/attention/prefill.cuh", r"constexpr uint32_t get_num_mma_q"),
    ("fi:prefill.produce_kv", FI, "include/flashinfer/attention/prefill.cuh", r"void produce_kv\(smem_t"),
    ("fi:prefill.page_produce_kv", FI, "include/flashinfer/attention/prefill.cuh", r"void page_produce_kv\(SmemStorage"),
    ("fi:prefill.init_states", FI, "include/flashinfer/attention/prefill.cuh", r"void init_states\(typename"),
    ("fi:prefill.load_q_global_smem", FI, "include/flashinfer/attention/prefill.cuh", r"void load_q_global_smem\("),
    ("fi:prefill.compute_qk", FI, "include/flashinfer/attention/prefill.cuh", r"void compute_qk\(\n?"),
    ("fi:prefill.logits_mask", FI, "include/flashinfer/attention/prefill.cuh", r"void logits_mask\("),
    ("fi:prefill.update_mdo_states", FI, "include/flashinfer/attention/prefill.cuh", r"void update_mdo_states\("),
    ("fi:prefill.compute_sfm_v", FI, "include/flashinfer/attention/prefill.cuh", r"void compute_sfm_v\("),
    ("fi:prefill.threadblock_sync_mdo_states", FI, "include/flashinfer/attention/prefill.cuh", r"void threadblock_sync_mdo_states\("),
    ("fi:prefill.write_o_reg_gmem", FI, "include/flashinfer/attention/prefill.cuh", r"void write_o_reg_gmem\("),
    ("fi:SinglePrefillKernel", FI, "include/flashinfer/attention/prefill.cuh", r"void SinglePrefillWithKVCacheKernel\("),
    ("fi:SinglePrefillDispatched", FI, "include/flashinfer/attention/prefill.cuh", r"cudaError_t SinglePrefillWithKVCacheDispatched"),
    ("fi:BatchPrefillRaggedKernel", FI, "include/flashinfer/attention/prefill.cuh", r"void BatchPrefillWithRaggedKVCacheKernel\("),
    ("fi:BatchPrefillPagedKernel", FI, "include/flashinfer/attention/prefill.cuh", r"void BatchPrefillWithPagedKVCacheKernel\("),
    ("fi:BatchPrefillRaggedDispatched", FI, "include/flashinfer/attention/prefill.cuh", r"cudaError_t BatchPrefillWithRaggedKVCacheDispatched"),
    ("fi:BatchPrefillPagedDispatched", FI, "include/flashinfer/attention/prefill.cuh", r"cudaError_t BatchPrefillWithPagedKVCacheDispatched"),
    ("fi:decode.compute_qk", FI, "include/flashinfer/attention/decode.cuh", r"void compute_qk\("),
    ("fi:decode.update_local_state", FI, "include/flashinfer/attention/decode.cuh", r"void update_local_state\("),
    ("fi:decode.sync_state", FI, "include/flashinfer/attention/decode.cuh", r"void sync_state\(AttentionVariant"),
    ("fi:SingleDecodeKernel", FI, "include/flashinfer/attention/decode.cuh", r"void SingleDecodeWithKVCacheKernel\("),
    ("fi:BatchDecodeDevice", FI, "include/flashinfer/attention/decode.cuh", r"void BatchDecodeWithPagedKVCacheDevice\("),
    ("fi:BatchDecodeKernel", FI, "include/flashinfer/attention/decode.cuh", r"void BatchDecodeWithPagedKVCacheKernel\(const __grid_constant__"),
    ("fi:SingleDecodeDispatched", FI, "include/flashinfer/attention/decode.cuh", r"cudaError_t SingleDecodeWithKVCacheDispatched"),
    ("fi:BatchDecodeDispatched", FI, "include/flashinfer/attention/decode.cuh", r"cudaError_t BatchDecodeWithPagedKVCacheDispatched\("),
    ("fi:get_heuristic_num_threads", FI, "include/flashinfer/attention/decode.cuh", r"constexpr uint32_t get_heuristic_num_threads"),
    # ---- scheduler / plan ----
    ("fi:PartitionBinarySearch", FI, "include/flashinfer/attention/scheduler.cuh", r"inline auto PartitionPagedKVCacheBinarySearchMinNumPagePerBatch"),
    ("fi:PrefillBinarySearchKVChunkSize", FI, "include/flashinfer/attention/scheduler.cuh", r"inline auto PrefillBinarySearchKVChunkSize"),
    ("fi:DecodeWorkEstimation", FI, "include/flashinfer/attention/scheduler.cuh", r"inline cudaError_t BatchDecodeWithPagedKVCacheWorkEstimationDispatched\("),
    ("fi:DecodePlanInfo", FI, "include/flashinfer/attention/scheduler.cuh", r"^struct DecodePlanInfo"),
    ("fi:DecodePlan", FI, "include/flashinfer/attention/scheduler.cuh", r"inline cudaError_t DecodePlan\("),
    ("fi:PrefillSplitQOKVIndptr", FI, "include/flashinfer/attention/scheduler.cuh", r"inline auto PrefillSplitQOKVIndptr"),
    ("fi:PrefillPlanInfo", FI, "include/flashinfer/attention/scheduler.cuh", r"^struct PrefillPlanInfo"),
    ("fi:PrefillPlanImpl", FI, "include/flashinfer/attention/scheduler.cuh", r"inline cudaError_t PrefillPlanImpl"),
    ("fi:PrefillPlan", FI, "include/flashinfer/attention/scheduler.cuh", r"inline cudaError_t PrefillPlan\("),
    ("fi:FA2DetermineCtaTileQ", FI, "include/flashinfer/utils.cuh", r"inline uint32_t FA2DetermineCtaTileQ"),
    # ---- page / cascade ----
    ("fi:paged_kv_t", FI, "include/flashinfer/page.cuh", r"^struct paged_kv_t"),
    ("fi:paged_kv_t.get_length", FI, "include/flashinfer/page.cuh", r"uint32_t get_length\(uint32_t batch_idx\)"),
    ("fi:paged_kv_t.get_elem_offset", FI, "include/flashinfer/page.cuh", r"size_t get_elem_offset\(size_t page_idx"),
    ("fi:paged_kv_t.protective_get_kv_offset", FI, "include/flashinfer/page.cuh", r"size_t protective_get_kv_offset\(IdType"),
    ("fi:MergeStateKernel", FI, "include/flashinfer/attention/cascade.cuh", r"void MergeStateKernel\("),
    ("fi:MergeStatesKernel", FI, "include/flashinfer/attention/cascade.cuh", r"void MergeStatesKernel\("),
    ("fi:PersistentVariableLengthMergeStatesKernel", FI, "include/flashinfer/attention/cascade.cuh", r"void PersistentVariableLengthMergeStatesKernel\("),
    ("fi:MergeStates", FI, "include/flashinfer/attention/cascade.cuh", r"cudaError_t MergeStates\("),
    ("fi:VariableLengthMergeStates", FI, "include/flashinfer/attention/cascade.cuh", r"cudaError_t VariableLengthMergeStates\("),
    # ---- 底层原语 ----
    ("fi:cp_async.commit_group", FI, "include/flashinfer/cp_async.cuh", r"void commit_group\(\)"),
    ("fi:cp_async.wait_group", FI, "include/flashinfer/cp_async.cuh", r"void wait_group\(\)"),
    ("fi:cp_async.pred_load_128b", FI, "include/flashinfer/cp_async.cuh", r"void pred_load_128b\(T\* smem_ptr"),
    ("fi:mma.ldmatrix_m8n8x4", FI, "include/flashinfer/mma.cuh", r"void ldmatrix_m8n8x4\(uint32_t"),
    ("fi:mma.mma_sync_m16n16k16", FI, "include/flashinfer/mma.cuh", r"void mma_sync_m16n16k16_row_col_f16f16f32"),
    ("fi:smem_t", FI, "include/flashinfer/permuted_smem.cuh", r"^struct smem_t"),
    ("fi:SwizzleMode", FI, "include/flashinfer/permuted_smem.cuh", r"enum class SwizzleMode"),
    ("fi:uint_fastdiv", FI, "include/flashinfer/fastdiv.cuh", r"^struct uint_fastdiv"),
    ("fi:MaskMode", FI, "include/flashinfer/attention/mask.cuh", r"enum class MaskMode"),
    ("fi:PosEncodingMode", FI, "include/flashinfer/pos_enc.cuh", r"enum class PosEncodingMode"),
    ("fi:QKVLayout", FI, "include/flashinfer/layout.cuh", r"enum class QKVLayout"),
    ("fi:DefaultAttention", FI, "include/flashinfer/attention/variants.cuh", r"^struct DefaultAttention"),
    ("fi:SinglePrefillParams", FI, "include/flashinfer/attention/default_prefill_params.cuh", r"^struct SinglePrefillParams"),
    ("fi:BatchPrefillRaggedParams", FI, "include/flashinfer/attention/default_prefill_params.cuh", r"^struct BatchPrefillRaggedParams"),
    ("fi:BatchPrefillPagedParams", FI, "include/flashinfer/attention/default_prefill_params.cuh", r"^struct BatchPrefillPagedParams"),
    ("fi:SingleDecodeParams", FI, "include/flashinfer/attention/default_decode_params.cuh", r"^struct SingleDecodeParams"),
    ("fi:BatchDecodeParams", FI, "include/flashinfer/attention/default_decode_params.cuh", r"^struct BatchDecodeParams"),
    # ---- FlashInfer Python API ----
    ("fi:BatchPrefillPagedWrapper", FI, "flashinfer/prefill.py", r"class BatchPrefillWithPagedKVCacheWrapper"),
    ("fi:BatchPrefillRaggedWrapper", FI, "flashinfer/prefill.py", r"class BatchPrefillWithRaggedKVCacheWrapper"),
    ("fi:BatchDecodeWrapper", FI, "flashinfer/decode.py", r"class BatchDecodeWithPagedKVCacheWrapper"),
    ("fi:get_batch_prefill_module", FI, "flashinfer/prefill.py", r"def get_batch_prefill_module\("),
    ("fi:get_batch_decode_module", FI, "flashinfer/decode.py", r"def get_batch_decode_module\("),
    ("fi:single_prefill_with_kv_cache", FI, "flashinfer/prefill.py", r"def single_prefill_with_kv_cache\("),
    ("fi:single_decode_with_kv_cache", FI, "flashinfer/decode.py", r"def single_decode_with_kv_cache\("),
    ("fi:determine_attention_backend", FI, "flashinfer/utils.py", r"def determine_attention_backend\("),
    ("fi:is_fa3_backend_supported", FI, "flashinfer/utils.py", r"def is_fa3_backend_supported\("),
    ("fi:is_fa3_prefill_head_dim_supported", FI, "flashinfer/utils.py", r"def is_fa3_prefill_head_dim_supported"),
    ("fi:device_support_pdl", FI, "flashinfer/utils.py", r"def device_support_pdl\("),
    ("fi:MultiLevelCascadeWrapper", FI, "flashinfer/cascade.py", r"class MultiLevelCascadeAttentionWrapper"),
    ("fi:BatchDecodeSharedPrefixWrapper", FI, "flashinfer/cascade.py", r"class BatchDecodeWithSharedPrefixPagedKVCacheWrapper"),
    ("fi:merge_state", FI, "flashinfer/cascade.py", r"def merge_state\("),
    ("fi:merge_states", FI, "flashinfer/cascade.py", r"def merge_states\("),
    # ---- JIT ----
    ("fi:gen_single_decode_module", FI, "flashinfer/jit/attention/modules.py", r"def gen_single_decode_module"),
    ("fi:gen_batch_decode_module", FI, "flashinfer/jit/attention/modules.py", r"def gen_batch_decode_module"),
    ("fi:gen_customize_batch_decode_module", FI, "flashinfer/jit/attention/modules.py", r"def gen_customize_batch_decode_module"),
    ("fi:gen_customize_batch_prefill_module", FI, "flashinfer/jit/attention/modules.py", r"def gen_customize_batch_prefill_module"),
    ("fi:get_batch_decode_uri", FI, "flashinfer/jit/attention/modules.py", r"def get_batch_decode_uri"),
    ("fi:JitSpec", FI, "flashinfer/jit/core.py", r"class JitSpec\(abc.ABC\)"),
    ("fi:JitSpecNvcc", FI, "flashinfer/jit/core.py", r"class JitSpecNvcc\(JitSpec\)"),
    ("fi:JitSpec.build_and_load", FI, "flashinfer/jit/core.py", r"def build_and_load\(self\)"),
    ("fi:gen_jit_spec", FI, "flashinfer/jit/core.py", r"def gen_jit_spec\("),
    ("fi:common_nvcc_flags", FI, "flashinfer/jit/core.py", r"common_nvcc_flags = \["),
    ("fi:sm90a_nvcc_flags", FI, "flashinfer/jit/core.py", r"sm90a_nvcc_flags = \["),
    ("fi:FLASHINFER_JIT_DIR", FI, "flashinfer/jit/env.py", r"FLASHINFER_JIT_DIR: pathlib.Path"),
    ("fi:FLASHINFER_CACHE_DIR", FI, "flashinfer/jit/env.py", r"FLASHINFER_CACHE_DIR = FLASHINFER_BASE_DIR"),
    # ---- csrc 绑定 ----
    ("fi:BatchPrefillWithKVCachePlan", FI, "csrc/batch_prefill.cu", r"Array<int64_t> BatchPrefillWithKVCachePlan\("),
    ("fi:ffi_export_prefill", FI, "csrc/batch_prefill_jit_binding.cu", r"TVM_FFI_DLL_EXPORT_TYPED_FUNC\(plan"),
    # ---- FlashAttention hopper ----
    ("fa:FlashAttnFwdSm90", FA, "hopper/flash_fwd_kernel_sm90.h", r"class FlashAttnFwdSm90"),
    ("fa:NumLoadWarpGroups", FA, "hopper/flash_fwd_kernel_sm90.h", r"NumLoadWarpGroups = 1"),
    ("fa:LoadRegisterRequirement", FA, "hopper/flash_fwd_kernel_sm90.h", r"LoadRegisterRequirement = NumMmaWarpGroups"),
    ("fa:CollectiveMainloopFwdSm90", FA, "hopper/mainloop_fwd_sm90_tma_gmma_ws.hpp", r"struct CollectiveMainloopFwdSm90"),
    ("fa:TiledMmaQK", FA, "hopper/mainloop_fwd_sm90_tma_gmma_ws.hpp", r"using TiledMmaQK = decltype"),
    ("fa:UseSchedulerBarrier", FA, "hopper/mainloop_fwd_sm90_tma_gmma_ws.hpp", r"UseSchedulerBarrier = \(IntraWGOverlap"),
    ("fa:warp_scheduler_barrier_sync", FA, "hopper/mainloop_fwd_sm90_tma_gmma_ws.hpp", r"warp_scheduler_barrier_sync\(\)"),
    ("fa:fwd_step", FA, "hopper/mainloop_fwd_sm90_tma_gmma_ws.hpp", r"auto fwd_step = \[&\]"),
    ("fa:Softmax", FA, "hopper/softmax.h", r"^struct Softmax"),
    ("fa:Softmax.max_get_scale", FA, "hopper/softmax.h", r"TensorT max_get_scale\(Tensor0"),
    ("fa:Softmax.online_softmax", FA, "hopper/softmax.h", r"void online_softmax\(Tensor0"),
    ("fa:tile_size_fwd_sm90", FA, "hopper/tile_size.h", r"constexpr std::tuple<int, int, bool, bool> tile_size_fwd_sm90"),
    ("fa:num_splits_heuristic", FA, "hopper/heuristics.h", r"inline int num_splits_heuristic"),
    ("fa:should_pack_gqa", FA, "hopper/heuristics.h", r"inline bool should_pack_gqa"),
    ("fa:PackGQAManager", FA, "hopper/pack_gqa.h", r"^struct PackGQAManager"),
    ("fa:PagedKVManager", FA, "hopper/paged_kv.h", r"^struct PagedKVManager"),
    ("fa:SingleTileScheduler", FA, "hopper/tile_scheduler.hpp", r"class SingleTileScheduler"),
    ("fa:StaticPersistentTileScheduler", FA, "hopper/tile_scheduler.hpp", r"class StaticPersistentTileScheduler"),
    ("fa:DynamicPersistentTileScheduler", FA, "hopper/tile_scheduler.hpp", r"class DynamicPersistentTileScheduler"),
    ("fa:VarlenDynamicPersistentTileScheduler", FA, "hopper/tile_scheduler.hpp", r"class VarlenDynamicPersistentTileScheduler"),
    ("fa:FlashAttnFwdCombine", FA, "hopper/flash_fwd_combine_kernel.h", r"class FlashAttnFwdCombine"),
    ("fa:run_flash_fwd_combine", FA, "hopper/flash_fwd_combine_launch_template.h", r"void run_flash_fwd_combine\("),
    ("fa:prepare_varlen_num_blocks_kernel", FA, "hopper/flash_prepare_scheduler.cu", r"void prepare_varlen_num_blocks_kernel\("),
    ("fa:Qkv_params", FA, "hopper/flash.h", r"^struct Qkv_params"),
    ("fa:Flash_fwd_params", FA, "hopper/flash.h", r"^struct Flash_fwd_params"),
    ("fa:run_mha_fwd", FA, "hopper/flash_api.cpp", r"void run_mha_fwd\(Flash_fwd_params"),
    ("fa:get_pack_gqa", FA, "hopper/flash_api.cpp", r"inline bool get_pack_gqa"),
    ("fa:get_num_splits", FA, "hopper/flash_api.cpp", r"inline int get_num_splits"),
    ("fa:mha_fwd", FA, "hopper/flash_api.cpp", r"^mha_fwd\(at::Tensor q"),
    ("fa:TORCH_LIBRARY", FA, "hopper/flash_api.cpp", r"TORCH_LIBRARY\(flash_attn_3, m\)"),
    ("fa:flash_attn_func", FA, "hopper/flash_attn_interface.py", r"def flash_attn_func\("),
    ("fa:flash_attn_varlen_func", FA, "hopper/flash_attn_interface.py", r"def flash_attn_varlen_func\("),
    ("fa:flash_attn_with_kvcache", FA, "hopper/flash_attn_interface.py", r"def flash_attn_with_kvcache\("),
    ("fa:_flash_attn_forward", FA, "hopper/flash_attn_interface.py", r"def _flash_attn_forward\("),
    ("fa:cute_flash_fwd", FA, "flash_attn/cute/flash_fwd.py", r"class FlashAttentionForwardBase"),
    ("fa:cute_interface_func", FA, "flash_attn/cute/interface.py", r"def flash_attn_func\("),
    # ---- 测试 ----
    ("fi:test_batch_decode", FI, "tests/attention/test_batch_decode_kernels.py", r"def test_batch_decode_with_paged_kv_cache\("),
    ("fi:test_cuda_graph_decode", FI, "tests/attention/test_batch_decode_kernels.py", r"def test_cuda_graph_batch_decode_with_paged_kv_cache\("),
    ("fi:test_batch_prefill", FI, "tests/attention/test_batch_prefill_kernels.py", r"def test_batch_prefill_with_paged_kv_cache\("),
    ("fi:bench_batch_decode", FI, "benchmarks/bench_batch_decode.py", r"def bench_batch_decode\("),
]


def scan_symbols():
    out = {}
    cache = {}
    for key, repo, path, pat in SYMBOLS:
        if (repo, path) not in cache:
            cache[(repo, path)] = lines(repo, path)
        ls = cache[(repo, path)]
        rx = re.compile(pat)
        hit = None
        for i, l in enumerate(ls, 1):
            if rx.search(l):
                hit = i
                break
        if hit is None:
            raise ValueError(f"symbol not found: {key} ({path} ~ {pat})")
        prefix = "fi" if repo == FI else "fa"
        out[key] = f"{prefix}:{path}:{hit}"
    return out


# ---------------------------------------------------------------- C++ structs 字段表
STRUCTS = [
    ("fi", "paged_kv_t", FI, "include/flashinfer/page.cuh", r"^struct paged_kv_t",
     "分页 KV 缓存的「页表 + 物理显存」视图。kernel 里所有 KV 读取都经过它做地址翻译。"),
    ("fi", "state_t", FI, "include/flashinfer/attention/state.cuh", r"^struct state_t",
     "online softmax 的三元组状态 (o, m, d)。decode 每线程一份，merge 把局部状态合成全局。"),
    ("fi", "DecodePlanInfo", FI, "include/flashinfer/attention/scheduler.cuh", r"^struct DecodePlanInfo",
     "decode plan 的输出：split 后的批次大小 + workspace 里各数组的偏移。序列化成 10 个 int64 传给 run。"),
    ("fi", "PrefillPlanInfo", FI, "include/flashinfer/attention/scheduler.cuh", r"^struct PrefillPlanInfo",
     "prefill plan 的输出：cta_tile_q、split 决策 + 各索引数组偏移。序列化成 15 个 int64。"),
    ("fi", "SingleDecodeParams", FI, "include/flashinfer/attention/default_decode_params.cuh", r"^struct SingleDecodeParams",
     "单请求 decode kernel 的参数包（__grid_constant__ 传入）。"),
    ("fi", "BatchDecodeParams", FI, "include/flashinfer/attention/default_decode_params.cuh", r"^struct BatchDecodeParams",
     "批 decode kernel 参数包：内嵌 paged_kv_t + plan 生成的 request_indices/kv_tile_indices 等。"),
    ("fi", "SinglePrefillParams", FI, "include/flashinfer/attention/default_prefill_params.cuh", r"^struct SinglePrefillParams",
     "单请求 prefill 参数包：q/k/v 连续布局 + group_size 快速除法。"),
    ("fi", "BatchPrefillPagedParams", FI, "include/flashinfer/attention/default_prefill_params.cuh", r"^struct BatchPrefillPagedParams",
     "批 paged prefill 参数包：qo_indptr + paged_kv_t + plan 索引数组。"),
    ("fa", "Qkv_params", FA, "hopper/flash.h", r"^struct Qkv_params",
     "FA3 的 QKV 指针与 stride 基类。"),
    ("fa", "Flash_fwd_params", FA, "hopper/flash.h", r"^struct Flash_fwd_params",
     "FA3 前向参数包：指针 + stride + split/调度器元数据。字段很多，浏览器里可搜索。"),
]

FIELD_RX = re.compile(
    r"^\s*(?:mutable\s+)?(?:const\s+)?(?:static\s+constexpr\s+)?"
    r"([A-Za-z_][\w:<>,\s\*&]*?)\s+([a-z_][\w]*)\s*(\[[^\]]*\])?\s*(=[^;]*)?;\s*(//.*)?$")


def scan_structs():
    out = []
    for prefix, name, repo, path, start_pat, note in STRUCTS:
        ls = lines(repo, path)
        start = None
        for i, l in enumerate(ls):
            if re.search(start_pat, l):
                start = i
                break
        if start is None:
            raise ValueError(f"struct start not found: {name}")
        # 找 struct 体：从 start 行开始数大括号
        depth = 0
        started = False
        fields = []
        for i in range(start, len(ls)):
            l = ls[i]
            code = l.split("//")[0]
            depth += code.count("{") - code.count("}")
            if "{" in code:
                started = True
            if started and depth == 1:
                m = FIELD_RX.match(l)
                if m and not re.search(r"\b(using|typedef|return|static_assert)\b", l):
                    typ = m.group(1).strip()
                    fname = m.group(2)
                    if typ and fname and not typ.endswith("(") and "(" not in typ:
                        # 排除函数声明行
                        if "(" not in l.split(";")[0]:
                            fields.append(dict(
                                name=fname, type=typ,
                                default=(m.group(4) or "").strip().lstrip("=").strip() or None,
                                line=i + 1))
            if started and depth <= 0:
                break
        out.append(dict(prefix=prefix, cls=name, loc=f"{prefix}:{path}:{start+1}",
                        note=note, fields=fields))
    return out


# ---------------------------------------------------------------- Python API 参数表
PY_FUNCS = [
    ("fi", "flashinfer/prefill.py", "BatchPrefillWithPagedKVCacheWrapper", "__init__"),
    ("fi", "flashinfer/prefill.py", "BatchPrefillWithPagedKVCacheWrapper", "plan"),
    ("fi", "flashinfer/prefill.py", "BatchPrefillWithRaggedKVCacheWrapper", "plan"),
    ("fi", "flashinfer/prefill.py", None, "single_prefill_with_kv_cache"),
    ("fi", "flashinfer/decode.py", "BatchDecodeWithPagedKVCacheWrapper", "__init__"),
    ("fi", "flashinfer/decode.py", "BatchDecodeWithPagedKVCacheWrapper", "_plan_impl"),
    ("fi", "flashinfer/decode.py", None, "single_decode_with_kv_cache"),
    ("fa", "hopper/flash_attn_interface.py", None, "flash_attn_func"),
    ("fa", "hopper/flash_attn_interface.py", None, "flash_attn_varlen_func"),
    ("fa", "hopper/flash_attn_interface.py", None, "flash_attn_with_kvcache"),
]


def default_repr(node):
    if node is None:
        return None
    try:
        return repr(ast.literal_eval(node))
    except Exception:
        return ast.unparse(node)


def scan_py_params():
    out = []
    for prefix, path, cls, func in PY_FUNCS:
        repo = FI if prefix == "fi" else FA
        tree = ast.parse(read(repo, path))
        # 找目标函数（类内取第一个同名；模块级取最后一个 overload 实现——装饰器最少的那个）
        candidates = []
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and cls and node.name == cls:
                for sub in node.body:
                    if isinstance(sub, ast.FunctionDef) and sub.name == func:
                        candidates.append(sub)
            elif isinstance(node, ast.FunctionDef) and cls is None and node.name == func:
                candidates.append(node)
        if not candidates:
            raise ValueError(f"py func not found: {path}:{cls}.{func}")
        # 模块级 @overload stub 的 body 只有 docstring/...；取 body 最长的
        fn = max(candidates, key=lambda f: len(ast.dump(f)))
        args = fn.args
        all_args = args.posonlyargs + args.args + args.kwonlyargs
        defaults = {}
        pos = args.posonlyargs + args.args
        if args.defaults:
            for a, d in zip(pos[-len(args.defaults):], args.defaults):
                defaults[a.arg] = d
        for a, d in zip(args.kwonlyargs, args.kw_defaults):
            if d is not None:
                defaults[a.arg] = d
        # docstring 里的参数说明
        doc = ast.get_docstring(fn) or ""
        docmap = {}
        cur = None
        for l in doc.splitlines():
            m = re.match(r"^\s{0,8}(\w+) : (.*)$", l)
            if m:
                cur = m.group(1)
                docmap[cur] = m.group(2).strip()
            elif cur and re.match(r"^\s{4,}", l) and l.strip():
                docmap[cur] += " " + l.strip()
        for a in all_args:
            if a.arg in ("self", "cls"):
                continue
            out.append(dict(
                prefix=prefix, api=(f"{cls}.{func}" if cls else func),
                name=a.arg,
                type=ast.unparse(a.annotation) if a.annotation else None,
                default=default_repr(defaults.get(a.arg)),
                required=a.arg not in defaults,
                doc=docmap.get(a.arg, "")[:400],
                loc=f"{prefix}:{path}:{a.lineno}"))
    return out


# ---------------------------------------------------------------- 环境变量
def scan_env():
    out = []
    seen = set()
    for sub in ("flashinfer/jit", "flashinfer"):
        base = os.path.join(FI, sub)
        for dp, _, fs in os.walk(base):
            if any(x in dp for x in ("/experimental/", "_backend", "jit-cache")):
                continue
            for f in fs:
                if not f.endswith(".py"):
                    continue
                p = os.path.join(dp, f)
                rel = os.path.relpath(p, FI)
                for i, l in enumerate(open(p, encoding="utf-8", errors="ignore"), 1):
                    for m in re.finditer(r"""(?:os\.getenv|os\.environ\.get|os\.environ\[)\(?\s*["'](FLASHINFER_[A-Z0-9_]+)["']\s*(?:,\s*([^)]+))?\)?""", l):
                        name = m.group(1)
                        if name in seen:
                            continue
                        seen.add(name)
                        d = (m.group(2) or "").strip().rstrip(")") or None
                        out.append(dict(name=name, default=d, loc=f"fi:{rel}:{i}"))
            if sub == "flashinfer":
                break  # 只扫顶层文件，不递归整个包
        if sub == "flashinfer":
            break
    # 顶层 flashinfer/*.py（非递归）
    for f in sorted(os.listdir(os.path.join(FI, "flashinfer"))):
        if not f.endswith(".py"):
            continue
        rel = f"flashinfer/{f}"
        for i, l in enumerate(open(os.path.join(FI, rel), encoding="utf-8", errors="ignore"), 1):
            for m in re.finditer(r"""(?:os\.getenv|os\.environ\.get|os\.environ\[)\(?\s*["'](FLASHINFER_[A-Z0-9_]+)["']\s*(?:,\s*([^)]+))?\)?""", l):
                name = m.group(1)
                if name in seen:
                    continue
                seen.add(name)
                d = (m.group(2) or "").strip().rstrip(")") or None
                out.append(dict(name=name, default=d, loc=f"fi:{rel}:{i}"))
    return out


# ---------------------------------------------------------------- CLI 子命令
def scan_cli():
    out = []
    p = "flashinfer/__main__.py"
    for i, l in enumerate(lines(FI, p), 1):
        m = re.search(r'@cli\.command\("([^"]+)"\)', l)
        if m:
            out.append(dict(name=m.group(1), loc=f"fi:{p}:{i}"))
    return out


# ---------------------------------------------------------------- FA3 tile 尺寸表（从源码分支解析）
def scan_tile_table():
    """解析 tile_size_fwd_sm90 的 if/return 结构 → 结构化表。
    跳过注释行；跟踪 headdim / headdim_v 分支条件。"""
    src = read(FA, "hopper/tile_size.h")
    ls = src.splitlines()
    start = next(i for i, l in enumerate(ls) if "tile_size_fwd_sm90(" in l and "constexpr" in l)
    rows = []
    element_size = None
    headdim_cond = None
    extra = ""
    for i in range(start, min(start + 50, len(ls))):
        l = ls[i]
        if l.strip().startswith("//"):
            continue
        indent = len(l) - len(l.lstrip())
        if re.search(r"if \(element_size == 2\)", l):
            element_size = "16-bit (fp16/bf16)"
            continue
        if re.search(r"^\s*\} else \{", l):
            if indent <= 4:
                # 外层 else：element_size != 2 → 8-bit 分支
                element_size = "8-bit (fp8)"
                headdim_cond = None
                extra = ""
            elif indent <= 8:
                # headdim 链的兜底 else（>192）
                headdim_cond = ">192"
                extra = ""
            elif extra:
                # headdim_v 子分支的兜底 else
                extra = " 且 headdim_v 为其它值"
            continue
        m = re.search(r"if \(headdim <= (\d+)\)", l)
        if m:
            headdim_cond = f"≤{m.group(1)}"
            extra = ""
            continue
        mv = re.search(r"if \(headdim_v == (\d+)\)", l)
        if mv:
            extra = f" 且 headdim_v=={mv.group(1)}"
            continue
        mv2 = re.search(r"else if \(headdim_v == (\d+)\)", l)
        if mv2:
            extra = f" 且 headdim_v=={mv2.group(1)}"
            continue
        m2 = re.search(r"return \{([^}]+)\};", l)
        if m2 and headdim_cond:
            rows.append(dict(dtype=element_size, headdim=headdim_cond + extra,
                             expr=m2.group(1).strip(), loc=f"fa:hopper/tile_size.h:{i+1}"))
    return rows


# ---------------------------------------------------------------- 关键常量（带行号）
CONSTANTS = [
    ("fi", "include/flashinfer/attention/prefill.cuh", r"static constexpr int kMaxSmemPerBlockOptin", "编译期每 block 共享内存上限（SM80+ 99KB / 老架构 64KB）"),
    ("fi", "include/flashinfer/attention/scheduler.cuh", r"int num_blocks_per_sm = 2;", "prefill plan 假设每 SM 驻留 2 个 CTA"),
    ("fi", "include/flashinfer/attention/decode.cuh", r"if \(seq_len <= 256 \|\| tmp == nullptr\)", "single decode 不 split 的阈值：seq_len≤256"),
    ("fi", "include/flashinfer/attention/decode.cuh", r"uint32_t kv_chunk_size = max\(ceil_div\(seq_len, max_num_kv_chunks\), 256\);", "single decode split 后每 chunk 至少 256 token"),
    ("fi", "include/flashinfer/attention/scheduler.cuh", r"std::max\(\(unsigned int\)128 / \(unsigned int\)page_size, \(unsigned int\)1U\)", "decode split 每 chunk 至少 128 token（换算成页）"),
    ("fi", "include/flashinfer/attention/scheduler.cuh", r"const uint32_t min_kv_chunk_size = std::max\(\(128 / page_size\), 1U\);", "prefill split 每 chunk 至少 128 token（换算成页）"),
    ("fa", "hopper/heuristics.h", r"int const size_l2 = 50 \* 1024 \* 1024;", "FA3 split 启发式假设 L2 = 50MB"),
    ("fa", "hopper/heuristics.h", r"if \(total_mblocks >= 0.8f \* num_SMs\)", "FA3：CTA 数 ≥ 80% SM 数就不 split"),
    ("fa", "hopper/heuristics.h", r"if \(efficiency\[num_splits - 1\] >= 0.85 \* max_efficiency\)", "FA3：取达到最优波效率 85% 的最小 split 数"),
    ("fa", "hopper/flash_api.cpp", r"params.num_sm = at::cuda::getCurrentDeviceProperties\(\)->multiProcessorCount - sm_margin;", "sm_margin 从 SM 总数里扣除"),
    ("fi", "flashinfer/decode.py", r"\(8 \* 1024 \* 1024,\), dtype=torch.uint8, device=self.device", "decode wrapper 内部 int workspace 固定 8MB"),
]


def scan_constants():
    out = []
    for prefix, path, pat, note in CONSTANTS:
        repo = FI if prefix == "fi" else FA
        ls = lines(repo, path)
        hit = next((i for i, l in enumerate(ls, 1) if re.search(pat, l)), None)
        if hit is None:
            raise ValueError(f"constant not found: {path} ~ {pat}")
        out.append(dict(name=pat, note=note, loc=f"{prefix}:{path}:{hit}",
                        code=ls[hit - 1].strip()[:160]))
    return out


# ---------------------------------------------------------------- dispatch 宏展开记录
MACROS = [
    ("fi", "include/flashinfer/utils.cuh", "DISPATCH_GQA_GROUP_SIZE",
     "运行时 group_size → 编译期常量 GROUP_SIZE ∈ {1,2,3,4,6,8,16}，每个分支实例化一份 kernel"),
    ("fi", "include/flashinfer/utils.cuh", "DISPATCH_NUM_MMA_KV",
     "max_mma_kv → NUM_MMA_KV ∈ {8,4,2,1}（向下取档），决定 CTA_TILE_KV = NUM_MMA_KV×NUM_WARPS_KV×16"),
    ("fi", "include/flashinfer/utils.cuh", "DISPATCH_COMPUTE_CAP_DECODE_NUM_STAGES_SMEM",
     "SM80+ → NUM_STAGES_SMEM=2（双缓冲），更老 → 1"),
    ("fi", "include/flashinfer/utils.cuh", "FLASHINFER_CUDA_CALL",
     "NDEBUG 未定义时打印错误文件行号并 return e；定义了则静默 return e"),
]


def scan_macros():
    out = []
    for prefix, path, name, note in MACROS:
        repo = FI if prefix == "fi" else FA
        ls = lines(repo, path)
        hit = next((i for i, l in enumerate(ls, 1)
                    if l.startswith(f"#define {name}")), None)
        if hit is None:
            raise ValueError(f"macro not found: {name}")
        # 抓宏体（连续反斜杠行）
        body = []
        j = hit - 1
        while j < len(ls):
            body.append(ls[j])
            if not ls[j].rstrip().endswith("\\"):
                break
            j += 1
        out.append(dict(name=name, note=note, loc=f"{prefix}:{path}:{hit}",
                        body="\n".join(body)[:2400]))
    return out


def main():
    facts = dict(
        meta=scan_meta(),
        symbols=scan_symbols(),
        structs=scan_structs(),
        pyParams=scan_py_params(),
        envVars=scan_env(),
        cli=scan_cli(),
        tileTable=scan_tile_table(),
        constants=scan_constants(),
        macros=scan_macros(),
    )
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(facts, f, ensure_ascii=False, indent=1)
    print(f"facts.json written: {len(facts['symbols'])} symbols, "
          f"{len(facts['structs'])} structs, {len(facts['pyParams'])} py params, "
          f"{len(facts['envVars'])} env vars, {len(facts['cli'])} cli cmds, "
          f"{len(facts['tileTable'])} tile rows, {len(facts['constants'])} constants, "
          f"{len(facts['macros'])} macros")


if __name__ == "__main__":
    main()