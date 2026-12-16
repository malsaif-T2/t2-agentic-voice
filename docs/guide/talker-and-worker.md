# A talker in front of a worker

Your agent does slow work: it browses, fills a form, compares ten products. This page puts the
library's own talker in front of it, so the caller has one assistant that always knows how the
work stands, speaks up when there is news, takes typed words into the same conversation, and
changes the work while it runs. The example is [examples/worker-desk](../../examples/worker-desk/)
(plan 020), with a pretend web agent behind it.

Use this when the worker and the conversation are two things: the caller may talk while the work
goes on. If your LangGraph agent *is* the conversation, give it a voice with
[team-agents.md](team-agents.md) instead.

**Status.** New; tried in a few live calls, not yet used by people.

## The four parts

| Part | What the library gives | What you write |
| --- | --- | --- |
| What is true now | `VoiceAgent(board=fn)`: your note, read afresh for every turn | `fn`, from your worker's state |
| Speaking first | `LiveCall.speak_up()`, at the next free moment, with how it ended | When there is news, and what counts as told |
| Typed words and buttons | `LiveCall.typed(text)` and `LiveCall.withdraw()` | A route for your page |
| Orders | Your [tools and actions](tools-and-actions.md) | Each order, sent when the turn has really ended |

Between them sits a **desk**: plain code, no model, that knows the job and what the caller was told
of it.

## The board

The agent declares its board beside its tools. From
[agent.py](../../examples/worker-desk/src/worker_desk_example/agent.py):

```python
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
```

The function takes a `BoardContext` (the caller, the call, the language, the words heard, and
`app_turn` when the talker is speaking up by itself) and returns the note, or None.

- **Keep it short.** The library cuts it at about 2,000 characters; the example stays under 1,200.
  The more a board says, the more a model guesses from it.
- **Leave out what is not news.** Measured with a real model: with the job's steps and "no result
  yet" on the note, the talker recited them in nearly every reply. They are behind a tool that only
  reads (`task_status`), called when the caller asks how it goes.
- **Have every answer be a tool call.** Left to speak freely, the model said "I'm on it" and passed
  nothing on, and while a job ran it made up the weather and the price of gold. In the example the
  line to say is an argument of each order (`say`, which the tool gives back as `ToolResult.say`, so
  the model is not asked twice), and what passes nothing on is a tool too, `just_talk`, which names
  why. Measured on 94 requests, 93 were then handled rightly, and none was answered from memory.
- **Leave a question the caller has not heard off their own turn's note.** A model that read it there
  asked it over what they had just said. The example asks it in a turn of its own, right after.
- **Put the news last**, under its own words. On a turn the talker starts, the example's note says
  "NOT TOLD YET". On the caller's own turn it says the news is told right after, so the answer is
  not mixed with it; count such news as told only when the reply was the one to tell it. A "you're
  welcome" that had a waiting step on its note is not.
- **Ask again after a detour.** When the caller says to go on, or chooses about another job, what the
  work still waits for was asked long ago: the example asks it once more.
- **Be quick.** The library waits 0.3 s for the note; a late one is left out of that turn.
- Figures on the note may be spoken: they count as evidence for the output guard. A claim that
  something was done does not: if your agent declares an action, "I have booked your table" passes
  only when an action of this call did it, and a result your worker reached by itself, or after a
  button, leaves no such record. The passive counts too, and it is how results are usually
  written: "the table has been booked", «تم حجز الطاولة». So have the prompt say results as how
  things stand now ("the table is booked", «الطاولة محجوزة»), and write the note the same way. A
  claim that slips through is held back, and with `guard.retry_claims`, as the example has it, the
  model is asked again, told that the note's result is true and how to word it; without that
  setting the sentence is simply not said.

## Speaking first

`runtime.live_call(call_id)` gives the call while it is connected, None otherwise. From
[bell.py](../../examples/worker-desk/src/worker_desk_example/bell.py):

```python
end = await live.speak_up(urgent=urgent)
```

- The call carries no text. The talker reads the board at the moment it speaks, so it is never out
  of date. It may call an action (which asks the caller first), never a tool that writes.
- It waits for a free moment, and a few seconds after a question of its own unless `urgent`. Use
  `urgent` for what your worker waits on: a question, an approval.
