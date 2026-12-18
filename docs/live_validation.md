# Historical Live Model Validation

These RC2 observations describe an earlier DeepSeek run. The [workbench demo](portfolio/guide.md) uses local scripted responses.

## RC2 provider run

This page describes the earlier L6 lifecycle. See [U results](results.md) for the later live evaluation.

## A report through three real server processes

The original L6 work was a small engineering check with DeepSeek, an offline BGE index, FAISS, BM25 and RRF. The local application persists provider replies before graph consumption and verifies every requested tool batch. A model cannot approve a write. Only aggregated observations are included here.

| Chronology | What happened | Model requests |
|---|---|---:|
| Initial read | The question received a cited extract from an original Poisson note. Independent semantic review is pending. | 3 |
| Initial report | The model used the entire request as a search term. The server rejected the batch before executing either tool. | 2 |
| Diagnostic with an explicit search term | Search and record lookup succeeded. The egress checker blocked the next turn because the assistant had also emitted prose. | 2 |
| Patched build, same explicit term | Three server processes handled one task. The first exited after a settled reply. The second reused it, finished five scientific tool calls and produced a draft. A human approved the same draft in the browser after a second restart. | 6 |

The final task recorded 42 checkpoints, one operation, one report and one terminal event. Cumulative requests for this task at the three boundaries were 1, 6 and 6. The third process had no model credential. Across all four jobs, 13 requests settled with 24,783 tokens. The peak-rate estimate was CNY 0.04313112 using the [provider's published pricing](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/) checked on 15 December 2026 in China. The estimate is independent of the account statement.

The fix keeps the original wire reply private. After validating the native calls, it removes accompanying prose from subsequent context, limits report tools to the current dependency step and lists only delivered receipt identifiers for the final selection. The backend still verifies exact names, normalized arguments, lineage, order and final references. In the successful live case no extra prose appeared. Offline and simulated tests exercised that branch.

The initial pair remains one success and one failure. The explicit-term diagnostic and its repaired run are separate cases. The experiment cannot establish an accuracy rate, a causal improvement, or unrestricted autonomous planning. The original short report phrasing has no new live result on the repaired build. See [subsequent paired and RC4 studies](results.md). Historical L6 semantic ratings remain separate from U. Approval of a report authorizes storage only.

For a no-charge reproduction, follow [Q0 and Q1](reproduce.md). Examine `integration/test_native_projection.py` with Q1 for incorrect versions, queries, final references and untrusted text. Public exports intentionally contain no paid credential, authorization files, journals, review labels or private jobs.
