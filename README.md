# Agent Skills 学习笔记

从零学习什么是 Agent Skill、如何创建、如何让你自研的智能体框架完美支持 Skill。

## 📂 笔记导航

| 文件 | 内容 |
|------|------|
| [notes/01-what-are-skills.md](notes/01-what-are-skills.md) | Skill 是什么、渐进式披露、九大类别 |
| [notes/02-creating-skills.md](notes/02-creating-skills.md) | 如何编写好 Skill、最佳实践、评测迭代 |
| [notes/03-implementing-skill-support.md](notes/03-implementing-skill-support.md) | 自研框架支持 Skill 的实现指南 |
| [notes/04-skill-locations-and-cross-agent.md](notes/04-skill-locations-and-cross-agent.md) | .claude vs .agents、软链接跨 Agent 共享 |

## 我的 skill

- [LCC Paper Writing](<我的 skill/README.md>)：可独立迁移的论文写作与修稿工作流，覆盖全文主线、作者授权、读者理解、实验故事、图表、润色与 LaTeX 编辑。
- [WKW Paper Writing](<我的 skill/wkw-paper-writing/SKILL.md>)：结合写作与 AI 审稿研究，改善贡献和证据的表达，并提供可选的读后复述检查。
- [Paper Researcher](<我的 skill/paper-researcher/SKILL.md>)：中文论文解读、全量引用图景分析与领域引用树探索技能，基于 [pengbo807/Paper-Researcher](https://github.com/pengbo807/Paper-Researcher) 改为内置 `uv run` 本地脚本（免 MCP 配置）。
- [My Agent Memory](<我的 skill/my-agent-memory/README.md>)：跨 Agent 渐进式共享记忆系统（`~/.agents/memory/`），含 Skill、Codex v2 模板、Antigravity Hooks 与 0-token 门控 Auto-Dream 整套脚本。
- [PaperBanana Vector](<我的 skill/paperbanana-vector/SKILL.md>)：融合 PaperBanana 顶会审美流程与 4 层 Draw.io 自动描图矢量重建的学术绘图工作流（固定 2+1 字体契约 `Plus Jakarta Sans` + `Comic Neue` + `Maple Mono`，内置静态校验、SVG 图标库与无头导出 `.drawio`/`.svg`/`.pdf`）。

## 📖 推荐阅读

- [Learn Harness Engineering (WalkingLabs)](https://walkinglabs.github.io/learn-harness-engineering/)：系统讲解 Harness Engineering——围绕 AI 编程智能体构建指令、工具、环境、状态与反馈闭环的开源课程与模板库。

## 📚 来源

- [Claude 官方博客: Lessons from building Claude Code — How we use skills](https://claude.com/blog/lessons-from-building-claude-code-how-we-use-skills)
- [Claude Code 官方 Skills 文档](https://code.claude.com/docs/en/skills)
- [`npx skills` 生态工具 (vercel-labs/skills)](https://github.com/vercel-labs/skills)
- Anthropic 官方 `skill-creator` skill (`.claude/skills/skill-creator/`)
