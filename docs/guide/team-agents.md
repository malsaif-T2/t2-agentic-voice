# Voice for your LangGraph agent

You already have an agent: a LangChain `create_agent` agent or a compiled LangGraph `StateGraph`.
This page shows how to give it a voice with one line, what the library then does around it, and
what stays yours. Every switch of `TeamAgent`, and what each hook sees, is on
[team-agents-reference.md](team-agents-reference.md). The decisions are D-150 (a team's agent as
the call's brain), D-151 (LangGraph stays your dependency, never the library's) and D-152 to
D-156 (the same voice across the designs teams build).

**Status.** Built and tested on fake models. The owner tried the example help desk in live calls
(plan 014, closed 2026-12-03). Plan 015 made it hold for hand-built graphs, sub-agents, long
jobs, approvals and answers kept in state: those parts are tested on fake models and were run
through real public agents (the agent zoo, D-157); the owner's try of them comes next.

## Before you plug in

- **LangGraph 1.2.16 or newer.** `TeamAgent` checks it when it is made, and says so in one line
  otherwise. The library does not install LangGraph: you install your own. Our tests run on
  langgraph 1.2.22, langchain 1.4.6 and langchain-core 1.6.12; the zoo ran langgraph 1.2.25,
  langchain 1.5.2 and langchain-core 1.8.5.
- **Python 3.12**, as for the library ([is-this-for-you.md](is-this-for-you.md)).
- **The groq override (TD-174).** langchain-groq 1.1.3 declares groq below 1.0, while the library
  needs groq 1.7.0 or newer. langchain-groq calls only groq's chat completions, which 1.7.0
  keeps. So on uv, add `override-dependencies = ["groq>=1.7.0"]` to your root `pyproject.toml`'s
  `[tool.uv]`, as this repository does, until a newer langchain-groq allows groq 1.x.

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
in your agent. `TeamAgent` checks at once, when it is made, that LangGraph is new enough, that it
can copy your graph, and that its switches fit your graph: a wrong object or switch fails at
your app's start, never during a call. Serve the agent as any other ([serving.md](serving.md)).

A hand-built graph whose input takes `messages` needs no switch. One with no `messages`, or
whose state has them but its input schema does not (`StateGraph(State, input_schema=Input)`),
needs `inputs` to shape its input: LangGraph's start drops every key its input lacks, so our
default input would never reach it, and `TeamAgent` refuses such a graph without `inputs`.

