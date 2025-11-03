import os
from pathlib import Path
from unittest.mock import patch, MagicMock


def test_grep_registration():
    """Test that grep tool is registered."""
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.grep

    assert "grep" in REGISTRY
    grep = REGISTRY["grep"]
    assert grep.name == "grep"
    assert "search" in grep.description.lower() or "pattern" in grep.description.lower()


def test_grep_missing_parameters():
    """Test grep with missing required parameters."""
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.grep

    grep = REGISTRY["grep"]

    res = grep({"path": "/some/path"})
    assert res["returncode"] == 2
    assert "Missing 'pattern'" in res["output"]

    res = grep({"pattern": "test"})
    assert res["returncode"] == 2
    assert "Missing 'path'" in res["output"]

    # Both missing
    res = grep({})
    assert res["returncode"] == 2


def test_grep_basic_search(tmp_path):
    """Test basic grep functionality."""
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.grep

    grep = REGISTRY["grep"]
    target = tmp_path / "test.txt"
    content = "line 1\nline 2 with pattern\nline 3\nline 4 with pattern again\nline 5"
    target.write_text(content, encoding="utf-8")


    res = grep({"pattern": "pattern", "path": str(target)})
    assert res["returncode"] == 0
    assert "pattern" in res["output"]
    assert "2:" in res["output"]
    assert "4:" in res["output"]
    assert "line 2 with pattern" in res["output"]
    assert "line 4 with pattern again" in res["output"]


def test_grep_case_sensitive(tmp_path):
    """Test case-sensitive search."""
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.grep

    grep = REGISTRY["grep"]
    target = tmp_path / "test.txt"
    content = "Line 1\nline 2\nLINE 3\nline 4"
    target.write_text(content, encoding="utf-8")


    res = grep({"pattern": "line", "path": str(target), "case_sensitive": True})
    assert res["returncode"] == 0
    assert "2:" in res["output"]
    assert "4:" in res["output"]
    assert "Line 1" not in res["output"]
    assert "LINE 3" not in res["output"]

    res = grep({"pattern": "line", "path": str(target), "case_sensitive": False})
    assert res["returncode"] == 0
    assert "1:" in res["output"]
    assert "2:" in res["output"]
    assert "3:" in res["output"]
    assert "4:" in res["output"]


def test_grep_case_sensitive_default(tmp_path):
    """Test that case_sensitive defaults to True."""
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.grep

    grep = REGISTRY["grep"]
    target = tmp_path / "test.txt"
    content = "Line 1\nline 2"
    target.write_text(content, encoding="utf-8")

    res = grep({"pattern": "line", "path": str(target)})
    assert res["returncode"] == 0
    assert "2:" in res["output"]
    assert "1:" not in res["output"]


def test_grep_regex_pattern(tmp_path):
    """Test grep with regex patterns."""
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.grep

    grep = REGISTRY["grep"]
    target = tmp_path / "test.txt"
    content = "abc123\nxyz456\ndef789\nabc999"
    target.write_text(content, encoding="utf-8")

    res = grep({"pattern": r"abc\d+", "path": str(target)})
    assert res["returncode"] == 0
    assert "1:" in res["output"]
    assert "4:" in res["output"]
    assert "abc123" in res["output"]
    assert "abc999" in res["output"]
    assert "xyz456" not in res["output"]

    res = grep({"pattern": r"[xyz]\d+", "path": str(target)})
    assert res["returncode"] == 0
    assert "2:" in res["output"]
    assert "xyz456" in res["output"]


def test_grep_invalid_regex(tmp_path):
    """Test grep with invalid regex pattern."""
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.grep

    grep = REGISTRY["grep"]
    target = tmp_path / "test.txt"
    target.write_text("test content", encoding="utf-8")


    res = grep({"pattern": "[unclosed", "path": str(target)})
    assert res["returncode"] == 2
    assert "Error" in res["output"]
    assert "regex" in res["output"].lower() or "pattern" in res["output"].lower()


