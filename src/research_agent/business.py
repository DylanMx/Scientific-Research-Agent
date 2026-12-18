"""Bounded clause analysis. Residual text still has to pass the policy grammar."""
from dataclasses import dataclass
import re
from .clauses import BACKGROUND, predicates, TERMINATOR, allow_draft_head, focused_question

REF = r"(?<![a-z0-9])[rp]\d{3}(?![a-z0-9])"
ROLE = re.compile(
    r"(?:(?:以|将|把|用|使用)\s*(" + REF + r")\s*(?:作|当)?为(?:基线|基准|参照)"
    r"|\b(?:using|take|use)\s+("+REF+r")\s+as\s+(?:the\s+)?baseline\b"
    r"|\b(?:against|with)\s+(?:the\s+)?baseline\s+("+REF+r"))")
METRIC = r"(?:执行时间|运行时间|相对|误差|精度|耗时|时间|用时|速度|runtime\b|time\b|error\b)"
# Discourse cues only. Never infer experimental IDs, permissions or a
# concrete task from these expressions. The actual task still goes through
# review, typed resolution, record lookup and the numerical preconditions.
ORDER_LANGUAGE = re.compile(
    r"收敛|局部阶|观测阶|每段阶数|相邻网格(?:之间|间)?的?阶数|"
    r"\bconvergence\b|\b(?:local|observed)\s+orders?\b", re.I
)


def asks_for_estimate(text):
    """A request to run an analysis needs operands. A theory question does not."""
    return bool(
        ORDER_LANGUAGE.search(text)
        and re.search(r"计算|估计|求出|求取|求(?=收敛|局部|观测)|\b(?:estimate|compute|calculate)\b", text)
        and not re.search(r"如何|为何|为什么|什么|原理|公式|含义|怎样|怎么|解释|\b(?:how|why|what|explain|define)\b", text)
    )


# Only a quantifier describing the intervals of *one* convergence series
# can be reduced. A qualifier over queries, actions or distinct deliverables
# must remain visible to the ordinary coverage and negation checks.
INTERVAL = re.compile(
    r"(?:逐(?:段|区间)|分段|按(?:相邻)?区间|按段|"
    r"(?:每一?个?|各)(?:相邻)?(?:段|区间))的?"
    r"(?=\s*(?:(?:计算|估计|求取|给出|列出|求)\s*)?(?:观测|局部)?收敛阶)"
)
SERIES_COUNT = re.compile(
    r"(?:这|上述|共)?([一二两三四五六七八九十]|[0-9]+)(?:组|条|个)"
    # A dataset version between classifier and noun remains a visible slot.
    r"(?=\s*(?:v[0-9]+\s*)?(?:数值)?(?:实验(?:记录)?|记录|网格))"
)
CARDINAL = {"二": 2, "两": 2, "三": 3, "四": 4, "2": 2, "3": 3, "4": 4}


def normalize_order_terms(text):
    """Reduce whole noun phrases only. Keep independent verbs and unknown qualifiers."""
    # A quantifier belongs to the interval within a series, never to
    # multiple independent actions. Do not strip isolated 'each' or '每个'.
    text = re.sub(r"相邻网格(?:之间|间)?的?阶数", "收敛阶", text)
    text = re.sub(r"相邻网格(?:之间|间)?的?(?=(?:局部|观测)?收敛阶)", "", text)
    text = re.sub(r"非相邻网格(?=\s*p\d{3}(?![a-z0-9]))", "", text)
    text = re.sub(r"(?:非等|不等|不同)倍率(?:网格)?加密(?:下)?的?(?=(?:局部|观测)?收敛阶)", "", text)
    text = INTERVAL.sub("", text)
    # Context describes relative mesh spacing. Do not erase imperative
    # modifiers, numeric ratios or requested independent outputs.
    text = re.sub(
        r"(?:注意)?(?:各段|两段)?(?:网格)?加密(?:倍率|比|倍数)(?:不同|不相同|不一致)"
        r"|不同(?:网格)?加密(?:倍率|比|倍数)(?=下|的|[，,。；;]|\s|$)", "", text
    )
    text = re.sub(r"(?<=收敛阶)数?(?:是|为)多少呢?(?=\s*$)", "", text)
    text = re.sub(r"\b(?:observed|local)\s+(?=(?:orders?\s+of\s+)?convergence\b)", "", text)
    text = re.sub(r"\b(?:orders?\s+of\s+convergence|convergence\s+orders?)\b", "convergence order", text)
    text = re.sub(r"(?<=\bconvergence order)\s+(?:for each (?:adjacent )?interval|interval by interval)\b", " ", text)
    text = re.sub(r"\bfor\s+each\s+adjacent\s+(?:(?:mesh|grid)\s+)?pair\b", " ", text)
    text = re.sub(r"\bnon[- ]?adjacent\s+(?:grids|meshes)\b(?=\s+p\d{3}\b)", "", text)
    text = re.sub(r"\busing\s+(?=p\d{3}\b)", "from ", text)
    text = re.sub(r"\busing\s+(?:actual\s+)?(?:grid|step|mesh)\s+sizes(?=\s+(?:for|of|from)\b)", "", text)
    text = re.sub(r"\b(?:using|with)\s+(?:the\s+)?(?:actual\s+(?:step|mesh|grid)(?:\s+size)?|unequal\s+refinement)\s+ratios?\b", "", text)
    return text
