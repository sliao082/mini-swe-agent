from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Tuple, Set, List
import re
import shlex

from . import register


@dataclass(slots=True)
class SearchFileContent:
    name: str = "search_file_content"
    description: str = "Search for patterns in a file and show surrounding context."
    parameters: dict = field(
        default_factory=lambda: {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Path to the file to search",
                },
                "pattern": {
                    "type": "string",
                    "description": "Pattern to search for (can be a regex)",
                },
                "context_lines": {
                    "type": "integer",
                    "description": "Number of context lines to show before and after matches (default: 3)",
                    "default": 3,
                },
            },
            "required": ["path", "pattern"],
            "additionalProperties": False,
        }
    )

    MAX_CONTEXT_LINES: int = 50
    MAX_OUTPUT_CHARS: int = 50_000

    def __call__(self, args: dict, env: Optional[object] = None) -> dict:
        try:
            path, pattern_arg, context = self._validate_args(args)
        except ValueError as e:
            return {"output": str(e), "returncode": 2}

        if env is not None:
            result = self._run_grep(path, pattern_arg, context, env)
            if result["returncode"] in (0, 1, 2):
                if result["returncode"] == 1:
                    return {"output": f"No matches found for pattern '{pattern_arg}'", "returncode": 0}
                return result

        return self._search_host(path, pattern_arg, context)

    def _validate_args(self, args: dict) -> Tuple[Path, str, int]:
        path_arg = str(args.get("path", "")).strip()
        pattern_arg = str(args.get("pattern", "")).strip()
        context_raw = args.get("context_lines", 3)

        if not path_arg:
            raise ValueError("Missing 'path'")
        if not pattern_arg:
            raise ValueError("Missing 'pattern'")

        try:
            context = int(context_raw)
        except (ValueError, TypeError):
            context = 3
        if context < 0:
            context = 0
        if context > self.MAX_CONTEXT_LINES:
            context = self.MAX_CONTEXT_LINES

        p = Path(path_arg).expanduser()
        return p, pattern_arg, context

    @staticmethod
    def _compile_pattern(pattern_arg: str) -> Tuple[re.Pattern | str, bool]:
        """
        Compile the regex pattern and if there are any errors then treat it as substring match
        Returns (pattern_or_literal, is_regex).
        """
        try:
            return re.compile(pattern_arg), True
        except re.error:
            return pattern_arg, False

    def _run_grep(self, path: Path, pattern_arg: str, context: int, env: object) -> dict:
        """
        Use grep with context and line numbers via provided env.
        Expected env interface: env.execute(cmd: str) -> {"output": str, "returncode": int}
        """
        cmd = f"grep -n -E -C {context} -- {shlex.quote(pattern_arg)} {shlex.quote(str(path))}"
        result = env.execute(cmd)
        rc = result.get("returncode", 1)
        out = result.get("output", "")

        if rc == 2:
            lower = out.lower()
            if "no such file" in lower or "not found" in lower:
                return {"output": f"File not found: {str(path)}", "returncode": 2}
            if "is a directory" in lower:
                return {"output": f"Is a directory: {str(path)}", "returncode": 21}
            if "permission denied" in lower:
                return {"output": f"Permission denied: {str(path)}", "returncode": 13}
            return {"output": f"Error searching file: {out}", "returncode": 1}

        return {"output": out, "returncode": rc}

    def _search_host(self, path: Path, pattern_arg: str, context: int) -> dict:
        try:
            if not path.exists():
                return {"output": f"File not found: {str(path)}", "returncode": 2}
            if path.is_dir():
                return {"output": f"Is a directory: {str(path)}", "returncode": 21}

            text = path.read_text(encoding="utf-8", errors="replace")
            lines = text.splitlines()

            pattern, is_regex = self._compile_pattern(pattern_arg)
            match_idx: Set[int] = set()
            include_idx: Set[int] = set()

            for i, line in enumerate(lines):
                if self._line_matches(line, pattern, is_regex):
                    match_idx.add(i)
                    start = max(0, i - context)
                    end = min(len(lines), i + context + 1)
                    include_idx.update(range(start, end))

            if not match_idx:
                return {"output": f"No matches found for pattern '{pattern_arg}'", "returncode": 0}

            output = self._render_with_context(lines, match_idx, include_idx)
            if len(output) > self.MAX_OUTPUT_CHARS:
                remainder = len(output) - self.MAX_OUTPUT_CHARS
                output = output[: self.MAX_OUTPUT_CHARS] + f"\n... (output truncated, {remainder} more characters)"

            return {"output": output, "returncode": 0}

        except PermissionError:
            return {"output": f"Permission denied: {str(path)}", "returncode": 13}
        except IsADirectoryError:
            return {"output": f"Is a directory: {str(path)}", "returncode": 21}
        except FileNotFoundError:
            return {"output": f"File not found: {str(path)}", "returncode": 2}
        except Exception as e:
            return {"output": f"Error searching file: {e}", "returncode": 1}

    @staticmethod
    def _line_matches(line: str, pattern: re.Pattern | str, is_regex: bool) -> bool:
        if is_regex:
            return bool(pattern.search(line))
        return str(pattern) in line

    @staticmethod
    def _render_with_context(
            lines: List[str], match_idx: Set[int], include_idx: Set[int]
    ) -> str:
        output_lines: List[str] = []
        sorted_idx = sorted(include_idx)
        prev = None

        for idx in sorted_idx:
            if prev is not None and idx > prev + 1:
                output_lines.append("")

            marker = "-->" if idx in match_idx else "   "
            output_lines.append(f"{marker} {idx + 1}:{lines[idx]}")
            prev = idx

        return "\n".join(output_lines)


register(SearchFileContent())
