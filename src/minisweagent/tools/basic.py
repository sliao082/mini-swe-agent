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
import json
import secrets

from . import register


@dataclass
class ReadFile:
    name: str = "read_file"
    description: str = (
        "Read a UTF-8 text file. Optionally specify: start_line/end_line for ranges, "
        "first_n for first N lines, or last_n for last N lines."
    )

    parameters: dict = field(
        default_factory=lambda: {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file to read"},
                "start_line": {
                    "type": "integer",
                    "description": "Starting line number (1-indexed). If end_line is not provided, reads only this line.",
                },
                "end_line": {
                    "type": "integer",
                    "description": "Ending line number (1-indexed). Used with start_line to read a range.",
                },
                "first_n": {
                    "type": "integer",
                    "description": "Read first N lines from the beginning of the file.",
                },
                "last_n": {
                    "type": "integer",
                    "description": "Read last N lines from the end of the file.",
                },
            },
            "required": ["path"],
            "additionalProperties": False,
        }
    )

    def _extract_lines(
        self,
        content: str,
        start_line: int | None = None,
        end_line: int | None = None,
        first_n: int | None = None,
        last_n: int | None = None,
    ) -> str:
        """Extract specific lines from file content."""
        lines = content.splitlines(keepends=True)
        total_lines = len(lines)

        if total_lines == 0:
            return ""

        # Determine which lines to extract
        if first_n is not None:
            # Read first N lines
            if first_n <= 0:
                return ""
            selected_lines = lines[: min(first_n, total_lines)]
        elif last_n is not None:
            # Read last N lines
            if last_n <= 0:
                return ""
            selected_lines = lines[-min(last_n, total_lines) :]
        elif start_line is not None:
            # Read single line or range
            # Convert to 0-indexed
            start_idx = start_line - 1
            if start_idx < 0:
                start_idx = 0
            if start_idx >= total_lines:
                return ""

            if end_line is not None:
                # Read range
                end_idx = end_line - 1
                if end_idx < start_idx:
                    return ""
                if end_idx >= total_lines:
                    end_idx = total_lines - 1
                selected_lines = lines[start_idx : end_idx + 1]
            else:
                # Read single line
                selected_lines = [lines[start_idx]]
        else:
            # Read entire file
            selected_lines = lines

        return "".join(selected_lines)

    def _build_env_command(
        self,
        path_arg: str,
        start_line: int | None = None,
        end_line: int | None = None,
        first_n: int | None = None,
        last_n: int | None = None,
    ) -> str:
        """Build command for environment execution."""
        path_quoted = shlex.quote(path_arg)

        if first_n is not None:
            # Read first N lines
            if first_n <= 0:
                return "echo ''"
            return f"head -n {first_n} -- {path_quoted}"
        elif last_n is not None:
            # Read last N lines
            if last_n <= 0:
                return "echo ''"
            return f"tail -n {last_n} -- {path_quoted}"
        elif start_line is not None:
            # Read single line or range
            if end_line is not None:
                # Read range using sed
                return f"sed -n '{start_line},{end_line}p' -- {path_quoted}"
            else:
                # Read single line using sed
                return f"sed -n '{start_line}p' -- {path_quoted}"
        else:
            # Read entire file
            return f"cat -- {path_quoted}"

    def __call__(self, args: dict, env=None) -> dict:
        path_arg = str(args.get("path", ""))
        start_line = args.get("start_line")
        end_line = args.get("end_line")
        first_n = args.get("first_n")
        last_n = args.get("last_n")

        # Validate that only one line selection method is used
        has_range = start_line is not None
        has_first_n = first_n is not None
        has_last_n = last_n is not None

        active_methods = sum([has_range, has_first_n, has_last_n])
        if active_methods > 1:
            return {
                "output": "Error: Only one of start_line/end_line, first_n, or last_n can be specified",
                "returncode": 2,
            }

        # Validate that end_line is only used with start_line
        if end_line is not None and start_line is None:
            return {
                "output": "Error: end_line can only be used with start_line",
                "returncode": 2,
            }

        # Convert to integers if provided
        try:
            if start_line is not None:
                start_line = int(start_line)
                if start_line < 1:
                    return {"output": "Error: start_line must be >= 1", "returncode": 2}
            if end_line is not None:
                end_line = int(end_line)
                if end_line < 1:
                    return {"output": "Error: end_line must be >= 1", "returncode": 2}
                if start_line is not None and end_line < start_line:
                    return {
                        "output": "Error: end_line must be >= start_line",
                        "returncode": 2,
                    }
            if first_n is not None:
                first_n = int(first_n)
                if first_n < 1:
                    return {"output": "Error: first_n must be >= 1", "returncode": 2}
            if last_n is not None:
                last_n = int(last_n)
                if last_n < 1:
                    return {"output": "Error: last_n must be >= 1", "returncode": 2}
        except (ValueError, TypeError):
            return {
                "output": "Error: Line number parameters must be integers",
                "returncode": 2,
            }

        # If an environment is provided, run inside it
        if env is not None:
            if not path_arg:
                return {"output": "Missing 'path'", "returncode": 2}
            cmd = self._build_env_command(path_arg, start_line, end_line, first_n, last_n)
            return env.execute(cmd)

        # Fallback: host filesystem read
        try:
            p = Path(path_arg).expanduser().resolve()
            if not p.exists():
                return {"output": f"File not found: {path_arg}", "returncode": 2}
            if p.is_dir():
                return {"output": f"Is a directory: {path_arg}", "returncode": 21}

            content = p.read_text(encoding="utf-8", errors="replace")
            extracted_content = self._extract_lines(
                content, start_line, end_line, first_n, last_n
            )
            return {"output": extracted_content, "returncode": 0}
        except FileNotFoundError:
            return {"output": f"File not found: {path_arg}", "returncode": 2}
        except IsADirectoryError:
            return {"output": f"Is a directory: {path_arg}", "returncode": 21}
        except PermissionError:
            return {"output": f"Permission denied: {path_arg}", "returncode": 13}
        except Exception as e:
            return {"output": f"Error reading file: {e}", "returncode": 1}


