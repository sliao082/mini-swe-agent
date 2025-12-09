"""Check syntax tool for validating Python code before submitting.

This tool checks if Python files have valid syntax and reports errors.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import shlex

from . import register


@dataclass
class CheckSyntax:
    name: str = "check_syntax"
    description: str = (
        "Check Python file syntax for errors. "
        "Validates that code is syntactically correct before submitting. "
        "Returns syntax errors if any, or success message."
    )
    parameters: dict = field(
        default_factory=lambda: {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Path to Python file to check",
                },
            },
            "required": ["path"],
            "additionalProperties": False,
        }
    )

    def __call__(self, args: dict, env=None) -> dict:
        path_arg = args.get("path", "").strip()

        if not path_arg:
            return {"output": "Missing 'path'", "returncode": 2}

        # If environment provided, check syntax in Docker
        if env is not None:
            path_quoted = shlex.quote(path_arg)
            cmd = f"python -m py_compile {path_quoted} 2>&1"
            result = env.execute(cmd)
            
            if result.get("returncode") == 0:
                return {
                    "output": f"✓ Syntax check passed for {path_arg}",
                    "returncode": 0,
                }
            else:
                return {
                    "output": f"✗ Syntax error in {path_arg}:\n{result.get('output', '')}",
                    "returncode": 1,
                }

        # Host filesystem check
        try:
            import py_compile
            
            p = Path(path_arg).expanduser().resolve()
            if not p.exists():
                return {"output": f"File not found: {path_arg}", "returncode": 2}
            if not p.is_file():
                return {"output": f"Not a file: {path_arg}", "returncode": 21}
            
            # Compile the file
            py_compile.compile(str(p), doraise=True)
            return {
                "output": f"✓ Syntax check passed for {path_arg}",
                "returncode": 0,
            }
        except py_compile.PyCompileError as e:
            return {
                "output": f"✗ Syntax error in {path_arg}:\n{e}",
                "returncode": 1,
            }
        except Exception as e:
            return {
                "output": f"Error checking syntax: {e}",
                "returncode": 1,
            }


register(CheckSyntax())

