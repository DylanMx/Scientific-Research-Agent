"""Controlled demonstrations. Only loopback, no provider."""
import json, tempfile, math, statistics, uuid, sys, time, hashlib
from pathlib import Path
from .host import Host, RUN, wait, decision, sql, QA

def need(ok,detail):
    if not ok:
        raise RuntimeError(detail)

def form(kind, ids='', **kwargs):
    t=dict(kind=kind,version='v1') | kwargs
    if ids: t['records']=ids.split()
    return dict(input_mode='structured',contract='portfolio/1',task=t,
                intent='report' if kind.endswith('report') else 'read',retrieval='bm25')

err,sec='relative_l2','runtime_seconds'
cases=[
 dict(question=QA,intent='read',retrieval='bm25',input_mode='natural',contract='portfolio/1'),
 form('qa',topic='复现规范 v2 的预热、四分位与失败测量要求是什么',version='v2')|dict(retrieval='rrf'),
 form('lookup','R017'),
 form('filter',filters=dict(case='C05',seed=101),complete=True),
 form('multi','R001 R002',metrics=[err,sec]),
 form('statistics','R007 R009 R011',metric=err),
 form('compare','R031 R037',metric=sec),
 form('order','P015 P031'),
 form('order','P015 P063 P127'),
 form('comparison_report','R001 R002',metrics=[err])]

def post(c,body,key=None):
    return c.post(RUN,json=body,headers={'Idempotency-Key':key or uuid.uuid4().hex})

def send(c,body):
    r=post(c,body)
    need(r.status_code==202,(r.status_code,r.text))
    return r.headers['location']

def record(folder,i,**data):
    print(i,'verified',flush=True)
    if folder:
        folder.mkdir(exist_ok=True,parents=True)
        (folder/('%02d.json'%i)).write_text(json.dumps(dict(id=i,exit=0,mode='local',provider_posts=0,**data),ensure_ascii=False,indent=2),'utf8')

def approve(c,u,db,d):
    statuses=[c.post(u+'/approval',json=d).status_code]
    j=wait(c,u,'SUCCEEDED')
    statuses.append(c.post(u+'/approval',json=d).status_code)
    r=c.get(u+'/report/export?format=html')
    checksum=hashlib.sha256(r.content).hexdigest()
    need(all(200<=v<300 for v in statuses) and r.status_code==200 and checksum==r.headers['X-Content-SHA256'],'receipt')
    counts=sql(db,'select (select count(*) from operations),(select count(*) from reports)')
    need(counts==[(1,1)] and c.get(u+'/events').text.count('event: terminal')==1,'effects')
    return dict(counts=counts,statuses=statuses,download=checksum,state=j['state'],job=j['id'],draft_digest=d['draft_digest'])

def owner(folder):
    import tkinter as tk
    from tkinter.scrolledtext import ScrolledText
    with Host(folder/'session') as h:
        c=h.a
        u=send(c,cases[-1])
        wait(c,u,'WAITING_APPROVAL')
        draft=c.get(u+'/draft').json()
        obj=draft['content']['facts']
        need(obj['records']==['R001','R002'] and obj['facts']['metrics'][0]['value']=='25.00000000' and 'runtime_seconds' not in str(obj['table']),'scope')
        root=tk.Tk()
        root.title('Scientific Research Agent   /   本机演示 11 · 本人审批')
        root.attributes('-topmost',True)
        root.after(1000,lambda:root.attributes('-topmost',False))
        tk.Label(root,text='合成实验对照  ·  R001 → R002  /  v1',font=('Microsoft YaHei',16,'bold'),fg='#125456').pack(pady=12)
        tk.Label(root,text='相对 L2 误差从 0.04 降至 0.03，下降 25%。仅本地演示，不代表实测。'
                 '\n批准后在隔离库保存一份报告，系统将重复同一决定一次以校验幂等并验证下载。'
                 '\n不发送外部请求，不代表科学人评或发行许可。可滚动查看完整草案。').pack()
        area=ScrolledText(root,height=18,width=82,wrap='word')
        area.pack(padx=16,pady=12)
        area.insert('end',json.dumps(draft,ensure_ascii=False,indent=2))
        area.config(state='disabled')
        choices=[]
        def finish(choice):
            choices.append(choice)
            root.destroy()
        tk.Button(root,text='暂不决定',command=root.destroy).pack(side='left',padx=14,pady=10)
        tk.Button(root,text='拒绝此草案',command=lambda:finish('reject')).pack(side='left')
        tk.Button(root,text='本人确认批准并保存这份报告',bg='#005a58',fg='white',command=lambda:finish('approve')).pack(side='right',padx=14)
        print('OWNER_DIALOG',u,draft['draft_digest'],flush=True)
        root.after(880000,root.destroy)
        root.mainloop()
        if not choices:raise SystemExit('PENDING')
        d=decision(c,u,choices[0])
        need(d['draft_digest']==draft['draft_digest'] and d['approval_id']==draft['approval_id'],'changed')
        if choices[0]=='reject':
            c.post(u+'/approval',json=d).raise_for_status()
            raise SystemExit('REJECTED')
        record(folder,11,actor='local operator, explicit button',time=time.time(),facts=obj,**approve(c,u,h.root/'core/business.db',d))

