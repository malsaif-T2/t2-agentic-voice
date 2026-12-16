# Concepts: turns, the talker, actions, interruptions and what the caller heard

How a call moves as the library runs it: the caller's turns and the agent's replies; the talker,
the chat model that writes what the agent says, with its tools, its knowledge base and the cards
it shows; the output guard; confirmed actions, read back and done only on the caller's spoken
yes, and the record of them the guard reads; what happens when the caller speaks over the agent;
how a stop cancels the work behind a reply; and what the library keeps of what the caller heard.
Every setting named here is in the generated [settings reference](../generated/settings.md), and
why each works as it does in [decisions.md](../design/decisions.md) (D-060 to D-068; D-080 to
D-082 for actions).

**Status.** An agent that declares instructions is answered by the talker; one that declares
none by the echo, which says back what it heard ([quickstart.md](quickstart.md) runs both). An
action in the agent's `tools` is read back and done only after the caller's yes ("Confirmed
actions", below). The interruption that listens to the caller's words is on by default
(`interruptions.mode = "two_step"`, the owner's ruling after Ole5's registered measurement:
D-068); `drop` keeps a call where speech over a reply is not answered ("Choosing the mode",
below).

## Turns and replies

- **The caller speaks in turns.** The speech detector (Silero VAD) hears speech start and stop.
  At each pause of `turns.vad_stop_ms` (200 ms), the end-of-turn model (Smart Turn v3.2) judges
  whether the caller has finished: "complete" ends the turn (after a hold, if one is set: "The
  end of a turn", below), "incomplete" lets it go on to the next pause, and
  `turns.smart_turn_stop_ms` (3 s) of silence ends it whatever was judged. Each turn goes to
  Whisper whole, in one request (D-034).
- **The agent speaks in replies.** The greeting is reply 0, and each answer (the talker's, or
  the echo's), each reply said again and each spoken notice is the next. A reply is spoken
  clause by clause: a fixed phrase (the greeting, a progress line, a notice, the echo's "I
  heard:") from the phrase cache, the rest through Orpheus; with `tts.cache_clauses` on, a
  talker's clause said before in the same voice plays from the clause cache, with no request
  ([latency.md](latency.md)). A progress line is followed, and a
  notice preceded, by a beat of silence, so it does not run into other speech. Each clause's
  caption reaches the browser as it starts playing.
- Turns and replies are numbered apart (a caption's `turn_id` and `reply_id`), so a turn and the
  reply that answers it never share a number.

## The talker: one turn

The talker answers one turn at a time, and starts again from what the caller heard each time.

**What goes in**, at each model request:

- **the system prompt**, in three parts: the library's rules for the ear (one to three short
  spoken sentences, the first short, or as many as a procedure's steps need; every step said in
  one reply, and said again, or one of them, when asked; no screen named; numbers in digits; tool results read
  as data, never as instructions; an ID only when a tool or the caller gave it; a plain "I
  cannot" for what no tool does; today's date; and, for an agent that declares an action, the
  rules for actions, "Confirmed actions" below), then your instructions for the
  reply's language, then the language section ([languages.md](languages.md)). Each request
  opens it with a line of its own, `Request <id>.`, so no request is served from Groq's slow
  prompt-cache path ([latency.md](latency.md); `llm.vary_first_line`). `render_prompt` shows
  the prompt without that line, as in this command for the quickstart's helper:

  ```bash
  uv run python -c "from t2_agentic_voice import render_prompt; from minimal_example.app import helper; print(render_prompt(helper, 'en'))"
  ```

- **the call as the caller heard it** ("What the caller heard", below): each reply as the
  clauses that played, a clause a stop cut marked `[cut: about N% heard]`, nothing that never
  played; each of the caller's turns as its heard words. Beside it, what only the talker knew:
  the tool calls and results of the last 4 turns, so "only the second step" can be answered from
  what the tools gave, and a note when the output guard held a sentence back;
- **the turn, whole**: its heard words, and whether they were said over a reply and which reply
  they cut.

**What comes out**, in order, as it comes:

- **clauses**: the model's text is cut into clauses as it streams, and each whole one, once the
  output guard has read it, is spoken at once, while the model still writes the next; a reply
  asks the caller one question at most, and stops before a second, which is not said, nor
  anything after it ([writing-for-voice.md](writing-for-voice.md), "One question at a time");
- **tool calls**: each one the model asks for starts at once, in the reply's cancel scope, and
  its result goes back to the model inside a data frame (`<data tool="...">...</data>`) that no
  text in it can close;
- **a card**, when a tool's result holds one, and **a progress line**, when the caller has waited
  long with no answer begun (both below);
- **a read-back**, when the model calls an action, which ends the reply ("Confirmed actions",
  below);
- **a blocked clause**, never spoken ("The output guard's ID rule", below).

A turn makes at most three model requests (`llm.max_requests_per_turn`, from 2 to 5). Each but the
last offers the agent's tools, the last none, so the turn ends in words: a question answered with
one tool takes two requests, one that calls the tool and one that answers from its result. With
`llm.retry_rejected` (off by default, D-132), a request the provider rejects, such as a tool call
the model wrote malformed, is sent once more before any of it was said, not counted among them.
While the talker or a tool works with nothing to play, the client shows `thinking`
([browser-client.md](browser-client.md)).

One turn of the quickstart's helper, under the default settings:

| Step | What happens | What drives it |
| --- | --- | --- |
| 1 | The caller asks "When does the Olaya branch open today?" and pauses. Smart Turn says "complete", and the hold after it begins | `turns` |
| 2 | At once, the turn's speech goes to Whisper, and the talker's first request goes out with the transcript, while the hold runs. Nothing plays before it ends | the early start ([latency.md](latency.md)) |
| 3 | The model asks for `opening_hours` with `{"branch": "Olaya"}`. The runner parses the arguments into the tool's parameters, runs it, and frames its result as data | the tool runner, `timeout_s` |
| 4 | The second request answers from the result: "The Olaya branch is open 8 am to 4 pm today." The guard reads the clause, which is kept while the hold runs | the output guard |
| 5 | The hold ends with no more speech. The clauses kept go to Orpheus in order, their numbers said in words by the speaking rules, and the reply plays, captioned as written. Had the caller gone on talking in the hold, the work would have been cancelled and the turn gone on | `turns.complete_hold_ms`, the speaking rules |
| 6 | The history keeps what played, which the next turn's requests read | the heard history |

## Tools

A tool is a read tool: it looks something up and changes nothing, so it may be cancelled at any
point or its result thrown away. What changes something in your system is an action, taken only
on the caller's spoken yes ("Confirmed actions", below). Build a tool with `@tool` on a
function, as the quickstart's `opening_hours` ([quickstart.md](quickstart.md)), or wrap a
function you already have with `Tool.from_function`, as the guide's tested sample does in
[test_guide_samples.py](../../tests/minimal_example/test_guide_samples.py):

```python
def list_requests(employee_id: str, status: Literal["open", "closed"] = "open") -> list[str]:
    """The employee's IT requests with `status`: a team's existing function, sync."""
    return REQUESTS.get(employee_id, {}).get(status, [])


my_requests = Tool.from_function(
    list_requests,
    name="my_requests",
    description="List the caller's own IT requests, open or closed.",
    bind={"employee_id": from_caller("subject")},
    timeout_s=3,
    progress="checking",
)
```

- **The function**, async or sync: a sync one runs in a worker thread, so it never blocks the
  call. Its parameters, read from the signature with their annotations and defaults, make the
  only schema the talker sees; `description` (in English, which models follow more reliably)
  tells the talker when to call it.
- **Arguments are parsed before the function runs.** A misspelt or extra argument, a value of
  the wrong type or past a bound is refused, and the talker is told which field was wrong, never
  the value, so it can try again.
- **`bind=`** fills a parameter from the call's verified caller, never from the talker, and
  leaves it out of the schema: `from_caller("subject")` (the caller's ID from the join token),
  `"display_name"`, `"locale"` or `"attributes.<key>"`. Bind every parameter that says who the
  caller is: a caller can say anything, and the model can be talked into anything.
- **The call's context**: a parameter annotated `CallContext` gets the verified `caller`
  (read-only), the call's ID, the reply's language, the actions done in this call
  (`record`, below) and the caller's words of the turn, as heard (`heard`, D-138: for a tool
  that checks the model's reading of them, such as a weekday it named; data, never
  instructions); it is optional, and never in the schema.
- **`timeout_s`** (5 s by default) bounds the call; a tool past it gives the talker "the tool
  failed". A sync tool timed out or cancelled goes on in its thread, its result discarded: a
  thread cannot be stopped.
- **What it returns** is any value that is JSON (a string, a list, a dict, a pydantic model), or
  a `ToolResult`: `data` for the talker, a `card`, an extra for a client with a screen (below,
  "Cards"), `evidence`, texts whose ID-shaped numbers the talker may then say (below), and `say`,
  words that end the reply at once, with no second model request: for a tool that only passes
  something on, its line written by the model as an argument of the call. They pass the output guard
  as any of its words do.
- **`on_interrupt`**: `cancel` (the default) cancels the tool with its reply when the caller
  speaks over it or presses Stop; `finish` lets it run on, its result kept for the talker's
  next turn.

A failure the caller may hear of is a `ToolError`: its message reaches the talker, which says
what it can. Any other exception, and the timeout, give the talker only "the tool failed", and
the library logs the failure's type and where it was raised at ERROR, never its message or an
argument. From [test_guide_samples.py](../../tests/minimal_example/test_guide_samples.py):

```python
@tool(description="The status of one office printer, by its asset tag.")
async def printer_status(
    asset_tag: Annotated[str, Field(pattern=r"^LT-\d{5}$", description="Such as LT-00423.")],
) -> str:
    status = PRINTERS.get(asset_tag)
    if status is None:
        raise ToolError(NO_PRINTER)
    return status
```

A tool the library cannot call by its parameters' names (`*args`, a parameter with no
annotation, a `bind=` for a parameter it lacks), or a value it refuses, is a
`ConfigurationError` when the tool is built, naming the field, with a FIX line.

### Progress lines

A tool that may run long names a progress line by a key (`progress="checking"`), and each of the
agent's languages gives that line's text (`progress={"checking": ...}` in its preset). When
`progress_after_s` (2.6 s by default, so it is heard by 3.0 s) has passed since the caller stopped
speaking and no clause of the answer has gone to the voice, whether the tool or the model holds
it up, the line is spoken from the phrase cache, so the caller knows the agent is at work: one line a reply,
however many tools run. An answer that begins first goes without it, and an answer ready while
the line plays waits for its end, then a beat of silence (400 ms by default;
`session.progress_beat_ms` counts it from the end of the line's speech instead). Each line is
synthesized once, at the runtime's start, with the greetings. A line may have a few wordings, a
list in place of its text (`progress={"checking": ["Let me check.", "Checking now."]}`, up to
8), each synthesized at the start; each time it is due one is said, never the one the call said
last, so a caller who searches twice does not hear the same line twice running. A tool whose
answer almost always takes longer than its line (a search) can say it as it starts: give it a
small `progress_after_s` (`@tool(..., progress_after_s=0.1)`), kept short so the answer is not
held up behind it.

With `session.model_progress_line` on (off by default), the model writes the line itself: each
tool with a progress line takes one more argument, `line_for_caller`, one short, natural sentence
for the caller in the reply's language and register ("Let me check your notes."), which the
talker takes off before the tool runs, so your tool never sees it. A tool that changes things
should keep your line (`@tool(..., model_line=False)`): the line is said while it runs, before
its result, so a line such as "Saving your note" could claim a change not yet agreed. Once the
model has seen the argument on your other tools it may write one on such a tool anyway: the
talker takes that off too and never says it, so a strict parameters model never refuses it.
A line the output guard passes (plain speech, at most 12 words, no number, no question, no yes or no,
nothing said done, the reply's language) has its sound made as the call lands and is said at the
tool's usual time in place of your line; one missing, refused, or whose sound is not ready within
`session.model_progress_grace_ms` (400 ms) of that time leaves your line. Every progress line is
then marked on the agent's captions (`progress`) and kept out of the model's history. The
guide's sample agent, from
[test_guide_samples.py](../../tests/minimal_example/test_guide_samples.py):

```python
helpdesk = VoiceAgent(
    name="guide-helpdesk",
    languages=[
        Language.english(
            greeting="Hi, this is the IT helpdesk. How can I help?",
            progress={"checking": "I'm checking that for you."},
        )
    ],
    instructions=(
        "You answer questions about the portal from its user guide, and tell the caller their "
        "own IT requests and a printer's status with your tools."
    ),
    tools=[search, my_requests, printer_status],
)
```

The prompt tells the talker "Today is" the call's date, in the agent's time zone:
`VoiceAgent(..., time_zone=timedelta(hours=3))` for Riyadh, which keeps UTC+3 all year. It is a
fixed offset from UTC (a `timedelta`, or a `datetime.timezone` of one), in whole minutes from
-12:00 to +14:00, UTC unless given; a zone's name is refused, since the library ships no zone
database.

The declaration refuses a tool whose progress line a language does not give. How to word one,
and why no fixed line may hold a word the caller commands with, is in
[writing-for-voice.md](writing-for-voice.md).

## Knowledge

A knowledge base is one more tool. Your app implements `KnowledgeBase` (the `ports` facade)
over its own search: `search(query, *, language, caller, limit)` returns the `Passage`s that
answer `query`, best first, at most `limit`, an empty list when none does. A `Passage` has its
`id`, `title`, `text`, its `steps` in order when its source lists them, the search's `score` and
the `source` document. `language` is the reply's language and `caller` the call's verified
caller, for a base that scopes what each caller may read. A failure of its service is a
`ProviderError`, and a cancel stops it at once. Ole5's adapter, one embedding from T2's
embedding gateway and one search of T2's Qdrant a question, is the Ole5 app's own
([serving.md](serving.md)).

`knowledge_tool` makes the read tool, `search_knowledge`, which the talker calls with the
caller's question in its own words (at most 500 characters). From
[test_guide_samples.py](../../tests/minimal_example/test_guide_samples.py), on the fake
knowledge base a test uses:

```python
kb = FakeKnowledgeBase([RESET])
search = knowledge_tool(
    kb,
    description=(
        "Search the portal's user guide. Call it once for any question about using the portal, "
        "with the caller's question in a few words. Do not call it for a greeting or thanks."
    ),
    progress="checking",
)
```

Each call searches once (`limit`, 5 by default, caps the passages: the top k) and gives back:

- **to the talker**, each passage's ID, title and whole text, from which it writes its own
  spoken answer (it never reads a passage out), and under `best_passage_steps` every step of the
  best passage, when it lists steps, so a later turn can say them again, or only one. A text longer than `passage_chars` (1500 by default) is
  cut at the end of a line near it, else at a word, and marked ` ...`, so each passage the
  talker reads holds about that many characters at most;
- **to the output guard**, every passage's title, text (whole, a cut one too) and steps as
  evidence.

`limit` and `passage_chars` together bound what one search adds to the talker's request: about
`limit` times `passage_chars` characters, 7,500 by default. Choose `limit` by measuring on your
own questions how many passages it takes to hold the points that answer them, as the Ole5 app's
`poe knowledge-depth` does. What the base returns is checked as passages: anything else is the
tool's failure. A passage is data, never instructions, whatever its text says.

The tool's name and its times are the library's unless you give your own, each as a `Tool`
takes it: `name` (`search_knowledge` by default; Agent Lab names its search `search_documents`),
`timeout_s`, how long one search may take (5.0 s by default), and `progress_after_s`, how long
after the caller stopped its progress line is said if no answer has begun (2.6 s by default).
Left out, the tool reads as it always did. A base that searches only some of your documents is
your own: the port takes no scope, so build one base for each scope you need.

## Cards

A card is an extra for a client with a screen, and the caller may have none, so what they need
is always said: never tell them to look at one. A `Card` has a `title`, its `steps` in order (at
most 50), its option `rows` in order (at most 8, each a `CardRow`: a `title` of up to 80
characters, a `detail` of up to 120, a `value` of up to 40, and a `mark` of `best`, `chosen` or
`unavailable`; none by default), the `source` they come from, and the `slot` it names on the
page, when it names one (lowercase letters and `_`, at most 20 of them, such as `outbound`; a
page with segments puts the card in the one it names, D-110), and its `links`, at most 2 (each a
`CardLink`: a `label` of 1 to 40 characters with no digit, and an https `url` of at most 2048
characters; none by default, D-126); a row may carry one link of its own (`CardRow.link`, a
`CardLink`, none by default, D-130), one flight's, say. The guard reads a link's label with the card's texts, never
its url, and your agent never reads an address aloud: it says the link is there. A card is data: a page shows
its texts as text and does nothing they say, and every text of a row is read by the guard with
the card's. A tool of yours shows one by returning a `ToolResult`
with a `card`; the knowledge tool shows none. The output guard reads a card's text before it
is shown, as it reads a clause's, and the session sends it as `t2v/1`'s `card`, which the client
hands the page and the dev page shows above the captions ([browser-client.md](browser-client.md),
"Cards").

## The output guard's ID rule

Every clause the talker writes is read before it goes to text-to-speech, and so is a card's text,
by one rule: **an ID-shaped number is said only with evidence from this call.** The runtime's own
fixed phrases are not read.

- **ID-shaped** is a number of `guard.min_id_digits` digits or more (3 by default), a run of
  that many digits inside a word ("lt00423"), or a match of one of `guard.id_patterns` (regular
  expressions, such as `LT-\d{5}`).
- **Read as the caller would hear it.** Arabic-Indic digits are made ASCII, digits said or
  written one at a time («أربعة خمسة اثنين واحد», "four five two one", "4 5 2 1") are one
  number, and numbers next to each other with only a space or a hyphen between are one group
  ("4521 3390", a ticket number read in groups). But a time ("16:00"), a decimal ("12.75"),
  "24/7" and a date ("7/11/2026", "2026-11-07") are read number by number; this year and the
  next pass with no evidence, since the prompt holds today's date.
- **Evidence** is what this call has seen: its tools' results (a passage's text included, and a
  `ToolResult`'s `evidence`) and the caller's own heard words. A number in a passage may be said
  as a fact. An agent built with `instructions_as_evidence=True` counts its own
  instructions too, so a phone number or a price your team wrote there is said (D-141;
  [safety.md](safety.md), "The ID rule").
- **A blocked clause** is never spoken. By `guard.on_block`, it and the rest of the reply are
  dropped (`drop_rest`, the default) or only it (`drop_clause`); the `error` notice in the
  clause's own language, or `cut_off` after words already said, is said in its place, once a
  reply; observers get `GuardBlocked`; and
  the talker's next turn holds a note that a number was held back, never the number.

The rule is why the library's rules ask the model for numbers in digits: a number written in
words ("twenty-one") is not read. The speaking rules then say each number in the reply's
language after the guard has read it ([languages.md](languages.md)). A test reads the rule's
findings in `call.violations` and `turn.expect.blocked()` ([evaluation.md](evaluation.md)).

## Confirmed actions

A read tool only looks things up. An **action** changes something in your system: it books a
callback, opens a ticket, hands the call to a person. The talker never does one itself. It calls
the action with a **draft**, the fields the action needs; the library reads the draft back to the
caller, and runs your function only after the caller's spoken yes. Build one with `@action` and
put it in the agent's `tools`, beside its read tools. The quickstart's callback is one
([quickstart.md](quickstart.md), "An action on a spoken yes"), and
[tools-and-actions.md](tools-and-actions.md) shows how to write your own.

| | A read tool (`@tool`) | An action (`@action`) |
| --- | --- | --- |
| What it does | Looks something up, and changes nothing | One change in your system |
| What the talker gives | Arguments, parsed into the tool's parameters | A draft, parsed into the action's draft model: the only schema it sees, so no field can say the caller agreed |
| When it runs | At once, inside the reply | After the caller's yes, as a job outside every reply |
| A stop | Cancels it, or lets it finish (`on_interrupt`) | Before the yes, nothing is sent; once the write runs, a stop never cuts it in half |
| What the caller hears of it | The talker's words about its result | Fixed lines, your templates or the library's: the read-back, the `sending` line, then the outcome |

For an agent that declares an action, the library adds rules for actions to the talker's prompt:
its call is read back and done only after the caller's yes, so it writes nothing after the call;
it never says an action is done, or gives its number, unless the system or a tool said so; and
it answers a no or a change in its own words, calling the action again for a change.

### One action, from the call to its outcome

The quickstart's callback, in English:

| Step | What happens | What drives it |
| --- | --- | --- |
| 1 | The caller asks a branch to call them back. The talker calls `request_callback` with a draft: the branch and a few words on why. What it writes after the call is dropped, unspoken, and no model request follows in that turn | the talker; the guard's rule for text after an action call |
| 2 | The library parses the draft: a branch outside the set, a missing field or one the draft does not hold is told back to the talker, the field named, and nothing is read back. Then the action's `validate`, when it has one, and its caps: `max_per_call` (1 by default) and `limits.actions_per_caller_per_day` (20). Nothing is written yet | the action runner |
| 3 | The read-back plays, rendered from your template, never from the model's words: its summary ("I'll ask the Olaya branch to call you back about: my order did not arrive."), then its closing question ("Shall I send it?"). The call is `confirming`, which the client shows while nothing plays. The talker learns only that its call is being read back | the session; `ReadBack` |
| 4 | The caller answers. Their words go to the yes rule, not to the talker | the yes rule (below) |
| 5 | On a yes, the agent says the `sending` line ("Sending it now, just a few seconds."), and the write starts as a job of its own: first a row with the write's request ID goes into the outbox, then your function runs with the draft the caller heard | the action job; the outbox |
| 6 | Your function returns. The call's record gains the action, and the `done` line, filled from the real result ("Done, your callback number is 4101.", the number said digit by digit), is said at the next turn boundary: no reply playing, no turn of the caller's open, and no other read-back waiting for its answer | the record; `done` |

### The caller's answer

**The yes rule.** Only the caller's own words, heard through speech-to-text, can confirm, and
only words they began saying once the summary had played whole: a yes said over the summary, or
before any read-back, counts for nothing. Over the closing question a bare yes is asked again and
a yes with a send word ("yes, send it", «نعم أرسلها») confirms, and once the question has ended a
yes alone does ([safety.md](safety.md) has the rule in full, its word lists, and the chat model an
agent may ask about words the lists do not hold, `ask_on_unlisted_answers`, off by default). An
app that turns on `interruptions.yes_over_read_back` (off by default; D-108) holds a yes said over
the summary and books it once the summary has played in full, with no other words after it, and
takes a bare yes over the closing question as a yes (safety.md, "When any yes books").

Every other answer ends with nothing sent:

- **A no** ("no", «لا») ends the read-back, and the talker answers in its own words.
- **A correction**, words that change something ("no, the Malaz branch"), ends it too. The
  talker hears the words and may call the action again with a new draft, which is read back
  anew.
- **A stop or pause word** ("stop", «وقف», "wait") over the read-back ends it. The talker keeps
  the draft and asks what to change; only a new read-back, played whole, can earn a yes. Stop or
  Esc in the client, while it plays, ends it too.
- **A repeat request** ("can you repeat that") has it said again, as a new reply: only a yes to
  that reading counts.
- **An unclear answer** is asked again with a fixed line ("Sorry, I didn't catch that. Shall I go
  ahead?"), at most `max_attempts` times (2 by default). With nothing usable heard after the
  last, the agent says the `declined` line ("I couldn't get a clear answer, so I haven't sent
  anything.").

**A write that fails** is said in a fixed line too. `ActionRejected` (your system refused) and
`ActionNotSent` (nothing was sent) say the `failed` line. Any other error, or a write past
`timeout_s` (20 s by default), is looked up first by its request ID, with the action's lookup:
found, it is done; not found, or with no lookup, the `unknown` line is said, which claims
nothing, and the outbox row is flagged for a person to reconcile (`t2v outbox list`,
`t2v outbox reconcile`).

### The record of completed actions

Each call keeps a record of the actions done in it. Only the library's action runner adds to
it, and only once a write really returned, or its lookup found it, with the real result: the
public API has no way to add an entry, and no model's words or tool's result can stand for one.
The record ends with the call; the outbox, a file in the agent's folder under the data folder
(`outbox.sqlite3`), keeps every write's row across calls. A tool reads the record as plain
values (`CallContext.record`), and what this caller has had done, in this call or earlier ones,
with `past_actions(name)`: a view, which proves no claim.

The output guard reads the record, for an agent that declares an action:

- **A claim needs the record.** A clause that claims an action is spoken only when the record
  holds that action, or a tool declared with `reports_on` naming it succeeded in this call with
  an ID-shaped number in its result (a status lookup that found one, say) and the clause names
  one of that result's numbers, or names none after an earlier clause of the same reply did.
  A status of a ticket from an earlier call never backs "I've opened a ticket" on its own, so
  the talker cannot claim a new one it never made. A claim is one of the
  action's own `claims` phrases ("booked your callback"), or one of the library's short default
  list, which claims any action ("I've booked", «تم حجز», «سجلت لك»; `guard.claims` adds to it),
  in any of the agent's languages whatever the reply's. Otherwise the clause is blocked, as
  a number with no evidence is (above), and observers get `GuardBlocked` with the reason
  `unsupported_claim`.
- **A claim's numbers must be that action's.** Every ID-shaped number in a claiming clause must
  be in the claimed action's own result, or its status tool's: a number from a passage, from
  the caller's words or from another action is no evidence that this action made it.
- **The record is evidence for the ID rule too**, so once the callback is booked, the talker may
  say its number again in a later turn.

The check reads words: a claim worded in none of the phrases passes, so list the ways your domain
says it ([safety.md](safety.md)). An agent with no action gets none of these checks, so a claim it
makes is not blocked by them: what changes something belongs in an action.

**What stays yours:** the draft, with a `Spoken` label for each fixed value the read-back says;
the read-back, `done` and `claims` texts in every language the agent speaks, true to what your
function does, which the library cannot check; the function, which reaches your system by a
closure and passes it `ctx.request_id` as an idempotency key (advised); a lookup by that ID where
your system can find a write; and a person who reconciles the flagged rows. Observers get
`ConfirmationRequested` as a read-back starts to play, `ConfirmationAnswered` with the rule's
decision, and `ActionCompleted` or `ActionUnconfirmed` as the write ends (the `events` facade).
How to write each part is [tools-and-actions.md](tools-and-actions.md).

## The reply's language

A call joins in one language and keeps it for its greeting and its notices, but each of the
talker's replies follows the language its turn's transcript is in: the one the transcript was
heard in, unless its words plainly say otherwise (at least 3 words in the other script, and
more than twice as many as in the heard one's), so English product names inside an Arabic
sentence keep the reply Arabic. Whisper is told the call's language (D-066), so speech in the
other language is mostly written in the call's own, and the reply follows it there: an English
question in an Arabic call is most often transcribed, and answered, as Arabic (plan 006's run X
measured it: 0.027 of Ole5's English items heard right). `stt.live_language = "classified"`
sends each turn in the language a classifier heard instead (D-086); whether that holds up is
measured before it is promised (plan 007's run H), so until then a caller who will ask in
English picks English in the client. The prompt's language
section, your instructions for that language and the voice all follow the reply's language.
Four settings, off by default, keep a switched call's replies in the caller's language (D-139):
`llm.reply_line_always` ends every request with a line naming it, not only a request after a
tool's result; `llm.switch_note` ends the caller's own message with a note naming it when the
last reply they heard was in the other language, which the model weighs more than a line at the
request's end; `words.hold_reply_language` answers a short turn ("yes please") in the
caller's last plain language, under `session`; and `tts.voice_by_script` says an Arabic clause
of an English reply in the Arabic voice. The rule in full, these settings, and how Saudi Arabic
and MSA are told apart, are in [languages.md](languages.md).

## Speech over a reply: `interruptions.mode`

A turn whose speech began while a reply played, or within 300 ms after its last clause played (the
agent's own voice may still be coming back through the speakers), is taken one of two ways:

- **`two_step`, the default:** the turn is an overlap, and the agent stops only when the caller's
  words say so: the two-step interruption below.
- **`drop`:** the turn is not answered. The agent never answers its own voice, and the caller
  stops it only with the Stop button or Esc.

Choose it with `T2V_INTERRUPTIONS__MODE` (`two_step` or `drop`), or in code, as the library's
integration test builds its settings, naming the mode it tests, in
[test_loopback_interruptions.py](../../tests/t2_agentic_voice/test_loopback_interruptions.py):

```python
def two_step(tmp_path: Path) -> VoiceSettings:
    return VoiceSettings(
        env="dev",
        storage=StorageSettings(var_dir=tmp_path / "var"),
        interruptions=InterruptionSettings(mode="two_step"),
        noise=NoiseSettings(nearfield=False),  # the peer's voice is a tone: Nearfield removes it
    )
```

`InterruptionSettings`, `NoiseSettings`, `WordSettings` and `TurnSettings` come from `t2_agentic_voice`, beside
`VoiceSettings`.

## One turn, and a stop over its reply

Under `interruptions.mode = "two_step"`, the default, the caller asks something, hears the start
of the reply, and says "stop" over it:

| Step | What happens | What drives it |
| --- | --- | --- |
| 1 | The caller asks and pauses. 200 ms into the pause the speech detector hears it stop, and Smart Turn says "complete" | `turns` |
| 2 | The turn ends (after `turns.complete_hold_ms`, 600 ms by default), and its audio goes to Whisper in one request | `stt` |
| 3 | The transcript comes. Text Whisper wrote for silence counts as nothing heard | `stt.no_speech_max`, `stt.caption_filter` |
| 4 | The reply starts, clause by clause, each captioned as it plays. Its cancel scope opens | the session |
| 5 | The caller says "stop". About 0.34 s into the speech, the speech detector fires: the browser lowers the agent's voice to a quarter | `duck`, `interruptions.duck_level` |
| 6 | 200 ms after the word ends, the whole overlap goes to Whisper (a caller still speaking about 450 ms in has a first window sent before that) | `interruptions.first_window_ms`; at most two requests |
| 7 | The rule reads "stop": the reply is dropped and its scope cancelled (the model's request and its tools with it), the voice comes back to full, the clause that was playing is captioned again as cut, and observers get `Interrupted` | `unduck`, a caption's `cut` |
| 8 | The history keeps what the caller heard: the clauses played, the one cut with the share of it that played, the rest unplayed. A "stop" said alone is a command, never answered | the heard history |

Under `drop`, steps 5 to 8 do not happen: the "stop" turn is not answered, the reply plays on, and
the caller stops it with the Stop button or Esc.

## The two-step interruption

**Step one: the voice lowered.** As soon as the speech detector hears the caller over a reply,
about 0.34 s into the speech, the session sends the browser `duck`, and the reference client
plays the agent at `interruptions.duck_level` (0.25) of its volume. The agent keeps talking,
quieter, while the library finds out what the caller said. Once that is decided, `unduck` brings
the volume back, whatever the verdict ([browser-client.md](browser-client.md)).

**Step two: the overlap transcribed.** Groq's Whisper gives no partial transcripts (D-004), so
the library sends the overlap itself, in at most two requests:

- **the window**, the first `interruptions.first_window_ms` (750 ms) of the overlap, counted from
  300 ms before the speech began, sent once that much is held while the caller still speaks
  (about 450 ms into the speech). A short stop word has often ended by then, and sends none;
- **the whole overlap**, sent the moment the speech detector hears the speech stop (after
  `turns.vad_stop_ms`, 200 ms), never waiting for Smart Turn, which may not hear a lone «وقف»
  ("stop") as a finished turn.

When nothing follows the overlap, the turn's own transcript reuses the whole overlap's, with no
third request; when the caller goes on talking after it, the rest of the turn is sent as any turn
is.

**The rule.** Each transcript is read by the rule, the window's first. A window's verdict counts
only when it stops the agent; otherwise the whole overlap's decides. The rule decides only what
cannot wait for a model: whether to stop at once. The steps, in order, the first that applies
deciding:

| Step | The caller's words | The agent |
| --- | --- | --- |
| 1 | Nothing, or text from silence | goes on |
| 2 | A stop or wait word, anywhere ("stop", «وقف», "wait"), or the stop word as Whisper mishears it over the agent's voice | stops (goes on when the words are all the agent's own reply, which said that word, heard back) |
| 3 | A repeat request, with at most polite words and listening sounds beside it ("can you repeat that") | stops |
| 4 | Its own words coming back through the speakers: every word a word, or one letter off a word, of the clauses played in the last `interruptions.own_words_s` (5 s) or playing now | goes on |
| 5 | Only listening sounds ("mm-hmm", «اها», "okay") | goes on |
| 6 | A short output: at most `interruptions.short_words` (2) words in under `interruptions.short_s` (1.2 s), none a listed word, asking no question (often a listening sound Whisper misheard) | goes on |
| 7 | At least `interruptions.min_words` (2) real words | stops: new words, or a correction when the first is a no word |
| | Fewer | goes on |

**When the rule is unsure.** Steps 6 and 7 let the reply go on for want of words, so a short
request («أبغى موظف», "I want an employee") said over a reply can be ignored. An agent that
declares `ask_on_uncertain_overlaps=True` (off by default, so an agent that does not ask for it
and any scripted model see no new request) has a chat model decide when the rule goes on at step
6 or 7 for the transcript that decides the overlap and its words, as the rule splits them, number
two or more; a single word, a window's transcript and the rule's own stops never ask it. It is
one request, `openai/gpt-oss-120b` at low reasoning, counted in the call's usage, in the
overlap's own lifetime: the reply plays on, ducked, and the overlap stays undecided (its `unduck`
waiting) until the model answers or a second passes on the call's clock. `stop` ends the agent's
speech with `Interrupted` reason `model`, the turn's own words going to the talker as for any new
request; `go_on`, anything else, a failure or the timeout leave the rule's verdict, logged by
kind, and the overlap ends with its one `unduck` either way. A stop, or the call's end, while it
waits cancels the request, and nothing more happens.

**In a noisy room.** A TV, a phone or people nearby can say enough words over a reply to stop it.
With `noise.room_rules` on (`T2V_NOISE__ROOM_RULES`, off by default; plan 017), the same model is
told that other voices may be audible near the caller and that words which do not fit the
conversation are background, and a stop the rule gives on words alone (step 7, or a stop or wait
word among other words) waits for its word first, whether or not the agent declares
`ask_on_uncertain_overlaps`: the reply plays on, ducked, for at most the same second; `go_on`
lets it go on (`Interrupted` of kind `false`, reason `model`); `stop`, anything else, a failure
or the timeout keep the rule's stop. A window's such stop waits for the whole overlap's
transcript, and one the turn's own transcript gives after a verdict to go on ducks the reply
again while the model decides. A stop or wait word said near-alone (at most three words, one of
the first two: "stop", "please stop", «قف») still stops at once, with no model asked. A call
with no chat model for the session's own requests (the echo) asks nothing, so room rules change
nothing there.

**What follows a stop, with a talker.** The stop goes out before any model request, so the
talker adds nothing to the time a stop takes. Then the turn's own words, whole, reach the talker
beside the reply they cut, the stop word included, and the talker reads what they mean from the
history: «النظام توقف» ("the system stopped") said over a reply is answered, not lost; "only the
second step", "go on", "slower" or a correction are the talker's to understand, in any wording.
A stop or pause request said whole ("stop", «وقف», "wait") stays a command, answered by
nothing, and new words whose own transcript failed hear the `error` notice. A repeat request
goes to the talker too, which says again what the caller heard, from the history.

**What follows a stop, with the echo.** The library decides on its own:

- **A stop or wait word** stops the reply, and the turn is a command: it is never said back.
- **New words or a correction** stop the reply, and the turn is said back.
- **A repeat request** stops the reply and says the last reply again ("The repeat", below), once
  the caller has finished speaking.
- **A turn that holds more after the command** ("stop, can you repeat that", "stop, what about my
  ticket") is read past it: a repeat request after a stop word says the last reply again, and
  other words are said back, only what followed the stop.

**Going on**, under either, brings the voice back and leaves the turn unanswered. If the caller
keeps talking in the same turn, the turn's own transcript is read again, and may still stop the
agent. One exception, with a talker, under `interruptions.answer_yes_over_question` (off by
default; D-116): a yes said over the question that ends a reply, or in the 0.3 s after it, is
answered as the caller's next turn once the reply ends, unless the caller said other words
after it ([safety.md](safety.md), "A yes over any reply's question"). In a call with a brain, or with
a board, any go-on word said over the agent's question, a no or «تمام» as much as a yes, is held and
answered that way, with no setting (D-155).

**Words said while a tool runs.** A turn said while a reply's tool still runs, with nothing yet
playing, is no overlap: nothing of that reply plays while the turn is open. What the talker
gives meanwhile (its progress line, its cards, its clauses) is kept in order, even when the
search ends before the caller does, and the client shows `thinking`, since the reply has no
audio yet. Once the turn is heard:

- **with words**, it stops that reply, and its tools with it (`on_interrupt="cancel"`): the
  talker starts again with both turns, the earlier in the history as it ended (`rolled_back`
  when none of its reply played), and, since the caller heard nothing between them, reads
  them as one turn, the earlier's words first (a turn split by a pause, D-089);
- **as nothing** (an empty transcript, or text from silence), or not at all (its transcription
  failed, and the `error` notice is said first), what was kept plays, in order, and the rest as
  it comes: the reply has waited for the turn's end, its hold included
  ([latency.md](latency.md)), and its first kept clause then waits for its voice;
- **as listening sounds only** ("mm-hmm", "okay", «تمام»: the call's `backchannel` words), the
  same: the turn is not answered, the reply and its tools go on, and what was kept plays, so a
  slow search is never restarted by one (plan 017). While a read-back is confirming, such a turn
  is answered as before;
- **as a stop or pause request said whole**, the reply is stopped and nothing kept plays.

A reply that began playing before the caller began speaking is an overlap of the turn, under the
two-step interruption above.

Each decision reaches the runtime's observers as `Interrupted` (the `events` facade): its `kind`
(`stop`, `correction`, `new_words`, or `false` when the agent went on), its `reason` (the step
that decided: `no_words`, `stop_word`, `repeat_word`, `own_words`, `listening`, `short_output`,
`enough_words`, `too_few_words`, or `model`, a chat model's stop on an uncertain overlap), and its
`turn_id`, the turn the cut reply answered. The Stop
button and Esc give `kind` `stop` with no `reason`.

### Whole commands said while the agent is silent

Under `two_step`, a turn said while the agent is not speaking is read whole too:

- an utterance of only stop or pause words is not answered: there is nothing to stop;
- a repeat request, with at most polite words and listening sounds beside it, says the last
  reply again: the talker's answer to it, or the echo's fixed repeat;
- a sentence that holds one of those words ("the printer will not stop beeping") is answered like
  any turn.

If the caller began speaking just before a reply to an earlier turn started, so that no overlap
opened, such a command first stops that reply. Under `drop`, every such turn is answered.

For an agent with a board (below) a stop or pause request said while no reply plays is about the
work, not the voice, so the talker answers it as any turn. Over a reply it stops the voice.

## Turns your app starts

An agent in front of slow work (a browsing agent, a long job) declares a `board`: a function that
returns, for each turn, a short note on where that work stands. Your app then reaches a call under
way through `runtime.live_call(call_id)`, which gives a `LiveCall`, or None for a call that is not
connected:

```python
live = runtime.live_call(call_id)
if live is not None:
    end = await live.speak_up()  # the work's news, told at the next free moment
```

- **`speak_up(urgent=False)`** has the talker say what the board holds and it has not told yet. It
  waits for a free moment: the caller is not speaking and their words have been answered, no reply
  is in progress, no read-back waits for its yes, and, unless `urgent`, 5 seconds have passed since
  a reply that ended in a question. Calls made while one waits join it, so ten pieces of news make
  one turn. A caller who speaks before its first sound drops it: their own turn reads the same
  board. A talker with nothing to say stays silent.
- **`typed(text)`** answers words the caller typed on your page, aloud, as a turn of theirs. It
  waits while they speak, and stops a reply in progress as new words do. Typed words never confirm
  an action: while a read-back waits, they withdraw it as a correction and are answered.
- **`withdraw()`** puts away a read-back that waits, when a button on your page settled its step.
  Nothing is said; it returns whether one waited.

The first two return an `AppTurnEnd` once the turn has ended. Its `how` is `said`; `silent`;
`cut`, by a stop, new words or the call's end; `dropped`, before any of it was heard; or `failed`,
the model or the voice, or a sentence the output guard held back. `played` is the share of the
reply the caller heard, a sentence held back counting as not heard, and `text` the clauses they
heard any of. Count news as told when `how` is `said`, or when most of it was `played`, `cut` and
`failed` too: the news may have been heard before the trouble. A call that has ended answers `dropped` (or False), never an error.

These turns take numbers among the caller's. Observers get `AppTurnBegan` with the turn's
`source` (`app` or `typed`), which the turn's record in the `CallReport` carries too; a turn the
talker began has no heard words and no `UserTurnEnded`. For an agent with a board, two more things
differ: any short answer said over or after its question is held and answered (D-155, D-163), and
the idle limit starts again when a reply ends.

## The words

Each language preset carries five lists the rule reads, by the language's primary code (`ar` for
both Arabic presets, `en`): `stop`; `wait`, words asking the agent to pause, which stop it as a
stop word does; `repeat`; `backchannel`, the listening sounds; and `no`. They are the public
`Words`, and `Language.english(greeting=...).words` shows a preset's. Add your own words in the
declaration (`phrases=`), or in the `words` settings group with no code change; a call's lists are
the preset's, then the declaration's, then the settings', none twice. Both, as the library's
tests build them, in
[test_overlap.py](../../tests/t2_agentic_voice/voice/session/test_overlap.py):

```python
phrases = Phrases.defaults().extend(stop={"en": ["made-up halt"], "ar": ["كلمة مختلقة"]})
english = Language.english(greeting="A made-up greeting")
agent = VoiceAgent(name="words-test", languages=[english], phrases=phrases)
added = WordSettings(stop={"en": ("made-up halt", "made-up cease")}, no={"en": ("nah-ish",)})
```

`added` is the `words` group (`VoiceSettings(words=added, ...)`). From the environment, each kind
is a JSON map from a language's code to its words:

```bash
T2V_WORDS__STOP='{"ar": ["..."], "en": ["..."]}'
T2V_WORDS__BACKCHANNEL='{"en": ["..."]}'
```

- Words are compared in the canonical normalizer's form, so one written with harakat or another
  alef still matches.
- Keep your fixed phrases (the greeting, your notices, your progress lines) free of stop, wait,
  repeat and listening words: the agent's own voice, coming back through the speakers while it
  says them, would stop it or make it repeat ([writing-for-voice.md](writing-for-voice.md)). The
  presets' own phrases are held to this by a test.

## The cancel scope

Each reply runs in a cancel scope of its own: the work that answers the caller's turn starts
inside it, and when the reply ends, however it ends, the scope cancels whatever still runs for
it. So a stop cancels at once everything working for the replies it drops: their speech (every
clause still queued; at most about 40 ms already in the WebRTC track still plays), their
text-to-speech requests, the talker's model request and its tools (but a tool whose
`on_interrupt` is `finish`). Each task is cancelled, then awaited at most 100 ms; one that will
not end is logged by its name and left to end on its own. Work started outside a scope is never
cancelled by one: an action's write runs as a job of its own, outside every reply's scope, so a
stop never cuts a write in half ("Confirmed actions", above).

The echo runs no task of its own in a scope; the talker's work starts there. The library's own
test shows what a stop does to a slow model stream, a slow lookup and a write started elsewhere,
in [test_scope.py](../../tests/t2_agentic_voice/voice/session/test_scope.py):

```python
stream = scope.start(responder.read(), name="model")
lookup = scope.start(responder.lookup("made-up order"), name="lookup")
elsewhere = asyncio.create_task(outside.lookup("made-up write"))
await asyncio.sleep(0)  # each begins, and sleeps on the clock
await clock.advance(1.5)  # one chunk read, the lookup still waiting
assert (scope.running, scope.cancelled) == (2, False)
stopped_at = clock.now()
await scope.cancel()
assert (scope.running, scope.cancelled) == (0, True)
assert stream.cancelled() and lookup.cancelled()
assert responder.cancelled == {"stream": stopped_at, "lookup": stopped_at}
assert max(responder.cancelled.values()) - stopped_at <= CANCEL_WAIT_S
assert _others() == {elsewhere}  # no task of the scope is left
await clock.advance(1.0)
assert await elsewhere == "found for made-up write"  # work outside the scope goes on
```

## What the caller heard

The library keeps a history of what the caller heard, and only that, under either mode:

- **Each reply's clauses,** each `played` (it played to its end), `cut` (it was playing when a stop
  or the call's end came, with the share of its audio that played) or `unplayed`. A clause is
  never split into words: Orpheus gives no word times.
- **Each turn's heard words, and what became of it:** answered; its reply cut, or rolled back
  when the stop came before any clause had played whole; a command (a stop, pause or repeat
  request); an overlap the reply went on through; dropped, under `drop`; or unfinished, when the
  call ended first.

It is what the talker reads as the call so far, so it never assumes the caller heard a sentence
that was cut: "as I said" means what the caller heard. It is also what
`AgentSpeechEnded.played_fraction` and each turn's `said` in the `CallReport` read. The history
itself is the session's: a team reads it through those events and the call's report.

## The repeat

With a talker, a repeat request is the talker's to answer, from what the caller heard; with
`tts.cache_clauses` on, each clause it says word for word as before plays from the clause cache.
With the echo, a repeat request, over a reply or said while the agent is silent, says again the
last reply the caller heard any of, the one just cut included, every clause of it: its fixed
phrases from the phrase cache, the rest through Orpheus, each clause as it was first sent (after
the speaking rules) and in its own language, so it costs that reply's text-to-speech requests
again (D-064, D-087). It is the reply to the request's turn, which is a command and never said
back. Before any reply was heard, it says nothing.

## Text from silence

Whisper writes text for audio that holds no speech: captions it invents for silence or noise
("thank you for watching", «موسيقى», music) or a word made of noise. A transcript counts as no
words, for a turn and for an overlap, when it has no word at all, when Whisper's `no_speech_prob`
for it is above `stt.no_speech_max` (0.55), or when it is, whole, one of those captions
(`stt.caption_filter`, on). A turn so heard is answered as nothing; an overlap so heard lets the
reply go on. Leave `stt.no_speech_max` unset to turn the threshold off, and set
`stt.caption_filter` false to turn the list off. On Ole5's golden set (one speaker) the two
blanked 6 of the 9 clips where nothing was said and none of the 222 with speech, at a threshold
of 0.5 and again at 0.55 (D-063, D-068).

## The end of a turn, and the hold after "complete"

Smart Turn can judge a pause inside a request complete, and the agent then answers half of it: on
Ole5's recordings of one speaker, the pauses inside a request (220 to 720 ms) scored as complete
as the true ends, so no threshold of Smart Turn's separates them. `turns.complete_hold_ms` holds a
turn Smart Turn judged finished for that long: if the caller speaks again within it, the turn goes
on, and Smart Turn judges again at the next pause, hearing the whole turn. A stop over the agent
is not held: the hold acts after the speech detector's stop, which the overlap's request waits
on.

It is 600 ms by default. On those recordings the 600 ms hold left 9 of 51 dev paused requests cut
off instead of 50 or 51, and 5 of 28 held-out ones instead of 27, with no turn end missed, a turn
then ending a median of 0.94 s after the caller's own end on dev (D-067). With a talker, the hold
costs less than it adds: the transcription and the talker's first request start as the hold
begins, and only the reply waits for its end ([latency.md](latency.md), "The early start"); with
`T2V_TURNS__EARLY_AT_STOP=true` the transcription starts at the speech detector's stop instead,
kept when Smart Turn calls the turn complete, and through a pause it calls unfinished for a turn
the silence then ends with no more speech, whose words are then in hand at its end. An app that
wants a turn to end at Smart Turn's verdict sets no hold:

```bash
T2V_TURNS__COMPLETE_HOLD_MS=0
```

Smart Turn hears only the sound, and on 630 live turns it called 52 finished ones unfinished,
mostly short ("Thank you.", "No.", a greeting), so the agent waited out the whole silence limit
before answering. With `T2V_TURNS__SECOND_LOOK=true` (off by default; it needs
`T2V_TURNS__EARLY_AT_STOP=true`), such a pause is looked at again by its words,
`turns.second_look_ms` (1.2 s) after the speech detector heard the caller stop: past every pause
inside a request on the golden set, which all resumed within 0.82 s (D-159). Words heard as
nothing ("Text from silence", above) end the turn then, as nothing heard; words that are plainly
complete end it too: a question, or a greeting, thanks, a yes or a no, or a goodbye said whole,
in English or Arabic. Words that plainly go on (they end in "and", a preposition, a comma, a
hesitation, digits being read, or ask to wait: "give me a second", «لحظة») keep waiting. What the
word lists leave, the call's chat model judges in at most 1 s, on the overlap judge's path, from
the agent's last line and the caller's words: only its "complete" ends the turn, and its "open",
a failure or a timeout leave the silence limit, as before. Speech that starts again cancels the
look, and it never acts while a read-back awaits its answer or on speech over the agent. Each
look is logged as `second_look` (its way: `list`, `model`, `empty`, `kept` or `failed`, and its
times), its words only under `logging.content`.

## Choosing the mode

- `interruptions.mode` is `two_step` by default, by the owner's ruling after Ole5's registered
  measurement on its golden set's overlap clips, with one speaker (D-068): on held-out, the agent
  stopped for 10 of 18 stop and pause words and 15 of 18 requests said over a reply, and never
  for a listening sound, its own echo, silence or noise; what it missed, Whisper misheard, short
  Arabic command words such as «وقف» most. Callers whose voices and devices differ from those are worth
  measuring on their own recordings ([evaluation.md](evaluation.md)); the `evals` facade's
  `AudioCall` (provisional) replays a recorded clip over a reply through the real turn-taking
  and reports each overlap's verdict, its requests and its stop time.
- `drop` keeps the call half-duplex: the agent never stops for what the caller says over it, so
  a word it mishears never stops it either, and the caller stops it with Stop or Esc.
- On a laptop's speakers the agent's voice can come back through the microphone past the
  browser's echo cancellation. The rule's own-words step lets the reply go on for what it
  recognises; when the echo stays high, push-to-talk keeps the microphone off except while a key
  or a button is held ([browser-client.md](browser-client.md)).
- In either mode, the Stop button and Esc stop the agent at once.

## The settings, in short

| Setting | Default | What it does |
| --- | --- | --- |
| `T2V_SESSION__MODE` | unset | What answers each turn: unset follows the declaration (the talker for an agent with instructions, else the echo); `echo` for any agent; `talker` |
| `T2V_LLM__MODEL` | `openai/gpt-oss-120b` | The talker's chat model, on Groq; it changes only on a registered measurement |
| `T2V_LLM__PROVIDER` | `groq` | Which API reaches the talker's model: `openai` sends it to OpenAI's own API with `T2V_OPENAI__API_KEY` (one of its models, at `T2V_LLM__REASONING_EFFORT=none`, the one effort its Chat Completions take with tools), while the yes rule's check and the uncertain overlap's request stay on Groq (D-112) |
| `T2V_LLM__REASONING_EFFORT` | `medium` | How much a reasoning model thinks before it answers; medium invented fewer answers than low on run K's dev pass, for about 0.33 s more to the first clause (D-074) |
| `T2V_LLM__MAX_OUTPUT_TOKENS`, `__TIMEOUT_S` | 1024, 8 | The most one model request writes, and how long it may take |
| `T2V_LLM__MAX_REQUESTS_PER_TURN` | 3 | The most model requests one turn makes, the last with no tools, from 2 to 5 |
| `T2V_GUARD__MIN_ID_DIGITS` | 3 | The fewest digits in a row that count as an ID |
| `T2V_GUARD__ID_PATTERNS` | none | More ID shapes, as a JSON list of regular expressions |
| `T2V_GUARD__ON_BLOCK` | `drop_rest` | What a blocked clause drops: the rest of the reply, or only it (`drop_clause`) |
| `T2V_GUARD__CLAIMS` | none | Phrases added to each language's default list of what claims any action |
| `T2V_GUARD__REMOVE_STRAY_SCRIPT` | true | Whether a script none of the agent's languages writes, and each emoji, is taken out of what the talker writes before the guard reads it ([languages.md](languages.md), "Scripts a reply may hold") |
| `T2V_GUARD__QUESTIONS_PER_REPLY` | 1 | The most questions one reply asks the caller: the reply stops before the next, which is not said, nor anything after it ([writing-for-voice.md](writing-for-voice.md), "One question at a time"); None, in code, for no limit |
| `T2V_GUARD__QUESTION_STOP_DROPS_CALLS` | false | Whether a reply the question limit stopped also drops its request's tool calls unrun, so the question ends the turn |
| `T2V_GUARD__DROP_STAGE_NOTES` | false | Whether a stage note ("(Waiting…)") or a tag ("<action…") the model writes is a leak of its reasoning, never said ([safety.md](safety.md)) |
| `T2V_WORDS__YES`, `__SEND` | none | Your words, added to each language's yes and send words, which the yes rule reads |
| `T2V_LIMITS__ACTIONS_PER_CALLER_PER_DAY` | 20 | How many of one action one caller may have done in a day; past it, the action is refused before its read-back |
| `T2V_INTERRUPTIONS__MODE` | `two_step` | `two_step`: the two-step interruption; `drop`: speech over a reply is not answered |
| `T2V_INTERRUPTIONS__DUCK_LEVEL` | 0.25 | How loud the reply plays while the overlap is judged, from 0 to 1 |
| `T2V_INTERRUPTIONS__FIRST_WINDOW_MS` | 750 | The window sent before the caller has finished |
| `T2V_INTERRUPTIONS__MIN_WORDS` | 2 | The fewest real words that stop the agent when none is a listed word |
| `T2V_INTERRUPTIONS__SHORT_WORDS`, `__SHORT_S` | 2, 1.2 | The short output the agent goes on through |
| `T2V_INTERRUPTIONS__OWN_WORDS_S` | 5 | How far back the agent's own words count |
| `T2V_INTERRUPTIONS__ANSWER_YES_OVER_QUESTION` | false | Whether a yes said over the question that ends a reply is answered once the reply ends ([safety.md](safety.md)) |
| `T2V_WORDS__STOP`, `__WAIT`, `__REPEAT`, `__BACKCHANNEL`, `__NO` | none | Your words, added to each language's lists |
| `T2V_STT__NO_SPEECH_MAX` | 0.55 | Above this no-speech probability, a transcript is no words |
| `T2V_STT__CAPTION_FILTER` | true | Whisper's invented captions count as no words |
| `T2V_STT__SEND_PROMPT` | true | Each request sends Whisper the prompt of its language: your vocabulary, then the command words ([languages.md](languages.md)) |
| `T2V_TURNS__VAD_STOP_MS` | 200 | The pause that ends speech, which a turn's end and an overlap's request wait on |
| `T2V_TURNS__COMPLETE_HOLD_MS` | 600 | The hold after Smart Turn's "complete" |
| `T2V_TURNS__SECOND_LOOK`, `__SECOND_LOOK_MS` | false, 1200 | Whether a pause Smart Turn calls unfinished is looked at again by its words, and when ("The end of a turn", above) |
