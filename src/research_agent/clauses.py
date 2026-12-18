"""Lexical heads and object scopes for the single-operation business contract.

A predicate may introduce an independent result even when its object would
also fit an existing selector. Never reduce predicates by intersecting rows.
"""
import re

BACKGROUND = re.compile(
    r"^\s*(?:"
    r"(?:我(?:正在|在|要)?|在|为了?)?(?:核查|核对|复核|检查|回顾)"
    r"(?:之前的|过往|旧|历史|过去的)?(?:实验|数据|记录)(?:记录|数据)?"
    r"(?:(?:的)?时候|时|期间)?"
    r"|(?:when|while)\s+(?:checking|reviewing)\s+(?:(?:past|old|prior|historical)\s+)?"
    r"(?:experiments?|records?|data))\s*[,，;；]"
)
# Match complete words first. In particular the 查 inside 检查 is not 查.
CHECK=r"(?:检查|核查|核对|复核|(?<![a-z])(?:check|verify)(?![a-z]))"
FETCH=(r"(?:查一下|查询|查找|查看|读取|调阅|获取|检索实验|筛选出?|筛出|列出|列举|找出|选出|"
       r"查|读|检索(?!词)|(?<![a-z])(?:lookup|look\s+up|read|find|query|filter|list)(?![a-z]))")
PRESENT=r"(?:显示|展示|给出|返回|提供|看|(?<![a-z])(?:display|show|give|return)(?![a-z]))"
HEAD=re.compile(r"(?P<check>"+CHECK+r")|(?P<fetch>"+FETCH+r")|(?P<present>"+PRESENT+r")")
OBJECT=(r"(?:[rp]\d{3}|c\d\d|mms|seed|种子|圆形|椭圆|花瓣|方形|circle|ellipse|square|petal|"
        r"方法|几何|度数|幅度|阶数|degree|amplitude|fd5|[a-z]+-sim|记录|条目|明细|实验|records?|experiments?)")
JOIN=r"(?:[,，;；。]|随后|另外|接着|然后|并且?|再|同时|以及|[和与及且]|\b(?:and|then|also)\b)"
NEGATIVE=r"(?:不要|不必|(?<!分)别|不|不得|禁止|不要再|不许|无需|排除|never|not|no|without|don't)\s*$"

# A pause can separate a pair of operands from an interrogative predicate.
# Prove both sides before classifying it. A bare imperative, a request for
# the records themselves, or a second set of operands is a different act.
_RID = r"[rp][0-9]{3}"
_PAIR = _RID + r"(?:\s*(?:和|与|及|、|\band\b)\s*|\s+)" + _RID
_VERSION = r"(?:在\s*|in\s+)?(?:version\s+)?v[12](?:\s*(?:中|下|的))?"
_SUBJECT = re.compile(
    r"(?:(?:" + _VERSION + r")\s*)?(?:(?:实验|记录|experiments?|records?)\s*)?"
    + _PAIR + r"(?:\s*(?:" + _VERSION + r"))?"
)
_FOCUS = re.compile(
    r"(?P<pause>[，,：:])\s*(?:"
    r"(?P<metric>运行时间|执行时间|计算时间|耗时|时间|用时|误差|精度|相对\s*l2(?:\s*误差)?)"
    r"\s*(?:是否(?:可比|(?:可以|能够|能)比较)|可比吗|能(?:够)?比较吗)"
    r"|are\s+(?:their\s+)?(?P<english>runtimes?|errors?)\s+comparable)\s*\Z"
)


def focused_question(text):
    """Keep the head, all record/version tokens, and the named metric."""
    match = _FOCUS.search(text)
    if not match:
        return text, None
    heads = list(HEAD.finditer(text))
    if len(heads) != 1 or heads[0].lastgroup != "check":
        return text, None
    head = heads[0]
    prefix = text[:head.start()].strip()
    if not re.fullmatch(r"(?:(?:" + _VERSION + r")\s*[,，]?\s*)?(?:请问|请|麻烦|劳烦|please)?", prefix):
        return text, None
    subject = text[head.end():match.start()].strip()
    if not _SUBJECT.fullmatch(subject) or len(re.findall(r"v[12]", text)) != 1:
        return text, None
    if len(set(re.findall(_RID, subject))) != 2:
        return text, None
    metric = match["metric"] or match["english"]
    predicate = "compare " + metric if match["english"] else metric + "比较"
    return text[:match.start()] + " " + predicate, match.span("pause")