def exercises(tmp,folder,vectors):
    from .windows import run,measure
    from research_agent.science import describe
    from research_agent.contracts import digest,Error
    data=[json.loads(s) for s in Path('data/records.jsonl').read_text('utf8').splitlines()]
    cat={r['record_id']:r for r in data if r['dataset_version']=='v1'}
    def close(x,y):
        need(math.isclose(float(x),y,abs_tol=5.1e-9,rel_tol=1e-10),(x,y))
    with Host(tmp/'reads',vectors=vectors) as h:
        c=h.a
        for i,x in enumerate(cases,1):
            if i==2 and not vectors: continue
            u=send(c,x)
            j=wait(c,u,'WAITING_APPROVAL' if i==10 else 'SUCCEEDED')
            out=j['result'] if i<10 else c.get(u+'/draft').json()['content']
            f=out['facts']
            need(c.get(u+'/accounting').json()['paid_posts']==0 and out['refs'],i)
            if i<=2:
                claims=f['claims']
                for cl in claims:
                    doc=c.get(u+'/sources/'+cl['citation']).json()
                    need(cl['extract'] in doc['text'] and cl['version']==('v2' if i==2 else 'v1'),cl)
                if i==1:need('光滑' in f['extract'] and '二阶' in f['extract'],'conditions')
                if i==2:
                    need(len({z['citation'] for z in claims})>=2 and f['coverage']['status']=='COMPLETE' and len(f['coverage']['supported'])>=2 and {'para1','para2'}<={z['anchor'] for z in claims},claims)
            if i==3:need(f==cat['R017'],'source')
            if i==4:
                hit=[r for r in cat.values() if r['case_id']=='C05' and r['seed']==101]
                need(f['records']==hit and len(hit)==f['total'] and not f['truncated'],'filter')
            if i==5:
                a,b=[cat[k] for k in ('R001','R002')]
                r,t=f['metrics']
                need(r['comparable'] and t['comparable'] and [r['unit'],t['unit']]==['%','x'] and out['records']==['R001','R002'],'pair')
                close(r['value'],100*(1-b[err]['value']/a[err]['value']))
                close(t['value'],a[sec]['value']/b[sec]['value'])
            if i==6:
                rows=[cat[k] for k in x['task']['records']]
                vals=[r[err]['value'] for r in rows]
                need(f['n']==len(set(f['seeds']))==3 and not f['missing_count'],'samples')
                for k,fn in [('mean',statistics.mean),('population_std',statistics.pstdev),('sample_std',statistics.stdev)]:close(f[k],fn(vals))
                alt=dict(rows[-1]);alt.pop('record_digest')
                alt[err]=alt[err]|dict(aggregation='other')
                try:describe(rows[:-1]+[alt|dict(record_digest=digest(alt))],err)
                except Error as e:need(str(e)=='MIXED_GROUP',str(e))
                else:raise RuntimeError('mixed')
            if i==7:need('case_id'in f['reasons'] and not f['comparable'] and f['value'] is None,'comparability')
            if i in (8,9):
                ids=x['task']['records']
                need(out['records']==ids and f['unit']=='dimensionless' and len(f['orders'])==len(ids)-1,'order')
                for k,(a,b) in enumerate(zip(ids,ids[1:])):
                    close(f['orders'][k],math.log(cat[a][err]['value']/cat[b][err]['value'])/math.log(cat[a]['parameters']['h']/cat[b]['parameters']['h']))
            if i==10:
                need([z['metric'] for z in f['facts']['metrics']]==[err] and all(sec not in row and row[err]==cat[row['record_id']][err] for row in f['table']),'metric only')
                need(c.get(u+'/report').status_code==409 and sql(h.root/'core/business.db','select count(*) from reports')==[(0,)],'pending')
                denials=[h.b.get(u+path).status_code for path in ('','/draft','/report','/accounting','/events','/history','/replay','/sources/'+out['refs'][0])]
                denials.extend(h.b.post(u+path,json=b).status_code for path,b in [('/approval',decision(c,u)),('/cancel',{}),('/resume',{})])
                need(all(x in (403,404) for x in denials) and decision(c,u)['draft_digest'],denials)
                record(folder,13,denied=denials)
            record(folder,i,state=j['state'],job=j['id'],question=j['question'],out=out)
    with Host(tmp/'restart',window='before_projection') as h:
        u=send(h.a,cases[-1])
        need(h.p.wait(35)==71,'fault')
        pid=h.p.pid
    root=tmp/'restart'
    db=root/'core/business.db'
    def steps():return sql(db,"select seq,hash from events where type='tool_result'")
    before=steps()
    with Host(root) as h:
        j=wait(h.a,u,'WAITING_APPROVAL')
        need(before and before==steps() and h.p.pid!=pid,'repeated tools '+str(sql(db,'select type from events')))
        ef=approve(h.a,u,db,decision(h.a,u))
        need(before==steps() and sql(db,"select count(*) from events where type='terminal'")==[(1,)],'duplicate')
        record(folder,12,operator='automated test',pids=[pid,h.p.pid],tool_rows=before,receipt=ef,crash_exit=71)
    need(run(tmp,'sent'),'unknown restart')
    m=measure(tmp/'sent')
    need(len(m['sends'])==1 and len(m['ledger'])==1 and m['ledger'][0][6]>0,'in flight')
    record(folder,14,synthetic=True,**m)

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('--owner',action='store_true')
    p.add_argument('--vectors',action='store_true')
    p.add_argument('--out',type=Path)
    a=p.parse_args()
    if a.owner:owner(a.out or Path('output/operator-'+uuid.uuid4().hex))
    else:
        with tempfile.TemporaryDirectory() as d:exercises(Path(d),a.out,a.vectors)

