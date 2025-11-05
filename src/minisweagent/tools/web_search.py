"""Web search tool using Google Search via the Gemini API.

This tool performs web searches and returns summaries with citations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import os

from . import register


@dataclass
class WebSearch:
    name: str = "web_search"
    description: str = (
        "Perform a web search using Google Search via the Gemini API. "
        "Returns a summary of web results with sources and citations."
    )
    parameters: dict = field(
        default_factory=lambda: {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query to perform",
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        }
    )

    def __call__(self, args: dict, env=None) -> dict:
        query = args.get("query", "")
        if not query:
            return {"output": "Missing 'query'", "returncode": 2}


        try:
            import google.generativeai as genai

            api_key = os.getenv("GEMINI_API_KEY")
            if not api_key:
                return {
                    "output": "GEMINI_API_KEY environment variable not set",
                    "returncode": 2,
                }


            genai.configure(api_key=api_key)
            # Use a model that supports Google Search, throw off any model that doesn't
            model = genai.GenerativeModel(
                model_name="gemini-1.5-pro",
                tools=[{"google_search": {}}],
            )


            response = model.generate_content(
                f"Search the web for: {query}",
                tools=[{"google_search": {}}],
            )


            if response.text:
                return {"output": response.text, "returncode": 0}
            return {
                "output": "No response from web search",
                "returncode": 1,
            }

        except ImportError:
            return {
                "output": "google-generativeai library not installed. Install with: pip install google-generativeai",
                "returncode": 2,
            }
        except Exception as e:
            return {
                "output": f"Error performing web search: {e}",
                "returncode": 1,
            }



register(WebSearch())

