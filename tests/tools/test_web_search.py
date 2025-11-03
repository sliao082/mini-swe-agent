import os
from unittest.mock import patch, MagicMock


def test_web_search_registration():
    """Test that web_search tool is registered."""
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.web_search

    assert "web_search" in REGISTRY
    web_search = REGISTRY["web_search"]
    assert web_search.name == "web_search"


def test_web_search_missing_query():
    """Test web_search with missing query."""
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.web_search

    web_search = REGISTRY["web_search"]
    res = web_search({})
    assert res["returncode"] == 2
    assert "Missing 'query'" in res["output"]


def test_web_search_missing_api_key():
    """Test web_search when API key is not set."""
    from minisweagent.tools import REGISTRY
    import minisweagent.tools.web_search

    web_search = REGISTRY["web_search"]
    with patch.dict(os.environ, {}, clear=True):
        res = web_search({"query": "test"})
        assert res["returncode"] == 2
        assert "GEMINI_API_KEY" in res["output"]


def test_web_search_success():
    """Test successful web search (mocked)."""
    from minisweagent.tools.web_search import WebSearch
    import sys

    tool = WebSearch()
    mock_genai = MagicMock()
    mock_model = MagicMock()
    mock_response = MagicMock()
    mock_response.text = "Search results about Python"
    mock_model.generate_content.return_value = mock_response
    mock_genai.GenerativeModel.return_value = mock_model

    original_google_genai = sys.modules.pop("google.generativeai", None)
    original_google = sys.modules.pop("google", None)

    try:
        mock_google = MagicMock()
        mock_google.generativeai = mock_genai
        sys.modules["google"] = mock_google
        sys.modules["google.generativeai"] = mock_genai

        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}):
            res = tool({"query": "Python"})
            assert res["returncode"] == 0
            assert "Python" in res["output"]
    finally:
        if original_google_genai:
            sys.modules["google.generativeai"] = original_google_genai
        if original_google:
            sys.modules["google"] = original_google

