"""PostToolUse hook: ruff on the Python file just edited. Exit code 2 shows the problems to
Claude, which fixes them; it never changes the file itself."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    path = Path(json.load(sys.stdin).get("tool_input", {}).get("file_path") or "")
    if path.suffix != ".py" or not path.is_file() or ROOT not in path.resolve().parents:
        return 0
    result = subprocess.run([sys.executable, "-m", "ruff", "check", "--quiet",
                             "--output-format", "concise", str(path)],
                            cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    if result.returncode == 0 or "No module named ruff" in result.stderr:
        return 0
    print(result.stdout + result.stderr, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
