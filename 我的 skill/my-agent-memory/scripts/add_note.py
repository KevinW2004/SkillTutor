#!/usr/bin/env python3
"""Append an authoritative ad-hoc memory note under ~/.agents/memory/extensions/ad_hoc/notes/."""

import argparse
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path

MEMORY_ROOT = Path(os.environ.get("AGENT_MEMORY_ROOT", str(Path.home() / ".agents" / "memory"))).expanduser()
NOTES_DIR = MEMORY_ROOT / "extensions" / "ad_hoc" / "notes"


def sanitize_slug(slug: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9_-]+", "-", slug.strip().lower()).strip("-")
    return s[:64] or "note"


def main() -> None:
    parser = argparse.ArgumentParser(description="Create an authoritative ad-hoc memory note.")
    parser.add_argument("--slug", required=True, help="Short ASCII slug for filename")
    parser.add_argument("--content", required=True, help="Markdown note body")
    parser.add_argument("--source", default="antigravity", help="Agent source tag")
    parser.add_argument("--commit", action="store_true", help="Git commit the note immediately")
    args = parser.parse_args()

    NOTES_DIR.mkdir(parents=True, exist_ok=True)
    day = datetime.now().strftime("%Y%m%d")
    base_slug = sanitize_slug(args.slug)
    path = NOTES_DIR / f"{day}-{base_slug}.md"
    idx = 2
    while path.exists():
        path = NOTES_DIR / f"{day}-{base_slug}-{idx}.md"
        idx += 1

    body = (
        f"---\n"
        f"created_at: {datetime.now().astimezone().isoformat(timespec='seconds')}\n"
        f"source: {args.source}\n"
        f"---\n\n"
        f"{args.content.strip()}\n"
    )
    path.write_text(body, encoding="utf-8")

    if args.commit:
        subprocess.run(["git", "-C", str(MEMORY_ROOT), "add", str(path)], check=True)
        subprocess.run(
            ["git", "-C", str(MEMORY_ROOT), "commit", "-q", "-m", f"note(memory): {path.name}"],
            check=True,
        )

    print(str(path))


if __name__ == "__main__":
    main()
