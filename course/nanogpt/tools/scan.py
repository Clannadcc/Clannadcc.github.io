#!/usr/bin/env python3
"""
nanoGPT 源码课 · 结构性事实扫描器
所有行号 / 默认值 / 字段表都从这里生成，禁止手抄。
输出: data/facts.json
基线: ~/git/nanoGPT (commit 3adf61e, 2025-11-12)
"""
import ast
import json
import os
import re
import subprocess
import sys

REPO = os.path.expanduser("~/git/nanoGPT")
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "facts.json")

CORE_FILES = ["model.py", "train.py", "sample.py", "configurator.py", "bench.py"]


def read_src(path):
    with open(os.path.join(REPO, path), encoding="utf-8") as f:
        return f.read()


def git_info():
    commit = subprocess.check_output(
        ["git", "-C", REPO, "log", "-1", "--format=%h %ad", "--date=short"], text=True
    ).strip()
    return commit


def scan_classes(path):
    """提取类定义：行号、方法行号、docstring 首行"""
    src = read_src(path)
    tree = ast.parse(src)
    classes = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            methods = []
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    doc = ast.get_docstring(item)
                    methods.append({
                        "name": item.name,
                        "line": item.lineno,
                        "end": item.end_lineno,
                        "doc": (doc.splitlines()[0] if doc else None),
                        "args": [a.arg for a in item.args.args],
                    })
            doc = ast.get_docstring(node)
            bases = [ast.unparse(b) for b in node.bases]
            classes.append({
                "name": node.name,
                "line": node.lineno,
                "end": node.end_lineno,
                "bases": bases,
                "doc": doc,
                "methods": methods,
            })
    return classes


def scan_functions(path):
    """提取模块级函数"""
    tree = ast.parse(read_src(path))
    funcs = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            doc = ast.get_docstring(node)
            funcs.append({
                "name": node.name,
                "line": node.lineno,
                "end": node.end_lineno,
                "doc": (doc.splitlines()[0] if doc else None),
            })
    return funcs


def scan_dataclass_fields(path, clsname):
    """GPTConfig 字段表: 名称/类型/默认值/行号/行尾注释"""
    src = read_src(path)
    lines = src.splitlines()
    tree = ast.parse(src)
    fields = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == clsname:
            for item in node.body:
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    ln = item.lineno
                    raw = lines[ln - 1]
                    comment = raw.split("#", 1)[1].strip() if "#" in raw else None
                    fields.append({
                        "name": item.target.id,
                        "type": ast.unparse(item.annotation),
                        "default": ast.unparse(item.value) if item.value else None,
                        "line": ln,
                        "comment": comment,
                    })
    return fields


def scan_module_globals(path):
    """train.py / sample.py / bench.py 的模块级配置变量: 名称/默认值表达式/行号/行尾注释"""
    src = read_src(path)
    lines = src.splitlines()
    tree = ast.parse(src)
    out = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name.startswith("_"):
                continue
            # 只收录字面量或简单表达式（int/float/bool/str/条件表达式/乘法）
            if isinstance(node.value, (ast.Constant, ast.BinOp, ast.IfExp)):
                ln = node.lineno
                raw = lines[ln - 1]
                comment = raw.split("#", 1)[1].strip() if "#" in raw else None
                out.append({
                    "name": name,
                    "default_expr": ast.unparse(node.value),
                    "line": ln,
                    "comment": comment,
                })
    return out


def scan_named_lines(path, patterns):
    """按正则定位关键语句行号（用于调用链引用），返回 {label: {line, text}}"""
    lines = read_src(path).splitlines()
    found = {}
    for label, pat in patterns.items():
        rx = re.compile(pat)
        for i, l in enumerate(lines, 1):
            if rx.search(l):
                found[label] = {"line": i, "text": l.strip()}
                break
        if label not in found:
            found[label] = None  # 未确认标记，绝不编造
    return found


def scan_init_members(path, clsname):
    """解析类 __init__ 中 self.X = ... 赋值：成员名/RHS 源码/行号/行尾注释"""
    src = read_src(path)
    lines = src.splitlines()
    tree = ast.parse(src)
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == clsname:
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == "__init__":
                    for st in ast.walk(item):
                        if isinstance(st, ast.Assign):
                            for t in st.targets:
                                if (isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name)
                                        and t.value.id == "self"):
                                    ln = st.lineno
                                    comment = lines[ln - 1].split("#", 1)[1].strip() if "#" in lines[ln - 1] else None
                                    out.append({
                                        "name": t.attr,
                                        "rhs": ast.unparse(st.value),
                                        "line": ln,
                                        "comment": comment,
                                    })
    return out


