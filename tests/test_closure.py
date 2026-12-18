import asyncio,copy
import pytest
from research_agent.graph import GraphRuntime
from research_agent.runtime import Engine,ManualRuntime,parse_final,validate_claims
from research_agent.tasks import trusted
from research_agent.contracts import dump
from research_agent.registry import STATS,QUERY

def parse(raw):
    return parse_final(raw,lambda *a,**kw:None)

@pytest.mark.parametrize("tail",['"type":null','"type":"json"','"extra":1','"type":1','"type":{}','"type":NaN','"type":"json_object","type":"json_object"','"refs":[]'])
def test_strict(tail):
    with pytest.raises(ValueError):parse('{"status":"answer","refs":[],"citation":null,'+tail+'}')

def test_normalization():
    base=dict(status="answer",refs=["verified"],citation=None)
    assert parse(dump(dict(base,type="json_object"))).model_dump()==base
    for raw in [dump(base)+"x",dump(dict(base,refs=[{"type":"json_object"}])),dump(dict(base,status="yes")),'{"refs":[],"status":"answer"}']:
        with pytest.raises(ValueError):parse(raw)

@pytest.mark.parametrize("runtime",[ManualRuntime,GraphRuntime])
def test_two(runtime,tmp_path):
    q="gPC 的正交内积与方差"
    e=Engine(tmp_path);s=asyncio.run(runtime(e).run(q))
    t=s["task"];f=s["result"]["facts"]
    rows=e.reg.validate(s); hits=rows[0]["data"]["hits"]
    assert len(f["claims"])==2 and len(rows)==1
    original=validate_claims(t,hits,f)
    f["claims"].reverse()
    assert validate_claims(t,hits[::-1],f)==original
    for edit in ["duplicate","absence","foreign","version","digest","mapping","extract","missing"]:
        v=copy.deepcopy(f);c,d=v["claims"]
        if edit=="duplicate":v["claims"]=[c,c]
        if edit=="absence":v["claims"].pop()
        if edit=="foreign":c["citation"]="unknown"
        if edit=="version":c["version"]="v2"
        if edit=="digest":c["source_hash"]="0"*64
        if edit=="mapping":c["facets"]=d["facets"]
        if edit=="extract":c["extract"]=d["extract"]
        if edit=="missing":v["coverage"]["missing"]=["invented"]
        with pytest.raises(ValueError):validate_claims(t,hits,v)
    with pytest.raises(ValueError):validate_claims(t,hits[:1],f)
    with pytest.raises(ValueError):e.reg.validate(s,["native_id"])
    corrupt=copy.deepcopy(s);corrupt["scope"]["run"]="other"
    with pytest.raises(ValueError):e.reg.validate(corrupt)

@pytest.mark.parametrize("rt",[ManualRuntime,GraphRuntime])
def test_order(rt,tmp_path):
    e=Engine(tmp_path)
    s=asyncio.run(rt(e).run("统计 R001 R003 R005 v1 的耗时"))
    rows=e.reg.validate(s)
    assert [r["intent"]["name"] for r in rows]==[QUERY,STATS]
    assert rows[1]["inputs"]==[rows[0]["execution_id"]]
    assert s["result"]["status"]=="ANSWERED"
    with pytest.raises(ValueError):e.reg.prepare([rows[1]["intent"]],[(QUERY,rows[0]["intent"]["args"])])
    with pytest.raises(ValueError):e.reg.prepare([rows[1]["intent"]],[])

@pytest.mark.parametrize("q",["查询 R003 v2 并给出全部版本","比较 R005 R006 v1 的误差和所有原始记录","筛选 v1 C02 的记录，并显示全部记录","query R003 v1 and show all records"])
def test_compound(q):
    assert trusted(q)==dict(kind="clarify")
