import asyncio
import pytest
from research_agent.tasks import trusted
from research_agent.runtime import Engine, ManualRuntime, model_request, instruction
from research_agent.graph import GraphRuntime
from research_agent.registry import steps
from research_agent.contracts import dump
@pytest.mark.parametrize("cls",[ManualRuntime,GraphRuntime])
@pytest.mark.parametrize("q,n",[
 ("复现规范 v2 记录硬件与磁盘读取边界吗",2),
 ("计时协议 v1 的硬件要求和缺失分位数",2),
 ("样本标准差与总体方差的分母有什么区别",2),
 ("训练种子样本标准差以及随机参数波动",2),
 ("估阶遇到零误差怎么办",1),
 ("如何解释线性残差的分母，为什么还要验证错误模板",2),
 ("对数估阶与稀疏直接求解的耗时平台限制",2),
 ("不讨论方差，gPC 输入分布与内积",1)])
def test_scopes(tmp_path,cls,q,n):
 e=Engine(tmp_path)
 s=asyncio.run(cls(e).run(q))
 a=s['result']['facts']
 assert len(a['claims'])==n and a['coverage']['status']=='COMPLETE'
 assert len(s['result']['refs'])==1
 assert all(q[i['start']:i['end']]==i['span'] for i in a['coverage']['requests'])
 if q.startswith('不讨论'):assert a['coverage']['requests'][0]['route']=='excluded'
@pytest.mark.parametrize('q',["为 R033 R034 v1 生成误差比较报告","比较 P015 R039 v1 用时"])
def test_opaque_batch(q,tmp_path):
 e=Engine(tmp_path);t=trusted(q);history=[dict(role='system',content=instruction(t)),dict(role='user',content=q)]
 reads,ops=steps(t)[:2]
 first=model_request(e.reg,t,history,[],reads)
 assert len(first['tools'])==1 and all(i in dump(first['tools'])for i in t['records'])
 spec=model_request(e.reg,t,history,[],ops)
 assert {x['function']['name']for x in spec['tools']}=={'compare_metrics','check_comparability'}
 calls=[dict(name=k,args=v)for k,v in ops]
 e.reg.prepare(calls[::-1],ops)
 with pytest.raises(ValueError):e.reg.prepare(calls[:1],ops)
 bad=calls[1]|dict(args=calls[1]['args']|dict(version='v2'))
 with pytest.raises(ValueError):e.reg.prepare([calls[0],bad],ops)
@pytest.mark.parametrize('q',["说明 gPC 正交分布，如何取得私人论文","权重如何影响 PINN，明天谁获奖","查询 R035 v1 并改为 3"])
def test_no_silent_completion(q):
 assert trusted(q)['kind']=='clarify'
