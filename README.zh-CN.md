# Scientific Research Agent — Portfolio Edition

**科研智能体工作流系统** · [English](README.md)

**Research Preview · 研究预览**。严格科学发行未通过。默认本地受控模型，科学计算、数据库与工作流实际运行。

同一份实验报告，网格次序颠倒、种子重复、硬件不同，结论都可能改变。工作台把问题、输入顺序、工具回执和审批决定串起来。读者可以核对计算，查看引文原段，或在重启后重新打开草案。

Python、FastAPI 与 SQLite 接纳任务，手写循环和 LangGraph 共用工具校验。BM25 可直接运行，BGE、FAISS 与 RRF 需要本机模型。14/14 是固定功能演示。

![真实安装版的非等倍率网格分析](docs/portfolio/workbench.png)

## 启动工作台

在可写短路径克隆，或解压后直接进入含 pyproject.toml 的根目录。首次安装可能需要联网。选择一个平台，安装后 Q0 无需权重或模型密钥。

```sh
git clone https://github.com/DylanMx/Scientific-Research-Agent.git sra
cd sra
```

**Windows · PowerShell**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install . pytest==9.2.0
.\.venv\Scripts\python.exe -m integration.demo
.\.venv\Scripts\python.exe -m research_agent.service issue --user A
.\.venv\Scripts\python.exe -m research_agent.service serve
```

**Linux · Bash**

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install . pytest==9.2.0
.venv/bin/python -m integration.demo
.venv/bin/python -m research_agent.service issue --user A
.venv/bin/python -m research_agent.service serve
```

访问本机 http://127.0.0.1:8731 ，仅输入 issue 命令生成的本地令牌。选择「结构化任务 → 网格收敛阶」，按粗到细输入 P015 P063 P127，版本 v1。两段局部阶应为 2.001304 和 2.000130。按 Ctrl+C 停止后，用同一解释器执行 `-m research_agent.service revoke --user A` 撤销令牌。不要把凭据放进截图、问题或聊天。

[90 秒真实演示](docs/portfolio/walkthrough.mp4) · [演示路线、截图与故障排查](docs/portfolio/guide.md) · [接口与可运行示例](docs/portfolio/api.md)

## 能力边界

自由提问适合文献问答，遇到多目标或否定条件时可能澄清。表单要求明确版本、指标和输入顺序，支持查询、合取筛选、比较、统计、估阶和两种报告。草案只有在授权用户核对后才能成为报告。合成对照只演示计算逻辑。

![系统架构](docs/portfolio/system.svg)
![接纳与审批时序](docs/portfolio/sequence.svg)

运行 `python -m integration.methods` 比较同题四条本机路径。B0 无工具，B1 给定检索上下文，两者使用协议模拟。B2 手写循环和 B3 状态图都执行真实工具、校验引用。配对失败差异不足以推断图框架提高了模型智能。

![四条路径](docs/portfolio/methods.svg)

## 结果及限制

四个实算网格的末段局部阶约为 2.000130。历史 RC4 B 的 Graph 为 13/16（81.25%），E2 工程贯通 14/16（87.5%）。最终 V 共 48 项，仅 19 项完整观测，Graph 和手写的自动通过分别为 3/16 和 4/16。人评样本不足。历史结果不代表此预览版的准确率。

[科学对照与原失败](docs/portfolio/evaluation.md) · [安全](docs/security.md) · [数据归属](NOTICE.md) · [MIT 原创部分](LICENSE)。代码和文档有 AI 协助，未证明个人闭卷能力。


[复现与运行环境](docs/reproduce.md) · [版本说明](docs/release_notes.md) · [历史发行与演示来源](https://github.com/DylanMx/Scientific-Research-Agent/releases/tag/v1.0.0-preview.1) · preview.1
