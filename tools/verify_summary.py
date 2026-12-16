"""Recompute position counts and load latencies without labels, text or application imports."""
import json,statistics,math,hashlib,sys
from pathlib import Path
from precision import compare
def need(x):
    if not x:raise ValueError('invalid aggregate')
def summarize(d):
    ratios={}
    for m,rows in d['positions'].items():
        need(len(rows)==24 and all(len(x)==5 and all(type(v)is int and v>=0 for v in x)and x[1]<=x[0]and x[3]<=x[2]and x[4]<=1 for x in rows))
        n,c,a,j,complete=map(sum,zip(*rows))
        ratios[m]=dict(necessary=n,covered=c,claims=a,aligned=j,complete=complete,positive=sum(x[0]>0 for x in rows),refused=sum(x[0]==x[2]==0 for x in rows))
    rank={}
    for m,rows in d['ranks'].items():
        need(len(rows)==20 and all(type(i)is int and 0<=i<=10 for i in rows))
        rank[m]=dict(recall=sum(1<=i<=5 for i in rows)/20,mrr=statistics.mean(1/i if i else 0 for i in rows))
    load={}
    for n in [1,2,4,8]:
        gs=[x for x in d['load']if x['n']==n]
        times=sorted(v for g in gs for v in g['duration'])
        need(len(gs)==5 and len(times)==5*n and all(x>0 and math.isfinite(x)for x in times))
        i=.95*(len(times)-1);j=int(i)
        completed=sum(x['completed']for x in gs)
        load[str(n)]=dict(planned=5*n,completed=completed,duration=[round(1000*statistics.median(times),4),round(1000*(times[j]+(times[j+1]-times[j])*(i-j)),4)],throughput=completed/sum(g['wall']for g in gs))
    return dict(ranks=rank,positions=ratios,load=load)
if __name__=='__main__':
    root=Path('evaluation/public')
    raw=(root/'rc2_counts.json').read_bytes()
    exp=json.loads((root/'rc2_expected.json').read_text())
    need(hashlib.sha256(raw).hexdigest()==exp['sha'])
    result=summarize(json.loads(raw))
    compare(result,exp['metrics']);print(json.dumps(result,indent=2))
