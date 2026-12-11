# 中医知识库

```
tcm-kb/
├── mkdocs.yml / requirements.txt / .github/   # 网站发布
├── .claude/skills/tcm-note-filing/            # 笔记归档 skill
├── tools/split_classics.py                    # 原文拆分脚本
├── inbox/                                     # 随手笔记（不发布、不提交）
└── docs/                                      # 知识库正文 = 网站内容
```

- 处理笔记：在本目录打开 Claude Code，说“处理笔记”
- 拆分原文：`python tools/split_classics.py 伤寒论.txt --book shl --kb docs --dry-run`
- 本地预览：`pip install -r requirements.txt` 后运行 `mkdocs serve`，浏览器打开 http://127.0.0.1:8000
- 发布：推送到 GitHub 的 main 分支即自动部署
- 导航：`hooks/nav.py` 在构建时自动去掉目录数字前缀，并把条文按篇分组折叠，无需手动维护
