#!/usr/bin/env python3
"""Antigravity Stop hook: lightweight (<15ms) queue writer for Auto-Dream.

Records the finished conversation's transcript path and metadata into SQLite
without blocking or invoking any LLM. Always returns {} so it never blocks Stop.
"""

import json
import os
import sqlite3
import sys
import time
from pathlib import Path

MEMORY_ROOT = Path(os.environ.get("AGENT_MEMORY_ROOT", str(Path.home() / ".agents" / "memory"))).expanduser()
DB_PATH = MEMORY_ROOT / "state.sqlite"
DREAM_MARKER = "[AUTO-DREAM-RUN]"


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=500;")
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


def looks_like_dream_session(transcript_path: Path, last_user_input: str) -> bool:
    if DREAM_MARKER in last_user_input:
        return True
    try:
        with transcript_path.open("r", encoding="utf-8", errors="ignore") as f:
            for i in range(6):
                line = f.readline()
                if not line:
                    break
                if DREAM_MARKER in line:
                    return True
    except Exception:
        pass
    return False


def main() -> None:
    try:
        raw_stdin = sys.stdin.read().strip()
        payload = json.loads(raw_stdin) if raw_stdin else {}
    except Exception:
        sys.stdout.write("{}")
        return

    try:
        if payload.get("continuationActive"):
            sys.stdout.write("{}")
            return

        conv_id = str(payload.get("conversationId") or "").strip()
        transcript_str = str(payload.get("transcriptPath") or "").strip()
        if not conv_id or not transcript_str:
            sys.stdout.write("{}")
            return

        transcript_path = Path(transcript_str)
        if transcript_path.name == "transcript_full.jsonl":
            compact_path = transcript_path.with_name("transcript.jsonl")
            if compact_path.is_file():
                transcript_path = compact_path
        if not transcript_path.is_file():
            sys.stdout.write("{}")
            return

        last_input = str(payload.get("lastUserInput") or "")
        if looks_like_dream_session(transcript_path, last_input):
            sys.stdout.write("{}")
            return

        st = os.stat(transcript_path)
        cwd = str(payload.get("cwd") or "")
        workspaces = json.dumps(payload.get("workspacePaths") or [], ensure_ascii=False)
        now = int(time.time())

        MEMORY_ROOT.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(str(DB_PATH), timeout=0.5) as conn:
            init_db(conn)
            conn.execute(
                """
                INSERT INTO pending_sessions (
                    conversation_id, transcript_path, cwd, workspace_paths,
                    file_mtime, file_size, enqueued_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(conversation_id) DO UPDATE SET
                    transcript_path=excluded.transcript_path,
                    cwd=excluded.cwd,
                    workspace_paths=excluded.workspace_paths,
                    file_mtime=excluded.file_mtime,
                    file_size=excluded.file_size,
                    enqueued_at=excluded.enqueued_at;
                """,
                (conv_id, str(transcript_path), cwd, workspaces, st.st_mtime, st.st_size, now),
            )
            conn.commit()
    except Exception:
        pass

    # Never block normal stop.
    sys.stdout.write("{}")


if __name__ == "__main__":
    main()
