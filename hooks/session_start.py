#!/usr/bin/env python3
"""Emit lightweight HandShake startup context for plugin hooks."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def additional_context() -> str:
    return (
        "<HANDSHAKE_PLUGIN_CONTEXT>\n"
        f"Follow {ROOT / 'skills/handshake/SKILL.md'} and project instructions. "
        f'For STATUS run python "{ROOT / "skills/handshake/scripts/recall.py"}" '
        '"<project-root>" once. Use --probe for missing facts. Expand a clear hit or rephrase once if needed. '
        "Skip full logs and version files at startup.\n"
        "</HANDSHAKE_PLUGIN_CONTEXT>"
    )


def main() -> int:
    context = additional_context()
    if os.environ.get("CLAUDE_PLUGIN_ROOT"):
        payload = {
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": context,
            }
        }
    else:
        payload = {"additional_context": context}

    sys.stdout.buffer.write((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
