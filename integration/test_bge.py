import numpy as np
import pytest
from research_agent.rag import build, load, embed, exact, ingest
from research_agent.contracts import Error


def test_real(tmp_path):
    docs, blocks = ingest()
    assert (
        len(docs) == 16
        and sum(len(x["diagnostics"]) for x in docs if x["license"] == "CC BY 4.0")
        == 13
    )
    r = build(tmp_path)
    q = embed(["Poisson 的网格加密", "为什么要做制造解检验"], True)
    assert q.shape == (2, 512) and np.max(abs(exact(r.x, q)[0] - q @ r.x.T)) < 1e-5
    assert len(r.search("误差范数", 100)) <= 16
    (tmp_path / r.snapshot / "vectors.npy").write_bytes(b"broken")
    with pytest.raises(Error, match="INDEX_CORRUPT"):
        load(tmp_path)
