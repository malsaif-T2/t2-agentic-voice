# Voice for your LangGraph agent

You already have an agent: a LangChain `create_agent` agent or a compiled LangGraph `StateGraph`.
This page shows how to give it a voice with one line, what the library then does around it, and
what stays yours. The decisions are D-150 (a team's agent as the call's brain) and D-151
(LangGraph stays your dependency, never the library's).

**Status.** Built, tested on fake models, and tried by the owner in live calls with the example
help desk (plan 014, closed 2026-12-03): your agent's words spoken as they come, the restart on
new words, its own questions (its pauses and `on_pause`), the waiting lines, and the clean-up at
hang-up.

## One line

Give your graph, unchanged, to `TeamAgent`, and that to your `VoiceAgent` as its `brain`. From
the example, [app.py](../../examples/team-agent/src/team_agent_example/app.py):

```python
    graph = build_helpdesk(model, desk=desk, sleep=sleep)
    return VoiceAgent(
        name="team-agent-helpdesk",
        languages=[
            Language.saudi_arabic(greeting=SAUDI_GREETING),
            Language.english(greeting=ENGLISH_GREETING),
        ],
        brain=TeamAgent(graph, on_pause=ticket_approval(model if judge is None else judge)),
    )
```

An agent with a brain declares no `instructions` and no `tools`: your prompt and your tools live
in your agent. `TeamAgent` checks at once, when it is made, that LangGraph is installed and at
least 1.2.16, and that it can copy your graph; a wrong object fails at your app's start, never
during a call. Serve the agent as any other ([serving.md](serving.md)).

For another library, `brain=` also takes an async function that gets the turn (`TeamTurn`) and
yields the text to say, as it comes.

## The example

[examples/team-agent](../../examples/team-agent/) is a help desk built with `create_agent` on
gpt-oss-120b through LangChain's `ChatGroq`, in Saudi Arabic and English:
- [helpdesk.py](../../examples/team-agent/src/team_agent_example/helpdesk.py) is the team's
  part: its prompt, three tools (a guides' search that takes 6 s and says its own line as it
  starts, a ticket's status, and `create_ticket`, its one write) and LangChain's
  `HumanInTheLoopMiddleware` before the write;
- [approval.py](../../examples/team-agent/src/team_agent_example/approval.py) speaks that
  approval step and decides, with the team's own model, whether the caller agreed;
- [app.py](../../examples/team-agent/src/team_agent_example/app.py) plugs it in, with the Groq
  key from the library's settings (`T2V_GROQ__API_KEY`).

Run it with `uv run poe team-agent`: it reads `.env`, serves on 127.0.0.1:7865 under `env` dev,
and its test console is at `http://127.0.0.1:7865/voice/dev`. Its tests run on a fake chat model
with no key ([test_helpdesk.py](../../tests/team_agent_example/test_helpdesk.py)), through the
same `TextCall` as any agent ([testing.md](testing.md)).

**The settings we recommend for your own server.** Each is off in the library by default; the
example's [server.py](../../examples/team-agent/src/team_agent_example/server.py) turns each on
unless the environment or the `.env` file sets it. None of them changes your agent's words or
its run: they decide when a turn ends, and our waiting lines.
- **The warm-up**: `T2V_WARMUP__AT_START=true`, `T2V_WARMUP__AT_JOIN=true` and
  `T2V_WARMUP__AFTER_CANCEL=true`. The start imports a call's modules and makes its speech
  detector and turn analyzer ahead, and each join opens the speech-to-text's and the voice's
  connections: the example's first call connected 4.5 s after Start without it, and 0.2 to
  1.1 s with it. The join's chat request and `after_cancel` touch only the library's own chat
  model, used only when your agent sets `ask_on_uncertain_overlaps` or
  `ask_on_unlisted_answers`; nothing warms your agent's own model.
- **Smart Turn on two threads**: `T2V_TURNS__SMART_TURN_THREADS=2`. Each pause is judged in
  about 40 ms, against 60 ms on one.
- **The transcript started as the caller stops**: `T2V_TURNS__EARLY_AT_STOP=true`. The turn's
  speech goes to speech-to-text about 0.23 s sooner, before Smart Turn's verdict, kept only when
  the turn is judged finished. Your agent still runs only once the turn has ended.
- **A shorter wait after an "unfinished"**: `T2V_TURNS__SMART_TURN_STOP_MS=2000`, the example's
  choice for its demo, in place of 3000. A pause Smart Turn judges unfinished ends the turn after
  2 s of silence; it judged some whole questions unfinished in our calls. The cost: a caller who
  pauses 2 s mid-thought is answered on half a turn. Leave it out to keep 3 s.
- **A short beat after a waiting line**: `T2V_SESSION__PROGRESS_BEAT_MS=100`. Your agent's words
  can follow 0.1 s after the line's speech ends, rather than 0.4 s or more.
- **A short turn keeps the caller's language**: `T2V_WORDS__HOLD_REPLY_LANGUAGE=true`. A turn of
  under 3 words in each script ("Yes, please.", «إي نعم») gets the waiting line in the caller's
  last plain language, so "Yes, please." after English questions in an Arabic call gets an
  English line. It acts only in a call whose language never moves, the library's
  `T2V_STT__LIVE_LANGUAGE=session`, which the example keeps. `detected` turns it off: an English
  question moves the call, and a short Arabic turn after it is sent to speech-to-text named
  English and gets an English line. Under `session`, an English question's waiting line is
  English by its words, and `TeamTurn.language` and `TeamAgent.LANGUAGE_KEY` carry that same tag.

## What the library does around your agent

- **Turns.** The caller's turn ends as for any agent ([concepts.md](concepts.md)), then your
  agent runs once over the caller's words, sent as one user message. It starts only once the
  turn has ended: the early start is off for a brain, so a guess never calls your tools.
- **What is said.** Only what your model writes as its answer, as it streams: the first sentence
  plays before your agent has finished. Never said: a tool call, a tool's result, a model inside
  a tool or a sub-graph, a model tagged `nostream`, and LangChain's own model calls (such as a
  summary of the history). What your model writes before a tool call ("let me check that") is
  said as soon as that model call ends, before the tool runs: it fills the wait
  ([Your own waiting lines](#your-own-waiting-lines)).
- **Plain speech, by rules only.** Markdown marks, list bullets, headings, table bars, code marks
  and emoji are taken out; a `<br>` (in a table's cell too) is a line break; a link becomes its
  words and a bare URL is dropped. Nothing else of your text changes: no prompt is added, no
  translation, no number guard.
- **The voice by script.** A sentence with an Arabic letter is said in the call's Arabic voice; a
  sentence in Latin letters only, in the English voice when your agent speaks English.
- **Barge-in and stop.** The caller can speak over your agent at any moment: its voice is
  lowered at once, and a stop, or real words, stops it. A stop said alone ("stop", "wait",
  "hold on") cancels your agent's run, and the stopped words are never joined to the next turn's.
- **The restart.** When the caller says new words while your agent still works, its run is
  cancelled and started again:
  - if none of its tools had finished, your agent's memory goes back to before that run, and the
    next run gets both turns' words as one message;
  - if a tool had finished, its result is kept and only the new words are sent, so the restart
    never runs a tool twice. A tool call still without a result gets one: "Stopped: the caller
    spoke before this returned. It may have run; check before running it again." When the tool
    runs an agent (a sub-agent, as deepagents' `task` does), a line follows with what finished
    inside it (`Finished inside it: book_table returned "Booked Al Nakheel at 8 pm for 2."`):
    every result of a tool you named in `writes`, then the newest, up to five in all, in their
    own words, each cut to 300 characters; then every other tool that finished, by name (`also
    finished: read_file (2), ls`), so your agent knows a write ran even when you named none.
    When a step of your graph is an agent of its own (langgraph-swarm's agents, or an agent
    inside a graph that is a step) and was cut after one of its tools finished, that agent's own
    tool calls and results are kept in your agent's memory. Both hold for what finished before a
    pause your agent asked, when the run that resumed it is cut. When your graph's input schema
    has no `messages` (`StateGraph(State, input_schema=Input)`), these results are written into
    its thread before the next run, as one of its root steps, and the next input is your
    `inputs` alone.

  Before the first waiting line plays, any words but listening sounds ("uh huh") restart. After
  it, the two-step rule judges, as over any reply: one word ("hello?") goes on, two or more
  words, or a "no" first, restart.
- **Waiting lines.** When your agent gave nothing 2.5 s after the caller stopped speaking, and
  at least 1.5 s after its run started, a short line plays ("One moment."); then, while your agent still works, a "still working" line
  10 s after the last thing said, at most three times. The call does not end on its idle limit
  while your agent works.
- **Failures.** An error in your agent, or 90 s with nothing from it, says the error notice and
  the call goes on. A failed run is never retried.
- **"Say that again"**, said while your agent is silent, replays what the caller heard without
  asking your agent again.
- **A cut answer.** When the caller cuts your agent's finished answer while it plays, the answer
  stays whole in your agent's memory.
- **Hang-up.** The run still going is cancelled and the call's memory is deleted.

## Your own waiting lines

The library's lines are fixed words, said only to fill a silence: "One moment." when your agent
gave nothing 2.5 s after the caller stopped speaking (and at least 1.5 s after its run started,
so a turn that closed late does not have the line said just before your agent's first words), and a "still working" line after each 10 s
of silence, at most three. Your agent can fill the wait with its own words instead; the library
writes none for it.

- **Your model's sentence before a tool call** ("Let me look that up.") is said as soon as that
  model call ends, before the tool runs, with or without a full stop. Inside one model call
  nothing changes: English is said a whole sentence at a time. Some models write nothing in the
  call that calls a tool: gpt-oss-120b on Groq, in the example, wrote its sentence ("Let me look
  that up.") as its answer's first, after the search, in each of 20 tries, so the caller hears it
  right before the steps. That is your model's choice; a tool's own line is the sure way, and
  the example's prompt now leaves the announcing to its search.
- **A tool's own line**, written as the tool starts with LangGraph's `get_stream_writer()`
  (`{"say": ...}`), is said at once, apart from the answer. Each run's config holds the turn's
  language under `TeamAgent.LANGUAGE_KEY` (`"t2v_language"`: `"ar-SA"`, `"ar"` or `"en"`), read
  with `get_config()`, so the tool can word its line in the caller's language, said in that
  language's voice. It is the language of the caller's words, the one the library's own lines
  use: an English question in a call that started in Arabic gives `"en"`. The example's search
  ([helpdesk.py](../../examples/team-agent/src/team_agent_example/helpdesk.py)) reads it
  with `get_config()["configurable"].get(TeamAgent.LANGUAGE_KEY, "")` (its `_language()`) and
  says `SEARCHING`, a line by language:

  ```python
  @tool
  async def search_guides(question: str) -> str:
      """Search the help desk's guides for how to do something: a password, the VPN, work
      email on a phone, a printer. Takes a few seconds."""
      line = SEARCHING.get(_language())
      if line is not None:
          get_stream_writer()({"say": line})
      await sleep(SEARCH_S)
  ```

  Outside a call the key is missing, so the tool writes no line and works as before in a chat or
  a test. The key is never written in your agent's messages.
- **The stock lines step aside.** Once any of your agent's words came (text with a letter or a
  digit, a line, a pause's question), "One moment." is not said, even while its first sentence
  is still being written. The "still working" line still comes after 10 s of silence.
- **Your agent's time.** Each turn's `llm_first_token_ms`, the test console's "Model's first
  token", is when your agent's first words came, from the end of the caller's speech; `ttfa_ms`
  less it is the time to end the first sentence and voice it. The call's usage counts each run
  as one request of `brain`.

## What stays yours

The library never decides these for your agent:
- **The answer's language and register.** Tell your model in its prompt to answer in the
  caller's language. `TeamTurn.language` holds the turn's language if your `inputs` want it.
  The library adds nothing to your prompt or messages.
- **Numbers and facts.** Your agent's numbers are said as written, with no guard.
- **Writes and their confirmation.** Ask before a write with LangChain's
  `HumanInTheLoopMiddleware` and say the step through `on_pause` (below). Whether the caller
  agreed is your rule: the library's yes rule does not apply to your agent.
- **Tools safe to run twice.** The restart keeps a finished tool's result, but a sync tool
  cancelled half way runs on in its thread and may finish. Make writes idempotent.
- **Writing for the ear.** Short plain sentences, no lists or links, one or two steps at a time
  ([writing-for-voice.md](writing-for-voice.md)). The example's prompt is in
  [helpdesk.py](../../examples/team-agent/src/team_agent_example/helpdesk.py).
- **No blocking calls in async steps.** Your agent runs on the call's event loop, so an async
  step or tool that blocks (a sync HTTP client, `time.sleep`) holds the caller's audio too. Put
  slow sync work in a sync step or tool, which LangGraph runs on a thread.
- **No second greeting.** The call opens with your `Language` greeting, which is not written in
  your agent's memory: your agent's first message is the caller's first words, so tell it not
  to greet again.

**Memory.** Each call runs a copy of your graph on the library's own in-memory checkpointer, one
thread a call, deleted at hang-up. Your checkpointer and your threads are never read or written;
your graph's `store` is kept, for memory across calls. Continuing an existing thread is not
supported.

## The switches you have

All are arguments of `TeamAgent(graph, ...)` unless said otherwise:
- **`nostream`**: tag a model whose words must stay silent (a router, a grader) with
  `model.with_config(tags=["nostream"])`.
- **`speak_nodes`**: the root steps whose model writes the answer. By default `model` for a
  `create_agent` agent, and every root step for a hand-built `StateGraph`.
- **`speak="final"`**: say only the last AI message each run adds, whole, for a graph that writes
  a draft and then checks it. It answers later, since nothing plays before the run ends.
- **`inputs`**: `inputs(turn)` returns your graph's input for a turn, for a state of your own;
  required for a graph with no `messages` channel. The default is
  `{"messages": [{"role": "user", "content": words}]}`.
- **`config`**: merged into each run's config; the library sets the thread itself.
- **A line of your own**: from any step or tool, `get_stream_writer()({"say": "..."})` says a
  line apart from the answer.
- **`on_pause`**: says a pause the library cannot say by itself. A pause whose value is text, or
  a mapping with a text `question`, is said as it is, and the caller's next words resume it.
  Any other, such as `HumanInTheLoopMiddleware`'s request, goes to `on_pause(value)`, which
  returns `PauseVoice(line, answer)`: `line` is said, and `answer(words)` turns the caller's
  heard words into the value your agent resumes with. Return None, or give no hook, and the
  library says "I can't finish that on this call." and closes the pause. `on_pause` and a plain
  `answer` run on a thread, so a model call in them never holds the caller's audio; an async
  `answer` is awaited. The call waits on the answer, so keep it quick. The example's
  [approval.py](../../examples/team-agent/src/team_agent_example/approval.py), the example
  team's own rule:

  ```python
          def answer(words: str) -> object:
              if agreed(judge, line, words):
                  return {"decisions": [{"type": "approve"} for _ in summaries]}
              return {"decisions": [{"type": "reject", "message": words} for _ in summaries]}
  ```

- **`timeout_s`**: how long a run may stay silent before the error notice (90 s).
- **The waiting lines' words**: `Language.saudi_arabic(greeting=..., progress={"working": ...,
  "still": ...})`, each a line or a list of lines said in turn.
- **One-word restarts**: `T2V_INTERRUPTIONS__MIN_WORDS=1` (`interruptions.min_words`) lets one
  word ("Jeddah") restart a run after the first waiting line, for every agent of the runtime.

## Versions

Tested on langgraph 1.2.22, langchain 1.4.6 and langchain-core 1.6.12. `TeamAgent` needs
langgraph 1.2.16 or newer, and says so in one line otherwise. The library does not install
LangGraph: you install your own.

langchain-groq 1.1.3 declares groq below 1.0, while the library needs groq 1.7.0 or newer.
langchain-groq calls only groq's chat completions, which 1.7.0 keeps, so under uv add
`override-dependencies = ["groq>=1.7.0"]` to your root `pyproject.toml`'s `[tool.uv]`, as this
repository does.

## Not supported

- A hosted agent (LangGraph's `RemoteGraph`, a LangSmith deployment): `TeamAgent` refuses it at
  start, since a local cancel does not stop a server's run.
- Continuing a thread of your own, such as a caller's chat history.
- Your agent on a thread or event loop of its own.
