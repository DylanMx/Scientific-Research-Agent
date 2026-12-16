from research_agent.science import check
from research_agent.contracts import digest, dump, sha
import random
import json
import sys
from pathlib import Path


def make(
    key,
    version,
    case,
    geometry,
    method,
    params,
    seed,
    e,
    t,
    hardware,
    origin,
    source,
    status="ok",
):
    syn = origin == "SYNTHETIC"
    r = dict(
        record_id=key,
        experiment_id=method + "-" + case,
        dataset_version=version,
        case_id=case,
        geometry=geometry,
        method=method,
        method_version="1",
        parameters=params,
        seed=seed,
        hardware_id=hardware,
        protocol_id="sim-1" if syn else "mms-fd-1",
        source_id=source,
        data_origin=origin,
        created_at="2026-12-12",
        status=status,
        precision="float64",
        threads=1,
        timing="synthetic" if syn else "solve-only warm median of 5",
        relative_l2=dict(
            value=e,
            unit="ratio",
            definition="norm(error)/norm(reference)",
            aggregation="single grid",
        ),
        runtime_seconds=dict(
            value=t,
            unit="s",
            definition="solve",
            aggregation="simulated" if syn else "median",
        ),
    )
    return check(r | dict(record_digest=digest(r)))


def generate(poisson):
    rng = random.Random(1212)
    for version in ("v1", "v2"):
        for i in range(1, 151):
            g = (i - 1) // 6
            params = dict(
                amplitude=0.02 * (1 + g % 5),
                degree=g % 4 + 1,
                n=64 * (1 + g % 3),
                h=None,
            )
            e = round(rng.uniform(0.002, 0.04), 7)
            t = round(rng.uniform(0.3, 3), 5)
            if i <= 2 and version == "v1":
                e = [0.04, 0.03][i - 1]
            status = "ok"
            if i == 146:
                e = 0.0
            if i == 147:
                e = None
                status = "missing"
            if i == 148:
                e = t = None
                status = "failed"
            if i == 149:
                t = 999.0
            yield make(
                f"R{i:03}",
                version,
                "C%02d" % g,
                ["circle", "petal", "ellipse"][g % 3],
                ["PINN-sim", "gPC-sim"][i % 2],
                params,
                101 + (i - 1) % 6 // 2,
                e,
                t,
                "sim-B" if i % 30 == 0 else "sim-A",
                "SYNTHETIC",
                "rng1212",
                status,
            )
    for line in (
        (poisson / "poisson_runs.jsonl").read_text(encoding="utf8").splitlines()
    ):
        r = json.loads(line)
        yield make(
            r["record_id"],
            "v1",
            "MMS",
            "square",
            "FD5",
            dict(amplitude=0.0, degree=0, n=r["N"], h=r["h"]),
            None,
            r["relative_l2"],
            r["runtime_seconds"],
            r["hardware"],
            r["data_origin"],
            r["file_digest"],
        )


if __name__ == "__main__":
    target = Path(sys.argv[1])
    source = Path(sys.argv[2])
    rows = list(generate(source))
    with target.open("x", encoding="utf8", newline="\n") as f:
        for r in rows:
            print(dump(r), file=f)
    target.with_suffix(".json").write_text(
        dump(dict(seed=1212, sha256=sha(target.read_bytes()), count=len(rows)))
    )
    print(len(rows))