def scan_dict_keys(path, varname):
    """解析指定 dict 字面量赋值的键列表（如 checkpoint / meta）"""
    src = read_src(path)
    tree = ast.parse(src)
    lines = src.splitlines()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == varname for t in node.targets
        ) and isinstance(node.value, ast.Dict):
            keys = []
            for k, v in zip(node.value.keys, node.value.values):
                if k is None:
                    continue
                keys.append({
                    "key": ast.literal_eval(k),
                    "value_expr": ast.unparse(v),
                    "line": k.lineno,
                })
            return keys
    return None


def scan_config_files():
    """config/*.py 覆盖项解析"""
    out = []
    cdir = os.path.join(REPO, "config")
    for fn in sorted(os.listdir(cdir)):
        if not fn.endswith(".py"):
            continue
        src = open(os.path.join(cdir, fn), encoding="utf-8").read()
        tree = ast.parse(src)
        overrides = []
        lines = src.splitlines()
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                ln = node.lineno
                comment = lines[ln - 1].split("#", 1)[1].strip() if "#" in lines[ln - 1] else None
                overrides.append({
                    "name": node.targets[0].id,
                    "value": ast.unparse(node.value),
                    "line": ln,
                    "comment": comment,
                })
        out.append({"file": f"config/{fn}", "overrides": overrides})
    return out


def scan_repo_stats():
    """仓库文件统计"""
    stats = {}
    py_files = []
    for root, dirs, files in os.walk(REPO):
        dirs[:] = [d for d in dirs if d != ".git"]
        for f in files:
            if f.endswith(".py"):
                p = os.path.relpath(os.path.join(root, f), REPO)
                n = sum(1 for _ in open(os.path.join(root, f), encoding="utf-8", errors="replace"))
                py_files.append({"path": p, "lines": n})
    py_files.sort(key=lambda x: -x["lines"])
    stats["py_files"] = py_files
    stats["py_total_lines"] = sum(x["lines"] for x in py_files)
    stats["py_file_count"] = len(py_files)
    return stats


def scan_pretrained_table():
    """from_pretrained 中 GPT-2 四档规格表（AST 解析 dict 字面量）"""
    src = read_src("model.py")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "config_args" for t in node.targets
        ):
            # config_args = { ... }[model_type]
            d = node.value.value if isinstance(node.value, ast.Subscript) else node.value
            rows = []
            lines = src.splitlines()
            for k, v in zip(d.keys, d.values):
                variant = ast.literal_eval(k)
                if isinstance(v, ast.Call):  # dict(n_layer=12, ...) 形式
                    spec = {kw.arg: ast.literal_eval(kw.value) for kw in v.keywords}
                else:  # {...} 字面量形式
                    spec = {ast.literal_eval(kk): ast.literal_eval(vv) for kk, vv in zip(v.keys, v.values)}
                ln = k.lineno
                comment = lines[ln - 1].split("#", 1)[1].strip() if "#" in lines[ln - 1] else None
                rows.append({"variant": variant, **spec, "line": ln, "params_comment": comment})
            return rows
    return None


