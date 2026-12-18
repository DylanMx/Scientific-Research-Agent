from research_agent.tasks import trusted,slots
from research_agent.requests_policy import review
from research_agent.facets import ledger,plan
cases={
'filter':['在 v2 中筛选出算例 C04 的方形实验，种子为 63','查找 v1 中 case=C22 且 seed=81 的圆形记录','列出 v2 的花瓣形实验，按种子 39 筛选','请从 v1 中检索实验，取 case C42，方法为 PINN-sim'],
'compare':['请在 v2 下对 R110 与 R111 进行运行时间对比','比较 v2 中 R099 和 R098 的相对 L2 误差','对 R045、R050 v1 做误差比较'],
'multi':['请比较 R004 和 R012 在 v2 上的误差和执行时间','对比 R090 R091 v1 的相对误差与耗时两项指标'],
'statistics':['统计 R070、R079 在 v2 的用时均值与样本标准差','求 v1 下 R090、R086 的运行耗时平均值'],
'order':['根据 P015 与 P031 的 v1 数值数据，估计收敛阶','用 v1 中 P063、P127 的实验结果求观测收敛阶'],
'comparison_report':['生成一份关于 R011 和 R024 v1 的误差比较报告','为 R072 与 R073 的 v2 运行耗时写一份对照报告草案'],
'qa':['复现规范 v2 里，如何记录无效测量，能否混合计时协议？','相对 L2 采用什么分母，非均匀网格怎么办？','请问五点差分怎样处理相邻点，为什么系统矩阵可逆？','对残差而言，如何定义代数误差，能说明离散精度吗？','种子重复，统计上怎么处理？','规范 v2 中，能否合并两个协议，为什么？'],
'clarify':['比较 R004 与 R002 v2 的耗时，给出加权平均','为 R086 R087 v1 写一份报告并上传','按价格筛选 R008 v2','比较 R055 R057 v1 并估计可信区间','求 R001 v2 误差的倒数','统计 R013 R012 v2 的总体标准差','解释残差，明天哪个城市下雨？','五点模板怎样处理，何时发表论文？','对比 R001 和 R003 在 v1 的运行时间与绝对误差','为 R020 和 R030 写一份 v2 报告并且发送给同学']}

def test_lexical_scopes():
    for kind,queries in cases.items():
        for q in queries:
            assert trusted(q)['kind']==kind,q