@dataclass
class WriteFile:
    name: str = "write_file"
    description: str = (
        "Write a UTF-8 text file. Can overwrite entire file (default) "
        "or replace specific line ranges."
    )
    parameters: dict = field(
        default_factory=lambda: {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file"},
                "content": {"type": "string", "description": "Content to write"},
                "start_line": {
                    "type": "integer",
                    "description": "Replace starting from this line (1-indexed)",
                },
                "end_line": {
                    "type": "integer",
                    "description": "Replace up to this line (1-indexed)",
                },
            },
            "required": ["path", "content"],
            "additionalProperties": False,
        }
    )

    def __call__(self, args: dict, env=None) -> dict:
        path_arg = str(args.get("path", "")).strip()
        content = str(args.get("content", ""))
        start_line = args.get("start_line")
        end_line = args.get("end_line")

        if not path_arg:
            return {"output": "Missing 'path'", "returncode": 2}

        # Validate line parameters
        if end_line is not None and start_line is None:
            return {
                "output": "Error: end_line can only be used with start_line",
                "returncode": 2,
            }

        if start_line is not None:
            try:
                start_line = int(start_line)
                if start_line < 1:
                    return {
                        "output": "Error: start_line must be >= 1",
                        "returncode": 2,
                    }
                if end_line is not None:
                    end_line = int(end_line)
                    if end_line < 1:
                        return {
                            "output": "Error: end_line must be >= 1",
                            "returncode": 2,
                        }
                    if end_line < start_line:
                        return {
                            "output": "Error: end_line must be >= start_line",
                            "returncode": 2,
                        }
            except (ValueError, TypeError):
                return {
                    "output": "Error: Line numbers must be integers",
                    "returncode": 2,
                }

        if env is not None:
            path_quoted = shlex.quote(path_arg)

            if start_line is not None:
                # Read existing file content
                read_cmd = f"cat {path_quoted} 2>/dev/null || echo ''"
                read_result = env.execute(read_cmd)

                if read_result.get("returncode") == 0:
                    existing_content = read_result.get("output", "")
                else:
                    existing_content = ""

                lines = existing_content.splitlines(keepends=True)
                start_idx = start_line - 1
                end_idx = end_line if end_line is not None else start_line
                if content.endswith("\n"):
                    content_lines = content.splitlines(keepends=True)
                    if not content_lines or not content_lines[-1].endswith("\n"):
                        if content_lines:
                            content_lines[-1] += "\n"
                        else:
                            content_lines = ["\n"]
                else:
                    content_lines = content.splitlines()
                    content_lines = [line + "\n" for line in content_lines]
                    if end_idx >= len(lines):
                        if content_lines:
                            content_lines[-1] = content_lines[-1].rstrip("\n")

                new_lines = lines[:start_idx] + content_lines + lines[end_idx:]
                final_content = "".join(new_lines)
            else:
                final_content = content

            # Use bash heredoc to avoid stdin dependency
            # Generate a unique delimiter to prevent early termination if content contains the delimiter
            # Use quoted delimiter ('DELIMITER') to prevent variable expansion, ensuring content is written as-is
            delimiter = f"WRITE_FILE_{secrets.token_hex(8)}"
            
            # Use heredoc to write content directly to file, completely avoiding shell escaping issues
            # Format: cat > file << 'DELIMITER'\ncontent\nDELIMITER
            # Note: Using single-quoted delimiter prevents variable expansion in content
            write_cmd = f"cat > {path_quoted} << '{delimiter}'\n{final_content}\n{delimiter}"
            
            write_result = env.execute(write_cmd)

            if write_result.get("returncode") == 0:
                byte_count = len(final_content.encode("utf-8"))
                if start_line is not None:
                    return {
                        "output": f"Replaced lines {start_line}-{end_line or start_line} in {path_arg}",
                        "returncode": 0,
                    }
                else:
                    return {
                        "output": f"Wrote {byte_count} bytes to {path_arg}",
                        "returncode": 0,
                    }
            else:
                return {
                    "output": f"Error writing file: {write_result.get('output', 'Unknown error')}",
                    "returncode": write_result.get("returncode", 1),
                }

        try:
            p = Path(path_arg).expanduser().resolve()

            if not p.parent.exists():
                p.parent.mkdir(parents=True, exist_ok=True)

            if start_line is not None:
                if p.exists():
                    existing_content = p.read_text(encoding="utf-8", errors="replace")
                    lines = existing_content.splitlines(keepends=True)
                else:
                    lines = []

                start_idx = start_line - 1
                end_idx = end_line if end_line is not None else start_line

                if content.endswith("\n"):
                    content_lines = content.splitlines(keepends=True)
                    if not content_lines or not content_lines[-1].endswith("\n"):
                        if content_lines:
                            content_lines[-1] += "\n"
                        else:
                            content_lines = ["\n"]
                else:
                    content_lines = content.splitlines()
                    content_lines = [line + "\n" for line in content_lines]
                    if end_idx >= len(lines):
                        if content_lines:
                            content_lines[-1] = content_lines[-1].rstrip("\n")

                new_lines = lines[:start_idx] + content_lines + lines[end_idx:]
                final_content = "".join(new_lines)
                p.write_text(final_content, encoding="utf-8")

                return {
                    "output": f"Replaced lines {start_line}-{end_line} in {p}",
                    "returncode": 0,
                }

            p.write_text(content, encoding="utf-8")
            return {
                "output": f"Wrote {len(content.encode('utf-8'))} bytes to {p}",
                "returncode": 0,
            }

        except PermissionError:
            return {
                "output": f"Permission denied: {path_arg}",
                "returncode": 13,
            }
        except IsADirectoryError:
            return {
                "output": f"Is a directory: {path_arg}",
                "returncode": 21,
            }
        except Exception as e:
            return {"output": f"Error writing file: {e}", "returncode": 1}


register(ReadFile())
register(WriteFile())
