# 014 · Voice for a team's own agent: their words, restarted on new words

Status: completed · Milestone: M13 · Started: 2026-12-01 · Completed: 2026-12-03

*Drafted on 2026-12-01 at the owner's word ("Lets start with W2 (restart), with W13 in mind if we
want to improve the voice experience later"). It follows the ranked study of 2026-11-30 (the page
"Voice for team agents": W2 first of eleven ways, W13 second) and six readers' reports of
2026-12-01: Pipecat and NVIDIA, LiveKit, OpenAI with LangChain's own voice guide, seven other open
projects, the unmerged team's-agent branches (`plan-009-integration`, `plan-009-track-a`), and
today's main (733f5e4a). Three checkers then went over this draft. One checked it against our code.
One ran 14 small scripts on the installed LangGraph 1.2.22, LangChain 1.4.6 and langchain-core
1.6.12 with fake models; the scripts are in the lead's scratch, `w2/probe/`. One checked it
against the owner's rulings. Their findings are folded in. The owner approved it on 2026-12-01
("I approve the plan, start implementing") and answered open question 1 the same day: LangGraph
comes in the dev group only, never as a dependency or extra of the library ("The owner's
decisions"). The approval commit landed D-150 and D-151, written from the plan's design, beside
this file and the roadmap's M13 row.*

*Paths below are under `packages/t2-agentic-voice/src/t2_agentic_voice/` unless they start with
`docs/`, `apps/`, `examples/` or a branch name. Every name in "The design" is PROPOSED, and every
number is the agent's proposal unless it cites a decision or a measurement (GP-16).*

## Goal

A team hands the library its own LangGraph agent object, unchanged. That is a `create_agent` agent
or a compiled `StateGraph`; any other library comes in through one small async function. The team's
callers then get our call around it:
- taking turns, and being interrupted the two-step way;
- a stop at any moment;
- Saudi Arabic, MSA and English heard;
- each sentence spoken in the voice of its script;
- short waiting lines while the agent works.

What the caller hears is the agent's own words, made speakable by rules only. When the caller says
new words while the agent is still working, its run is cancelled and started again with the
caller's words joined (the owner's "W2, restart"). The agent's answer language, its numbers and its
writes stay the team's responsibility (the owner's ruling of 2026-12-01). The LangGraph part is
built so that W13, our talker answering "hello?" and "how long?" while their run goes on, can be
added later without rebuilding it.

## Acceptance criteria

Each one is proved by a test on a fake model, named in the block that builds it. The last is the
owner's try.

- [x] **One line to plug in.** A team writes `brain=TeamAgent(their_graph)` in its `VoiceAgent`,
  and its calls reach their agent instead of our talker. Their object is never changed. The same
  `brain=` takes an async function that yields text, for any other library.
- [x] **Their words, as they come.** The first sentence plays before their agent has finished.
  Only what their model writes as the answer is said: never a tool call, a tool's result, a
  model the team marked as internal, or LangChain's own background calls. Markdown, links and
  emoji are turned into plain speech. A sentence with Arabic letters is spoken in the Arabic voice
  of the call; a sentence in Latin letters only goes to the English voice when the agent speaks
  English.
- [x] **A restart.** Real new words while their agent works cancel its run.
  - If none of its tools had finished, the next run gets both turns' words as one message, and
    nothing of the cancelled run stays in their agent's memory.
  - If a tool had finished, its result is kept and only the new words are sent, so our restart
    never makes their agent run a tool twice.
  - Before the first waiting line plays, any heard words restart. After it, the two-step rule
    judges, as it does over any reply: a single word such as "hello?" goes on, while two or more
    words, or a "no" first, restart.
- [x] **What does not restart.** A listening sound or a cough does not touch the run. A stop said
  alone cancels it, and the words that follow are not joined to the stopped ones. "Say that again"
  said while the agent is silent replays what the caller heard, without asking their agent again.
- [x] **Waiting is never silent.** A waiting line plays 2.5 s after the caller's turn when nothing
  was said. A "still working" line then plays 10 s after the last thing said, at most 3 times.
  The call does not end on the idle limit while their agent works.
- [x] **Their questions.** When their agent pauses to ask the caller something, the question is
  spoken and the caller's answer goes back to it. A pause we cannot speak by ourselves (LangChain's
  approval step) goes through the team's own hook. Without a hook, a fixed line is said and the
  pause is closed, so the next turn still works.
- [x] **Failures are said, never retried.** An error in their agent says the error notice, and the
  call goes on. So does an agent silent for 90 s.
- [x] **Clean at hang-up.** Their run is cancelled and the call's memory is deleted when the call
  ends.
- [x] **The rest of the library does not move.** Every change to a shared part applies only to an
  agent with a `brain` (GP-18), and the existing tests pass unchanged.
- [x] **The owner's try.** The example team agent answers by voice in Saudi Arabic and English. It
  is a help desk built with `create_agent` on gpt-oss-120b. It restarts on a correction during a
  search, takes a stop, and asks before its write through its own approval step. The owner judges
  it in one short call. No measurement suite is run.
