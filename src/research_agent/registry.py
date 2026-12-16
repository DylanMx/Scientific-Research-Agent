"""No provider-owned old/new values. References are resolved by trusted services."""

from pathlib import Path
from typing import Literal
from pydantic import Field, ValidationError
from .contracts import Schema, Error, require, digest, dump, sha
from .tasks import Version, Metric, Ref, Filters
from .requests_policy import REPORT_SEARCH
from .science import compare, compare_conditions, order, describe
from .rag import atomic


class Search(Schema):
    query: str = Field(min_length=1, max_length=1200)
    version: Version
    top_k: int = Field(default=3, ge=1, le=5)


class Source(Schema):
    ref: str = Field(pattern="^[a-f0-9]{64}$")


class Get(Schema):
    record: Ref
    version: Version


class Group(Schema):
    records: list[Ref] = Field(min_length=1, max_length=4)
    version: Version


class Calculation(Group):
    metric: Metric


class Plot(Group):
    chart: Literal["error"] = "error"


class Page(Schema):
    version: Version
    filters: Filters
    limit: Literal[4, 8]
    offset: Literal[0, 4]


FILTER = "filter_experiments"


class Draft(Schema):
    title: Literal["Poisson convergence", "Synthetic comparison"] = (
        "Poisson convergence"
    )


SEARCH = "search_literature"
GET = "get_experiment"
QUERY = "query_experiments"
ORDER = "estimate_convergence"
COMPARE = "compare_metrics"
CHECK = "check_comparability"
STATS = "compute_statistics"
SOURCE = "get_source_evidence"
PLOT = "generate_plot"
DRAFT = "build_report_draft"
TOOLS = {
    SEARCH: Search,
    SOURCE: Source,
    GET: Get,
    QUERY: Group,
    FILTER: Page,
    CHECK: Calculation,
    COMPARE: Calculation,
    STATS: Calculation,
    ORDER: Group,
    PLOT: Plot,
    DRAFT: Draft,
}


def steps(t, prior=(), wide=False):
    # 只读完整筛选允许一次取八行，或按第一页回执决定是否补取第二页。
    if t["kind"] == "filter":
        size = prior[0]["intent"]["args"]["limit"] if prior else (8 if wide else 4)
        require(size == 4 or t["complete"] and size == 8, "TASK_BINDING")
        args = dict(version=t["version"], filters=t["filters"], offset=0, limit=size)
        batches = [[(FILTER, args)]]
        if prior and t["complete"] and size == 4 and 4 < prior[0]["data"]["total"] <= 8:
            batches.append([(FILTER, args | dict(offset=4))])
        return batches
    kind = t["kind"]
    if kind == "clarify":
        return []
    version = t["version"]
    ids = t.get("records", [])
    group = dict(records=ids, version=version)
    find = (
        SEARCH,
        dict(
            query=t.get("topic", REPORT_SEARCH), version=version, top_k=3
        ),
    )
    reads = [(GET, dict(record=i, version=version)) for i in ids]
    if kind == "qa":
        return [[find]]
    if kind == "lookup":
        return [reads]
    if kind == "compare":
        calc = group | dict(metric=t["metric"])
        return [reads, [(CHECK, calc), (COMPARE, calc)]]
    if kind in ("multi", "comparison_report"):
        batches = [reads]
        for metric in t["metrics"]:
            calc = group | dict(metric=metric)
            batches.append([(CHECK, calc), (COMPARE, calc)])
        if kind == "comparison_report":
            batches.extend(
                [
                    [(PLOT, group | dict(chart="error"))],
                    [(DRAFT, dict(title="Synthetic comparison"))],
                ]
            )
        return batches
    if kind == "statistics":
        return [[(QUERY, group)], [(STATS, group | dict(metric=t["metric"]))]]
    if kind == "order":
        return [[(QUERY, group)], [(ORDER, group)]]
    return [
        [find, (QUERY, group)],
        [(ORDER, group)],
        [(PLOT, group | dict(chart="error"))],
        [(DRAFT, dict(title="Poisson convergence"))],
    ]