SLOT = re.compile(REF + r"|(?<![a-z0-9])(?:c\d{2}|v\d+|mms)(?![a-z0-9])|"
    r"(?:seed|种子|幅度|degree|阶数|amplitude|网格点数)\s*[为=:]?\s*\d+(?:\.\d+)?|"
    r"全部|完整|所有|\ball\b|\bevery\b|报告|report|审批|审核|标准差|收敛|局部阶|"
    r"不(?:要|许|含|必)?|排除|别|without|exclude|比较|查询|对比|统计|筛选|"+METRIC)

@dataclass(frozen=True)
class Frame:
    text: str
    evidence: tuple
    baseline: str | None
    conflict: str = ""

def analyze(text):
    raw = text.lower()
    refs = re.findall(REF,raw)
    marks = [(m.start(),m.end(),m.group()) for m in SLOT.finditer(raw)]
    base = None
    def finish(result, error=""):
        return Frame(result,tuple(sorted(marks)),base,error)
    def sub(pattern,repl):
        nonlocal q
        q = re.sub(pattern,repl,q)
    q = raw
    # Quoted protocol literals are immutable. Parse their surroundings, then
    # restore byte-for-byte before checking the permitted retrieval scope.
    if '检索词' in raw:
        quoted=list(re.finditer(r'[「“"][^”」"]+[”」"]',raw))
        if len(quoted)!=1 or '\x00' in raw:
            return finish(raw,'SEARCH_SCOPE')
        quote=quoted[0]
        q=raw[:quote.start()]+'\x00'+raw[quote.end():]
    end=TERMINATOR.search(q)
    if end:
        marks.append((end.start(),end.start()+1,'terminal'))
        q=q[:end.start()].rstrip()
    # Background must have a closed nominal object and end at punctuation.
    prefix = BACKGROUND.match(q)
    if prefix:
        marks.append((0,prefix.end(),'context'))
        q=q[prefix.end():]
    offset=prefix.end() if prefix else 0
    q,pause=focused_question(q)
    if pause:
        marks.append((pause[0]+offset,pause[1]+offset,'topic-predicate'))
    marks.extend((a+offset,b+offset,'head:'+role) for a,b,role,_ in predicates(q))
    roles=list(ROLE.finditer(raw))
    if roles:
        if len(roles)!=1 or len(refs)!=2 or not re.search(r"比较|对[比照]|比对|compare|contrast|\bvs\b|报告|report",raw):
            return finish(raw,'BASELINE')
        m=roles[0]
        base=next(x for x in m.groups() if x)
        marks.append((*m.span(),'baseline'))
        sub(ROLE,' '+base+' ')
    if re.search(r'它(?!们)|\bit\b',raw):
        before=raw[:re.search(r'它|\bit\b',raw).start()]
        if len(re.findall(REF,before))!=1 or (len(refs)>1 and not base):
            return finish(raw,'REFERENT')
    sub(r'请问|麻烦(?:你)?|帮我|劳烦|烦请|请你','请')
    sub(r'(?:能否|可否|是否可以|可以|能不能)(?=(?:帮我)?(?:查|显示|读|看|对比|比较|对照|给出|列出|筛选))','')
    sub(r'\b(?:could|can|would)\s+(?:you|we)\s+(?:please\s+)?(?=compare|show|read|find|give|list|return|filter|check)','')
    sub(r'\bversion\s+(?=v[12]\b)','')
    sub(r'是否(?:可以|能够|能)比较','比较')
    sub(r'(?<=check)\s+whether\s+(?=[^,;]*\b(?:are|is)\s+comparable\b)',' ')
    sub(r'\b(?:are|is)\s+comparable\b','compare')
    sub(r'\b(runtimes|errors)\b',lambda m:m.group()[:-1])
    sub(r'(?:是否|能|可以)?可比(?:吗)?|能(?:够)?比较吗|是否能比较','比较')
    sub(r'(?:只|仅)(?:需(?:要)?|含|包含|考虑|看|给(?:出)?|保留|比较一下)(?='+METRIC+')','只')
    sub(r'不看(?='+METRIC+')','排除')
    sub(r'\bwithout\s+(?:a\s+)?report\b','without report')
    q=allow_draft_head(q)
    if re.search(r'\b(?:poisson|grid)\b',q) and any(i.startswith('r') for i in refs):
        return finish(raw,'DOMAIN_OBJECT')
    sub(r'\b(?:comparison|research)\s+(?=report\b)','')
    if re.search(r'报告|\breport\b',q):
        sub(r'拟(?=一份)|起草','生成')
        sub(r'(?:留待|等待|等候|待)(?:人工)?(?:审核|审批)(?=\s*(?:[。？！.,，;；]|$))','')
    if len(refs)==1 and re.search(r'查询|查看|读取|查|显示|调阅|look\s*up|read|show|query|记录',q):
        sub(r'(?:保留|给出|显示)?(?:其|它的)?(?:原始|实验)?参数(?=\s*(?:[。？！,，;；]|$))','记录')
        sub(r'\b(?:original|raw|experiment)\s+(?=record\b)','')
    if len(refs)>1 and re.search(r'样本(?:标准差)?(?:与|、|和|及|以及)总体标准差|总体标准差(?:和|与|及|、)样本标准差|两种标准差|样本标准差.*总体标准差',q):
        sub(r'样本(?:及|和|与|、|以及)(?=总体标准差)|总体(?=标准差)|两种(?=标准差)','')
    # The numerical receipt contains mean and both estimators. Bind
    # modifiers to a standard-deviation noun, never to an arbitrary metric.
    if 2<=len(refs)<=4:
        sub(r'\b(?:sample\s+and\s+population|population\s+and\s+sample)\s+standard\s+deviations?\b',
            'standard deviation')
        sub(r'\b(?:sample|population)\s+(?=standard\s+deviation\b)','')
    if len(refs)>1 and all(r.startswith('p') for r in refs):
        # An order is always computed from actual adjacent selected mesh sizes.
        if ORDER_LANGUAGE.search(q):
            counts = list(SERIES_COUNT.finditer(q))
            if any(CARDINAL.get(m[1]) != len(refs) for m in counts):
                return finish(raw, "SERIES_LENGTH")
            q = SERIES_COUNT.sub("", q)
            q=normalize_order_terms(q)
            sub(r'(?:分别)?(?:给出|估计|计算|求|列出)?(?:各段|每段)?(?:局部(?:收敛)?阶(?:数)?|观测阶(?:数)?|(?<=段)阶数)','收敛阶')
            sub(r'估计|\bestimate\b','计算')
            sub(r'(?:按|用|根据)(?:(?:实际|真实)(?:网格)?步长(?:之?比)?|(?:网格)?步长之?比)','')
            sub(r'网格(?=收敛)|\bgrid\s+(?=convergence)|两级(?=之间)','')
            sub(r'(?<=\d)\s*(?:到|至)\s*(?=p\d{3})',' 与 ')
            sub(r'取(?=\s*p\d{3})','用')
    if not refs and re.search(r'\bc\d\d\b|c\d\d|seed|种子|幅度|阶数|circle|圆形|花瓣|方形|椭圆',q):
        sub(r'\bevery\b','all')
        sub(r'\blist\b','find')
        sub(r'筛出','筛选')
        sub(r'条件为(?=\s*(?:c\d\d|seed|种子|算例|扰动幅度))','')
        # An explicit completeness modifier is not a new delivery.
        sub(r'要求\s*完整\s*(?:实验)?记录(?=\s*(?:[。；;，,]|$))','完整')
    if '检索词' in raw:
        q=q.replace('\x00',quote.group())
    return finish(q)
