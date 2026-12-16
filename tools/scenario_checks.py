"""Public scenario semantics, used only after running a question."""
from pathlib import Path
import math,hashlib,json
def check(ok,label):
    if not ok:raise ValueError('semantic failure: '+label)
def inspect_result(i,r,rows):
    f=r.get('facts',{})
    refs=r.get('refs',[])
    check(len(refs)==len(rows)==[1,1,1,1,1,1,1,6,4,0,0,1,1,2,0,0][i],'receipt count')
    check(set(refs)=={z['execution_id']for z in rows},'identity')
    if i<5:
        doc=['poisson','gpc','stats','l2','policy2'][i]
        x=next(x for x in json.loads(Path('data/corpus_manifest.json').read_text('utf8')) if x['doc']==doc)
        raw=Path(x['url']).read_bytes()
        text=raw.decode('utf8').replace('\r\n','\n')
        claims=f['claims']
        required=[['Dirichlet','二阶'],['概率','方差'],['n-1'],['未定义'],['预热']][i]
        anchors=[['para1','para2'],['para1','para2'],['para1'],['para2'],['para1']][i]
        check([c['anchor']for c in claims]==anchors and r['version']==x['version']==('v2' if i==4 else 'v1'),'anchors')
        for c,word in zip(claims,required,strict=True):
            check(c['source']==doc and c['version']==x['version'] and word in c['extract'] and c['extract'] in text and c['end']-c['start']==len(c['extract']),'quotation')
            check(hashlib.sha256(raw).hexdigest()==x['sha']==c['source_hash'],'source')
        return
    if i in (5,11):
        check(r['code']=='EVIDENCE_MISSING'and not f and not r.get('records'),'refusal')
        return
    if i in (9,10,14,15):
        check(not f and not rows and r['code']=='TASK_INCOMPLETE'and r['request']['decision']=='clarify','clarification')
        return
    check(r['version']=='v1','version')
    if i in (6,12):
        expected='P063'if i==12 else 'R017'
        record=f if i==6 else f['records'][0]
        raw=next(json.loads(x)for x in Path('data/records.jsonl').read_text('utf8').splitlines()if json.loads(x)['record_id']==expected)
        check(r['records']==[expected]and record==raw and record['dataset_version']=='v1','record')
        check(record['data_origin']==('SYNTHETIC'if i==6 else 'MEASURED_NUMERICAL'),'origin')
    elif i in (7,8):
        m=f['metrics']if i==7 else [f]
        check(r['records']==['R001','R002'] and [(x['metric'],x['unit'],x['value'],x['comparable']) for x in m]==[('relative_l2','%','25.00000000',True),('runtime_seconds','x','0.79939212',True)][:2 if i==7 else 1],'metric')
        if i==8:check(all(t['intent']['args'].get('metric')!='runtime_seconds' for t in rows),'excluded metric')
    else:
        check(i==13 and r['records']==['P015','P031','P063','P127']and f['unit']=='dimensionless','order records')
        grid=[json.loads(l)for l in Path('data/poisson/poisson_runs.jsonl').read_text('utf8').splitlines()]
        check(f['h']==[x['h']for x in grid]and f['errors']==[x['relative_l2'] for x in grid],'grid data')
        check(len(f['orders'])==3 and all(math.isclose(math.log(a['relative_l2']/b['relative_l2'])/math.log(a['h']/b['h']),o,rel_tol=1e-10,abs_tol=1e-10)for a,b,o in zip(grid[:-1],grid[1:],f['orders'],strict=True)),'orders')
