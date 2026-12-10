#!/usr/bin/env python3
"""修 butterfly 主题的 source/css/_layout/ 目录名，避开 hexo 的 view 误匹配。

现象
----
`hexo generate` 会随机把 21 篇文章页写成 0 字节，日志里是：

    ERROR Render HTML failed: post/hello-world.html
    Error: .../hexo-theme-butterfly/layout/post.styl:208:16
        @extend .fontawesomeIcon
    Failed to @extend ".fontawesomeIcon"

注意报错路径是 layout/post.styl——这个文件在磁盘上根本不存在。

根因
----
hexo 的主题文件处理链里，view 处理器用 `Pattern('layout/*path')` 匹配文件
（node_modules/hexo/dist/theme/processors/view.js）。`*path` 展开成 `(.*)?`
且两端没有锚点，所以是**子串匹配**：

    source/css/_layout/post.styl   ← 含有 "_layout/"，被当成 layout/ 视图
    -> 匹配结果 params.path = "post.styl"
    -> setView("post.styl", ...)，注册为 views["post"][".styl"]

而真正的模板是 layout/post.pug → views["post"][".pug"]。
两者共用 views["post"] 这个 key。文章页渲染时 `layout: post` 走
getView("post")，该函数在无扩展名时返回 `views[name][Object.keys(views)[0]]`
——也就是"先注册的那个"。谁先注册取决于主题目录的文件遍历顺序，于是表现成
成功/失败随机交替。命中 .styl 时，hexo 拿 stylus 去渲染一个 CSS 片段，
`@extend .fontawesomeIcon` 的定义在 _global/function.styl 里，单文件编译必然
失败，页面写成 0 字节。

为什么不改用展开 @extend
------------------------
试过把 `@extend .fontawesomeIcon` 就地展开成属性声明。这样 _layout/post.styl
变成合法可编译的 stylus，不再报错——但文章页会直接输出 4579 字节的 stylus
源码当成正文，比 0 字节更糟。问题在"这个文件被当成了模板"，不在它能不能编译。

修法
----
把 source/css/_layout/ 改名成 source/css/_struct/。新名字不含 "layout/"
子串，view 处理器不再误匹配；同时 sass 的 `@import '_layout/*'` 改成
`@import '_struct/*'`。CSS 产出与改名前逐字节一致（已 diff 验证）。

为什么不是去掉下划线或改 index.styl
------------------------------------
改导入顺序治不了：误匹配发生在文件收集阶段，与导入顺序无关。
去掉下划线（_layout -> layout）反而更糟，会让误匹配更彻底。

用法：
    python3 tools/patch_theme_layout.py           # 打补丁
    python3 tools/patch_theme_layout.py --check   # 只检查，不改
    python3 tools/patch_theme_layout.py --revert  # 还原
"""
import os
import shutil
import sys

CSS = "node_modules/hexo-theme-butterfly/source/css"
OLD = "_layout"
NEW = "_struct"        # 不含 "layout/" 子串


def status() -> str:
    if os.path.isdir(os.path.join(CSS, OLD)):
        return "old"
    if os.path.isdir(os.path.join(CSS, NEW)):
        return "patched"
    return "missing"


def check_index() -> bool:
    """确认 index.styl 里的 @import 与目录名一致。"""
    path = os.path.join(CSS, "index.styl")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    return ("@import '%s/*'" % NEW) in text


def apply(check_only: bool) -> None:
    st = status()
    if st == "patched":
        print("  已打过补丁：source/css/%s 存在" % NEW)
        if not check_index():
            print("  !! index.styl 的 @import 未同步，需要修正")
        return
    if st == "missing":
        print("  !! 既没有 _layout 也没有 _struct，主题结构异常")
        sys.exit(1)

    print("  重命名 source/css/%s -> %s" % (OLD, NEW))
    if check_only:
        print("  （--check 未执行）")
        return

    os.rename(os.path.join(CSS, OLD), os.path.join(CSS, NEW))

    index = os.path.join(CSS, "index.styl")
    with open(index, encoding="utf-8") as f:
        text = f.read()
    # 注意 NEW 自带下划线，这里不要再加，否则拼出 "__struct"
    new_text = text.replace("@import '%s/*'" % OLD, "@import '%s/*'" % NEW)
    if new_text == text:
        print("  !! index.styl 中没有找到 @import '%s/*'，请人工确认" % OLD)
    else:
        with open(index, "w", encoding="utf-8") as f:
            f.write(new_text)
        print("  index.styl: @import 已同步为 '%s/*'" % NEW)


def revert(check_only: bool) -> None:
    if status() != "patched":
        print("  当前不是补丁状态，无需还原")
        return
    print("  还原 source/css/%s -> %s" % (NEW, OLD))
    if check_only:
        return
    os.rename(os.path.join(CSS, NEW), os.path.join(CSS, OLD))
    index = os.path.join(CSS, "index.styl")
    with open(index, encoding="utf-8") as f:
        text = f.read()
    with open(index, "w", encoding="utf-8") as f:
        f.write(text.replace("@import '%s/*'" % NEW, "@import '%s/*'" % OLD))
    print("  已还原")


def main() -> None:
    check_only = "--check" in sys.argv
    if "--revert" in sys.argv:
        revert(check_only)
        return
    apply(check_only)
    if not check_only:
        print("完成。注意：npm 重装主题后需重新执行本脚本。")


if __name__ == "__main__":
    main()