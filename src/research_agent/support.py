"""Candidate provenance, finite retries and extractive decision records."""
from .facets import plan,direct,FacetDecision,CandidateEvidence
from .contracts import require
import re

def criteria(q):
    return plan(q,'v2' if re.search(r'v2',q,re.I) else 'v1')
supports=direct

def choose(fs,hits,k,partial):
    selected=[];budget=4096;decisions=[]
    for f in fs:
        matches=[h for h in hits if direct(h,f)]
        h=next((h for h in selected if h in matches),None)
        if h is None and len(selected)<k:
            h=next((r for r in matches if len(r['text'].encode())<=budget),None)
            if h:
                budget-=len(h['text'].encode())
                selected.append(h)
        decisions.append(FacetDecision(fid=f.fid,status='direct'if h else 'partial'if matches else 'missing',
             candidates=[r['id']for r in matches[:40]],refs=[h['id']]if h else [],
             reason='TEXT_CONDITIONS' if h else 'LIMIT' if matches else 'NO_WITNESS',missing='' if h else f.condition).model_dump())
    if len(fs)>4 or not partial and any(not d['refs']for d in decisions):selected=[]
    return selected,decisions

def select(q,hits,k,partial=False):
    return choose(criteria(q),hits,k,partial)[0]

def search_plan(rag,q,version,remote,k=3,mode='R3'):
    require(type(k)is int and 0<k<=3 and mode in ('R1','R2','R3'),'LIMIT')
    fs=plan(q,version)
    require(len(fs)<=4,'FACET_LIMIT')
    seen={};sources=[];queries=[]
    def insert(h,method):
        if h['id'] in seen or len(seen)>=40:return
        r=rag.byid[h['id']]
        require(all(h[a]==b for a,b in r.items())and(not remote or r['remote']) and (not r['doc'].startswith('policy') or r['version']==version),'BAD_SOURCE')
        seen[h['id']]=h
        c=CandidateEvidence(source_id=r['doc'],source_version=r['version'],chunk_id=r['id'],anchor=r['anchor'],start=r['start'],end=r['end'],text=r['text'],source_hash=r['source_hash'],remote=r['remote'],score=float(h.get(method) or 0),method=method)
        sources.append(c.model_dump())
    method=getattr(rag,'default_method',None)or('rrf' if rag.x is not None else 'bm25')
    def find(query,limit):
        rows=rag.search(query,limit,version=version,remote=remote,distinct=False)
        queries.append(dict(query=query,ids=[h['id']for h in rows]))
        for h in rows:insert(h,method)
    find(q,16)
    if mode!='R1':
        for f in fs:
            if len(queries)>=3:break
            if not any(direct(h,f)for h in seen.values()):find(f.query+' '+f.span,8)
        # Neighbours cannot cross documents, versions, permission, or PDF pages.
        for h in list(seen.values())[:4]:
            group=[r for r in rag.rows if (r['source_hash'],r['doc'],r['version'],r['remote'])==(h['source_hash'],h['doc'],h['version'],h['remote']) and (r['anchor']==h['anchor']or h['anchor'].startswith('para'))]
            n=group.index(rag.byid[h['id']])
            for j in (n-1,n+1):
                if 0<=j<len(group):insert(group[j]|dict(match=False,rank=0,rrf=None,dense=None,bm25=0.),'neighbor')
    chosen,why=choose(fs,list(seen.values()),k,mode=='R3')
    # On a miss expose one untrusted candidate for diagnostics, not a claim.
    hits=[h|dict(match=True)for h in chosen]or[h|dict(match=False)for h in list(seen.values())[:1]if len(h['text'].encode())<=4096]
    return hits,dict(queries=queries,pool=sources,facets=[f.model_dump()for f in fs],decisions=why)

def evidence(rag,query,version,remote,k=3):
    return search_plan(rag,query,version,remote,k)[0]