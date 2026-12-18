"""Loopback checks of ambiguous compounds, typed constraints and real effects."""
import pytest
from .host import Host,sql,submit,wait

@pytest.mark.parametrize("mode",["SCRIPTED_LOCAL","MOCK_HTTP"])
def test_single_read_contract(tmp_path,mode):
    with Host(tmp_path,mode=mode) as h:
        db=tmp_path/'core/business.db'
        for q in ['核查实验记录时，帮我读取 R037 v2',
                  '在 v1 中，返回所有 C05 的记录，seed=101',
                  'Compute the sample standard deviation of error for R007 R009 R011 in v1',
                  '核对 v1 中 R031 与 R037 的耗时是否可比']:
            path=submit(h.a,q,intent='read')
            r=wait(h.a,path,'SUCCEEDED')
            assert r['outcome']=='ANSWERED' and r['result']['refs']
            assert h.a.get(path+'/accounting').json()['paid_posts']==0
            if '所有' in q:
                facts=r['result']['facts']
                assert not facts['truncated'] and facts['total']==len(facts['records'])==2
        def counts():
            return [sql(db,'select count(*) from '+t)[0][0] for t in ('evidence_records','reports','operations')]
        before=counts()
        for q in ['列出 v1 中 C05 的记录，然后读 R025',
                  '查 R025 v1 再看 seed=101 的记录',
                  'Find C05 in v1 and show R025']:
            path=submit(h.a,q,intent='read')
            r=wait(h.a,path)
            assert r['outcome']=='CLARIFY' and not r['result'].get('refs')
            assert counts()==before and before[1:]==[0,0]
            assert h.a.get(path+'/accounting').json()['paid_posts']==0
