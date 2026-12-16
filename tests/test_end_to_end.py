"""S1 dynamic pairing through parser, native messages and SQLite execution."""

import asyncio
import httpx
import pytest
from research_agent.contracts import strict, dump
from research_agent.gateway import Gateway, MODEL
from research_agent.runtime import ManualRuntime, Engine
from research_agent.graph import GraphRuntime
from research_agent.evidence import message


@pytest.mark.parametrize("runner", [ManualRuntime, GraphRuntime])
@pytest.mark.parametrize(
    "change,code",
    [
        ("none", "OK"),
        ("wrong", "TASK_BINDING"),
        ("version", "TASK_BINDING"),
        ("write", "TOOL_DENIED"),
        ("forged", "FINAL_MISMATCH"),
        ("duplicate", "CALL_ID"),
        ("untrusted", "TOOL_SCHEMA"),
        ("missing", "EVIDENCE_MISSING"),
    ],
)
def test_native(tmp_path, runner, change, code):
    requests = []

    def mock(request):
        body = strict(request.content)
        requests.append(body)
        assert (
            body["thinking"] == {"type": "disabled"}
            and request.headers.get("Authorization") is None
        )
        if len(requests) == 1:
            m = dict(
                role="assistant",
                content=dump(dict(kind="lookup", records=["R001"], version="v1")),
            )
        elif len(requests) == 2:
            a = dict(
                record="R003" if change == "wrong" else "R001",
                version="v2" if change == "version" else "v1",
            )
            if change == "untrusted":
                a["trusted"] = True
            m = message(
                [
                    (
                        "dynamic.1",
                        "commit_report" if change == "write" else "get_experiment",
                        a,
                    )
                ]
            )
            if change == "duplicate":
                m["tool_calls"] *= 2
            if change == "missing":
                m = dict(role="assistant", content="{}")
        else:
            tool = body["messages"][-1]
            assert tool["tool_call_id"] == "dynamic.1" and tool["role"] == "tool"
            r = strict(tool["content"])
            assert r["data"]["record"]["relative_l2"]["value"] == 0.04
            m = dict(
                role="assistant",
                content=dump(
                    dict(
                        status="answer",
                        refs=["bogus" if change == "forged" else r["execution_id"]],
                        citation=None,
                    )
                ),
            )
        return httpx.Response(
            200,
            json=dict(
                id="s1",
                model=MODEL,
                choices=[
                    dict(
                        message=m,
                        finish_reason="tool_calls" if m.get("tool_calls") else "stop",
                    )
                ],
            ),
        )

    e = Engine(
        tmp_path, backend=Gateway("MOCK_HTTP", transport=httpx.MockTransport(mock))
    )
    s = asyncio.run(runner(e).run("请查询 R001 v1"))
    assert s["result"]["code"] == code
    assert len(requests) == (3 if change in ("none", "forged") else 2)
    assert s["attempts"] == len(requests)
    assert s["executed"] == int(change in ("none", "forged"))
    assert not (tmp_path / "staged").exists()
