"""Audit exact identities and finite numerical fields. Do not use assert in production."""
import math,json
from pathlib import Path
from hashlib import sha256

TOLERANCES={'error':(1e-10,1e-14),'order':(1e-10,1e-10),
 'relative_residual_check':(1e-10,1e-14),'throughput':(1e-10,1e-12),
 **{k:(1e-12,1e-12)for k in ['recall','mrr','ndcg']},
 **{k:(0,5e-5)for k in ['accept','first','queue','duration']}}
def compare(actual,reference,path=(),audit=None):
    def bad(s):raise ValueError('.'.join(map(str,path))+': '+s)
    if type(reference)is not type(actual):bad('type')
    if type(actual)is dict:
        if set(actual)!=set(reference):bad('schema')
        for k in actual:compare(actual[k],reference[k],path+(k,),audit)
    elif type(actual)is list:
        if len(actual)!=len(reference):bad('count')
        for i,a in enumerate(actual):compare(a,reference[i],path+(i,),audit)
    elif type(actual)is float:
        key=next((k for k in reversed(path)if type(k)is str),'')
        r,a=TOLERANCES.get(key,(0,0))
        delta=abs(actual-reference)
        lim=max(a,r*max(abs(actual),abs(reference)))
        if not math.isfinite(actual)or not math.isfinite(reference)or delta>lim:bad('nonfinite or outside tolerance')
        if key=='relative_residual_check'and not 0<=actual<1e-10:bad('residual')
        if audit is not None:audit.append(dict(field=path,actual=actual,reference=reference,delta=delta,limit=lim))
    elif actual!=reference:bad('exact')

def verify_files():
    for path,h in json.loads(Path('evaluation/public/science_files.json').read_text()).items():
        if sha256(Path(path).read_bytes()).hexdigest()!=h:raise ValueError('changed: '+path)