def by_name(rows, key):
    found = [r for r in rows if r["intent"]["name"] == key]
    require(len(found) == 1 and found[0]["status"] == "OK", "EVIDENCE_MISSING")
    return found[0]["data"]


def literature(rows):
    result = by_name(rows, SEARCH)
    return next((r for r in result["hits"] if r["match"]), None)


def comparisons(rows, t):
    result = []
    for key in t["metrics"]:
        sub = [r for r in rows if r["intent"]["args"].get("metric") == key]
        c = by_name(sub, COMPARE)
        require(
            not c["comparable"] or by_name(sub, CHECK)["comparable"], "COMPARABILITY"
        )
        result.append(c)
    return dict(metrics=result)


def pending(t, rows, index, calls=()):
    wide = bool(
        t["kind"] == "filter"
        and not rows
        and calls
        and calls[0]["args"].get("limit") == 8
    )
    return next(iter(steps(t, rows, wide)[index:]), [])


def stage_path(root, scope, hashcode):
    import re

    require(re.fullmatch("[0-9a-f]{64}", hashcode), "ARTIFACT_ID")
    folder = Path(root) / "staged"
    base = folder / digest(scope)[:24]
    dest = base / (hashcode[:32] + ".svg")
    require(
        all(
            not p.is_symlink() and not getattr(p, "is_junction", lambda: False)()
            for p in (folder, base, dest)
        )
        and dest.resolve().is_relative_to(Path(root).resolve()),
        "UNSAFE_PATH",
    )
    return dest


