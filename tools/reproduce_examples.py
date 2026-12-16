"""Run public demonstrations in a fresh local directory. No evaluation labels in the application."""
import json,asyncio,tempfile,sqlite3,contextlib
from scenario_checks import inspect_result
from pathlib import Path
from research_agent.runtime import Engine
from research_agent.graph import GraphRuntime
async def main():
    with tempfile.TemporaryDirectory()as folder:
        cases=json.loads(Path('evaluation/public/scenarios.json').read_text(encoding='utf8'))
        if len(cases)!=16:raise ValueError("scenarios")
        for i,c in enumerate(cases):
            graph=GraphRuntime(Engine(folder))
            state=await graph.run(c['question'])
            response=state['result']
            status=response['status'];refs=response.get('refs',[])
            observation=dict(question=c['question'],status=status,tools=len(refs),code=response['code'],coverage=response.get('facts',{}).get('coverage',response.get('coverage',{})).get('status'))
            rows=graph.e.repo.validate(state['scope'],state['history']) if 'scope'in state else []
            inspect_result(i,response,rows)
            observation.update(semantic=True,actual_receipts=len(rows))
            print(json.dumps(observation,ensure_ascii=False))
            if status!=c['outcome']or c.get('coverage')and c['coverage']!=observation['coverage']:raise ValueError('unexpected result')
        with contextlib.closing(sqlite3.connect(Path(folder)/'business.db'))as db:
            if db.execute("select count(*) from evidence_records").fetchone()[0]!=sum([1,1,1,1,1,1,1,6,4,0,0,1,1,2,0,0]):raise ValueError('effect')
            for table in ['operations','approvals','reports']:
                if db.execute("select 1 from sqlite_master where type='table'and name=?",(table,)).fetchone()and db.execute('select count(*) from '+table).fetchone()[0]:raise ValueError('side effect')
if __name__=='__main__':asyncio.run(main())
