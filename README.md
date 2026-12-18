# Scientific Research Agent — Portfolio Edition

**Evidence-grounded Research & Experiment Workflow System** · [简体中文](README.zh-CN.md)

**v1.0.0-preview.1 · Research Preview** · Local first · Strict scientific qualification **not passed**.

How do you check a reported convergence rate, see exactly which meshes were used and recover a review after a restart? This single-machine research workbench ties a versioned task to tool receipts, source excerpts and a human decision. The interactive demo uses a scripted model and real local computation. The latest historical model study was incomplete.

![Installed workbench calculating local orders on three real grids](docs/portfolio/workbench.png)

## Run it offline after installation

Use a short, writable checkout with CPython 3.13 on Windows or 3.12 on Linux. Keep the checkout as the working directory. Q0 needs no weights or provider key. Use the activation line for your shell.

```sh
python -m venv .venv
# Windows PowerShell
.venv/Scripts/Activate.ps1
# Linux Bash instead
# source .venv/bin/activate
python -m pip install . pytest==9.2.0
python -m integration.demo
python -m research_agent.service issue --user A
python -m research_agent.service serve
```

Open http://127.0.0.1:8731 locally. Paste only the disposable **local token** printed by `issue`. Keep it out of recordings and chat. Choose **结构化任务 → 网格收敛阶**, enter `P015 P063 P127`, select v1, then submit. The two orders should be 2.001304 and 2.000130. Stop the server with Ctrl+C. [Installation, vector search and troubleshooting](docs/portfolio/guide.md).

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
