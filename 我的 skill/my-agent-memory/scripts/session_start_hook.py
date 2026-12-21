#!/usr/bin/env python3
"""Antigravity SessionStart hook: injects progressive-disclosure memory summary.

Reads Codex-v2-compatible read_path_v2.md + memory_summary.md from ~/.agents/memory/
and emits strict protojson injectSteps for Antigravity. Always fails open (<25ms).
"""

import json
import os
import sys
from pathlib import Path

MEMORY_ROOT = Path(os.environ.get("AGENT_MEMORY_ROOT", str(Path.home() / ".agents" / "memory"))).expanduser()
TEMPLATE_PATH = MEMORY_ROOT / "templates" / "read_path_v2.md"
SUMMARY_PATH = MEMORY_ROOT / "memory_summary.md"


def main() -> None:
    try:
        raw_stdin = sys.stdin.read().strip()
        payload = json.loads(raw_stdin) if raw_stdin else {}
    except Exception:
        payload = {}

    # Never inject into an Auto-Dream consolidation run itself.
    last_input = str(payload.get("lastUserInput") or "")
    if "[AUTO-DREAM-RUN]" in last_input:
        print("{}")
        return

    try:
        if not SUMMARY_PATH.is_file():
            print("{}")
            return
        summary_text = SUMMARY_PATH.read_text(encoding="utf-8").strip()
        if not summary_text:
            print("{}")
            return

        if TEMPLATE_PATH.is_file():
            template = TEMPLATE_PATH.read_text(encoding="utf-8")
            injected = (
                template.replace("{{ base_path }}", str(MEMORY_ROOT))
                .replace("{{ memory_summary }}", summary_text)
                .strip()
            )
        else:
            injected = (
                "## Memory\n\n"
                "========= MEMORY_SUMMARY BEGINS =========\n"
                f"{summary_text}\n"
                "========= MEMORY_SUMMARY ENDS ========="
            )

        out = {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": injected,
                    }
                }
            ]
        }
        sys.stdout.write(json.dumps(out, ensure_ascii=False))
    except Exception:
        # Fail open so hook errors never disrupt session startup.
        sys.stdout.write("{}")


if __name__ == "__main__":
    main()
