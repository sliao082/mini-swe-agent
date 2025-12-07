"""Find files tool for searching files by name pattern.

This tool searches for files matching a pattern in a directory tree.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import shlex

from . import register


@dataclass
class FindFiles:
    name: str = "find_files"
    description: str = (
        "Find files in a directory tree matching a name pattern. "
        "Supports glob patterns (e.g., '*.py', 'test_*.py'). "
        "Returns list of matching file paths."
    )
    parameters: dict = field(
        default_factory=lambda: {
            "type": "object",
            "properties": {
                "pattern": {
                    "type": "string",
                    "description": "File name pattern to search for (glob pattern, e.g., '*.py', 'test_*.py')",
                },
                "directory": {
                    "type": "string",
                    "description": "Directory to search in (default: current directory)",
                    "default": ".",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Maximum number of results to return (default: 100)",
                    "default": 100,
                },
            },
            "required": ["pattern"],
            "additionalProperties": False,
        }
    )

    def __call__(self, args: dict, env=None) -> dict:
        pattern = args.get("pattern", "")
        directory = args.get("directory", ".")
        max_results = args.get("max_results", 100)

        if not pattern:
            return {"output": "Missing 'pattern'", "returncode": 2}

        try:
            max_results = int(max_results)
            if max_results < 1:
                max_results = 100
        except (ValueError, TypeError):
            max_results = 100

        # If an environment is provided, run find inside it
        if env is not None:
            dir_quoted = shlex.quote(str(directory))
            pattern_quoted = shlex.quote(pattern)
            # Use find command with -name pattern
            # Limit results with head to avoid too much output
            cmd = f"find {dir_quoted} -name {pattern_quoted} -type f 2>/dev/null | head -n {max_results}"
            return env.execute(cmd)

        # Fallback: host filesystem search
        try:
            dir_path = Path(directory).expanduser().resolve()
            if not dir_path.exists():
                return {"output": f"Directory not found: {directory}", "returncode": 2}
            if not dir_path.is_dir():
                return {"output": f"Not a directory: {directory}", "returncode": 21}

            # Use glob pattern matching
            matches = []
            for path in dir_path.rglob(pattern):
                if path.is_file():
                    matches.append(str(path))
                    if len(matches) >= max_results:
                        break

            if not matches:
                return {"output": f"No files found matching pattern '{pattern}'", "returncode": 0}

            result = "\n".join(matches)
            return {"output": result, "returncode": 0}
        except PermissionError:
            return {"output": f"Permission denied: {directory}", "returncode": 13}
        except Exception as e:
            return {"output": f"Error searching files: {e}", "returncode": 1}


register(FindFiles())


