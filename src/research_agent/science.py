"""Versioned facts. All calculations use rows selected by the application."""

from pathlib import Path
from decimal import Decimal, localcontext, DecimalException, ROUND_HALF_EVEN
from contextlib import closing
from typing import Literal
import sqlite3
import json
import statistics
import math
from pydantic import Field
from .contracts import Schema, require, digest, dump, sha
from .tasks import Ref, Version, Filters


class Params(Schema):
    amplitude: float = Field(ge=0)
    degree: int = Field(ge=0)
    n: int = Field(gt=0)
    h: float | None = None


class Entry(Schema):
    value: float | None = Field(ge=0)
    unit: Literal["ratio", "s"]
    definition: str
    aggregation: str


class Record(Schema):
    experiment_id: str
    record_id: Ref
    dataset_version: Version
    case_id: str
    geometry: str
    method: str
    method_version: str
    parameters: Params
    seed: int | None
    relative_l2: Entry
    runtime_seconds: Entry
    hardware_id: str
    protocol_id: str
    source_id: str
    data_origin: Literal["SYNTHETIC", "MEASURED_NUMERICAL"]
    created_at: str
    status: Literal["ok", "missing", "failed"]
    precision: str
    threads: int
    timing: str
    record_digest: str


def check(row):
    Record.model_validate(row)
    require(
        digest({k: v for k, v in row.items() if k != "record_digest"})
        == row["record_digest"],
        "RECORD_DIGEST",
    )
    require(
        row["relative_l2"]["unit"] == "ratio" and row["runtime_seconds"]["unit"] == "s",
        "UNIT",
    )
    return row


