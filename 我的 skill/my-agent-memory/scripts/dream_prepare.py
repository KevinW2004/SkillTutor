#!/usr/bin/env python3
"""Prepare clean inputs for an Auto-Dream memory consolidation run.

Collects queued Antigravity sessions (from Stop hook) plus optional fallback scan
of recent Antigravity transcripts, strips injected MEMORY_SUMMARY blocks and noisy
tool outputs, computes ad_hoc/rollout diffs since last consolidation, and writes
compact work bundles under ~/.agents/memory/.dream_work/.
"""

import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

HOME = Path.home()
MEMORY_ROOT = Path(os.environ.get("AGENT_MEMORY_ROOT", str(HOME / ".agents" / "memory"))).expanduser()
CODEX_MEM_V2 = Path(os.environ.get("CODEX_MEMORIES_V2_DIR", str(HOME / ".codex" / "memories_v2"))).expanduser()
DB_PATH = MEMORY_ROOT / "state.sqlite"
WORK_DIR = MEMORY_ROOT / ".dream_work"
BRAIN_DIR = Path(os.environ.get("ANTIGRAVITY_BRAIN_DIR", str(HOME / ".gemini" / "antigravity" / "brain"))).expanduser()
DREAM_MARKER = "[AUTO-DREAM-RUN]"


def sync_codex_hardlinks() -> list[str]:
    """One-way incremental hardlink of any new Codex v2 rollouts/notes into ~/.agents/memory/.

    Never modifies ~/.codex/ and never hardlinks memory_summary.md.
    """
    linked: list[str] = []
    if not CODEX_MEM_V2.is_dir():
        return linked
    for sub in ("rollout_summaries", "extensions/ad_hoc/notes"):
        src_dir = CODEX_MEM_V2 / sub
        dst_dir = MEMORY_ROOT / sub
        if not src_dir.is_dir():
            continue
        dst_dir.mkdir(parents=True, exist_ok=True)
        for src in sorted(src_dir.glob("*.md")):
            dst = dst_dir / src.name
            if dst.exists():
                continue
            try:
                os.link(src, dst)
                linked.append(f"{sub}/{src.name}")
            except OSError:
                pass
    return linked

