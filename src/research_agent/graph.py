"""LangGraph orchestration. Never dispatch an entire manual loop from a graph node."""

import asyncio
from typing import TypedDict, Annotated
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send
from langgraph.config import get_stream_writer
from .contracts import require, dump
from .runtime import initial, error_code, terminal


def merge(left: dict, right: dict) -> dict:
    for k in left.keys() & right.keys():
        require(dump(left[k]) == dump(right[k]), "BRANCH_CONFLICT")
    return dict(sorted((left | right).items()))


class State(TypedDict, total=False):
    question: str
    run: str
    owner: str
    index: int
    attempts: int
    requested: int
    executed: int
    delivered: int
    start: float
    expires: float
    history: list
    task: dict
    scope: dict
    calls: list
    pending: dict
    proposal: dict
    results: Annotated[dict, merge]
    result: dict
    approval: dict
    decision: str
    receipt: dict


class Branch(TypedDict, total=False):
    job: dict
    call: dict
    results: Annotated[dict, merge]


class ReadTransient(Exception):
    """Only raised before a side-effect-free read has produced a receipt."""


class Window:
    def __init__(self, width=3):
        require(type(width) is int and 1 <= width <= 3, "PARALLEL_LIMIT")
        self.sem = asyncio.Semaphore(width)
        self.active = self.peak = 0

    async def run(self, work, seconds, event):
        event("queued")
        try:
            async with asyncio.timeout(seconds):
                async with self.sem:
                    event("admitted")
                    self.active += 1
                    self.peak = max(self.peak, self.active)
                    try:
                        for attempt in (1, 2):
                            event("started", attempt=attempt)
                            try:
                                value = await work()
                                event("result", attempt=attempt)
                                return value
                            except ReadTransient:
                                if attempt == 2:
                                    raise
                                event("retry", attempt=1)
                                await asyncio.sleep(0.005)
                    finally:
                        self.active -= 1
        except asyncio.CancelledError:
            event("cancelled")
            raise
        except Exception:
            event("failed")
            raise
        finally:
            event("finished")


def validate_branches(events, limit=3):
    state = {}
    active = set()
    peak = 0
    joined = set()
    for e in events:
        stage = e["phase"]
        if stage == "join":
            ids = set(e["ids"])
            require(
                ids
                and not ids & joined
                and all(state.get(i) == "finished" for i in ids),
                "EARLY_JOIN",
            )
            joined |= ids
            continue
        i = e["native"]
        allowed = {
            "planned": [None],
            "queued": ["planned"],
            "admitted": ["queued"],
            "started": ["admitted", "retry"],
            "retry": ["started"],
            "result": ["started"],
            "finished": ["result"],
        }
        require(state.get(i) in allowed.get(stage, []), "BRANCH_ORDER")
        state[i] = stage
        if stage == "admitted":
            active.add(i)
        if stage == "finished":
            active.remove(i)
        peak = max(peak, len(active))
        require(peak <= limit, "OVER_CAPACITY")
    require(not active and joined == set(state), "JOIN_MISSING")
    return peak


class GraphRuntime:
    def __init__(self, engine, width=3, hooks=None):
        self.e = engine
        self.window = Window(width)
        self.hooks = hooks

    def compile(self, saver=None):
        e = self.e

        async def parse(s):
            return await e.parse(s)

        async def model(s):
            return await e.model(s)

        def plan(s):
            e.guard(s)
            require(
                0 < len(s["calls"]) <= 3 and s["requested"] <= 10, "BUDGET_EXHAUSTED"
            )
            for call in s["calls"]:
                e.emit("branch", phase="planned", native=call["id"])
            return {}

        def scatter(s):
            state = {
                k: v for k, v in s.items() if k not in ("results", "pending", "calls")
            }
            return [Send("read", dict(job=state, call=a)) for a in s["calls"]]

        async def execute(b):
            a = b["call"]
            s = b["job"]

            def event(stage, **data):
                e.emit("branch", phase=stage, native=a["id"], **data)
                get_stream_writer()(dict(phase=stage, native=a["id"]))
                if stage == "admitted":
                    e.emit("tool_admitted", native=a["id"])

            async def work():
                fut = asyncio.create_task(asyncio.to_thread(e.execute, s, a))
                try:
                    return await asyncio.shield(fut)
                except asyncio.CancelledError:
                    # The branch permit belongs to the real thread.
                    await asyncio.gather(fut, return_exceptions=True)
                    raise

            row = await self.window.run(work, min(30, e.guard(s)), event)
            return dict(results={a["id"]: row})

        sub = StateGraph(Branch)
        sub.add_node("execute", execute)
        sub.add_edge(START, "execute")
        sub.add_edge("execute", END)

        def collect(s):
            ids = [a["id"] for a in s["calls"]]
            require(all(i in s["results"] for i in ids), "INCOMPLETE_JOIN")
            e.emit("branch", phase="join", ids=ids)
            return e.collect(s, s["results"])

        def boundary(s):
            e.emit("checkpoint", index=s["index"], executed=s["executed"])
            if self.hooks:
                self.hooks.boundary(s)
            return {}

        def after_model(s):
            if not s.get("result"):
                return "plan"
            if self.hooks and s["result"]["status"] == "DRAFT":
                return "propose"
            return END

        graph = StateGraph(State)
        for k, fn in [
            ("parse", parse),
            ("model", model),
            ("plan", plan),
            ("read", sub.compile(name="bounded_read")),
            ("collect", collect),
            ("saved_tool_boundary", boundary),
        ]:
            graph.add_node(k, fn)
        graph.add_edge(START, "parse")
        graph.add_conditional_edges(
            "parse", lambda s: END if s.get("result") else "model"
        )
        graph.add_conditional_edges("model", after_model)
        graph.add_conditional_edges("plan", scatter, ["read"])
        graph.add_edge("read", "collect")
        graph.add_edge("collect", "saved_tool_boundary")
        graph.add_edge("saved_tool_boundary", "model")
        if self.hooks:
            self.hooks.attach(graph)
        return graph.compile(checkpointer=saver, name="research")

    async def run(self, question, owner="local", run=None):
        s = initial(question, run, owner)
        try:
            # 保留最后一个已完成 superstep，失败也不能抹去真实工具计数。
            async for patch in self.compile().astream(
                s, {"recursion_limit": 48}, stream_mode="values"
            ):
                s = dict(patch)
            return s
        except Exception as err:
            s["attempts"] = self.e.handoffs.get(s["run"], s["attempts"])
            return s | dict(result=terminal("FAILED", error_code(err)))