For another library, `brain=` also takes an async function that gets the turn (`TeamTurn`) and
yields the text to say, as it comes, or a small brain of your own
([A job-style agent as a brain](team-agents-reference.md#a-job-style-agent-as-a-brain)).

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
  agent runs once over the caller's words, sent as one user message (or as your `inputs` shape
  them). It starts only once the turn has ended: the early start is off for a brain, so a guess
  never calls your tools.
- **What is said.** Your agent's replies, as your graph writes them. A `create_agent` agent
  streams: the first sentence plays before your agent has finished, and what its model writes
  before a tool call ("let me check that") is said as soon as that model call ends, before the
  tool runs. A hand-built graph says each reply a step adds to `messages`, whole, as the step
  ends. Never said: a tool call, a tool's result, a model inside a tool, LangChain's own model
  calls (such as a summary of the history), and a model output that is wholly JSON (a router's,
  a grader's). A model tagged `nostream` is silent only when your graph streams: in `"steps"`
  and `"final"`, every reply a step adds to `messages` is said, whatever its model's tag, so keep
  a router's or a grader's words out of `messages`. The three ways to speak, how to pick one, and
  where to keep drafts are in [What is said](team-agents-reference.md#what-is-said).
- **Plain speech, by rules only.** Markdown marks, list bullets, headings, table bars, code marks
  and emoji are taken out; a `<br>` (in a table's cell too) is a line break; a link becomes its
  words, and a bare URL is said as its site ("More at https://www.help.example.com/a?b=1." says
  "More at help.example.com."). The invisible marks that set a text's direction (bidi marks) are
  taken out first. Nothing else of your text changes: no prompt is added, no translation, no
  number guard. How digits are read is in "Numbers and facts" below.
- **The voice by script.** A sentence with an Arabic letter is said in the call's Arabic voice; a
  sentence in Latin letters only, in the English voice when your agent speaks English. A quoted
  Arabic run inside an English sentence, between «» or double quotes, is said in the Arabic
  voice: 'Press «إرسال» to send.' is said in three parts, English, Arabic, English. A Latin name
  inside an Arabic sentence stays in the Arabic voice.
- **Barge-in and stop.** The caller can speak over your agent at any moment: its voice is
  lowered at once, and a stop, or real words, stops it. A stop said alone ("stop", "wait",
  "hold on") cancels your agent's run, and the stopped words are never joined to the next turn's.
- **The restart.** When the caller says new words while your agent still works, its run is
  cancelled and started again. A stop, a failure and a run that timed out are repaired the same
  way, at the next run's start:
  - if nothing in the run wrote (no tool finished, at any depth, and no write you named in
    `writes` began), your agent's memory goes back to before that run, and the next run gets
    both turns' words as one message;
  - if something wrote, its result is kept and only the new words are sent, so the restart never
    runs a write twice. A tool call still without a result gets one: "Stopped: the caller spoke
    before this returned. It may have run; check before running it again.", with what finished
    inside it when the tool ran an agent of its own;
  - if the run had resumed a pause (the caller had answered your agent's question), the pause is
    closed, never answered a second time: your agent asks again if it still needs to.

  The details, and what you should do about writes, are in
  [Writes](team-agents-reference.md#writes). Before the first waiting line plays, any words but
  listening sounds ("uh huh") restart. After it, the two-step rule judges, as over any reply:
  one word ("hello?") goes on, two or more words, or a "no" first, restart.
- **Waiting lines.** When your agent gave nothing 2.5 s after the caller stopped speaking, and
  at least 1.5 s after its run started, a short line plays ("One moment."). Then, while your
  agent still works, a "still working" line comes 10 s after the last thing said, then after
  gaps of 20 s, 40 s and every 60 s, with no limit. The end of any step of your agent, at any
  depth, keeps its run alive, and the call does not end on its idle limit while your agent
  works.
- **Failures.** An error in your agent, or `timeout_s` (90 s) with no sign of its run at all,
  says the error notice, after its first words too, and the call goes on. A failed run is never
  retried. A run that ends well with nothing to say (its last step a write) is silent.
- **"Say that again"**, said while your agent is silent, replays what the caller heard without
  asking your agent again.
- **A cut answer.** When the caller cuts your agent's finished answer while it plays, the answer
  stays whole in your agent's memory.
- **Hang-up.** The run still going is cancelled and the call's memory is deleted; then your
  `on_end` runs, if you gave one.

## Your own waiting lines

The library's waiting lines are fixed words, said only to fill a silence (above). The 1.5 s
into the run keeps a turn that closed late from having "One moment." said just before your
agent's first words. Your agent can fill the wait with its own words instead; the library writes
none for it.

- **Your model's sentence before a tool call** ("Let me look that up.") is said as soon as that
  model call ends, before the tool runs, with or without a full stop, when your graph streams.
  Inside one model call nothing changes: English is said a whole sentence at a time. Some models
  write nothing in the call that calls a tool: gpt-oss-120b on Groq, in the example, wrote its
  sentence ("Let me look that up.") as its answer's first, after the search, in each of 20
  tries, so the caller hears it right before the steps. That is your model's choice; a tool's
  own line is the sure way, and the example's prompt now leaves the announcing to its search.
- **A tool's own line**, written as the tool starts with LangGraph's `get_stream_writer()`
  (`{"say": ...}`), is said at once, apart from the answer, in every way of speaking. Each run's
  config holds the turn's language under `TeamAgent.LANGUAGE_KEY` (`"t2v_language"`: `"ar-SA"`,
  `"ar"` or `"en"`), read with `get_config()`, so the tool can word its line in the caller's
  language, said in that language's voice. The example's search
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
- **Status lines** from `on_progress`: your own words for our next waiting slot, the working
  line's or a still line's, so a long job can say what it is doing in your words, at our pace
  ([Long runs](team-agents-reference.md#long-runs)).
- **The stock lines step aside.** Once any of your agent's words came (text with a letter or a
  digit, a line, a pause's question), "One moment." is not said, even while its first sentence
  is still being written. A still line still comes after 10 s of silence.
- **Your agent's time.** Each turn's `llm_first_token_ms`, the test console's "Model's first
  token", is when your agent's first words came, from the end of the caller's speech; `ttfa_ms`
  less it is the time to end the first sentence and voice it. The call's usage counts each run
  as one request of `brain`.

## Your agent's own question

When your agent asks the caller something, its question ends its reply: the reply's last
sentence, your agent's text or the line your `on_pause` gives for a pause (LangGraph's
`interrupt()`), ends with "?" or "؟"
([What your hooks see](team-agents-reference.md#what-your-hooks-see)). Put nothing after the
question: after "Shall I file it? Say yes or no.", a word said early is dropped, and the caller
has to say it again.
- **A one-word answer said early goes to your agent.** A word begun over the question's last
  clause, or in the 0.3 s after it, is held until the reply ends, then answered as the caller's
  next turn: «ايه», «لا», «تمام», "okay", "two", any word. There is no yes list: whether it
  agrees is your agent's rule. After a text question your agent gets it as a user message; after
  a pause, through your `PauseVoice.answer`. One word a reply is answered: a later held word
  takes an earlier one back («ايه» then «لا» answers «لا»), but a listening sound after a word
  keeps it. Our own voice heard back is never held. This holds under the default two-step rule.
- **A stop or a wait word closes the question.** "Stop", "hold on", "wait", and in a call with a
  brain «استنى» (and Whisper's «استنا»), «شوي» and «ثواني», stop your agent's reply wherever they
  are said over it. Said alone after its question, each closes that question, «شوي» ("a bit")
  alone too. A pause so closed gives each open tool call the "Stopped" result, and the caller's
  next words go as a new turn. In a longer turn they still stop the reply, and the caller's whole
  words reach your agent: «حجمه كبير شوي» said over it is one turn.
- **Your own value after "hold on".** Give `PauseVoice(line, answer, after_stop=...)`, and a
  pause your `on_pause` said is resumed once with `after_stop(words)`, built from the caller's
  next words after the stop, in place of being closed. That value is all your agent gets: if it
  should hear the caller's words, carry them in it, as in
  `{"approved": False, "text": words}`.
- **A pause we cannot say.** Your `on_pause` is asked first about every pause, a text question
  included. When it gives no voice, a pause whose value is text, or a mapping with a text
  `question`, is said as it is, and the caller's words resume it. Any other is closed after a
  fixed line in the reply's language: "I can't finish that on this call." in English, and the
  library's Saudi and MSA wordings. Give your own with
  `Language.saudi_arabic(..., progress={"cannot_say": ...})`.
- **One at a time.** When several pauses wait at once, the first is said and answered alone; the
  others ask again as your agent goes on.

## What stays yours

The library never decides these for your agent:
- **Language.** We never put a language instruction into your agent, as a rule: no prompt, no
  line, no translation (D-150). Tell your model in its own prompt to answer in the caller's
  language. Each turn's tag, the language the turn is answered in (read from its words, not the
  one it was heard in), is in `TeamTurn.language` and in each run's config, under
  `configurable` and the key `TeamAgent.LANGUAGE_KEY` (`"t2v_language"`), for your `inputs`,
  your hooks and your tools' own lines. Our own lines follow it: the working line and the fixed
  pause line in the turn's language, a still line in that of the last thing said.
- **Numbers and facts.** No guard checks your agent's numbers. How digits are read: in a call
  with a brain, a run of 5 digits or more is said digit by digit, as an ID, only when a cue says
  so ("ending in", «آخرها», «ينتهي ب»); when a name comes right before it ("number", "no.", "#",
  "id", or «رقم» with its usual prefixes and suffixes, at most one word between, then maybe "is",
  "was", «هو» or «هي» and a colon: "order number: 20261202", «رقم الطلب هو 20261202»), or
  "ticket" right before it ("Ticket 4820193 was created."); when a Latin letter or a hyphen is
  joined to it ("T-MOCK-20261202-0001", "INV20261202"); or when it starts with 0. Otherwise it
  is a number: "12000 units" is said "twelve thousand units". A glued range ("12000-15000") is
  read as two IDs, and a long ID with no cue as a number (TD-178): name the ID ("order number
  ..."), and write a range with "to".
- **Writes and their confirmation.** Ask before a write with LangChain's
  `HumanInTheLoopMiddleware` and say the step through `on_pause`. Whether the caller agreed is
  your rule: the library's yes rule does not apply to your agent. Name your writes in `writes`
  ([Writes](team-agents-reference.md#writes)).
- **Tools safe to run twice.** We never answer a pause twice, and never roll back after a write
  we saw or you named. But a write can still run again: one that begins at the very moment of
  the cut can be missed, and a sync step or tool cancelled half way runs on in its thread and
  may finish, while its update never reaches your agent's state (TD-176). Key each write outside
  the thread (an order id, the call's id and the request), so a second run finds the first.
- **Writing for the ear.** Short plain sentences, no lists or links, one or two steps at a time
  ([writing-for-voice.md](writing-for-voice.md)). The example's prompt is in
  [helpdesk.py](../../examples/team-agent/src/team_agent_example/helpdesk.py). An agent written
  for a screen needs a few changes
  ([A screen-first agent](team-agents-reference.md#a-screen-first-agent)).
- **No blocking calls in async steps.** Your agent runs on the call's event loop, so an async
  step or tool that blocks (a sync HTTP client, `time.sleep`) holds the caller's audio too. Put
  slow sync work in a sync step or tool, which LangGraph runs on a thread.
- **No second greeting.** The call opens with your `Language` greeting, which is not written in
  your agent's memory: your agent's first message is the caller's first words, so tell it not to
  greet again, or write that greeting into its memory with `on_start`
  ([Per-call setup](team-agents-reference.md#per-call-setup)).

**Memory.** Each call runs a copy of your graph on the library's own in-memory checkpointer, one
thread a call, deleted at hang-up. Your checkpointer and your threads are never read or written;
your graph's `store` is kept, for memory across calls. `on_start` may seed the call's thread.
Continuing an existing thread is not supported.

## Not supported

- A hosted agent (LangGraph's `RemoteGraph`, a LangSmith deployment): `TeamAgent` refuses it at
  start, since a local cancel does not stop a server's run.
- Continuing a thread of your own, such as a caller's chat history.
- Your agent on a thread or event loop of its own.
- A per-turn `config` or runtime `context`: each is one value for every run.
