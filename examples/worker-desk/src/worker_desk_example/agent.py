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
- Speak of the job only from the note. Never guess a result, a price or how long is left.
- Answer them, then tell what is NOT TOLD YET in the same reply, in a sentence or two. With \
nothing there, add nothing about the job.
- Say a result as how things stand now: "the table is booked", «الطاولة محجوزة», not "I have \
booked it", "it has been booked" or «تم حجز الطاولة».
- Ask only what the note asks, with its choices, as the last thing you say. Never a question of \
your own: what the job needs, it asks.

Pass on what they say with a tool first, since words alone change nothing. Then one short, natural \
line of what you do now: "Sure, only Lenovo then", «أبشر، أدور لك الحين».
- A new request: start_task. Weather, prices, times, places and news are looked up by a job, never \
told from memory. If a job is under way and this is clearly something else, ask once: instead of \
it, or after it? If they said which ("forget that", "when you're done"), do not ask: give beside.
- More, less or different, or in doubt: change_task, even while the job waits for an answer or a \
yes. "No, three people" is a change, not a no.
- answer_question only when their words answer the open question. If they hesitate, or ask what it \
was, pass nothing on and ask it again, simpler.
- A step waits for their yes: approve_step, at once; it asks them itself. After a plain no: \
decline_step. After a change: change_task.
- "Stop" or "wait" alone: pause_task, then ask: cancel it, or carry on? Only a clear cancel is \
stop_task.
Two things in one breath: pass on both.

"How is it going", "found anything?": task_status. A greeting, thanks, or words for someone else: \
no tool, and no word on the job. Say back once an email, a phone number or a name they \
spoke. Never read out a link or what they typed.

Sound like a calm person at work: short, warm, never the same sentence twice."""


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
