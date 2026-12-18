"""Only the current native call can be requested. The server still verifies it."""
import asyncio
import json
import httpx
import pytest
from integration.host import mock
from research_agent.contracts import dump
from research_agent.runtime import Engine, ManualRuntime
from research_agent.graph import GraphRuntime
from research_agent.service.journal import Journal

@pytest.mark.parametrize("runtime,method",[(ManualRuntime,"B2"),(GraphRuntime,"B3")])
@pytest.mark.parametrize("fault",["none","swap","version","ref","missing","reverse"])
def test_stage_validation(tmp_path,runtime,method,fault):
    messages=[]
    wire=mock(tmp_path,lambda _:None)
    q={"missing":"v1 P015 P999 收敛阶","reverse":"v1 P031 P015 收敛阶"}.get(fault,"v1 P015 P031 收敛阶")
    async def send(req):
        assert "Authorization" not in req.headers
        body=json.loads(req.content)
        messages.append(body)
        reply=(await wire.handle_async_request(req)).json()
        m=reply["choices"][0]["message"]
        if len(messages)==2 and fault in ("swap","version"):
            fn=m["tool_calls"][0]["function"]
            args=json.loads(fn["arguments"])
            if fault=="swap":
                args["records"].reverse()
            else:
                args["version"]="v2"
            fn["arguments"]=dump(args)
        if len(messages)==4 and fault=="ref":
            final=json.loads(m["content"])
            final["refs"].reverse()
            m["content"]=dump(final)
        return httpx.Response(200,json=reply)
    db=Journal(tmp_path/"ledger.db","MOCK_HTTP",transport=httpx.MockTransport(send))
    job=dict(id="j",owner="A",run="r",thread="r",config="fixture",body=dump(dict(question=q)))
    engine=Engine(tmp_path,hybrid=True,method=method,backend=db.bind(job),restrict_external=True)
    s=asyncio.run(runtime(engine).run(q,owner="A",run="r"))
    names=[[tool["function"]["name"]for tool in msg.get("tools",[])]for msg in messages]
    expected=[[],["query_experiments"],["estimate_convergence"],[]]
    if fault in ("swap","version"):expected=expected[:2]
    if fault=="missing":expected=[[],["query_experiments"],[]]
    if fault=="reverse":expected=expected[:3]
    assert names==expected
    code={"none":"OK","swap":"TASK_BINDING","version":"TASK_BINDING","ref":"FINAL_MISMATCH","reverse":"GRID_ORDER","missing":"FINAL_MISMATCH"}
    assert s["result"]["code"]==code[fault]
    assert s["result"]["status"]==("ANSWERED" if fault=="none" else "FAILED")
