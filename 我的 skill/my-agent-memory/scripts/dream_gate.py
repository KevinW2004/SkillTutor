#!/usr/bin/env python3
"""Zero-token hourly gatekeeper for Auto-Dream memory consolidation.

Designed for Antigravity's `builtin: "schedule"` sidecar (`0 * * * *`).
Because cron misses runs while the MacBook sleeps or Antigravity is closed,
this script runs cheaply every hour (<15ms, 0 LLM tokens) and launches an
`agentapi new-conversation --model=flash` Dream run whenever ANY gate opens:

  1. Cooldown: >= 24 hours since last committed Dream (and >= 2h since last trigger).
  2. Tiered triggers (any one):
     - Tier 1 (Burst fast-track, >= 24h): >= 8 eligible idle sessions, OR
       >= 1 eligible idle session grew by >= 300KB, OR >= 3 changed ad-hoc notes.
     - Tier 2 (Regular cadence, >= 72h / 3d): >= 5 eligible idle sessions, OR
       >= 1 eligible idle session grew by >= 50KB, OR >= 1 changed ad-hoc note.
     - Tier 3 (Weekly catch-up, >= 7d): >= 1 eligible change (session, note, or Codex file).

Idle grace: conversations modified within the last 30 minutes are skipped for
counting so an active conversation is not distilled mid-flight.
"""

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HOME = Path.home()
MEMORY_ROOT = Path(os.environ.get("AGENT_MEMORY_ROOT", str(HOME / ".agents" / "memory"))).expanduser()
SKILL_PATH = Path(
    os.environ.get("AGENT_MEMORY_SKILL_PATH", str(HOME / ".agents" / "skills" / "agent-memory" / "SKILL.md"))
).expanduser()
CODEX_MEM_V2 = Path(os.environ.get("CODEX_MEMORIES_V2_DIR", str(HOME / ".codex" / "memories_v2"))).expanduser()
DB_PATH = MEMORY_ROOT / "state.sqlite"
BRAIN_DIR = Path(os.environ.get("ANTIGRAVITY_BRAIN_DIR", str(HOME / ".gemini" / "antigravity" / "brain"))).expanduser()
AGENTAPI_BIN = Path(os.environ.get("AGENTAPI_BIN", str(HOME / ".gemini" / "antigravity" / "bin" / "agentapi"))).expanduser()
DREAM_MARKER = "[AUTO-DREAM-RUN]"

COOLDOWN_SECONDS = 24 * 3600           # Hard minimum interval between Dream runs (24h)
REGULAR_CADENCE_SECONDS = 72 * 3600    # Regular cadence interval (72h / 3d)
TRIGGER_LOCK_SECONDS = 2 * 3600        # Prevent double-launch while a run is in-flight
WEEKLY_CATCHUP_SECONDS = 7 * 86400     # Weekly fallback catch-up (7d)
IDLE_GRACE_SECONDS = 30 * 60           # Wait 30 min after last message before counting

# Tier 1: Burst fast-track (>= 24h)
BURST_MIN_SESSIONS = 8
BURST_SESSION_DELTA_BYTES = 300 * 1024
BURST_MIN_NOTES = 3

# Tier 2: Regular cadence (>= 72h)
REGULAR_MIN_SESSIONS = 5
REGULAR_SESSION_DELTA_BYTES = 50 * 1024
REGULAR_MIN_NOTES = 1

SCAN_RECENT_DAYS = 14

