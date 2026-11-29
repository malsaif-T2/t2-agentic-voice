"""`poe lab-knowledge` (plan 013's K1, K2 and K3): the documents' search's arms over the knowledge
set (apps/agent-lab/evals/knowledge/, read from the run's own tree), into a new folder, `--out`.
Its command line, its checks and each part's time and lock (`--help`) are arms_args.py's.

- **On dev**: the parts arms_args.py's `PARTS` names, all of them unless `--only` names some,
  made in order by arms_run.py: the set indexed (K3's rates), the arms' pass (K1), K2's warm
  runs, idle waits, pass while a document indexes, and the local model's starts.
- **`--record`**: the model's queries, recorded once (arms_record_run.py), each question's
  searches into `queries.json`, which a later run reads by `--queries`.
- **`--held-out --arm NAME`** (once, on the arm dev kept): the held-out questions on that arm
  alone, the report its aggregates alone (arms_held_out.py).

**Refused before anything is embedded or sent** (exit 2): the main checkout as the run's tree,
or a dirty tree (the library's `run_checkout`); an `--out` a run may not write to (`check_out`);
a `--models` that is not the local model's folder (`models_folder`); `--held-out` without
`--arm`, or `--arm` without it; `--record` with `--held-out`, `--arm`, `--queries` or `--only`,
or `--only` with `--held-out`; a set that cannot be read (eval_set.py), or its load document
missing while `indexing` runs; a `--queries` file that cannot be read or misses a question;
`EMBEDDING_BASE_URL` unset while an arm on T2's service searches (read by the lab's settings
from `--env-file` and the environment, never by uv's reading of a file, which prints a malformed
line of it); an estimate past `--cap-usd`; and the recording's own (arms_record_run.py). Exit 0
when the run is complete; 1 when an indexing embedding still fails after every wait, or a
recording is left incomplete.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence

from t2_agentic_voice import ProviderError, T2VoiceError, configure_logging, get_logger
from t2_agentic_voice.evals import check_out, run_checkout, run_refused

from agent_lab import LOGGERS
from agent_lab.knowledge import arms_args as setup
from agent_lab.knowledge.arms_parts import RunParts, base_url
from agent_lab.knowledge.arms_pass import ARMS, arm_named
from agent_lab.knowledge.arms_record_run import RecordRun, record_run
from agent_lab.knowledge.arms_run import Run
from agent_lab.knowledge.arms_timing import LOAD_FILE
from agent_lab.knowledge.eval_set import SetError, load_set

__all__ = ["RunParts", "base_url", "main"]

log = get_logger(__name__)


def _steps(args: argparse.Namespace) -> tuple[str, ...]:
    """The parts the run makes, in `PARTS`' order; refused for flags that do not go together."""
    if args.record and (args.held_out or args.arm or args.queries or args.only):
        raise run_refused(
            "--record records every question's queries, on no arm and no part",
            "give --record with --models, --out, --env-file and --cap-usd alone",
        )
    if args.held_out != (args.arm is not None):
        raise run_refused(
            "--held-out runs on one arm, and --arm only on held-out",
            "give both, the arm dev kept, or neither for dev",
        )
    if args.held_out and args.only:
        raise run_refused("--held-out runs the arm's pass alone", "drop --only")
    if args.held_out or args.record:
        return ("arms",)
    named = set(args.only or setup.PARTS)
    return tuple(part for part in setup.PARTS if part in named)


def _built(args: argparse.Namespace, parts: RunParts) -> Run | RecordRun:
    checkout = run_checkout(parts.folder, parts.git)
    out = check_out(args.out, checkout, parts.git)
    models = setup.models_folder(args.models, checkout, parts.git, parts.model_files)
    steps = _steps(args)
    try:
        eval_set = load_set(checkout.top / setup.SET_PATH)
    except SetError as error:
        raise run_refused(f"the set cannot be read ({error})", "fix it, then `poe check`") from None
    if args.record:
        return record_run(args, parts, checkout, out, models, eval_set)
    if "indexing" in steps and not (eval_set.folder / LOAD_FILE).is_file():
        raise run_refused(f"the set has no {LOAD_FILE.as_posix()}", "restore the frozen set")
    arms = (arm_named(args.arm),) if args.held_out else ARMS
    questions = eval_set.side("held-out" if args.held_out else "dev")
    queries = None
    if args.queries is not None:
        queries = setup.read_queries(args.queries, eval_set, questions)
    base = None
    if any(arm.embedder == "t2" for arm in arms) and any(step != "load" for step in steps):
        base = parts.base_url(args.env_file)
        if base is None:
            raise run_refused(
                "EMBEDDING_BASE_URL is not set, and an arm searches on T2's service",
                "set it in the environment or in the file --env-file names",
            )
    if args.cap_usd < setup.ESTIMATE_USD:
        raise run_refused("the estimate is past --cap-usd", "raise the cap")
    picked = (arms, questions, queries, base, steps)
    return Run(args, parts, checkout, out, models, eval_set, *picked)


def main(argv: Sequence[str] | None = None, *, parts: RunParts | None = None) -> int:
    """`uv run poe lab-knowledge` (the module's docstring): 0 complete, 1 failed, 2 refused."""
    args = setup.parser().parse_args(argv)
    configure_logging(loggers=LOGGERS)
    try:
        run = _built(args, parts or RunParts())
        code = asyncio.run(run.measure())
    except ProviderError as error:  # an indexing embedding still failing after every wait
        log.error("lab_knowledge_failed", kind=error.kind, details=error.details)
        return 1
    except T2VoiceError as error:
        log.error("lab_knowledge_refused", code=error.code, message=error.message)
        return 2
    log.info("lab_knowledge_ended", code=code)
    return code


if __name__ == "__main__":
    sys.exit(main())
