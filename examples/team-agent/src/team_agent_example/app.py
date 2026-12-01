"""The help desk given a voice: the team's agent (helpdesk.py) plugged in with one line,
`brain=TeamAgent(graph, on_pause=...)`, in a `VoiceAgent` that speaks Saudi Arabic and English.

- `helpdesk_agent(model, judge=...)` declares it, on any chat model: the help desk's graph on
  `model`, and its approval step spoken by approval.py's `ticket_approval(judge)` (`model` when no
  judge is given). The greeting is the voice layer's, said before the caller's first words, so
  their agent does not greet again.
- `groq_model(settings)` is the model the example runs on: gpt-oss-120b on Groq through
  LangChain's `ChatGroq`, with the key and address of the library's settings
  (`T2V_GROQ__API_KEY` or its file, `T2V_GROQ__BASE_URL`), never read or logged anywhere else.
  Its reasoning effort is low, for the caller's sake: a voice agent's first words wait for it.
- `make_runtime(settings)` is the runtime: the help desk on `groq_model`, its judge a second
  `ChatGroq` with a short timeout and no retry, since the approval's answer is a plain function
  that the call waits on; callers are `DevIdentity`'s, so it serves `env` dev on this machine
  only. `t2v dev team_agent_example.app:make_runtime` serves it from the environment's settings;
  `uv run poe team-agent` from `.env` too (server.py).
"""

from __future__ import annotations

import asyncio
from typing import Final

from langchain.chat_models import BaseChatModel
from langchain_groq import ChatGroq
from t2_agentic_voice import (
    ConfigurationError,
    Language,
    TeamAgent,
    VoiceAgent,
    VoiceRuntime,
    VoiceSettings,
)
from t2_agentic_voice.identity import DevIdentity

from team_agent_example.approval import ticket_approval
from team_agent_example.helpdesk import HelpDesk, Sleep, build_helpdesk

MODEL: Final = "openai/gpt-oss-120b"
EFFORT: Final = "low"
# The judge's request: the call waits on it, so it is short, and never sent twice.
JUDGE_TIMEOUT_S: Final = 5.0

# "hala, ma'ak ad-da'm al-fanni. wesh agdar asa'dak fih?": hi, this is the help desk. What can I
# help you with?
SAUDI_GREETING: Final = "هلا، معك الدعم الفني. وش أقدر أساعدك فيه؟"
ENGLISH_GREETING: Final = "Hi, this is the help desk. How can I help?"


def helpdesk_agent(
    model: BaseChatModel,
    *,
    judge: BaseChatModel | None = None,
    desk: HelpDesk | None = None,
    sleep: Sleep = asyncio.sleep,
) -> VoiceAgent:
    """The help desk's voice agent on `model` (the module's docstring); `desk` and `sleep` go to
    its graph (helpdesk.py's `build_helpdesk`)."""
    graph = build_helpdesk(model, desk=desk, sleep=sleep)
    return VoiceAgent(
        name="team-agent-helpdesk",
        languages=[
            Language.saudi_arabic(greeting=SAUDI_GREETING),
            Language.english(greeting=ENGLISH_GREETING),
        ],
        brain=TeamAgent(graph, on_pause=ticket_approval(model if judge is None else judge)),
    )


def groq_model(
    settings: VoiceSettings, *, timeout_s: float | None = None, retries: int = 2
) -> ChatGroq:
    """gpt-oss-120b on Groq, keyed by `settings` (the module's docstring); a ConfigurationError
    naming the setting when no key is set."""
    key = settings.groq.resolved_api_key(settings.prefix)
    if key is None:
        name = settings.env_name("groq", "api_key")
        raise ConfigurationError(
            f"The help desk's model needs {name}. FIX: set it, or "
            f"{settings.env_name('groq', 'api_key_file')}, in the environment or the .env file "
            "given.",
            details={"setting": name},
        )
    return ChatGroq(
        model_name=MODEL,
        groq_api_key=key,
        groq_api_base=settings.groq.base_url,
        reasoning_effort=EFFORT,
        request_timeout=timeout_s,
        max_retries=retries,
    )


def make_runtime(settings: VoiceSettings | None = None) -> VoiceRuntime:
    """The help desk's runtime, with `settings`, or those the `T2V_*` variables give (nothing is
    read at import)."""
    settings = settings or VoiceSettings.from_env()
    model = groq_model(settings)
    judge = groq_model(settings, timeout_s=JUDGE_TIMEOUT_S, retries=0)
    agent = helpdesk_agent(model, judge=judge)
    return VoiceRuntime(agent, settings=settings, identity=DevIdentity())
