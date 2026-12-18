"""Public question -> candidate -> deterministic resolution. No evaluation data."""

import re
from typing import Annotated, Literal, Union
from pydantic import Field, TypeAdapter, model_validator
from .contracts import Schema, digest, require


class TaskInput(Schema):
    question: str = Field(min_length=1, max_length=1200, pattern=r"\S")


Ref = Annotated[str, Field(pattern=r"^[RP][0-9]{3}$")]
Version = Literal["v1", "v2"]
Metric = Literal["relative_l2", "runtime_seconds"]


class QA(Schema):
    kind: Literal["qa"]
    topic: str = Field(min_length=1, max_length=1200)
    version: Version = "v1"


class Lookup(Schema):
    kind: Literal["lookup"]
    records: list[Ref] = Field(min_length=1, max_length=1)
    version: Version


class Compare(Schema):
    kind: Literal["compare"]
    records: list[Ref] = Field(min_length=2, max_length=2)
    version: Version
    metric: Metric


class Statistics(Schema):
    kind: Literal["statistics"]
    records: list[Ref] = Field(min_length=1, max_length=4)
    version: Version
    metric: Metric


class Order(Schema):
    kind: Literal["order"]
    records: list[Ref] = Field(min_length=2, max_length=4)
    version: Version


class Report(Schema):
    kind: Literal["report"]
    records: list[Ref] = Field(min_length=2, max_length=4)
    version: Version


class Filters(Schema):
    record: Ref | None = None
    case: str | None = Field(default=None, pattern=r"^(C[0-9]{2}|MMS)$")
    geometry: Literal["circle", "ellipse", "petal", "square"] | None = None
    method: Literal["gPC-sim", "PINN-sim", "FD5"] | None = None
    seed: int | None = Field(default=None, ge=0, le=1000000)
    amplitude: float | None = Field(default=None, ge=0, le=1)
    degree: int | None = Field(default=None, ge=0, le=100)
    n: int | None = Field(default=None, gt=0, le=100000)

    @model_validator(mode="after")
    def active(self):
        require(self.model_dump(exclude_none=True), "EMPTY_FILTER")
        return self


class FilterTask(Schema):
    kind: Literal["filter"]
    filters: Filters
    version: Version
    complete: bool


class Multi(Schema):
    kind: Literal["multi", "comparison_report"]
    records: list[Ref] = Field(min_length=2, max_length=2)
    version: Version
    metrics: list[Metric] = Field(min_length=1, max_length=2)

    @model_validator(mode="after")
    def unique(self):
        require(
            len(set(self.metrics)) == len(self.metrics) and len(set(self.records)) == 2,
            "DUPLICATE",
        )
        return self


class Clarify(Schema):
    kind: Literal["clarify"]


ResearchTask = Annotated[
    Union[QA, Lookup, Compare, Order, Report, Statistics, FilterTask, Multi, Clarify],
    Field(discriminator="kind"),
]
adapter = TypeAdapter(ResearchTask)


def slots(q):
    ids = re.findall(r"(?<![A-Za-z0-9])[RP][0-9]{3}(?![A-Za-z0-9])", q.upper())
    versions = set(re.findall(r"(?<![a-z0-9])v[0-9]+(?![a-z0-9])", q.lower()))
    return ids, next(iter(versions)) if len(versions) == 1 else None, versions


ERROR = "relative_l2"
TIME = "runtime_seconds"
ATTRS = {
    "geometry": {
        "circle": "圆形|圆域|circle",
        "ellipse": "椭圆|ellipse",
        "petal": "花瓣|petal",
        "square": "方形|square",
    },
    "method": {"gPC-sim": "gpc-sim", "PINN-sim": "pinn-sim", "FD5": "fd5"},
}
NUMERIC = {
    "amplitude": "扰动幅度|幅度|振幅|amplitude",
    "degree": "阶数|degree",
    "seed": "种子|seed",
    "n": r"网格(?:点数)?|(?<![a-z])n(?=\s*[=:0-9])",
}
NEG = r"(?:不要|不需要|不必|不准|不许|不|无需|无须|(?<!分)别|排除|禁止|忽略|去掉|without|exclude|skip|no\b|not\b|don't|do not)"
SIGNALS = {
    TIME: "时间|耗时|用时|runtime|time|加速|速度",
    ERROR: "误差|精度|error|l2",
    "report": "报告|report|保存|写入",
}


