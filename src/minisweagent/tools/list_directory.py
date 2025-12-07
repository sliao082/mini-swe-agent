"""List directory tool for better directory navigation.

This tool lists directory contents with optional filtering and formatting.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import shlex

from . import register


@dataclass
class ListDirectory:
    name: str = "list_directory"
    description: str = (
        "List directory contents. Can filter by file type (files, directories, or all). "
        "Returns formatted list of items in the directory."
    )
    parameters: dict = field(
        default_factory=lambda: {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Path to the directory to list (default: current directory)",
                    "default": ".",
                },
                "file_type": {
                    "type": "string",
                    "description": "Filter by type: 'files', 'directories', or 'all' (default: 'all')",
                    "enum": ["files", "directories", "all"],
                    "default": "all",
                },
                "pattern": {
                    "type": "string",
                    "description": "Optional glob pattern to filter items (e.g., '*.py')",
                },
            },
            "required": [],
            "additionalProperties": False,
        }
    )

    def __call__(self, args: dict, env=None) -> dict:
        path_arg = args.get("path", ".")
        file_type = args.get("file_type", "all")
        pattern = args.get("pattern")

        # If an environment is provided, run ls inside it
        if env is not None:
            path_quoted = shlex.quote(str(path_arg))
            
            if file_type == "files":
                cmd = f"find {path_quoted} -maxdepth 1 -type f"
            elif file_type == "directories":
                cmd = f"find {path_quoted} -maxdepth 1 -type d ! -path {path_quoted}"
            else:
                cmd = f"ls -1 {path_quoted} 2>/dev/null || find {path_quoted} -maxdepth 1 -mindepth 1"
            
            if pattern:
                pattern_quoted = shlex.quote(pattern)
                if file_type == "files":
                    cmd = f"find {path_quoted} -maxdepth 1 -type f -name {pattern_quoted}"
                elif file_type == "directories":
                    cmd = f"find {path_quoted} -maxdepth 1 -type d -name {pattern_quoted} ! -path {path_quoted}"
                else:
                    cmd = f"find {path_quoted} -maxdepth 1 -mindepth 1 -name {pattern_quoted}"
            
            result = env.execute(cmd)
            # Clean up the output - remove the directory itself from find results
            if result.get("returncode") == 0:
                output = result.get("output", "")
                lines = [line for line in output.splitlines() if line.strip()]
                result["output"] = "\n".join(lines)
            return result

        # Fallback: host filesystem search
        try:
            dir_path = Path(path_arg).expanduser().resolve()
            if not dir_path.exists():
                return {"output": f"Directory not found: {path_arg}", "returncode": 2}
            if not dir_path.is_dir():
                return {"output": f"Not a directory: {path_arg}", "returncode": 21}

            items = []
            for item in dir_path.iterdir():
                if pattern:
                    if not item.name.endswith(pattern.replace("*", "")) and pattern not in item.name:
                        # Simple pattern matching
                        if "*" in pattern:
                            import fnmatch
                            if not fnmatch.fnmatch(item.name, pattern):
                                continue
                        else:
                            if pattern not in item.name:
                                continue

                if file_type == "files" and item.is_file():
                    items.append(item.name)
                elif file_type == "directories" and item.is_dir():
                    items.append(item.name)
                elif file_type == "all":
                    items.append(item.name)

            items.sort()
            
            if not items:
                return {"output": f"No items found in {path_arg}", "returncode": 0}

            result = "\n".join(items)
            return {"output": result, "returncode": 0}
        except PermissionError:
            return {"output": f"Permission denied: {path_arg}", "returncode": 13}
        except Exception as e:
            return {"output": f"Error listing directory: {e}", "returncode": 1}


register(ListDirectory())


