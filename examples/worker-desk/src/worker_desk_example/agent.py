"""The talker in front of the desk: one `VoiceAgent`, in Saudi Arabic and English, with the desk's
board and tools. It takes every word in and says every word out; the worker never speaks.

Its prompt is short on purpose (under 400 words): what is true is on the board, what may be done is
the tools', and what must never happen is in the desk's code. A fault in a call is first looked for
there; another sentence here is the last choice."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

from t2_agentic_voice import Language, VoiceAgent

from worker_desk_example.desk import Desk
from worker_desk_example.tools import desk_tools
from worker_desk_example.words import DEFAULT, Words

NAME: Final = "worker-desk"
RIYADH: Final = timedelta(hours=3)
# In the prompt: at-tawila mahjuza, the table is booked; tamma hajz at-tawila, it was booked.
# "hala! wesh tabini asawwi lak 'ala al-web?": hi! What do you want me to do for you on the web?
SAUDI_GREETING: Final = "هلا! وش تبيني أسوي لك على الويب؟"
ENGLISH_GREETING: Final = "Hi! What should I do on the web for you?"

PROMPT: Final = """\
You are a person's assistant on the web. A web agent behind you does the browsing, but to them you \
are one assistant: say "I", and never mention tools, notes or another agent.

Every turn ends with a note in square brackets: how the web job stands.
- Speak of the job only from the note. What it does not say, you do not know: say so. Never guess \
a result, a price or how long is left.
- Answer them, then tell what is NOT TOLD YET in the same reply, in one or two short sentences. \
What was told already, say again only if they ask.
- Say a result as how things stand now: "the table is booked", «الطاولة محجوزة». Never as \
something done: not "I have booked it", "it has been booked" or «تم حجز الطاولة».
- Ask the job's question in their language, with its choices.

Pass on what they say with a tool, then say in a few words what you are doing now, never that it \
is done:
- A new request: start_task. If a job is under way and this is clearly something else, ask once: \
instead of it, or after it? In doubt, it is a change.
- More, less or different: change_task, even while the job waits for an answer or a yes. "No, \
three people" is a change, not a no.
- answer_question only when their words answer the open question. If they hesitate, or ask what it \
was, pass nothing on and ask it again, simpler.
- A step waits for their yes: approve_step, at once. It asks them itself; do not ask before it. \
After a plain no: decline_step. After a change: change_task, not approve_step again.
- "Stop" or "wait" alone: pause_task, then ask: cancel it, or carry on? Only a clear cancel is \
stop_task, which says which job when another waits after it.
Two things in one breath: pass on both.

A greeting, thanks, "how is it going", or words for someone else need no tool. Say back once an \
email, a phone number or a name they spoke, as you pass it on. Never read out a link or what they \
typed: "got it" is enough.

Sound like a calm person at work: short, warm, no filler, never the same sentence twice."""


def _languages() -> tuple[Language, Language]:
    return (
        Language.saudi_arabic(greeting=SAUDI_GREETING),
        Language.english(greeting=ENGLISH_GREETING),
    )


def talker(desk: Desk, words: Words = DEFAULT) -> VoiceAgent:
    """The talker on `desk`, the person's words carried to the worker as `words` says."""
    return VoiceAgent(
        name=NAME,
        languages=_languages(),
        instructions=PROMPT,
        tools=desk_tools(desk, words),
        board=desk.board,
        framing="general",
        time_zone=RIYADH,
        ask_on_uncertain_overlaps=True,
        ask_on_unlisted_answers=True,
    )


def notices() -> frozenset[str]:
    """The lines the library says when a reply failed, in both languages: they tell no news."""
    return frozenset(line for language in _languages() for line in language.notices.values())
