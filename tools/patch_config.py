#!/usr/bin/env python3
"""Patch _config.butterfly.yml (copied from the theme's default) with site-specific
values. Every replacement asserts the anchor appears exactly once, so a theme
upgrade that changes keys fails loudly instead of silently ignoring settings.
"""
import os
import sys

CFG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_config.butterfly.yml")

with open(CFG, encoding="utf-8") as f:
    text = f.read()


def rep(old: str, new: str, count: int = 1) -> None:
    global text
    n = text.count(old)
    if n != count:
        sys.exit("anchor not found exactly %d time(s) (%d): %r" % (count, n, old[:80]))
    text = text.replace(old, new)


# ---- 导航栏 ----
rep(
    """menu:
  # Home: / || fas fa-home
  # Archives: /archives/ || fas fa-archive
  # Tags: /tags/ || fas fa-tags
  # Categories: /categories/ || fas fa-folder-open
  # List||fas fa-list:
  #   Music: /music/ || fas fa-music
  #   Movie: /movies/ || fas fa-video
  # Link: /link/ || fas fa-link
  # About: /about/ || fas fa-heart
""",
    """menu:
  Home: / || fas fa-home
  知识库: /page/wiki/ || fas fa-book-open
  分类: /categories/ || fas fa-folder-open
  标签: /tags/ || fas fa-tags
  归档: /archives/ || fas fa-archive
  关于: /page/about/ || fas fa-heart
""",
)

# ---- 站点图标与头像 ----
rep("favicon: /img/favicon.png", "favicon: /favicon.ico")
rep(
    """avatar:
  img: https://i.loli.net/2021/02/24/5O1day2nriDzjSu.png
  effect: false""",
    """avatar:
  img: /data/avt.jpeg
  effect: false""",
)

# ---- 首页横幅 ----
rep("index_img:\n", "index_img: /img/banner.svg\n")
rep("default_top_img:\n", "default_top_img: /img/banner.svg\n")
rep("archive_img:\n", "archive_img: /img/banner.svg\n")

# ---- 摘要 ----
rep(
    """index_post_content:
  method: 3
  length: 500 # if you set method to 2 or 3, the length need to config""",
    """index_post_content:
  method: 2
  length: 180 # 首页只留导语，正文留给文章页""",
)

# ---- 页脚 ----
rep(
    """footer:
  owner:
    enable: true
    since: 2020""",
    """footer:
  owner:
    enable: true
    since: 2023""",
)

# ---- 深色模式跟随系统 ----
rep("  autoChangeMode: false", "  autoChangeMode: 1")

# ---- 首页打字机副标题 ----
rep(
    """subtitle:
  enable: false""",
    """subtitle:
  enable: true""",
)
rep(
    """  # 如果關閉打字效果，subtitle 只會顯示 sub 的第一行文字
  sub:
""",
    """  # 如果關閉打字效果，subtitle 只會顯示 sub 的第一行文字
  sub:
    - 源码不是用来读的，是用来走的
    - 一个 Pod 从 YAML 到 running，中间有 17 步
    - 先建立心智模型，再看代码细节
""",
)

# ---- 本地搜索 ----
rep(
    """local_search:
  enable: false""",
    """local_search:
  enable: true""",
)

# ---- 注入：宽表格横向滚动 + mermaid 容器 ----
rep(
    """inject:
  head:
    # - <link rel="stylesheet" href="/xxx.css">
  bottom:
    # - <script src="xxxx"></script>""",
    """inject:
  head:
    - <link rel="stylesheet" href="/css/custom.css">
  bottom:
    - <script src="/js/custom.js"></script>""",
)

with open(CFG, "w", encoding="utf-8") as f:
    f.write(text)
print("patched", CFG)
