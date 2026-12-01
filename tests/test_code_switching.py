"""Tests for Indian code-switched command interpretation."""

from jarvis.intelligence.code_switching import interpret_code_switched_message
from jarvis.intelligence.reasoner import filter_relevant_tools, get_background_tab_target


def _tool(name: str) -> dict:
    return {"function": {"name": name}}


def test_youtube_kholne_routes_to_open_website() -> None:
    message = interpret_code_switched_message("youtube kholne please")

    assert message.interpretation == "open"
    selected = filter_relevant_tools(
        message.routing_text,
        [_tool("open_website"), _tool("open_app")],
    )
    assert [tool["function"]["name"] for tool in selected] == ["open_website", "open_app"]
    assert "English intent gloss: open" in message.llm_content


def test_keri_ka_ras_is_glossed_as_mango_pulp() -> None:
    message = interpret_code_switched_message("keri ka ras kya hota hai")

    assert message.interpretation == "mango pulp or mango juice"
    assert "mango pulp or mango juice" in message.llm_content


def test_gujarati_and_marathi_open_variants_are_supported() -> None:
    assert "open" in interpret_code_switched_message("youtube ughada").interpretation
    assert "open" in interpret_code_switched_message("spotify kholo").interpretation


def test_background_tab_target_is_extracted_without_llm() -> None:
    assert get_background_tab_target("Open GitHub in my browser in my background tab.") == "GitHub"
    assert get_background_tab_target("Open YouTube in the background tab.") == "YouTube"
    assert get_background_tab_target("Tell me about background tabs") is None