class Library:
    def __init__(self, path, source=Path("data/records.jsonl")):
        self.path = Path(path)
        raw = source.read_bytes()
        self.version = sha(raw)
        require(
            self.version
            == json.loads(source.with_suffix(".json").read_text())["sha256"],
            "SNAPSHOT_MISMATCH",
        )
        self.authority = {}
        self.catalog = {}
        with closing(sqlite3.connect(self.path, timeout=10)) as c, c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("""CREATE TABLE IF NOT EXISTS experiments(record TEXT, version TEXT, case_id TEXT,
                geometry TEXT, method TEXT, seed INTEGER, body TEXT,PRIMARY KEY(record,version))""")
            existing = c.execute("SELECT count(*) FROM experiments").fetchone()[0]
            for line in raw.splitlines():
                r = check(json.loads(line))
                key = r["record_id"], r["dataset_version"]
                require(key not in self.authority, "DUPLICATE_RECORD")
                self.catalog[key] = r
                self.authority[key] = r["record_digest"]
                if not existing:
                    c.execute(
                        "INSERT INTO experiments VALUES(?,?,?,?,?,?,?)",
                        (
                            *key,
                            r["case_id"],
                            r["geometry"],
                            r["method"],
                            r["seed"],
                            dump(r),
                        ),
                    )
            require(existing in (0, len(self.authority)), "DATA_MISMATCH")

    def query(
        self,
        version,
        record=None,
        case=None,
        geometry=None,
        method=None,
        seed=None,
        limit=10,
        offset=0,
    ):
        require(
            version in ("v1", "v2")
            and type(limit) is int
            and 1 <= limit <= 30
            and type(offset) is int
            and 0 <= offset <= 500,
            "BAD_FILTER",
        )
        clauses = ["version=?"]
        params = [version]
        for key, value in [
            ("record", record),
            ("case_id", case),
            ("geometry", geometry),
            ("method", method),
            ("seed", seed),
        ]:
            if value is not None:
                clauses.append(key + "=?")
                params.append(value)
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute(
                "SELECT body FROM experiments WHERE "
                + " AND ".join(clauses)
                + " ORDER BY record LIMIT ? OFFSET ?",
                (*params, limit, offset),
            ).fetchall()
        result = [check(json.loads(x[0])) for x in rows]
        for r in result:
            require(
                self.authority.get((r["record_id"], version)) == r["record_digest"]
                and r["dataset_version"] == version
                and (record is None or r["record_id"] == record)
                and all(
                    value is None or r[key] == value
                    for key, value in (
                        ("case_id", case),
                        ("geometry", geometry),
                        ("method", method),
                        ("seed", seed),
                    )
                ),
                "RECORD_MISMATCH",
            )
        if (
            record
            and offset == 0
            and all(v is None for v in (case, geometry, method, seed))
        ):
            require(
                bool(result) == ((record, version) in self.authority), "RECORD_MISMATCH"
            )
        return result

    def page(self, version, filters, limit=4, offset=0):
        require(
            version in ("v1", "v2")
            and type(limit) is int
            and 1 <= limit <= 12
            and type(offset) is int
            and 0 <= offset <= 500,
            "BAD_FILTER",
        )
        params = Filters.model_validate(filters).model_dump(exclude_none=True)
        names = {"record": "record_id", "case": "case_id"}
        clauses = ["version=?"]
        args = [version]
        for k, value in params.items():
            field = (
                "json_extract(body,'$.parameters." + k + "')"
                if k in ("degree", "n", "amplitude")
                else ("case_id" if k == "case" else k)
            )
            clauses.append(field + "=?")
            args.append(value)
        # 清单独立复核命中集合，不能把损坏的索引或漏页解释为没有实验。
        expected = sorted(
            i
            for (i, v), r in self.catalog.items()
            if v == version
            and all(
                r.get(names.get(k, k), r["parameters"].get(k)) == value
                for k, value in params.items()
            )
        )
        with closing(sqlite3.connect(self.path)) as db:
            raw = db.execute(
                "SELECT record,body FROM experiments WHERE "
                + " AND ".join(clauses)
                + " ORDER BY record",
                args,
            ).fetchall()
        require([x[0] for x in raw] == expected, "RECORD_MISMATCH")
        records = []
        for i, body in raw[offset : offset + limit]:
            row = check(json.loads(body))
            require(
                self.authority[(i, version)] == row["record_digest"], "RECORD_MISMATCH"
            )
            records.append(row)
        return dict(
            records=records,
            total=len(raw),
            offset=offset,
            truncated=offset + len(records) < len(raw),
        )

    def get(self, i, v):
        rows = self.query(v, record=i)
        return rows[0] if rows else None


def compare_conditions(a, b, metric):
    keys = [
        "case_id",
        "geometry",
        "parameters",
        "seed",
        "dataset_version",
        "protocol_id",
        "data_origin",
        "precision",
    ]
    if metric == "runtime_seconds":
        keys += ["hardware_id", "threads", "timing"]
    reasons = [k for k in keys if a[k] != b[k]]
    reasons += [
        k for k in ("unit", "definition", "aggregation") if a[metric][k] != b[metric][k]
    ]
    if any(r["status"] != "ok" or r[metric]["value"] is None for r in (a, b)):
        reasons.append("missing")
    return dict(comparable=not reasons, reasons=reasons)


def compare(a, b, metric):
    require(metric in ("relative_l2", "runtime_seconds"), "BAD_METRIC")
    check(a)
    check(b)
    policy = compare_conditions(a, b, metric)
    speed = metric == "runtime_seconds"
    result = policy | dict(
        metric=metric,
        unit="x" if speed else "%",
        value=None,
        formula="speedup" if speed else "error_reduction",
        rounding="half_even:8",
    )
    if not policy["comparable"]:
        return result
    old, new = [Decimal(str(r[metric]["value"])) for r in (a, b)]
    if old <= 0 or speed and new <= 0:
        return result | dict(reasons=["undefined"], comparable=False)
    try:
        with localcontext() as ctx:
            ctx.prec = 48
            answer = old / new if speed else 100 * (old - new) / old
            rounded = answer.quantize(Decimal("0.00000001"), rounding=ROUND_HALF_EVEN)
            require(
                abs(rounded) <= 10**15 and not (answer and not rounded), "NUMERIC_RANGE"
            )
            return result | dict(value=str(rounded))
    except (DecimalException, ValueError, OverflowError):
        return result | dict(comparable=False, reasons=["NUMERIC_RANGE"])


