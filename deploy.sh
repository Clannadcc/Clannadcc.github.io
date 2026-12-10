#!/usr/bin/env bash
# 构建并发布到 GitHub Pages（COOLMSF/COOLMSF.github.io 的 main 分支）。
#
# 用法：
#   ./deploy.sh            构建 + 发布
#   ./deploy.sh --build    只构建，不发布
#
# 发布用的是 hexo-deployer-git，它会强推 public/ 到远端 main。
# 因此发布前必须确认：远端 main 上的内容就是本站的构建产物，没有手工提交的其它文件。
# 本仓库 /Users/clannad/git/blog 是发布前的快照，出问题可以从那里回滚。

set -euo pipefail
cd "$(dirname "$0")"

BUILD_ONLY=0
[[ "${1:-}" == "--build" ]] && BUILD_ONLY=1

echo "==> 清理 public/ 与缓存"
# 注意：不要用 hexo clean，它在受限环境下删除目录会失败并留下半删除的 public/
rm -rf public db.json

echo "==> 迁移内容（从线上 api/*.json 还原为 Markdown）"
if [[ -d /Users/clannad/git/blog ]]; then
  python3 tools/migrate.py --src /Users/clannad/git/blog --dst .
else
  echo "    跳过：未找到 /Users/clannad/git/blog 快照，使用现有 source/"
fi

echo "==> 生成站点"
# 已知问题：butterfly 4.13 的 post.styl 里 @extend .fontawesomeIcon 在当前环境的
# stylus 上会间歇性失败（Render HTML failed），表现是 21 篇文章页写成 0 字节。
# 观察到的规律是失败/成功交替出现，所以固定重试，并用空文件数作为成功判据。
# 重试 4 次仍失败则中止，绝不发布残缺站点。
GEN_OK=0
for attempt in 1 2 3 4; do
  rm -rf public db.json
  npx hexo generate -c 4 > /tmp/hexo-gen.log 2>&1 || true
  EMPTY=$(find public -name '*.html' -size 0 2>/dev/null | wc -l | tr -d ' ')
  ERRS=$(grep -c 'Render HTML failed' /tmp/hexo-gen.log 2>/dev/null || true)
  if [ "$EMPTY" = "0" ] && [ "$ERRS" = "0" ]; then
    echo "    第 $attempt 次构建成功"
    GEN_OK=1
    break
  fi
  echo "    第 $attempt 次构建失败（0 字节页面 $EMPTY 个，渲染错误 $ERRS 条），重试"
done

if [ "$GEN_OK" != "1" ]; then
  echo "    !! 连续 4 次构建失败，中止。日志：/tmp/hexo-gen.log"
  grep -m3 -A3 'Render HTML failed' /tmp/hexo-gen.log || true
  exit 1
fi

echo "==> 自检"
python3 tools/check_links.py

if [[ $BUILD_ONLY -eq 1 ]]; then
  echo "==> 仅构建完成：public/"
  exit 0
fi

echo "==> 发布到 GitHub Pages"
npx hexo deploy

echo "==> 完成。等待 GitHub Pages 生效（通常 1-2 分钟）"
echo "    https://coolmsf.github.io"
