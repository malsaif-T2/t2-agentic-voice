"""Agent Lab (D-142): a page on which anyone builds a voice agent (its languages, greetings,
instructions and tools) and talks to it, each call choosing its agent among the saved ones
(D-141), built on T2 Agentic Voice.

It uses only the library's public API, as a teammate's app would (ARCH-PUBLIC), and imports no
other app: a value of another app's it reuses is copied, with its reason.
"""

# The app's loggers, which each command sends to its output with the library's
# (`configure_logging(loggers=LOGGERS)`): its package's, which each module's
# `get_logger(__name__)` sits under, and a command's own, `__main__` when it runs as
# `python -m`.
LOGGERS = (__name__, "__main__")
