"""
JARVIS — Web Search Tool.

Uses DuckDuckGo or a similar open search API to search the web.
"""

from __future__ import annotations

import asyncio

import structlog

from jarvis.tools.registry import register_tool

logger = structlog.get_logger(__name__)

_LAST_SEARCH_RESULTS = ""
_SEARCH_TIMEOUT_SECONDS = 15.0
_MAX_SEARCH_RESULTS = 10

def get_last_search_results() -> str:
    """Get the formatted results of the last web search."""
    return _LAST_SEARCH_RESULTS


def inject_search_results_if_placeholder(text: str) -> str:
    """Check if the text is a placeholder and inject the last search results.
    
    Local LLMs frequently substitute actual search result content with short
    placeholder strings to keep their JSON output small. This function
    detects those placeholders and swaps in the real results.
    """
    search_results = get_last_search_results()
    if not search_results:
        return text  # Nothing to inject
    
    lower_text = text.lower().strip()
    
    # Strip surrounding brackets/braces that LLMs love to wrap placeholders in
    stripped = lower_text
    if (stripped.startswith("{") and stripped.endswith("}")) or \
       (stripped.startswith("[") and stripped.endswith("]")):
        stripped = stripped[1:-1].strip()
    
    logger.debug("placeholder_check", raw_text=text[:120], stripped=stripped[:120], text_len=len(text))
    
    # Exact matches for known placeholder strings (check both raw and stripped)
    exact_placeholders = {
        "details copied from web search",
        "text copied from web search",
        "insert text here",
        "search results",
        "search_results",
        "details",
        "placeholder",
        "the search results go here",
        "insert search results here",
        "details copied from web search.",
        "the text to be typed should go here. please wait for the web search results...",
        "search results from web search",
        "web search results",
        "results from web search",
        "forza horizon 5 details",
        "search result text from web_search",
    }
    
    if lower_text in exact_placeholders or stripped in exact_placeholders:
        logger.info("placeholder_detected_exact", matched=lower_text[:80])
        return search_results
    
    # Pattern-based detection for common LLM placeholder habits
    is_placeholder = (
        "copied from web search" in lower_text
        or ("search result" in lower_text and len(text) < 200)
        or ("from web search" in lower_text and len(text) < 200)
        or (lower_text.startswith("[") and lower_text.endswith("]") and len(text) < 200)
        or (lower_text.startswith("{") and lower_text.endswith("}") and len(text) < 200)
        or ("insert" in lower_text and "here" in lower_text and len(text) < 200)
        or ("paste" in lower_text and "here" in lower_text and len(text) < 200)
        or ("please wait" in lower_text and len(text) < 200)
        or ("web_search" in lower_text and len(text) < 200)
        or (lower_text.startswith("details") and len(text) < 80)
    )
    
    if is_placeholder:
        logger.info("placeholder_detected_pattern", matched=lower_text[:80])
        return search_results
    
    # Heuristic: if the text is suspiciously short (under 100 chars) and doesn't look
    # like real content (no newlines, no URLs), it's probably a placeholder
    if len(text) < 100 and "\n" not in text and "http" not in text and "www" not in text:
        # Check if it sounds like a summary rather than actual content
        placeholder_keywords = ["detail", "info", "result", "content", "text", "data", "output", "search"]
        if any(kw in lower_text for kw in placeholder_keywords):
            logger.info("placeholder_detected_heuristic", matched=lower_text[:80])
            return search_results
    
    return text


@register_tool(
    name="web_search",
    description="Search the web for information.",
    parameters={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The search query."
            },
            "max_results": {
                "type": "integer",
                "description": "Maximum number of results to return (default 5)."
            }
        },
        "required": ["query"]
    }
)
async def web_search(query: str, max_results: int = 5) -> str:
    """Perform a web search using DuckDuckGo."""
    logger.info("web_search", query=query)

    if not query or not query.strip():
        return "Error: a non-empty search query is required."

    # Avoid an accidental or model-generated huge request and cap the amount
    # of search text fed back into the next LLM turn.
    max_results = max(1, min(int(max_results), _MAX_SEARCH_RESULTS))

    try:
        from ddgs import DDGS

        def _search():
            with DDGS() as ddgs:
                return list(ddgs.text(query, max_results=max_results))

        results = await asyncio.wait_for(
            asyncio.to_thread(_search),
            timeout=_SEARCH_TIMEOUT_SECONDS,
        )
        
        global _LAST_SEARCH_RESULTS
        if not results:
            _LAST_SEARCH_RESULTS = f"No results found for '{query}'."
            return _LAST_SEARCH_RESULTS
            
        formatted = []
        for i, res in enumerate(results):
            formatted.append(f"Result {i+1}:\nTitle: {res.get('title')}\nURL: {res.get('href')}\nSnippet: {res.get('body')}\n")
            
        formatted_str = "\n".join(formatted)
        _LAST_SEARCH_RESULTS = formatted_str
        return formatted_str
    except asyncio.TimeoutError:
        logger.warning("web_search_timeout", query=query, timeout_seconds=_SEARCH_TIMEOUT_SECONDS)
        return "Web search timed out. Please try again."
    except ImportError:
        return "Error: duckduckgo-search package not installed."
    except Exception as e:
        return f"Error performing web search: {str(e)}"
