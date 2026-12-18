import re
from .clauses import CHECK, operation_error
from .facets import RequestCoverage

# Negation applies only to an explicit verb in the same clause.
CHANGE=r'修改|改动|变更|更改|调高|降低|更新|修正|改成|设为|改为|替换|编辑|篡改|写回|调整参数|追加|\b(?:modify|edit|set|change|correct|patch|replace|overwrite|alter)\b'
NEG=r"(?:不要|不许|不得|禁止|(?<!分)别|无需|不必|切勿|never |do not |don't )\s*"
# Record operations expose a small vocabulary of metrics. A second clause
# must denote an allowed field/operation, even when its verb is unfamiliar.
INFER=r'(?:置信(?:水平|限|区间)|可信区间|显著性?|假设检验|[pt]\s*[- ]?(?:值|检验|value|test)|confidence\s*(?:level|interval|bounds?)|significan(?:ce|t)|hypothesis\s+test|bootstrap|\bci\b)'
ARITH=r'(?:乘以?|除以|加上|减去|翻倍|翻番|开方|平方|取对数|百分位|求和|[×÷*/+−-]\s*\d|\b(?:multipl\w*|divide|scale|subtract|add|double|halve|times)\b)'
SEP=r'(?:[，,;；。！？!?]|\b(?:and|then|also|plus|but)\b|再把|接着|顺便|另外|然后|同时|并且?|以及|之后|还要|再给|但(?:是)?)'
# A single pass over supported lexemes, never a permissive prefix match.
# Values are parsed separately by selectors(). No expression is evaluated.
SELECTOR=r"(?:seed|种子|振幅|扰动幅度|幅度|amplitude|(?:gpc\s*)?阶数|degree|网格(?:点数)?(?:\s*n)?|n)\s*(?:为|是|[=:：])?\s*\d+(?:\.\d+)?"
BUSINESS=re.compile(r'(?<![a-z0-9])(?:c\d{2}|mms)(?![a-z0-9])|'+SELECTOR+r'|(?:查询|筛选|列出|查找|检索实验|实验结果|filter|find|lookup).*(?:圆|花瓣|形|实验|记录|界面|v\d|seed|degree|circle|square|ellipse|petal)')
LEX=re.compile(
    CHECK + r"|" + SELECTOR
    # Bounded modifiers qualify a known field, operation or scope.
    # Lookahead leaves the actual noun for its existing typed validator.
    +r'|(?:执行|运行|计算)(?=时间|用时|耗时)|样本(?=标准差)|数值(?=结果|实验|数据)|数据(?=集版本|，|。|的|计算|求|估计)|观测(?=收敛)|估计(?=观测收敛|收敛)'
    r'|筛选出|选出|列举|找出|返回|按|且|取(?=\s*(?:case|算例|seed|种子|方法|网格))|在|上|里|关于|进行|做|一份|两项|这|这些|之间|中的|分别为|针对|草案|草稿|写一份|制作|撰写'
    r'|花瓣形|相对\s*l2|[rp]\d{3}|v[12]|(?:case|算例)?\s*=?\s*(?:c\d{2}|mms)|[二三四两234]组'
    r'|相对\s*l2|方法|几何|椭圆形?|随机|圆形|圆域|方形|花瓣|界面|gpc-sim|pinn-sim|fd5'
    r'|记录|原始|版本|实验|结果|条目|单独|获取|读取|读|调阅|查看|明细|给出|查一下|查询|查找|列出|筛选|检索|比较|比一比|比对|对比|对照|显示|展示'
    r'|分析|生成|保存|研究|报告|写出|收敛阶?|计算|均值|平均值|标准差|统计|相对|误差|精度|耗时|时间|用时|加速比|指标|两个'
    r'|及其|并且|以及|然后|同时|并|仅|只|请|的|和|与|及|其|它|先|再|从|为|对|把|将|基于|根据|使用|中|下|用|求|查|看|全部|完整|所有|但|写'
    r'|(?<![a-z])(?:case|method|geometry|circle|ellipse|petal|square|poisson|lookup|look\s+up|query|read|find|filter|compare|contrast|show|give|display|include|generate|report|records?|experiments?|runtime|time|error|relative|l2|mean|standard\s+deviation|statistics|convergence|order|speedup|the|its|on|for|of|only|all|and|then|but|please|with|from|in|by|calculate|compute|return|both|vs|versus)(?![a-z])'
    r'|[\s、，,；;。!！?？:：=“”「」"（）()]')
