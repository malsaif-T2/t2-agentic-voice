"""The command line of `poe lab-check` (run.py), and what a run reads and checks before anything
is sent: the suite by its name, or `--judge-check` for the judge's calibration; the out folder;
the talker's model and effort, the judge's model, the cap ($10, the owner's), the keys' `.env`
(`--env-file`, the only file the keys are read from: `chat_of`), a calibration to verify the
judge with (`verified`), or `--judge-anyway`; other models' prices and limits, the input budget
and the sends of a request turned away; a play's settings (`call_settings`), the model's own
progress line on as the lab runs it unless `--model-progress-line off` (the stock lines alone,
the other arm of plan 012's G22); and the dry estimate of the run's most spend (`most_usd`). The
default model's price and limits are the owner's key's, copied from the flight app's run (an app
imports no other app), as are its parsers of a count, an amount, a price and limits, and its call
settings.
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Final, get_args

from t2_agentic_voice import LlmSettings, Providers, VoiceSettings, get_logger
from t2_agentic_voice.evals import Limits, Price, run_refused, uncertain_overlap_request
from t2_agentic_voice.ports import ChatModel

from agent_lab.checks.calibration import REPEATS, Calibration
from agent_lab.checks.judge import ASKS, JUDGE_MODEL, MAX_OUTPUT_TOKENS
from agent_lab.checks.suite import Suite
from agent_lab.voice_profile import EFFORT, GPT_OSS

log = get_logger(__name__)
OVERLAP: Final = uncertain_overlap_request("-", "-")  # the library's own request over a reply
OUTPUT_BUDGET: Final = 1024  # a request that names no most, as `PacedChat` budgets it
IDLE_S: Final = 60.0  # a play's call ends this long after the caller's last turn, as run F's
MODELS: Final = get_args(LlmSettings.model_fields["model"].annotation)
EFFORTS: Final = get_args(LlmSettings.model_fields["reasoning_effort"].annotation)
MODEL: Final = "openai/gpt-oss-120b"  # the talker's model unless named (D-074)
CAP_USD: Final = 10.0
INPUT_BUDGET: Final = 8000  # tokens a request is budgeted to read: the prompt, history, results
PRICES: Final = {MODEL: Price(input_usd=0.15, output_usd=0.60)}
LIMITS: Final = {MODEL: Limits(rpm=30, tpm=100_000, rpd=10_000)}
SUITES: Final = Path("apps") / "agent-lab" / "evals" / "checks"  # under the run's tree
# Read, never written: every app's run history at this place counts the key's day.
HISTORY: Final = Path("apps") / "agent-lab" / "evals" / "history.jsonl"
SUITE_NAME: Final = r"^[a-z0-9][a-z0-9_-]{0,63}$"


def suite_name(text: str) -> str:
    if not re.fullmatch(SUITE_NAME, text):
        raise argparse.ArgumentTypeError("give a suite's name: its file's, lowercase, no .toml")
    return text


def count(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        value = 0
    if value < 1:
        raise argparse.ArgumentTypeError("give a whole number of 1 or more")
    return value


def amount(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        value = -1.0
    if not 0 <= value < float("inf"):
        raise argparse.ArgumentTypeError("give an amount of 0 or more")
    return value


def price(text: str) -> tuple[str, Price]:
    model, equals, rest = text.partition("=")
    read, slash, written = rest.partition("/")
    if not equals or not model or not slash:
        raise argparse.ArgumentTypeError("give a price as MODEL=IN/OUT, USD per million tokens")
    return model, Price(amount(read), amount(written))


def limits(text: str) -> tuple[str, Limits]:
    model, equals, rest = text.partition("=")
    parts = rest.split("/")
    if not equals or not model or len(parts) != 3:
        raise argparse.ArgumentTypeError("give limits as MODEL=RPM/TPM/RPD")
    rpm, tpm, rpd = (count(part) for part in parts)
    return model, Limits(rpm=rpm, tpm=tpm, rpd=rpd)


def parser() -> argparse.ArgumentParser:
    made = argparse.ArgumentParser(
        prog="poe lab-check",
        description="Play a suite of Agent Lab's scenario checks, or calibrate their judge.",
    )
    what = made.add_mutually_exclusive_group(required=True)
    what.add_argument(
        "--suite", type=suite_name, help="a suite's name, its TOML file under evals/checks/"
    )
    what.add_argument("--judge-check", action="store_true", help="calibrate the judge (G10)")
    add = made.add_argument
    add("--out", type=Path, required=True, help="a new folder, under the main checkout's var/")
    add("--repeats", type=count, help="plays a scenario (the suite's own, 3 unless it says)")
    add("--model", choices=MODELS, default=MODEL, help=f"the talker's ({MODEL})")
    add("--effort", choices=EFFORTS, help=f"its reasoning effort ({EFFORT} on {GPT_OSS})")
    add("--judge-model", choices=MODELS, default=JUDGE_MODEL, help=f"the judge's ({JUDGE_MODEL})")
    add("--calibration", type=Path, help="a --judge-check's calibration.json, for the rubrics")
    add("--judge-anyway", action="store_true", help="grade the rubrics unverified")
    add("--cap-usd", type=amount, default=CAP_USD, help=f"the most it spends ({CAP_USD:g})")
    add("--env-file", type=Path, help="the .env the keys load from, the only file read")
    add("--price", type=price, action="append", default=[], metavar="MODEL=IN/OUT")
    add("--limits", type=limits, action="append", default=[], metavar="MODEL=RPM/TPM/RPD")
    add("--input-budget-tokens", type=count, default=INPUT_BUDGET)
    add("--max-attempts", type=count, default=4, help="sends of a request turned away")
    add("--demo-mcp", action="store_true", help="the write replay: the demo MCP server in process")
    add("--caller-agreed", action="store_true", help="its write tools take caller_agreed (off)")
    add(
        "--model-progress-line",
        choices=("on", "off"),
        default="on",
        help="the model's own progress line, as the lab runs it (on), or the stock lines (off)",
    )
    return made


def prices_and_limits(
    models: Sequence[str],
    given_prices: Sequence[tuple[str, Price]],
    given_limits: Sequence[tuple[str, Limits]],
) -> tuple[dict[str, Price], dict[str, Limits]]:
    """Each model's price and limits, the defaults with the command line's on top; refused
    when a model a run sends to has none."""
    prices, held_limits = PRICES | dict(given_prices), LIMITS | dict(given_limits)
    for name, held, flag in (("price", prices, "--price"), ("limits", held_limits, "--limits")):
        if lacking := sorted({m for m in models if m not in held}):
            raise run_refused(
                f"no {name} for {', '.join(lacking)}", f"give {flag} MODEL=... for each model"
            )
    return {m: prices[m] for m in models}, {m: held_limits[m] for m in models}


def models_of(args: argparse.Namespace, suite: Suite | None) -> tuple[str, ...]:
    """Every model a run sends to: the judge's alone for a calibration; else the talker's, the
    library's own overlap request's, and the judge's when the suite asks it, refused when it is
    another provider's than the talker's (one adapter serves both)."""
    if suite is None:
        return (args.judge_model,)
    if not suite.rubrics():
        return tuple(sorted({args.model, OVERLAP.model}))
    if LlmSettings.provider_of(args.judge_model) != LlmSettings.provider_of(args.model):
        raise run_refused(
            "the judge's model is another provider's than the talker's",
            "name a judge model of the talker's provider",
        )
    return tuple(sorted({args.model, OVERLAP.model, args.judge_model}))


def chat_of(env_file: Path | None, model: str) -> ChatModel:
    """The chat adapter for `model`, its keys from `env_file` and the environment alone (the
    library's `from_env`, which reads no file it is not given)."""
    keys = VoiceSettings.from_env(env_file=env_file, env="dev")
    llm = keys.llm.model_copy(update={"provider": LlmSettings.provider_of(model)})
    return Providers.chat_model(keys.model_copy(update={"llm": llm}))


def call_settings(model: str, effort: str | None, *, model_lines: bool = True) -> VoiceSettings:
    """A play's settings: the library's defaults, the talker's model the run's, its effort the
    run's or, unless given, as Agent Lab runs it (high on gpt-oss-120b, D-145, else the library's),
    a call that ends `IDLE_S` after the caller's last turn, and, without `model_lines`, the
    model's own progress line set off, which the lab's profile then keeps (voice_profile.py)."""
    llm: dict[str, object] = {"provider": LlmSettings.provider_of(model), "model": model}
    if effort is not None or model == GPT_OSS:
        llm["reasoning_effort"] = effort or EFFORT
    values: dict[str, object] = {"env": "test", "llm": llm, "limits": {"idle_s": IDLE_S}}
    if not model_lines:
        values["session"] = {"model_progress_line": False}
    return VoiceSettings.model_validate(values)


def verified(args: argparse.Namespace) -> bool:
    """Whether the calibration given verifies the judge's verdicts; refused when not, unless
    `--judge-anyway` (then False, the verdicts unverified)."""
    problem: str | None = "no calibration was given (--calibration)"
    if args.calibration is not None:
        try:
            given = Calibration.model_validate_json(args.calibration.read_bytes())
            problem = given.problem(args.judge_model)
        except (OSError, ValueError):  # no such file, or pydantic's error, which is one
            problem = "the calibration given cannot be read"
    if problem is None:
        return True
    if args.judge_anyway:
        log.warning("judge_unverified", reason=problem)
        return False
    raise run_refused(
        f"the suite asks the judge, which is not calibrated: {problem}",
        "run `poe lab-check --judge-check` with this judge, or pass --judge-anyway",
    )


def most_usd(
    args: argparse.Namespace,
    suite: Suite | None,
    cases: int,
    settings: VoiceSettings,
    prices: dict[str, Price],
) -> float:
    """The most a run spends: for each play, each turn's most talker requests and an overlap's
    request for each turn said over the agent; two judge requests a verdict; each request
    reading the input budget and writing its model's most."""
    read = args.input_budget_tokens
    verdicts = cases * REPEATS if suite is None else suite.rubrics()
    most = (
        verdicts * ASKS * prices[args.judge_model].of(read, MAX_OUTPUT_TOKENS) if verdicts else 0.0
    )
    if suite is None:
        return most
    llm = settings.llm
    talker = prices[llm.model].of(read, llm.max_output_tokens)
    overlap = prices[OVERLAP.model].of(read, OVERLAP.max_output_tokens or OUTPUT_BUDGET)
    for scenario in suite.scenarios:
        over = sum(turn.during is not None for turn in scenario.turns)  # said over a reply
        asked = len(scenario.turns) * llm.max_requests_per_turn * talker + over * overlap
        most += suite.repeats * asked
    return most
