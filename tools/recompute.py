"""Numerical audit from public observations, offline. Does not regenerate observations."""
from pathlib import Path
import hashlib
import json
import math
import numpy as np

def recompute():
    folder = Path('data/poisson')
    rows = [json.loads(line) for line in (folder / 'poisson_runs.jsonl').read_text().splitlines()]
    results = []
    prev = None
    if not [x['N'] for x in rows] == [15, 31, 63, 127]:
        raise ValueError("[x['N'] for x in rows] == [15, 31, 63, 127]")
    for r in rows:
        p = folder / (r['record_id'] + '.npz')
        if not hashlib.sha256(p.read_bytes()).hexdigest() == r['file_digest']:
            raise ValueError("hashlib.sha256(p.read_bytes()).hexdigest() == r['file_digest']")
        n = r['N']
        h = 1 / (n + 1)
        g = np.linspace(0, 1, n + 2)[1:-1]
        X, Y = np.meshgrid(g, g)
        exact = np.sin(np.pi * X) * np.sin(np.pi * Y)
        with np.load(p, allow_pickle=False) as f:
            u = f['u']
            if not (u.shape == (n, n) and np.allclose(exact, f['exact']) and np.allclose(g, f['grid'])):
                raise ValueError("u.shape == (n, n) and np.allclose(exact, f['exact']) and np.allclose(g, f['grid'])")
            rhs = 2 * np.pi * np.pi * exact
            if not np.allclose(f['rhs'], rhs.ravel()):
                raise ValueError("np.allclose(f['rhs'], rhs.ravel())")
        w = np.pad(u, 1)
        residual = (4 * u - w[:-2, 1:-1] - w[2:, 1:-1] - w[1:-1, :-2] - w[1:-1, 2:]) / h ** 2 - rhs
        error = float(np.linalg.norm(u - exact) / np.linalg.norm(exact))
        rel = float(np.linalg.norm(residual) / np.linalg.norm(rhs))
        if not (math.isclose(error, r['relative_l2'], rel_tol=1e-10) and rel < 1e-10):
            raise ValueError("math.isclose(error, r['relative_l2'], rel_tol=1e-10) and rel < 1e-10")
        if not math.isclose(float(np.median(r['times'])), r['runtime_seconds']):
            raise ValueError("math.isclose(float(np.median(r['times'])), r['runtime_seconds'])")
        if prev:
            order = math.log2(prev / error)
            if not (math.isclose(order, r['p'], rel_tol=1e-10, abs_tol=1e-10) and 1.8 < order < 2.2):
                raise ValueError("math.isclose(order, r['p'], rel_tol=1e-10, abs_tol=1e-10) and 1.8 < order < 2.2")
        else:
            order = None
        results.append(dict(n=n, error=error, order=order, relative_residual_check=rel))
        prev = error
    return results
if __name__ == '__main__':
    print(json.dumps(recompute(), indent=2))