def main():
    facts = {
        "repo": "karpathy/nanoGPT",
        "commit": git_info(),
        "stats": scan_repo_stats(),
        "classes": {f: scan_classes(f) for f in ["model.py"]},
        "functions": {f: scan_functions(f) for f in ["train.py", "sample.py", "bench.py", "configurator.py"]},
        "gptconfig_fields": scan_dataclass_fields("model.py", "GPTConfig"),
        "init_members": {c: scan_init_members("model.py", c)
                         for c in ["LayerNorm", "CausalSelfAttention", "MLP", "Block", "GPT"]},
        "checkpoint_keys": scan_dict_keys("train.py", "checkpoint"),
        "meta_keys": scan_dict_keys("data/shakespeare_char/prepare.py", "meta"),
        "train_globals": scan_module_globals("train.py"),
        "sample_globals": scan_module_globals("sample.py"),
        "bench_globals": scan_module_globals("bench.py"),
        "config_files": scan_config_files(),
        "pretrained_variants": scan_pretrained_table(),
        "anchors": {
            "model.py": scan_named_lines("model.py", {
                "qkv_proj": r"self\.c_attn = nn\.Linear",
                "qkv_split": r"q, k, v\s*=\s*self\.c_attn\(x\)\.split",
                "head_reshape": r"k = k\.view\(B, T, self\.n_head",
                "flash_check": r"self\.flash = hasattr",
                "flash_call": r"scaled_dot_product_attention\(q, k, v",
                "manual_scale": r"att = \(q @ k\.transpose",
                "causal_mask": r"att = att\.masked_fill",
                "softmax": r"att = F\.softmax\(att",
                "att_v": r"y = att @ v",
                "head_merge": r"y = y\.transpose\(1, 2\)\.contiguous",
                "out_proj": r"y = self\.resid_dropout\(self\.c_proj\(y\)\)",
                "mlp_fc": r"self\.c_fc\s*=\s*nn\.Linear",
                "gelu": r"self\.gelu\s*=\s*nn\.GELU",
                "residual_attn": r"x = x \+ self\.attn\(self\.ln_1\(x\)\)",
                "residual_mlp": r"x = x \+ self\.mlp\(self\.ln_2\(x\)\)",
                "wte": r"wte = nn\.Embedding",
                "wpe": r"wpe = nn\.Embedding",
                "blocks": r"h = nn\.ModuleList",
                "ln_f": r"ln_f = LayerNorm",
                "lm_head": r"self\.lm_head = nn\.Linear",
                "weight_tying": r"self\.transformer\.wte\.weight = self\.lm_head\.weight",
                "scaled_init": r"std=0\.02/math\.sqrt\(2 \* config\.n_layer\)",
                "tok_emb": r"tok_emb = self\.transformer\.wte\(idx\)",
                "pos_emb": r"pos_emb = self\.transformer\.wpe\(pos\)",
                "emb_add": r"x = self\.transformer\.drop\(tok_emb \+ pos_emb\)",
                "block_loop": r"for block in self\.transformer\.h",
                "final_norm": r"x = self\.transformer\.ln_f\(x\)",
                "loss": r"loss = F\.cross_entropy",
                "infer_last": r"logits = self\.lm_head\(x\[:, \[-1\], :\]\)",
                "crop": r"def crop_block_size",
                "transpose_weights": r"transposed = \[",
                "decay_split": r"decay_params = \[p for n, p in param_dict",
                "fused_adamw": r"use_fused = fused_available and device_type",
                "mfu_formula": r"flops_per_token = 6\*N \+ 12\*L\*H\*Q\*T",
                "a100_peak": r"flops_promised = 312e12",
                "gen_crop": r"idx_cond = idx if idx\.size\(1\)",
                "gen_temp": r"logits = logits\[:, -1, :\] / temperature",
                "gen_topk": r"v, _ = torch\.topk\(logits",
                "gen_softmax": r"probs = F\.softmax\(logits",
                "gen_sample": r"idx_next = torch\.multinomial",
                "gen_append": r"idx = torch\.cat\(\(idx, idx_next\)",
                "ln_no_bias": r"self\.bias = nn\.Parameter\(torch\.zeros\(ndim\)\) if bias else None",
                "ln_forward": r"return F\.layer_norm",
            }),
            "train.py": scan_named_lines("train.py", {
                "ddp_detect": r"ddp = int\(os\.environ\.get\('RANK'",
                "init_pg": r"init_process_group\(backend=backend\)",
                "grad_accum_split": r"gradient_accumulation_steps //= ddp_world_size",
                "tokens_per_iter": r"tokens_per_iter = gradient_accumulation_steps \* ddp_world_size",
                "seed": r"torch\.manual_seed\(1337 \+ seed_offset\)",
                "tf32": r"torch\.backends\.cuda\.matmul\.allow_tf32 = True",
                "autocast": r"ctx = nullcontext\(\) if device_type == 'cpu'",
                "memmap_train": r"data = np\.memmap\(os\.path\.join\(data_dir, 'train\.bin'\)",
                "random_ix": r"ix = torch\.randint\(len\(data\) - block_size",
                "xy_shift": r"y = torch\.stack\(\[torch\.from_numpy\(\(data\[i\+1:i\+1\+block_size\]\)",
                "pin_memory": r"x, y = x\.pin_memory\(\)\.to\(device, non_blocking=True\)",
                "meta_pickle": r"meta_path = os\.path\.join\(data_dir, 'meta\.pkl'\)",
                "scratch_vocab": r"model_args\['vocab_size'\] = meta_vocab_size",
                "resume_load": r"checkpoint = torch\.load\(ckpt_path",
                "orig_mod_fix": r"unwanted_prefix = '_orig_mod\.'",
                "crop_call": r"model\.crop_block_size\(block_size\)",
                "grad_scaler": r"scaler = torch\.cuda\.amp\.GradScaler",
                "configure_opt": r"optimizer = model\.configure_optimizers",
                "compile": r"model = torch\.compile\(model\)",
                "ddp_wrap": r"model = DDP\(model, device_ids=\[ddp_local_rank\]\)",
                "estimate_loss": r"def estimate_loss",
                "lr_warmup": r"return learning_rate \* \(it \+ 1\) / \(warmup_iters \+ 1\)",
                "lr_cosine": r"coeff = 0\.5 \* \(1\.0 \+ math\.cos\(math\.pi \* decay_ratio\)\)",
                "lr_set": r"lr = get_lr\(iter_num\) if decay_lr else learning_rate",
                "eval_trigger": r"if iter_num % eval_interval == 0 and master_process",
                "save_ckpt": r"torch\.save\(checkpoint, os\.path\.join\(out_dir, 'ckpt\.pt'\)\)",
                "micro_loop": r"for micro_step in range\(gradient_accumulation_steps\)",
                "no_sync": r"model\.require_backward_grad_sync = \(micro_step",
                "loss_scale": r"loss = loss / gradient_accumulation_steps",
                "prefetch": r"X, Y = get_batch\('train'\)",
                "backward": r"scaler\.scale\(loss\)\.backward\(\)",
                "clip": r"torch\.nn\.utils\.clip_grad_norm_\(model\.parameters\(\), grad_clip\)",
                "opt_step": r"scaler\.step\(optimizer\)",
                "zero_grad": r"optimizer\.zero_grad\(set_to_none=True\)",
                "mfu_ema": r"running_mfu = mfu if running_mfu == -1\.0 else 0\.9\*running_mfu",
                "log_print": r"print\(f\"iter \{iter_num\}: loss",
                "max_iters_break": r"if iter_num > max_iters",
                "destroy_pg": r"destroy_process_group\(\)",
                "configurator_exec": r"exec\(open\('configurator\.py'\)\.read\(\)\)",
            }),
            "sample.py": scan_named_lines("sample.py", {
                "tiktoken": r"enc = tiktoken\.get_encoding\(\"gpt2\"\)",
                "meta_encode": r"stoi, itos = meta\['stoi'\], meta\['itos'\]",
                "file_prompt": r"if start\.startswith\('FILE:'\)",
                "generate_call": r"y = model\.generate\(x, max_new_tokens",
                "eval_mode": r"model\.eval\(\)",
            }),
            "configurator.py": scan_named_lines("configurator.py", {
                "config_file": r"config_file = arg",
                "exec_file": r"exec\(open\(config_file\)\.read\(\)\)",
                "kv_parse": r"key, val = arg\.split\('='\)",
                "literal_eval": r"attempt = literal_eval\(val\)",
                "type_check": r"assert type\(attempt\) == type\(globals\(\)\[key\]\)",
                "override": r"globals\(\)\[key\] = attempt",
                "unknown_key": r"raise ValueError\(f\"Unknown config key",
            }),
        },
    }

    # 未确认项显式列出
    unconfirmed = []
    for f, anchors in facts["anchors"].items():
        for label, v in anchors.items():
            if v is None:
                unconfirmed.append(f"{f}:{label}")
    facts["unconfirmed_anchors"] = unconfirmed

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(facts, f, ensure_ascii=False, indent=1)
    print(f"facts.json written: {OUT}")
    print(f"commit: {facts['commit']}")
    print(f"py files: {facts['stats']['py_file_count']}, lines: {facts['stats']['py_total_lines']}")
    print(f"gptconfig fields: {len(facts['gptconfig_fields'])}")
    print(f"train globals: {len(facts['train_globals'])}")
    print(f"anchors: {sum(len(v) for v in facts['anchors'].values())}, unconfirmed: {unconfirmed}")
    for f, cls in facts["classes"].items():
        for c in cls:
            print(f"  class {c['name']} {f}:{c['line']}-{c['end']} methods={len(c['methods'])}")


if __name__ == "__main__":
    main()