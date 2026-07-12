#!/usr/bin/env python3
"""PreToolUse hook: block agent writes to protected paths.

Reads the tool-call JSON from stdin. Exit code 2 blocks the tool call and
feeds stderr back to the agent; exit 0 allows it.
Protected: .env (but not .env.example), data/output/, raw dataset files.
"""
import json
import sys

PROTECTED_SUBSTRINGS = (
    "data/output/",
    "telemetry_logs.jsonl",
    "employees.csv",
)


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0  # malformed payload — do not block on hook failure

    tool_input = payload.get("tool_input", {}) or {}
    path = str(tool_input.get("file_path", ""))
    if not path:
        return 0

    norm = path.replace("\\", "/")
    base = norm.rsplit("/", 1)[-1]

    if base == ".env":
        print("Blocked: never create or edit .env — use .env.example.", file=sys.stderr)
        return 2

    for fragment in PROTECTED_SUBSTRINGS:
        if fragment in norm:
            print(
                f"Blocked: '{path}' is protected (raw dataset / generated output). "
                "The generator's output is a given input — see CLAUDE.md 'Do NOT'.",
                file=sys.stderr,
            )
            return 2

    return 0


if __name__ == "__main__":
    sys.exit(main())
