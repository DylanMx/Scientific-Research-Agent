# API Reference

See the [typed entry and current OpenAPI file](portfolio/api.md) for Portfolio Edition. The base interface below remains available.

## Base HTTP contract

The [OpenAPI document](../contracts/openapi.json) and [service schema](../contracts/service.sql) describe the local interface. Start with GET /health/live, GET /health/ready and authenticated GET /api/v1/capabilities. Send the bearer credential only in Authorization. Never put it in a link, console trace or question.

| Relative to /api/v1 | What to check |
|---|---|
| POST /runs | UTF-8 application/json, at most 8192 bytes. Idempotency-Key is 8–96 ASCII letters, digits, dot, underscore or hyphen. The 202 response includes a Location |
| GET /runs, /runs/{id} | Subject-scoped list, state, outcome and error. Follow Location until terminal or a decision is needed |
| GET /runs/{id}/history and /events | Persisted ordered events as JSON or UTF-8 text/event-stream. Reopen with Last-Event-ID or after. Both must agree |
| GET /runs/{id}/draft | Capture approval_id and draft_digest only after inspecting the draft |
| POST /runs/{id}/approval | Supply those exact values plus decision approve or reject. Extra fields are invalid |
| GET /runs/{id}/report and /report/export?format=html under the same run | After approval, fetch a report. Export also accepts md and json. Hash the exact bytes against X-Content-SHA256 |
| GET /runs/{id}/sources/{ref}, /accounting and /replay under the same run | Inspect delivered sources, cost state and recorded effects |
| POST /runs/{id}/cancel and /resume | Explicit cancellation and recovery, subject to workflow state |

A request for a report uses an explicit intent.

```json
{"question":"Poisson P015 P031 P063 P127 v1 收敛阶研究报告","intent":"report","retrieval":"bm25"}
```

To read, set intent to read. A vectors-enabled process also accepts dense and rrf. The browser decodes bytes incrementally, dispatches only complete frames delimited by a blank line and remembers the last processed sequence. On disconnect, reattach to the same resource. A terminal event closes the subscription. The [integration demo](../integration/demo.py) uses real sockets, verifies another subject cannot read the task and checks the saved effect count directly in SQL.

Inspect the request identifier on errors. Repair credentials on 401, check the local origin on 403, keep 404 opaque, reconcile conflicts on 409 and fix schema issues on 422. A 429 can indicate a full queue. Retry creation with the same key and same body after a lost response. A different payload with that key conflicts.

## Response compatibility · RC2 extension
Use a fresh service root for research/4. Read result.request.message on CLARIFY and result.coverage on ABSTAINED. A successful transport can carry a PARTIAL answer. Check result.facts.coverage.status and its missing IDs before using any result. Each extractive claim binds a list of facet IDs, source SHA, version, anchor and Unicode offsets. Check the citation through the owner-scoped source endpoint. Position matching does not imply manual endorsement. Budget fields known_e8 and held_e8 are in hundred-millionths of a yuan. The stream cursor controls replay, never approval or provider retries.
