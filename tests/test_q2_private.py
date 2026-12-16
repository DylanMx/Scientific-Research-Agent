"""No KEY, only an explicit MockTransport with a separate fixture identity."""
import time,json,sqlite3,shutil,httpx,pytest
from research_agent import q2
from research_agent.contracts import Error
def fixture(p,op='ok'):
    q2.init(p,True)
    requests=[]
    def reply(req):
        requests.append(req)
        assert req.url==q2.HOST and 'authorization' not in req.headers and json.loads(req.content)==q2.body()[0]
        if op=='timeout':raise httpx.ReadTimeout('fixture')
        if op=='redirect':return httpx.Response(307,headers={'location':'https://invalid.invalid/'})
        usage=dict(prompt_cache_miss_tokens=10,prompt_cache_hit_tokens=3,prompt_tokens=13,completion_tokens=8,total_tokens=21)
        msg=dict(role='assistant',content=json.dumps(dict(answer=q2.body()[1].split('。')[0],source='poisson/v1/para1')))
        if op=='claim':msg['content']='{}'
        return httpx.Response(200,json=dict(model=q2.MODEL if op!='model' else 'unknown',choices=[dict(message=msg,finish_reason='stop',index=0)],usage=None if op=='usage' else usage))
    return httpx.MockTransport(reply),requests
def run(p,t,**kw):return q2.execute(p,kw.pop('cap',q2.HOLD),kw.pop('expires',int(time.time())+80),transport=t,**kw)
def ledger(p):
    with q2.tx(p,True)as(c,u):return c.execute('select status,known,held from requests').fetchall()
@pytest.mark.parametrize('mode',['usage','model','timeout','redirect','claim','ok','reserved','settled'])
def test_smoke(tmp_path,mode):
    p=tmp_path/'home';t,s=fixture(p,mode)
    def crash(k):
        if k==mode:raise SystemExit()
    if mode in ['reserved','settled']:
        with pytest.raises(SystemExit):run(p,t,observer=crash)
    elif mode=='ok':assert run(p,t)==q2.receipt(p,True)
    else:
        with pytest.raises((RuntimeError,Error)):run(p,t)
    if mode in ('claim','ok','settled'):
        assert ledger(p)==[('SETTLED',8412,0)]
        if mode!='claim':assert q2.receipt(p,True)['known_e8']==8412
    else:assert ledger(p)==[('POSSIBLY_SENT' if mode=='reserved'else'UNKNOWN_CHARGE',0,q2.HOLD)]
    with pytest.raises(Error):run(p,t)
    assert len(s)==int(mode!='reserved')
def test_identity(tmp_path):
    p=tmp_path/'a';t,s=fixture(p)
    with pytest.raises(Error):run(p,t,cap=q2.HOLD-1)
    with pytest.raises(Error):run(p,t,expires=0)
    with pytest.raises(Error):q2.receipt(p)
    d=tmp_path/'b';shutil.copytree(p,d)
    with pytest.raises(Error):run(d,t)
    (p/'STOP').touch()
    with pytest.raises(Error):run(p,t)
    assert not s and not ledger(p)
def test_concurrent(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    p=tmp_path/'a';t,s=fixture(p)
    with ThreadPoolExecutor(2)as ex:
        futures=[ex.submit(run,p,t)for _ in range(2)]
    assert len(s)==1 and sum(x.exception()is None for x in futures)==1 and sum(isinstance(x.exception(),Error)for x in futures)==1
