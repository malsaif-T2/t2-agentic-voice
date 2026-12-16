"""Our talker in front of a slow worker (plan 020; docs/guide/talker-and-worker.md): one voice that
takes every word, spoken or typed, and a pretend browsing job behind it, to judge the rhythm and
the wording before a real web agent takes the pretend one's place. `uv run poe worker-desk`
serves it on 127.0.0.1:7874 (server.py).

- `worker.py`, with the shapes in `shapes.py`: the pretend web agent, played by a script
  (`ScriptedPlayer`, the tests') or by a chat model (`model_player.py`). It works on one job,
  asks, waits for a yes, follows changes, and never speaks to the person.
- `desk.py`: plain code, no model, between the worker and the talker. It knows the one job and
  what the person was told of it (`news.py`), writes the note the talker reads (`board.py`),
  sends each order once the person's turn has really ended (`orders.py`), carried in one of three
  wordings (`words.py`), and rings when there is news.
- `agent.py`, with `tools.py`: the talker, a `VoiceAgent` with a board.
- `server.py`, with `voices.py`, `routes.py` and `profile.py`: the page, its routes and the voice.
"""

# The example's loggers, which it sends to its output with the library's
# (`configure_logging(loggers=LOGGERS)`): its package's, and `__main__`, the server's own.
LOGGERS = (__name__, "__main__")