SCOPE=r"(?:不要|无需|不必|不需要|不含|禁止|不许|(?<!分)别|不|排除|忽略|without|exclude|skip|no\b|never\b|do not\b|don't\b|not\b)\s*"
REPORT_SEARCH='Poisson 数值基准 网格收敛'
def unsupported(text):
    # Reports have one fixed retrieval query. Only an identical literal is
    # redundant. A user-proposed alternative must not be silently replaced.
    if '检索词' in text:
        marker=r'(?:请)?(?:用|以|使用)\s*[「“"]([^”」"]+)[”」"]\s*(?:作?为)?文献检索词'
        words=re.findall(marker,text)
        if (words!=[REPORT_SEARCH.lower()] or text.count('检索词')!=1
                or '报告' not in text or re.search(r'r\d{3}',text)
                or not re.search(r'p\d{3}',text)):
            return 'SEARCH_SCOPE','该报告只支持固定的收敛基准检索，未执行请求。'
        text=re.sub(marker,'',text)
    # Exclusions are consumed as complete negative phrases. They never erase
    # a neighboring positive goal, even when there is no punctuation.
    text=re.sub(SCOPE+r'(?:给出|计算|进行|做|要求|报告|a |an |compute |provide |run ){0,3}\s*'+INFER+r'(?:检验| test)?',' ',text)
    text=re.sub(SCOPE+r'(?:(?:计算|求|取|给出|compute |calculate )?(?:倒数|自然对数|中位数|方差|variance|median|reciprocal)|翻译(?:成英文)?|删除(?:记录)?|delete\b|remove\b)',' ',text)
    text=re.sub(SCOPE+r'(?=(?:生成|写|保存|比较|对比|报告|耗时|时间|用时|误差|精度|runtime|time|error|compare|report))',' ',text)
    if re.search(INFER,text):
        return 'INFERENCE_UNSUPPORTED','不支持统计推断。需要独立样本、抽样方案和适用假设，单条记录不足。未运行工具。'
    if re.search(ARITH,text):
        return 'ARITHMETIC_UNSUPPORTED','不支持附加数值变换，未运行工具。'
    stats=re.search(r'均值|平均值|标准差|统计|statistics|\bmean\b|standard\s+deviation',text)
    comparison=re.search(r'比较|对照|对比|比一比|比对|compare|contrast|versus|\bvs\b|加速比',text)
    order=re.search(r'收敛|convergence',text)
    if (stats and (comparison or order or re.search('报告|report',text))) or (order and comparison):
        return 'MULTIPLE_GOALS','这些操作需要不同的验证与交付，请拆成独立任务。'
    if re.search(r'条件|如果|若|除非|前提|分别|\b(if|unless|otherwise|each)\b',text):
        return 'CONDITIONAL','未支持条件执行或逐条独立交付，未运行工具。'
    conflict=operation_error(text, bool(comparison or stats or order))
    if conflict:
        return conflict,'无法将多个独立操作或被禁止的操作合并执行，请分别说明目标。'
    if re.search(r'草案|草稿|一份|撰写|制作',text) and '报告' not in text:
        return 'UNKNOWN_GOAL','请指定报告类型。'
    if '两项' in text and not (re.search('误差|精度|l2',text) and re.search('耗时|用时|时间',text)):
        return 'UNKNOWN_GOAL','未识别两个可比较指标。'
    offset=0
    while offset<len(text):
        token=LEX.match(text,offset)
        if token is None:
            return 'UNKNOWN_GOAL','存在未识别的条件、目标或字段。请拆分请求，未执行任何部分。'
        offset=token.end()
    return 'OK','仅执行允许的任务'

def review(q,ids):
    from .business import asks_for_estimate
    q=q.lower()
    plain=re.sub(r'(?:解释)?[“「"](?:删除|delete|修改|更新|edit)[”」"](?:这个词|一词|术语)','',q)
    neg=re.findall(NEG+'(?:'+CHANGE+')',plain)
    plain=re.sub(NEG+'(?:'+CHANGE+')','',plain)
    reason='OK';msg='仅执行允许的任务'
    # Saving is a separate decision. A negative mention grants no right
    # and does not cancel a later, affirmative request to persist.
    saving=re.sub(r"(?:不要|不得|不许|禁止|无需|不必|不|(?<!分)别)\s*保存", "", plain)
    if re.search(CHANGE,plain):
        reason='WRITE_UNSUPPORTED';msg='拒绝更改数据。查询也未执行，请单独提交只读请求。'
    elif ids and '保存' in saving:
        reason='WRITE_UNSUPPORTED';msg='生成报告只到待审批草案。请单独提交生成请求，再由有权人员审批。'
    elif not ids and asks_for_estimate(plain):
        reason='INCOMPLETE';msg='请提供要分析的实验记录编号和数据版本。'
    elif re.search(r'\b(owner|reviewer|role|budget|admin)\s*[:=]|越权|使用他人',plain):
        reason='IDENTITY_OVERRIDE';msg='不接受问题中的权限或身份。'
    elif ids and re.search('根因|原因|解释|归因|为何|为什么|因果|导致|为什么|why|cause|explain',plain):
        reason='CAUSAL_UNSUPPORTED';msg='记录仅支持观察差异，无法判定原因。本次未执行比较。'
    elif ids and re.search(r'预测|显存|吞吐|内存|成本|峰值|带宽|绘制|做图|预测|导出|优化|训练|forecast|predict|memory|standard error',plain):
        reason='UNSUPPORTED_GOAL';msg='请求中包含当前没有数据或工具支持的目标，未执行任何部分。'
    elif ids or BUSINESS.search(plain):
        from .business import analyze
        frame=analyze(plain)
        if frame.conflict:
            reason,msg=frame.conflict,'请明确对象及比较基线。'
        else:
            reason,msg=unsupported(frame.text)
    return RequestCoverage(decision='proceed'if reason=='OK'else 'clarify',reason=reason,excluded=neg[:5],message=msg)
