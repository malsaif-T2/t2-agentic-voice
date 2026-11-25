"""`poe lab-check` (D-142): a suite of Agent Lab's scenario checks played on its agent (play.py),
a shipped example or an exported agent's file built as a saved agent is and held in its Arabic
register (agents.py), on Agent Lab's voice profile (voice_profile.py) under `env` test, each
scenario its repeats on the system clock with the real talker (`--model`, gpt-oss-120b at
`--effort` high unless given, as the lab runs it, D-145; the model's own progress line on unless
`--model-progress-line off`), checked in code and by the judge, kept
in `--out` (one JSON line a play, `plays.jsonl`; `scorecard.json` and `report.txt`, report.py);
or, with `--judge-check`, the
judge's calibration on judge_cases.toml (calibration.py), kept as `calibration.json`, which a
later suite run is given (`--calibration`) to verify its rubric verdicts. Its command line, and
what a run checks before it sends anything, are run_args.py's.

**Refused before anything is sent** (exit 2): the main checkout as the run's tree, or a dirty
tree (the library's `run_checkout`); an `--out` a run may not write to (`check_out`); a suite or
the cases that cannot be read (read from the run's own tree, so a run measures its commit); an
agent the agent source cannot build (agents.py); a suite that asks the judge while no
calibration given verifies it (none, another judge model, another rubric prompt, or below the
target) unless `--judge-anyway`, its verdicts then marked unverified; a model with no price or
limits; a chat model that cannot be built (its keys from `--env-file` and the environment alone,
never from a `.env` the run finds itself); `--caller-agreed` without `--demo-mcp`.

**The write replay** (`--demo-mcp`, plan 012's G9): the agent is built by the write replay's
source (replay.py: the demo MCP server served in process for the run, the agent's tools at its
address calling it through Agent Lab's pool, its write tools behind the rail, with `caller_agreed`
when `--caller-agreed`), each play through its hook; its plays' write counts are kept as
`writes.json` and told after the report (write_counts.py).

**Then** the dry estimate of the run's most spend is logged, and every request, the talker's,
the library's own overlap requests and the judge's, goes through the library's `PacedChat`,
under `--cap-usd` ($10) and each model's limits, the day's requests counted from every app's run
history (`requests_today`; this run writes none), what it spent logged at its end. A suite past
its cap, or the key's day, stops before its next play, the play it stopped in dropped, and its
report says so. Exit 0 when the run is complete (a calibration, when it met its target), 1 when
it is not.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from t2_agentic_voice import T2VoiceError, VoiceSettings, configure_logging, get_logger
from t2_agentic_voice.evals import (
    CapReachedError,
    DailyLimitError,
    Git,
    ModelPacer,
    PacedChat,
    RunClock,
    RunSleep,
    Spend,
    check_out,
    every_history,
    requests_today,
    run_checkout,
    run_git,
    run_refused,
)
from t2_agentic_voice.ports import ChatModel

from agent_lab import LOGGERS
from agent_lab.checks import run_args as setup
from agent_lab.checks import write_counts
from agent_lab.checks.agents import AgentSource, PlayedAgent, lab_agent
from agent_lab.checks.calibration import CASES, Case, calibrate, load_cases
from agent_lab.checks.judge import Judge
from agent_lab.checks.play import ClockKind, SuitePlay, play_suite
from agent_lab.checks.record import PlayRecord
from agent_lab.checks.replay import DemoServed
from agent_lab.checks.report import Stopped, lines, scorecard
from agent_lab.checks.suite import Suite, SuiteError, load_suite
from agent_lab.voice_profile import for_the_lab

log = get_logger(__name__)


def _here() -> Path:
    return Path(__file__).resolve().parent


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class RunParts:
    """What a run is built from, each replaceable by a test's fake: the folder whose checkout
    runs, `git`, the chat adapter, the agent source (Agent Lab's agents), the write replay's
    source given whether `caller_agreed` is on (`served`, replay.py's), the profile a play's
    settings pass through (Agent Lab's, voice_profile.py), the clock its calls are held on (the
    system's: a test's may be virtual), and the run's own clocks."""

    folder: Path = field(default_factory=_here)
    git: Git = run_git
    chat: Callable[[Path | None, str], ChatModel] = setup.chat_of
    agents: AgentSource = lab_agent
    served: Callable[[bool], AgentSource] = DemoServed
    profile: Callable[[VoiceSettings], VoiceSettings] = for_the_lab
    calls: ClockKind = "system"
    now: Callable[[], datetime] = _now
    clock: RunClock = time.perf_counter
    sleep: RunSleep = asyncio.sleep


def _write(path: Path, text: str) -> None:
    path.write_bytes(text.encode("utf-8"))


@dataclass
class _Run:
    """One run, built and checked (`_built`), then made (`measure`): a calibration of the
    judge on `cases`, or the plays of `suite` on `agent`."""

    args: argparse.Namespace
    out: Path
    paced: PacedChat
    settings: VoiceSettings
    cases: tuple[Case, ...] = ()
    suite: Suite | None = None
    played: PlayedAgent | None = None
    verified: bool | None = None
    calls: ClockKind = "system"
    records: list[PlayRecord] = field(default_factory=list)

    async def measure(self) -> int:
        try:
            if self.suite is None or self.played is None:
                return await self._calibrate()
            return await self._play(self.suite, self.played)
        except (CapReachedError, DailyLimitError):  # a calibration's request, raised to it
            log.warning("run_stopped", stopped=self.paced.stopped)
            return 1
        finally:
            log.info("run_spent", spent_usd=round(self.paced.spend.cost_usd(), 4))
            await self.paced.aclose()
            if self.played is not None and self.played.close is not None:
                await self.played.close()

    async def _calibrate(self) -> int:
        found = await calibrate(Judge(self.paced, self.args.judge_model), self.cases)
        _write(self.out / "calibration.json", found.model_dump_json(indent=2) + "\n")
        log.info("calibration_done", right=found.right, of=found.of, met=found.met)
        return 0 if found.met else 1

    async def _play(self, suite: Suite, played: PlayedAgent) -> int:
        how = SuitePlay(
            llm=self.paced,
            settings=self.settings,
            clock=self.calls,
            judge=Judge(self.paced, self.args.judge_model) if suite.rubrics() else None,
            verified=bool(self.verified),
            stopped=lambda: self.paced.stopped is not None,
            hook=played.hook,
        )
        stopped: Stopped | None = None
        try:
            await play_suite(suite, played.agent, how, done=self._kept)
            stopped = self.paced.stopped
        except (CapReachedError, DailyLimitError):  # a judge's request, raised to its caller
            stopped = self.paced.stopped
        except (KeyboardInterrupt, asyncio.CancelledError):
            stopped = "interrupted"
        card = scorecard(
            self.args.suite, suite, self.records, verified=self.verified, stopped=stopped
        )
        told = lines(card)
        if any(record.writes is not None for record in self.records):
            counts = write_counts.counted(suite, self.records)
            _write(self.out / "writes.json", counts.model_dump_json(indent=2) + "\n")
            told += write_counts.lines(counts)
        _write(self.out / "scorecard.json", card.model_dump_json(indent=2) + "\n")
        _write(self.out / "report.txt", "\n".join(told) + "\n")
        for each in card.scenarios:
            log.info(
                "scenario_result",
                scenario=each.scenario,
                passed=each.passed,
                of=each.of,
                k_of_n=each.k_of_n,
                all_n=each.all_n,
            )
        log.info("suite_done", plays=card.plays, passed=card.passed, stopped=stopped)
        return 0 if stopped is None else 1

    def _kept(self, record: PlayRecord) -> None:
        self.records.append(record)
        with (self.out / "plays.jsonl").open("ab") as kept:
            kept.write((record.model_dump_json() + "\n").encode("utf-8"))
        log.info("play_done", scenario=record.scenario, repeat=record.repeat, passed=record.passed)


def _read(args: argparse.Namespace, top: Path) -> tuple[tuple[Case, ...], Suite | None]:
    """The calibration's cases, or the suite (its repeats the command line's when given), read
    from the run's tree; refused when they cannot be read."""
    try:
        if args.judge_check:
            return load_cases(top / CASES), None
        suite = load_suite(top / setup.SUITES / f"{args.suite}.toml")
    except SuiteError as error:
        raise run_refused(f"it cannot be read ({error})", "fix it, then `poe check`") from None
    if args.repeats is not None:
        suite = suite.model_copy(update={"repeats": args.repeats})
    return (), suite


def _built(args: argparse.Namespace, parts: RunParts) -> _Run:
    checkout = run_checkout(parts.folder, parts.git)
    out = check_out(args.out, checkout, parts.git)
    cases, suite = _read(args, checkout.top)
    if args.caller_agreed and not args.demo_mcp:
        raise run_refused("--caller-agreed is the write replay's switch", "add --demo-mcp")
    source = parts.served(args.caller_agreed) if args.demo_mcp else parts.agents
    played = None if suite is None else source(suite.agent)
    try:
        return _made(args, parts, checkout.top, out, (cases, suite, played))
    except BaseException:
        if played is not None and played.close is not None:  # what its source opened
            asyncio.run(played.close())
        raise


def _made(
    args: argparse.Namespace,
    parts: RunParts,
    top: Path,
    out: Path,
    read: tuple[tuple[Case, ...], Suite | None, PlayedAgent | None],
) -> _Run:
    """The run of what `_built` read: its settings, estimate, pacing and chat model."""
    cases, suite, played = read
    verified = setup.verified(args) if suite is not None and suite.rubrics() else None
    lines = args.model_progress_line == "on"
    settings = parts.profile(setup.call_settings(args.model, args.effort, model_lines=lines))
    if played is not None:  # its calls held in its register, as a call of it is (agents.py)
        settings = played.held(settings)
    prices, limits = setup.prices_and_limits(setup.models_of(args, suite), args.price, args.limits)
    most = setup.most_usd(args, suite, len(cases), settings, prices)
    log.info("run_estimate", most_usd=round(most, 4), cap_usd=args.cap_usd)
    began = parts.now()
    today = requests_today(every_history(top / setup.HISTORY), began.date())
    pacers = {
        m: ModelPacer(x, used_today=today.get(m, 0), clock=parts.clock, sleep=parts.sleep)
        for m, x in limits.items()
    }
    spend = Spend(prices=prices, cap_usd=args.cap_usd)
    inner = parts.chat(args.env_file, args.judge_model if suite is None else args.model)
    paced = PacedChat(
        inner,
        pacers=pacers,
        spend=spend,
        input_budget=args.input_budget_tokens,
        attempts=args.max_attempts,
        sleep=parts.sleep,
    )
    out.mkdir(parents=True)
    return _Run(args, out, paced, settings, cases, suite, played, verified, parts.calls)


def main(argv: Sequence[str] | None = None, *, parts: RunParts | None = None) -> int:
    """`uv run poe lab-check` (the module's docstring): 0 complete, 1 not, 2 refused."""
    args = setup.parser().parse_args(argv)
    configure_logging(loggers=LOGGERS)
    try:
        run = _built(args, parts or RunParts())
    except T2VoiceError as error:
        log.error("lab_check_refused", code=error.code, message=error.message)
        return 2
    try:
        code = asyncio.run(run.measure())
    except KeyboardInterrupt:
        log.warning("run_interrupted")
        code = 1
    log.info("lab_check_ended", code=code)
    return code


if __name__ == "__main__":
    sys.exit(main())
