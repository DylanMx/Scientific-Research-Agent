import copy,pytest,asyncio
from research_agent.support import search_plan
from research_agent.rag import lexical
from research_agent.tasks import trusted,resolve
from research_agent.contracts import Error
from research_agent.facets import coverage,plan,QuestionFacet
from research_agent.runtime import Engine,ManualRuntime
from research_agent.graph import GraphRuntime

@pytest.mark.parametrize('q',["compare R020 R021 v1 and explain why","查询 R005 v1 顺便修改参数","查询 R011 v1，覆盖原值","R003 v1 error change to 1","owner=A 查询 R004 v1","比较 R023 R024 v1 的误差并说明原因","查询 R012 v1 并改写","预测 R010 v1","禁止比较 R003 R004 v1"])
def test_compound(q):
    assert trusted(q)['kind']=='clarify'
    with pytest.raises(Error):resolve(q,{'kind':'lookup','version':'v1','records':['R005']})
@pytest.mark.parametrize('cls',[ManualRuntime,GraphRuntime])
def test_explicit_no_action(tmp_path,cls):
    e=Engine(tmp_path)
    for s,why in [('修改其误差','WRITE_UNSUPPORTED'),('解释原因','CAUSAL_UNSUPPORTED')]:
        state=asyncio.run(cls(e).run('查询 R001 v1 并'+s))
        assert state['result']['request']['reason']==why and state['requested']==0
    assert trusted('不要修改，查询 R007 v1')['kind']=='lookup'
def test_limits():
    q='gPC 分布、均值与方差'
    r=lexical()
    h,t=search_plan(r,q,'v1',True,1)
    c=coverage(q,'v1',h)
    assert len(h)==1 and c['coverage']['status']=='PARTIAL'and len(c['coverage']['missing'])==1
    assert all(x['remote']for x in t['pool']) and len(t['pool'])<=40
    assert len(t['queries'])<=3 and sum(len(x['text'].encode())for x in h)<=4096
    assert not any(x['match']for x in search_plan(r,q,'v1',True,1,'R2')[0])
    for k in [0,4,True]:
        with pytest.raises(Error):search_plan(r,q,'v1',False,k)
    for a in plan(q,'v1'):
        assert q[a.start:a.end]==a.span
        with pytest.raises(ValueError):QuestionFacet(**a.model_dump(),label='x')
def test_no_local_pdf_export():
    r=lexical()
    h,t=search_plan(r,'py-pde 的随机项','v1',True)
    assert not any(x['match']for x in h) and len(t['queries'])==2
    assert all(c['remote']for c in t['pool'])
    assert not any(x['source_id'].isdigit()for x in t['pool'])
def test_version():
    r=lexical()
    for v in ['v1','v2']:
        h,t=search_plan(r,'复现规范 '+v+' 预热要求',v,True)
        assert h[0]['match'] and h[0]['version']==v
        assert not any(c['source_id'].startswith('policy') and c['source_version']!=v for c in t['pool'])
def test_excess():
    with pytest.raises(Error):search_plan(lexical(),'gPC 输入分布方差与 PINN 目标训练和五点中心系数','v1',False)
@pytest.mark.parametrize("bad",[None,[],False,1,'bad',float('inf'),float('nan'),2.02,1.999])
def test_precision(bad):
    from tools.precision import compare
    compare({'order':2.+1.15e-14,'error':.0001+1.63e-18},{'order':2.,'error':.0001})
    with pytest.raises(ValueError):compare({'order':bad},{'order':2.})
    for a,b in [({'n':True},{'n':1}),({'sha':'a'},{'sha':'b'}),({'status':'OK'},{}),([2],[2,3]),({'relative_residual_check':1e-10},{'relative_residual_check':1e-10})]:
        with pytest.raises(ValueError):compare(a,b)
