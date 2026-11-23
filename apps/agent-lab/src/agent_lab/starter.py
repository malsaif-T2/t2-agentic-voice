"""The runtime's own agent (`STARTER`, D-142): the agent a call talks to when it chose none, which
Agent Lab's page never sends. A short general agent with no tools, in all three of the library's
languages, so a join keeps the language the caller picked and every saved agent's languages are
among its own (D-141: an agent is put only in languages the runtime's own agent speaks). It
greets with, and answers every turn with, the line that no agent was chosen for this call and to
start the call again (`NOT_CHOSEN`, the owner's "Use the drafts" of 2026-11-23).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

from t2_agentic_voice import Language, VoiceAgent

from agent_lab.definition import Tag

__all__ = ["NOT_CHOSEN", "STARTER", "STARTER_INSTRUCTIONS", "STARTER_NAME"]

STARTER_NAME: Final = "agent-lab"
# ma ikhtart wakeel lahal-mukalama. ikhtar wakeel wibda al-mukalama min jdeed; lam yukhtar
# wakeelun lihadhihi al-mukalama. ikhtar wakeelan wabda' al-mukalama min jadeed.
NOT_CHOSEN: Final[Mapping[Tag, str]] = {
    "ar-SA": "ما اخترت وكيل لهالمكالمة. اختر وكيل وابدأ المكالمة من جديد.",
    "ar": "لم يُختر وكيل لهذه المكالمة. اختر وكيلًا وابدأ المكالمة من جديد.",
    "en": "No agent was chosen for this call. Pick an agent and start the call again.",
}
STARTER_INSTRUCTIONS: Final = (
    "No agent was chosen for this call. Whatever the caller says, tell them in one short "
    "sentence, in their language, that no agent was chosen for this call and that they can pick "
    "an agent and start the call again."
)
STARTER: Final = VoiceAgent(
    name=STARTER_NAME,
    languages=[
        Language.saudi_arabic(greeting=NOT_CHOSEN["ar-SA"]),
        Language.arabic(greeting=NOT_CHOSEN["ar"]),
        Language.english(greeting=NOT_CHOSEN["en"]),
    ],
    instructions=STARTER_INSTRUCTIONS,
    framing="general",
)
