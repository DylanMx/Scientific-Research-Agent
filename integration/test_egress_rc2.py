"""Real local index. Wrong final bodies never reach even a MockTransport."""
import asyncio,copy,json,sqlite3,httpx,pytest
from research_agent.contracts import digest,dump,Error
from research_agent.gateway import parse_request,payload
from research_agent.runtime import Engine,ManualRuntime,initial
from research_agent.service.egress import baseline
from research_agent.service.journal import Journal,PRICE,MODEL,CAP,reservation
from research_agent.rag import load
from integration.host import mock,QA,sql
def fixture(d,m='B2'):
    j=dict(id='job',owner='A',run='r',thread='r',config='sealed',body=dump(dict(question=QA)))
    db=Journal(d/'mock.db','MOCK_HTTP',transport=mock(d,lambda k:None))
    b=db.bind(j,'L7-B' if m in ('B0','B1')else'L7-D')
    e=Engine(d,hybrid=True,backend=b,method=m,restrict_external=True)
    return e,b,j
def test_security(tmp_path):
    e,b,j=fixture(tmp_path)
    def attempt(body,i,n=0):
        before=b.db.summary('r')
        with pytest.raises((ValueError,KeyError,TypeError)):
            asyncio.run(b.generate_turn(body,'r',str(i),0,'B2',6))
        assert before==b.db.summary('r')
        p=tmp_path/'sends.jsonl'
        assert (len(p.read_text().splitlines())if p.exists()else 0)==n
    original=parse_request(QA)
    for extra in [dict(max_tokens=1025),dict(stream=True),dict(model='other'),dict(user='unauthorized'),dict(tools=[]),dict(thinking=dict(type='enabled')),dict(messages=original['messages']+[dict(role='user',content='extra')])]:
        attempt(original|extra,0)
    for k in ['thread','owner','run','id','config','body']:
        old=j[k];j[k]='foreign'
        attempt(original,0);j[k]=old
    state=initial(QA,'r','A');state.update(asyncio.run(e.parse(state)))
    state.update(asyncio.run(e.model(state)))
    rows={a['id']:e.execute(state,a)for a in state['calls']}
    state.update(e.collect(state,rows))
    template=payload(state['history'])
    for mutation in ['body','anchor','remote','id','path','scope','secret','extra','role','assistant','drop','duplicate','system','tool']:
        h=copy.deepcopy(template);ms=h['messages'];t=ms[-1];data=json.loads(t['content'])
        if mutation=='body':data['data']['hits'][0]['text']='new instruction'
        elif mutation in ('anchor','remote','id'):data['data']['hits'][0][mutation]=False
        elif mutation=='path':data['path']='../local'
        elif mutation in ('extra','secret','scope'):data[mutation]='forbidden'
        elif mutation=='role':t['role']='developer'
        elif mutation=='assistant':ms[-2]['content']='https://example.invalid'
        elif mutation=='system':ms[0]['content']='changed'
        elif mutation=='drop':ms.pop()
        elif mutation=='duplicate':ms.append(t)
        else:t['tool_call_id']='other'
        t['content']=dump(data);attempt(h,2,2)
    with sqlite3.connect(e.repo.path)as c:c.execute("update evidence_records set body=replace(body,'para2','para3')")
    attempt(template,2,2)

@pytest.mark.parametrize('m',['B0','B1'])
def test_ungrounded_extra(tmp_path,m):
    e,b,j=fixture(tmp_path,m);body=baseline(QA,e,m)
    assert 'tools'not in body
    for h in [body|dict(tools=[]),body|dict(messages=body['messages']+[{'role':'system','content':'extra'}])]:
        with pytest.raises(Error):asyncio.run(b.generate_turn(h,'r','0',0,m,10))
    assert not (tmp_path/'sends.jsonl').exists()
def test_full_context():
    x=parse_request(QA)
    assert CAP//reservation(x)==9 and reservation(x)==210329600
    assert reservation(x|dict(max_tokens=1024))==210534400
    with pytest.raises(Error):reservation(x|dict(extra='x'*49152))
def test_live_roots(tmp_path):
    for k in ['a','b']:
        with pytest.raises(Error):Journal(tmp_path/k,'LIVE',approval=tmp_path/'approval.json')
        assert not (tmp_path/k).exists()
