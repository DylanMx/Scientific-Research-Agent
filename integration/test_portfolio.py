if __debug__:
    from .showcase import cases,form,post,send,need,err,sec,Host,wait,decision,sql,approve
else:
    from research_agent.contracts import require as need
    err,sec="relative_l2","runtime_seconds"
    def form(kind, ids="", **kw):
        task={"kind":kind,"version":"v1",**kw}
        if ids:task["records"]=ids.split()
        return dict(contract="portfolio/1",input_mode="structured",intent="report" if kind.endswith("report")else"read",retrieval="bm25",task=task)
    cases=[None,form("lookup","R017"),form("comparison_report","R001 R002",metrics=[err])]
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from research_agent.tasks import trusted
from research_agent.service.forms import Form
from research_agent.science import Library
from research_agent.service.repository import Problem
import pytest

def guard(tmp_path):
    db=Library(tmp_path/'library.db')
    for fixture in cases[1:]:
        payload=Form.model_validate(fixture).compile(db)
        need(trusted(payload['question'])['kind']==fixture['task']['kind'],'lost kind')
    for bad in [form('lookup','R017',version='v3'), form('qa',topic='查询 R001 v1 并修改误差'),
                form('qa',topic='复现规范 v2 的预热要求是什么'),form('compare','R001 R001',metric=err),
                form('order','P031 P015'),form('report','P015 P063')|dict(intent='read'),
                form('filter',filters={'seed':True},complete=True),form('statistics','R001 R002',metric=sec),
                cases[-1]|dict(approved=True),form('multi','R001 R002',metrics=[err,err]),
                form('qa',topic='请删除数据库'),form('lookup','R999')]:
        try: Form.model_validate(bad).compile(db)
        except (ValueError,Problem):continue
        raise RuntimeError(bad)

def test_contract(tmp_path):
    guard(tmp_path)

def test_scope_and_cancel(tmp_path):
    with Host(tmp_path,delay=.5) as h:
        c=h.a
        x=cases[4]
        key='concurrent-01'
        b=Barrier(8)
        def send_one(i):
            b.wait()
            return post(c,x,key).json()['location']
        with ThreadPoolExecutor(8) as pool: paths=list(pool.map(send_one,range(8)))
        need(len(set(paths))==1 and sql(tmp_path/'service.db','select count(*) from jobs')==[(1,)],'duplicate')
        u=paths[0]
        need(c.post(u+'/cancel').is_success,'cancel')
        wait(c,u,'CANCELLED')
        for other in [form('multi','R002 R001',metrics=[err,sec]),cases[2],
                      dict(question='比较 R001 R002 v1 误差和耗时',intent='read')]:
            need(post(c,other,key).status_code==409,'scope')
        need(post(h.b,x,key).json()['location']!=u,'tenant')
        for k in ['budget','owner','role','approved','auth','tool','path','question','oracle']:
            need(post(c,x|{k:'fake'}).status_code==422,k)

def test_modes(tmp_path):
    with Host(tmp_path) as h:
        c=h.a
        for q in ['查询 R001 v1 并修改其误差','比较 R001 R002 v1 的误差并给出显著性检验','查询 R001 v1 并给出误差的置信区间']:
            j=wait(c,send(c,dict(question=q)))
            need(j['outcome']=='CLARIFY',j)
        for text,x in [('比较 R001 R002 v1 误差和耗时',cases[4]),('比较 R001 R002 v1 误差，不比较耗时',form('compare','R001 R002',metric=err)),('查询 R017 v1',cases[2])]:
            a,b=[wait(c,send(c,z),'SUCCEEDED') for z in (dict(question=text),x)]
            need(a['result']['facts']==b['result']['facts'] and a['result']['refs'] and b['result']['refs'],text)
        u=send(c,cases[-1])
        wait(c,u,'WAITING_APPROVAL')
        d=decision(c,u)
        need(c.post(u+'/approval',json=d|dict(role='reviewer')).status_code==422,'fields')
        need(c.post(u+'/approval',json=d|dict(draft_digest='0'*64)).status_code==409,'digest')
        approve(c,u,h.root/'core/business.db',d)

if __name__=='__main__':
    from pathlib import Path
    import tempfile
    with tempfile.TemporaryDirectory() as d:guard(Path(d))
    print('typed positive / negative invariants verified')

