# Portfolio input contract

Use the [installed schema](../../contracts/portfolio.openapi.json). The OpenAPI info field retains the legacy HTTP base identifier 1.0.0-rc.2. Distribution metadata is 1.0.0rc1+portfolio.1. Release tags are tracked in the [version notes](../release_notes.md). Existing research/4 clients still send question, intent and retrieval. Add input_mode natural and contract portfolio/1 for explicit mode. Structured mode is limited to SCRIPTED_LOCAL.

```json
{"input_mode":"structured","contract":"portfolio/1","intent":"read","retrieval":"bm25","task":{"kind":"multi","version":"v1","records":["R001","R002"],"metrics":["relative_l2","runtime_seconds"]}}
```

Send to POST /api/v1/runs with a bearer token and Idempotency-Key. Reuse the same key only for identical semantics. The key is scoped to the authenticated owner. A 202 returns the persisted location. GET it for state and actions. Append /events and reconnect with Last-Event-ID. Disconnecting a viewer leaves the job running. POST /cancel or /resume with {} only when the action is offered. Blocked paid work requires reconciliation.

| kind | Additional fields and limits |
|---|---|
| qa | topic, one supported question matching the selected version |
| lookup | records, exactly one ID |
| filter | filters, one or more of case, record, seed, degree, n, amplitude, method, geometry. Explicit complete boolean |
| compare / multi | two R IDs, baseline first. metric for one or ordered metrics for both |
| statistics | 2–4 R IDs from the same sample definition and distinct seeds, one metric |
| order / report | 2–4 P grids in increasing resolution |
| comparison_report | two R IDs, one or both metrics |

All kinds require v1 or v2. Only report and comparison_report require intent report. A record must exist at that version. Unknown fields, ambiguity or a lossy round trip prevent acceptance. The server rebuilds the task and rechecks its equality on recovery. Native tool IDs pair messages only. Read the draft and its expiration, then use its approval_id and draft_digest with an explicit approve or reject at /approval. Only a completed report permits /report/export?format=html. Verify X-Content-SHA256. Use a fresh data directory across builds. Reusing an incompatible configuration is blocked.

![Task identity and citation review](evidence.svg)
