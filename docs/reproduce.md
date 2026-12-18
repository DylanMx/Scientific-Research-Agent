# Reproduction guide

## Q0 · scripted model, real tools

Use the [PowerShell or Bash quick start](../README.md) in a fresh writable checkout. The original local runs used Windows x64 CPython 3.13.7 and Ubuntu 24.04.5 under WSL 2 with CPython 3.12.3. The packaging floor of 3.11 does not certify the full measurement lock. Keep the checkout for data and integration scripts. Installation can download packages. Q0 runs offline afterward.

For the remaining commands activate the environment with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in Bash. If activation is disabled, substitute the full interpreter path from the quick start. Check `python -m pip check` and run `python -m integration.demo`. The demo uses temporary accounts, a real local HTTP service and a test approval.

For interactive use, issue a disposable token with `python -m research_agent.service issue --user A`, then run `python -m research_agent.service serve`. Open http://127.0.0.1:8731 and enter the token only in that local page. Check `/health/ready`. If the port is busy, check the existing terminal or use `serve --port 8732` and open the matching address. Stop with Ctrl+C and run `python -m research_agent.service revoke --user A`. Keep the same private `var/local` directory throughout, or give all three commands the same fresh `--root`. Never reuse paid or historical state.

The [Windows and Ubuntu workflow](../.github/workflows/ci.yml) uses Python 3.13 for Q0. See the [preview.1 main run](https://github.com/DylanMx/Scientific-Research-Agent/actions/runs/50260063624). The two platforms exercise overlapping checks. Q1 results come from local machines.

## Q1 · optional CPU search

Use a separate fresh environment for your ABI. Review [security](security.md) first. Obtain only the ten files and revision listed in the [model lock](../configs/bge.lock.json), preserving subdirectories outside the checkout. No weights ship here. Install the official CPU wheel before the [full lock](../requirements.lock).

```sh
python -m pip install torch==2.15.0+cpu --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements.lock
python -m pip install --no-build-isolation .
```

Set `SRA_BGE` to the absolute directory and `HF_HUB_OFFLINE` and `HF_HUB_DISABLE_TELEMETRY` to `1` using `$env:NAME='value'` in PowerShell or `export NAME='value'` in Bash. The indexer verifies the allowlist and hashes.

```sh
python -m research_agent build-index
python -m integration.demo --vectors
```

For interactive vector search use the same token steps with `serve --vectors`. If weights are unavailable, use Q0. The optional browser harness requires Playwright 1.66.0 and stable Chrome, plus libatomic1 and Chinese fonts on Ubuntu. Use a non-root account.

## Historical reproduction

With Q0, run `python tools/reproduce_examples.py`, `python tools/verify_summary.py` or `python tools/audit_results.py` from the checkout. `python tools/fq_summary.py` and `python tools/rc4_summary.py` check separate earlier aggregates. With the scientific dependencies installed, `python -m experiments.poisson.solve new_poisson` creates new measurements in a fresh directory. Timing varies. See [evaluation](portfolio/evaluation.md) for the order formula. No step here needs [Q2](q2.md).
