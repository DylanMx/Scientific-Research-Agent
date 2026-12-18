"""Real loopback request and SQLite effects under both no-cost local providers."""
import pytest
from .host import Host, sql, submit, wait


@pytest.mark.parametrize("mode", ["SCRIPTED_LOCAL", "MOCK_HTTP"])
def test_compare_or_separate_reads(tmp_path,mode):
    with Host(tmp_path, mode=mode) as service:
        db=tmp_path/"core/business.db"
        def counts():
            return tuple(sql(db,"select count(*) from "+table)[0][0] for table in ("evidence_records","reports","operations"))
        # The evidence store is created lazily by the first workflow.
        # Start with a fresh root and require the exact count after every request.
        for i,q in enumerate(["核对 v1 的实验 R031 与 R037，运行时间是否可比？",
                              "Verify R037 and R092 in v2: are their runtimes comparable?"]):
            path=submit(service.a,q,intent="read")
            r=wait(service.a,path,"SUCCEEDED")
            assert r["outcome"]=="ANSWERED" and len(r["result"]["refs"])==4
            m=r["result"]["facts"]
            assert m["metric"]=="runtime_seconds" and m["value"] is None and "case_id" in m["reasons"]
            assert counts()==((i+1)*4,0,0)
            assert service.a.get(path+"/accounting").json()["paid_posts"]==0
        before=counts()
        for q in ["列出 v2 R037 R092，耗时是否可比？","给出 v2 R037 R092，耗时是否可比？"]:
            path=submit(service.a,q,intent="read")
            result=wait(service.a,path)
            assert result["outcome"]=="CLARIFY" and not result["result"].get("refs")
            assert counts()==before
            assert service.a.get(path+"/accounting").json()["paid_posts"]==0
