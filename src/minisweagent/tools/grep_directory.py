"""Grep directory tool for searching patterns across multiple files.

This tool searches for patterns in all files within a directory tree.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import shlex

from . import register


@dataclass
class GrepDirectory:
    name: str = "grep_directory"
    description: str = (
        "Search for patterns across multiple files in a directory tree. "
        "Returns matching lines with file paths and line numbers. "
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
                "directory": {
                    "type": "string",
                    "description": "Directory to search in (default: current directory)",
                    "default": ".",
                },
                "file_pattern": {
                    "type": "string",
                    "description": "Optional file name pattern to filter files (e.g., '*.py')",
                },
                "case_sensitive": {
                    "type": "boolean",
                    "description": "Whether the search should be case-sensitive (default: true)",
                    "default": True,
                },
                "max_results": {
                    "type": "integer",
                    "description": "Maximum number of matching lines to return (default: 100)",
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
        file_pattern = args.get("file_pattern")
        case_sensitive = args.get("case_sensitive", True)
        max_results = args.get("max_results", 100)

        if not pattern:
            return {"output": "Missing 'pattern'", "returncode": 2}

        try:
            max_results = int(max_results)
            if max_results < 1:
                max_results = 100
        except (ValueError, TypeError):
            max_results = 100

        # If an environment is provided, run grep inside it
        if env is not None:
            dir_quoted = shlex.quote(str(directory))
            pattern_quoted = shlex.quote(pattern)
            
            flags = "-rn"
            if not case_sensitive:
                flags += " -i"
            
            if file_pattern:
                file_pattern_quoted = shlex.quote(file_pattern)
                # Use find + grep combination
                cmd = f"find {dir_quoted} -type f -name {file_pattern_quoted} -exec grep {flags} -E -- {pattern_quoted} {{}} + 2>/dev/null | head -n {max_results}"
            else:
                cmd = f"grep {flags} -E -- {pattern_quoted} {dir_quoted} 2>/dev/null | head -n {max_results}"
            
            return env.execute(cmd)

        # Fallback: host filesystem search
        try:
            dir_path = Path(directory).expanduser().resolve()
            if not dir_path.exists():
                return {"output": f"Directory not found: {directory}", "returncode": 2}
            if not dir_path.is_dir():
                return {"output": f"Not a directory: {directory}", "returncode": 21}

            import re
            flags = 0 if case_sensitive else re.IGNORECASE
            
            try:
                compiled_pattern = re.compile(pattern, flags)
            except re.error as e:
                return {"output": f"Error: Invalid regex pattern: {e}", "returncode": 2}

            matches = []
            for file_path in dir_path.rglob("*"):
                if not file_path.is_file():
                    continue
                
                if file_pattern:
                    import fnmatch
                    if not fnmatch.fnmatch(file_path.name, file_pattern):
                        continue

                try:
                    content = file_path.read_text(encoding="utf-8", errors="replace")
                    lines = content.splitlines(keepends=True)
                    for line_num, line in enumerate(lines, start=1):
                        if compiled_pattern.search(line):
                            rel_path = file_path.relative_to(dir_path)
                            matches.append(f"{rel_path}:{line_num}:{line.rstrip()}")
                            if len(matches) >= max_results:
                                break
                except (UnicodeDecodeError, PermissionError):
                    continue
                
                if len(matches) >= max_results:
                    break

            if not matches:
                return {"output": f"No matches found for pattern '{pattern}'", "returncode": 0}

            result = "\n".join(matches)
            return {"output": result, "returncode": 0}
        except PermissionError:
            return {"output": f"Permission denied: {directory}", "returncode": 13}
        except Exception as e:
            return {"output": f"Error searching directory: {e}", "returncode": 1}


register(GrepDirectory())

