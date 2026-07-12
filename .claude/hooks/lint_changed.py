#!/usr/bin/env python3
"""PostToolUse hook: lint whatever the agent just wrote.

Backend .py files -> ruff check on that file (fast; full pytest stays in the
/next-step and /review-step commands, not on every edit).
Frontend .ts/.tsx files -> eslint on that file if node_modules exists.
Never blocks (always exit 0); prints findings so the agent sees and fixes them.
"""
import json
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str], cwd: str | None = None) -> None:
    try:
        result = subprocess.run(
            cmd, cwd=cwd, capture_output=True, text=True, timeout=60
        )
        output = (result.stdout + result.stderr).strip()
        if result.returncode != 0 and output:
            print(f"[hook lint] {' '.join(cmd)} reported issues:\n{output}")
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        print(f"[hook lint] skipped ({exc.__class__.__name__})")


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0

    path = str((payload.get("tool_input") or {}).get("file_path", ""))
    if not path:
        return 0
    p = Path(path)

    if p.suffix == ".py" and "backend" in p.parts:
        run(["uv", "run", "ruff", "check", str(p)], cwd="backend")
    elif p.suffix in (".ts", ".tsx") and "frontend" in p.parts:
        if Path("frontend/node_modules").exists():
            run(["npx", "eslint", "--no-warn-ignored", str(p)], cwd="frontend")

    return 0


if __name__ == "__main__":
    sys.exit(main())
