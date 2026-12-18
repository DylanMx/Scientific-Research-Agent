# Dependency & Supply Chain Notes

## Historical RC5 screen

2026-12-17 · OSV and PyPI package-version lookups returned no published matches across 94 pins. This is a dated dependency screen. Recheck before deployment. See [security](security.md).

---

## 模型栈逐项复核

执行日按 OSV 的 PyPI 范围比较。CPU 构建按上游基础版本保守匹配。公告行可能互为别名。last_affected 只给出受影响末版。

|组件|公告|上一环境|本次|区间末事件|判断|
|---|---|---|---|---|---|
|sentence-transformers|[GHSA-jhr6-gm9c-rqjv](https://api.osv.dev/v1/vulns/GHSA-jhr6-gm9c-rqjv)|5.1.2|5.6.0|{'fixed': '5.6.0'}|超出已报区间|
|sentence-transformers|[PYSEC-2026-4164](https://api.osv.dev/v1/vulns/PYSEC-2026-4164)|5.1.2|5.6.0|{'fixed': '5.6.0'}|超出已报区间|
|torch|[PYSEC-2026-139](https://api.osv.dev/v1/vulns/PYSEC-2026-139)|2.9.0+cpu|2.15.0+cpu|{'last_affected': '2.10.0'}|超出已报区间|
|torch|[GHSA-vgrw-7cvw-pwgx](https://api.osv.dev/v1/vulns/GHSA-vgrw-7cvw-pwgx)|2.9.0+cpu|2.15.0+cpu|{'fixed': '2.9.1'}|超出已报区间|
|torch|[GHSA-rrmf-rvhw-rf47](https://api.osv.dev/v1/vulns/GHSA-rrmf-rvhw-rf47)|2.9.0+cpu|2.15.0+cpu|{'fixed': '2.13.0'}|超出已报区间|
|torch|[GHSA-qfhq-4f3w-5fph](https://api.osv.dev/v1/vulns/GHSA-qfhq-4f3w-5fph)|2.9.0+cpu|2.15.0+cpu|{'fixed': '2.10.0'}|超出已报区间|
|torch|[PYSEC-2026-2286](https://api.osv.dev/v1/vulns/PYSEC-2026-2286)|2.9.0+cpu|2.15.0+cpu|{'fixed': '2.10.0'}|超出已报区间|
|torch|[GHSA-63cw-57p8-fm3p](https://api.osv.dev/v1/vulns/GHSA-63cw-57p8-fm3p)|2.9.0+cpu|2.15.0+cpu|{'fixed': '2.10.0'}|超出已报区间|
|transformers|[PYSEC-2025-217](https://api.osv.dev/v1/vulns/PYSEC-2025-217)|4.57.1|5.15.0|{'last_affected': '5.0.0-rc0'}|超出已报区间|
|transformers|[GHSA-69w3-r845-3855](https://api.osv.dev/v1/vulns/GHSA-69w3-r845-3855)|4.57.1|5.15.0|{'fixed': '5.0.0rc3'}|超出已报区间|
|transformers|[PYSEC-2025-218](https://api.osv.dev/v1/vulns/PYSEC-2025-218)|4.57.1|5.15.0|{'last_affected': '4.57.1'}|超出已报区间|
|transformers|[GHSA-29pf-2h5f-8g72](https://api.osv.dev/v1/vulns/GHSA-29pf-2h5f-8g72)|4.57.1|5.15.0|{'fixed': '5.3.0'}|超出已报区间|
|transformers|[PYSEC-2026-2290](https://api.osv.dev/v1/vulns/PYSEC-2026-2290)|4.57.1|5.15.0|{'last_affected': '5.2.0'}|超出已报区间|
|transformers|[PYSEC-2026-2288](https://api.osv.dev/v1/vulns/PYSEC-2026-2288)|4.57.1|5.15.0|{'fixed': '5.0.0'}|超出已报区间|
|transformers|[PYSEC-2026-2289](https://api.osv.dev/v1/vulns/PYSEC-2026-2289)|4.57.1|5.15.0|{'fixed': '5.3.0'}|超出已报区间|
|transformers|[GHSA-fgcw-684q-jj6r](https://api.osv.dev/v1/vulns/GHSA-fgcw-684q-jj6r)|4.57.1|5.15.0|{'fixed': '5.5.0'}|超出已报区间|
|transformers|[GHSA-x9r9-c232-4q39](https://api.osv.dev/v1/vulns/GHSA-x9r9-c232-4q39)|4.57.1|5.15.0|{'last_affected': '5.8.1'}|超出已报区间|
|transformers|[GHSA-xrqw-3rrv-vx5w](https://api.osv.dev/v1/vulns/GHSA-xrqw-3rrv-vx5w)|4.57.1|5.15.0|{'fixed': '5.10.0'}|超出已报区间|
|transformers|[PYSEC-2026-3929](https://api.osv.dev/v1/vulns/PYSEC-2026-3929)|4.57.1|5.15.0|{'fixed': '5.10.0'}|超出已报区间|
|transformers|[PYSEC-2026-4174](https://api.osv.dev/v1/vulns/PYSEC-2026-4174)|4.57.1|5.15.0|{'last_affected': '5.8.1'}|超出已报区间|

rag.encoder opens a fixed local BGE directory. Module loading is reachable. Pin modules.json and all ten file digests. No custom code.

CPU BERT inference through safetensors. No model upload, native checkpoint, training, JIT compilation, recurrent or packed sequence API exposed by this application.

SentenceTransformer loads the local encoder/tokenizer. No generation, Trainer, custom generation download, auto remote code or save_pretrained entry point.
