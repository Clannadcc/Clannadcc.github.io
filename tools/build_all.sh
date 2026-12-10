#!/usr/bin/env bash
# 一键重建 kubevirt-internals 的全部数据与页面资源。
#
# 为什么需要这个脚本：数据来自 5 个扫描器，任何一个忘了重跑，
# 页面上的数字就会和源码不一致。而 build_data.py 只校验「引用能不能解析」，
# 校验不了「这个数字是不是最新扫出来的」。所以顺序必须固定。
#
# 用法:
#   tools/build_all.sh                 # 用默认仓库路径
#   KUBEVIRT_REPO=~/git/kubevirt tools/build_all.sh
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
REPO="${KUBEVIRT_REPO:-$HOME/git/kubevirt}"
DATA="$ROOT/source/course/kubevirt-internals/data"

if [ ! -d "$REPO" ]; then
  echo "找不到源码仓库: $REPO" >&2
  echo "设置 KUBEVIRT_REPO 指向 kubevirt 的 clone 目录。" >&2
  exit 1
fi

mkdir -p "$DATA"
cd "$HERE"

step() { printf '\n\033[1m== %s ==\033[0m\n' "$1"; }

step "1/6 仓库扫描（入口、模块体量、核心类型、默认值）"
python3 scan_kubevirt.py --repo "$REPO" --out "$DATA/facts.json"

step "2/6 主流程 13 段校验"
python3 scan_flow.py --repo "$REPO" --out "$DATA/flow.json"

step "3/6 Pod 创建闸门逐行解析"
python3 scan_pod_gates.py --repo "$REPO" --out "$DATA/pod_gates.json"

step "4/6 命令行参数（两种 flag 注册器）"
python3 scan_params.py --repo "$REPO" --out "$DATA/params.json"

step "5/6 feature gate"
python3 scan_gates.py --repo "$REPO" --out "$DATA/gates.json"

step "6/6 Configurator 流水线 / virtctl 子命令 / 路由与测试文件计数"
python3 scan_configurators.py --repo "$REPO" --out "$DATA/configurators.json"

step "装配 + 逐条校验引用"
cd "$ROOT"
python3 tools/build_data.py

step "生成索引文章"
python3 tools/gen_post_kubevirt.py

printf '\n\033[1m完成。\033[0m产物:\n'
printf '  source/course/kubevirt-internals/assets/data.js\n'
printf '  source/_posts/kubevirt-internals.md\n'
printf '\n下一步: npx hexo clean && npx hexo generate && node tools/audit_render.js\n'