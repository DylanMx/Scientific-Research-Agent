# The path from a question to an approved report

```mermaid
flowchart LR
  UI[Browser] -->|HTTP| A[FastAPI]
  A -->|accept and map| S[(SQLite jobs & events)]
  S -->|claim generation| W[Dedicated supervisor]
  W --> C[ApplicationService]
  C --> G[LangGraph]
  G --> K[(Checkpoints)]
  G --> T[Constrained tools]
  G --> J[(Model journal)]
  T --> R[BM25 or BGE and FAISS]
  T --> D[Validated numerical records]
  C -->|draft and operation| B[(Business receipts)]
  B -->|reconcile| S
  S -->|SSE via FastAPI| UI
```

A proposed tool call must match an approved action, validated arguments, record identity and exact measurement lineage. The native tool call ID only pairs messages. Disallowing a metric must constrain every later step. Incomplete compound requests can end in clarification. An empty match does not authorize a new goal.

The service assigns different job and run IDs. A persistent graph thread uses the core run identity. The asynchronous server reads and writes short transactions. The execution thread drives the synchronous core and owns its event loop. This avoids nesting asyncio.run in the ASGI event loop. Cancellation is cooperative. A hung thread cannot safely be killed by an HTTP timeout.

Each state file answers a different question. Service rows prove acceptance and order, graph state tracks computation, business operations prove report creation, and journal rows track possible model charges. The [recovery guide](reliability.md) describes the reconciliation boundary. See the [workbench](figures/workspace.png), [review screen](figures/draft.png) and [evidence view](figures/evidence.png).