def same_metric(a, b, key):
    return all(a[key][k] == b[key][k] for k in ("unit", "definition", "aggregation"))


def describe(rows, metric):
    require(metric in ("relative_l2", "runtime_seconds"), "BAD_METRIC")
    for r in rows:
        check(r)
    require(
        rows
        and len({r["seed"] for r in rows}) == len(rows)
        and all(r["seed"] is not None for r in rows),
        "DUPLICATE_SEED",
    )
    for r in rows:
        require(same_metric(r, rows[0], metric), "MIXED_GROUP")
        require(
            all(
                r[k] == rows[0][k]
                for k in (
                    "case_id",
                    "geometry",
                    "method",
                    "method_version",
                    "parameters",
                    "protocol_id",
                    "data_origin",
                    "dataset_version",
                    "precision",
                )
            ),
            "MIXED_GROUP",
        )
        if metric == "runtime_seconds":
            require(
                all(r[k] == rows[0][k] for k in ("hardware_id", "threads", "timing")),
                "MIXED_GROUP",
            )
    xs = [
        r[metric]["value"]
        for r in rows
        if r["status"] == "ok" and r[metric]["value"] is not None
    ]
    require(all(math.isfinite(x) and x <= 1e15 for x in xs), "NUMERIC_RANGE")
    return dict(
        n=len(xs),
        samples=len(rows),
        seeds=[
            r["seed"]
            for r in rows
            if r["status"] == "ok" and r[metric]["value"] is not None
        ],
        aggregation=rows[0][metric]["aggregation"],
        definition=rows[0][metric]["definition"],
        missing_count=len(rows) - len(xs),
        mean=statistics.fmean(xs) if xs else None,
        sample_std=statistics.stdev(xs) if len(xs) > 1 else None,
        population_std=statistics.pstdev(xs) if xs else None,
        unit=rows[0][metric]["unit"],
    )


def order(rows):
    require(2 <= len(rows) <= 4, "GRID_COUNT")
    pairs = []
    for r in rows:
        check(r)
        require(
            r["data_origin"] == "MEASURED_NUMERICAL"
            and r["status"] == "ok"
            and same_metric(r, rows[0], "relative_l2")
            and r["seed"] == rows[0]["seed"]
            and all(
                r["parameters"][k] == rows[0]["parameters"][k]
                for k in ("degree", "amplitude")
            )
            and all(
                r[k] == rows[0][k]
                for k in (
                    "method",
                    "protocol_id",
                    "dataset_version",
                    "geometry",
                    "case_id",
                    "precision",
                    "method_version",
                )
            ),
            "GRID_PROTOCOL",
        )
        h = r["parameters"]["h"]
        e = r["relative_l2"]["value"]
        require(
            h
            and e
            and h > 0
            and e > 0
            and 1e-30 <= e <= 1e15
            and r["parameters"]["n"] <= 10**7
            and math.isfinite(e)
            and math.isfinite(h)
            and h == 1 / (1 + r["parameters"]["n"]),
            "GRID_INVALID",
        )
        pairs.append((h, e))
    values = []
    for (x, y), (u, v) in zip(pairs, pairs[1:]):
        require(x > u, "GRID_ORDER")
        values.append((math.log(y) - math.log(v)) / (math.log(x) - math.log(u)))
    return dict(
        h=[p[0] for p in pairs],
        errors=[p[1] for p in pairs],
        orders=values,
        unit="dimensionless",
        formula="log-ratio/1",
    )
