import json, math
from pathlib import Path
data=json.loads((Path(__file__).resolve().parents[1]/'docs/rc4_counts.json').read_bytes())
for name,denom in [('A',12),('B',16)]:
    k,n=data[name]
    if n!=denom or type(k) is not int or not 0<=k<=n:raise ValueError(name)
    z=1.959964;p=k/n
    half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))
    print(name,'automatic',k,n,p,[(p+z*z/(2*n)+sign*half)/(1+z*z/n) for sign in (-1,1)])
print('A+B requests',sum(data['calls']),'tokens',sum(data['tokens']))

review=data['owner_review']
if review['B']!=review['B3'] or not 12<=review['positive']<=review['B'][1]:
    raise ValueError('review scope')
for name,n in [('A',12),('B',16),('RRF@5',20),('direct',22),('facet',23),('refusal',2)]:
    k,total=review[name]
    if type(k)!=int or total!=n or not 0<=k<=n:
        raise ValueError(name)
    z=1.959963984540054
    d=n+z*z
    c=(k+z*z/2)/d
    e=z*math.sqrt(k*(1-k/n)+z*z/4)/d
    print(name,'owner reviewed' if name!='RRF@5' else 'historical retrieval',f'{k}/{n}',f'{k/n:.2%}',f'[{max(0,c-e):.2%}, {min(1,c+e):.2%}]')
if [sum(p[i]for p in review['methods'].values())for i in (0,1)]!=review['A']:
    raise ValueError('diagnostic methods')

c=data['additional_screen']
for label,n in [('first',16),('supplemented',16),('baselines',8)]:
    v=c[label]
    if set(v)!={'both','first_only','second_only','neither','missing'} or any(type(t)!=int or t<0 for t in v.values()) or sum(v.values())!=n:
        raise ValueError(label)
    gaps=c['original_missing_by_method'] if label=='first' else [0,0]
    if sum(gaps)!=v['missing']:raise ValueError('missing cells')
    for j,side in enumerate(('first_only','second_only')):
        k=v['both']+v[side]+(c['observed_partner_passes'][j] if label=='first' else 0)
        z=1.959963984540054
        mid=(k+z*z/2)/(n+z*z)
        half=z*math.sqrt(k*(1-k/n)+z*z/4)/(n+z*z)
        m=(('Manual','Graph')if n==16 else ('No tools','Standard retrieval'))[j]
        print(label,m,'automatic',f'{k}/{n}',f'[{mid-half:.2%}, {mid+half:.2%}]','observed',f'{k}/{n-gaps[j]}')
print('Additional attempts',c['attempts'],'usage records',c['settled'],'tokens',c['tokens'],'review',c['review'])
