"""Interpret common Roman-script Hindi, Gujarati, and Marathi phrases."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class CodeSwitchedMessage:
    """Original text plus a concise English interpretation when available."""

    original: str
    interpretation: str

    @property
    def routing_text(self) -> str:
        """Text used for keyword-based tool selection."""
        return f"{self.original} {self.interpretation}".strip()

    @property
    def llm_content(self) -> str:
        """Preserve the request while providing a reliable English gloss."""
        if not self.interpretation:
            return self.original
        return (
            f"{self.original}\n\n"
            f"[English intent gloss: {self.interpretation}. "
            "Use the original wording as the user's request.]"
        )


_PHRASE_GLOSSES: tuple[tuple[str, str], ...] = (
    (r"\bkeri\s+(?:ka|ki|no)\s+ras\b", "mango pulp or mango juice"),
    (r"\baam\s+ka\s+ras\b", "mango pulp or mango juice"),
    (r"\baamras\b", "mango pulp or mango juice"),
    (r"\b(?:band|bandh)\s+(?:karo|kar|karna|karne|karo na)\b", "close or turn off"),
    (r"\b(?:youtube|spotify|gmail|google|chrome)\s+"
     r"(?:kholo|khol|kholna|kholne|kholiye|ughad|ughada)\b", "open"),
    (r"\b(?:kholo|khol|kholna|kholne|kholiye|ughad|ughada)\b", "open"),
    (r"\b(?:dhundo|dhoondo|shodh|shodha|shodho)\b", "search"),
    (r"\b(?:batao|bata|sanga|sang|kaho)\b", "tell me"),
    (r"\b(?:dikhao|dikha|dakhva|dakhwa)\b", "show me"),
    (r"\b(?:bhejo|moklo|pathva)\b", "send"),
    (r"\b(?:badhao|vadha|vadhva)\b", "increase"),
    (r"\b(?:kam karo|ochhu karo|kami kara)\b", "decrease"),
)


def interpret_code_switched_message(content: str) -> CodeSwitchedMessage:
    """Add an English gloss without modifying the user's original request."""
    normalized = re.sub(r"\s+", " ", content.casefold()).strip()
    glosses: list[str] = []
    for pattern, gloss in _PHRASE_GLOSSES:
        if re.search(pattern, normalized) and gloss not in glosses:
            glosses.append(gloss)

    if re.search(r"\bkeri\b", normalized) and "mango" not in " ".join(glosses):
        glosses.append("keri means mango")
    has_juice_gloss = any("juice" in item for item in glosses)
    if re.search(r"\b(?:ras|aamras)\b", normalized) and not has_juice_gloss:
        glosses.append("ras means juice or pulp")

    return CodeSwitchedMessage(original=content, interpretation="; ".join(glosses))
