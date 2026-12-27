# My Agent Memory（跨 Agent 渐进式共享记忆系统）

基于本地 Git-Markdown 真相源、渐进式披露（Progressive Disclosure）、Codex v2 提示词模板、`rg`（ripgrep）检索与后台 0-token 门控 Auto-Dream 构建的轻量级跨 Agent 长期记忆套件。

所有脚本仅依赖 **Python 3 标准库 + SQLite + `rg` + `git`**，无外部服务或第三方 Python 包依赖。

## 目录结构

```text
my-agent-memory/
├── README.md                        # 本说明文档（架构、安装、运维与演进）
├── SKILL.md                         # 跨工具通用 Skill 入口（安装为 agent-memory）
├── scripts/
│   ├── session_start_hook.py        # SessionStart Hook：开局注入 read_path_v2 + memory_summary
│   ├── stop_hook.py                 # Stop Hook：轻量入队 pending_sessions（不阻塞、不调模型）
│   ├── dream_gate.py                # 每小时 0-token 门控脚本，达标后拉起后台 Auto-Dream
│   ├── dream_prepare.py             # Phase 1 准备：增量硬链接 Codex v2 + 清洗截断 transcript
│   ├── dream_commit.py              # 校验 (<10KB, v1, 四段齐全) + 更新 SQLite + git commit
│   ├── add_note.py                  # 原子写入权威即时便签 extensions/ad_hoc/notes/
│   └── search_memory.sh             # ripgrep (rg) 渐进式检索封装
├── templates/
│   ├── read_path_v2.md              # 运行时读路径模板（含 rg 检索指引）
│   ├── upstream_read_path_v2.md     # 上游 Codex v2 原版读路径模板对照
│   ├── stage_one_system_v2.md       # Phase 1 单会话蒸馏系统提示词
│   ├── stage_one_input_v2.md        # Phase 1 输入模板
│   ├── consolidation_v2.md          # Phase 2 全局归并提示词
│   └── ad_hoc_instructions.md       # 权威即时便签合并规则
└── examples/
    ├── hooks.json                   # Antigravity ~/.gemini/config/hooks.json 示例
    └── sidecar.json                 # Antigravity Auto-Dream 定时 sidecar 示例
```

## 整体架构

```mermaid
flowchart TD
    subgraph Sources ["数据来源"]
        Codex["~/.codex/memories_v2/\n(可选: 单向硬链接只读继承)"]
        AGY["Antigravity 会话\ntranscript.jsonl"]
        UserNote["用户显式记住/纠正/忘掉\nadd_note.py"]
    end

    subgraph Vault ["~/.agents/memory/ (Git 真相源)"]
        L0["Layer 0: memory_summary.md\n(<10KB 常驻入口, 独立维护)"]
        L1["Layer 1: rollout_summaries/*.md\n(单会话摘要, 按需深查)"]
        AdHoc["extensions/ad_hoc/notes/*.md\n(权威即时便签, 优先级最高)"]
        State["state.sqlite\n(待处理队列/水位线/门控时间戳)"]
    end

    subgraph Runtime ["Antigravity 运行时接入"]
        StartHook["SessionStart Hook\n注入 read_path_v2 + memory_summary"]
        StopHook["Stop Hook\n轻量入队 pending_sessions"]
        Skill["全局 Skill: agent-memory\nrg 渐进检索 + 写 ad_hoc 规范"]
        Gate["Automation: Auto-Dream Memory\n每小时 0-token 门控 -> flash 档后台整理"]
    end

    Codex -- "os.link 硬链接" --> L1
    Codex -- "os.link 硬链接" --> AdHoc
    UserNote --> AdHoc
    AGY --> StopHook --> State
    L0 --> StartHook --> AGY
    L1 -. "按需 rg 检索" .-> Skill
    State --> Gate
    Gate -- "Phase 1 & Phase 2 (--model=flash)" --> L1
    Gate -- "Phase 2 归并 (<10KB) & git commit" --> L0
```

## 快速安装

以下命令假设当前位于本目录 `my-agent-memory/` 下，且记忆库默认放在 `~/.agents/memory/`（可通过环境变量覆盖）。

### 1. 初始化记忆库与 Skill

```bash
# 创建记忆真相源目录
mkdir -p ~/.agents/memory/{scripts,templates,rollout_summaries,extensions/ad_hoc/notes}
cp scripts/*.py scripts/*.sh ~/.agents/memory/scripts/
chmod +x ~/.agents/memory/scripts/*.py ~/.agents/memory/scripts/*.sh
cp templates/read_path_v2.md templates/upstream_read_path_v2.md \
   templates/stage_one_system_v2.md templates/stage_one_input_v2.md \
   templates/consolidation_v2.md ~/.agents/memory/templates/
cp templates/ad_hoc_instructions.md ~/.agents/memory/extensions/ad_hoc/instructions.md

# 初始化 .gitignore 与 Git 仓库
cat > ~/.agents/memory/.gitignore << 'EOF'
state.sqlite
state.sqlite-shm
state.sqlite-wal
.dream_work/
EOF
git -C ~/.agents/memory init

# 创建最小 Layer 0 memory_summary.md（如已有则跳过）
cat > ~/.agents/memory/memory_summary.md << 'EOF'
v1

## User Profile

## User preferences

## General Tips

## What's in Memory
EOF
git -C ~/.agents/memory add -A && git -C ~/.agents/memory commit -m "chore(memory): init vault"

# 安装全局 Skill（~/.agents/skills/ 并软链至 Antigravity）
mkdir -p ~/.agents/skills/agent-memory ~/.gemini/config/skills
cp SKILL.md ~/.agents/skills/agent-memory/SKILL.md
ln -sfn ~/.agents/skills/agent-memory ~/.gemini/config/skills/agent-memory
```