DREAM_PROMPT = (
    f"[AUTO-DREAM-RUN] Run a cross-agent memory consolidation (Auto-Dream) pass for "
    f"{MEMORY_ROOT} following {SKILL_PATH}. "
    f"Steps: "
    f"(1) Run `python3 {MEMORY_ROOT}/scripts/dream_prepare.py --scan-recent-days 14 --max-sessions 12`. "
    f"(2) Read `{MEMORY_ROOT}/.dream_work/manifest.json`. If `needs_phase2` is false and `stage1_sessions` is empty, report no updates needed and stop. "
    f"(3) Phase 1: Read `{MEMORY_ROOT}/templates/stage_one_system_v2.md`; for each session in `stage1_sessions`, read its `bundle_path` and write a concise, evidence-grounded rollout summary to `{MEMORY_ROOT}/rollout_summaries/<suggested_filename_prefix><slug>.md` (skip trivial sessions). "
    f"(4) Phase 2: Read `{MEMORY_ROOT}/templates/consolidation_v2.md`, `{MEMORY_ROOT}/extensions/ad_hoc/instructions.md`, `{MEMORY_ROOT}/.dream_work/phase2_workspace_diff.md`, any changed/new ad-hoc notes and rollout summaries, and current `{MEMORY_ROOT}/memory_summary.md`; update `{MEMORY_ROOT}/memory_summary.md` strictly keeping `v1` first line, the 4 required headings, all `[ad-hoc note]` entries, exact `rollout_summaries/<filename>` pointers even inside `### Older Memory Topics` (never collapse older entries into filename-less keyword lists), and total size comfortably under 10,000 UTF-8 bytes (target 8,000-9,500 bytes). "
    f"(5) Run `python3 {MEMORY_ROOT}/scripts/dream_commit.py --mark-processed --message \"chore(memory): auto-dream consolidation\"`; if byte limit or schema validation fails, trim verbose descriptions rather than dropping filenames or ad-hoc notes, then re-run `dream_commit.py`. "
    f"Report a brief summary of sessions distilled, notes merged, final byte size, and commit status."
)


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=1000;")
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
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS dream_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """
    )


def get_meta_int(conn: sqlite3.Connection, key: str, default: int = 0) -> int:
    row = conn.execute("SELECT value FROM dream_meta WHERE key = ?", (key,)).fetchone()
    if not row:
        return default
    try:
        return int(row[0])
    except ValueError:
        return default


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO dream_meta (key, value) VALUES (?, ?)",
        (key, value),
    )


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def normalize_transcript_path(path: Path) -> Path:
    if path.name == "transcript_full.jsonl":
        compact = path.with_name("transcript.jsonl")
        if compact.is_file():
            return compact
    return path


def is_dream_or_subagent_transcript(transcript_path: Path) -> bool:
    try:
        with transcript_path.open("r", encoding="utf-8", errors="ignore") as f:
            first_is_system = False
            saw_user_input = False
            for idx in range(12):
                line = f.readline()
                if not line:
                    break
                if DREAM_MARKER in line:
                    return True
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                stype = str(obj.get("type") or "")
                source = str(obj.get("source") or "")
                if idx == 0 and stype == "SYSTEM_MESSAGE" and source == "SYSTEM":
                    first_is_system = True
                if stype == "USER_INPUT" or source == "USER_EXPLICIT":
                    saw_user_input = True
            if first_is_system and not saw_user_input:
                return True
    except OSError:
        return True
    return False


def count_new_codex_files() -> int:
    if not CODEX_MEM_V2.is_dir():
        return 0
    count = 0
    for sub in ("rollout_summaries", "extensions/ad_hoc/notes"):
        src_dir = CODEX_MEM_V2 / sub
        dst_dir = MEMORY_ROOT / sub
        if not src_dir.is_dir():
            continue
        for src in src_dir.glob("*.md"):
            if not (dst_dir / src.name).exists():
                count += 1
    return count


def count_changed_ad_hoc_notes(conn: sqlite3.Connection) -> int:
    prev = dict(conn.execute("SELECT rel_path, sha256 FROM tracked_files").fetchall())
    notes_dir = MEMORY_ROOT / "extensions" / "ad_hoc" / "notes"
    if not notes_dir.is_dir():
        return 0
    changed = 0
    for p in notes_dir.glob("*.md"):
        rel = str(p.relative_to(MEMORY_ROOT))
        if rel not in prev or prev[rel] != sha256_file(p):
            changed += 1
    return changed


def inspect_eligible_sessions(conn: sqlite3.Connection, now: float) -> tuple[int, int, int]:
    """Return (eligible_idle_sessions, regular_growth_sessions>=50KB, burst_growth_sessions>=300KB)."""
    processed = {
        row[0]: (row[1], row[2])
        for row in conn.execute(
            "SELECT conversation_id, source_mtime, source_size FROM processed_sessions"
        )
    }

    candidates: dict[str, Path] = {}
    for cid, tpath in conn.execute("SELECT conversation_id, transcript_path FROM pending_sessions"):
        p = normalize_transcript_path(Path(tpath))
        if p.is_file():
            candidates[cid] = p

    cutoff = now - SCAN_RECENT_DAYS * 86400
    if BRAIN_DIR.is_dir():
        for tpath in BRAIN_DIR.glob("*/.system_generated/logs/transcript.jsonl"):
            cid = tpath.parents[2].name
            if cid in candidates:
                continue
            try:
                if os.stat(tpath).st_mtime >= cutoff:
                    candidates[cid] = tpath
            except OSError:
                continue

    eligible = 0
    regular_growth = 0
    burst_growth = 0
    for cid, tpath in candidates.items():
        try:
            st = os.stat(tpath)
        except OSError:
            continue
        # Skip actively ongoing conversations (within idle grace window)
        if (now - st.st_mtime) < IDLE_GRACE_SECONDS:
            continue
        # Skip tiny subagent / empty sessions (< 8KB)
        if st.st_size < 8192:
            continue
        if is_dream_or_subagent_transcript(tpath):
            continue

        prev_mtime, prev_size = processed.get(cid, (0.0, 0))
        if prev_mtime > 0 and abs(st.st_mtime - prev_mtime) < 1.0 and st.st_size == prev_size:
            continue

        eligible += 1
        delta = max(0, st.st_size - prev_size)
        if delta >= REGULAR_SESSION_DELTA_BYTES:
            regular_growth += 1
        if delta >= BURST_SESSION_DELTA_BYTES:
            burst_growth += 1

    return (eligible, regular_growth, burst_growth)


def evaluate_gates(
    now: float,
    last_committed: int,
    last_triggered: int,
    eligible_sessions: int,
    regular_growth_sessions: int,
    burst_growth_sessions: int,
    changed_notes: int,
    new_codex_files: int,
) -> tuple[bool, str]:
    since_commit = now - last_committed if last_committed > 0 else 10**9
    since_trigger = now - last_triggered if last_triggered > 0 else 10**9

    if since_trigger < TRIGGER_LOCK_SECONDS:
        return (False, f"skip:trigger_lock ({int(since_trigger)}s < {TRIGGER_LOCK_SECONDS}s)")
    if since_commit < COOLDOWN_SECONDS:
        return (False, f"skip:cooldown ({since_commit/3600:.1f}h < {COOLDOWN_SECONDS/3600:.1f}h)")

    any_change = (eligible_sessions + changed_notes + new_codex_files) > 0
    if not any_change:
        return (False, "skip:no_new_changes")

    # Tier 1: Burst fast-track (>= 24h)
    if (
        eligible_sessions >= BURST_MIN_SESSIONS
        or burst_growth_sessions >= 1
        or changed_notes >= BURST_MIN_NOTES
    ):
        return (
            True,
            f"tier1_burst:>=24h (eligible={eligible_sessions}, burst_300kb={burst_growth_sessions}, notes={changed_notes})",
        )

    # Tier 2: Regular cadence (>= 72h / 3 days)
    if since_commit >= REGULAR_CADENCE_SECONDS:
        if (
            eligible_sessions >= REGULAR_MIN_SESSIONS
            or regular_growth_sessions >= 1
            or changed_notes >= REGULAR_MIN_NOTES
        ):
            return (
                True,
                f"tier2_regular:>=72h (eligible={eligible_sessions}, sig_50kb={regular_growth_sessions}, notes={changed_notes})",
            )

    # Tier 3: Weekly catch-up (>= 7d)
    if since_commit >= WEEKLY_CATCHUP_SECONDS:
        return (
            True,
            f"tier3_weekly:>=7d ({since_commit/86400:.1f}d, eligible={eligible_sessions}, notes={changed_notes}, codex={new_codex_files})",
        )

    return (
        False,
        f"skip:below_threshold (since_commit={since_commit/3600:.1f}h, eligible={eligible_sessions}, sig_50kb={regular_growth_sessions}, burst_300kb={burst_growth_sessions}, notes={changed_notes})",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Zero-token gatekeeper for Auto-Dream.")
    parser.add_argument("--dry-run", action="store_true", help="Evaluate gates without launching agentapi.")
    parser.add_argument("--force", action="store_true", help="Bypass time/count gates (still obeys --dry-run).")
    parser.add_argument("--model", default="flash", help="Antigravity model tier alias (default: flash).")
    args = parser.parse_args()

    now = time.time()
    with sqlite3.connect(str(DB_PATH)) as conn:
        init_db(conn)
        last_committed = get_meta_int(conn, "last_dream_committed_at", 0)
        if last_committed == 0:
            # Bootstrap from most recent processed_sessions timestamp if present
            row = conn.execute("SELECT MAX(processed_at) FROM processed_sessions").fetchone()
            if row and row[0]:
                last_committed = int(row[0])
                set_meta(conn, "last_dream_committed_at", str(last_committed))
                conn.commit()
        last_triggered = get_meta_int(conn, "last_gate_triggered_at", 0)
        eligible_sessions, regular_growth, burst_growth = inspect_eligible_sessions(conn, now)
        changed_notes = count_changed_ad_hoc_notes(conn)
        new_codex_files = count_new_codex_files()

    should_run, reason = evaluate_gates(
        now=now,
        last_committed=last_committed,
        last_triggered=last_triggered,
        eligible_sessions=eligible_sessions,
        regular_growth_sessions=regular_growth,
        burst_growth_sessions=burst_growth,
        changed_notes=changed_notes,
        new_codex_files=new_codex_files,
    )
    if args.force:
        should_run = True
        reason = f"forced ({reason})"

    status = {
        "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "should_run": should_run,
        "reason": reason,
        "model": args.model,
        "metrics": {
            "hours_since_last_dream": round((now - last_committed) / 3600, 2) if last_committed else None,
            "eligible_idle_sessions": eligible_sessions,
            "regular_growth_sessions_50kb": regular_growth,
            "burst_growth_sessions_300kb": burst_growth,
            "changed_ad_hoc_notes": changed_notes,
            "new_codex_files": new_codex_files,
        },
    }
    print(json.dumps(status, ensure_ascii=False))

    if not should_run or args.dry_run:
        return

    agentapi = str(AGENTAPI_BIN) if AGENTAPI_BIN.is_file() else (shutil.which("agentapi") or "")
    if not agentapi:
        sys.stderr.write("ERROR: agentapi binary not found\n")
        sys.exit(1)

    with sqlite3.connect(str(DB_PATH)) as conn:
        init_db(conn)
        set_meta(conn, "last_gate_triggered_at", str(int(now)))
        conn.commit()

    cmd = [
        agentapi,
        "new-conversation",
        f"--model={args.model}",
        "--title=Auto-Dream Memory Consolidation",
        "--",
        DREAM_PROMPT,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.stdout:
        print(res.stdout.strip())
    if res.returncode != 0:
        if res.stderr:
            sys.stderr.write(res.stderr)
        sys.exit(res.returncode)


if __name__ == "__main__":
    main()
