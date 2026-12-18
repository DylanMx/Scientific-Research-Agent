# 演示路线与离线运行

截图和视频均采自 preview.1 安装版。本次修订沿用相同运行时。[分平台启动与撤销令牌](../../README.zh-CN.md) · [版本说明](../release_notes.md)。

**招聘方 3 分钟**。前 45 秒看非等倍率网格图和两个局部阶。随后 90 秒播放 [MP4](walkthrough.mp4)。最后 45 秒看 [评价](evaluation.md) 里的失败与分母。网页不支持内嵌视频时下载播放或使用以下截图。

|起点|本机 Chrome 操作|
|---|---|
|00:00|[文献问答与原文](sources.png) |
|00:13|[表单、网格与 SSE 暂停续传](workbench.png) |
|00:36|[有方向的双指标比较](comparison.png) |
|00:50|[仅相对误差的待审批草案](draft.png) |
|01:02|[测试身份批准、回执和下载](receipt.png) |
|01:16|[禁止修改的澄清](limits.png) |

Q0 · SCRIPTED_LOCAL，隔离账号 A。安装版实录，4 帧/秒，无旁白。为阅读停留，省略点击之间的等待开销。视频中的测试决定与本人单独审批分开。可编辑脚本 [tour.py](../../integration/tour.py) 需要额外的 Playwright、Chrome 与 FFmpeg。运行 `python -m integration.tour captures` 核对静帧，录制时在目录参数之后依次给出 Playwright 的 site-packages 和 FFmpeg 可执行文件。输出到新目录。另见[窄屏错误提示](mobile.png)。

**本人 10 分钟**。第 0–2 分钟启动，核对本地模式和身份。第 2–4 分钟定位 gPC 引文，对比检索文档和原段支持。第 4–6 分钟使用 P015、P063、P127 解释 4 倍、2 倍步长比。第 6–8 分钟比较 R001 和 R002，解释误差下降 25% 与耗时比约 0.799 的不同方向。第 8–9 分钟生成单指标草案，暂停订阅或重启同根服务，在有效期内确认同一摘要。最后一分钟演示旧请求禁止修改、V 失败和重复提交。

**安装与排错**。运行 `python -I tools/wheel_check.py` 检查实际导入，`python -m pip check` 检查依赖。Windows 深路径安装失败时解压到短目录，设置短且可写的 TEMP 和 TMP。离线演示用预装环境和 Q0。连接被拒绝时确认服务仍在运行和端口正确。401 时重新签发本地令牌。409 时先查原任务，不要更换 key 盲目重发。422 时检查字段、版本与意图。审批过期后旧决定无效。

**Q1**。按 [复现文档](../reproduce.md) 准备锁定依赖、离线模型和索引，再用 `python -m research_agent.service serve --vectors`。用 `python -m integration.showcase --vectors` 验证 13 个非本人场景。无模型时省略 --vectors，会排除场景 02。另用 `python -m integration.showcase --owner` 启动独立桌面审批，需 Tk。费用故障用隔离模拟传输。Q2 仅运行 `python -m research_agent.q2 plan`，不需要密钥，不授权付费。
