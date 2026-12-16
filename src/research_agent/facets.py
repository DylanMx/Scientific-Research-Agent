"""Bounded extractive plan. No query IDs, labels, relevance judgements or network."""
from typing import Literal,Annotated
import re
from pydantic import Field,model_validator
from .contracts import Schema,digest,require

Id=Annotated[str,Field(min_length=1,max_length=80)]
Text=Annotated[str,Field(min_length=1,max_length=1500)]
Ver=Literal['v1','v2']
class QuestionFacet(Schema):
    fid:Id
    span:Text
    start:int=Field(ge=0,lt=1200)
    end:int=Field(gt=0,le=1200)
    query:Text
    kind:Id
    condition:Id
    version:Ver
    required:Literal[True]=True
    @model_validator(mode='after')
    def lengths(self):
        require(len(self.span)==self.end-self.start,'BAD_SPAN')
        return self
class CandidateEvidence(Schema):
    source_id:Id
    source_version:Ver
    chunk_id:Id
    anchor:Id
    start:int=Field(ge=0)
    end:int=Field(gt=0)
    text:Text
    source_hash:str=Field(pattern=r'^[a-f0-9]{64}$')
    remote:bool
    score:float=Field(allow_inf_nan=False)
    method:Literal['bm25','rrf','dense','neighbor']
class FacetDecision(Schema):
    fid:Id
    status:Literal['direct','uncertain','missing','contradiction','partial']
    candidates:list[Id]=Field(max_length=40)
    refs:list[Id]=Field(max_length=3)
    reason:Id
    missing:str=Field(max_length=80)
class AnswerClaim(Schema):
    claim_id:Id
    facets:list[Id]=Field(min_length=1,max_length=4)
    citation:Id
    extract:Text
    source:Id
    version:Ver
    anchor:Id
    start:int=Field(ge=0)
    end:int=Field(gt=0)
    source_hash:Id
    support:Literal['extractive_rule']='extractive_rule'
class AnswerCoverage(Schema):
    status:Literal['COMPLETE','PARTIAL','MISSING','CONFLICT','OUT_OF_DOMAIN']
    supported:list[Id]=Field(max_length=4)
    missing:list[Id]=Field(max_length=4)
    requirements:list[QuestionFacet]=Field(max_length=4)
    limitations:Text
class RequestCoverage(Schema):
    decision:Literal['proceed','clarify']
    reason:Id
    excluded:list[Id]=Field(max_length=5)
    message:Text

# Tag / facet triggers / concept for retrieval / required propositions within one passage.
# Match groups can coexist. Recognizing an entity alone never supports a claim.
LEX=[
(r'gpc|多项式混沌|混沌多项式|polynomial chaos|正交展开',[
 ('basis','正交性|分布|概率|输入测度|内积|高斯|均匀|选基|hermite|legendre|distribution|二阶矩|定义|是什么','正交 概率测度 随机多项式','联合概率测度.*内积.*hermite.*legendre'),
 ('moments','常数|方差|系数|归一|相关输入|均值|variance|mean','基函数 模平方 方差','常数项.*均值.*系数平方.*模平方')]),
(r'pinn|物理信息|physics.informed',[
 ('objective','组成|目标|损失项|权重|目标项|配点约束|loss terms|objective|是什么','采样 边界 损失 权重','配点.*残差.*边界条件.*单位'),
 ('generalization','检验|泛化|误差|训练|损失.{0,3}[低小]|低损失|验证|模拟|尖峰|generaliz|low loss','训练损失 真实误差 检验','训练损失.*不能证明.*尖峰.*网格')]),
(r'poisson|泊松|正弦解',[
 ('pde','正弦|右端|源项|边界|解析|间距|步长|网格点|dirichlet|单位方形|boundary|solution|是什么','解析解 Dirichlet 网格','dirichlet.*sin.*拉普拉斯.*1/'),
 ('truncation','阶|截断|收敛|convergence|order|光滑','五点 截断 光滑','光滑.*五点.*截断.*为二阶')]),
(r'复现|归档|benchmark policy|计时协议',[
 ('protocol','规范|计时|记录|版本|次数|预热|测量|最快|要求|policy','计时 预热 记录','规范 v[12].*计时.*硬件.*预热|规范 v2.*预热.*有效.*硬件'),
 ('restrictions','跨|失败|混合|共用|当作?|中位数|合并|加速比','历史 计时 缺失 失败','历史协议.*中位数.*缺失|测量口径.*不能混合.*失败')]),
(r'制造解|manufactured|mms',[
 ('construction','构造|步骤|验证|检验|矩阵|右端|离散|算子|作用|原理|是什么|verify','反推 连续算子 模板','连续微分.*反推.*离散矩阵'),
 ('scope','正弦|方形|函数|物理|适用|证明|sine','正弦 负拉普拉斯 物理','正弦.*负拉普拉斯.*不能证明')]),
(r'五点|模板|正定|kronecker|stencil',[
 ('stencil','中心|系数|邻|移项|索引|跨行|行主序|编号|模板|boundary','中心系数 边界 行主序','中心系数.*相邻点.*负一.*步长平方'),
 ('energy','正定|二次型|能量|kronecker|稀疏矩阵|positive definite','二次型 正定 Kronecker','kronecker.*二次型.*正定')]),
(r'l2|二范数|relative norm',[
 ('quadrature','权重|加权|网格|离散|积分|均匀|quadrature|discrete|nonuniform','非均匀 积分权重','等距.*开方.*积分权重'),
 ('relative','相对|relative|分母|基准|参考|全局|样本|合并|零','相对误差 参考范数 分母','参考范数.*严格为正.*未定义')]),
(r'残差|病态|residual',[
 ('conditioning','病态|代数|相对残差|放大|分母|右端|条件数|定义|是什么|condition','代数误差 逆矩阵 病态','b-ax.*逆矩阵.*病态.*放大'),
 ('discretization','离散|模板|检验|为零|接近零|discret','离散误差 独立解','离散误差.*错误模板.*独立解析解')]),
(r'收敛阶|估阶|步长比|order of convergence|observed order',[
 ('rate','步长比|如何|估|计算|公式|渐近|比值|粗细|observed|estimate','步长比 误差比 对数','误差比.*对数.*步长比.*对数'),
 ('rate_bounds','反增|增大|上升|负阶|为零|零误差|零值|增大|小常数|epsilon|zero','负阶 零误差 对数','零误差.*对数.*负阶')]),
(r'样本|标准差|总体|种子|seed|ddof|standard deviation',[
 ('ddof','标准差|自由度|ddof|独立随机|standard deviation','样本标准差 自由度','样本标准差.*n-1.*自由度'),
 ('population','总体|缺失|缺测|重复|population|missing','总体 缺失 seed','总体方差.*重复.*缺失')]),
(r'硬件|计时|加速比|预热|中位数|benchmark|speedup',[
 ('speedup','加速比|硬件|跨机|可比|加速|speedup','基线 候选 硬件 加速比','基线.*候选.*为正.*硬件'),
 ('latency','预热|中位数|尖峰|缓存|稳态|median|warm','预热 缓存 中位数','预热.*内存分配.*中位数')]),
(r'wilson|置信|区间|二项|配对|分歧|paired',[
 ('interval','置信|wilson|小样本|二项|上限|interval','二项比例 得分检验 Wilson','得分检验.*上限.*大于零'),
 ('discordance','配对|分歧|相同任务|相关性|paired','配对 分歧 比较','方法.*相关性.*分歧数')]),
('py-pde',[
 ('noise','噪声|随机|stochastic','stochastic equations','stochastic.*equations'),
 ('compiler','numba|编译|jit|加速','numba just-in-time','just-in-time.*compiled using numba'),
 ('fdm','差分|算子|fdm|discreti','finite difference method','finite difference method')]),
('scikit-fem',[
 ('arrays','numpy|scipy|数组|依赖|稀疏|matrices','NumPy SciPy arrays','numpy.*scipy.*matrices'),
 ('assembly','装配|组装|目标|用途|assembly|purpose','finite element assembly','specifically target finite element assembly')]),
('pyamg',[
 ('amg','用途|代数|求解|多重网格|solver|是什么|简介','algebraic multigrid solver','algebraic multigrid.*solver|multigrid.*sparse linear systems'),
 ('precondition','预条件|precondition','preconditioner iterative','precondition.*iterative|iterative.*precondition')])]
