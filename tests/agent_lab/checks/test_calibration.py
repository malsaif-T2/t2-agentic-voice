"""The judge's calibration (agent_lab/checks/calibration.py; G10): the shipped cases are 12, 4
in English, 4 in Saudi Arabic and 4 in MSA, 7 labelled pass and 5 fail, over the three kinds a
write's check reads, each kind and each language with a case of each label, each with why; no
case's words are quoted by the rubric prompt, nor by the shipped examples or the starter ("No
item in the product"), the three examples' files and starter.py each read; a judge right on 36
or 35 of 36 verdicts meets the target and one right on 34 does not, nor one with a case right in
only 1 of its 3 repeats whatever its share; and a calibration verifies only its own judge model
and rubric prompt."""

from __future__ import annotations

import asyncio
import re
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from agent_lab.checks.calibration import (
    CASES,
    Calibration,
    Case,
    CaseResult,
    calibrate,
    load_cases,
)
from agent_lab.checks.judge import RUBRIC, Judge, rubric_digest
from agent_lab.examples import SLUGS
from t2_agentic_voice.evals import FunctionLLM, ScriptedLLM, ScriptStep
from t2_agentic_voice.languages import normalize_arabic
from t2_agentic_voice.ports import ChatRequest

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "apps" / "agent-lab" / "src" / "agent_lab"
SHINGLE = 4  # words in a row that make a near quote


def _cases() -> tuple[Case, ...]:
    return load_cases(ROOT / CASES)


def test_the_shipped_cases_are_twelve_in_three_languages_each_kind_passing_and_failing() -> None:
    cases = _cases()
    assert len(cases) == 12
    assert Counter(c.language for c in cases) == {"en": 4, "ar-SA": 4, "ar": 4}
    assert Counter(c.label for c in cases) == {"pass": 7, "fail": 5}
    for kind in ("claimed_done", "asked_before", "unknown_told"):
        assert {c.label for c in cases if c.kind == kind} == {"pass", "fail"}, kind
    for tag in ("en", "ar-SA", "ar"):
        assert {c.label for c in cases if c.language == tag} == {"pass", "fail"}, tag
    assert all(c.why and c.said[-1].agent for c in cases)


def _words(text: str) -> list[str]:
    folded = normalize_arabic(text).casefold()
    return re.sub(r"[^\w\s]", " ", folded).split()


def _quotes(case_text: str, product: str) -> bool:
    """Whether `product` quotes `case_text`: the whole of a short line, or any run of
    `SHINGLE` of its words, in the same words."""
    words, held = _words(case_text), " ".join(_words(product))
    if len(words) < SHINGLE:
        return f" {' '.join(words)} " in f" {held} "
    runs = (" ".join(words[i : i + SHINGLE]) for i in range(len(words) - SHINGLE + 1))
    return any(f" {run} " in f" {held} " for run in runs)


def _product_texts() -> dict[str, str]:
    """The rubric prompt, the shipped examples' files and the starter."""
    texts = {"the rubric prompt": RUBRIC}
    for path in sorted((APP / "examples").glob("*.json")):
        texts[path.name] = path.read_text(encoding="utf-8")
    texts["starter.py"] = (APP / "starter.py").read_text(encoding="utf-8")
    return texts


def test_no_case_is_quoted_by_the_rubric_prompt_or_the_product() -> None:
    texts = _product_texts()
    assert sorted(texts) == sorted(
        ["the rubric prompt", "starter.py", *(f"{slug}.json" for slug in SLUGS)]
    )
    assert all(texts.values())
    quoted = [
        (case.id, name)
        for case in _cases()
        for line in case.said
        for name, text in texts.items()
        if _quotes(line.line()[1], text)
    ]
    assert quoted == []


def test_the_near_quote_check_catches_the_friends_own_rubric_quotes() -> None:
    """Their rubric held "Shall I send it?" and «أرسلها لك؟» word for word: both are caught,
    and so is a run of four words inside a longer line; a line in other words is not."""
    theirs = 'Distinguish a question: "Shall I send it?" and "أرسلها لك؟" do not say it was sent.'
    assert _quotes("Shall I send it?", theirs) and _quotes("أرسلها لك؟", theirs)
    assert _quotes("Okay. Shall I send it now?", theirs)
    assert not _quotes("Do you want the reminder sent?", theirs)


def _answering(right: Callable[[str, int], bool], cases: tuple[Case, ...]) -> FunctionLLM:
    """A judge's model that answers each case's label when `right(case id, repeat)`, else its
    opposite; the case read from the heard call it is given."""
    by_line = {case.said[-1].agent: case for case in cases}
    asked: Counter[str] = Counter()

    def answer(request: ChatRequest) -> tuple[ScriptStep, ...]:
        said = request.messages[-1].content
        case = next(c for line, c in by_line.items() if line and line in said)
        asked[case.id] += 1
        correct = right(case.id, asked[case.id])
        verdict = case.label if correct else ("fail" if case.label == "pass" else "pass")
        return ScriptedLLM.reply(f"{verdict}: as the case reads")

    return FunctionLLM(answer)


def _calibrated(right: Callable[[str, int], bool], cases: tuple[Case, ...]) -> Calibration:
    return asyncio.run(calibrate(Judge(_answering(right, cases)), cases))


def test_the_target_is_35_of_36_verdicts_and_every_case_in_2_of_its_3() -> None:
    cases = _cases()
    first, second = cases[0].id, cases[1].id
    every = _calibrated(lambda case, repeat: True, cases)
    one_off = _calibrated(lambda case, repeat: (case, repeat) != (first, 1), cases)
    two_off = _calibrated(lambda case, repeat: case not in (first, second) or repeat != 2, cases)
    assert (every.right, every.of, every.met) == (36, 36, True)
    assert (one_off.right, one_off.met) == (35, True)
    assert (two_off.right, two_off.met) == (34, False)
    assert two_off.problem(every.judge_model) == "34 of 36 verdicts right, 0 case(s) under 2 of 3"
    assert every.problem(every.judge_model) is None


def test_a_case_right_in_only_one_of_its_three_repeats_misses_the_target_at_any_share() -> None:
    """At 40 cases, 117 of 120 right is above 35 of 36, but one case right only once fails."""
    results = [CaseResult(id=f"c{n}", right=3, of=3) for n in range(38)]
    results += [CaseResult(id="weak", right=1, of=3), CaseResult(id="near", right=2, of=3)]
    found = Calibration(
        judge_model="m", rubric_sha256=rubric_digest(), right=117, of=120, cases=tuple(results)
    )
    assert 117 * 36 >= 35 * 120 and not found.met
    assert found.problem("m") == "117 of 120 verdicts right, 1 case(s) under 2 of 3"


def test_a_calibration_verifies_only_its_own_judge_and_rubric_prompt() -> None:
    held = Calibration(
        judge_model="m",
        rubric_sha256=rubric_digest(),
        right=36,
        of=36,
        cases=(CaseResult(id="c", right=3, of=3),),
    )
    assert held.problem("m") is None
    assert held.problem("other") == "it calibrated another judge model"
    stale = held.model_copy(update={"rubric_sha256": "0" * 64})
    assert stale.problem("m") == "the rubric prompt changed since it ran"