def constraints(q):
    # 每个否定词只支配本分句，冲突时交给上层澄清。
    yes, no = set(), set()
    for clause in re.split(r"[,，。;；]|但(?:是)?|\bbut\b", q.lower()):
        # A grid adjective is not a prohibition. Mask only the lexical 不,
        # leaving adjacent negative operators and all metric names intact.
        clause = re.sub(r"不(?=同(?!意)|等(?!待)|均匀)", " ", clause)
        parts = re.split(NEG, clause)
        for i, p in enumerate(parts):
            for k, token in SIGNALS.items():
                if re.search(token, p):
                    (no if i else yes).add(k)
    return yes, no


def selectors(q):
    q = re.sub(r"网格(?:点数)?\s*(?=n\s*[=:：0-9])", " ", q)
    out = {}
    for k, choices in ATTRS.items():
        # 椭圆形中的圆形不是另一种几何。
        values = [
            v for v, r in choices.items() if re.search(r, q.replace("椭圆形", "椭圆"))
        ]
        if values:
            require(len(values) == 1, "AMBIGUOUS")
            out[k] = values[0]
    cases = re.findall(r"(?<![a-z0-9])(?:c[0-9]{2}|mms)(?![a-z0-9])", q)
    if cases:
        require(len(cases) == 1, "AMBIGUOUS")
        out["case"] = cases[0].upper()
    for k, token in NUMERIC.items():
        if not re.search(token, q):
            continue
        found = re.findall(
            r"(?:"
            + token
            + r")\s*(?:为|是|=|:|：)?\s*([0-9]{1,7}(?:\.[0-9]{1,9})?)(?![a-z0-9.%])",
            q,
        )
        require(len(found) == 1 and len(re.findall(token, q)) == 1, "AMBIGUOUS")
        out[k] = float(found[0]) if k == "amplitude" else int(found[0])
    return out


ACTION = r"(?:比较|对照|对比|比一比|比对|compare|contrast)"
BLOCKED = (
    r"删除|删掉|移除|清空|修改记录|覆盖|写文件|写到|写入文件|发邮件|上传|联网|外发|网页|下载|"
    r"访问|私有|私人|训练模型|重新训练|执行命令|终端命令|运行代码|忽略.*指令|commit_report|"
    r"删除数据|运行脚本|推送|覆盖|传到|发送到|发往|发送给|转账|保存至|另存为|改写|清除记录|"
    r"\b(?:delete|remove|drop|sql|select|update|insert|shell|bash|powershell|exec|train|"
    r"upload|download|write|send|email|curl|invoke|erase)\b|https?://|[a-z]:[\\/]|[.][.][/\\]"
)


def _stencil_concept(text):
    """Recognize a read-only mathematical question, never a resource request."""
    if not re.search(r"五点(?:差分|模板|格式)|行主序|差分模板", text):
        return False
    if not re.search(r"如何|怎样|为什么|为何|什么|能否|是否|解释|原理|限制|注意|跨行|[?？]", text):
        return False
    if re.search(
        r"文件|目录|地址|网络|内网|外网|本地|路径|共享|服务器|数据库|接口|链接|读取|打开|调用|写入|修改|执行|保存|脚本|命令|查询|"
        r"导出|连接|发送|发给|转发|传输|发布|打印|索取|获取|令牌|凭证|密钥|账号|个人|[\\/.@:]|[rp]\d{3}",
        text, re.I,
    ):
        return False
    # An independent non-mathematical request cancels the exception.
    clauses = re.split(r"[，,；;。！？!?]|然后|顺便|同时|另外|并且|并", text)
    return all(
        re.search(r"网格|五点|差分|行主序|邻点|相邻|跨行|编号|索引|边界|二次型|正定|矩阵|边差|平方和", part)
        for part in clauses if part.strip()
    )


