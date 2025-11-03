"""Basic, safe local tools: read_file and write_file.

Both tools are synchronous and return a dict matching the environment
execute result shape: {"output": str, "returncode": int}.

Safety considerations (kept simple on purpose for a starter set):
- Paths are resolved to absolute paths.
- write_file creates parent directories as needed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import shlex

from . import register


@dataclass
class ReadFile:
    name: str = "read_file"
    description: str = (
        "Read a UTF-8 text file. Optionally specify specific line numbers to read (1-indexed). "
        "If no line_numbers are provided, reads the entire file. "
        "Duplicate line numbers are automatically removed, and lines are returned in order of appearance."
    )
    parameters: dict = field(
        default_factory=lambda: {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file to read"},
                "line_numbers": {
                    "type": "array",
                    "items": {"type": "integer", "minimum": 1},
                    "description": "Optional: Specific line numbers to read (1-indexed). If provided, only these lines are returned. If omitted, entire file is read.",
                },
            },
            "required": ["path"],
            "additionalProperties": False,
        }
    )

    def _extract_lines(self, content: str, args: dict) -> str:
        """Extract requested lines from file content."""
        lines = content.splitlines(keepends=True)
        total_lines = len(lines)

        if "line_numbers" in args and args["line_numbers"]:
            line_nums = args["line_numbers"]
            if not isinstance(line_nums, list):
                return f"Error: line_numbers must be a list, got {type(line_nums).__name__}"

            valid_lines = []
            seen = set()
            for num in line_nums:
                if not isinstance(num, int) or num < 1:
                    continue
                if num > total_lines:
                    continue
                if num not in seen:
                    valid_lines.append(num)
                    seen.add(num)

            if not valid_lines:
                return f"Error: No valid line numbers found. File has {total_lines} lines."


            selected = [lines[i - 1] for i in valid_lines]
            return "".join(selected)


        return content

    def _build_env_command(self, path_arg: str, args: dict) -> str:
        """Build command for environment execution (using sed)."""
        if "line_numbers" in args and args["line_numbers"]:
            line_nums = args["line_numbers"]
            if not isinstance(line_nums, list):
                return None

            valid_lines = [num for num in line_nums if isinstance(num, int) and num >= 1]
            if not valid_lines:
                return None

            line_specs = ";".join(f"{i}p" for i in valid_lines)
            return f"sed -n '{line_specs}' -- {shlex.quote(path_arg)}"


        return f"cat -- {shlex.quote(path_arg)}"

    def __call__(self, args: dict, env=None) -> dict:
        path_arg = str(args.get("path", ""))
        if not path_arg:
            return {"output": "Missing 'path'", "returncode": 2}

        # If an environment is provided, run inside it so reads happen in the sandbox (e.g., /testbed)
        if env is not None:
            cmd = self._build_env_command(path_arg, args)
            if cmd is None:
                return {"output": "Invalid line_numbers parameter", "returncode": 2}
            return env.execute(cmd)

        # Fallback: host filesystem read
        try:
            p = Path(path_arg).expanduser().resolve()
            content = p.read_text(encoding="utf-8", errors="replace")
            extracted = self._extract_lines(content, args)

            if extracted.startswith("Error:"):
                return {"output": extracted, "returncode": 2}
            return {"output": extracted, "returncode": 0}
        except FileNotFoundError:
            return {"output": f"File not found: {path_arg}", "returncode": 2}
        except IsADirectoryError:
            return {"output": f"Is a directory: {path_arg}", "returncode": 21}
        except PermissionError:
            return {"output": f"Permission denied: {path_arg}", "returncode": 13}
        except Exception as e:  # pragma: no cover - generic safety net
            return {"output": f"Error reading file: {e}", "returncode": 1}


# Register defaults on import for convenience
register(ReadFile())