def predicates(text):
    """Classify heads in source order. Projection of an existing measure
    does not initiate a read. A postposed 按…筛选 only narrows the prior set.
    """
    matches=list(HEAD.finditer(text))
    for i,m in enumerate(matches):
        left=text[:m.start()]
        right=text[m.end():matches[i+1].start() if i+1<len(matches) else len(text)]
        role=m.lastgroup
        if re.search(NEGATIVE,left):
            role='denied'
        elif role=='check' and re.search(r'比较|可比|对比|compare|comparable|versus|\bvs\b',right):
            # A check governing a comparison is modal only inside its own
            # operation, never across a second independent instruction.
            split = re.search(r'[,，;；。:：]|然后|再|并且?|接着|\bthen\b|(?:\band\b|[和与及])\s*(?:对比|比较|compare)',right.split('是否')[0])
            role='check' if split else 'modal'
        elif role == "present" and re.search(r"比较|可比|对比|compare|comparable", right):
            # “Show the records, compare …” asks for two deliveries. The
            # projection “show their comparison” contains no such split.
            if re.search(OBJECT + r"[^,，;；。:：]*[,，;；。:：].*(?:比较|可比|对比|compare|comparable)", right):
                role = "fetch"
        elif role=='present' and not re.search(OBJECT,right):
            role='projection'
        elif role=='fetch' and m.group().startswith('筛选') and re.search(
                r"按\s*(?:种子|seed|幅度|阶数|degree|网格点数)\s*[为=:]?\s*\d+(?:\.\d+)?\s*$",left
        ) and not right.strip(' 。，,;；'):
            role='modifier'
        yield m.start(),m.end(),role,m.group()

def operation_error(text, analysis):
    heads=list(predicates(text))
    if any(k=='denied' for _,_,k,_ in heads):
        return 'NEGATED_OPERATION'
    reads=[x for x in heads if x[2] in ('fetch','check','present')]
    if len(reads)>1 or analysis and any(k!='present' for _,_,k,_ in reads):
        return 'MULTIPLE_GOALS'
    if reads and not analysis and re.search(r'计算(?!时间|用时|耗时)|(?<!要)求|\b(?:calculate|compute)\b',text):
        return 'EXTRA_CALCULATION'
    # A second object set may also be coordinated without repeating the verb.
    if not analysis and re.search(r'(?:记录|实验|明细|条目|records?|experiments?)\s*'+JOIN+
                                   r'\s*(?:再|另|以及|and\s+)?\s*[rp]\d{3}',text):
        return 'MULTIPLE_GOALS'
    # A set and a single identifier joined as peers have different scopes.
    # Explicit conjunction of named predicates such as case + seed remains legal.
    entity=r'[rp]\d{3}'
    selector=r'(?:c\d{2}|mms|seed\s*=?\s*\d+|种子\s*为?\s*\d+|circle|square|圆形|椭圆)'
    union=r'(?:[、和与及]|以及|\band\b)'
    if re.search(selector+r'(?:\s*v\d+)?\s*'+union+r'\s*'+entity+'|'+
                 entity+r'(?:\s*v\d+)?\s*'+union+r'\s*'+selector,text):
        return 'MULTIPLE_GOALS'
    return ''


# A final sentence terminator is punctuation only at the outer edge. Never
# consume a decimal, an extension, a second clause or a repeated period.
TERMINATOR=re.compile(r'(?<![.。!?！？])[.。!?！？]\s*\Z')

# English head of a draft request. Do not match a standalone write verb,
# paths, arbitrary nouns or a second write. Domain and records are checked
# separately by the typed intent and immutable retrieval policy.
DRAFT_HEAD=re.compile(
    r'\b(?:generate|draft|prepare|write)\s+(?:a\s+)?'
    r'(?=(?:(?:poisson\s+)?(?:grid\s+)?convergence\s+|'
    r'(?:(?:runtime|error)\s+)?(?:comparison\s+)?|research\s+)?report\b)'
)
def allow_draft_head(text):
    if len(DRAFT_HEAD.findall(text))!=1:return text
    return DRAFT_HEAD.sub('generate ',text)
