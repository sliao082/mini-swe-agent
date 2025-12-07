"""Apply patch tool for safely applying diffs to files.

This tool applies unified diff patches to files, which is more reliable than manual editing
for complex changes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import shlex

from . import register


@dataclass
class ApplyPatch:
    name: str = "apply_patch"
    description: str = (
        "Apply a unified diff patch to a file. "
        "Useful for applying precise changes without manual line editing. "
        "Returns success/failure status."
    )
    parameters: dict = field(
        default_factory=lambda: {
            "type": "object",
            "properties": {
                "patch_content": {
                    "type": "string",
                    "description": "The unified diff patch content (starting with --- and +++)",
                },
                "directory": {
                    "type": "string",
                    "description": "Directory to apply patch in (default: current directory)",
                    "default": ".",
                },
            },
            "required": ["patch_content"],
            "additionalProperties": False,
        }
    )

    def __call__(self, args: dict, env=None) -> dict:
        patch_content = args.get("patch_content", "").strip()
        directory = args.get("directory", ".").strip()

        if not patch_content:
            return {"output": "Missing 'patch_content'", "returncode": 2}

        # Environment is required for applying patches in Docker
        if env is None:
            return {
                "output": "Error: apply_patch requires Docker environment for SWE-bench tasks",
                "returncode": 1,
            }

        # Write patch to a temporary file and apply it
        patch_quoted = shlex.quote(patch_content)
        dir_quoted = shlex.quote(directory)
        
        # Use patch command with -p1 (strip first path component, common for git diffs)
        cmd = f"cd {dir_quoted} && echo {patch_quoted} | patch -p1 --forward --reject-file=- 2>&1"
        
        result = env.execute(cmd)
        
        output = result.get("output", "")
        returncode = result.get("returncode", 0)
        
        if returncode == 0:
            return {
                "output": f"✓ Patch applied successfully\n{output}",
                "returncode": 0,
            }
        else:
            return {
                "output": f"✗ Patch failed to apply:\n{output}",
                "returncode": 1,
            }


register(ApplyPatch())