def test_grep_no_matches(tmp_path):
    """Test grep when no matches are found."""
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.grep

    grep = REGISTRY["grep"]
    target = tmp_path / "test.txt"
    content = "line 1\nline 2\nline 3"
    target.write_text(content, encoding="utf-8")

    res = grep({"pattern": "nonexistent", "path": str(target)})
    assert res["returncode"] == 1
    assert res["output"] == ""


def test_grep_nonexistent_file():
    """Test grep with nonexistent file."""
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.grep

    grep = REGISTRY["grep"]
    res = grep({"pattern": "test", "path": "/nonexistent/file.txt"})
    assert res["returncode"] == 2
    assert "not found" in res["output"].lower()


def test_grep_directory_error(tmp_path):
    """Test grep when path is a directory."""
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.grep

    grep = REGISTRY["grep"]
    res = grep({"pattern": "test", "path": str(tmp_path)})
    assert res["returncode"] == 21
    assert "directory" in res["output"].lower()


def test_grep_with_env(tmp_path):
    """Test grep with environment execution."""
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.grep

    grep = REGISTRY["grep"]
    target = tmp_path / "test.txt"
    target.write_text("line 1\npattern here\nline 3", encoding="utf-8")

    # Mock environment
    mock_env = MagicMock()
    mock_env.execute.return_value = {"output": "2:pattern here\n", "returncode": 0}

    res = grep({"pattern": "pattern", "path": str(target)}, env=mock_env)
    assert res["returncode"] == 0
    assert "pattern" in res["output"]
    mock_env.execute.assert_called_once()
    cmd = mock_env.execute.call_args[0][0]
    assert "grep" in cmd
    assert "-n" in cmd


def test_grep_with_env_case_insensitive(tmp_path):
    """Test grep with environment execution and case-insensitive search."""
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.grep

    grep = REGISTRY["grep"]
    target = tmp_path / "test.txt"
    target.write_text("test", encoding="utf-8")

    mock_env = MagicMock()
    mock_env.execute.return_value = {"output": "1:test\n", "returncode": 0}

    res = grep({"pattern": "TEST", "path": str(target), "case_sensitive": False}, env=mock_env)
    assert res["returncode"] == 0
    mock_env.execute.assert_called_once()
    cmd = mock_env.execute.call_args[0][0]
    assert "grep" in cmd
    assert "-i" in cmd
    assert "-n" in cmd


def test_grep_multiple_matches(tmp_path):
    """Test grep with multiple matches on same line."""
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.grep

    grep = REGISTRY["grep"]
    target = tmp_path / "test.txt"
    content = "pattern and pattern again\nno match\npattern"
    target.write_text(content, encoding="utf-8")

    res = grep({"pattern": "pattern", "path": str(target)})
    assert res["returncode"] == 0
    assert "1:" in res["output"]
    assert "3:" in res["output"]
    assert "pattern and pattern again" in res["output"]


def test_grep_empty_file(tmp_path):
    """Test grep with empty file."""
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.grep

    grep = REGISTRY["grep"]
    target = tmp_path / "empty.txt"
    target.write_text("", encoding="utf-8")

    res = grep({"pattern": "anything", "path": str(target)})
    assert res["returncode"] == 1
    assert res["output"] == ""


def test_grep_special_characters(tmp_path):
    """Test grep with special characters in pattern."""
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.grep

    grep = REGISTRY["grep"]
    target = tmp_path / "test.txt"
    content = "line with $special\nline with .dot\nline with *star"
    target.write_text(content, encoding="utf-8")


    res = grep({"pattern": r"\$special", "path": str(target)})
    assert res["returncode"] == 0
    assert "$special" in res["output"]


    res = grep({"pattern": r"\.dot", "path": str(target)})
    assert res["returncode"] == 0
    assert ".dot" in res["output"]

