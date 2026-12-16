# Scientific Research Agent

[Windows and Linux qualification](docs/qualification.md) · **Local Q0 / Q1**. [Q2](docs/q2.md) is an opt-in, single-question client. It is disabled by default. Screenshots use the scripted model. The live report belongs to an earlier build.

**Evidence-grounded Research & Experiment Workflow System** · 1.0.0-rc.3 · local evaluation candidate

[中文](README.zh-CN.md) · [Runbook](docs/reproduce.md) · [Measurements](docs/results.md) · [HTTP](docs/api.md) · [Data](docs/data_dictionary.md) · [Safety limits](docs/security.md)

Ask which assumptions support an experiment, compare versioned runs, estimate convergence and inspect evidence before saving a report. A single-host FastAPI application exposes a persistent LangGraph workflow, an independent manual runtime for comparison, SQLite receipts, a resumable event feed and an approval screen. The planner is constrained. A native call identifier never grants a capability.

![Local workbench after human-interface testing with test credentials removed](docs/figures/workspace.png)

## Run without a key or weights

Use an isolated Python 3.13 environment in the project root. The quick start creates local files and speaks only to loopback. Use the root as the working directory for bundled data.

```sh
python -m pip install . pytest
python -m research_agent ask --offline --runtime graph --question "查询 R017 v1"
python -m integration.demo
python tools/reproduce_examples.py
python tools/verify_summary.py
python tools/audit_results.py
```

The 16 examples include negative controls. The two audit scripts recompute aggregate observations and check saved arrays. They do not train models or evaluate new prompts. The first demo uses a scripted model and a test approval, with real HTTP, SQLite, tool execution and LangGraph. [Run a separate interactive server](docs/reproduce.md) to inspect the draft.

![Reviewing a local report draft](docs/figures/draft.png)

## What was measured

In a small author-constructed internal holdout, document Recall@5 was 18/20 for structured RRF and 20/20 for dense retrieval. The text-position proxy reached 28/28 required locations. The same final rules found only 12/25 on an earlier diagnostic set. These results do not measure human semantic support. One [real report](docs/live_validation.md) crossed two server restarts, a human decision and a unique SQL write. The first two report attempts failed. Human semantic review and release approval remain open. This snapshot excludes the private paired evaluation.

[Architecture](docs/architecture.md) · [Recovery](docs/reliability.md) · [Release draft](docs/release_notes.md) · [Attribution](NOTICE.md). Original code and documentation © 2026 DylanMx under the [MIT license](LICENSE). Third-party terms apply separately.
