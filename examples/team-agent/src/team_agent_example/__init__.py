"""A team's own LangGraph agent given a voice by T2 Agentic Voice (D-150, D-151): the guide's page
for teams (docs/guide/team-agents.md) in code, and the agent of the owner's try.

`helpdesk.py` is the team's part, written as a team writes an agent with no thought of voice
beyond its prompt: a help desk built with LangChain's `create_agent`, three tools, and its own
approval step before its one write. `approval.py` is the team's hook that speaks that step and
decides, with the team's own model, whether the caller agreed. `app.py` plugs the agent in with
one line, `brain=TeamAgent(graph, on_pause=...)`, and makes the runtime on gpt-oss-120b on Groq;
`server.py` serves it with the dev page, `uv run poe team-agent`.
"""

# The example's loggers, which it sends to its output with the library's
# (`configure_logging(loggers=LOGGERS)`): its package's, and `__main__`, the server's own when it
# runs as `python -m team_agent_example.server`.
LOGGERS = (__name__, "__main__")