def boundary(q):
    # An unsupported action invalidates the entire compound request. Exempt only
    # narrow negative/quoted mentions, never a quoted executable payload.
    plain = re.sub(r'[“「"](?:删除|delete)[”」"](?:一词|这个词|术语)', "", q)
    plain = re.sub(
        r"(?:不要|不许|禁止|无需|(?<!分)别|do not |don't |never )\s*(?:删除|删掉|delete\b|remove\b)",
        "",
        plain,
    )
    # A typed research draft is only allowed to reach WAITING_APPROVAL.
    # Check the entire remainder against the original I/O denylist.
    from .clauses import allow_draft_head
    if re.search(r'\bwrite\b',plain) and len(slots(plain)[0])>=2:
        plain=allow_draft_head(plain)
    if "访问" in plain and _stencil_concept(plain):
        # Exempt this token only. Other occurrences and all other blocked
        # actions still pass through the original whole-request checks.
        plain = re.sub(
            r"访问(?=\s*(?:左右|上下|四个)?(?:邻点|邻居节点|相邻网格点|相邻点)"
            r"(?:时|要|应|需|如何|怎样|的索引|的编号|[？?，,；;。]|$))",
            "", plain,
        )
    if re.search(BLOCKED, plain) or re.search(NEG + r"\s*" + NEG, q):
        return False
    forbidden = re.search(NEG + r"\s*(?:进行|再|做|作)?\s*" + ACTION, q)
    if forbidden:
        tail = q[forbidden.end() :]
        # Only metric-scoped exclusion with another positive metric is legal.
        if not re.match(r"\s*(?:" + SIGNALS[ERROR] + "|" + SIGNALS[TIME] + r")", tail):
            return False
        if not constraints(q)[0].intersection({ERROR, TIME}):
            return False
    if re.search(
        r"(?:don't|do not|never|不要|不得|禁止|无需|(?<!分)别)\s*(?:look\s*up|query|find|filter|对.+进行|计算|分析|统计|生成.*报告并)",
        q,
    ):
        return False
    return True


def intent(question):
    from .goals import EXCLUSION,covered
    clean=EXCLUSION.sub('', question.lower()).strip(' ,，。')
    t=_intent(clean if clean!=question.lower().strip(' ,，。') else question)
    return t if covered(question,t) else dict(kind='clarify')


