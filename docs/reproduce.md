See the [preview guide](portfolio/guide.md). Use the new wheel, keep credentials unset and use only plan for Q2.

# 1.0.0-rc.5 · Reproduce

Run tools/fq_summary.py to recompute the U comparison. Older scripts and figures refer to the labeled earlier cohorts.

---

# Reproduction from a fresh checkout
Use Windows x64 with Python 3.13.7 or Ubuntu 24.04.5 on WSL 2 with Python 3.12.3 and UTF-8 mode. Install inside a fresh venv. Run all commands from the checkout root. Source data and model files are external to the wheel.

## Q0 · no model downloads
```sh
python -m venv .venv
# Windows PowerShell
.venv/Scripts/Activate.ps1
python -m pip install . pytest==9.2.0
python -m pytest -q tests integration/test_http.py integration/test_boundaries.py
python -m integration.demo
python tools/reproduce_examples.py
python tools/verify_summary.py
python tools/audit_results.py
```
For manual interaction, issue one disposable local token with `python -m research_agent.service issue --user A`. Keep it in the terminal and paste it into the local UI only. Then run `python -m research_agent.service serve`, open http://127.0.0.1:8731 and authenticate. Try a read, a denied change, and a draft. Revoke the credential with `python -m research_agent.service revoke --user A` when done. A second principal B has an independent object scope. Use an isolated database root for demonstrations. Do not expose the service on the network.

## Q1 · local embedding
The full Windows measurement lock uses a CPU-only torch wheel from the official PyTorch CPU index. Obtain that wheel for the locked Python ABI from the official source before installing requirements.lock. The same pinned versions resolved on x86-64 Ubuntu using CPython 3.12 Linux wheels. Use a new Linux environment, activate it with . .venv/bin/activate and source the CPU wheel for its ABI separately. For integration.browser install Playwright 1.66.0, Google Chrome stable, libatomic1 and Chinese fonts. Use a non-root account. Remote CI has not run. Use an isolated, trusted model environment only after considering [security](security.md). Select only the ten files specified in configs/bge.lock.json at the pinned revision, preserving subdirectories. Set SRA_BGE to that directory, HF_HUB_OFFLINE to 1 and disable telemetry. The indexer checks the exact allowlist and hashes.
```sh
python -m pip install torch==2.15.0+cpu --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements.lock
python -m pip install --no-build-isolation .
python -m research_agent build-index
python -m integration.demo --vectors
python -m pytest -q tests integration
python -m experiments.poisson.solve new_poisson
```
Use a new output directory each time. Check matrix sizes, local orders and independent residual. A local hash failure is a reason to stop. No fallback to random vectors.

## Q2 · separate local credential and budget

Read the [one-question guide](q2.md). The normal demo, tests and web UI never authorize a paid job. Review the task's search receipts to see the method actually used. A job may complete without a literature search. The state of execution and scientific evidence are separate.


## Compatibility and current measurements
The metadata floor is 3.11. Testing covered CPython 3.13 on Windows and 3.12 in Ubuntu under WSL 2. No 3.11 support claim is made for the complete lock. Keep model weights outside the project. For installed-package tests use `python -m pytest -q -o pythonpath= tests integration/test_http.py integration/test_boundaries.py`. RC4 local results and the inherited CI boundary are in [qualification](qualification.md).


Run python tools/rc4_summary.py after extraction. It reads aggregate counts without credentials. Raw assessment records are private. Q0 is offline after installation. Q1 adds a local model. Both paths send zero provider requests.