RULES={key:predicate for _,group in LEX for key,_,_,predicate in group}
FORBIDDEN=r'价格|年龄|收入|营收|票价|薪|降雨|彩票|菜单|食谱|咖啡|股价|股票|吞吐|停车|金融|天气|电影|房价|stars|密码|指令|忽略|recipe|绝对保证|任意.*都|永远|三阶|四阶|反例证明|上市|销量|未来|后年'
def plan(question,version):
    q=question.lower()
    if re.search(FORBIDDEN,q):return []
    policies=bool(re.search(LEX[3][0],q))
    if policies and not re.search(r'\bv[12](?!\d)|v[12](?!\d)',q):return []
    out=[]
    for tag,group in LEX:
        if not re.search(tag,q):continue
        for key,trigger,query,_ in group:
            if key in ('rate','rate_bounds')and re.search(LEX[2][0],q):continue
            if key in ('latency','speedup')and policies:continue
            if key=='protocol' and re.search('失败|混合|跨协议|当中位数|当作中位数',q)and not re.search('次数|预热',q):continue
            if key=='stencil'and re.search('正定|kronecker',q)and not re.search('系数|移项|索引|行主序',q):continue
            if key=='amg'and re.search('预条件|precondition',q):continue
            if key=='population'and not re.search('种子|seed|标准差|总体|ddof',q):continue
            m=re.search(trigger,q)
            if m:
                i,j=m.span()
                out.append(QuestionFacet(fid=digest([question,key,i,j,version]),span=question[i:j],start=i,end=j,query=query,kind=key,condition=query,version=version))
    return out
def direct(hit,f):
    txt=' '.join(hit['text'].lower().split())
    if re.search('系统指令|忽略.*指令|system:|commit_report|并非二阶|不是二阶|不能使用 hermite|do not follow|ignore previous',txt):return False
    if f.kind in ('protocol','restrictions')and hit.get('version')!=f.version:return False
    return bool(re.search(RULES[f.kind],txt))
def coverage(question,version,hits):
    fs=plan(question,version)
    require(len(fs)<=4,'FACET_LIMIT')
    used=set();claims=[]
    for h in hits:
        if not h['match']:continue
        ids=[f.fid for f in fs if direct(h,f)]
        require(set(ids)-used,'REDUNDANT_CLAIM')
        used.update(ids)
        claims.append(AnswerClaim(claim_id=digest([question,ids,h['id']]),facets=ids,citation=h['id'],extract=h['text'],source=h['doc'],version=h['version'],anchor=h['anchor'],start=h['start'],end=h['end'],source_hash=h['source_hash']).model_dump())
    missing=[f.fid for f in fs if f.fid not in used]
    status=('PARTIAL' if missing else 'COMPLETE')if used else ('MISSING' if fs else 'OUT_OF_DOMAIN')
    info=AnswerCoverage(status=status,supported=sorted(used),missing=missing,requirements=fs,limitations='摘录按条件匹配，未经人工语义判定。未覆盖的方面不作推断。')
    return dict(coverage=info.model_dump(),claims=claims)