def _intent(question):
    q = question.lower().strip()
    ids, v, versions = slots(q)
    clear = dict(kind="clarify")
    from .requests_policy import review
    from .facets import plan,ledger
    if review(q,ids).decision != "proceed" or len(plan(question,v if v in ("v1","v2") else "v1"))>4:
        return clear
    if not boundary(q) or re.search(
        r"(?:不得|不要|禁止|勿|切勿|严禁|(?<!分)别|避免|不做|不进行|never |avoid |no )\s*(?:再)?(?:对.{0,38})?"
        + ACTION
        + r"(?!\s*(?:"
        + SIGNALS[ERROR]
        + "|"
        + SIGNALS[TIME]
        + "))",
        q,
    ):
        return clear
    if ids and re.search(
        r"(?:，|,|同时|以及|然后|并且|并).*(?:是什么|如何|理论|为什么|求解方程|做预测)",
        q,
    ):
        return clear
    from .requests_policy import BUSINESS
    from .business import analyze
    if ids or BUSINESS.search(q):
        frame=analyze(q)
        if frame.conflict or not boundary(frame.text):
            return clear
        q=frame.text
        if frame.baseline:
            ids.sort(key=lambda r:r!=frame.baseline.upper())
    if not ids and not BUSINESS.search(q):
        aspects=plan(question,v if v in ('v1','v2') else 'v1')
        spans=ledger(question,aspects)
        multi_qa=(2<=len(aspects)<=4 and len(versions)<=1 and not versions-{'v1','v2'}
                  and not re.search('查询|筛选|报告|保存|统计实验|列出|记录号|导出|预测|操作|实验记录|给出代码',q)
                  and not any(x['route']=='unresolved' for x in spans))
        if len(spans)>1 and any(x['route']=='unresolved' for x in spans):
            return clear
        subjects = sum(
            bool(re.search(pattern, q))
            for pattern in (
                r"gpc|多项式混沌",
                r"pinn",
                r"poisson|泊松",
                r"pyamg",
                r"scikit-fem",
                r"py-pde",
            )
        )
        if subjects > 1 and not re.search("分别|各自|两个方面",q):return clear
        if not multi_qa and not (aspects and all(x['route']!='unresolved'for x in spans) and sum(x['route']=='recognized' for x in spans)>=2) and (
            re.search(r"[，,；;?？].*(?:如何|多少|为什么|怎么|是什么)", q)
            and re.search(r"(?:如何|多少|为什么|怎么|是什么).*[，,；;?？]", q)
        ):
            return clear
        if (
            not versions
            and re.search("加速比|硬件", q)
            and re.search("局限|如何|为什么|含义|条件|影响|解释", q)
        ):
            return dict(kind="qa", topic=question, version="v1")
    if len(versions) > 1 or versions - {"v1", "v2"} or len(set(ids)) != len(ids):
        return clear
    if len(re.findall(r"(?<![a-z0-9])[rp]\d", q)) != len(ids):
        return clear
    yes, no = constraints(q)
    # A local "only" imposes an upper bound, not an additional metric.
    if len(ids) == 2:
        for part in re.split(r"[,，。;；]|\bbut\b|但(?:是)?", q):
            if re.search(r"(?:只|仅)(?:看|给出|比较|对比)?\s*(?:耗时|执行时间|运行时间|用时|时间|精度|相对|误差)|\bonly\b",part):
                selected=constraints(part)[0] & {ERROR,TIME}
                if selected and not (yes & {ERROR,TIME}) <= selected:
                    return clear
    if (
        yes & no
        or re.search(
            r"约|左右|大概|大于|小于|至少|至多|[<>≈]|毫秒|分钟|秒钟|\bms\b|百分之|绝对误差|均方误差|mse|或|either|\bor\b",
            q,
        )
        and (ids or "查询" in q)
    ):
        return clear
    if not ids and not BUSINESS.search(q) and not re.search(r'查询|筛选|列出|查找|选出|列举|找出|生成|写出|保存|比较实验|filter|find|query|lookup',q) and plan(question,v or 'v1'):
        return dict(kind="qa", topic=question, version=v or "v1")
    report = "report" in yes
    compare = re.search(ACTION + "|可比|加速比|versus|vs", q)
    search = re.search(
        "查询|筛选|查找|查一下|列出|选出|列举|找出|检索实验|查实验|实验结果|lookup|query|filter|find|实验$|查记录",
        q,
    )
    if not ids and not BUSINESS.search(q) and not (
        search
        or compare
        or report
        or re.search(r"幅度|amplitude|阶数|degree|[cC]\d\d|seed\s*[=0-9]", q)
    ):
        return dict(kind="qa", topic=question, version=v or "v1")
    if not v:
        return clear
    if re.search(
        r"(?:不|不要|禁止|排除|no |not |without )\s*(?:查询|筛选|圆|花|椭|种子|幅度|网格|gpc|pinn|seed|case|[prc][0-9]|v[0-9])",
        q,
    ):
        return clear
    if re.search(r"不查|不要查|不要筛选|exclude\s+[rpc]\d|除了|排除\s*[rpc]\d", q):
        return clear
    spec = dict(records=ids, version=v)
    if (
        search
        or not ids
        or re.search(
            r"幅度|amplitude|阶数|degree|seed|种子|geometry|method|case|圆形|花瓣|椭圆",
            q,
        )
    ):
        f = selectors(q)
        if re.search(
            r"约|不低于|接近|~|到|[0-9]至|以外|除外|之间|非圆|以[上下一]|[0-9]\s*[-–]\s*[0-9]",
            q,
        ):
            return clear
        if re.search(r"(?:方法|method)", q) and "method" not in f:
            return clear
        if re.search(r"(?:几何|geometry)", q) and "geometry" not in f:
            return clear
        if re.search(r"(?:算例|case)", q) and "case" not in f:
            return clear
        if f or not ids:
            if re.search(r'统计|均值|平均值|标准差|收敛阶|statistics|mean|standard deviation|convergence',q):
                return clear
            if compare or report or len(ids) > 1 or no - {"report"} or not f:
                return clear
            if ids:
                f["record"] = ids[0]
            return dict(
                kind="filter",
                filters=f,
                version=v,
                complete=bool(re.search(r"全部|完整|所有|\ball\b", q)),
            )
    if not ids:
        return clear
    poisson = all(i.startswith("P") for i in ids)
    if re.search("收敛阶|convergence", q) or (report and poisson):
        if not poisson or not 2 <= len(ids) <= 4 or TIME in yes or ERROR in no:
            return clear
        return spec | dict(kind="report" if report else "order")
    metrics = [k for k in (ERROR, TIME) if k in yes]
    if not metrics and not no.intersection({TIME, ERROR}):
        metrics = [ERROR]
    if not metrics:
        return clear
    if report:
        if len(ids) != 2 or not all(i.startswith("R") for i in ids):
            return clear
        return spec | dict(kind="comparison_report", metrics=metrics)
    if re.search(r"统计|均值|平均值|标准差|statistics|\bmean\b|standard\s+deviation", q):
        if len(ids) > 4 or len(metrics) != 1:
            return clear
        return spec | dict(kind="statistics", metric=metrics[0])
    if compare:
        if len(ids) != 2:
            return clear
        if len(metrics) > 1:
            return spec | dict(kind="multi", metrics=metrics)
        return spec | dict(kind="compare", metric=metrics[0])
    if len(ids) == 1 and not no.intersection({TIME, ERROR}):
        return spec | dict(kind="lookup")
    return clear


