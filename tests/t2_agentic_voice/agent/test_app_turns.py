"""A turn the app started, as the talker answers it (plan 020; `TalkerTurn.app`, agent/turn.py): no
one spoke, so its message says that, then the note; it offers the actions, which ask the caller,
and the tools that say they only read, and refuses any other the model calls; nothing to tell is
silence, `ReplyDone` alone; a failure of the model is still one; and it is in the language the
call is held in, or the caller's last plain one."""

from __future__ import annotations

import pytest
from t2_agentic_voice.actions.knowledge import knowledge_tool
from t2_agentic_voice.actions.tools import Tool
from t2_agentic_voice.agent.context import NO_ONE_SPOKE
from t2_agentic_voice.agent.events import ClauseBlocked, ReadBackRequested, SpokenClause, ToolEnded
from t2_agentic_voice.agent.language import reply_language
from t2_agentic_voice.core.conversation import (
    Conversation,
    PastTurn,
    SaidClause,
    SaidReply,
    TalkerTurn,
)
from t2_agentic_voice.core.errors import ProviderError
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.testing.knowledge_fake import FakeKnowledgeBase

from tests.t2_agentic_voice.agent.action_talk_support import acting
from tests.t2_agentic_voice.agent.board_support import (
    ASKED,
    NEWS,
    asked_now,
    board_talker,
    spoken,
)
from tests.t2_agentic_voice.agent.chat_support import (
    FakeChat,
    Step,
    call,
    calls,
    kinds,
    reply,
    said,
)

NOTE = "The search is done. Not told yet: one flight for 3150 riyals."
NOTED = NEWS.model_copy(update={"note": f"[{NOTE}]"})
TAGS: list[LanguageTag] = ["ar-SA", "ar", "en"]


def _board(_: object) -> str:
    return NOTE


def _tools(ran: list[str]) -> tuple[Tool, Tool]:
    async def job_status() -> str:
        ran.append("job_status")
        return "done"

    async def start_job(task: str) -> str:
        ran.append("start_job")
        return task

    return (
        Tool.from_function(job_status, description="The job's state.", read_only=True),
        Tool.from_function(start_job, description="Start a job.", on_interrupt="finish"),
    )


def test_the_talker_is_told_no_one_spoke_then_the_note_and_says_the_news() -> None:
    model = FakeChat(said("I found one. It costs 3150 riyals."))
    events = reply(board_talker(model, _board), NEWS)
    assert spoken(events) == ["I found one.", "It costs 3150 riyals."]
    assert asked_now(model.requests[0]) == f"{NO_ONE_SPOKE} [{NOTE}]"


def test_the_turns_after_it_hold_its_reply_and_none_of_its_message() -> None:
    model = FakeChat(said("Fine."))
    told = SaidClause(text="I found one.", fate="played", played_fraction=1.0)
    past = Conversation(
        turns=(PastTurn(turn_id=2, words="", fate="answered", reply_id=1),),
        replies=(SaidReply(reply_id=1, turn_id=2, clauses=(told,)),),
    )
    turn = TalkerTurn(turn_id=3, words="Book it.", language="en", conversation=past)
    reply(board_talker(model, _board), turn)
    assert [(m.role, m.content) for m in model.requests[0].messages[1:]] == [
        ("assistant", "I found one."),
        ("user", f"Book it. [{NOTE}]"),
    ]


def test_it_offers_only_the_tools_that_say_they_only_read() -> None:
    ran: list[str] = []
    search = knowledge_tool(FakeKnowledgeBase([]), description="Search the help.")
    model = FakeChat(calls(call("job_status")), said("It is done."), said("It is done."))
    chat = board_talker(model, _board, *_tools(ran), search)
    assert spoken(reply(chat, NEWS)) == ["It is done."] and ran == ["job_status"]
    reply(chat, ASKED)
    offered = [[tool.name for tool in request.tools] for request in model.requests]
    assert offered[0] == offered[1] == ["job_status", "search_knowledge"]
    assert offered[2] == ["job_status", "start_job", "search_knowledge"]  # the caller's own turn


