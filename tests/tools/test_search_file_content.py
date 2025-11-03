import os
import stat

def test_search_file_content(tmp_path):
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.search_file_content  # noqa: F401

    assert "search_file_content" in REGISTRY
    search = REGISTRY["search_file_content"]

    target = tmp_path / "test.txt"
    content = """line 1: hello guys
line 2: blabla
line 3: hello again
line 4: booobobobobo
line 5: hello world
line 6: end"""
    target.write_text(content)

    res = search({"path": str(target), "pattern": "hello"})
    assert res["returncode"] == 0
    assert "hello" in res["output"]
    assert "-->" in res["output"]

    res = search({"path": str(target), "pattern": r"line \d+:"})
    assert res["returncode"] == 0
    assert "line 1:" in res["output"]

    res = search({"path": str(target), "pattern": "hello", "context_lines": 1})
    assert res["returncode"] == 0
    assert "hello" in res["output"]

    res = search({"path": str(target), "pattern": "xyzabc123"})
    assert res["returncode"] == 0
    assert "No matches found" in res["output"]

    res = search({"path": str(tmp_path / "nonexistent.txt"), "pattern": "hello"})
    assert res["returncode"] == 2
    assert "not found" in res["output"].lower()


def test_search_file_content_missing_args(tmp_path):
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.search_file_content  # noqa: F401

    search = REGISTRY["search_file_content"]

    res = search({"pattern": "hello"})
    assert res["returncode"] == 2
    assert "Missing" in res["output"]

    res = search({"path": str(tmp_path / "test.txt")})
    assert res["returncode"] == 2
    assert "Missing" in res["output"]


def test_invalid_regex_falls_back_to_literal(tmp_path):
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.search_file_content  # noqa: F401

    search = REGISTRY["search_file_content"]

    target = tmp_path / "lit.txt"
    target.write_text("weird [a thing\nok\n")

    res = search({"path": str(target), "pattern": "[a"})
    assert res["returncode"] == 0
    assert "[a" in res["output"]


def test_directory_path_returns_21(tmp_path):
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.search_file_content  # noqa: F401

    search = REGISTRY["search_file_content"]

    res = search({"path": str(tmp_path), "pattern": "anything"})
    assert res["returncode"] == 21
    assert "directory" in res["output"].lower()


def test_env_grep_normalization_no_matches(tmp_path):
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.search_file_content  # noqa: F401

    search = REGISTRY["search_file_content"]

    target = tmp_path / "t.txt"
    target.write_text("hello\n")

    class FakeEnv:
        def __init__(self, output, returncode):
            self.output = output
            self.returncode = returncode

        def execute(self, cmd):
            return {"output": self.output, "returncode": self.returncode}

    env = FakeEnv(output="", returncode=1)
    res = search({"path": str(target), "pattern": "hello"}, env=env)
    assert res["returncode"] == 0
    assert "No matches found" in res["output"]