- [x] Always: `uv run poe check` passes. The guide gains a page for teams ("Voice for your
  LangGraph agent"). CLAUDE.md, ARCHITECTURE.md, SECURITY.md and the roadmap are current.

## Plan

### In short

- **Main already restarts.** The session cancels a pending or speaking reply when the caller says
  real new words, and then asks the brain again. A stop said alone cancels and never reaches the
  brain (`voice/session/talking.py:151-176, 277-286`; `voice/session/interrupter.py:176-198`). So
  W2 is mostly a new brain behind the existing `Talker` seam (`agent/talker.py:129-134`), not new
  session code.
- **The hard part is their agent's memory.** A cancelled run can leave behind in their thread:
  - the caller's words;
  - half-finished steps;
  - a tool call with no result, which a model provider rejects on every later turn.

  None of the projects we read handles this: Pipecat, NVIDIA, LiveKit, OpenAI's SDK and
  LangChain's demo. We do what LangChain's hosted server calls "rollback", but in process and with
  the turns joined. We also keep a finished tool's result, as its "interrupt" option does.
- **Most of the code exists.** The unmerged branch `plan-009-track-a` holds a tested LangGraph
  backend: a run handle, a fence against late writes, a rollback, a stream reader and a fake agent.
  About 1,000 of its 2,470 source lines port after trimming. The rest is the read-only gate,
  sub-agent pauses and middleware walking, which W2 does not need.
- **Small.** About 1,200 to 1,500 lines of library source and 1,800 to 2,200 of tests (the agent's
  estimate), in five blocks, two of them in parallel. Tests prove the behaviour, and the owner's
  one call judges the feel.

### Words used here

- **Their agent, their graph**: the team's LangGraph object. A **run** is one pass of it over one
  turn, through `astream`. Its **thread** is its memory of one call. A **checkpointer** saves the
  thread after each step, and each save is a **checkpoint**. We note the checkpoint saved last
  before a run starts, called **the checkpoint before the run**.
- **Brain**: whatever writes the agent's words in a call. Today that is our talker; here it is
  their agent.
- **Restart**: cancel their run and start it again with the caller's words joined. **Roll back**:
  put their thread back to the checkpoint before the run. **The fence**: our checkpointer's list
  of cancelled runs. Any later write from one of them is dropped.
- **A pause**: their agent waiting for a person's answer. In LangGraph that is `interrupt()`,
  which is not our barge-in. **HITL**: LangChain's `HumanInTheLoopMiddleware`, a pause before
  chosen tools, often used to approve a write.
- **The speaking node**: the graph step whose model writes the answer (`model` in `create_agent`).
  **`nostream`**: LangGraph's tag that keeps a model's words out of the stream.
- **W13**: the later step in which our talker answers "hello?" and "how long?" while their run
  goes on.

### What already exists on main

- **The brain seam.** It is `Talker.reply(turn, *, scope) -> AsyncIterator[TalkerEvent]`
  (`agent/talker.py:120-134`). The turn carries the heard words and their language, the reply it
  was said over, the reply it cut, and the call as the caller heard it
  (`core/conversation.py:130-151`).
- **Talkers are built in eight places.** They are `chat_talkers`, `talker_factory`, the call's
  set-up, the chosen agents, `TextCall`, `AudioCall`, the clause cache and the dev console. Each
  asks `session.mode_for(instructed=agent.instructed)` whether the agent talks
  (`core/settings/session.py:97-112`; `domain/declaration.py:193-195`; `voice/talkers.py:26-37`;
  `voice/calls.py:129`; `api/call_agents.py:154, 165`; `testing/text_call.py:115, 163-167`). A
  brain agent with no instructions would otherwise run the echo.
- **The restart, for any brain.** Before answering a turn, the session stops the newest reply to an
  earlier turn and cancels its scope (`voice/session/talking.py:151-176, 277-286`). Which caller
  speech counts depends on whether the reply has started playing:
  - Before the reply's first sound, the new turn waits for its own transcript, and any heard words
    restart (`voice/session/kept_reply.py:40-71`).
  - From the first sound on, a waiting line included, every caller turn is an overlap. The
    two-step rule judges it (`voice/session/playback.py:128-133, 221-229`;
    `domain/interruptions.py:28-33`). Under `interruptions.min_words` (2), a one-word turn goes on
    and is not answered (`voice/session/interrupter.py:265-273`).
- **A stop said alone** stops every reply in progress and is never handed to the brain. It is
  recorded as a `command` turn (`voice/session/interrupter.py:176-198`;
  `domain/interruptions.py:184-198`).
- **The cancel scope** cancels its tasks and waits at most 0.1 s (`voice/session/scope.py:30-33,
  64-85`). Work in worker threads runs on.
- **What every spoken clause gets anyway.** The session applies the speaking rules (numbers,
  keys), the pronunciation map, the cut at the voice's length, and the voice of the clause's
  language tag (`voice/session/open_reply.py:81-138`). Some steps run only inside our talker's
  turn, so their text will not get them: the leak check, the question limit, guard rules A and B,
  and the stray-script filter (`agent/turn_answer.py:110-135`; `agent/clause_gate.py:136-178`).
- **Plain-speech rules exist** (D-111, `agent/plain_speech.py:1-17`): dot runs, `*` and backticks
  taken out, invisible characters removed. Markdown headings, lists, links and URLs are not yet
  handled.
- **Several progress lines per reply already play.** A line with `after_s=0` plays at once,
  whatever was said before (`voice/session/talker_progress.py:66-101`). But a key plays only if a
  declared tool names it (`domain/fixed_phrases.py:47`). The owner's wordings for the working line
  exist in Agent Lab (`apps/agent-lab/src/agent_lab/compose.py:88-92`).
- **Gaps this plan closes:**
  - A brain must end with `ReplyDone`, or a silent run is never reported
    (`voice/session/talker_play.py:173-176`).
  - The idle limit counts only the caller's turns (`voice/session/call_life.py:120-132`).
  - With any brain, "say that again" goes to the brain (`voice/session/interrupter.py:188`).
  - Nothing tells a talker that its call ended (`voice/session/talking.py:235-242`).

### What we take from the others

| Source | We copy | We avoid |
| --- | --- | --- |
| Pipecat 1.15 (`pipecat/processors/frameworks/langchain.py`, `strands_agents.py`) | The stream read inside the task the barge-in cancels. A named exit node (Strands' `graph_exit_node`). | Keeping only the newest message. No repair of their memory. Its processor stays banned (`harness.toml:285`). |
| NVIDIA's voice agent examples (Hugging Face space) | One thread per call. The clean-up of quotes, dashes and spaces before TTS. Progress spoken from LangGraph's custom stream. | Speaking the last AI message of the state, which is silent on `create_agent`. Errors swallowed in silence. A run per unfinished transcript. A server run never cancelled. |
| LiveKit `livekit-plugins-langchain` 1.9 | The run in its own task, cancelled and awaited. A cancel only after real words. A failed run never retried. | The whole chat history sent every turn. Tool results spoken. Heard text matched by `startswith`. The graph run early on guessed words. |
| OpenAI Agents SDK voice pipeline | "Text in, an async stream of text out" as the shape for any other library. | Turns queued while a run works. The microphone muted. |
| LangChain's voice guide and demo | One thread per call. Only the new message sent each turn. `stream_mode="messages"`. | The whole reply held before TTS. No barge-in. |
| LangSmith's "double texting" | "Rollback" as the meaning of a restart. Waiting for the cancel before the next run. | "Interrupt", which keeps half steps, as the default. |
| Others: `dqbd/langgraph-livekit-agents`, `langgraph-openai-serve`, deepagents' `PatchToolCallsMiddleware`, `Smart-Health-Assistant` | Text pauses spoken and resumed with the caller's words. Unanswered tool calls closed with a result. A run number, so a late piece of a cancelled run is never spoken. A stall watchdog. | Pauses read only when their value is text, which leaves a structured pause silent. |

None of them joins the turns, rolls back a local thread or keeps a finished tool's result. Those
three are ours.

### The design

#### The way in

```python
from t2_agentic_voice import Language, TeamAgent, VoiceAgent, VoiceRuntime, VoiceSettings

graph = build_helpdesk_agent()  # the team's create_agent(...) or compiled StateGraph

agent = VoiceAgent(
    name="helpdesk",
    languages=(Language.saudi_arabic(greeting="..."), Language.english(greeting="...")),
    brain=TeamAgent(graph),
)
runtime = VoiceRuntime(agent, settings=VoiceSettings.from_env())
```

- **The brain port.** A small port in `domain/ports/brain.py` with three calls: start a turn's
  run, cancel it, close it at the call's end. `VoiceAgent.brain` (new, optional) takes either that
  port or an async function `(TeamTurn) -> AsyncIterator[str]` for any other library (the shape of
  OpenAI's `VoiceWorkflowBase.run`).
- **How a brain agent is set up.**
  - A `brain` excludes `instructions` and `tools`: their prompt and tools live in their agent.
  - `VoiceAgent.talks`, which is true with instructions or a brain, replaces `instructed` at the
    eight sites that pick the talker.
  - A chosen agent may have a brain.
  - `TextCall` needs no chat model for one.
- **`TeamAgent`** is the LangGraph adapter that fills the port. It lives in `adapters/`, loads
  LangGraph inside its functions by literal names (`importlib.import_module`, as the ECAPA
  classifier loads torch), and is exported from the package root, which may import every layer. So
  the agent, voice and testing layers never import LangGraph, and the library works without it.
  Its signature is
  `TeamAgent(graph, *, speak="stream", speak_nodes=None, inputs=None, on_pause=None, config=None,
  timeout_s=90.0)`:
  - `speak="final"` speaks only the last AI message the run added to `messages`, whole. That suits
    a graph that writes a draft and then checks it.
  - `speak_nodes` names the steps whose model writes the answer. The default is `("model",)` for a
    `create_agent` agent, and every step of the root graph for a hand-built `StateGraph`.
  - `inputs(turn) -> dict` shapes a state of the team's own. The default is
    `{"messages": [{"role": "user", "content": words}]}`.
  - `on_pause` speaks a pause we cannot speak ourselves (see "Their questions").
  - `config` is merged into each run's config.
- **What is refused at start.** A graph without a `messages` channel must use `speak="stream"` and
  give `inputs`. Its restart always rolls back, and it gets no tool-call closing. `TeamAgent`
  refuses at declaration any other combination, and any object it cannot copy onto our
  checkpointer. That includes a hosted agent (`RemoteGraph`, a LangSmith deployment), which is not
  in this plan. A wrong object therefore fails at start, never during a call.
- **The public names.** `TeamTurn` is the heard `words` (joined on a restart), their `language`
  tag, the `call_id`, the verified `caller`'s fields, and `restarted`. The language is there for
  teams that want it; we never add it to their prompt. `PauseVoice` is `on_pause`'s answer. The
  three names are added to the root's `__all__` and to `ROOT_NAMES` (`tests/t2_agentic_voice/
  test_facades.py`).
- **Packaging (the owner's answer to open question 1).** LangGraph is never a dependency or an
  extra of the library: teams install `t2-agentic-voice` exactly as today, and `TeamAgent` uses
  whatever LangGraph the team already has. When a `TeamAgent` is made, it checks that LangGraph is
  installed and at least 1.2.16, and otherwise fails at once with one clear message ("TeamAgent
  needs langgraph 1.2.16 or newer; you have 1.2.9"). An `[[owners]]` row keeps LangGraph and
  langchain-core in `adapters/`. Our tests pin the cached versions in the root's `dev` group, and
  the example declares its own. ARCH-DEPS stays as it is.

#### One turn

1. **Start.** We make one copy of their graph per call on our own in-memory checkpointer
   (`graph.copy(update={"checkpointer": ...})`). Their object, their checkpointer and their
   threads are never touched; their `store` is kept. The turn's words go in as one user message on
   the call's thread. Before each run we note the checkpoint before the run. The call opens with
   our greeting, as today. The greeting is not written into their thread, so the guide tells teams
   that their agent's first message is the caller's first words.
2. **What is spoken.** We read `astream(..., stream_mode=["messages", "custom", "updates"],
   version="v2", subgraphs=True)`. The probes show each rule below on 1.2.22.
   - A piece of an AI message is spoken only when it comes from the root graph (`ns == ()`), from
     a speaking node, and has text. That leaves out tool-call pieces, tool results and the words of
     an agent used as a tool.
   - A whole AI message is spoken only when its metadata has `ls_model_type`, which means it came
     from a non-streaming model. A message a step returns, or a model tagged `nostream`, has no such
     mark and stays silent.
   - A piece marked `lc_internal_call` is never spoken. That is LangChain's own call, such as
     summarizing the history.
   - Text their model writes before a tool call ("let me check that") is spoken: it is theirs, and
     it fills the wait.
   - A custom event `{"say": "..."}` from any step or tool is spoken as its own line.
3. **Plain speech.** The text then goes through one set of rules, built on `agent/plain_speech.py`
   (`DotRuns`, `spoken`):
   - Out: markdown marks, list bullets, headings, table bars, code marks and emoji.
   - A link becomes its words, and a bare URL is dropped.
   - Curly quotes, long dashes, ellipses and odd spaces are made plain (NVIDIA's map).

   Next comes today's streaming clause splitter (`domain/text/clauses.py:117-147`).
4. **The voice of each clause.** A clause holding any Arabic letter gets the call's Arabic tag
   (`tag_of`, `agent/language.py:124-133`, gives `ar-SA` or `ar`). A clause with Latin letters and
   no Arabic letter gets `en` when the agent speaks English. A clause with neither keeps the last
   clause's tag. This follows D-139's rule that an English voice never reads Arabic letters, and
   it keeps a Latin product name inside an Arabic sentence in the Arabic voice.
5. **Late pieces are dropped.** Every piece carries its run's number, and a piece of a cancelled run
   is never spoken.
6. **The end of a run.** When the stream ends, we check for a pending pause, because a pause ends
   the stream quietly. Then comes `ReplyDone`. The run's last checkpoint becomes the next
   checkpoint before the run.

#### New words while their agent works: the restart

The session already cancels the reply and asks the brain again. The brain decides what reaches
their thread. It decides from its own records: whether its last run ended before `ReplyDone`, and
whether a `command` turn lies between that turn and the new one. It never relies on our `rolled_back`
or `cut` marks, because a waiting line that played turns a cancelled turn into `cut`. For the same
reason, a brain's view of the call leaves the waiting lines out of what was heard
(`HeardHistory(progress_heard=False)`, `voice/session/books.py:45`). Repairs happen at the start of
the next turn, never inside the cancel, which must finish within the scope's 0.1 s.

- **The cancel.** The run's number goes on the fence, then its task is cancelled. The next run
  waits for it to end, at most 1 s (`ABANDON_WAIT_S` on `plan-009-track-a`), so two runs never
  write one thread at once. A sync step or tool runs on in its worker thread. Whatever it saves
  later is dropped by the fence (`test_langgraph_fence.py`, `test_langgraph_rollback.py` on that
  branch).
- **No tool had finished in the cancelled run.** Their thread goes back to the checkpoint before
  the run, by a fork (`aupdate_state(..., None, as_node="__copy__")`). The next run gets the
  earlier words and the new words as one message. The probe saw a clean model input: the earlier
  turns, then the joined words, and nothing of the cancelled run.
- **A tool had finished.** A finished result counts only when it is in the saved thread, or in
  `aget_state().tasks[*].result`. With parallel tools, the snapshot's values show a result that
  new input would throw away. The next run's input is, in order:
  1. each finished result, sent again as it is;
  2. a result for each tool call that has none: "Stopped: the caller spoke before this returned.
     It may have run; check before running it again.";
  3. the new words.

  Their agent keeps the earlier words as its own message, so it still reads both turns. If this run
  is itself rolled back later, the joined input carries these closing results again.
- **A stop said alone came between.** The stopped words are not joined, and the same two rules
  decide what their thread keeps.
- **Their run had finished,** and the caller cut its answer while it played. The new words are an
  ordinary new turn, and the answer stays whole in their thread unless the owner chooses otherwise
  (open question 2).
- **What the caller hears while it waits.** Before the first waiting line, "hello?" restarts the
  run, and on a slow agent each one starts the wait again. After it, a one-word turn goes on
  without a restart, and so does a one-word correction ("Jeddah"). The guide tells teams that
  `interruptions.min_words=1` makes one word restart. W13 is the real fix. The owner chose W2
  first, with W13 "if we want to improve the voice experience later" (2026-12-01).

#### Waiting, the open line, the repeat, the end

- **Waiting lines** (brain only). The brain yields today's `ProgressDue`:
  - The first line has `after_s=2.5` and plays only when nothing was said. Our tool line waits
    2.6 s (`actions/tools.py:83`).
  - Each "still working" line is `after_s=0`, timed by the brain itself: 10 s after the last thing
    said, at most 3 times. So a long tool after a spoken "let me check" is not silent either.
  - The default wordings come from a validator that fills only the missing keys of a brain agent's
    languages. The presets stay unchanged.
    - "working": the owner's Agent Lab wordings («لحظة من فضلك.», «خلني أشوف.», «ثواني بس.»;
      «لحظة من فضلك.», «دعني أتحقق.», «ثوانٍ فقط.»; "One moment.", "Let me check.", "Just a
      second.").
    - "still" (new, PROPOSED): «لسّا أشيك لك، شكراً على صبرك.»; «ما زلت أتحقق، شكراً لانتظارك.»;
      "Still on it, thanks for waiting."
  - A team replaces the wordings with `Language(progress={"working": ..., "still": ...})`.
  - No model of ours runs in W2, so these lines are fixed. D-147's line written from context needs
    our model. Their model's own words, or a `{"say"}` line, are what a team uses for lines in
    context. Lines in context of ours come with W13, and the owner judges the fixed lines in the
    try.
- **The idle limit** waits while a brain's reply is pending or playing.
- **"Say that again"** said while the agent is silent, with no reply in progress, gets the
  session's own replay of what was heard (D-064). The brain's agent is not asked again. Said while
  their agent works, it is new words: two words or more restart, as above.
- **The early start** starts the brain on held words before the turn ends. It is off for a brain,
  because a guess run can call their tools before the caller has finished (open question 3).
- **The end of the call.** `Talking.end()` awaits the talker's `aclose()`, with a time limit on the
  call's clock. It cancels the live run, closes the fence and deletes the thread.

#### Their questions (pauses)

- A pause whose value is text, or a mapping with a text `question`, is spoken. The caller's next
  turn resumes it with `Command(resume=words)`.
- Any other pause goes to the team's `on_pause(value) -> PauseVoice(line, answer)`, where
  `answer(words)` gives the resume value. LangChain's HITL is one: its request lists the tool and
  its arguments. Whether the caller agreed is the team's rule. The example decides it with its own
  model, not a word list, and the guide labels it "the example team's own rule".
- A restart during a resumed run. If no tool finished in that run and none had finished beside the
  pause, we fork back to the paused checkpoint (`__copy__`) and send `Command(resume=joined
  words)`. Never stream from the paused checkpoint's own id: the probe showed it replays the
  earlier answer. If a tool had finished (the approved write ran), the finished-tool rule applies
  instead. The probe showed that the plain pause rule would run the approved write twice.
- When there is no way to speak the pause, a fixed line is said: "I can't finish that on this
  call." The pause is then closed the way a cancelled run is (each open call gets a result), so the
  next turn works. A stop said alone while a pause waits closes it the same way.

#### What stays theirs (the owner's ruling of 2026-12-01)

All of these are the team's, and we add no prompt, no yes rule, no number guard, no question limit
and no translation to their text:
- the language and register of the answer;
- its length, wording and numbers;
- whether and how a write is confirmed;
- whether a tool is safe to run twice. Our restart keeps a finished tool, but a sync tool cancelled
  half way still finishes;
- writing for the ear;
- keeping their agent from blocking: an async step must not make blocking calls, and slow sync
  work goes in a sync step or tool, which LangGraph runs on a thread.

During a call, their graph runs on our in-memory checkpointer, one thread per call, deleted at
hang-up. Their own checkpointer and threads are not read or written. Memory across calls goes
through their graph's `store`, which we keep, and the call's words are in our call report.
Continuing an existing thread is not in this plan. The guide's page says all this in one short
section, with the switches they have: `nostream`, `speak_nodes`, `speak="final"`, `on_pause` and
their HITL.

#### The seam for W13

- **What W2 leaves.** Each run is owned by its own task (`QueuedRun` on `plan-009-track-a`), apart
  from whoever reads its words. A cancel goes through one call, and the session can stop reading
  without stopping the run. W2 needs that for cancel-then-wait anyway.
- **What W13 adds.**
  - A session path where our talker answers the new turn while their run's words wait in their
    queue, then play.
  - A decision at the three places the session stops a reply today: `talking.py`'s answer,
    `overlap_acts`' stop and `interrupter`'s stop said alone.
  - LangGraph's `tasks` stream, for which step is working now.

  None of that is built here. The LangGraph backend needs no rebuild for it.

### Blocks, in order

- **Block 0, the base (one builder).**
  - **Packaging.** The root's `dev` group pins the cached langgraph 1.2.22, langchain-core 1.6.12
    and langchain 1.4.6, offline (open question 1). Also the `[[owners]]` row, and
    `-p no:langsmith_plugin` for pytest. `langchain-groq` 1.1.3 waits for the example in Block 4,
    which declares it in its own `pyproject.toml`.
  - **The brain's place in the library.** The brain port, `VoiceAgent.brain` and `VoiceAgent.talks`
    at the eight sites, and the brain branch in `chat_talkers` and `talker_factory`. Also: the
    optional chat model in `TextCall`, chosen agents with a brain, and the root's new names.
  - **The fake agent.** Ported from `plan-009-track-a` into the tests (`tests/t2_agentic_voice/`),
    since it imports LangChain and the library may not.
  - **Fact tests on the installed LangGraph,** from the probes: what a step names its pieces, the
    `ls_model_type` and `lc_internal_call` marks, the fork back, what a cancelled run leaves, a
    finished parallel result, and a quiet pause.
  - **Docs and decisions.** SECURITY.md gains a row for an agent run in our process. D-150 and D-151
    are written in the plan's approval commit, from this design, as D-148 and D-149 were. D-150
    makes a team's agent the brain: their words spoken as they are, a restart on new words, and
    their answer's language, numbers and writes theirs. It amends D-050's order and write rule, and
    invariant 1, for this mode. D-151 keeps LangGraph out of the library's dependencies: `TeamAgent`
    loads the team's own LangGraph by literal names in `adapters/` (its `[[owners]]` row) and checks
    its version when it is made; our tests pin it in the `dev` group.
- **Block 1, the brain in the call (track A).**
  - `agent/team_talker.py`: one turn, the restart's join rule, run numbers, `ReplyDone` and errors,
    the waiting lines and the 90 s watchdog.
  - The plain-speech rules and each clause's voice by its script.
  - The session's brain-only changes: the idle limit, the replay of a repeat, the early start off,
    the waiting lines left out of the brain's history, the default progress keys, and `aclose` at
    the call's end.
  - The async-function brain.
  - Tests on `TextCall` with a scripted brain.
- **Block 2, the LangGraph backend (track B, beside track A).**
  - Ported and trimmed from `plan-009-track-a`: `agent_run.py` (about 150 lines),
    `langgraph_fence.py` (136), `langgraph_threads.py` (about 50), `langgraph_stream.py` (about 120,
    with this plan's speaking rules), a one-pass drive (about 90) and the backend (about 120).
  - The restart's two thread rules with the finished-result handling, one thread per call, and
    `aclose`.
  - Tests from that branch, trimmed of the gate. Plus: two parallel tools with one finished at the
    cancel, and a node that keeps running past its cancel, whose late write the fence drops.
- **Block 3, their questions (after Blocks 1 and 2).**
  - Text pauses, `on_pause`, and closing a pause that cannot be spoken.
  - The restart during a resumed run, with the test: approve, the write runs, the caller speaks
    during the confirmation, and the write has still run once.
  - The heard-part change, only if open question 2 chooses it.
- **Block 4, the example, the guide and the try.**
  - **The example.** `examples/team-agent`, with its own `pyproject.toml` (`t2-agentic-voice[langgraph]`,
    `langchain`, `langchain-groq`), an `[[apps]]` row, its name in the app ban's `within` list, and
    its `src` in `poe types`. It is a help desk `create_agent` on gpt-oss-120b through
    `langchain-groq`. Its key comes from our settings loader and is never printed. It has three
    tools: a guide search that takes 6 s, a ticket status, and a ticket create behind its own HITL.
  - **The task.** `uv run poe team-agent` serves it on 127.0.0.1:7865 with the dev console, with a
    row in CLAUDE.md's task table.
  - **The guide page.**
  - **The owner's call,** with its call report read for the first-audio times.

Each block ends with `uv run poe check`, one light review of call-breaking issues only, and its
commit on `plan-014-integration` (worktree `.claude/worktrees/plan-014`). At most 4 builders run at
once.

### Tests instead of measurement runs

The owner asked to drop long evaluations. The behaviour is proved by tests on a fake model, each
named in its block:
- **What is spoken.**
  - The first sentence plays before the run ends.
  - A spoken preamble, and a tool result that is not spoken.
  - An internal step, a `nostream` model and LangChain's own summary call, all silent.
  - A non-streaming model, spoken once.
  - A markdown answer, and an answer mixing scripts.
- **The restart.**
  - While the model writes: the input is joined, and no unheard text stays in their thread.
  - After a finished tool: it is kept, not run again, and its open sibling call is closed.
  - A late write after the cancel, fenced.
  - A stop, then new words that are not joined.
  - A listening sound, with no restart.
  - "hello?" before the first waiting line restarts, and after it goes on.
- **Their questions.** A text pause; a HITL pause with and without `on_pause`; the approved write
  run once.
- **The rest.**
  - An error and a stall.
  - The waiting lines on time, including after a preamble.
  - The idle limit held.
  - The replay.
  - Hang-up clean-up.
  - The async-function brain.
  - A brain agent running the brain, not the echo.

Then one call by the owner.

## Tracks

After Block 0 merges, two builders work at once:
- **Track A (Block 1)** owns `agent/team_talker.py`, the plain-speech rules and the brain-only lines
  in `voice/session/`.
- **Track B (Block 2)** owns `adapters/team_agent.py`, `adapters/langgraph_*.py`,
  `adapters/agent_run.py` and their tests.

Then Block 3, then Block 4. The lead merges and runs the gate after each merge.

## The owner's decisions

- 2026-11-30: "my team want to use the package to easily integrate there Langsmith/Langraph agents
  (maybe other libraries too) and use our package as a way to add the voice experience to theirs.
  The integration should be simple, easy, reliable and stable."
- 2026-12-01: "Lets start with W2 (restart), with W13 in mind if we want to improve the voice
  experience later. Also I have found that Pipecat, Livekit, Openai and Nvidia (maybe others too)
  have their own implementations of integrating Langchain/Langraph agents to have voice, so we can
  learn from their work to speed up ours or generally benefit. Also I would like to ignore the
  priority of the yes rule, and the guard of no hallucinated number or even the language of their
  model since it's the Langchain/Langraph agent developer responsibility and we shouldn't get
  involved. Also due to time constraints, drop any time extensive evaluations with no real value."
- 2026-12-01, approving the plan: "I approve the plan, start implementing. small note: "I will turn
  off Ultracode for now, tell me to turn it on when we need parallel work to finish things faster
  while still high quality""
- 2026-12-01, on open question 1 (the question offered an optional extra, recommended, or
  waiting), the owner wrote: "Dev group only, no extra (my recommendation). Teams install
  t2-agentic-voice exactly as today. TeamAgent uses whatever LangGraph the team already has. When
  the call starts, it checks that LangGraph is installed and at least 1.2.16. If not, it fails
  right away with one clear message, such as "TeamAgent needs langgraph 1.2.16 or newer; you have
  X". This also makes D-151 smaller: we no longer need to teach our dependency check about
  extras." The check runs when a `TeamAgent` is made, at the app's start, before any call.
- 2026-12-01, on open question 3 (before Block 1): chose "Off for now (Recommended)": a team's
  agent starts only once the turn has ended.
- 2026-12-01, on building Blocks 1 and 2 at once: chose "Parallel, Ultracode on" (two builders
  in their own worktrees, then a merge, a review and the gate).
- 2026-12-01, on open question 2 (before Block 3): chose "Keep it whole (Recommended)": a finished
  answer the caller cut stays whole in their agent's memory; nothing is built for it.
- 2026-12-01, on Block 1's review fix that kept the question after "hold on" said alone while
  their agent works: chose "Drop it like a stop": a pause said alone breaks the join as a stop
  does, the plan as first written; the fix is taken out.
- 2026-12-02, on "hold on" said alone after their agent asked the caller something and waits
  (after Block 3): chose "Close it like a stop": the question is closed, the caller's next words
  go in as new words, and their agent asks again. As built; nothing changes.
- 2026-12-03, on the close try (call 2fjNgWN-YRQ_z7HN on the example): "I finished the call, as an
  exception since this is our example demo, we should fix its behavior. but I think it is good
  enough for now, if there won't be a better example using other team or public agents, we should
  then work on it. Other that that you can merge and move on to the next".

## Open questions (each asked when the work needs it, with its explanation)

1. **Installing LangGraph (before Block 0).** Answered on 2026-12-01: the `dev` group only, no
   extra ("The owner's decisions"). The extra's version range and the offline install from the uv
   cache were the question's recommendation; the cached pins stay for our tests.
2. **Their memory of a cut answer (before Block 3).** Say the caller cuts their finished answer
   while it plays.
   - **Keep it whole in their thread (recommended).** This is the owner's choice for the earlier
     team's-agent design ("Keep whole, count for now, we will see if we need to do something else
     later"). Nothing to build. The cost: their agent may later refer to a part the caller never
     heard ("as I said, the fee is ...").
   - **Shorten it to what was heard,** with a note that the caller stopped listening there. That
     is our own rule for our talker (D-064). The probe showed it works by replacing the message by
     its id. It is a little more code, and it rewrites their message in our spoken form.

   **Recommended:** keep it whole, and revisit if the owner hears the problem in a call. Answered
   on 2026-12-01: keep it whole ("The owner's decisions").
3. **The early start (before Block 1).**
   - **Off (recommended).** Each turn waits out the 600 ms hold before their run starts, but a guess
     on held words never calls their tools.
   - **On.** About 0.6 s sooner on every turn, but a guess run that the caller's next words cancel
     may already have called a tool.

   Holding their tools until the turn is confirmed, as Deepgram's `defer_until_eot` does, would
   make "on" safe; it is in "Not in this plan". **Recommended:** off now. Answered on 2026-12-01:
   off ("The owner's decisions").

## Not in this plan

- **Hosted agents** (`RemoteGraph`, a LangSmith deployment). They are refused at start with a clear
  line. If they come later, they need the server's own rollback (`multitask_strategy="rollback"`,
  `on_disconnect="cancel"`), because a local cancel does not stop the server's run.
- **Their agent on its own thread and event loop.** It would protect our audio from a team's step
  that blocks. But the checker found that a per-call loop breaks the async HTTP clients that a
  team's model shares across calls: the next call failed with "Event loop is closed", or Groq's SDK
  retried, adding about 0.5 s. The other projects run the agent on the call's loop, as we will. The
  guide tells teams not to block. If ever needed, it should be one loop shared by all calls,
  tested with a real HTTP client over two calls in a row.
- **W13.** Our talker answering while their run goes on, lines written from the context, and true
  status from the step working now.
- **A safe early start,** with tools held until the turn is confirmed.
- **Continuing an existing thread** of the team's (a caller's chat history).

## Debt rows this plan adds (written with the plan's commit)

- None at the approval. "Hello?" restarting a slow run before the first waiting line is W13's
  reason, not debt.
- At the close (2026-12-03): TD-173 (a brain's call gets the runtime's chat model as its overlap
  model, so its join warms a chat it never uses), TD-174 (the workspace's groq override for
  langchain-groq 1.1.3) and TD-175 (the fixed line for a pause that cannot be said is English
  only).

## The roadmap row

The plan's approval commit adds an M13 row linking `active/014-voice-for-a-teams-agent.md`, titled
"Voice for a team's own agent: their words, restarted on new words (W2)", in progress. "The next
phase, after M7" points to it. The team's-agent branches (`plan-009-integration` and its track
branches) stay until this plan closes, and their removal is offered then.

## Future improvements

Ordered by expected value, at the close (2026-12-03). The next approved plan takes the general
gaps of the 2026-12-02 study (writes repeated after a restart in nested agents, which text a
hand-built graph's run says, waiting lines for long runs, per-call hooks, a one-word answer over
their question, and speech rules for long numbers, bidi marks and links); they are not repeated
here.
1. **W13**: our talker answers "hello?" and "how long?" while their run goes on, from the call's
   context and the working step's status (the owner's named next step).
2. **The example as a demo.** The owner's exception at the close: our example's own behaviour is
   to be fixed if no team or public agent makes a better demo. In a call joined in Saudi Arabic,
   gpt-oss on the static prompt answered an English question in Arabic, answered with no guide
   ("you need an internet connection"), and once spoke a fragment of its own reasoning ("The
   answer is messy. Need to give ticket number properly."); its approval judge opened a ticket on
   "Make the new username MM User 123.". Their model's and prompt's behaviour (D-150), ours only
   because the example is ours.
3. **The dev page** tells the agent's captions from the caller's and shows each agent state, an
   Arabic caption right to left (a `data-speaker` and a `data-state` from t2v-client.js).
4. **The anyio backend imported at the start**, so the first warm request does not import it on
   the event loop (about 40 ms).
5. **A safe early start for a brain**, its tools held until the turn is confirmed (open question
   3, off).
6. **Hosted agents** (RemoteGraph, a LangSmith deployment), with the server's own rollback.
7. **Continuing a team's existing thread**, such as a caller's chat history.
8. **Their agent on one event loop shared by all calls**, only if a team's blocking step ever
   stalls the audio.

## Progress log

- 2026-12-01: drafted for the owner's approval; three checkers' findings folded in.
- 2026-12-01: approved by the owner; open question 1 answered (the `dev` group only, no extra);
  the approval commit holds this file, the roadmap's M13 row, and D-150 and D-151. Block 0
  starts on `plan-014-integration` (worktree `.claude/worktrees/plan-014`, from main 733f5e4a).
- 2026-12-01: Block 0 built by the lead.
  - **Packaging.** langgraph 1.2.22, langchain-core 1.6.12 and langchain 1.4.6 in the root's `dev`
    group, offline from the uv cache. The `[[owners]]` row (`langgraph`, `langchain_core`,
    `langchain` in `adapters/`) and ARCHITECTURE.md's adapters row. LangSmith's pytest plugin off.
  - **The brain port** (`domain/ports/brain.py`): `Brain`, `CallBrain`, `BrainCall`, the events
    `BrainText`, `BrainLine` and `BrainPause`, `BrainFunction`, `TeamTurn` and `PauseVoice`.
  - **The declaration.** `VoiceAgent.brain`, read by shape (`domain/brain_declaration.py`), alone
    with no instructions and no tools; a bare graph is refused, naming `TeamAgent(graph)`.
    `VoiceAgent.talks` now picks the talker at the five `mode_for` sites and in the chosen agents'
    checks.
  - **A first `TeamTalker`** (`agent/team_talker.py`), reached from `chat_talkers` and
    `talker_factory` with no chat model: the brain's text through the clause splitter, its lines
    and pauses said apart, `ReplyDone`, an error raised. An async function is a brain with no
    memory (`function_brain`). `TextCall` takes no chat model for a brain agent. Block 1 builds
    the rest on it.
  - **The public API.** `TeamTurn` and `PauseVoice` from the root, the brain's types from the
    `ports` facade. SECURITY.md's row for a team's agent run as a brain.
  - **Tests.** The declaration, a `TextCall` of a brain end to end, and the fake LangGraph agent
    in the tests (`tests/t2_agentic_voice/team_agent/fake_agent.py`, ported from
    `plan-009-track-a`, with a tool's wait and a model that does not stream). Nine fact tests on
    the installed LangGraph, each passing 5 times out of 5:
    - the stream's shape;
    - `ls_model_type` and `nostream`;
    - `lc_internal_call`;
    - the copy;
    - two cancels;
    - a finished parallel result;
    - the fork back;
    - a pause.
- 2026-12-01: Block 1 built on `plan-014-track-a`: the brain in the call.
  - **The talker** (`agent/team_talker.py`). The brain's run is read on a task of the reply's
    scope, so the reply can say a waiting line while it waits, and a cancel closes the run's
    stream there. Every reply ends with `ReplyDone`; a brain's error is raised, and so is
    `BrainTimeoutError` after the brain's `timeout_s` (90 s unless the brain object has its own)
    with nothing from it, its run cancelled. `aclose` closes the call's brain.
  - **The join rule** (`agent/team_turns.py`), from the talker's own records: the words of each
    turn whose run did not end join the next turn's `earlier`, oldest first, unless a `command`
    turn lies after the newest of them (`after_stop`, nothing joined). A run that ends, whole or
    failed or timed out, ends the chain.
  - **Waiting lines.** `working` with `after_s=2.5` at the start of each reply; `still` 10 s after
    the last clause, line or still line, at most 3 a reply, timed on the call's clock and never
    between the clauses of one piece. `domain/brain_lines.py` holds the library's wordings (the
    owner's Agent Lab ones for `working`, the plan's for `still`); `VoiceAgent` fills each key a
    brain agent's language lacks, the presets unchanged; `fixed_phrases` declares both keys for a
    brain agent.
  - **Plain speech** (`agent/markdown_speech.py`, `agent/team_speech.py`): `DotRuns`, then the
    markdown, link, URL, emoji and character rules, then the clause splitter, then `spoken`. Only
    the word not yet ended (or a link not yet whole) is held. Each clause is tagged by its script,
    an Arabic one with the caller's register as `ChatTalker` reads it.
  - **The session, brain only:** no early start (`Talking.held`); the idle limit holds while a
    brain's answer is in progress (`call_life.py`); a repeat request said while no reply is in
    progress gets the session's replay (`interrupter.py`); the brain's heard history leaves the
    waiting lines out (`books.py`); `Talking.end` awaits the talker's `aclose` at most 1 s on the
    call's clock, and `WatchedTalker` forwards it.
  - **Tests** on `TextCall` with a scripted brain on the virtual clock (`agent/brain_support.py`):
    the restart, a chain of two, a stop between, a listening sound, "hello?" before and after the
    first waiting line, the waiting lines' times, the timeout, an empty reply, a markdown answer, a
    mixed-script answer, the idle limit, the replay, the early start (on the session's fakes), the
    heard history and the close at hang-up. Each new test file passed 5 times out of 5.
  - Deviation: an English reply is cut in whole sentences, as the library's talker cuts one
    (D-077); Block 0's test of the function brain now expects whole sentences.
  - Deviation: a run counts as cancelled when its stream had not ended, rather than "before
    `ReplyDone`": a cancel while the last clauses of a run that ended are said joins nothing,
    since their agent's run is whole.
  - Deviation: a reply's first clause with no letter of either script takes the reply's tag (the
    turn's language, as the waiting lines and the session's notices use it), not the call's tag
    at join; the two differ only for a turn heard in another language than the call's.
  - Deviation: the session's replay leaves the progress lines out, and says the last reply heard
    beyond its waiting lines (`speaker.py`, `history.py`), so "say that again" never replays "One
    moment." first; only a brain's call has both the session's replay and progress lines.
  - Deviation: `team_talkers` takes the settings' `words` (from `chat_talkers`, `talker_factory`
    and `TextCall`), for the caller's register.
  - The still lines count from the reply's start plus 2.5 s, since the talker does not know when
    the caller's speech ended: a first still line comes up to the transcript's delay later than
    10 s after the working line.
  - Review fixes, each with a test that failed before it:
    - **The client's Stop** (the dev console's button) cancelled their agent's run, but the next
      turn still joined the stopped words, since it records no `command` turn. The session now
      tells a brain's talker (`Talking.stopped` calls the talker's `stopped`, which
      `WatchedTalker` forwards), and the join rule keeps the runs it cut from the next turn
      (`after_stop`), as a stop said alone does.
    - **A pause said alone** ("hold on", lahza) is a stop command, so it made the next turn
      `after_stop` with nothing joined, and their agent lost the question it stopped (Block 2
      rolls the thread back and sends the new words alone). Our own talker keeps that question.
      Now a command whose words only ask to pause (`asks_pause` in `domain/interruptions.py`:
      a wait word, no stop word nor a spelling Whisper writes for one) still stops the reply and
      the run, but does not break the chain: the stopped words join the next turn's. The words
      are every word the rule reads in the call, in each of the agent's languages
      (`rule_words`). The reviewer's other option, a pause that leaves the reply going, was not
      taken: "wait" would then no longer stop the agent while it speaks. For the owner to
      confirm in the try; reverting it is one line in `_stop_after`.
- 2026-12-01: Block 2 built on `plan-014-track-b`: the LangGraph backend, `TeamAgent`.
  - **`TeamAgent`** (`adapters/team_agent.py`), exported from the root. Made, it checks that
    LangGraph is installed and at least 1.2.16 (one line otherwise), refuses what it cannot copy
    onto our saver (a `RemoteGraph` among them), and refuses a graph with no `messages` that
    gives no `inputs` or speaks `final`. `speak_nodes` defaults to `model` for a `create_agent`
    agent, else every root step. The talker reads its `timeout_s`; `on_pause` is kept for
    Block 3.
  - **One call** (`adapters/langgraph_call.py`): a copy of their graph on a fenced in-memory saver,
    a fresh thread, the team's config merged with our thread and run tag. Each run is owned by
    its own task and read through a queue (`adapters/agent_run.py`, ported and trimmed of the
    asks and the resume); a cancel fences the run and cancels its task without waiting.
  - **What is said** (`adapters/langgraph_stream.py`, `langgraph_drive.py`): the rules of "One
    turn", step 2, and `{"say"}` as a line of its own. After the stream, a pending pause says
    `BrainPause(None)`.
  - **The restart** (`adapters/langgraph_threads.py`): at the next run's start, after at most 1 s
    for the old task, a run with no finished tool is forked back and its turns' words sent
    joined. With a finished tool, the thread is kept; each result that is only a pending write is
    sent again, each open call gets the "Stopped" result, then the new words. A pause is closed
    the same way. `aclose` cancels a live run and deletes the call's thread.
  - **Tests** (`tests/t2_agentic_voice/team_agent/`, 60 on fake models): the fence, the run
    handle, what is said, the restart (with no tool, after a finished tool, two parallel tools
    with one finished, a chained restart, a late sync tool fenced, a stop, a failure), a pause,
    `aclose`, the team's objects untouched, the checks at making, the root importing no
    LangGraph, and a `TextCall` of a `VoiceAgent` with a `TeamAgent` brain. Each file passed 5
    times in a row.
  - Deviation: a rollback sends `TeamTurn.text`, except after a stop said alone (the new words
    alone, as the port's `after_stop` says), and less the earlier turns the thread already keeps
    from a kept restart, which a chained restart would otherwise send twice.
  - Deviation: a run that failed is repaired at the next start as a cancelled one is, so a
    failure in a tool never leaves a call without a result in their thread.
  - Deviation: `inputs` gets a turn whose `words` are the words to send (joined on a rollback)
    and whose `earlier` is empty; on a graph with `messages`, a kept restart's closing results go
    before the messages it returns.
  - Deviation: a model call whose text ends with no space is followed by one, so two calls'
    words never run together ("Let me check thatYour ticket").
  - Review fix: a static interrupt (`interrupt_before` or `interrupt_after`, LangGraph's classic
    approval) is a pause too. It leaves no `state.interrupts`, only steps still due in
    `state.next`, so the run counted as clean: the caller heard the preamble, then silence, and
    the next turn's words went on top of a tool call with no result, which a real provider
    rejects on every later turn. A run that ends with steps still due now says
    `BrainPause(None)`, and the next turn gives each open call the "Stopped" result. Test:
    `test_a_static_interrupt_is_a_pause_and_the_next_turn_closes_it`, which failed before.
- 2026-12-01: Post-merge on `plan-014-post-a`: the owner's ruling on "hold on", `after_stop`
  after a run that ended, a listening sound before the first waiting line, and whole calls.
  - **"Hold on" said alone breaks the join as a stop does** (the owner's ruling). Block 1's
    review fix for a pause said alone is taken out: `asks_pause` in `domain/interruptions.py`,
    `rule_words` and the words the join rule and `team_talkers` carried, and their tests. A stop
    or a pause said alone between breaks the chain. The client's Stop fix stays.
  - **`after_stop` means a stop came since the last run's turn, whether or not that run ended**
    (`agent/team_turns.py`): a stop or a pause said alone after it, or the client's Stop since,
    but not the session's replay (the review fix below). Before, it was set only while a
    cancelled run was open. `earlier` stays empty when it is set. So a brain can close a question
    their agent still waits on after a stop.
  - **A listening sound never touches the run.** Before the first waiting line, a turn of only
    listening sounds ("uh huh", «اها») went to the kept reply's path and restarted their run. Now,
    for an agent with a brain under `two_step`, a turn said while a reply is in progress whose
    words are all the call's `backchannel` words is not answered: its fate is `went_on`, and the
    kept reply plays on with its run (`voice/session/interrupter.py`). Tests before and after the
    first waiting line, in English and Saudi Arabic; the two before it failed without the change.
  - **Whole calls** (`tests/t2_agentic_voice/team_agent/test_brain_calls.py`): a `TextCall` of a
    `VoiceAgent` with `TeamAgent` over `create_agent` on the fake agent, its model and tools
    waiting on the call's virtual clock. A restart while their model writes (the next model call
    reads only the joined words); a restart after a finished tool (the tool ran once, and the next
    model call reads the call, its result, then the new words); the client's Stop, and "hold on"
    said alone, then new words (sent alone); a listening sound before the first waiting line (one
    model call); waiting lines while a slow tool runs after their "let me check"; and a static
    interrupt (the fixed line, then the next turn answered, the write never run). The file passed
    5 times in a row.
  - Deviation: the listening-sound rule holds only under `two_step`, whose words it reads; under
    `drop` every turn said while the agent is silent is still answered. It records a `listening`
    line on the call's timeline and gives no `Interrupted`, since nothing of the reply had played.
  - Deviation: `tests/t2_agentic_voice/domain/test_whole_commands.py` is back as it was before
    `asks_pause`, its tests of it removed with it.
  - Review fix: **the session's replay is no stop.** A repeat request said while no reply is in
    progress is a command turn too, so "say that again" after their agent's question set
    `after_stop` on the caller's answer, and a brain that closes a waiting question at
    `after_stop` would have dropped the answer ("Shall I file it?", "say that again", "yes").
    The join rule now counts only a command turn with no reply: the session's replay has one
    (`agent/team_turns.py`). A chain still open at a replay was already broken by the stop that
    ended its reply. Tests: `test_the_sessions_replay_is_no_stop` and
    `test_an_answer_after_say_that_again_comes_after_no_stop`, which failed before.
- 2026-12-01: Block 3 built on `plan-014-block-3`: their questions, in the LangGraph backend.
  - **What is asked** (`adapters/langgraph_pause.py`). A pause whose value is text, or a mapping
    with a text `question`, says `BrainPause(line=that text)`. Any other goes to the team's
    `on_pause(value)`, and its `PauseVoice` says `line`; LangChain's approval step is one, its
    request batched or one call's `ToolApprovalRequest` per call. An `on_pause` that raises, or
    gives no `PauseVoice` with a line, is no way to say it, as is a static interrupt: then
    `BrainPause(None)`, as before.
  - **The answer** (`adapters/langgraph_call.py`). The caller's next turn resumes a pause it was
    asked: `Command(resume=words)`, or `answer(words)` for an `on_pause` one; what the resumed
    run says is said as usual. With no way to say it, after a stop said alone, or when the team's
    `answer` raises, the pause is closed as a cut run with finished steps is (each open call gets
    the "Stopped" result) and the words go as a new turn.
  - **A restart during a resumed run.** With a tool finished in it (an approved write ran), the
    finished-tool rule on the latest state: the thread kept, only the new words sent. With none,
    and none finished beside the pause when it started, a fork back to the paused checkpoint
    (`__copy__`) and the pause answered again with `TeamTurn.text`; never streamed from the
    paused checkpoint's own id. The run records the calls answered when it starts
    (`QueuedRun.answered`) and whether a result was then only a pending write (`beside`).
  - **The fence, proven at the call level.** Both fence tests now read everything the call's
    saver holds of its thread (`stored_text`: every checkpoint's values and every pending write,
    a deleted checkpoint's too). With `Fence.holds` turned off for the check, both fail (the
    swallowed step's "LATE answer." is a pending write on the deleted first checkpoint; the
    inner graph's "LATE result" is saved under the tool's namespace); with it on, both pass.
  - **Tests** (`tests/t2_agentic_voice/team_agent/`): `test_langgraph_pause.py` (a text pause and
    a `question` mapping, a stop between, the approval step through `on_pause`, approved and
    rejected, and without one, four `on_pause` that give no voice, an `answer` that raises,
    several pauses one at a time, a graph of its own state) and `test_langgraph_pause_restart.py`
    (approve, the write runs, the caller speaks during the confirmation, and the write has still
    run once, which fails under the plain pause rule; new words or a stop before the write
    finished; a text pause restarted before its tool finished; a tool finished beside the pause
    never run again; a failed resumed run), and a `TextCall` that hears the question and answers
    it. Each file with real time passed 5 times in a row.
  - Deviation: several pauses at once (two tools of one step, a per-call approval of two calls)
    are asked one at a time: the first is answered by its id (LangGraph refuses one value for
    several), and the others ask again as their agent goes on. A fork gives the pauses new ids,
    so a pause answered again after one goes by its value alone, to the first that asks.
  - Deviation: a cut resumed run that the caller's new words did not restart (`TeamTurn.earlier`
    empty: a failure, the watchdog, a stop) is forked back and its pause closed, never answered
    again, so a failed approved step is never retried.
  - Deviation: when a tool had finished beside the pause but none in the resumed run, the kept
    thread gets the turns' words joined, not the new words alone: the caller's answer never
    reached their thread.
  - Deviation: the team's `answer` raising closes the pause (logged by its type), so a broken
    rule never leaves every later turn failing on the same pause.
  - Deviation: on a graph with no `messages`, a pause is closed by sending its `inputs` on the
    thread as it is (any new input drops a pause, probed on 1.2.22), where Block 2 rolled the
    paused run back.
  - Deviation: a run abandoned before its reader got its pause is not noted as paused: the caller
    never heard the question, so the run is repaired as a cut one.
  - Deviation: the sync tool of the fence test now runs an inner graph with its own config after
    the cut, as an agent used as a tool does. LangGraph itself drops a cancelled sync tool's own
    result (it saves `CancelledError` instead), so only such a nested run writes late, and the
    test as Block 2 wrote it passed with the fence off.
  - Review fix: the team's `answer` ran on the call's loop. Block 4's example judges a "yes" with
    a blocking model request (up to its 5 s timeout), so every answer to the approval froze the
    process for that long: the caller's audio, a barge-in, a stop and every other call. The
    reviewer's probe showed a 0.80 s stall. `Asked.resume` is now async and runs the team's
    `answer` on a thread (`asyncio.to_thread`), and awaits it when it gives an awaitable (an
    async `answer`); the drive runs `on_pause` on a thread the same way. A cancel can now land
    while the answer works, before any run began, so after a pause read to its end the next
    answer gets the turns' words joined (`TeamTurn.text`): none of them reached their thread.
    Tests (`test_langgraph_pause_answer.py`, each failed before the fix, 5 runs in a row): a slow
    `answer` and a slow `on_pause` never stall the loop (0.61 s before, under 0.3 s now); the
    reply cut while the answer works lands at once, and `turn("make it urgent", "yes")` answers
    with "yes make it urgent", the write run once (with `turn.words` it got "make it urgent"); an
    async `answer` is awaited (before, its coroutine was the resume value and the run failed).
- 2026-12-01: Block 4's example and guide on `plan-014-block-4`: `examples/team-agent`, its
  task and its tests, and the guide's page for teams; the owner's call waits for Block 3.
  - **The example** (`team_agent_example`, a workspace member with its own `pyproject.toml`: the
    library, langgraph, langchain and langchain-groq, added offline from the uv cache). The
    team's part (`helpdesk.py`): a help desk built with `create_agent` on the chat model given,
    its prompt written for the ear (no markdown, short sentences, the caller's language, no
    second greeting), three tools (`search_guides`, 6 s through the sleep given;
    `ticket_status`; `create_ticket`, the one write, on a made-up desk in memory) and
    `HumanInTheLoopMiddleware(interrupt_on={"create_ticket": True})`, compiled with no
    checkpointer. Its `on_pause` (`approval.py`) says the pending ticket in plain words, in
    Arabic when its summary is written in Arabic letters, and its answer asks the example's own
    model whether the caller agreed: approve, else reject with the caller's words as the
    message, a judge that fails counting as no; labelled the example team's own rule (D-150).
    `app.py` plugs it in with `brain=TeamAgent(graph, on_pause=...)` in Saudi Arabic and
    English, on gpt-oss-120b at effort low through `ChatGroq`, its key from the library's
    settings and never logged; the judge is a second `ChatGroq` with a 5 s timeout and no
    retry. `uv run poe team-agent` serves it on 127.0.0.1:7865 with the dev page, from `.env`
    passed to the app's own loader (`server.py`), its folder under `<var_dir>/team-agent`.
    Wired as the minimal example is: an `[[apps]]` row, the app ban's `within`, `poe types`,
    mypy's path, coverage's source, the root's members, and a row in CLAUDE.md's task table.
  - **Tests** (`tests/team_agent_example/`, 28, offline on the fake chat model of
    `tests/t2_agentic_voice/team_agent/`): a `TextCall` says the graph's answer; the search
    waits 6 s through the sleep given and its result reaches the model; the ticket status by its
    number in any digits; the HITL pause carries `create_ticket`, and the hook's answer approves
    it (the write runs once) or rejects it with the caller's words; the judge's decisions, two
    tickets at once, an Arabic line, a failing judge, and pauses it leaves to the library; the
    runtime, the missing key, and the server's start; and `ChatGroq` on groq 1.7.0 through an
    httpx mock transport. Each file passed 5 times in a row.
  - **The guide** (`docs/guide/team-agents.md`, "Voice for your LangGraph agent", linked from
    the guide's index): the one line, the example, what the library does around their agent,
    what stays theirs, the switches, the versions tested and the floor, and what is not
    supported.
  - Deviation: langchain-groq 1.1.3, the only one in the uv cache, declares `groq<1.0.0`, and
    the library needs `groq>=1.7.0`, so the example could not be added as the block asked. The
    root's `[tool.uv]` now has `override-dependencies = ["groq>=1.7.0"]`: langchain-groq calls
    only groq's `Groq` and `AsyncGroq` chat completions, which 1.7.0 keeps, and a test runs
    `ChatGroq`'s stream and its whole answer on 1.7.0. The guide tells teams on uv to do the
    same. The other ways were a newer langchain-groq (a download) or langchain-openai over
    Groq's OpenAI-compatible address (a dependency the block did not allow); for the lead.
  - Deviation: the port's `PauseVoice.answer` is a plain function, so the example's judge is a
    blocking request on the call's loop, kept to 5 s with no retry; an awaitable answer in the
    port would remove the block. (Settled at the merge: Block 3's review fix runs `on_pause` and
    `answer` on a thread.)
  - Merge fixes, from Block 4's review: the guide says listening sounds never restart (post-a's
    rule); the judge is asked to reply in English whatever language the caller answered in, so
    an Arabic "yes" is not read as a refusal; the guide says the hooks run on a thread.
- 2026-12-02: The owner's try on plan-014-dev-page: the dev page styled. The owner's call on the
  team-agent example found the dev page (`<prefix>/dev`) a plain page with no style: black
  browser text and an empty "Card" heading.
  - **The style** (`api/static/dev.css`): the test console's look, its colours, type and
    spacing, light or dark as the browser is set; the call on the left and what the agent shows
    on the right, one column under 820 px. A header with the console's mark; the call's panel
    (what to do, the token and the language, Start in the accent colour, Hang up in red, push to
    talk with its Talk button filled while held, disabled buttons faded, the status, and the
    connection, the agent's state and the volume as chips, the agent's dot green while a call
    is on); the card (its title, its steps numbered on the side of each line's own direction,
    its rows with the best or chosen one bold and an unavailable one struck through, its source
    and links); the captions and the notices as rows; and an empty card, captions or notices as
    a quiet dashed placeholder (`:empty`), so an empty heading no longer looks broken. A system
    font stack that renders Arabic (the console's). No framework, web font, CDN, inline style or
    script.
  - **The page** (`dev.html`): every id, text and the client's structure kept; it links
    `dev.css` and gains wrappers with classes (the header, panels, the two columns, the chips)
    in place of the middle dots between the readouts.
  - **The router** serves the style at `GET <prefix>/dev.css`, mounted with the dev page and
    answering only where it does (`env` dev, a loopback client, 503 outside the lifespan), read
    from the static folder once, as `text/css; charset=utf-8` with the client script's headers
    (`nosniff`, `no-cache`). The dev page's policy gains `style-src 'self'` and nothing else.
  - **Tests**: the style's route and headers, kept once read, refused as the page is; the
    policy, directive by directive, the old one plus `style-src 'self'`, with no `unsafe-`, no
    other origin, no nonce or hash, and the page's own link reaching the style; the page has no
    inline script or style, and links the icon and `dev.css` alone; `dev.css` loads nothing
    (`@import`, `url(`) and styles only ids the page has; the wheel ships it. The guide's
    "The dev page" and the serving table say so.
  - **Looked at in the browser pane**, the example served on 7866: light and dark at desktop
    width, and 375 px wide in both (no sideways scroll); one call with a silent fake microphone:
    the Arabic greeting captioned, connected, listening with the dot green, hung up (its report:
    `connect_ms` 1342.8, the first call on that server). A card with Arabic and English steps,
    marked rows, a `[cut]` caption and a notice were put on the page by hand to see them. Fixed
    after looking: in dark, Start's white text on the light accent was hard to read, so text on
    the accent is now dark there; the call's column widened from 360 to 380 px.
  - Deviation: the agent's and the caller's captions look alike, and each state of the agent
    (thinking, listening, speaking) shows the same chip: the client writes a caption as
    "agent: ..." or "caller: ..." and the state as text alone, with no attribute a stylesheet
    can select, and `t2v-client.js` was not this branch's to change. A `data-speaker` on each
    caption and a `data-state` on the agent's output would let the style tell them apart; for
    the lead.
  - Deviation: an Arabic caption sits in a left-to-right line, since it starts with the English
    speaker label, so a long one wraps from the left; the same client change would fix it.
  - Deviation: `thinking` was not seen live: the silent microphone gives no turn.
- 2026-12-02: The owner's try on plan-014-warmup: the first call's connect. The owner's first
  call on a fresh `poe team-agent` connected 14.2 s after Start (`client.connect_ms`), a second
  call 2.6 s; Agent Lab's connect in 0.1 to 1.4 s on this laptop. The example left the library's
  warm-up group off (GP-18), which the flight app and Agent Lab turn on.
  - **Before**, measured from the worktree on 127.0.0.1:7867 with the silent fake mic: the first
    call 4455.8 ms, its offer answered in 4422 ms, of which `call_answered`'s steps were 153 ms
    (detectors 135.3, peer 12.6, pipeline 5.2): the rest was Pipecat's pipeline and aiortc's
    peer imported on the event loop. ICE and DTLS after the answer took 25 ms. The second call
    212.3 ms (its detectors made at the offer, 164.9 ms).
  - **The fix** (`server.py`'s `load`, `WARMUP`): `warmup.at_start`, `at_join` and
    `after_cancel` on, each unless the environment or the `.env` file sets it (by
    `model_fields_set`, as the flight app's `turned_on`). With a brain, `at_join`'s chat request
    goes to the library's chat model, set as the call's overlap model but read only under
    `ask_on_uncertain_overlaps` / `ask_on_unlisted_answers`, both off in the example: a free GET
    per cold join, warming nothing the call uses (never the team's model); `after_cancel`
    reopens only that adapter, which never streams in these calls. All three warm requests
    answered `warm`. Test:
    `test_the_warm_up_is_on_unless_the_environment_sets_it` (the three on; a key set in the
    environment or the file kept).
  - **After**, three fresh starts: the first call 1136.1, 224.0 and 255.8 ms; the second 53.9 and
    48.7 ms (`detectors_ms` 0.0, peer 7 to 8 ms). The start took about the same, 17.8 to 19.9 s
    from the lock to "running" (18.3 s before): the imports (3.0 to 5.0 s) now run there, in a
    thread.
  - **The 1136.1 ms call**: the answer took 114 ms, then the event loop stalled about 0.78 s as
    the warm requests began (the voice's and the chat's warm tasks, created just after the
    speech-to-text's, began 0.78 s after it), and ICE took 789 ms. A stack sampler on
    the next fresh start (a scratch launcher, not committed) found the event loop busy about
    110 ms in the 0.9 s after the offer, nothing longer than one step: the first HTTPS request
    of the process imports anyio's asyncio backend on the event loop (about 40 ms), aiortc's
    certificate (about 10 ms), and the warm requests' threads for name lookup. So the stall was
    most likely other work on the laptop slowing those imports; the brain's `for_call` (the
    graph's copy) is inside `pipeline_ms`, 10 to 21 ms on a first call, and is not the delay.
  - Deviation: no change to the brain path or the library: the measurement put no delay there.
    For the lead: the first warm request imports anyio's backend (`anyio._backends._asyncio`)
    on the event loop; `import_call_modules` could import it at the start too (a library change,
    not made). The owner's 14.2 s and 2.6 s were not reproduced on an idle laptop (4.5 s and
    0.2 s); the same imports on the event loop and the detectors made at each offer, on a laptop
    shared with other builders, most likely made the rest.
  - The guide's page for teams tells them to turn the warm-up on, with these numbers.
  - Open, for the lead (a library change the owner must approve, not made): `call_setup_of`
    sets `overlap_model` to the runtime's chat model whenever the talker runs, a brain's
    included, so `JoinWarmth` sends a chat warm request for an agent that never reads it.
    Setting it only when `agent.ask_on_uncertain_overlaps` or `agent.ask_on_unlisted_answers`
    would send none. Evidence: the owner's 10-turn report lists only `scribe_v3` and
    `eleven_v4_turbo` in its usage, and the first join here logged `call_warmed target=chat
    provider=groq ms=1443.0 outcome=warm`.
  - Review fixes: the guide, `server.py`'s docstring and this entry no longer say the library's
    chat model judges overlaps in the example's calls (it is read only under the two flags
    above, both off); the guide no longer cites the owner's 14.2 s, which was not reproduced
    (kept here, with its Deviation). Docs only, no behaviour change.
- 2026-12-02: The owner's second try on plan-014-profile: the example's language and turn
  settings. The owner's five calls of 2026-12-02 ran under the library's defaults but the
  warm-up: every turn was heard in the call's join language (`language_by` session, ar-SA, an
  English question included), and in HMadTi3_EItpaI0K turn 3, after three English questions,
  "Yes, please." got «خلني أشوف», an Arabic waiting line in an English exchange: "a wrong mix
  between the two languages". The flight app and Agent Lab turn on settings the example left off.
  - **The fix** (`server.py`'s `load`, `TURNED_ON`): besides the warm-up, each unless the
    environment or the `.env` file sets it (by `model_fields_set`, as before), at Agent Lab's
    values: `turns.smart_turn_threads` 2 and `turns.early_at_stop` (D-119, D-120),
    `session.progress_beat_ms` 100 (D-118) and `words.hold_reply_language`; `stt.live_language`
    stays at the library's session (the review fixes below). No library change.
  - **Each followed through a brain's call.** `smart_turn_threads`: Smart Turn's verdict alone.
    `early_at_stop`: the held speech-to-text request goes at the detector's stop, kept only when
    Smart Turn calls the turn finished; a brain call has a talker, so the bridge sends held
    requests, but `Talking.held` returns at once for a brain, and their run starts only in
    `answer`, at the turn's own transcript after its end. So it is not open question 3's early
    start (off by the owner): it never starts their run before the turn is judged finished and
    never stops one; it only makes the transcript ready sooner. `progress_beat_ms`: the working
    and still lines are `ProgressDue`s, played with `progress=True`, so the beat follows each.
    `hold_reply_language`: the session sets `TalkerTurn.hold_language` only when the call never
    moves (talking.py's `_turn`), as under session, and TeamTalker's `reply_language` reads it
    for the waiting lines' tag. None of them touches their words, their prompt or their run's
    input. Left out: `stt.live_language` detected (below), `session.early_over_reply` (for a
    brain `held` returns before it is read), the guard, `llm.*`, `interruptions.*`, `tts.*` and
    `session.model_progress_line`.
  - **Tests** (tests/team_agent_example/test_server_settings.py): each on unless set, at Agent
    Lab's values but its detected, the rest as the library has them; a value set in the
    environment and one in the file kept, the other key of the group still on; the owner's
    HMadTi3_EItpaI0K turns, each built as the session builds it: under the example's settings
    "Yes, please." after the three English questions gets the English working line and the last
    «إي نعم.» the Saudi one; under the library's defaults "Yes, please." gets the Arabic one the
    owner heard; under detected the last «إي نعم.» gets the English one. The warm-up test passes
    unchanged.
  - **The owner's `.env`**, read through `load` by a scratch script that prints only these
    settings: it sets none of them, and speech-to-text is ElevenLabs' Scribe with its streaming
    off. Served on 127.0.0.1:7867 from that `.env` (with detected still on, before the review):
    started in 18 s (`calls_warmed` `import_ms` 2032.8, `detectors_ms` 4465.7). The test console
    sends its pickers' choice with each call, and remembers a pick made in that browser: a pick
    remembered from before keeps its own language mode.
  - The guide's "The example" now lists the settings we recommend for a team's own server, each
    with its variable and why, the warm-up among them.
  - **Review fixes.** (1) `stt.live_language` detected taken out of `TURNED_ON`. The docstring,
    the guide and this entry said the hold rests beside detected and "the moved call does the
    same"; it does not. Under detected `now.moves` is true, so `_turn` sets no hold, and a short
    turn (under 1.2 s of voiced speech) is never detected: it is sent once naming the call's
    current language, and ElevenLabs' transcript takes the language named
    (`language=language or heard`). So after an English question had moved the call, the
    owner's «إي نعم.» approving the ticket (HMadTi3_EItpaI0K turn 6, 1.10 s of audio) would get
    an English line, go to Scribe named English, and reach their yes rule so; under session with
    the hold, all seven of that call's turns get the caller's language. Under session Scribe wrote
    each of the six English turns of the owner's five calls in English words. Detected also cost
    a second request on each long turn (p95 1.46 s against 1.10 s) and a second billing. The
    docstring, the guide and the test now say and pin this. (2) The guide's two code blocks
    outside "The example" (app.py's excerpt, the approval's `answer`) are back as they were.
  - Deviation: the brief asked for `stt.live_language` detected; it is left at session, for the
    reverse mix above. Under session `TeamTurn.language` is the call's tag for every turn, an
    English question's included (its waiting line is English by the script of its words), so
    anything that passes the turn's language to their agent's tools should carry the waiting
    line's tag (`reply_language`), not `TeamTurn.language`. Agent Lab's try 5 heard English turns
    as Arabic words under session; should a team's calls hear that, detected is the setting, at
    the cost above.
  - Deviation: the owner's-call test builds each turn as the session would and moves the call as
    the detecting request would (`CallLanguage.move`), rather than through a `TextCall`: a text
    call never detects, so under detected it would keep the join's Arabic, which a live call
    does not.
  - Deviation: no live call: the owner's next try judges it.

- 2026-12-02: The owner's second try on plan-014-wait-lines: what is said while their agent
  works. Five calls; the owner heard a waiting line right before the answer, and a wrong mix of
  the two languages. Every search turn: our stock line about 2.55 s after the caller stopped,
  about 6 s of silence, then "Let me look that up." and the steps (`ttfa_ms` about 8.5 s).
  - **The real stream, recorded first** (the example's ChatGroq gpt-oss-120b, the drive's exact
    arguments, a short search; scratch, not committed). A tool-calling model call gives 17 to 18
    empty pieces (its reasoning), one piece with the whole tool call, one with
    `finish_reason=tool_calls`, LangChain's empty `chunk_position="last"` piece, then the `model`
    step's `updates` part, all within 1 ms; its text pieces carry the space before them (" me").
    It wrote no text in the call that calls the tool in 20 of 20 runs (four questions, five runs
    each, English and Arabic): "Let me look that up." (or "دعني أتحقق.") is the first sentence of
    the answer call, written after the search. Fed through the reader and `TeamSpeech`, each
    clause came out as its sentence ended; no stage of ours held it. So the line the owner
    heard right before the answer is their model's own sentence, said when it was written.
  - **A model call's end** (`StreamReader`): a call that gave text ends at the first of its last
    piece, its whole message, its first tool call's piece, or its step's `updates` part, and its
    end is `BrainText(text="", ends=True)`; the talker then says what is pending at once
    (`TeamSpeech.close`), before a tool runs. Inside one model call nothing changes: English
    whole sentences, Arabic clauses. Before, a sentence with no full stop, or an English one
    ended by a comma or a colon, waited for the answer's first sentence and was said joined to
    it. Tests: a fake model that streams as the recorded ChatGroq stream (`groq_shaped`), its
    "Let me look that up" said 3 s into a 6 s search (it failed before the fix: the stock line
    alone); an English sentence with two commas still said whole; the reader's ends.
  - **The working line steps aside** (`TeamTalker`): it is due 2.5 s after the caller stopped
    speaking (`TalkerTurn.spoken_at`, the moment the session times a progress line from), and
    the talker gives it then only when their agent gave nothing by then (no text with a letter
    or a digit, no line, no pause), even when its first clause has not ended; the session says
    it at once unless a clause was asked of the voice. The still line is unchanged. Tests on the
    virtual clock: their words at 2.0 s, the sentence's end at 3.2 s, no line (before: "One
    moment." first); a line of theirs at 1.0 s, no line; only "\n- " by 2.5 s, the line said
    at 2.5 s and the still line 10 s after the answer's clause. Of these, the first fails
    without the change; the other two held before (the session already dropped the line once a
    line of theirs was asked, and said it when they gave nothing) and guard that they still do.
  - **A tool's own line in the caller's language**: each run's config holds the turn's language
    tag under `TeamAgent.LANGUAGE_KEY` (`"t2v_language"`) in its `configurable`, their own keys
    kept, never in their thread's messages. The tag is the one the turn is answered in, the one
    our own lines use (agent/language.py's `reply_language`: the script of its words, a language
    it asked for, or a short turn's held one), so `TeamTurn.language` now means that too; before
    the review it was the language the turn was heard in, which stays the call's join language
    while the session holds its speech-to-text language (ar-SA for the English turns of
    HMadTi3_EItpaI0K). Tests: a `create_agent` graph whose search reads it and writes its
    `{"say"}` line, said at once in the Arabic voice in an Arabic call, the stock line not said;
    in a call joined in Arabic, an English question gets the English line in the English voice
    (it failed before the review fix: the Arabic line); the run's config holds the tag and the
    team's own key.
  - **Their agent's time** (`llm_first_token_ms`, null for every brain turn before): the talker
    gives `ModelRequested(model="brain")` as a reply starts and `ModelReplied` with the time to
    their agent's first words (a text with a letter or a digit, a line or a pause), so the
    session records it as it records our talker's first token. Test: their line at 1.5 s, the
    turn's `llm_first_token_ms` 1500 to 1800 ms; none for a reply with no words.
  - **Measured with the real model and the real 6 s search** (three runs a question, through
    `TeamAgent`'s call brain and `TeamSpeech` fed as the talker feeds it; times from the run's
    start). Before (220a32f6): "How do I reset my password?" first words 7.44, 6.71, 6.77 s, the
    first clause given 7.46, 6.74, 6.78 s, the same clause the answer's first, the search ended
    6.79, 6.28, 6.37 s; "كيف أغير كلمة المرور؟" first words 6.69, 6.65, 7.05 s, first clause
    6.70, 6.66, 7.07 s, the search ended 6.35, 6.29, 6.69 s. After: English first words 7.02,
    6.73, 6.69 s, first clause 7.03, 6.74, 6.71 s, the search ended 6.66, 6.32, 6.27 s; Arabic
    first words 6.62, 6.70, 6.77 s, first clause 6.63, 6.72, 6.78 s, the search ended 6.27, 6.32,
    6.38 s. No clause was given before the search's end, before or after: their model writes
    none there. Their answer's first clause comes 0.35 to 0.67 s after the search ends, 10 to
    30 ms after their first words.
  - Deviation: the fix the brief expected (a sentence held in our pipeline) found nothing to
    fix on this example: the sentence is their model's, written after the search. The model
    call's end is still built, for models that write before a tool call; on the example, what
    can fill the 6 s is a tool's own line (the language key), which the example's
    `search_guides` does not write yet (the example is changed on its own branch; for the
    lead).
  - Deviation: the brain port gained a field, `BrainText.ends` (public through the ports
    facade, additive, False by default): the talker reads only brain events, and a line break
    in its place would not end an English sentence held at a comma or a colon.
  - Deviation: `TalkerTurn` gained `spoken_at` (core/conversation.py) and the session sets it
    (voice/session/talking.py, one line), outside this branch's files: the talker cannot time
    the working line from the moment the session uses without it. The library's own talker
    never reads it; when it is unknown, the brain's talker gives the line at the reply's start
    and the session times it, as before.
  - Deviation: the call's usage now has a `brain` row (one request a reply, no tokens), seen in
    the report and the test console's usage table: `ModelRequested` is how the session records
    a turn's first token, and it counts a request.
  - The language mix: turn 3 of HMadTi3_EItpaI0K ("Yes, please." after three English turns,
    our line in Arabic) is the call's join language, `words.hold_reply_language` being off in
    the example (changed on the example's own branch). Their model's English preamble in an
    Arabic call, and its Arabic answer to an English question, are their agent's (D-150).
  - The guide: "What is said" and "Waiting lines" reworded; a new part, "Your own waiting
    lines" (the sentence before a tool call, a tool's line with the language key as a sample
    from the test, the stock lines stepping aside, `llm_first_token_ms`).
  - The review's fixes: the language key, and `TeamTurn.language` with it, is the reply's tag,
    not the heard one (above; the port's, the call's and the adapter's docstrings and the
    guide's sentence on the key say so, with "an English question in a call that started in
    Arabic gives `en`"); the working line's tests say which two of them guard behaviour that
    already held.
  - Deviation: `TeamTurn.language` changed meaning (public, the package root exports it): from
    the language the turn was heard in to the one it is answered in. Its only reader in the
    library is the run's config; a team's `inputs` that read it get the caller's language of
    the turn, as our lines say it, which is what it was for.
- 2026-12-02: Merged plan-014-wait-lines and plan-014-profile into the integration branch. The
  profile branch, built beside the old meaning, said `TeamTurn.language` is the call's tag for
  every turn; the wait-lines branch made it the reply's tag (above). The example's docstring and
  the guide's hold bullet now say that `TeamTurn.language` and `TeamAgent.LANGUAGE_KEY` carry the
  turn's reply tag, the waiting line's. The two entries above keep what each branch found. The
  builder's step 0 corrects the cause given for the owner's "waiting line just before the
  answer": gpt-oss-120b on Groq writes no text in the model call that calls `search_guides` (20
  of 20 runs), so "Let me look that up" is the answer's first sentence, written after the 6 s
  search; our pipeline held nothing. The model-call end still serves models that do write a
  sentence first; on the example only a tool's own line (the stream writer) can fill the
  search's silence.
- 2026-12-02: The owner's word ("Yes, add it"): the example's `search_guides` says its own line
  as it starts, `SEARCHING` by the run's `TeamAgent.LANGUAGE_KEY` ("Let me check the guides.",
  «خلني أدور لك في الأدلة.», «سأبحث لك في الأدلة.»), through LangGraph's stream writer, and none
  outside a call (the key missing). The prompt no longer asks the model to say "Let me look that
  up" first; it says the search tells the caller it is looking. This is the example agent's own
  behaviour, changed on the owner's word because it is the demonstration of the dynamic line
  they picked ("their agent's words only"); the library is unchanged. Tests
  (tests/team_agent_example/test_helpdesk.py): the line in the caller's language before the
  answer, English, Saudi, and an English question in a call joined in Saudi; no line outside a
  call. The guide's sample is now the example's search.
  On the real model (2 runs a question, scratchpad measure): the line at 0.23 to 0.84 s from the
  run's start, the answer's steps right after the search with no "Let me look that up". The
  gate then failed once in the new test (an English question in a Saudi call still "pending"):
  `TextCall.advance` lets a fixed number of loop turns pass, and their LangGraph run takes real
  time too, so under the gate's load the answer missed it. The test now waits, the clock still,
  until both clauses are given, then moves the clock; 5 runs alone and 5 with 5 workers passed.
- 2026-12-02: The owner's third try (2 calls, aBY9pUOtBOG38z-3 and 7XQb0pN-LJ_CT07K): "it is
  not there yet": a poor mix of English and Arabic, a ticket confirmed twice; the owner thought
  `detected` would help, and wants the example good as a demo. What the calls showed:
  - Ours: two waiting lines back to back ("خلني أشوف. خلني أدور لك في الأدلة.", "Just a
    second." then their answer). Smart Turn judged two whole questions unfinished (p 0.086 on
    an Arabic one, 0.461 on an English one), so each turn closed 3.2 s after the speech; our
    working line, due 2.5 s after the speech, was given the moment their run started, 0.4 s
    before their own line. Fix: the line is due no sooner than `THEIR_TIME_S` (1.5 s) after
    their run started, the time it has when a turn closes at once (team_talker.py); two tests
    on a turn closed 3 s late (a 3 s detector stop), both failing on the old rule. And the
    owner's word: the example's `turns.smart_turn_stop_ms` 2000, in place of 3000.
  - Their agent's (fixed in the example, on the owner's word, for the demo): every
    wrong-language sentence was their model's (Arabic answers to English questions in the Saudi
    call, an English one to an Arabic question); every transcript was right under session and
    every line of ours was in the caller's language, so `detected`, which changes only what
    speech-to-text is told, was left out (the owner agreed: "Keep session"). The example's model
    now has the turn's language at the end of each model call's prompt (`ANSWER_IN`, LangChain's
    `dynamic_prompt`, from `TeamAgent.LANGUAGE_KEY`); its prompt no longer has it confirm a
    ticket itself (the approval step asks), and gives only what a guide says (it made up steps
    for a username and password rules). Replayed on the real model, 2 runs of the owner's turns
    and of an English-then-Arabic call: each answer in the turn's language, each ticket straight
    to the approval step, "no guide" with a ticket offered where none matched.
- 2026-12-02: The owner, on the per-turn language line: "if so I wouldn't advise it". The library
  never added one; the example's own code did (`dynamic_prompt`). Taken out: the example's
  prompt is static again, now "answer each turn in the language of the caller's latest words,
  even when earlier turns were in the other one". Replayed (2 runs): the English call, the
  English-then-Arabic call and the ticket requests as before, but in the call that began in
  Saudi Arabic gpt-oss answered the English question in Arabic both times, and made up the
  password rules again: their model's behaviour, left to the team (D-150). The run's
  `TeamAgent.LANGUAGE_KEY` stays, a fact a team's tools may read; nothing is put in their
  prompt or messages.
- 2026-12-03: Closed, at the owner's word on the close try ("good enough for now [...] you can
  merge and move on"). The final whole-plan review found nothing call-breaking: each criterion
  met, the plan's 209 tests passing at 5db80858, and the owner's calls showing them live
  (2026-12-02: hzQwJxxWbjl5PMGa, a restart during a search and a stop; HMadTi3_EItpaI0K and
  1Phr9rvPNIOaMW1g, the approval step asked once and the ticket opened; 2026-12-03:
  2fjNgWN-YRQ_z7HN, Saudi Arabic and English, a correction over the answer, the approval). In the
  last call a one-word "Yes." said over the agent's closing question was dropped (the next plan's
  one-word answers), and the example's own model and judge misbehaved (Future improvement 2).
  Close edits: main merged in (Agent Lab's voice pick); the guide's status; ARCHITECTURE.md's and
  CLAUDE.md's maps gain `examples/team-agent`; SECURITY.md's brain row names the reply language
  and `t2v_language`; D-150 completed with the rulings after the approval; TD-173 to TD-175; the
  Future improvements; the roadmap's M13 done. Plan 014's side branches and worktrees, and plan
  009's, are offered for removal.

## Decision log

- 2026-12-01: a restart rolls back only when no tool finished in the cancelled run. With a
  finished tool, its result is kept and only the new words are sent. Why: our restart must never
  make their agent run a tool twice, and a kept search result makes the restart faster.
- 2026-12-01: their model's text is spoken as it streams, the text before a tool call included,
  rather than holding each model call until it is known to have no tool call (the rule on
  `plan-009-track-a`). Why: holding it delays the first word of every plain answer by the time it
  takes to write the whole answer.
- 2026-12-01: their agent runs on the call's loop, not on a thread of its own. Why: a loop of its
  own per call breaks the async HTTP clients their model shares across calls. The checker's probe
  showed "Event loop is closed", or 0.5 s of retries.
- 2026-12-01: `TeamAgent` lives in `adapters/`, behind a brain port in `domain/`. Why: only the API
  layer may import adapters, and the factories, `TextCall` and `AudioCall` must reach a brain
  without importing LangGraph.