def test_a_tool_that_may_write_is_never_run_though_the_model_calls_it() -> None:
    ran: list[str] = []
    model = FakeChat(calls(call("start_job", task="book it")), said("I found one."))
    events = reply(board_talker(model, _board, *_tools(ran)), NEWS)
    (ended,) = [event for event in events if isinstance(event, ToolEnded)]
    assert ran == [] and (ended.ok, ended.failure) == (False, "unasked")
    assert spoken(events) == ["I found one."]


def test_it_may_call_an_action_which_asks_the_caller_and_does_nothing_yet() -> None:
    model = FakeChat(calls(call("open_request", category="software", summary="No internet")))
    desk = acting(model)
    events = reply(desk.talker, NOTED)
    assert [tool.name for tool in model.requests[0].tools] == ["open_request"]
    assert [event for event in events if isinstance(event, ReadBackRequested)]
    assert not desk.backend.writes


@pytest.mark.parametrize("entry", [said(), said(" "), said("\n")], ids=["nothing", "space", "line"])
def test_nothing_written_is_silence_and_no_failure(entry: list[Step]) -> None:
    events = reply(board_talker(FakeChat(entry), _board), NEWS)
    assert kinds(events) == ["ModelRequested", "ModelReplied", "ReplyDone"]


@pytest.mark.parametrize("mark", ["...", "[nothing new]", "-"])
def test_a_mark_written_for_nothing_is_never_spoken(mark: str) -> None:
    events = reply(board_talker(FakeChat(said(mark), said(mark)), _board), NEWS)
    assert not [event for event in events if isinstance(event, SpokenClause)]
    assert kinds(events)[-1] == "ReplyDone"


def test_with_no_note_there_is_nothing_to_tell_and_no_request() -> None:
    model = FakeChat()
    assert kinds(reply(board_talker(model, lambda ctx: None), NEWS)) == ["ReplyDone"]
    assert model.requests == []


def test_a_failure_of_the_model_is_still_a_failure() -> None:
    failed = ProviderError("server_error", True)
    with pytest.raises(ProviderError):
        reply(board_talker(FakeChat([failed]), _board), NEWS)


def _after(words: str, **turn: object) -> TalkerTurn:
    past = Conversation(turns=(PastTurn(turn_id=1, words=words, fate="answered"),))
    values = {"turn_id": 2, "words": "", "app": True, "conversation": past, **turn}
    return TalkerTurn.model_validate(values)


@pytest.mark.parametrize(
    ("turn", "join", "tag"),
    [
        (TalkerTurn(turn_id=1, words="", app=True), "ar-SA", "ar-SA"),  # the greeting's
        (_after("Find me a flight to Riyadh"), "ar-SA", "en"),  # the caller's last plain one
        (_after("Find me a flight to Riyadh", language="ar"), "ar-SA", "ar-SA"),  # held there now
        (_after("كلمني بالانجليزي لو سمحت", language="en"), "ar-SA", "en"),  # the call moved
        (_after("ok"), "ar-SA", "ar-SA"),
    ],
)
def test_it_is_in_the_language_the_call_is_held_in_now(
    turn: TalkerTurn, join: LanguageTag, tag: LanguageTag
) -> None:
    assert reply_language(turn, call=join, spoken=TAGS) == tag


def test_a_note_is_no_record_of_an_action_so_it_backs_no_claim_that_one_was_done() -> None:
    """Rule A is as it was: for an agent that declares an action, a claim that a request was sent
    needs that action's record or a status tool's result, whatever the note says."""
    note = "[The form was sent. Not told yet.]"
    events = reply(
        acting(FakeChat(said("Your request has been sent."))).talker,
        NEWS.model_copy(update={"note": note}),
    )
    (blocked,) = [event for event in events if isinstance(event, ClauseBlocked)]
    assert blocked.reason == "unsupported_claim"
