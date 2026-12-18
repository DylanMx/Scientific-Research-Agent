"""Explicit record deliverables. This layer cannot grant a new tool capability."""
from dataclasses import dataclass
import re
from .contracts import require
from .clauses import predicates, operation_error
from .requests_policy import SEP,SCOPE

FULL=r'(?:全部|所有|完整|\ball\b)'
ITEM=r'(?:(?:原始|实验|完整|raw\s+|experiment\s+)*)(?:记录|条目|明细|records?\b)'
DISPLAY=r'(?:列出|给出|显示|展示|查看|获取|读取|提供|show|give|display|list|return)'
EXCLUSION=re.compile(SCOPE+r'(?:'+DISPLAY+r'\s*)?'+FULL+r'\s*(?:'+ITEM+r'|版本|versions?)\s*(?=$|[，,。;；]|并|但)',re.I)

@dataclass(frozen=True)
class Goal:
    operation:str
    objects:tuple
    version:str
    fields:tuple
    delivery:str
    dependency:str
    scope:str

def obligations(q,t):
    k=t['kind']
    if k in ('clarify','qa'):return ()
    from .business import analyze
    text=analyze(EXCLUSION.sub('',q.lower())).text
    fields=tuple(t.get('metrics') or ([t['metric']] if 'metric'in t else []))
    objects=tuple(t.get('records') or sorted((a,b) for a,b in t['filters'].items() if b is not None))
    result=[]
    def add(delivery,scope='selected',depends='validated receipts'):
        result.append(Goal(k,objects,t['version'],fields,delivery,depends,scope))
    add(k,'all matching' if t.get('complete') else 'selected',
        'query_experiments' if k in ('statistics','order','report') else 'validated receipts')
    # Scope attaches to a read, not a comma index. A leading version,
    # condition or topical object does not consume the primary predicate.
    if operation_error(text,k not in ('filter','lookup')):
        add('independent_operation','global')
    prior_read=False
    for i,part in enumerate(re.split(SEP+r"|[和与及](?=(?:全部|所有|完整|原始|记录))",text)):
        if re.search(FULL+r'\s*(?:实验|记录)?(?:版本|versions?)',part):
            add('versions','cross-version')
        raw=re.search(ITEM,part)
        expanded=re.search(FULL,part)
        initial_filter = k=='filter' and not prior_read
        if raw and not initial_filter and (i or expanded and k not in ('lookup','filter') or re.search(DISPLAY+r'\s*(?:'+FULL+r')?\s*'+ITEM,part)):
            add('record','global' if expanded and i else 'selected')
        if k=='lookup' and expanded and not re.search(r'完整\s*(?:原始)?记录',part):
            add('record','global')
        if i and expanded and not initial_filter and not raw and re.search(DISPLAY,part):
            add('unknown','global')
        if i and re.search(r'均值|统计|标准差|mean|statistics',part) and k!='statistics':
            add('statistics')
        prior_read |= any(k in ('fetch','check','present') for _,_,k,_ in predicates(part))
    return tuple(result)

def covered(q,t):
    return all(g.scope not in ('global','cross-version') and
               (g.delivery==g.operation or (g.delivery=='record' and g.operation in ('lookup','filter')))
               for g in obligations(q,t))

def verify_delivery(q,t,rows,out):
    require(covered(q,t),'GOAL_MISMATCH')
    if out['status'] not in ('ANSWERED','DRAFT') or t['kind']=='qa':return
    for goal in obligations(q,t):
        require(out['version']==goal.version and out['refs']==[x['execution_id'] for x in rows],'GOAL_MISMATCH')
        if goal.operation=='filter':
            if t['complete']:require(not out['facts']['truncated'],'INCOMPLETE')
        else:
            require(tuple(out['records'])==goal.objects,'GOAL_MISMATCH')
        if goal.dependency=='query_experiments':
            require(any(r['intent']['name']==goal.dependency for r in rows),'LINEAGE')
        if goal.fields:
            require(set(goal.fields)=={r['intent']['args']['metric'] for r in rows if 'metric' in r['intent']['args']},'METRICS')
