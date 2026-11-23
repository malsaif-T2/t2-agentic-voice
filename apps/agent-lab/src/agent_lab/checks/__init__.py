"""Agent Lab's scenario checks (D-142), ported from the friend's scenario tests: a suite of
scripted calls (`suite.py`, a TOML file under apps/agent-lab/evals/checks/) played on an agent
through the library's `TextCall` (`play.py`), each turn checked in code on what the caller heard
(`expect.py`) and by a judge that reads the heard call (`judge.py`, calibrated by
`calibration.py`), the plays reported by both pass rules (`report.py`), run by `poe lab-check`
(`run.py`)."""
