"""The local embedder on the real model (agent_lab/knowledge/embed_local.py, D-149), opt-in: it
runs only when `FOLDER_VARIABLE` names the model's folder (the one apps/agent-lab/HOSTING.md's
section "The local model's folder" describes), so never in the gate's default run, and it only
reads that folder. Its two files are checked by their SHA-256, the model loaded, and the export's
reference texts beside them, each on its side with its prefix taken off, embedded within 1e-5 of
torch's vectors of them."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Final

import numpy as np
import pytest
from agent_lab.knowledge.embed_local import DIMENSION, PREFIXES, load_local

FOLDER_VARIABLE: Final = "LOCAL_EMBEDDER_FOLDER"
_NAMED: Final = os.environ.get(FOLDER_VARIABLE, "")


@pytest.mark.integration
@pytest.mark.skipif(not _NAMED, reason=f"{FOLDER_VARIABLE} names no local model's folder")
def test_the_real_model_embeds_the_reference_texts_as_torch_did() -> None:
    folder = Path(_NAMED)
    texts: list[str] = json.loads((folder / "reference_texts.json").read_text(encoding="utf-8"))
    expected = np.load(folder / "reference_vectors.npy")

    async def run() -> np.ndarray:
        embedder = await load_local(folder)
        vectors = []
        for text in texts:
            if text.startswith(PREFIXES["query"]):
                vectors.append(await embedder.query(text.removeprefix(PREFIXES["query"])))
            else:
                passage = text.removeprefix(PREFIXES["passage"])
                vectors.append((await embedder.documents([passage]))[0])
        return np.stack(vectors)

    found = asyncio.run(run())
    assert found.shape == expected.shape == (len(texts), DIMENSION)
    assert float(np.abs(found - expected).max()) < 1e-5
