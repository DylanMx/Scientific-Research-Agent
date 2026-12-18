# Scientific Research Agent — Portfolio Edition

**Evidence-grounded Research & Experiment Workflow System** · [简体中文](README.zh-CN.md)

**Research Preview** · Local first · Strict scientific qualification **not passed**.

How do you check a reported convergence rate, see exactly which meshes were used and recover a review after a restart? This single-machine research workbench ties a versioned task to tool receipts, source excerpts and a human decision. The interactive demo uses a scripted model and real local computation. The latest historical model study was incomplete.

FastAPI accepts jobs into SQLite. A Python loop and LangGraph share tool checks. Start with BM25 or add local BGE, FAISS and RRF. The 14/14 demonstration result covers fixed workflows.

![Installed workbench calculating local orders on three real grids](docs/portfolio/workbench.png)

## Run it offline after installation

Clone into a short writable path, or open the extracted folder containing pyproject.toml. Installation may require network access. Pick one platform. Once installed, Q0 needs no weights or provider key.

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

Open http://127.0.0.1:8731 locally. Paste only the disposable **local token** printed by `issue`. Keep it out of recordings and chat. Choose **结构化任务 → 网格收敛阶**, enter `P015 P063 P127`, select v1, then submit. The two orders should be 2.001304 and 2.000130. Stop the server with Ctrl+C. Revoke with the same interpreter and `-m research_agent.service revoke --user A`. [Installation, vector search and troubleshooting](docs/portfolio/guide.md).

[Watch the 90-second Chrome tour (MP4)](docs/portfolio/walkthrough.mp4) · [Chapters, fallback images and live demo](docs/portfolio/guide.md) · [API](docs/portfolio/api.md)

## What can I ask?

Ask in Chinese for a paper excerpt, use an explicit form for a filtered record set, compare two experiments in the order you specify, summarize seeds, or prepare a report. The form shows the exact fields before submission. A report requires a separate, authenticated decision. Unrecognized goals can result in a clarification. Synthetic simulations do not establish a scientific advantage.

![Service and storage](docs/portfolio/system.svg)
![Request sequence and commit boundary](docs/portfolio/sequence.svg)

## Four ways to answer

Run `python -m integration.methods` for the same question across two protocol fixtures and two working local runtimes. No live model is contacted. Manual and Graph share task resolution and tool verification. Graph adds explicit routing and durable review in the service.

![Control flow and privileges](docs/portfolio/methods.svg)

## Evidence and limits

| Scope | Observation | Interpretation |
|---|---|---|
| Poisson | Local order approaches 2 | Four measured grids for one manufactured solution |
| RC4 B | Graph 13/16 (81.25%) | Historical owner-reviewed point estimate |
| E2 | 14/16 (87.5%) | Engineering paths, two order failures |
| V | Graph 3/16 and Manual 4/16 automatic | 19/48 complete observations across all methods. Insufficient human sample |

[Evaluation, failure attribution and reproducible counts](docs/portfolio/evaluation.md) · [Runtime design](docs/architecture.md) · [Data rights](NOTICE.md) · [Security](docs/security.md) · [License](LICENSE)

The thresholds remain 85% document recall, 90% direct support, 85% necessary facet coverage and 80% Graph success. No claim of production autonomy, human-level judgment or new model accuracy. AI-assisted reference implementation. MIT applies to original code and original documentation only.


[Reproduction](docs/reproduce.md) · [Release notes](docs/release_notes.md) · [Original release and demo source](https://github.com/DylanMx/Scientific-Research-Agent/releases/tag/v1.0.0-preview.1) · preview.1
