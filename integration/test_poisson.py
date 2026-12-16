import json
import numpy as np
import pytest
from pathlib import Path
from experiments.poisson.solve import problem
from scipy.sparse.linalg import spsolve


def test_tiny():
    a, b, x, g, h = problem(2)
    assert np.allclose(
        a.toarray(),
        9 * np.array([[4, -1, -1, 0], [-1, 4, 0, -1], [-1, 0, 4, -1], [0, -1, -1, 4]]),
    )
    assert np.allclose(x, 0.75) and np.allclose(b, 1.5 * np.pi**2)
    assert np.allclose(np.linalg.solve(a.toarray(), b), spsolve(a, b))
    assert np.linalg.eigvalsh(a.toarray()).min() > 0


def test_study():
    prev = None
    p = Path("data/poisson")
    for line in (p / "poisson_runs.jsonl").read_text().splitlines():
        r = json.loads(line)
        n = r["N"]
        h = 1 / (n + 1)
        z = np.load(p / (r["record_id"] + ".npz"), allow_pickle=False)
        u = z["u"]
        x = np.linspace(0, 1, n + 2)
        s = np.sin(np.pi * x)
        exact = np.outer(s, s)[1:-1, 1:-1]
        assert np.allclose(z["exact"], exact)
        e = np.linalg.norm(u - exact) / np.linalg.norm(exact)
        assert e == pytest.approx(r["relative_l2"], rel=1e-10)
        assert r["nnz"] == 5 * n * n - 4 * n and len(r["times"]) == 5
        padded = np.pad(u, 1)
        residual = (
            4 * u
            - padded[:-2, 1:-1]
            - padded[2:, 1:-1]
            - padded[1:-1, :-2]
            - padded[1:-1, 2:]
        ) / h**2 - 2 * np.pi**2 * exact
        assert np.linalg.norm(residual) / np.linalg.norm(exact) < 1e-9
        if n > 15:
            assert r["p"] == pytest.approx(np.log2(prev / e)) and 1.8 <= r["p"] <= 2.2
        prev = e
