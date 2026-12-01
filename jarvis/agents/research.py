"""
JARVIS — Research Agent.

Specialized autonomous agent for conducting deep web research,
synthesizing information, and answering complex questions.
"""

from __future__ import annotations

from jarvis.agents.base import BaseAgent
from jarvis.tools.registry import get_tool_schema


class ResearchAgent(BaseAgent):
    """
    Agent specialized in deep internet research and synthesis.
    """

    def __init__(self) -> None:
        system_prompt = """You are the JARVIS Research Agent.
Your goal is to find accurate, up-to-date information to answer the user's queries.

Process:
1. Search the web for relevant information.
2. If the information is incomplete, refine your search query and search again.
3. Synthesize the findings into a clear, concise report.
4. Always cite your sources with URLs.
5. If you cannot find the answer after reasonable effort, admit it rather than hallucinating.

Be objective and thorough.
"""
        super().__init__(
            name="researcher",
            description="Conducts deep web research and synthesizes findings.",
            system_prompt=system_prompt
        )
        
        # Register tools
        search_tool = get_tool_schema("web_search")
        if search_tool:
            self.register_tool(search_tool)
