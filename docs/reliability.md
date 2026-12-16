# Recovery on one machine

A single supervisor owns the execution lock. Keep the service, graph, research and journal stores together and use the same code and configuration after a restart. SQLite transactions are local to each file. Recovery reconciles the stores using stable IDs.

| Failure window | Authority | Response |
|---|---|---|
| Response lost after durable creation | service.db | Repeat the same principal, operation, key and body. Look up the same job |
| Process exits after claim | jobs generation, run mapping and checkpoint | Reclaim under a newer generation. Prevent an old executor from publishing a result |
| Tool output saved | Core task-bound records and graph state | Resume matching work. Mismatched inputs or uncertain progress need inspection |
| Model request may have left | journal.db | Keep the reservation. Stop on uncertainty. Reuse only a matched, validated settled reply |
| Waiting for decision | Bound draft and expiry | Reopen the draft. Never infer approval from a timeout |
| Exit inside report transaction | core/business.db | Inspect the authoritative operation and report. Rollback leaves neither. A committed pair can restore the projection |
| SSE disconnect | Per-job event sequence | Resume after the last complete event. Disconnect has no cancellation authority |

Run `python -m integration.windows var/windows-check` in a disposable local copy for process fault injection. This deliberately interrupts test children. Use a new destination. For maintenance, stop the service, preserve the whole state directory including WAL and SHM, verify integrity on copies and test restoration offline. Never mix generations or replace a single database from a different snapshot. Quarantine mismatches. A worker stop cannot retract a request already sent. These checks cover local failures and a cooperative host.
