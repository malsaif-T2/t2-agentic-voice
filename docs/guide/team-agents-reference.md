# TeamAgent's switches and hooks

The reference beside [team-agents.md](team-agents.md), which shows how to give your LangGraph
agent a voice and what the library does around it. This page names every switch of `TeamAgent`,
what each hook sees and where it runs, and how to fit an agent written for a screen, or one that
is no chat graph. The decisions are D-150 to D-156.

## The switches

```text
TeamAgent(graph, *, speak=None, speak_nodes=None, answer=None, inputs=None, on_pause=None,
          on_progress=None, on_start=None, on_end=None, writes=(), config=None, context=None,
          timeout_s=90.0)
```

- **`speak`**: `"stream"`, `"steps"` or `"final"`; None picks one by your graph
  ([What is said](#what-is-said)).
- **`speak_nodes`**: the root steps whose model's words stream. By default `model` for a
  `create_agent` agent, else every root step. It goes with `"stream"`.
- **`answer(values) -> str | None`**: an answer kept in your state, said at each run's end. It
  goes with `"final"`.
- **`inputs(turn)` or `inputs(turn, values)`**: your graph's input for a turn, for a state of
  your own. The default is `{"messages": [{"role": "user", "content": words}]}`. Required for a
  graph with no `messages` channel, and for one whose input schema lacks `messages`
  (`StateGraph(State, input_schema=Input)`). After a cut, the results that close its tool calls
  go before the `messages` your input gives.
- **`on_pause(value)` or `on_pause(value, context)`**: says a pause of your agent's
  (`interrupt()`), such as `HumanInTheLoopMiddleware`'s request. It is a plain function: an async
  one is never awaited, so it counts as None, and an approval request gets the fixed line. It
  returns `PauseVoice(line, answer, after_stop=None)`, or None to leave the pause to the library
  ([its question](team-agents.md#your-agents-own-question)). `line` is said: end it with the
  question ("... Shall I file it?"), since a one-word answer said early is held only when the
  last sentence ends with "?" or "؟". `answer(words)` turns the caller's heard words into the
  value your agent resumes with: whether they agree is your rule. The call waits on it, so keep
  it quick. The example's
  [approval.py](../../examples/team-agent/src/team_agent_example/approval.py):

  ```python
          def answer(words: str) -> object:
              if agreed(judge, line, words):
                  return {"decisions": [{"type": "approve"} for _ in summaries]}
              return {"decisions": [{"type": "reject", "message": words} for _ in summaries]}
  ```

- **`on_progress(event, turn) -> str | None`**: your status lines ([Long runs](#long-runs)).
- **`on_start(call, thread_id)`** and **`on_end(call, thread_id)`**: per-call setup and clean-up
  ([Per-call setup](#per-call-setup)).
- **`writes`**: the names of your steps and tools that change the world, at any depth
  ([Writes](#writes)).
- **`config`**: merged into each run's config. The library sets the thread, its run's tag and
  the turn's language (`configurable`, `"t2v_language"`); your own keys are kept.
- **`context`**: one fixed runtime context for every run (LangGraph's `context=`), for a graph
  with a `context_schema`: LangChain's ReAct template reads `runtime.context.model`.
- **`timeout_s`**: the longest time with no sign of the run at all before the error notice
  (90 s). Set it above your longest single step.

Outside `TeamAgent`:
- **`nostream`**: tag a model whose words must stay silent (a router, a grader) with
  `model.with_config(tags=["nostream"])`, in `"stream"`. In `"steps"` and `"final"` the tag does
  nothing: keep its output out of `messages` ([Drafts](#what-is-said)).
- **A line of your own**: from any step or tool, at any depth,
  `get_stream_writer()({"say": "..."})` says a line apart from the answer, in every mode.
- **The waiting lines' words**: `Language.saudi_arabic(greeting=..., progress={"working": ...,
  "still": ..., "cannot_say": ...})`, each a line or a list of lines said in turn; a key you
  leave out keeps the library's wording.
- **One-word restarts**: `T2V_INTERRUPTIONS__MIN_WORDS=1` (`interruptions.min_words`) lets one
  word ("Jeddah") restart a run after the first waiting line, for every agent of the runtime.

`TeamAgent` refuses, when it is made, each in one line (a `ConfigurationError`): an unknown
`speak`; `speak_nodes` with `"steps"` or `"final"`; `answer` with `"stream"` or `"steps"`; a
graph with no `messages` channel given no `inputs`, speaking `"steps"`, or speaking `"final"`
with no `answer`; a graph whose input lacks `messages` given no `inputs`; a hook that is not a
function; an async `answer` or `on_progress`; `writes` given as one string, or with an empty or
non-text name; a `timeout_s` of 0 or less.

## What is said

The default, decided once when `TeamAgent` is made:
- `answer` given: `"final"`;
- `speak_nodes` given: `"stream"`;
- a `model` step (`create_agent`): `"stream"`, on that step;
- a `messages` channel: `"steps"`, LangGraph's prebuilt `create_react_agent` (steps `agent` and
  `tools`) included;
- otherwise (no `messages`, so `inputs` is required): `"stream"`, on every root step.

The three modes:
- **`"stream"`** says your model's words as they come, from the speaking root steps. What it
  writes before a tool call is said when that model call ends. Never said: a message a step
  returns, a tool call, a tool's result, anything of an inner graph, a `nostream` model, and
  LangChain's own calls. A model call that opens with "{", "[" or "`" is held to its end, then
  dropped when it is wholly JSON, else said whole ("[1] See the guide." is said); any other call
  streams with no delay.
- **`"steps"`** says each reply a root step adds to `messages`, whole, as the step ends, in
  order. A reply is an AI message (or a dict with the role "assistant" or "ai", or an
  `("ai", text)` pair) with text, no tool call, not wholly JSON, and new in this run. A sub-agent
  run as a step gives its new replies in its step's update, and they are said; the ones your
  thread already held are skipped. Parallel branches are said as each ends. A model's streamed
  pieces never are.
- **`"final"`** says every new reply of the run at its end, oldest first, each whole. Nothing
  plays before the run ends, so it answers later. With `answer`, its text instead.

**`answer(values)`**, for an answer kept in your state (`state["answer"]`, on a graph with or
without `messages`):
- It is called once at every run's end, a run that ends at a pause included, on a worker thread,
  with a read-only copy of your thread's values. Its text is said whole, before a pause's
  question. None or "" says nothing; anything else, or a raise, fails the run. It is not checked
  for JSON: your code chose it.
- Clear it in `inputs`, so an earlier turn's answer is never said again before a new question:
  `inputs=lambda turn: {"task": turn.words, "answer": None}`.

**Drafts.** In `"steps"` and `"final"`, every reply a step adds to `messages` is said, so a draft
and its checked version are two replies. Keep drafts, rejected answers and a checker's notes out
of `messages`, in a key of your own, and add only the reply to say; or give `answer`.

**Streaming back.** A hand-built graph speaks `"steps"` by default. To stream its model step's
words as they come, name that step: `TeamAgent(graph, speak="stream", speak_nodes=["agent"])`.

In every mode, your say lines and your pauses' questions are said. A run that ends well with
nothing to say is silent; a failure says the error notice, after first words too.

**The functional API** (`@entrypoint`, `@task`) has no `messages` channel: give `inputs`, and it
streams. A model called in an `@task` is said once. One called in the entrypoint's body runs
again when a pause is resumed, and is said again: call your models in tasks.

## Per-call setup

**`on_start(call, thread_id)`** seeds the call's thread:
- `call` is the `BrainCall`: its `call_id`, the verified `caller` and the call's `language`.
  `thread_id` is the call's thread, also a key for a registry of your own.
- It starts when the call's brain is made, on its own daemon thread, `t2v-team-start` (context
  variables copied), so it runs while our greeting plays. An async one is awaited on the call's
  loop. The first run waits for it.
- It returns None, a mapping, or LangGraph's `StateUpdate(values, as_node=...)`
  (`langgraph.types`). A mapping is written as LangGraph picks the step, `__start__` on an empty
  thread, so it is your graph's input, and your START branches run on the seed. Only your input
  schema's keys are kept: any other is dropped with no error (with
  `StateGraph(State, input_schema=Input)`, a `user` key is lost, and with no `messages` in the
  input, the greeting too). To seed any other key, give `StateUpdate`, as the snippet below does.
  When your START routes (a router that reads the caller's message), give `StateUpdate` with a
  step that ends the graph, as Ole5 would with `as_node="finalize"`; else the router runs on the
  seed, and every turn fails.
- The seed is the thread's first checkpoint: a rollback never goes before it.
- A failed `on_start`, or a seed that cannot be written, fails every run of the call, so the
  caller hears the error notice each turn. It is logged once, by its type alone
  (`team_agent_on_start_failed`), and never retried.
- Writing your greeting into the seed, as your agent's first AI message, tells your agent it
  greeted: it then needs no "do not greet again" in its prompt.

```python
from langchain_core.messages import AIMessage
from langgraph.types import StateUpdate
from t2_agentic_voice.ports import BrainCall


def seed(call: BrainCall, thread_id: str) -> StateUpdate:
    """The caller's identity and our greeting, written as the step that ends the graph."""
    values = {"user": call.caller.subject, "messages": [AIMessage(content=GREETING)]}
    return StateUpdate(values, as_node="finalize")
```

**`on_end(call, thread_id)`** runs once, at the call's end: after our run is cancelled and the
thread deleted, and after `on_start` ended, on a worker thread (an async one is awaited), even
when `on_start` failed. A failure is logged by its type (`team_agent_on_end_failed`). It is
skipped when the call fails while it is set up, after its talker was built (TD-177).

## What your hooks see

| Hook | It gets | It runs on |
| --- | --- | --- |
| `inputs` | `turn`, and `values` when it takes two | a worker thread |
| `on_pause` | the pause's `value`, and `context` when it takes two | a worker thread |
| `PauseVoice.answer`, `after_stop` | the caller's heard words | a worker thread |
| `answer` | `values`, read only | a worker thread |
| `on_progress` | `event` (`TeamProgress`) and `turn` | the call's loop |
| `on_start`, `on_end` | `call` (`BrainCall`) and `thread_id` | its own thread; a worker thread |

- **`turn`** (`TeamTurn`): `words`, the words to send (both turns' words joined after a
  rollback, the new words alone when the thread was kept); `after_stop`; `language`;
  `call_id`; `caller`. Its `earlier` is empty: the library already joined it.
- **`values`**: a read-only copy of a fresh read of your thread, taken after the repair at the
  run's start, so it is what the run will start from. Change your state through your input.
- **`context`** (`PauseContext`): the turn's `language`, the `caller`, the `call_id`, and the
  thread's `values` at the pause, read only. A fixed proposal can then be said in the turn's
  language.
- **One or two parameters** are read once, when `TeamAgent` is made: two or more positional
  parameters, or `*args`, mean two, so a defaulted second one counts (`def inputs(turn,
  values=None)` gets the values). Hooks of one parameter keep working.
- **A worker thread** is the loop's default executor: a model call or a database read there never
  holds the caller's audio. `inputs`, `on_start`, `on_end` and a `PauseVoice`'s `answer` and
  `after_stop` may be async: what they give is awaited on the call's loop. `on_pause`, `answer`
  and `on_progress` are plain functions: an async `on_pause` is never awaited
  ([The switches](#the-switches)), and an async `answer` or `on_progress` is refused.
  `on_progress` runs on the call's loop as each part comes, so it is a quick lookup, with no I/O.
  Your hooks are trusted code in our process, as your agent is.

```python
from collections.abc import Mapping

from t2_agentic_voice import TeamTurn


def inputs(turn: TeamTurn, values: Mapping[str, object]) -> dict[str, object]:
    """The caller's words, at the step your tools moved the job to."""
    message = {"role": "user", "content": turn.words}
    return {"messages": [message], "step": values.get("step", "start")}
```

## Writes

Name them: `writes=["submit_ticket", "send_email"]`, the steps of your graph or of a graph it
runs, and the tools, that change the world. A tool called in node code puts no tool message in
the stream: name its node. Naming your writes, or giving `on_progress`, also streams LangGraph's
`tasks` parts, two a step at every depth.

What the restart keeps (the [restart](team-agents.md#what-the-library-does-around-your-agent)),
when new words, a stop, a failure or the time limit cut a run:
- **The thread is kept** when a tool finished at any depth (a sub-agent's included), or a write
  you named began, was called or finished, or is still due at the root. Each open tool call then
  gets the "Stopped" result, and the next run gets the new words alone. We never roll back after
  a write we saw or you named.
- **What finished inside a call.** When the open call's tool ran an agent of its own (deepagents'
  `task`), its "Stopped" result is followed by `Finished inside it: book_table returned
  "Booked Al Nakheel at 8 pm for 2."`: every result of a tool you named in `writes`, then the
  newest, up to five in all with their text, each cut to 300 characters; then every other tool
  that finished, by name (`also finished: read_file (2), ls`). Without `writes` or `on_progress`
  the line cannot be placed on one call, and goes on each open one ("Finished inside one of the
  calls still open:").
- **An agent step that shares your thread** (langgraph-swarm's agents), cut after one of its
  tools finished: its own tool calls and results are kept in your thread, the deepest first, and
  an open call among them gets "Stopped". Its text reply is never kept: the caller never heard
  it. Both hold for what finished before a pause, when the run that resumed it is cut.
- **A resumed pause** that is cut is closed, never answered a second time: each open call gets
  "Stopped", then the new words alone when something wrote, else the turns' words joined, since
  the caller's answer never reached your thread as text.
- **Nothing written or named**: your agent's memory goes back to before the run, and the words
  are joined, as before.
- **A graph whose input has no `messages`**: these results are written into its thread before
  the next run, as one of its root steps, and the input is your `inputs` alone.

What we cannot see:
- A write in node code, or in a sub-agent a node invokes on fresh messages of its own, leaves no
  record in your root thread: no "Stopped" result reaches your model, and a live model may ask
  for the write again. Name it in `writes`, so the thread is kept, and keep a record of it in
  your state.
- A write inside a step our cancel cuts still happens: a sync step runs on in its thread, but
  its update is dropped, so your state never records it; a step that begins at the very moment
  of the cut can be missed (TD-176). Key each write outside the thread (an order id, the call's
  id and the request), so a second run finds the first.

The only text of ours that reaches your thread is that "Stopped" result, with its "Finished
inside" line.

## Long runs

- **Alive.** The end of any step at any depth, every custom part that is not a say line, and,
  with `on_progress`, each root step's start keep the run alive. `timeout_s` (90 s) is the
  longest time with no sign at all. One single call longer than it still times out: set
  `timeout_s` above your longest single step (a search that may take 260 s: `timeout_s=300`).
- **Waiting lines** back off ([as said](team-agents.md#what-the-library-does-around-your-agent)),
  and anything of yours said resets the gap to 10 s. A 200 s run kept alive that says nothing
  hears the working line at 2.5 s, then still lines at 12.5, 32.5, 72.5, 132.5 and 192.5 s.
- **`on_progress(event, turn)`** gets a `TeamProgress(kind, name, data)`: kind `"step"`, a root
  step began (`name`, its name; `data`, its input, read only), or kind `"custom"`, a custom part
  your code wrote at any depth that is no `{"say": ...}` line (`name` empty; `data`, what it
  wrote). It returns a status line, or None.
- **A status line** is never said when it comes. It waits for our next waiting slot, the working
  line's or a still line's, and is said there in place of ours; a still slot then resets the gap
  to 10 s. Only the newest one waits; the same text as the last one said is dropped; your text, a
  say line or a pause drops it. It passes the speech rules, and is an ordinary clause: "say that
  again" replays it, and the turn's first audio is timed from it.
- `on_progress` runs on the call's loop, so it is a quick lookup with no I/O. An async one is
  refused; a raise is logged by its type and counts as None.

```python
from t2_agentic_voice import TeamProgress, TeamTurn

LABELS = {"search": "Searching the guides.", "submit_ticket": "Filing your ticket."}


def on_progress(event: TeamProgress, turn: TeamTurn) -> str | None:
    """A status line for the step that began, in your words."""
    return LABELS.get(event.name) if event.kind == "step" else None
```

## A screen-first agent

- **Never heard**: cards, buttons, previews, citations and sources your app shows. Only what
  your mode says, `answer`, say lines and your pauses' questions are. An answer kept elsewhere
  (a state key, a tool's arguments) needs `answer`.
- **Approval buttons** need a spoken line: give it in `on_pause` (`PauseVoice(line, answer)`), and
  turn the caller's words into your approval's value in `answer`.
- **Spelled identifiers** come as heard words ("ahmed at t2 dot sa"): normalise email addresses
  and codes in `inputs`, before your agent sees them.
- **Several replies a turn**: `"steps"` says each, in order, so write each to be heard alone,
  short, with no "see below".
- Markdown, links and tables are made plain, but text written to be read is long to hear: tell
  your model it speaks ([writing-for-voice.md](writing-for-voice.md)).

## A job-style agent as a brain

For an agent that is no chat graph (a job queue, a workflow service), write a small brain: an
object whose `for_call(call)` gives the call's brain, whose `run(turn)` yields events as the job
goes, and whose `aclose()` ends the call. `Jobs` stands for your own client.

```python
import asyncio
from collections.abc import AsyncIterator

from t2_agentic_voice import TeamTurn
from t2_agentic_voice.ports import BrainCall, BrainEvent, BrainProgress, BrainText


class JobCall:
    """One call's brain: one job a turn."""

    def __init__(self, jobs: Jobs, call: BrainCall) -> None:
        self._jobs, self._call = jobs, call

    async def run(self, turn: TeamTurn) -> AsyncIterator[BrainEvent]:
        job = await self._jobs.start(turn.text, call_id=self._call.call_id)
        while (status := await self._jobs.status(job)).running:
            yield BrainProgress(line=status.label)  # alive; the label waits for a slot
            await asyncio.sleep(2.0)
        yield BrainText(text=status.answer, ends=True)

    async def aclose(self) -> None:
        await self._jobs.cancel_all(call_id=self._call.call_id)


class JobBrain:
    """A job service as the brain of every call."""

    timeout_s = 300.0  # the longest silence before the error notice

    def __init__(self, jobs: Jobs) -> None:
        self._jobs = jobs

    def for_call(self, call: BrainCall) -> JobCall:
        return JobCall(self._jobs, call)
```

- `turn.text` is the caller's words, after the words of turns a restart cancelled; `turn.words`
  is the newest alone.
- New words, a stop or the hang-up cancel the task reading `run` and close its stream. The cancel
  waits only 0.1 s, so stop the job without waiting for it, and repair at the next run.
- `BrainText` pieces are said as they come, and `ends=True` says what is pending at once.
  `BrainLine(text)` is a line apart. `BrainProgress()` keeps the run alive; its `line` is a
  status line. `BrainPause(line=question)` asks the caller, whose next turn answers;
  `BrainPause(line=None)` says the fixed pause line, and the next turn is yours to close it.
- `VoiceAgent(brain=JobBrain(jobs))` plugs it in. The waiting lines, the voice by script, the
  speech rules and the one-word answers to your question hold as for `TeamAgent`.
