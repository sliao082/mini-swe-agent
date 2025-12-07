"""Find definition tool for locating where functions/classes are defined.

This tool helps find the definition of a symbol (function, class, variable) in the codebase.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
import shlex

from . import register


@dataclass
class FindDefinition:
    name: str = "find_definition"
    description: str = (
        "Find where a function, class, or variable is defined in the codebase. "
        "Searches for 'def function_name', 'class ClassName', or 'variable_name = ' patterns. "
        "Returns file paths and line numbers where the symbol is defined."
    )
    parameters: dict = field(
        default_factory=lambda: {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Symbol name to find (function, class, or variable name)",
                },
                "symbol_type": {
                    "type": "string",
                    "description": "Type of symbol: 'function', 'class', 'variable', or 'any' (default: 'any')",
                    "enum": ["function", "class", "variable", "any"],
                    "default": "any",
                },
                "directory": {
                    "type": "string",
                    "description": "Directory to search in (default: current directory)",
                    "default": ".",
                },
            },
            "required": ["symbol"],
            "additionalProperties": False,
        }
    )

    def __call__(self, args: dict, env=None) -> dict:
        symbol = args.get("symbol", "").strip()
        symbol_type = args.get("symbol_type", "any").strip()
        directory = args.get("directory", ".").strip()

        if not symbol:
            return {"output": "Missing 'symbol'", "returncode": 2}

        # Build search patterns based on symbol type
        patterns = self._build_patterns(symbol, symbol_type)

        # If environment provided, search in Docker
        if env is not None:
            dir_quoted = shlex.quote(directory)
            
            # Build grep command for all patterns
            grep_patterns = " -e ".join([shlex.quote(p) for p in patterns])
            cmd = f"grep -rn -e {grep_patterns} {dir_quoted} --include='*.py' 2>/dev/null | head -n 20"
            
            result = env.execute(cmd)
            output = result.get("output", "")
            
            if not output or result.get("returncode") != 0:
                return {
                    "output": f"No definition found for '{symbol}' in {directory}",
                    "returncode": 0,
                }
            
            return {
                "output": f"Definitions of '{symbol}':\n{output}",
                "returncode": 0,
            }

        # Host filesystem search
        try:
            dir_path = Path(directory).expanduser().resolve()
            if not dir_path.exists():
                return {"output": f"Directory not found: {directory}", "returncode": 2}
            if not dir_path.is_dir():
                return {"output": f"Not a directory: {directory}", "returncode": 21}

            matches = []
            for py_file in dir_path.rglob("*.py"):
                try:
                    content = py_file.read_text(encoding="utf-8", errors="replace")
                    lines = content.splitlines()
                    
                    for line_num, line in enumerate(lines, start=1):
                        for pattern in patterns:
                            if re.search(pattern, line):
                                rel_path = py_file.relative_to(dir_path)
                                matches.append(f"{rel_path}:{line_num}:{line.strip()}")
                                break  # Only add once per line
                        
                        if len(matches) >= 20:
                            break
                except (UnicodeDecodeError, PermissionError):
                    continue
                
                if len(matches) >= 20:
                    break

            if not matches:
                return {
                    "output": f"No definition found for '{symbol}' in {directory}",
                    "returncode": 0,
                }

            result = "\n".join(matches)
            return {
                "output": f"Definitions of '{symbol}':\n{result}",
                "returncode": 0,
            }
        except Exception as e:
            return {
                "output": f"Error searching for definition: {e}",
                "returncode": 1,
            }

    def _build_patterns(self, symbol: str, symbol_type: str) -> list[str]:
        """Build regex patterns based on symbol type."""
        patterns = []
        
        if symbol_type in ("function", "any"):
            # Match function definitions: def symbol(...):
            patterns.append(rf"^\s*def\s+{re.escape(symbol)}\s*\(")
        
        if symbol_type in ("class", "any"):
            # Match class definitions: class symbol(...):
            patterns.append(rf"^\s*class\s+{re.escape(symbol)}\s*[\(:]")
        
        if symbol_type in ("variable", "any"):
            # Match variable assignments: symbol = 
            patterns.append(rf"^\s*{re.escape(symbol)}\s*=")
        
        return patterns


register(FindDefinition())

