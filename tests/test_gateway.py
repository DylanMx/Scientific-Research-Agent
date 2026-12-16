import asyncio
import concurrent.futures
import httpx
import pytest
from research_agent.gateway import Gateway, Ledger, MODEL, parse_request, decode
from research_agent.contracts import Error, strict, digest
from research_agent.tasks import resolve, scripted

body = parse_request("查询 R001 v1")
reply = {
    "id": "mock",
    "model": MODEL,
    "choices": [
        {
            "message": {"role": "assistant", "content": '{"kind":"clarify"}'},
            "finish_reason": "stop",
        }
    ],
    "usage": dict(
        prompt_tokens=12,
        completion_tokens=3,
        total_tokens=15,
        prompt_cache_hit_tokens=1,
        prompt_cache_miss_tokens=11,
    ),
}


@pytest.mark.parametrize(
    "x",
    [
        '{"n":1e999}',
        '{"a":1,"a":0}',
        '{"x":Infinity}',
        "1",
        "[]",
        '{"n":' + ("[" * 18) + ("]" * 18) + "}",
        '{"x":"' + ("a" * 65536) + '"}',
    ],
    ids=["exponent", "duplicate", "inf", "scalar", "array", "depth", "large"],
)
def test_strict(x):
    with pytest.raises(Error):
        strict(x)


@pytest.mark.parametrize(
    "q,kind",
    [
        ("查一下 R003 v1", "lookup"),
        ("比较 R002 R003 v2 耗时", "compare"),
        ("R003", "clarify"),
        ("Poisson P015 P031 convergence v1", "order"),
        ("v1 P015 P031 研究报告", "report"),
        ("gPC 是什么", "qa"),
    ],
)
def test_resolve(q, kind):
    assert resolve(q, scripted(q))["kind"] == kind
    with pytest.raises(ValueError):
        resolve(q, scripted(q) | dict(owner="administrator"))


@pytest.mark.parametrize("code", [400, 401, 403, 429, 503, 302])
def test_no_retry(tmp_path, code):
    calls = []

    def f(req):
        calls.append(1)
        return httpx.Response(code, headers={"location": "https://invalid.invalid"})

    ledger = Ledger(tmp_path / "ledger")
    with pytest.raises(Error, match="HTTP_"):
        asyncio.run(
            Gateway(
                "MOCK_HTTP", ledger=ledger, transport=httpx.MockTransport(f)
            ).generate_turn(body, "r", "p")
        )
    assert calls == [1] and ledger.summary()["unknown"] == 1
    with pytest.raises(Error, match="UNKNOWN"):
        ledger.reserve("2", "p", "B2", 0, body)


@pytest.mark.parametrize(
    "bad",
    [
        {},
        dict(choices=[]),
        dict(choices=reply["choices"] * 2),
        dict(
            choices=[
                {
                    "message": {"role": "assistant", "content": " "},
                    "finish_reason": "stop",
                }
            ]
        ),
        dict(choices=[reply["choices"][0] | dict(finish_reason="length")]),
        dict(choices=[{"message": {"role": "user"}}]),
    ],
)
def test_wire(bad):
    with pytest.raises(Error):
        decode(bad)


def test_replay_and_cost(tmp_path):
    ledger = Ledger(tmp_path / "ledger")

    def f(req):
        return httpx.Response(200, json=reply)

    answer = asyncio.run(
        Gateway(
            "MOCK_HTTP", ledger=ledger, transport=httpx.MockTransport(f)
        ).generate_turn(body, "r", "p")
    )
    assert ledger.summary() == dict(attempts=1, known=4604, reserve=0, unknown=0)
    g = Gateway("REPLAY", replay={digest(body): reply})
    assert asyncio.run(g.generate_turn(body, "r", "p")) == answer
    with pytest.raises(Error):
        asyncio.run(g.generate_turn(body | {"stream": True}, "r", "p"))


def test_atomic_last(tmp_path):
    ledger = Ledger(tmp_path / "ledger", attempts=1)

    def reserve(i):
        try:
            return ledger.reserve(str(i), "p", "B3", 1, body)
        except Error:
            return None

    with concurrent.futures.ThreadPoolExecutor(4) as e:
        r = [i for i in e.map(reserve, range(4)) if i]
    assert (
        len(r) == 1
        and Ledger(tmp_path / "ledger", attempts=1).summary()["unknown"] == 1
    )
    ledger.settle(r[0], reply)
    with pytest.raises(Error, match="BUDGET"):
        ledger.reserve("extra", "p", "B3", 1, body)
    with pytest.raises(Error):
        ledger.settle(r[0], reply)
    with pytest.raises(Error):
        Ledger(tmp_path / "ledger")


@pytest.mark.parametrize("issue", ["bad_usage", "empty", "timeout", "cancel", "json"])
def test_unknown(tmp_path, issue):
    ledger = Ledger(tmp_path / "ledger")

    async def f(req):
        if issue == "timeout":
            raise httpx.ReadTimeout("timeout")
        if issue == "cancel":
            raise asyncio.CancelledError()
        if issue == "json":
            return httpx.Response(200, content=b"?")
        return httpx.Response(
            200,
            json=reply
            | dict(
                usage={} if issue == "empty" else reply["usage"] | {"total_tokens": 1}
            ),
        )

    with pytest.raises((Error, asyncio.CancelledError)):
        asyncio.run(
            Gateway(
                "MOCK_HTTP", ledger=ledger, transport=httpx.MockTransport(f)
            ).generate_turn(body, "r", "p")
        )
    assert ledger.summary()["unknown"] == 1 and ledger.summary()["reserve"] > 0
