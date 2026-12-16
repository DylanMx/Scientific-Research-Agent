"""MMS, C-order, unit square. Keep repeated times separate from measured errors."""

from pathlib import Path
import numpy as np
import scipy
import platform
import time
import csv
import math
import sys
from scipy.sparse import diags, kronsum
from scipy.sparse.linalg import spsolve
from threadpoolctl import threadpool_limits
from research_agent.contracts import dump, sha


def problem(n):
    h = 1 / (n + 1)
    # 一个坐标上的负二阶差分。行主序时，两个方向的邻点偏移分别为 1、N。
    t = diags([-1.0, 2.0, -1.0], [-1, 0, 1], shape=(n, n), format="csr")
    a = (kronsum(t, t, format="csr") / (h * h)).tocsc()
    grid = h * np.arange(1, n + 1, dtype=float)
    s = np.sin(np.pi * grid)
    exact = np.outer(s, s).ravel(order="C")
    return a, 2 * np.pi**2 * exact, exact, grid, h


def solve(n, target):
    a, b, exact, grid, h = problem(n)
    elapsed = []
    with threadpool_limits(limits=1):
        spsolve(a, b)
        for _ in range(5):
            start = time.perf_counter_ns()
            u = spsolve(a, b)
            elapsed.append((time.perf_counter_ns() - start) * 1e-9)
    absolute = h * np.linalg.norm(u - exact)
    rel = absolute / (h * np.linalg.norm(exact))
    residual = np.linalg.norm(a @ u - b)
    if not (np.isfinite(u).all() and math.isfinite(rel) and rel >= 0 and residual / np.linalg.norm(b) < 1e-10):
        raise ValueError('NONFINITE_OR_RESIDUAL')
    name = "P%03d" % n
    f = target / (name + ".npz")
    np.savez_compressed(
        f, grid=grid, u=u.reshape(n, n), exact=exact.reshape(n, n), rhs=b
    )
    q1, median, q3 = np.percentile(elapsed, [25, 50, 75])
    return dict(
        record_id=name,
        N=n,
        h=h,
        shape=list(a.shape),
        nnz=a.nnz,
        absolute_l2=float(absolute),
        relative_l2=float(rel),
        residual=float(residual),
        relative_residual=float(residual / np.linalg.norm(b)),
        runtime_seconds=float(median),
        q1=float(q1),
        q3=float(q3),
        times=elapsed,
        solver="scipy.sparse.linalg.spsolve",
        threads=1,
        precision="float64",
        scipy=scipy.__version__,
        numpy=np.__version__,
        hardware=platform.processor(),
        data_origin="MEASURED_NUMERICAL",
        dataset_version="v1",
        file_digest=sha(f.read_bytes()),
        p=None,
    )


def main(target):
    target.mkdir(parents=True, exist_ok=False)
    rows = [solve(n, target) for n in (15, 31, 63, 127)]
    for a, b in zip(rows, rows[1:]):
        b["p"] = math.log(a["relative_l2"] / b["relative_l2"]) / math.log(
            a["h"] / b["h"]
        )
    with (target / "poisson_runs.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    (target / "poisson_runs.jsonl").write_text(
        "".join(dump(r) + "\n" for r in rows), encoding="utf8"
    )
    print([(r["N"], r["relative_l2"], r["p"], r["runtime_seconds"]) for r in rows])
    if len(rows)!=4 or not all(1.8 <= r["p"] <= 2.2 for r in rows[-2:]):
        raise ValueError("CONVERGENCE_CHECK")
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6.8, 3.6), layout="constrained")
    h = np.array([x["h"] for x in rows])
    y = [x["relative_l2"] for x in rows]
    ax.loglog(h, y, "o-", lw=2, color="#006c79", label="Measured relative L2")
    ax.loglog(h, 1.8 * h**2, "--", color="#d16026", label="Reference slope 2")
    ax.set(xlabel="Grid spacing h", ylabel="Relative L2 (dimensionless)")
    ax.grid(alpha=0.2, which="both")
    ax.legend()
    fig.savefig(target / "convergence.png", dpi=190)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