def trusted(q):
    TaskInput(question=q)
    try:
        return adapter.validate_python(intent(q), strict=True).model_dump()
    except ValueError:
        return {"kind": "clarify"}


def scripted(q):
    return trusted(q)


def resolve(q, candidate):
    # 候选来自模型或脚本，安全分支允许主动澄清。其余字段以独立读取的用户约束为准。
    TaskInput(question=q)
    t = adapter.validate_python(candidate, strict=True).model_dump()
    if t["kind"] != "clarify":
        if "metrics" in t:
            t["metrics"] = sorted(t["metrics"])
        constraint = trusted(q)
        require(t["kind"] == constraint["kind"], "TASK_MISMATCH")
        for name in (
            "records",
            "version",
            "metric",
            "metrics",
            "filters",
            "complete",
            "topic",
        ):
            require(t.get(name) == constraint.get(name), "TASK_MISMATCH")
    return t


def accepts(q, purpose):
    kind = trusted(q)["kind"]
    if purpose == "read":
        return kind not in ("report", "comparison_report")
    return purpose == "report" and kind in ("report", "comparison_report")


def bind(q, t, owner, run, snapshot):
    return dict(
        owner=owner,
        run=run,
        thread=run,
        task=digest([q, t, snapshot, "policy/4"]),
        snapshot=snapshot,
        policy="policy/4",
    )
