"""Pure stdlib, no network. Render portable SVG and check Poisson orders."""
import json,math,html
from pathlib import Path
root=Path(__file__).resolve().parents[1]
dest=root/'docs/portfolio'
dest.mkdir(exist_ok=True,parents=True)
def text(x,y,s,size=17,c='#133444',bold=False):
    return f'<text x="{x}" y="{y}" fill="{c}" font-size="{size}" font-weight="{700 if bold else 400}">{html.escape(s)}</text>'
def save(k,h,body):
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 {h}" width="1100" height="{h}" font-family="Segoe UI,Arial,sans-serif"><rect width="1100" height="{h}" rx="14" fill="#f2f7f8"/>{body}</svg>'
    (dest/(k+'.svg')).write_text(svg,encoding='utf8')
diagrams={
 'system':('One research task · two input paths',[
 ('01   ADMIT','Natural question / typed fields','FastAPI · bearer + strict schema','Owner + key → durable 202'),
 ('02   EXECUTE','One worker · run = thread','LangGraph + SQLite checkpoint','Tool receipts → validated result'),
 ('03   RESEARCH','BM25 or BGE / FAISS + RRF','Versioned records · SciPy data','Unit and protocol checks'),
 ('04   DECIDE','SSE cursor → browser','Draft digest + owner decision','Atomic report + receipt')]),
 'methods':('Shared contracts · different control flow',[
 ('B0    PROMPT','Question only','Single response · no tools','No source grounding'),
 ('B1    FIXED RAG','Question + top 3 excerpts','Single response · no tools','Check citation membership'),
 ('B2    MANUAL','Resolve → model → tools','Explicit bounded Python loop','Validate refs and effects'),
 ('B3    GRAPH','Resolve → model → tools','State edges + checkpoints','Review → commit or reject')]),
 'evidence':('A protocol match is only the first check',[
 ('01   SCOPE','Requested operation + version','IDs in caller order + metric set','Bind owner / run / snapshot'),
 ('02   RECEIPT','Native ID pairs messages','Check tool and exact arguments','Compare actual record digests'),
 ('03   CLAIM','Span + source version','Citations → claim → facet','Disclose missing evidence'),
 ('04   LIMIT','Identity alone is insufficient','Check meaning independently','Leave missing labels unscored')]),
 'sequence':('Approval · effect and projection live in separate stores',[
 ('01   CLIENT','POST /runs + key','Service accepts and persists','202 + job location'),
 ('02   WORKER','Claim generation → core','Graph interrupts for approval','SSE shows pending draft'),
 ('03   OWNER','POST decision + digest','Recheck principal and expiry','One operation + one report'),
 ('04   RESTART','Crash before projection','Read authoritative core state','Project once → download')])}
for k,(title,rows) in diagrams.items():
    body=text(32,42,title,24,bold=True)
    for i,(tag,a,b,c) in enumerate(rows):
        y=64+i*70
        body+=f'<rect x="25" y="{y}" width="1050" height="60" fill="white" rx="8"/>'+text(42,y+36,tag,15,'#006961',True)
        for x,s in zip((209,493,797),(a,b,c)):
            body+=text(x,y+36,s,16)
    save(k,362,body)
records=[json.loads(x) for x in (root/'data/records.jsonl').read_text('utf8').splitlines()]
rows=sorted([r for r in records if r['data_origin']=='MEASURED_NUMERICAL' and r['dataset_version']=='v1'],key=lambda r:r['record_id'])
if [r['record_id']for r in rows]!=['P015','P031','P063','P127']:raise ValueError('grid identity')
t=text(36,44,'Poisson · measured relative L2 error',25,bold=True)+text(36,75,'Five-point stencil   /   finer grids →   /   both axes logarithmic',17)
pts=[]
for i,r in enumerate(rows):
    h=r['parameters']['h']
    e=r['relative_l2']['value']
    x=105+math.log2(1/(16*h))*278
    y=122-110*math.log10(e/.00321896444)
    if i:
        p=math.log(prev/e)/math.log(step/h)
        t+=f'<path d="M{px},{py}L{x},{y}" stroke="#00857b" stroke-width="4"/>'+text(x-225,y+13,f'p = {p:.6f}',17,'#006961')
        print(rows[i-1]['record_id'],r['record_id'],p)
    t+=f'<path d="M{x},{y}V380" stroke="#cadbde"/><circle cx="{x}" cy="{y}" r="7" fill="#036f66"/>'+text(x+10,y-5,f'{e:.4g}',17,bold=True)+text(x-27,407,f'h = 1/{round(1/h)}')
    px,py,prev,step=x,y,e,h
if abs(p-2.000130366395)>1e-9:raise ValueError('order drift')
save('poisson',435,t)
