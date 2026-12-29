# 我的 skill

## LCC Paper Writing

独立的论文写作与修稿工作流，当前版本 **v0.10.0**。以作者选定的问题、机制与证据组织全文，用直白语言讲清具体机制，并由作者决定新增概念、主张、结果解释和局限性表述。

- [技能主入口](lcc-paper-writing/SKILL.md)：通用规则和按任务读取的入口。
- [ZIP 下载](lcc-paper-writing.zip)：解压后得到完整技能目录。
- [Skill 分发包](lcc-paper-writing.skill)：与 ZIP 内容一致。

| 内置指引 | 内容 |
| --- | --- |
| [摘要与引言](lcc-paper-writing/reference/abstract-introduction.md) | 全文主线、摘要压缩、代表性结果与贡献分工 |
| [实验写作](lcc-paper-writing/reference/experiment-writing.md) | 问题、选择理由、实验与案例叙事及获准的 insights |
| [图表与图注](lcc-paper-writing/reference/figures-and-captions.md) | 完整案例叙事、对象与范围一致、视觉层级、素材及信息取舍 |
| [章节写作与修订](lcc-paper-writing/reference/manuscript-writing.md) | 提纲、标题层级、方法、公式、相关工作、结论与润色 |
| [LaTeX 编辑与核查](lcc-paper-writing/reference/latex-editing.md) | 顶部浮动默认偏好、聚焦编辑、保护表格与引用、源文件和版式核查 |
| [写作边界示例](lcc-paper-writing/reference/writing-examples.md) | 概念授权、机制关系与实验解释的通用例子 |

## WKW Paper Writing

独立的论文表达与修订技能，当前版本 **v0.1.0**。结合论文写作与 AI 审稿研究，让已有贡献、机制和证据容易被读懂，提供可选的读后复述检查。

- [技能主入口](wkw-paper-writing/SKILL.md)：贡献表达、证据解释与作者原意。
- [读后复述检查](wkw-paper-writing/reference/reader-check.md)：诊断读者是否准确理解论文主线。
- [研究依据](wkw-paper-writing/reference/research-notes.md)：论文出处与关键比较结果。
- [ZIP 下载](wkw-paper-writing.zip) / [Skill 分发包](wkw-paper-writing.skill)：包含完整技能目录，二者内容一致。

## Paper Researcher

中文学术论文解读、引用图景分析与领域引用树探索技能。基于 [pengbo807/Paper-Researcher](https://github.com/pengbo807/Paper-Researcher) 改造为内置本地 CLI 脚本版本，通过 `uv run` 直接执行，无需额外配置 MCP，便于跨 Agent 工具复用。

- [技能主入口](paper-researcher/SKILL.md)：模式选择（论文介绍 / 引用图景 / 领域引用树）。
- [论文介绍](paper-researcher/references/paper-reading.md)：按结构逐节讲清论文、实验条件与模拟审稿。
- [引用图景](paper-researcher/references/citation-landscape.md)：全量引用扫描、严格 Top-K 与本地归档二次过滤。
- [领域引用树](paper-researcher/references/field-exploration.md)：有界最佳优先引用扩展，发现领域核心论文。
- [本地脚本](paper-researcher/scripts/semantic_scholar.py)：支持 `count`、`citing`、`top-citing`、`query-saved`、`explore` 子命令（可选通过环境变量 `SEMANTIC_SCHOLAR_API_KEY` 提升限流配额，`PAPER_RESEARCHER_ARCHIVE_DIR` 自定义本地归档目录）。

## My Agent Memory

跨 Agent 渐进式共享长期记忆系统（本地 Git-Markdown 真相源 + `rg` 检索 + Antigravity 生命周期 Hooks + 每小时 0-token 门控 Auto-Dream），无外部依赖或重型数据库。

- [架构与安装说明](my-agent-memory/README.md)：目录结构、Mermaid 架构图、一键初始化步骤、环境变量、门控策略与日常运维速查。
- [技能主入口](my-agent-memory/SKILL.md)：渐进式检索、显式记住/纠正（`add_note.py`）与 Auto-Dream 整理流程。
- [核心脚本](my-agent-memory/scripts/)：`session_start_hook.py`、`stop_hook.py`、`dream_gate.py`、`dream_prepare.py`、`dream_commit.py`、`add_note.py`、`search_memory.sh`。
- [提示词模板](my-agent-memory/templates/)：Codex v2 蒸馏与归并模板及 `ad_hoc` 合并规则。
- [配置示例](my-agent-memory/examples/)：`hooks.json` 与 `sidecar.json`（使用前将 `<HOME>` 替换为实际主目录）。

## PaperBanana Vector

融合 **PaperBanana** 顶会审美工作流（Claim & Retriever → Planner → Stylist → Visual Prototype → Critic）与 **4 层 Draw.io 自动描图矢量化重建** 的学术绘图技能，覆盖 Teaser、Overview、方法架构图、已有位图一键描图与 Python 矢量统计图，确保每张图最终都交付可编辑矢量源文件（`.drawio` / `.svg` / `.pdf`）。

- [技能主入口](paperbanana-vector/SKILL.md)：4 种入口模式与 6 阶段闭环工作流。
- [顶会审美与 2+1 字体规范](paperbanana-vector/references/aesthetic-guidelines.md)：固定 `Plus Jakarta Sans`（科技正文）+ `Comic Neue`（亲和标题）+ `Maple Mono`（等宽技术标签）字体契约与顶会构图原型。
- [Draw.io 矢量描图规范](paperbanana-vector/references/drawio-vector-spec.md)：4 层描图法、内联 SVG 图标防踩坑（无 `;base64` 分号）、Unicode+HTML 数学排版与端口正交路由。
- [Visual Critic 评分清单](paperbanana-vector/references/critic-rubric.md)：PaperBanana 4 维度 + 描图专项自检红线。
- [预置资产](paperbanana-vector/assets/)：`palettes.yaml`（4 套论文级冻结色板 + 2+1 字体预设）与 `icons.json`（24 个极简科研矢量 SVG 图标）。
- [本地脚本](paperbanana-vector/scripts/)：`validate_drawio.py`（XML/重叠/文本溢出/端口/色板/本机字体静态质检）、`render_drawio.py`（调用 Draw.io Desktop CLI 一键导出 `_preview.png`、`.svg` 与裁剪 `.pdf`）、`svg_icon_helper.py`（矢量图标动态换色编码）。
- [ZIP 下载](paperbanana-vector.zip) / [Skill 分发包](paperbanana-vector.skill)：包含完整技能目录，二者内容一致。

## 使用

将选用的 `lcc-paper-writing/`、`wkw-paper-writing/` 或 `paper-researcher/` 整个目录复制到目标工具的技能目录，例如项目的 `.agents/skills/` 或 `.claude/skills/`。支持技能名称调用的工具可使用 `$lcc-paper-writing`、`$wkw-paper-writing` 或 `$paper-researcher`。复制目录时保留 `reference/`（或 `references/`）、`scripts/` 和 `agents/`。

两个技能均包含各自所需的写作指引与参考，可以独立使用。编译、联网查证和绘图使用目标宿主或论文项目已有的工具与模板。
