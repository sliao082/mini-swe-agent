"""Run test tool for executing tests to verify fixes.

This tool allows the agent to run specific tests to verify that changes work correctly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import shlex
import re

from . import register


@dataclass
class RunTest:
    name: str = "run_test"
    description: str = (
        "Run specific tests to verify changes work correctly. "
        "Can run individual test files, test classes, or test methods. "
        "Returns test output including pass/fail status."
    )
    parameters: dict = field(
        default_factory=lambda: {
            "type": "object",
            "properties": {
                "test_path": {
                    "type": "string",
                    "description": "Path to test file or test identifier (e.g., 'tests/test_file.py' or 'tests.test_file.TestClass.test_method')",
                },
                "extra_args": {
                    "type": "string",
                    "description": "Additional test runner arguments (e.g., '-v' for verbose, '-k pattern' for pattern matching)",
                },
            },
            "required": ["test_path"],
            "additionalProperties": False,
        }
    )

    def __call__(self, args: dict, env=None) -> dict:
        test_path = args.get("test_path", "").strip()
        extra_args = args.get("extra_args", "").strip()

        if not test_path:
            return {"output": "Missing 'test_path'", "returncode": 2}

        # Environment is required for running tests in Docker
        if env is None:
            return {
                "output": "Error: run_test requires Docker environment for SWE-bench tasks",
                "returncode": 1,
            }

        # Detect test framework and build appropriate command
        test_cmd = self._build_test_command(test_path, extra_args)
        
        # Add timeout to prevent hanging tests
        cmd = f"timeout 60 {test_cmd} 2>&1 || true"
        
        result = env.execute(cmd)
        
        # Parse and format the output
        output = result.get("output", "")
        returncode = result.get("returncode", 0)
        
        # Provide helpful summary
        summary = self._parse_test_results(output)
        if summary:
            output = f"{summary}\n\n{output}"
        
        return {"output": output, "returncode": returncode}

    def _build_test_command(self, test_path: str, extra_args: str) -> str:
        """Build the appropriate test command based on the project structure."""
        test_path_quoted = shlex.quote(test_path)
        
        # Check if this is a Django project by looking for manage.py
        check_django = "test -f manage.py && echo 'DJANGO'"
        
        # Django tests - use Django test runner (more reliable than pytest for Django)
        # Django test runner handles settings configuration automatically
        if test_path.endswith(".py"):
            # Test file path - convert to Django module notation
            # e.g., tests/filtered_relation/tests.py -> filtered_relation.tests
            test_module = test_path.replace("/", ".").replace(".py", "")
            if test_module.startswith("tests."):
                test_module = test_module[6:]  # Remove "tests." prefix
            
            # Try Django test runner if manage.py exists
            cmd = f"if [ -f manage.py ]; then python manage.py test {test_module} --verbosity=2"
        else:
            # Module path notation (e.g., filtered_relation.tests)
            cmd = f"if [ -f manage.py ]; then python manage.py test {test_path_quoted} --verbosity=2"
        
        if extra_args:
            cmd += f" {extra_args}"
        
        # Fallback to pytest if not Django or if Django test fails
        cmd += f"; else python -m pytest {test_path_quoted} -xvs"
        if extra_args:
            cmd += f" {extra_args}"
        cmd += "; fi"
        
        return cmd

    def _parse_test_results(self, output: str) -> str:
        """Parse test output and provide a summary."""
        lines = output.split("\n")
        
        # Look for pytest summary
        for line in lines:
            if "passed" in line.lower() or "failed" in line.lower():
                if re.search(r"\d+\s+(passed|failed|error)", line, re.IGNORECASE):
                    return f"TEST RESULT: {line.strip()}"
        
        # Look for Django test output
        if "FAILED" in output:
            return "TEST RESULT: Tests FAILED"
        elif "OK" in output and "test" in output.lower():
            return "TEST RESULT: Tests PASSED"
        
        # Check for errors
        if "Error" in output or "ERROR" in output:
            return "TEST RESULT: Tests encountered ERRORS"
        
        return ""


register(RunTest())

