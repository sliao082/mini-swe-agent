"""Grep tool for searching patterns in file contents.

This tool searches for patterns in files and returns matching lines with line numbers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
import shlex

from . import register


@dataclass
class Grep:
    name: str = "grep"
    description: str = (
        "Search for patterns in file contents. "
        "Returns matching lines with their line numbers. "
        "Supports case-sensitive and case-insensitive search."
    )
    parameters: dict = field(
        default_factory=lambda: {
            "type": "object",
            "properties": {
                "pattern": {
                    "type": "string",
                    "description": "The search pattern (regex supported)",
                },
                "path": {
                    "type": "string",
                    "description": "Path to the file to search",
                },
                "case_sensitive": {
                    "type": "boolean",
                    "description": "Whether the search should be case-sensitive (default: true)",
                    "default": True,
                },
            },
            "required": ["pattern", "path"],
            "additionalProperties": False,
        }
    )

    def _search_in_content(self, content: str, pattern: str, case_sensitive: bool) -> str:
        """Search for pattern in content and return matching lines with line numbers."""
        lines = content.splitlines(keepends=True)
        flags = 0 if case_sensitive else re.IGNORECASE

        try:
            compiled_pattern = re.compile(pattern, flags)
        except re.error as e:
            return f"Error: Invalid regex pattern: {e}"

        matches = []
        for line_num, line in enumerate(lines, start=1):
            if compiled_pattern.search(line):
                matches.append(f"{line_num}:{line}")

        if not matches:
            return ""

        return "".join(matches)

    def _build_env_command(self, path_arg: str, pattern_arg: str, case_sensitive: bool) -> str:
        """Build grep command for environment execution."""
        flags = "-n"
        if not case_sensitive:
            flags += " -i"

        return f"grep {flags} -E -- {shlex.quote(pattern_arg)} {shlex.quote(path_arg)}"

    def __call__(self, args: dict, env=None) -> dict:
        pattern = args.get("pattern", "")
        path_arg = args.get("path", "")

        if not pattern:
            return {"output": "Missing 'pattern'", "returncode": 2}
        if not path_arg:
            return {"output": "Missing 'path'", "returncode": 2}

        case_sensitive = args.get("case_sensitive", True)

        # If an environment is provided, run grep inside it
        if env is not None:
            cmd = self._build_env_command(path_arg, pattern, case_sensitive)
            return env.execute(cmd)

        # Fallback: host filesystem search
        try:
            p = Path(path_arg).expanduser().resolve()
            if not p.exists():
                return {"output": f"File not found: {path_arg}", "returncode": 2}
            if p.is_dir():
                return {"output": f"Is a directory: {path_arg}", "returncode": 21}

            content = p.read_text(encoding="utf-8", errors="replace")
            result = self._search_in_content(content, pattern, case_sensitive)

            if result.startswith("Error:"):
                return {"output": result, "returncode": 2}

            if not result:
                return {"output": "", "returncode": 1}  # No matches found

            return {"output": result, "returncode": 0}
        except PermissionError:
            return {"output": f"Permission denied: {path_arg}", "returncode": 13}
        except Exception as e:  # pragma: no cover - generic safety net
            return {"output": f"Error searching file: {e}", "returncode": 1}


register(Grep())