- **How it ended says what to do with the news.** `said`, or at least half of it `played` whatever
  stopped the rest: told. A `cut` reply may have said enough, and so may a `failed` one: the news
  was heard, then the model dropped or a later sentence was held back. `played` leaves out the
  error notice and counts a sentence held back as not heard. `dropped`: the caller spoke first,
  and their own turn has the same board. Anything else: not told; the example tries again at the
  next quiet moment, three times at most.
- The caller's own turn may tell the news too: the example notes what was on its board, and
  settles it on that turn's `AgentSpeechEnded`.

## Orders

The talker starts on a turn before it is certain to be over, so a tool may run on half a sentence.
Never send an order from inside the tool. Note it with `ctx.heard`, return at once, and send it
when `UserTurnEnded.heard` has the same words; drop it when the words went on. From
[orders.py](../../examples/worker-desk/src/worker_desk_example/orders.py):

```python
async def turn_ended(self, heard: str) -> None:
    """The person's turn is over, and these are its words."""
    for order in self.kept:
        if order.status != "waiting":
            continue
        if plain(order.turn.words) == plain(heard):
            await self._send(order)
        else:
            order.status, order.why = "dropped", "the person went on"
```

- **Tell an order given twice by its turn, not its words.** The talker may read a turn again and
  order anew, which is one order; but "two" may answer two questions in a row, and one breath may
  hold two jobs. The example counts the readings of its board for that.
- **A request may come in pieces.** When the caller goes on before your reply made a sound, the
  talker reads both turns as one message, but `ctx.heard` holds the newest words alone. If you
  send the caller's words, put the earlier ones first, as the example's `turns.py` does: those of
  a turn that gave no order and whose reply ended with no `text` or nothing played
  (`AgentSpeechEnded`), cut by `new_words` (`Interrupted`).
- **"Stop" over a reply is the voice's.** Said in silence, "stop" reaches the talker, which can
  pause the work. Said over a reply, the library stops the voice and no one answers. When your
  work should pause too, do it in code: `Interrupted` of kind `stop` with a `reason` (the page's
  button gives none), and a turn that `whole_command` (the `languages` facade) reads as `stop`. The
  two events come in either order. The example pauses the job and has the talker ask: cancel it,
  or carry on?
- **Give each question a number**, and answer by it. The example refuses an answer whose words
  began before the question opened. The library's public events do not say when a turn began, so
  the example estimates it from the words' length.
- **Let code refuse** what must not happen, with a `ToolError` in words the talker can pass on: a
  second job beside a running one cancels nothing until the caller has chosen.
- **An approval is an action** ([tools-and-actions.md](tools-and-actions.md)). Fill the step in
  `validate`, from your worker, so the talker cannot word one step and approve another. The
  example leaves steps that spend money to the button.
- **When a button settles a step**, call `withdraw()`, or the call goes on waiting for a spoken
  yes.

## Whose words the worker gets

Speech-to-text mishears, and a model may add what nobody said. The example carries the words in
three ways, chosen on its page or with `--words`:

| `--words` | What the worker is sent |
| --- | --- |
| `caller` | The words as heard. The tools take no text |
| `talker` | The talker's own wording |
| `both` (the default) | The words as heard, then "(The talker understood: ...)" when it differs |

## Running the example

```bash
uv run poe worker-desk                  # the page: http://127.0.0.1:7874/
uv run poe worker-desk --words caller
```

It reads its keys from `.env`, and calls and jobs spend: the pretend web agent is gpt-oss-120b,
writing each move as JSON. The page has one conversation, spoken and typed, beside the job, and
shows for each order what was heard and what was sent. With no call open, the text box goes
straight to the job.

To put your own worker there, meet the `Worker` protocol in
[shapes.py](../../examples/worker-desk/src/worker_desk_example/shapes.py): its commands, its
numbered events and a snapshot.

## Testing with no key

The desk is plain code, so most of the example's tests run it on a scripted job with a fake call.
The whole path is a `TextCall` ([testing.md](testing.md)): the real talker, tools and guard, on a
fake model, with `call.live` given to the desk where the server gives it `runtime.live_call`. There
the news is told by itself, a question is answered, a step is approved by voice and by button, and
each is checked to be said once.
