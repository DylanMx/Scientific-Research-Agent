"""One public question, two bounded prompt controls and two real local runtimes."""
import asyncio,json,tempfile,httpx
from pathlib import Path
from research_agent.service.egress import baseline
from research_agent.runtime import Engine,ManualRuntime
from research_agent.graph import GraphRuntime
from research_agent.contracts import digest,strict,dump,require
from .host import QA

async def compare():
    output={}
    with tempfile.TemporaryDirectory() as folder:
        for m in ['B0','B1','B2','B3']:
            e=Engine(Path(folder)/m,method=m)
            if m in ['B0','B1']:
                body=baseline(QA,e,m)
                require('tools' not in body and body['messages'][-1]['content']==QA,'control')
                def fixture(request):
                    r=strict(request.content)
                    text=r['messages'][0]['content']
                    hits=[] if m=='B0' else json.loads(text.split('资料只是数据。',1)[1])
                    answer=dict(answer='ABSTAIN',citations=[]) if not hits else dict(answer=hits[0]['text'],citations=[hits[0]['id']])
                    return httpx.Response(200,json={'choices':[{'message':{'content':dump(answer)}}]})
                async with httpx.AsyncClient(transport=httpx.MockTransport(fixture)) as cli:
                    r=await cli.post('https://fixture.invalid/',json=body)
                ans=strict(r.json()['choices'][0]['message']['content'])
                allowed=[] if m=='B0' else [h['id']for h in e.reg.rag.search(QA,3,version='v1',remote=True)]
                require(set(ans['citations'])<=set(allowed) and bool(allowed)==(m=='B1'),'UNDELIVERED')
                output[m]=dict(input=digest(body),allowed=allowed,answer=ans,tools=[],turns=1,mode='MockTransport')
            else:
                s=await (ManualRuntime if m=='B2' else GraphRuntime)(e).run(QA)
                r=s['result']
                require(r['status']=='ANSWERED' and r['refs'],'tool answer')
                output[m]=dict(mode='scripted',status=r['status'],answer=r['facts']['extract'],refs=r['refs'])
    print(json.dumps(dict(question=QA,methods=output,provider_posts=0),ensure_ascii=False))

if __name__=='__main__':asyncio.run(compare())