class Registry:
    def __init__(self, library, retriever, evidence, work, remote=False):
        self.db = library
        self.rag = retriever
        self.evidence = evidence
        self.work = work
        self.remote = remote
        self.snapshot = digest(
            [library.version, retriever.snapshot, "science/2", remote]
        )

    def schemas(self, t):
        allowed = {k for batch in steps(t) for k, _ in batch}
        return [
            dict(
                type="function",
                function=dict(
                    name=name,
                    description="Read-only scientific evidence or stage draft, v1.",
                    parameters=spec.model_json_schema(),
                ),
            )
            for name, spec in TOOLS.items()
            if name in allowed
        ]

    def prepare(self, calls, expected):
        # 同批可换序，数量、名称、参数必须与当前已解析任务相符。
        canonical = []
        for a in calls:
            key = a["name"]
            require(key in TOOLS, "TOOL_DENIED")
            try:
                args = TOOLS[key].model_validate(a["args"]).model_dump()
            except ValidationError as e:
                raise Error("TOOL_SCHEMA") from e
            canonical.append(dump([key, args]))
        require(
            sorted(canonical) == sorted(dump(pair) for pair in expected), "TASK_BINDING"
        )

    def compute(self, scope, t, call, previous, verify=False):
        name = call["name"]
        args = TOOLS[name].model_validate(call["args"]).model_dump()
        require(scope["snapshot"] == self.snapshot, "SNAPSHOT_MISMATCH")
        v = t["version"]
        ids = t.get("records", [])
        if name == SEARCH:
            from .support import evidence
            hits = evidence(self.rag, args["query"], v, self.remote, args["top_k"])
            # 只有实际回灌的文本才可被引用，未送达排名不算证据。
            return dict(snapshot=self.rag.snapshot, hits=hits)
        if name == SOURCE:
            hits = by_name(previous, SEARCH)["hits"]
            require(any(h["id"] == args["ref"] for h in hits), "NOT_DELIVERED")
            return self.rag.byid[args["ref"]]
        if name == FILTER:
            return self.db.page(v, args["filters"], args["limit"], args["offset"])
        if name == GET:
            return {"record": self.db.get(args["record"], v)}
        rows = [self.db.get(i, v) for i in ids]
        if name == QUERY:
            return {"records": rows}
        observed = []
        for r in previous:
            k = r["intent"]["name"]
            if k == GET:
                observed.append(r["data"]["record"])
            if k == QUERY:
                observed.extend(r["data"]["records"])
        require(
            all(rows) and sorted(map(digest, rows)) == sorted(map(digest, observed)),
            "RECORD_MISMATCH",
        )
        if name == CHECK:
            return compare_conditions(*rows, args["metric"])
        if name == COMPARE:
            return compare(*rows, args["metric"])
        if name == STATS:
            return describe(rows, args["metric"])
        if name == ORDER:
            return order(rows)
        from .reporting import chart, package

        synthetic = t["kind"] == "comparison_report"
        facts = comparisons(previous, t) if synthetic else by_name(previous, ORDER)
        base = package(rows, facts, synthetic)
        if name == PLOT:
            blob = chart(base)
            dest = stage_path(self.work, scope, sha(blob))
            if not verify:
                atomic(dest, blob)
            require(dest.is_file() and dest.read_bytes() == blob, "ARTIFACT_MISMATCH")
            return dict(svg_sha256=sha(blob), bytes=len(blob))
        require(name == DRAFT, "TOOL_DENIED")
        source = None if synthetic else literature(previous)
        require(
            synthetic
            or source
            and source["doc"] in ("poisson", "mms", "order", "stencil"),
            "EVIDENCE_MISMATCH",
        )
        return base | dict(
            title=args["title"],
            plot=by_name(previous, PLOT),
            source=source,
            evidence=sorted(r["result_hash"] for r in previous),
            renderer="deterministic/2",
        )

    def dispatch(self, scope, t, a, previous):
        data = self.compute(scope, t, a, previous)
        return self.evidence.record(
            scope, a, data, [r["execution_id"] for r in previous]
        )

    def validate(self, state, refs=None):
        scope = state["scope"]
        t = state["task"]
        rows = self.evidence.validate(scope, state["history"], refs)
        group = steps(t, rows)
        prior = []
        require(0 <= state["index"] <= len(group), "STEP")
        for expected in group[: state["index"]]:
            block = rows[len(prior) : len(prior) + len(expected)]
            self.prepare([r["intent"] for r in block], expected)
            for r in block:
                require(
                    r["status"] == "OK"
                    and r["inputs"] == [v["execution_id"] for v in prior],
                    "LINEAGE",
                )
                if r["intent"]["name"] == SEARCH:
                    d = r["data"]
                    require(d["snapshot"] == self.rag.snapshot, "STALE_INDEX")
                    if t["kind"] in ("qa","report"):
                        from .support import select

                        chosen = select(r["intent"]["args"]["query"], d["hits"], 3, partial=t["kind"]=="qa")
                        require(
                            chosen == [h for h in d["hits"] if h["match"]],
                            "SUPPORT_MISMATCH",
                        )
                    require(len(d["hits"])<=3 and sum(len(h["text"].encode())for h in d["hits"])<=4096 and len({h["id"]for h in d["hits"]})==len(d["hits"]),"BAD_SOURCE")
                    for h in d["hits"]:
                        if h["match"] and t["kind"] == "qa":
                            from .rag import domain_match

                            require(domain_match(t["topic"], h), "TOPIC_MISMATCH")
                        doc = self.rag.byid.get(h["id"])
                        require(
                            doc
                            and all(doc[k] == h[k] for k in doc)
                            and (not self.remote or doc["remote"]),
                            "BAD_SOURCE",
                        )
                        require(
                            not doc["doc"].startswith("policy")
                            or doc["version"] == t["version"],
                            "BAD_SOURCE",
                        )
                else:
                    truth = self.compute(scope, t, r["intent"], prior, True)
                    require(dump(r["data"]) == dump(truth), "FACT_MISMATCH")
            prior.extend(block)
        require(len(prior) == len(rows), "EVIDENCE_EXTRA")
        return rows
