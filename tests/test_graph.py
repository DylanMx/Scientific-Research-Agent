import asyncio
import pytest
import itertools
from langgraph.graph import StateGraph, START, END
from langgraph.types import Command
from langgraph.errors import GraphRecursionError
from typing import TypedDict, Annotated
from operator import add
from research_agent.graph import (
    merge,
    GraphRuntime,
    Window,
    ReadTransient,
    validate_branches,
)
from research_agent.runtime import Engine, ManualRuntime, initial
from research_agent.contracts import Error


def test_merge():
    for a, b, c in itertools.permutations([{"a": 1}, {"b": 2}, {"a": 1}]):
        assert merge(merge(a, b), c) == merge(a, merge(b, c)) == {"a": 1, "b": 2}
    with pytest.raises(Error):
        merge({"a": 1}, {"a": 0})


@pytest.mark.parametrize(
    "q",
    [
        "R001 v1",
        "比较 R001 R002 v1 误差",
        "P015 P031 v1 Poisson 研究报告",
        "gPC 是什么",
        "zzxxx",
        "查询 R012",
    ],
)
def test_equal(tmp_path, q):
    seen = []
    e = Engine(tmp_path, emit=lambda k, **v: seen.append(v) if k == "branch" else None)
    a = asyncio.run(ManualRuntime(e).run(q))
    b = asyncio.run(GraphRuntime(e, width=2).run(q))
    for k in ["attempts", "executed", "delivered", "requested", "task"]:
        assert a[k] == b[k], b
    assert a["result"]["status"] == b["result"]["status"] != "FAILED"
    assert a["result"].get("facts") == b["result"].get("facts")
    assert validate_branches(seen) <= 2
    if seen:
        for changed in [
            seen[1:],
            seen + [seen[-1]],
            seen[::-1],
            [v for v in seen if v["phase"] != "admitted"],
        ]:
            with pytest.raises(Error):
                validate_branches(changed)


def test_window():
    async def run():
        w = Window(2)
        log = []

        def event(k, **kw):
            log.append(k)

        async def wait():
            await asyncio.sleep(0.04)

        jobs = [asyncio.create_task(w.run(wait, 1, event)) for i in range(3)]
        await asyncio.sleep(0.005)
        with pytest.raises(TimeoutError):
            await w.run(wait, 0.001, event)
        jobs[-1].cancel()
        await asyncio.gather(*jobs, return_exceptions=True)
        assert w.peak == 2 and log.count("admitted") == 2 and "cancelled" in log
        calls = []

        async def retry():
            calls.append(1)
            if len(calls) == 1:
                raise ReadTransient()
            return 3

        assert await w.run(retry, 0.1, event) == 3 and len(calls) == 2

        async def fail():
            raise ValueError()

        with pytest.raises(ValueError):
            await w.run(fail, 0.1, event)
        assert log.count("retry") == 1

    asyncio.run(run())


def test_stream_and_recursion(tmp_path):
    async def run():
        g = GraphRuntime(Engine(tmp_path)).compile()
        events = [
            x
            async for x in g.astream(
                initial("查询 R001 v1"),
                stream_mode=["updates", "custom", "values"],
                subgraphs=True,
            )
        ]
        assert any(ns and typ == "custom" for ns, typ, _ in events)
        with pytest.raises(GraphRecursionError):
            await g.ainvoke(initial("查询 R002 v1"), {"recursion_limit": 1})

    asyncio.run(run())


def test_command_static_footgun():
    class S(TypedDict):
        log: Annotated[list, add]

    g = StateGraph(S)
    g.add_node("start", lambda s: Command(goto="a"))
    g.add_node("a", lambda s: {"log": ["a"]})
    g.add_node("b", lambda s: {"log": ["b"]})
    g.add_edge(START, "start")
    g.add_edge("start", "b")
    g.add_edge("a", END)
    g.add_edge("b", END)
    assert sorted(g.compile().invoke({"log": []})["log"]) == ["a", "b"]
