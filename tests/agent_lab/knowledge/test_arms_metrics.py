"""K1's metrics by arm (agent_lab/knowledge/arms_metrics.py, plan 013) and held-out's aggregates
(arms_held_out.py), on fixed searches: hit@k for k = 1 to 5 over the answerable questions scored,
a no-search question a miss on the model's queries and counted apart, a question a provider
failure left out not scored; the characters read at each k and returned; the top-1 margins of
the answerable questions apart from those with no answer; an arm's times without its first
search. Held-out's groups by language, type and kind, each under 5 items pooled into "other",
"other" left out when as small, and nothing in them naming a question."""

from __future__ import annotations

from dataclasses import asdict

import pytest
from agent_lab.knowledge.arms_held_out import OTHER, aggregates
from agent_lab.knowledge.arms_metrics import arm_metrics, ranks, search_ms
from agent_lab.knowledge.arms_pass import Pass, Searched
from agent_lab.knowledge.eval_set import Kind, Language, Question


def _question(name: str, *, answerable: bool = True, language: Language = "english") -> Question:
    if not answerable:
        return Question(
            id=name,
            language=language,
            text="Made up?",
            document="",
            facts=(),
            kinds=("no_answer",),
            not_covered="none.01",
        )
    return Question(
        id=name,
        language=language,
        text="Made up?",
        document="doc",
        facts=(f"{name}.f",),
        kinds=("direct",),
        span="made up",
    )


QUESTIONS = (
    _question("q1"),
    _question("q2"),
    _question("q3"),
    _question("q4"),
    _question("n1", answerable=False),
)
EXPECTED = {"q1": ("c1",), "q2": ("c2", "c3"), "q3": ("c4",), "q4": ("c1",)}
SIZES = {"c1": 100, "c2": 200, "c3": 300, "c4": 400, "c5": 500}


def _search(question: str, *chunks: str, variant: str = "asked", ms: float = 1.0) -> Searched:
    hits = tuple((chunk, 1.0 - 0.1 * n) for n, chunk in enumerate(chunks))
    return Searched(question, variant, "H-local", hits, ms)  # type: ignore[arg-type]


def _pass() -> Pass:
    found = Pass()
    found.searched = [
        _search("q1", "c1", "c2", ms=50.0),  # rank 1
        _search("q2", "c5", "c4", "c3"),  # rank 3
        _search("q3", "c5"),  # a miss, one hit alone
        _search("q4", "c2", "c1"),  # rank 2
        _search("n1", "c5", "c4"),
        _search("q1", "c2", "c1", variant="model"),  # rank 2
        _search("q4", "c1", variant="model"),  # rank 1
        _search("n1", "c4", "c5", "c1", variant="model"),
    ]
    found.no_search = {"q2"}  # a miss on the model's queries
    found.failed = {("q3", "model")}  # left out of the model's queries
    return found


def test_hit_at_k_counts_the_answerable_questions_scored() -> None:
    asked = arm_metrics(_pass(), QUESTIONS, EXPECTED, SIZES, "H-local", "asked")
    assert (asked.scored, asked.hits, asked.no_search) == (4, (1, 2, 3, 3, 3), 0)
    assert asked.rate(5) == 0.75
    model = arm_metrics(_pass(), QUESTIONS, EXPECTED, SIZES, "H-local", "model")
    assert (model.scored, model.hits, model.no_search) == (3, (1, 2, 2, 2, 2), 1)
    assert ranks(_pass(), QUESTIONS, EXPECTED, "H-local", "model") == {"q1": 2, "q2": None, "q4": 1}


def test_the_characters_read_and_returned_and_the_margins() -> None:
    asked = arm_metrics(_pass(), QUESTIONS, EXPECTED, SIZES, "H-local", "asked")
    # The answerable searches' first k passages: q1 100/300, q2 500/900/1200, q3 500, q4 200/300.
    assert asked.chars == (350.0, 400.0, 400.0, 400.0, 400.0)
    every = sorted([300, 1200, 500, 300, 900])
    assert asked.returned is not None and asked.returned[0] == 500.0
    assert asked.returned[1] == pytest.approx(every[3] + 0.6 * (every[4] - every[3]))
    margins = asked.answerable_margin
    assert margins is not None and margins.p50 == pytest.approx(0.1)  # q3 has one hit alone
    assert asked.no_answer_margin is not None and asked.no_answer_margin.p10 == pytest.approx(0.1)


def test_an_arms_times_leave_its_first_search_out() -> None:
    assert search_ms(_pass(), "H-local") == [1.0] * 7
    assert search_ms(_pass(), "L") == []


def _many(prefix: str, n: int, language: Language, kinds: tuple[Kind, ...]) -> list[Question]:
    return [
        Question(
            id=f"{prefix}{at}",
            language=language,
            text="Made up?",
            document=prefix,
            facts=(f"{prefix}{at}.f",),
            kinds=kinds,
            span="made up",
        )
        for at in range(n)
    ]


def test_held_out_shows_groups_of_five_items_or_more_and_pools_the_rest() -> None:
    questions = [
        *_many("pdf", 6, "saudi", ("direct", "number_or_name")),
        *_many("doc", 3, "msa", ("paraphrase",)),
        *_many("md", 2, "english", ("direct", "cross_language")),
        *_many("odd", 1, "english", ("direct",)),
        _question("none", answerable=False),
    ]
    item_of = {q.id: q.id for q in questions} | {"pdf1": "pdf0"}  # two questions, one item
    types = {"pdf": "pdf", "doc": "docx", "md": "markdown", "odd": "markdown"}
    hit = {q.id: 1 for q in questions if q.answerable} | {"pdf0": None, "doc0": 6}
    shown = aggregates(questions, item_of, {"asked": hit, "model": hit}, types)
    groups = {(g.breakdown, g.name): (g.items, g.questions, dict(g.hits)) for g in shown}
    assert groups == {
        ("language", "saudi"): (5, 6, {"asked": 5, "model": 5}),
        ("language", OTHER): (6, 6, {"asked": 5, "model": 5}),  # msa 3 and english 3, pooled
        ("type", "pdf"): (5, 6, {"asked": 5, "model": 5}),
        ("type", OTHER): (6, 6, {"asked": 5, "model": 5}),  # docx 3, markdown 3
        ("kind", "direct"): (8, 9, {"asked": 8, "model": 8}),
        ("kind", "number_or_name"): (5, 6, {"asked": 5, "model": 5}),
        # paraphrase 3 and cross_language 2: pooled into 5 items
        ("kind", OTHER): (5, 5, {"asked": 4, "model": 4}),
    }
    held = repr([asdict(group) for group in shown])
    assert not any(q.id in held for q in questions)


def test_a_question_a_variant_left_out_is_not_counted_and_a_small_other_is_left_out() -> None:
    questions = [*_many("pdf", 5, "saudi", ("direct",)), *_many("doc", 6, "msa", ("direct",))]
    item_of = {q.id: q.id for q in questions}
    types = {"pdf": "pdf", "doc": "docx"}
    asked = {q.id: 1 for q in questions}
    model = {q.id: 1 for q in questions if q.id != "pdf0"}  # pdf0 failed on the model's queries
    shown = aggregates(questions, item_of, {"asked": asked, "model": model}, types)
    groups = {(g.breakdown, g.name): g.questions for g in shown}
    # saudi and pdf keep 4 items each, pooled alone into an other of 4: left out
    assert groups == {("language", "msa"): 6, ("type", "docx"): 6, ("kind", "direct"): 10}