MEM_BLOCK_RE = re.compile(
    r"=========\s*MEMORY_SUMMARY BEGINS\s*=========.*?=========\s*MEMORY_SUMMARY ENDS\s*=========",
    re.DOTALL,
)
USER_REQ_RE = re.compile(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.DOTALL)
METADATA_RE = re.compile(r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", re.DOTALL)
USER_SETTINGS_RE = re.compile(r"<USER_SETTINGS_CHANGE>.*?</USER_SETTINGS_CHANGE>", re.DOTALL)


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS pending_sessions (
            conversation_id TEXT PRIMARY KEY,
            transcript_path TEXT NOT NULL,
            cwd TEXT NOT NULL DEFAULT '',
            workspace_paths TEXT NOT NULL DEFAULT '[]',
            file_mtime REAL NOT NULL DEFAULT 0,
            file_size INTEGER NOT NULL DEFAULT 0,
            enqueued_at INTEGER NOT NULL
        );
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS processed_sessions (
            conversation_id TEXT PRIMARY KEY,
            transcript_path TEXT NOT NULL,
            source_mtime REAL NOT NULL,
            source_size INTEGER NOT NULL,
            rollout_filename TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL,
            processed_at INTEGER NOT NULL
        );
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS tracked_files (
            rel_path TEXT PRIMARY KEY,
            sha256 TEXT NOT NULL,
            updated_at INTEGER NOT NULL
        );
        """
    )


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def detect_git_branch(cwd: str) -> str:
    if not cwd or not Path(cwd).is_dir():
        return ""
    try:
        res = subprocess.run(
            ["git", "-C", cwd, "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if res.returncode == 0:
            return res.stdout.strip()
    except Exception:
        pass
    return ""


def clean_user_content(raw: str) -> str:
    raw = MEM_BLOCK_RE.sub("[injected memory omitted]", raw)
    m = USER_REQ_RE.search(raw)
    if m:
        return m.group(1).strip()
    cleaned = METADATA_RE.sub("", raw)
    cleaned = USER_SETTINGS_RE.sub("", cleaned)
    return cleaned.strip()


def extract_tool_brief(step: dict) -> str:
    content = str(step.get("content") or "").strip()
    if not content:
        return ""
    content = MEM_BLOCK_RE.sub("[injected memory omitted]", content)
    # Keep short command/status lines only; drop huge search or file dumps.
    lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
    filtered = [
        ln
        for ln in lines
        if not ln.startswith("Created At:") and not ln.startswith("Completed At:")
    ]
    if not filtered:
        return ""
    joined = " | ".join(filtered[:3])
    if len(joined) > 260:
        joined = joined[:260] + "..."
    return joined


def render_transcript(transcript_path: Path, max_chars: int = 18000) -> tuple[str, int, str]:
    """Render an Antigravity transcript.jsonl into compact Markdown.

    Returns (rendered_text, user_turn_count, detected_timestamp_iso).
    """
    blocks: list[str] = []
    user_turns = 0
    first_ts = ""
    last_ts = ""

    with transcript_path.open("r", encoding="utf-8", errors="ignore") as f:
        for raw_line in f:
            raw_line = raw_line.strip()
            if not raw_line:
                continue
            try:
                step = json.loads(raw_line)
            except Exception:
                continue

            ts = str(step.get("created_at") or "")
            if ts:
                if not first_ts:
                    first_ts = ts
                last_ts = ts

            stype = str(step.get("type") or "")
            source = str(step.get("source") or "")

            if stype == "USER_INPUT" or source == "USER_EXPLICIT":
                text = clean_user_content(str(step.get("content") or ""))
                if DREAM_MARKER in text:
                    return ("", 0, first_ts)
                if text:
                    user_turns += 1
                    if len(text) > 3000:
                        text = text[:2400] + "\n...[truncated]...\n" + text[-500:]
                    blocks.append(f"### User (turn {user_turns}, {ts})\n{text}")
            elif stype == "PLANNER_RESPONSE":
                # Prefer explicit user-facing response fields; skip private CoT thinking.
                resp = (
                    step.get("response")
                    or step.get("text")
                    or step.get("content")
                    or ""
                )
                if isinstance(resp, str):
                    resp = MEM_BLOCK_RE.sub("[injected memory omitted]", resp).strip()
                    if resp:
                        if len(resp) > 2200:
                            resp = resp[:1700] + "\n...[truncated]...\n" + resp[-400:]
                        blocks.append(f"### Assistant ({ts})\n{resp}")
                tool_calls = step.get("tool_calls") or step.get("toolCalls")
                if isinstance(tool_calls, list) and tool_calls:
                    names = []
                    for tc in tool_calls[:8]:
                        if isinstance(tc, dict):
                            nm = tc.get("name") or tc.get("tool_name") or "tool"
                            args = tc.get("args") or tc.get("arguments") or {}
                            hint = ""
                            if isinstance(args, dict):
                                for k in ("Path", "CommandLine", "query", "Title", "title"):
                                    if k in args and args[k]:
                                        val = str(args[k]).replace("\n", " ")[:120]
                                        hint = f"({k}={val})"
                                        break
                            names.append(f"{nm}{hint}")
                    if names:
                        blocks.append("- Tool calls: " + "; ".join(names))
            elif stype == "GENERIC":
                brief = extract_tool_brief(step)
                if brief and any(
                    kw in brief
                    for kw in (
                        "Command exited with code",
                        "Error",
                        "error:",
                        "wrote ",
                        "Edited ",
                        "Created ",
                    )
                ):
                    blocks.append(f"- Tool note: {brief}")

    rendered = "\n\n".join(blocks).strip()
    if len(rendered) > max_chars:
        head = rendered[: int(max_chars * 0.35)]
        tail = rendered[-int(max_chars * 0.60) :]
        rendered = head + "\n\n...[middle turns condensed for token budget]...\n\n" + tail

    return (rendered, user_turns, last_ts or first_ts)


def compute_workspace_diff(conn: sqlite3.Connection) -> tuple[str, list[str], list[str]]:
    """Compare current rollout_summaries/ and extensions/ad_hoc/notes/ against tracked hashes."""
    prev = dict(conn.execute("SELECT rel_path, sha256 FROM tracked_files").fetchall())
    current: dict[str, str] = {}

    for sub in ("rollout_summaries", "extensions/ad_hoc/notes"):
        d = MEMORY_ROOT / sub
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.md")):
            rel = str(p.relative_to(MEMORY_ROOT))
            current[rel] = sha256_file(p)

    added = sorted(k for k in current if k not in prev)
    modified = sorted(k for k in current if k in prev and current[k] != prev[k])
    deleted = sorted(k for k in prev if k not in current)

    lines = ["# Phase 2 Workspace Diff", ""]
    if not prev:
        lines.append("Note: Initial tracking baseline (all existing files listed as baseline).")
        lines.append("")
    lines.append(f"## Added ({len(added)})")
    for p in added:
        lines.append(f"- {p}")
    lines.append("")
    lines.append(f"## Modified ({len(modified)})")
    for p in modified:
        lines.append(f"- {p}")
    lines.append("")
    lines.append(f"## Deleted ({len(deleted)})")
    for p in deleted:
        lines.append(f"- {p}")
    lines.append("")

    changed_ad_hoc = [p for p in (added + modified) if p.startswith("extensions/ad_hoc/notes/")]
    changed_rollouts = [p for p in (added + modified) if p.startswith("rollout_summaries/")]
    return ("\n".join(lines), changed_ad_hoc, changed_rollouts)


def collect_candidates(
    conn: sqlite3.Connection,
    scan_recent_days: int,
    exclude_conv_id: str,
    max_sessions: int,
) -> list[dict]:
    candidates: dict[str, dict] = {}

    # 1. Pull from Stop hook pending queue
    for row in conn.execute(
        "SELECT conversation_id, transcript_path, cwd, file_mtime, file_size FROM pending_sessions"
    ):
        cid, tpath, cwd, fmtime, fsize = row
        if cid == exclude_conv_id:
            continue
        p = Path(tpath)
        if p.name == "transcript_full.jsonl":
            compact = p.with_name("transcript.jsonl")
            if compact.is_file():
                p = compact
        if p.is_file():
            st = os.stat(p)
            candidates[cid] = {
                "conversation_id": cid,
                "transcript_path": str(p),
                "cwd": cwd or "",
                "source_mtime": st.st_mtime,
                "source_size": st.st_size,
                "origin": "stop_hook_queue",
            }

    # 2. Fallback scan of recent Antigravity brain transcripts
    if scan_recent_days > 0 and BRAIN_DIR.is_dir():
        cutoff = time.time() - scan_recent_days * 86400
        for tpath in BRAIN_DIR.glob("*/.system_generated/logs/transcript.jsonl"):
            cid = tpath.parents[2].name
            if cid == exclude_conv_id or cid in candidates:
                continue
            try:
                st = os.stat(tpath)
            except OSError:
                continue
            if st.st_mtime < cutoff:
                continue
            candidates[cid] = {
                "conversation_id": cid,
                "transcript_path": str(tpath),
                "cwd": "",
                "source_mtime": st.st_mtime,
                "source_size": st.st_size,
                "origin": "recent_scan",
            }

    # Filter out already-processed unchanged sessions
    processed = {
        row[0]: (row[1], row[2])
        for row in conn.execute(
            "SELECT conversation_id, source_mtime, source_size FROM processed_sessions"
        )
    }

    todo: list[dict] = []
    for cid, item in candidates.items():
        if cid in processed:
            prev_mtime, prev_size = processed[cid]
            if abs(item["source_mtime"] - prev_mtime) < 1.0 and item["source_size"] == prev_size:
                continue
        todo.append(item)

    # Newest first, capped to keep Dream token budget bounded
    todo.sort(key=lambda x: x["source_mtime"], reverse=True)
    return todo[:max_sessions]


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare Auto-Dream memory consolidation bundle.")
    parser.add_argument("--scan-recent-days", type=int, default=14)
    parser.add_argument("--max-sessions", type=int, default=12)
    parser.add_argument("--exclude-conversation-id", type=str, default="")
    parser.add_argument("--min-chars", type=int, default=200)
    args = parser.parse_args()

    MEMORY_ROOT.mkdir(parents=True, exist_ok=True)
    newly_linked_codex = sync_codex_hardlinks()

    if WORK_DIR.exists():
        for p in sorted(WORK_DIR.rglob("*"), reverse=True):
            if p.is_file() or p.is_symlink():
                p.unlink()
            elif p.is_dir():
                p.rmdir()
    stage1_dir = WORK_DIR / "stage1"
    stage1_dir.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(str(DB_PATH)) as conn:
        init_db(conn)
        candidates = collect_candidates(
            conn,
            scan_recent_days=args.scan_recent_days,
            exclude_conv_id=args.exclude_conversation_id,
            max_sessions=args.max_sessions,
        )
        diff_md, changed_ad_hoc, changed_rollouts = compute_workspace_diff(conn)

    diff_path = WORK_DIR / "phase2_workspace_diff.md"
    diff_path.write_text(diff_md, encoding="utf-8")

    prepared_sessions = []
    skipped_sessions = []

    for item in candidates:
        tpath = Path(item["transcript_path"])
        rendered, user_turns, ts_iso = render_transcript(tpath)
        if user_turns < 1 or len(rendered) < args.min_chars:
            skipped_sessions.append(
                {
                    "conversation_id": item["conversation_id"],
                    "transcript_path": item["transcript_path"],
                    "source_mtime": item["source_mtime"],
                    "source_size": item["source_size"],
                    "reason": "dream_self_or_trivial",
                }
            )
            continue

        branch = detect_git_branch(item["cwd"])
        dt = datetime.fromtimestamp(item["source_mtime"], tz=timezone.utc)
        date_prefix = dt.strftime("%Y-%m-%dT%H-%M-%S")
        short_id = item["conversation_id"][:4]
        out_bundle = stage1_dir / f"{item['conversation_id']}.md"

        bundle_text = (
            f"# Stage 1 Input: {item['conversation_id']}\n\n"
            f"- thread_id: {item['conversation_id']}\n"
            f"- updated_at: {ts_iso or dt.isoformat()}\n"
            f"- rollout_path: {item['transcript_path']}\n"
            f"- rollout_primary_cwd_hint: {item['cwd'] or '(unknown)'}\n"
            f"- rollout_primary_git_branch_hint: {branch or '(unknown)'}\n"
            f"- suggested_filename_prefix: agy_{date_prefix}-{short_id}-<rollout_slug>.md\n\n"
            "## Rendered Conversation\n\n"
            f"{rendered}\n"
        )
        out_bundle.write_text(bundle_text, encoding="utf-8")
        prepared_sessions.append(
            {
                "conversation_id": item["conversation_id"],
                "transcript_path": item["transcript_path"],
                "cwd": item["cwd"],
                "git_branch": branch,
                "source_mtime": item["source_mtime"],
                "source_size": item["source_size"],
                "updated_at": ts_iso or dt.isoformat(),
                "suggested_filename_prefix": f"agy_{date_prefix}-{short_id}-",
                "bundle_path": str(out_bundle),
                "user_turns": user_turns,
                "rendered_chars": len(rendered),
            }
        )

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "memory_root": str(MEMORY_ROOT),
        "phase2_diff_path": str(diff_path),
        "newly_hardlinked_from_codex": newly_linked_codex,
        "changed_ad_hoc_notes": changed_ad_hoc,
        "changed_rollouts": changed_rollouts,
        "stage1_sessions": prepared_sessions,
        "skipped_sessions": skipped_sessions,
        "needs_phase2": bool(prepared_sessions or changed_ad_hoc or changed_rollouts),
    }
    manifest_path = WORK_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    print(
        json.dumps(
            {
                "manifest_path": str(manifest_path),
                "stage1_count": len(prepared_sessions),
                "skipped_count": len(skipped_sessions),
                "changed_ad_hoc_count": len(changed_ad_hoc),
                "changed_rollouts_count": len(changed_rollouts),
                "needs_phase2": manifest["needs_phase2"],
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
