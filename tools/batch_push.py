#!/usr/bin/env python3
"""
分批推送 .deploy_git 到 gh-pages。

背景：工程环境里 git push 全量对象（~9MB / 300+ 对象）会在 TLS 层被切断
（unexpected eof / HTTP2 framing / 408 轮番出现）。整包推不动，但小包能过。

做法：以远端 gh-pages 头部的树为基线，用 update-index 把变更文件逐批打进
索引，每批 write-tree + commit-tree 生成一个提交并立即推送。每次传输只含
该批的增量对象，量级 20~40 个，不至于被掐断。

任何一批失败就整体停下，保留已推成功的部分（它们是远端历史的一部分，
下次可以从新的远端头部继续）。
"""
import os
import subprocess
import sys

REPO = "/Users/clannad/git/hexo/.deploy_git"
TARGET = "deploy-new"          # 内容正确的本地分支
REMOTE_REF = "origin/gh-pages"  # 远端基线
BRANCH = "gh-pages"             # 推送目标分支
BATCH = 25

ENV = {k: v for k, v in os.environ.items()
       if k.lower() not in ("http_proxy", "https_proxy", "all_proxy")}
ENV["HTTPS_PROXY"] = "http://127.0.0.1:7897"
ENV["HTTP_PROXY"] = "http://127.0.0.1:7897"

GIT_OPTS = ["-c", "http.version=HTTP/1.1",
            "-c", "http.postBuffer=524288000",
            "-c", "http.lowSpeedLimit=1000",
            "-c", "http.lowSpeedTime=60"]


def git(*args, check=True):
    p = subprocess.run(["git"] + list(args), cwd=REPO, env=ENV,
                       capture_output=True, text=True)
    if check and p.returncode != 0:
        print("!! git %s 失败:\n%s" % (" ".join(args), p.stderr.strip()))
        sys.exit(1)
    return p.stdout.strip()


def changes():
    """返回 (path, mode, blob, deleted) 列表。"""
    # --no-abbrev 必需：git diff 默认输出缩写哈希，update-index 要完整 40 位
    out = git("diff", "--raw", "--no-abbrev", "-z", REMOTE_REF, TARGET)
    items, parts = [], out.split("\0")
    i = 0
    while i < len(parts):
        meta = parts[i]
        if not meta.startswith(":"):
            i += 1
            continue
        fields = meta[1:].split()
        _old_mode, new_mode, _old_sha, new_sha, status = fields[:5]
        path = parts[i + 1]
        deleted = status.startswith("D")
        items.append((path, new_mode, new_sha, deleted))
        i += 2
    return items


def main():
    # 先同步远端，基线必须是远端当前头部，否则 --force 会覆盖别人的提交
    print("拉取远端 %s ..." % BRANCH)
    git("fetch", "-q", "origin", BRANCH)

    todo = changes()
    print("待推送变更: %d 个文件" % len(todo))
    if not todo:
        print("无变更，退出")
        return

    base = git("rev-parse", REMOTE_REF)
    final_tree = git("rev-parse", "%s^{tree}" % TARGET)
    print("基线 %s → 目标树 %s" % (base[:8], final_tree[:8]))

    total = (len(todo) + BATCH - 1) // BATCH
    parent = base
    done = 0

    # 从基线树开始建立索引
    git("read-tree", base)

    for n in range(total):
        chunk = todo[n * BATCH:(n + 1) * BATCH]
        for path, mode, sha, deleted in chunk:
            if deleted:
                git("update-index", "--force-remove", "--", path, check=False)
            else:
                git("update-index", "--add", "--cacheinfo",
                    "%s,%s,%s" % (mode, sha, path))

        tree = git("write-tree")
        msg = "deploy: batch %d/%d (%d files)" % (n + 1, total, len(chunk))
        parent = git("commit-tree", tree, "-p", parent, "-m", msg)
        done += len(chunk)
        print("  [%d/%d] %s  %d 文件  → %s"
              % (n + 1, total, parent[:8], done, chunk[0][0]))

        p = subprocess.run(
            ["git"] + GIT_OPTS + ["push", "origin", "%s:refs/heads/%s" % (parent, BRANCH), "--force"],
            cwd=REPO, env=ENV, capture_output=True, text=True)
        if p.returncode != 0:
            print("  !! 推送失败: %s" % (p.stderr.strip().splitlines() or ["?"])[-1])
            print("  !! 已成功推送 %d/%d 个文件，远端停在 %s"
                  % (done - len(chunk), len(todo), parent[:8]))
            print("  !! 重跑本脚本可从新远端头部继续")
            sys.exit(1)
        print("        pushed")

    final = git("rev-parse", "%s^{tree}" % parent)
    if final != final_tree:
        print("!! 警告：最终树 %s 与目标树 %s 不一致" % (final[:8], final_tree[:8]))
        sys.exit(1)
    print("\n全部推送完成，远端 %s = %s" % (BRANCH, parent))


if __name__ == "__main__":
    main()