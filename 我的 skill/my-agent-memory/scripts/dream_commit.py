#!/usr/bin/env python3
"""Validate and commit an Auto-Dream consolidation run.

Checks memory_summary.md format and byte budget (<10,000 UTF-8 bytes),
marks processed sessions in state.sqlite, refreshes file hashes, cleans
.dream_work/, and creates an auditable git commit in ~/.agents/memory/.
"""

import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

MEMORY_ROOT = Path(os.environ.get("AGENT_MEMORY_ROOT", str(Path.home() / ".agents" / "memory"))).expanduser()
DB_PATH = MEMORY_ROOT / "state.sqlite"
WORK_DIR = MEMORY_ROOT / ".dream_work"
SUMMARY_PATH = MEMORY_ROOT / "memory_summary.md"
MAX_SUMMARY_BYTES = 10000

REQUIRED_HEADINGS = (
    "## User Profile",
    "## User preferences",
    "## General Tips",
    "## What's in Memory",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_summary() -> tuple[bool, list[str], int]:
    errors: list[str] = []
    if not SUMMARY_PATH.is_file():
        return (False, ["memory_summary.md is missing"], 0)
    raw = SUMMARY_PATH.read_bytes()
    size = len(raw)
    text = raw.decode("utf-8")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "v1":
        errors.append("First line of memory_summary.md must be exactly 'v1'")
    for h in REQUIRED_HEADINGS:
        if h not in text:
            errors.append(f"Missing required heading: {h}")
    if size > MAX_SUMMARY_BYTES:
        errors.append(
            f"memory_summary.md is {size} UTF-8 bytes, exceeding limit {MAX_SUMMARY_BYTES}. "
            "Trim older or low-value entries and re-run dream_commit.py."
        )
    return (len(errors) == 0, errors, size)


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate and commit Auto-Dream outputs.")
    parser.add_argument(
        "--message",
        type=str,
        default="chore(memory): auto-dream consolidation",
    )
    parser.add_argument("--keep-work", action="store_true")
    parser.add_argument(
        "--mark-processed",
        action="store_true",
        help="Mark sessions in .dream_work/manifest.json as processed in state.sqlite.",
    )
    args = parser.parse_args()

    ok, errors, size = validate_summary()
    if not ok:
        print(json.dumps({"ok": False, "bytes": size, "errors": errors}, indent=2, ensure_ascii=False))
        sys.exit(1)

    now = int(time.time())
    manifest_path = WORK_DIR / "manifest.json"
    manifest = None
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    with sqlite3.connect(str(DB_PATH)) as conn:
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
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS dream_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )

        # Mark processed & skipped sessions if requested (default True when manifest exists)
        if manifest and args.mark_processed:
            conn.execute(
                "INSERT OR REPLACE INTO dream_meta (key, value) VALUES ('last_dream_committed_at', ?)",
                (str(now),),
            )
            rollout_files = [p.name for p in (MEMORY_ROOT / "rollout_summaries").glob("*.md")]
            for item in manifest.get("stage1_sessions", []):
                cid = item["conversation_id"]
                prefix = item.get("suggested_filename_prefix", "")
                matched = next((fn for fn in rollout_files if prefix and fn.startswith(prefix)), "")
                conn.execute(
                    """
                    INSERT OR REPLACE INTO processed_sessions (
                        conversation_id, transcript_path, source_mtime, source_size,
                        rollout_filename, status, processed_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        cid,
                        item["transcript_path"],
                        item["source_mtime"],
                        item["source_size"],
                        matched,
                        "distilled" if matched else "reviewed_empty",
                        now,
                    ),
                )
                conn.execute("DELETE FROM pending_sessions WHERE conversation_id = ?", (cid,))

            for item in manifest.get("skipped_sessions", []):
                cid = item["conversation_id"]
                conn.execute(
                    """
                    INSERT OR REPLACE INTO processed_sessions (
                        conversation_id, transcript_path, source_mtime, source_size,
                        rollout_filename, status, processed_at
                    ) VALUES (?, ?, ?, ?, '', 'skipped', ?)
                    """,
                    (cid, item["transcript_path"], item["source_mtime"], item["source_size"], now),
                )
                conn.execute("DELETE FROM pending_sessions WHERE conversation_id = ?", (cid,))

        # Refresh tracked_files hashes for rollout_summaries/ and extensions/ad_hoc/notes/
        conn.execute("DELETE FROM tracked_files")
        for sub in ("rollout_summaries", "extensions/ad_hoc/notes"):
            d = MEMORY_ROOT / sub
            if not d.is_dir():
                continue
            for p in sorted(d.glob("*.md")):
                rel = str(p.relative_to(MEMORY_ROOT))
                conn.execute(
                    "INSERT INTO tracked_files (rel_path, sha256, updated_at) VALUES (?, ?, ?)",
                    (rel, sha256_file(p), now),
                )
        conn.commit()

    if not args.keep_work and WORK_DIR.exists():
        for p in sorted(WORK_DIR.rglob("*"), reverse=True):
            if p.is_file() or p.is_symlink():
                p.unlink()
            elif p.is_dir():
                p.rmdir()

    # Git commit if anything changed
    committed = False
    status = subprocess.run(
        ["git", "-C", str(MEMORY_ROOT), "status", "--porcelain"],
        capture_output=True,
        text=True,
    )
    if status.returncode == 0 and status.stdout.strip():
        subprocess.run(["git", "-C", str(MEMORY_ROOT), "add", "-A"], check=True)
        subprocess.run(
            ["git", "-C", str(MEMORY_ROOT), "commit", "-q", "-m", args.message],
            check=True,
        )
        committed = True

    print(
        json.dumps(
            {
                "ok": True,
                "memory_summary_bytes": size,
                "max_bytes": MAX_SUMMARY_BYTES,
                "git_committed": committed,
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
