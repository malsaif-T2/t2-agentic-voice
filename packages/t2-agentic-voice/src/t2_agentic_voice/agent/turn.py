"""One reply of the talker's (agent/talker.py's `ChatTalker.reply`; plan 006): from the caller's
turn and the call as it was heard to the events the session plays, within the reply's scope.

- **The request.** The system prompt in the turn's reply language and the register of the caller's
  Arabic over the call (agent/prompt.py, agent/language.py), opened by a line new on every request
  (`llm.vary_first_line`: prompt.py's `FIRST_LINE`), the call as the caller heard it with what the
  talker kept beside it (agent/context.py), then the turn, whole, under `llm.switch_note` with a
  note naming the reply's language when the last reply heard was in another and the agent speaks
  more than one (agent/switch_note.py);
  a request after a tool result of the turn ends with a line naming the reply's language
  (prompt.py's `reply_line`), and every request does under `llm.reply_line_always`
  (agent/turn_request.py). At most `llm.max_requests_per_turn` (3) a turn: each but the last
  offers the agent's tools, the last none, so the turn ends in words, told so and holding the
  results with the calls that asked for them dropped (agent/context.py's `without_calls`); a tool
  call the last one makes anyway is not run.
- **The board** (plan 020), for an agent that has one: read once, before the first request
  (agent/board_reader.py), its note ending the turn's own message and joining the evidence below.
- **A turn the app started** (`TalkerTurn.app`, plan 020): no one spoke, so its message says that
  (agent/context.py), and it offers the agent's actions, which ask the caller, and the tools that
  say they only read. A reply with no clause is its silence: `ReplyDone` alone, and no request at
  all when there is no note, since the talker then has nothing to tell and would make it up. The
  rules of plain speech, below, hold on it whatever the setting: a model told to write nothing
  often writes a mark or a word in brackets instead, which would be spoken.
- **Speech as it is written** (each request's answer streamed by agent/turn_answer.py). Each piece
  the model writes, and each tool call's arguments, are filtered first (agent/stray_script.py: no
  script the agent's languages do not write), so all that follows reads one text; a clause the
  filter left with no letter or digit is none. The text then goes through the leak check
  (agent/leaked_reasoning.py; a stage note or a tag too under `guard.drop_stage_notes`): from a
  leak of the model's reasoning on, nothing of the request's text is said, and the reply stops
  there as a blocked clause's `drop_rest` stops it. What is left goes through the clause splitter
  as it streams (`ClauseStream`), any note of the history's it copied taken out first
  (agent/context.py's `Unnoted`), and each whole clause, once the output guard passed it
  (agent/speech_guard.py: rule A on claims, for an agent with actions or tools that claim, then
  rule B against the evidence seen this call: its tools' results, its record, the caller's words),
  is yielded at once (agent/clause_gate.py), in the reply's tag (an Arabic clause of an English
  reply in the agent's Arabic one under `tts.voice_by_script`: agent/clause_voice.py). A blocked
  one is `ClauseBlocked`, with its rule's reason, and by `guard.on_block` the rest of the reply
  goes with it (`drop_rest`: no more clause, request or tool) or only it; the next turn's history
  holds a developer note.
- **Questions.** Before the guard, a clause that asks the caller a question past
  `guard.questions_per_reply` (agent/question_limit.py) is dropped with every clause after it,
  unspoken and unblocked: the reply stops there, but its request's tool calls still run and are
  kept, and no request follows them; under `guard.question_stop_drops_calls` none of them runs
  (`talker_tool_call_ignored`), so the question ends the turn; `ReplyDone` counts the dropped.
- **Tools** (agent/tool_calls.py). Each call the model asks for starts at once, in the reply's
  scope, and runs through the runner; of those with a progress line, the soonest gives it, for the
  session to say if the wait runs long (one a reply); each result goes back to the model framed as
  data, a result's card is shown once the guard passed its text, and the calls and results are kept
  for the call's next `KEPT_TURNS` turns, which the heard history does not hold; under
  `session.model_progress_line` each tool with a progress line that takes one (`Tool.model_line`)
  is offered the model's own line for it, in the reply's language and register, taken off before
  the tool runs (agent/tool_line.py). Once the library's
  `switch_language` tool (actions/language_tool.py) moved the reply into another of the agent's
  languages, the rest of the turn is in it: the system prompt, the turn's switch note, the line
  after the results, the clauses' tag, the leak check and the tools' context. Each switch the tool
  made tells the session (`LanguageMoved`), the reply already in that language or not: a turn in
  the other language is answered in it before any switch (agent/language.py), so told only of a
  reply that moved, the session kept a call the caller asked to move in its old language, and a
  short turn after it answered in that one (f10, f-dev-lean-4). The session moves nothing when the
  call is held in that language already (call_language.py).
- **A reply a tool ends** (plan 020, `ToolResult.say`). When every call of a request succeeded and
  each result has words to say, they are the reply's last: spoken clause by clause through the
  guard, as the model's own are, and no request follows, which saves the caller its wait. Words the
  request itself said already stand alone, so nothing is said twice. With a result that failed, or
  has none, the model is asked as ever; a `switch_language` beside them needs none. Words the guard
  holds back are asked for again with no tool offered: the work is done, and must not be twice.
- **Actions** (the design's 6.4 and 8.2). A request offers the agent's actions beside its tools
  (agent/prompt.py's `tool_definitions`). Rule C: once the model calls an action in a request, its
  text after the call is dropped, unspoken and unblocked, with what the splitter held. The call is
  proposed to the action runner (agent/tool_calls.py): a read-back ends the reply with
  `ReadBackRequested`, after its request's other tools, and no request follows, so nothing the
  model writes is spoken until the turn after the read-back; a refusal goes back to the model as a
  result, and the next request may speak again (to say why, or ask what is missing), under rule A.
  A turn that declined a read-back (`TalkerTurn.declined`) is answered by the model in its own
  words, told so in the turn's message (agent/context.py).
- **Failure and cancel.** A `ProviderError` from the model ends the reply: it is raised from the
  stream after any clause already given, for the session to say the `error` notice (which it says
  too for a reply that ends with no clause), unless `llm.retry_rejected` sends a request the
  provider rejected once more, before any of it was said (agent/turn_answer.py's `requested`,
  D-132); a request cut at `max_output_tokens` (`length`) is
  logged by its model, its words so far given as written; any other error comes out as it is (a
  fake's `ScriptExhaustedError`, an AssertionError, fails its test). A cancel of the reply's scope
  cancels the task that iterates the stream, so the model's request and every tool of the scope
  stop at once, and no `ReplyDone` comes. The model's stream is closed as the reply leaves it,
  whatever ends it (domain/ports/chat_model.py's `closing`).
- **Plain speech** (D-111), under `guard.plain_speech`: dot runs made one mark before the leak
  check, a clause that is not speech ending its request as a leak does, no tool of it run, and the
  invisible and markdown marks taken out of each clause (agent/plain_speech.py). A request that
  said nothing so is sent once more, the same messages, a new first line and nothing of its text
  kept (what the leak check held of it included), while the turn has a request left and neither a
  leak nor the question limit stopped the reply; after that, or with none left, the reply ends, and
  the session says the `error` notice when none of it was said. A claim rule A blocks under
  `guard.retry_claims`, or a number rule B does under `guard.retry_ids`, ends its request so too,
  with no notice, and the request is sent once more, one past the limit, with what it said and a
  note, up to `guard.retries_per_turn` times a turn (agent/clause_gate.py's `held_back`).
- **Time** is the call's clock's alone: a tool's `ms`, a request's `first_token_s` and the prompt's
  date (the runner times each tool's timeout on it too).
- **Warmth.** Each request's `ModelReplied` says whether it went out on a kept-alive connection
  (`warm_connection`, agent/turn_answer.py), and the turn's `talker_replied` line its first's.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from functools import partial

from t2_agentic_voice.actions.action_runner import ActionRunner
from t2_agentic_voice.actions.language_tool import switched_to
from t2_agentic_voice.actions.record import ActionRecord
from t2_agentic_voice.actions.runner import ToolRunner
from t2_agentic_voice.actions.tools import ToolResult
from t2_agentic_voice.agent.board_reader import noted
from t2_agentic_voice.agent.clause_gate import ClauseGate
from t2_agentic_voice.agent.clause_voice import arabic_tag
from t2_agentic_voice.agent.context import call_context, continued, declined_note, history
from t2_agentic_voice.agent.events import (
    ClauseBlocked,
    LanguageMoved,
    ReadBackRequested,
    ReplyDone,
    ReplyScope,
    TalkerEvent,
)
from t2_agentic_voice.agent.language import call_register, reply_language, wording
from t2_agentic_voice.agent.leaked_reasoning import LeakedReasoning
from t2_agentic_voice.agent.prompt import compose_prompt, tool_definitions
from t2_agentic_voice.agent.question_limit import REASON
from t2_agentic_voice.agent.speech_guard import claimants
from t2_agentic_voice.agent.stray_script import StrayScript
from t2_agentic_voice.agent.switch_note import said_now
from t2_agentic_voice.agent.tool_calls import Memory, ToolCalls, ending, exchange
from t2_agentic_voice.agent.tool_line import ToolLines
from t2_agentic_voice.agent.turn_answer import Answer, requested, whole_clauses
from t2_agentic_voice.agent.turn_request import request_of
from t2_agentic_voice.core.clock import Clock
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.identity import Caller
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.board import Board, BoardContext
from t2_agentic_voice.domain.declaration import VoiceAgent
from t2_agentic_voice.domain.ports.chat_model import ChatMessage, ChatModel, ToolSchema

_log = get_logger(__name__)


class Turn:
    """One reply of a call's talker (the module's docstring)."""

    def __init__(
        self,
        agent: VoiceAgent,
        *,
        model: ChatModel,
        runner: ToolRunner,
        settings: VoiceSettings,
        clock: Clock,
        caller: Caller,
        call_id: str,
        call_language: LanguageTag,
        memory: Memory,
        turn: TalkerTurn,
        scope: ReplyScope,
        actions: ActionRunner | None = None,
        record: ActionRecord | None = None,
    ) -> None:
        self.agent, self.model, self.runner = agent, model, runner
        if turn.app:  # plain speech (the module's docstring)
            guarded = settings.guard.model_copy(update={"plain_speech": True})
            settings = settings.model_copy(update={"guard": guarded})
        self.settings, self.clock, self.memory = settings, clock, memory
        self.turn, self.scope, self.actions = turn, scope, actions
        spoken = [language.tag for language in agent.languages]
        self.language = reply_language(turn, call=call_language, spoken=spoken)  # held: the turn's
        self.ctx = call_context(
            caller=caller, call_id=call_id, language=self.language, actions=actions, record=record
        ).hearing(turn.words)  # the caller's words, for a tool that checks the model's reading
        heard = [t.words for t in turn.conversation.turns if t.fate != "dropped" and t.words]
        self.heard = (*heard, turn.words)
        self.register = call_register(self.heard, settings.words)  # the call's, this turn's too
        held = settings.words.fixed_register is not None  # held for the whole call (D-125)
        self.prompted = partial(compose_prompt, agent, register=self.register, held=held)
        self.scripts = StrayScript.of(agent, settings)
        self.gate = ClauseGate(
            settings=settings.guard,
            year=clock.wall().astimezone(agent.zone).year,
            language=self.language,
            turn_id=turn.turn_id,
            claimants=claimants(() if actions is None else actions.actions, runner.tools),
            record=record,
            memory=memory,
            heard=self.heard,
            scripts=self.scripts,
            register=self.register,
            arabic=arabic_tag(settings.tts.voice_by_script, call=call_language, spoken=spoken),
            board=agent.board is not None,
        )
        notes = settings.guard.drop_stage_notes  # a tag holds a tool's or an action's name
        names = [schema.name for schema in tool_definitions(runner, actions)] if notes else []
        arabic = self.language != "en"
        self.leak = LeakedReasoning(arabic=arabic, stage_notes=notes, names=names)  # D-089
        guard = self.gate.guard
        self.lines = (
            ToolLines(
                runner,
                guard=settings.guard,
                year=guard.year,
                evidence=guard.evidence,
                names=names,
                register=self.register,
                held=held,
                actions=() if actions is None else actions.schemas(),
            )
            if settings.session.model_progress_line
            else None
        )
        self.tools = ToolCalls(
            runner=runner,
            ctx=self.ctx,
            clock=clock,
            scope=scope,
            memory=memory,
            turn_id=turn.turn_id,
            shown=self.gate.shown,
            actions=actions,
            register=self.register,
            lines=self.lines,
            unasked=turn.app,
        )

    def offered(self) -> tuple[ToolSchema, ...]:
        """The tools a request offers (agent/prompt.py's `tool_definitions`), each with a
        progress line offered the model's own line, in the reply's language and register, under
        `session.model_progress_line`."""
        tools = tool_definitions(self.runner, self.actions, unasked=self.turn.app)
        return tools if self.lines is None else self.lines.schemas(tools, self.language)

    async def events(self) -> AsyncGenerator[TalkerEvent, None]:
        """The reply's events, in order, ending with `ReplyDone` unless cancelled."""
        if self.agent.board is not None:
            self.turn = await self._noted(self.agent.board)
        if self.turn.app and self.turn.note is None:  # nothing to tell
            yield ReplyDone()
            return
        named = frozenset(r for r in (self.turn.over_reply, self.turn.cut_reply) if r is not None)
        today = self.clock.wall().astimezone(self.agent.zone).date()  # in the agent's zone
        prompt = self.prompted(language=self.language, today=today)
        past = history(
            self.turn.conversation,
            exchanges=self.memory.exchanges,
            notes=self.memory.notes,
            named=named,
            continued=continued(self.turn),  # the turns it goes on with, said in its message
        )
        spoken = [language.tag for language in self.agent.languages]  # one: no switch note
        now = partial(
            said_now, self.turn, register=self.register, settings=self.settings, spoken=spoken
        )
        messages = [ChatMessage.system(prompt), *past, now(self.language)]
        if self.turn.declined is not None:  # kept beside the turn, once, for the turns after it
            note = ChatMessage.system(declined_note(self.turn.declined))
            if note not in self.memory.exchanges.get(self.turn.turn_id, ()):
                self.memory.keep(self.turn.turn_id, [note])
        requests = tools_run = 0
        only_words = False  # a tool's last words were held back: its work is done, never again
        warm: bool | None = None  # whether the turn's first request went out on a warm connection
        llm, retried = self.settings.llm, False
        most = llm.max_requests_per_turn  # one more for each clause held back (clause_gate.py)
        while requests < most:
            last = requests == most - 1
            tools = () if last or only_words else self.offered()
            build = partial(
                request_of,
                self.settings,
                messages,
                tools,
                after_tools=tools_run > 0,
                language=self.language,
                register=self.register,
            )
            requests += 1
            answer = Answer()
            asked = requested(self, build, answer)  # a rejected one sent once more (D-132)
            try:
                async for event in asked:
                    yield event
            finally:
                await asked.aclose()
            warm = answer.warm if requests == 1 else warm
            if self.gate.held:  # a clause held back: sent once more, one past the limit
                messages += self.gate.held_back()
                most += 1
                continue
            if self.gate.not_speech:  # D-111: nothing more of it; said nothing, sent once more
                stopped = self.leak.found or self.gate.questions.stopped  # no request follows
                retry = not (retried or self.gate.said_now or last or stopped)
                ids = {"call_id": self.ctx.call_id, "turn_id": self.turn.turn_id}
                _log.info("talker_not_speech_dropped", **ids, request=requests, retry=retry)
                if retry:
                    retried = True
                    continue
                break
            if self.gate.stopped or self.leak.found or not answer.calls:
                break
            if not tools:
                _log.warning("talker_tool_call_ignored", turn_id=self.turn.turn_id)
                break
            if self.gate.questions.stopped and self.settings.guard.question_stop_drops_calls:
                ids = {"call_id": self.ctx.call_id, "turn_id": self.turn.turn_id}
                _log.info("talker_tool_call_ignored", **ids, reason=REASON, calls=len(answer.calls))
                break  # the stop came in this request: one in an earlier one broke below
            results: dict[str, ToolResult] = {}
            ran = self.tools.run(answer.calls, results)
            try:
                async for event in ran:
                    yield event
            finally:
                await ran.aclose()
            tools_run += len(answer.calls)
            done = exchange(answer.calls, results)
            messages += [
                ChatMessage.assistant(answer.text, tool_calls=tuple(answer.calls)),
                *done[1:],
            ]
            self.memory.keep(self.turn.turn_id, done)
            moved = switched_to(answer.calls, results)
            if moved is not None and moved != self.language:
                self._moved(moved)  # the rest of the reply, in the language the caller asked for
                prompt = self.prompted(language=moved, today=today)
                messages[0] = ChatMessage.system(prompt)
                messages[len(past) + 1] = now(moved)  # its switch note, for the language moved to
            if moved is not None:  # the call too, unless it is held in it (the module's docstring)
                yield LanguageMoved(language=moved)
            if self.tools.plan is not None:  # read back: nothing more of the model this turn
                yield ReadBackRequested(plan=self.tools.plan)
                break
            if self.gate.questions.stopped:  # nothing more of the reply is said: no request
                break
            words = ending(answer.calls, results)
            if words is not None:
                last_words = self._last(words)
                for event in last_words:
                    yield event
                if not any(isinstance(e, ClauseBlocked) and e.sent_again for e in last_words):
                    break
                messages += self.gate.held_back()
                most, only_words = most + 1, True
        self.gate.questions.logged(call_id=self.ctx.call_id, turn_id=self.turn.turn_id)
        self.leak.logged(call_id=self.ctx.call_id, turn_id=self.turn.turn_id)
        _log.info(
            "talker_replied",
            call_id=self.ctx.call_id,
            turn_id=self.turn.turn_id,
            language=self.language,
            requests=requests,
            tools=tools_run,
            blocked=self.gate.blocked,
            read_back=self.tools.plan is not None,
            warm_connection=warm,
        )
        yield ReplyDone(unsaid_clauses=self.gate.questions.unsaid)

    async def _noted(self, board: Board) -> TalkerTurn:
        """The turn with the note of the agent's `board` (agent/board_reader.py)."""
        ctx = BoardContext(
            caller=self.ctx.caller,
            call_id=self.ctx.call_id,
            language=self.language,
            heard=self.turn.words,
            app_turn=self.turn.app,
        )
        return await noted(self.turn, board, ctx, clock=self.clock, memory=self.memory)

    def _last(self, words: str) -> list[TalkerEvent]:
        """The tools' `words` that end the reply, through the guard; none when the request said
        words of its own (the module's docstring)."""
        if self.gate.said_now:
            return []
        self.gate.begin()
        return self.gate.said(whole_clauses(words, language=self.language))

    def _moved(self, tag: LanguageTag) -> None:
        """The reply goes on in `tag`, which the `switch_language` tool moved it to: its clauses
        (their voice starting again from it), its leak check, its tools' context and its lines'
        wording."""
        self.language = tag
        self.gate.voice.moved(tag)
        self.leak = self.leak.anew(arabic=tag != "en")  # nothing held: each request closed it
        self.ctx = self.tools.ctx = self.ctx.model_copy(update={"language": tag})
        self.tools.wording = wording(tag, self.register)
