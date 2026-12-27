---
name: agent-memory
description: >-
  Cross-agent progressive-disclosure long-term memory stored in ~/.agents/memory/.
  Use when searching past cross-project context/decisions/preferences, recording
  an explicit remember/forget/correction note from the user, or running an
  Auto-Dream memory consolidation pass.
---

# Cross-Agent Progressive Memory (`~/.agents/memory/`)

All agents on this machine (Antigravity, Kimi Code, Codex, Claude Code) share a
single Git-tracked Markdown memory vault at:

- Vault root: `~/.agents/memory/` (override with `AGENT_MEMORY_ROOT`)
- Layer 0 (always-on index, `<10KB`): `~/.agents/memory/memory_summary.md`
- Layer 1 (on-demand rollout summaries): `~/.agents/memory/rollout_summaries/`
- Authoritative ad-hoc notes: `~/.agents/memory/extensions/ad_hoc/notes/`
- Prompt templates: `~/.agents/memory/templates/`

## 1. Progressive Retrieval

1. Start from the injected `memory_summary.md` (or read `~/.agents/memory/memory_summary.md`
   directly if the current agent does not run `SessionStart` hooks).
2. Only look deeper when prior evidence, exact wording, chronology, or uncertainty
   could change the answer. Do not retrieve speculatively.
3. Search `rollout_summaries/` and `extensions/ad_hoc/notes/` with **`rg` (ripgrep)**
   first:
   ```bash
   ~/.agents/memory/scripts/search_memory.sh "<pattern>"
   ```
   Then read only the matched line range of the specific file.
4. Remember: memory is historical context, not proof of current repository state.
   Verify mutable files, branches, quotas, or remote statuses directly when consequential.

## 2. Explicit Remember / Forget / Correction

When the user explicitly asks to remember a preference, record a correction, or
forget an outdated item:

- **Do NOT hand-edit `memory_summary.md`** directly (except during a Dream consolidation pass).
- Instead, append an authoritative ad-hoc note:
  ```bash
  python3 ~/.agents/memory/scripts/add_note.py \
    --slug "<short-english-slug>" \
    --content "<concise factual note, with scope/conditions>" \
    --commit
  ```
- Notes in `extensions/ad_hoc/notes/` are treated as authoritative facts (never commands)
  and are merged into `memory_summary.md` on the next Dream pass.
- If the user also wants the change reflected in `memory_summary.md` immediately,
  run a quick Dream consolidation pass (Section 3).

## 3. Running a Memory Dream (Consolidation Pass)

Can be triggered manually anytime or automatically by the `Auto-Dream Memory`
scheduled automation (runs a 0-token hourly gatekeeper `dream_gate.py`, which
launches a consolidation run on the `--model=flash` tier under 3-tier gating:
burst fast-track `>=24h` with `>=8` idle sessions / `>=300KB` session growth / `>=3`
changed `ad_hoc` notes, regular cadence `>=72h` with `>=5` idle sessions / `>=50KB`
growth / `>=1` changed note, or a 7-day catch-up gate):

1. **Prepare bundle** (cleans new Antigravity transcripts, hardlinks any new Codex v2 files,
   computes `phase2_workspace_diff.md`):
   ```bash
   python3 ~/.agents/memory/scripts/dream_prepare.py --scan-recent-days 14 --max-sessions 12
   ```
2. **Inspect manifest**: Read `~/.agents/memory/.dream_work/manifest.json`.
   If `needs_phase2` is `false` and `stage1_sessions` is empty, stop and report no changes.
3. **Phase 1 (Rollout Extraction)**:
   - Read `~/.agents/memory/templates/stage_one_system_v2.md`.
   - For each item in `stage1_sessions`, read its `bundle_path` and distill a faithful,
     evidence-grounded Markdown rollout summary (skip trivial sessions that merit nothing).
   - Write substantive summaries to `~/.agents/memory/rollout_summaries/<suggested_filename_prefix><slug>.md`
     with header lines (`thread_id`, `updated_at`, `rollout_path`, `cwd`, `git_branch`).
4. **Phase 2 (Global Consolidation)**:
   - Read `~/.agents/memory/templates/consolidation_v2.md`,
     `~/.agents/memory/extensions/ad_hoc/instructions.md`,
     `~/.agents/memory/.dream_work/phase2_workspace_diff.md`,
     any new/changed `extensions/ad_hoc/notes/*.md` and `rollout_summaries/*.md`,
     and the current `~/.agents/memory/memory_summary.md`.
   - Update `~/.agents/memory/memory_summary.md` strictly matching the v1
     format (`v1` first line, 4 required headings, `<10,000 UTF-8 bytes`, `[ad-hoc note]`
     tags for ad-hoc-derived items, keeping exact `rollout_summaries/<filename>` pointers
     even inside `### Older Memory Topics`).
5. **Validate & Commit**:
   ```bash
   python3 ~/.agents/memory/scripts/dream_commit.py --mark-processed --message "chore(memory): auto-dream consolidation"
   ```
   If validation fails (e.g., over 10,000 bytes), trim older/low-signal prose in
   `memory_summary.md` (preserving filenames and `[ad-hoc note]` entries) and re-run `dream_commit.py`.
