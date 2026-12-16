# 记录与来源

records.jsonl 的逻辑键 (record_id,dataset_version)，R001–R150 各有 v1/v2 两版。C00–C24 每组两方法、三个 seed，方法只是模拟标签。amplitude 为扰动幅度，degree 为阶，n 为样本量或每轴内部点数。R146 为零，R147 缺失误差，R148 失败，R149 耗时离群，不能当作零或任意剔除。实验组用同一 case、方法、参数和协议跨 seed 统计，绝不合并两个版本。relative_l2 单位 ratio，runtime_seconds 单位秒。data_origin 和 record_digest 限定来源与规范 JSON 身份。
P015/P031/P063/P127 仅有 v1。npz 存内部坐标、u、exact、rhs，见 poisson_runs.csv 的 source digest 对应 file_digest。计时只含预热后一次 spsolve 调用，5 次样本，CPU、单线程、float64，无随机训练。解向量为 C 序。归一化误差不是残差。
PDF 的 page 为物理页，偏移在 pypdf 页文本内，排除末页。Markdown para 自标题之后从一开始，段内 Python Unicode 索引左闭右开。版本仅 policy1 与 policy2 属同一指南的历史和当前版，其余资料各有独立 v1。
