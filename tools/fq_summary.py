'''Aggregate arithmetic only. No paid calls, sealed questions or private judgments.'''
import json
from pathlib import Path
from rc5_summary import report,wilson
def require(v):
    if not v:raise ValueError('inconsistent U aggregates')
x=json.loads((Path(__file__).resolve().parents[1]/'docs/fq_aggregate.json').read_bytes())
require(x['edition']=='U' and x['approved_release']is False and x['scope']=='first run, automated and reviewed aggregates')
print('Automatic upper bounds')
report(['Manual','Graph'],x['pair'],16)
report(['LLM only','Standard RAG'],x['baseline'],8)
r=x['retrieval']
require(len(r)==7 and all(0<=a<=b and b==2 and c in (0,1)for a,b,c in r))
k=sum(a>0 for a,b,c in r)
print('Documents, any hit',k,len(r),wilson(k,len(r)),'all',sum(a==b for a,b,c in r))
print('Micro',sum(a for a,b,c in r),sum(b for a,b,c in r),'entered',sum(c for a,b,c in r))
print('API calls',x['requests'],'tokens',x['tokens'],'estimated peak CNY',x['known_e8']/10**8)

review=x['reviewed']
require(not review['eligible'] and review['ai_assisted'] and review['reviewers']==1)
print('Strict outcomes after owner review with AI assistance')
for group,methods,n in [('pair',['B2','B3'],16),('baseline',['B0','B1'],8)]:
    cells=review[group]
    require(sum(cells)==n and all(type(k) is int and k>=0 for k in cells))
    a,b,c,d=cells
    for i,m in enumerate(methods):
        v=review['methods'][m]
        k=a+[b,c][i]
        require(v['strict']==[k,n] and k<=x[group][0]+x[group][i+1])
        print(m,k,n,'Wilson95',wilson(k,n))
        for stat in ['claim_direct','claim','facet','correctness','refusal']:
            ok,total=v[stat]
            require(0<=ok<=total)
            if total:print(' ',stat,ok,total)
        if group=='pair':
            require(v['facet'][1]==31 and v['claim'][1]==15 and v['positive']==7)
            require(v['claim'][0]<=v['claim_direct'][0] and v['claim_direct'][1]==v['claim'][1])
            print('  INSUFFICIENT_SAMPLE')
        if m=='B3':
            require(5*k<4*n)
            print('TARGET_MISSED')
    discord=b+c
    if discord:
        import math
        print('Exploratory exact McNemar',min(1,2*sum(math.comb(discord,i) for i in range(min(b,c)+1))/2**discord))
