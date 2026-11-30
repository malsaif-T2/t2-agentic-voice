"""The groups and documents Agent Lab keeps (plan 013, D-149): what the lifespan opens between
the saved agents and the registry, and the document routes (documents_routes.py) read on
routes.py's `Lab`, as its `knowledge`.

Its place alone for now: `KnowledgeStore`, the protocol the store implements, and
`NO_KNOWLEDGE`, the stand-in the lifespan holds until the store is opened there, which keeps
nothing and closes nothing. The store is built in this module (its groups and documents in
`knowledge.sqlite3` through index.py's file, the originals by their ids under
`<storage.var_dir>/agent-lab/documents/`), adding to the protocol what its routes read.
"""

from __future__ import annotations

from typing import Final, Protocol

__all__ = ["NO_KNOWLEDGE", "KnowledgeStore", "NoKnowledge"]


class KnowledgeStore(Protocol):
    """The groups and documents the lab keeps, as the lifespan and the routes hold them."""

    async def close(self) -> None:
        """Close what the store holds open, as the lifespan ends."""


class NoKnowledge:
    """No group kept: the stand-in until the store is opened (the module's docstring)."""

    async def close(self) -> None:
        """Nothing to close."""


NO_KNOWLEDGE: Final = NoKnowledge()
