"""The note the talker reads before every reply (plan 020): the job's true state in a few lines,
under `MOST` characters, written by code. It is facts, kept short on purpose: the more a board
says, the more a model guesses from it. While a job runs it says outright that nobody knows its
outcome. What was not told yet comes last, where the model heeds it best."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

from worker_desk_example.news import Item
from worker_desk_example.shapes import Open, Snapshot

MOST: Final = 1200
_STATES: Final = {
    "working": "working on it",
    "waiting": "waiting for the person",
    "paused": "paused by the person; carry on with resume_task, or cancel with stop_task",
    "done": "done",
    "stopped": "cancelled by the person",
    "failed": "failed",
}
PROGRESS: Final = (
    "QUIET FOR A WHILE: say in under ten words what the job is doing now, nothing else."
)
NOTHING: Final = "Nothing to tell: say nothing."


def cut(text: str, most: int) -> str:
    """`text` on one line, at most `most` characters, a cut one marked."""
    line = " ".join(text.split())
    return line if len(line) <= most else f"{line[: most - 3].rstrip()}..."


def state_line(job: Snapshot | None) -> str:
    """The job in one line, as a tool's answer gives it."""
    if job is None:
        return "No job yet."
    return f'"{cut(job.goal, 120)}": {_STATES[job.state]}.'


def question_line(asked: Open) -> str:
    """A question with its number and its choices."""
    choices = f" Choices: {', '.join(asked.options)}." if asked.options else ""
    return cut(f'question {asked.number}: "{cut(asked.text, 160)}"{choices}', 260)


def step_line(step: Open) -> str:
    """A step that waits, and how it may be approved."""
    if step.pays:
        how = "It spends money: only the Approve button on the page approves it; tell them so"
    else:
        how = "Call approve_step, which asks them"
    return f'step {step.number} waits for their yes: "{cut(step.text, 160)}". {how}.'


def render(
    job: Snapshot | None,
    *,
    news: Sequence[Item],
    given: Sequence[str],
    next_up: str | None,
    app_turn: bool,
    progress: bool,
) -> str:
    """The note for one turn: `news`, not told yet; `given`, what the person already gave;
    `next_up`, the job that waits for this one; `progress`, whether a short line is due."""
    untold = {item.ref for item in news if item.ref is not None}
    lines = ["The web job as it stands now. Facts, not the person's words."]
    if job is None:
        lines.append("No job yet.")
    else:
        lines += _job(job, untold=untold, ends=any(item.kind == "end" for item in news))
    if next_up is not None:
        lines.append(f'Starts after it: "{cut(next_up, 100)}".')
    if given:
        lines.append(f"They already gave: {cut('; '.join(given), 200)}.")
    if news:
        lines.append(f"NOT TOLD YET: {cut(' '.join(item.text for item in news), 430)}")
    elif app_turn:
        lines.append(PROGRESS if progress else NOTHING)
    return cut_note("\n".join(lines))


def cut_note(note: str) -> str:
    """`note` within `MOST`, its first line and its end kept: the end says what to tell."""
    if len(note) <= MOST:
        return note
    head, _, rest = note.partition("\n")
    return f"{head}\n...{rest[-(MOST - len(head) - 4) :]}"


def _job(job: Snapshot, *, untold: set[int], ends: bool) -> list[str]:
    lines = [f'Job: "{cut(job.goal, 180)}". {_STATES[job.state]}, {job.seconds:.0f} seconds.']
    if job.over:
        if not ends:  # told already: here for a question about it, never to be said again
            result = f" {cut(job.result, 320)}" if job.result else ""
            lines.append(f"Its end was told.{result}")
        return lines
    done = [cut(step, 70) for step in job.steps[-2:]]
    if done:
        lines.append(f"Last done: {'; '.join(done)}.")
    if job.current:
        lines.append(f"Now: {cut(job.current, 90)}.")
    if job.open is not None and job.open.number not in untold:
        line = question_line(job.open) if job.open.kind == "question" else step_line(job.open)
        lines.append(f"OPEN, told already: {line}")
    lines.append("No result yet: you do not know the outcome.")
    return lines
