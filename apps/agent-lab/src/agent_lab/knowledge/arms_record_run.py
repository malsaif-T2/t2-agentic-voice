"""`poe lab-knowledge --record` (arms.py's command): K1's model queries, recorded once
(arms_record.py), into a new folder, `--out`.

**Refused before anything is sent or embedded** (exit 2), beside arms.py's own refusals (the
checkout, `--out`, `--models`, the set): a recording agent that cannot be read or built, or that
lacks a language of the set's questions; keys that cannot load (the lab's checks' `chat_of`,
from `--env-file` and the environment alone, never uv's reading of a file); an estimate past
`--cap-usd` (`most_usd`: each question's most model requests, each reading the input budget and
writing the profile's most; a call put again after a failure not counted).

**Then**: the estimate logged first; the local model loaded and its reference texts checked;
the set indexed on it alone in `--out`'s `index/`; every question recorded in the set's order,
each model request through the library's `PacedChat` under the cap and the model's limits, the
day's requests counted from every app's run history (`requests_today`; this run writes none),
sent again on a 429 or a 5xx; then `QUERIES_FILE` and `report.md` written, the report (counts by
side, the requests and the cost) also to the output, naming no question of held-out. Exit 0 when
every question was recorded, 1 when one failed after every wait or the cap or the key's day
stopped the run.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from t2_agentic_voice import VoiceSettings, get_logger
from t2_agentic_voice.evals import (
    Checkout,
    ModelPacer,
    PacedChat,
    Price,
    Spend,
    every_history,
    requests_today,
    run_refused,
)

from agent_lab.checks.agents import PlayedAgent
from agent_lab.checks.run_args import HISTORY, INPUT_BUDGET, MODEL, call_settings
from agent_lab.checks.run_args import prices_and_limits as priced
from agent_lab.compose import ComposeError, register_of
from agent_lab.definition import Definition
from agent_lab.definition_format import FormatError, upgraded_text
from agent_lab.knowledge import arms_args as setup
from agent_lab.knowledge.arms_parts import RunParts
from agent_lab.knowledge.arms_record import (
    AGENT_FILE,
    LANGUAGES,
    Recording,
    recorded,
    recording_agent,
    recording_file,
)
from agent_lab.knowledge.arms_set import chunked, held_of, indexed
from agent_lab.knowledge.base import IndexDocuments
from agent_lab.knowledge.embed import Embedder
from agent_lab.knowledge.eval_set import EvalSet
from agent_lab.knowledge.index import KnowledgeIndex
from agent_lab.knowledge.normalize import for_keywords
from agent_lab.knowledge.tool import NO_DOCUMENTS
from agent_lab.voice_profile import for_the_lab

__all__ = ["ATTEMPTS", "QUERIES_FILE", "RecordRun", "most_usd", "record_run"]

log = get_logger(__name__)

QUERIES_FILE: Final = "queries.json"
# The sends of a model request turned away (a 429, a 5xx), as lab-check's default.
ATTEMPTS: Final = 4
_FIX: Final = "fix apps/agent-lab/evals/knowledge/recording.agent.json, a new set, then `poe check`"


def _never() -> bool:
    return False


def most_usd(questions: int, settings: VoiceSettings, price: Price) -> float:
    """The most a recording of `questions` spends (the module's docstring)."""
    llm = settings.llm
    return questions * llm.max_requests_per_turn * price.of(INPUT_BUDGET, llm.max_output_tokens)


@dataclass(frozen=True)
class RecordRun:
    """One recording, checked (`record_run`), then made (`measure`)."""

    parts: RunParts
    checkout: Checkout
    out: Path
    models: Path
    eval_set: EvalSet
    definition: Definition
    settings: VoiceSettings
    paced: PacedChat
    estimate: tuple[float, float]

    async def measure(self) -> int:
        local: Embedder | None = None
        index: KnowledgeIndex | None = None
        try:
            held = local = await self.parts.local(self.models, _never)
            far = await setup.reference_checked(local, self.models)
            log.info("arms_reference_checked", farthest=far)
            self.out.mkdir(parents=True)
            index = await KnowledgeIndex.open(
                self.out / "index", normalizer=for_keywords, clock=self.parts.clock
            )
            await indexed(
                index,
                self.eval_set,
                chunked(self.eval_set),
                {"local": local},
                clock=self.parts.clock,
                sleep=self.parts.sleep,
            )
            names = held_of(self.eval_set)
            documents = IndexDocuments(index, names, embedder=lambda: held, mode="hybrid")
            found = await recorded(
                self.eval_set.questions,
                recording_agent(self.definition, documents),
                llm=self.paced,
                settings=self.settings,
                failures=self.paced.spend.failures,
                stopped=lambda: self.paced.stopped is not None,
                sleep=self.parts.sleep,
                clock=self.parts.calls,
            )
        finally:
            await self.paced.aclose()
            if local is not None:
                await local.aclose()
            if index is not None:
                await index.close()
        spend = self.paced.spend
        about = {
            "model": self.settings.llm.model,
            "effort": self.settings.llm.reasoning_effort,
            "commit": self.checkout.commit,
            "requests": spend.requests(),
            "cost_usd": round(spend.cost_usd(), 4),
        }
        (self.out / QUERIES_FILE).write_bytes(recording_file(found, about))
        report = ("\n".join(self._lines(found)) + "\n").encode("utf-8")
        (self.out / "report.md").write_bytes(report)
        sys.stdout.write(report.decode("utf-8"))  # the command's product, Markdown
        log.info(
            "recording_done",
            recorded=len(found.queries),
            failed=len(found.failed),
            stopped=self.paced.stopped,
            requests=spend.requests(),
            spent_usd=round(spend.cost_usd(), 4),
        )
        return 0 if not found.failed and not found.stopped else 1

    def _lines(self, found: Recording) -> list[str]:
        """The report: counts by side alone, the requests and the cost."""
        llm, spend = self.settings.llm, self.paced.spend
        lines = [
            "# K1's model queries, recorded once",
            "",
            f"At {self.checkout.commit}, on {llm.model} at effort {llm.reasoning_effort}, each "
            f"question one turn of a call of its own with the set's recording agent "
            f"({AGENT_FILE}), its search over the set's three groups on arm H-local.",
            "",
        ]
        for side in ("dev", "held-out"):
            ids = [question.id for question in self.eval_set.side(side)]
            got = [found.queries[name] for name in ids if name in found.queries]
            failed = sum(name in found.failed for name in ids)
            lines.append(
                f"- {side}: {len(ids)} questions; {sum(bool(q) for q in got)} searched "
                f"({sum(len(q) > 1 for q in got)} more than once), "
                f"{sum(not q for q in got)} with no search, {failed} left out after every "
                f"wait, {len(ids) - len(got) - failed} not reached."
            )
        most, cap = self.estimate
        lines += [
            f"- Model requests: {spend.requests()} ({spend.retries_and_failures()} sent again or "
            f"failed); spent ${spend.cost_usd():.4f} of the ${cap:.2f} cap (estimate, at most "
            f"${most:.2f}).",
        ]
        if self.paced.stopped is not None:
            lines.append(f"- Stopped before the end: {self.paced.stopped}.")
        lines.append(
            f"- Written: {QUERIES_FILE}, for `--queries`; held-out's queries are in it alone, "
            "for the runner to read."
        )
        return lines


def _definition(path: Path) -> Definition:
    try:
        return upgraded_text(path.read_bytes())
    except (OSError, FormatError, ValueError):  # pydantic's ValidationError is a ValueError
        raise run_refused("the recording agent cannot be read as a definition", _FIX) from None


def record_run(
    args: argparse.Namespace,
    parts: RunParts,
    checkout: Checkout,
    out: Path,
    models: Path,
    eval_set: EvalSet,
) -> RecordRun:
    """The recording, checked before anything is sent or embedded (the module's docstring)."""
    definition = _definition(checkout.top / setup.SET_PATH / AGENT_FILE)
    try:
        shown = recording_agent(definition, NO_DOCUMENTS)
    except ComposeError:
        raise run_refused("the library cannot build the recording agent", _FIX) from None
    if lacking := sorted({q.language for q in eval_set.questions} - _spoken(definition)):
        raise run_refused(f"the recording agent does not speak {lacking[0]}", _FIX)
    played = PlayedAgent(shown, register_of(definition))
    settings = played.held(for_the_lab(call_settings(MODEL, None)))
    prices, limits = priced((MODEL,), [], [])
    most = most_usd(len(eval_set.questions), settings, prices[MODEL])
    log.info("run_estimate", most_usd=round(most, 4), cap_usd=args.cap_usd)
    if most > args.cap_usd:
        raise run_refused("the estimate is past --cap-usd", "raise the cap")
    today = requests_today(every_history(checkout.top / HISTORY), parts.now().date())
    pacers = {
        m: ModelPacer(x, used_today=today.get(m, 0), clock=parts.clock, sleep=parts.sleep)
        for m, x in limits.items()
    }
    paced = PacedChat(
        parts.chat(args.env_file, MODEL),
        pacers=pacers,
        spend=Spend(prices=prices, cap_usd=args.cap_usd),
        input_budget=INPUT_BUDGET,
        attempts=ATTEMPTS,
        sleep=parts.sleep,
    )
    estimate = (most, args.cap_usd)
    return RecordRun(parts, checkout, out, models, eval_set, definition, settings, paced, estimate)


def _spoken(definition: Definition) -> set[str]:
    """The set's languages of questions whose call's language `definition` speaks."""
    return {language for language, tag in LANGUAGES.items() if tag in definition.languages}