### 2. 配置 Antigravity 生命周期 Hooks

参考 `examples/hooks.json`，将 `<HOME>` 替换为你的实际主目录路径（例如 `/Users/<name>`），合并写入 `~/.gemini/config/hooks.json`：

- `SessionStart`：新对话开局自动注入 `read_path_v2.md` + `memory_summary.md`（检测 `[AUTO-DREAM-RUN]` 自动跳过防递归，异常 fail-open）。
- `Stop`：仅将变动会话写入 `state.sqlite` 的 `pending_sessions`（跳过 `continuationActive` 和 `[AUTO-DREAM-RUN]`），不阻塞对话、不调模型。

### 3. 配置后台定时 Auto-Dream（可选，需独立版 Antigravity App）

将 `examples/sidecar.json` 中的 `<HOME>` 替换为你的实际主目录路径，保存到：

```text
~/.gemini/config/sidecars/auto-dream-memory/sidecar.json
```

随后在 Antigravity App 的 Automations 面板开启 **Auto-Dream Memory**。

### 4. 可选：从 `~/.codex/memories_v2/` 单向增量硬链接继承

如果本机存在 `~/.codex/memories_v2/`，每次运行 `dream_prepare.py` 时会自动通过 `os.link` 单向增量硬链接其中新增的 `rollout_summaries/*.md` 与 `extensions/ad_hoc/notes/*.md`（绝不修改 `~/.codex/`，也绝不硬链接 `memory_summary.md`）。若想先手动触发一次同步，直接执行 `dream_prepare.py` 即可。

## 环境变量（可选）

| 变量名 | 默认值 | 说明 |
| --- | --- | --- |
| `AGENT_MEMORY_ROOT` | `~/.agents/memory` | 记忆库根目录 |
| `AGENT_MEMORY_SKILL_PATH` | `~/.agents/skills/agent-memory/SKILL.md` | `dream_gate.py` 提示词引用的 Skill 路径 |
| `CODEX_MEMORIES_V2_DIR` | `~/.codex/memories_v2` | Codex v2 记忆源目录（用于单向硬链接） |
| `ANTIGRAVITY_BRAIN_DIR` | `~/.gemini/antigravity/brain` | Antigravity 会话日志根目录 |
| `AGENTAPI_BIN` | `~/.gemini/antigravity/bin/agentapi` | `agentapi` 可执行文件路径 |

## Auto-Dream 门控策略

`dream_gate.py` 每小时整点由本地调度器触发（纯本地检查，0 token）：

1. **冷却与防抖**：
   - 全局硬冷却：距上次成功 Dream `< 24 小时`：跳过
   - 距上次触发 `< 2 小时`：跳过（防并发重入）
   - 单个会话 `mtime` 距今 `< 30 分钟`：暂不计入（避开活跃对话）
2. **三档阶梯触发门控（满足任一即以 `--model=flash` 拉起后台整理）**：
   - **高强度快通道（`>= 24h`）**：空闲新/变动会话 `>= 8` 个，或至少 `1` 个会话净增长 `>= 300KB`，或新增/修改权威便签 `>= 3` 条
   - **常规档（`>= 72h` / 3 天）**：空闲新/变动会话 `>= 5` 个，或至少 `1` 个会话净增长 `>= 50KB`，或新增/修改权威便签 `>= 1` 条
   - **兜底档（`>= 7 天`）**：存在任意新会话变动、新便签或新硬链接文件

## 日常运维速查

```bash
# 查看当前门控状态（0 token，不触发）
python3 ~/.agents/memory/scripts/dream_gate.py --dry-run

# 用 rg 检索历史记忆
~/.agents/memory/scripts/search_memory.sh "关键词"

# 记录一条权威即时便签
python3 ~/.agents/memory/scripts/add_note.py --slug "topic-slug" --content "事实或偏好说明" --commit

# 查看记忆变更历史与回滚
git -C ~/.agents/memory log --stat -n 5
git -C ~/.agents/memory diff HEAD~1 -- memory_summary.md
git -C ~/.agents/memory checkout HEAD~1 -- memory_summary.md
```

## 跨 Agent 共享与未来演进

- **Kimi Code / Codex / Claude Code**：直接读取 `~/.agents/memory/memory_summary.md` 与 `rollout_summaries/`（或复用 `~/.agents/skills/agent-memory/SKILL.md`）。
- **同步上游 Codex Memory 模板更新**：对比并更新 `templates/` 下的提示词文件；若格式或字节上限变化，同步调整 `dream_commit.py` 的 `validate_summary()` 即可。
- **平滑剥离**：数据均为纯本地 Markdown，随时可在 `hooks.json` 禁用 `agent-memory`、关闭 sidecar 并删除软链，底层文件完整保留。
