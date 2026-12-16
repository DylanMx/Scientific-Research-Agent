"""Offline proof checks. Digest chains detect accidental corruption, not hostile DBA edits."""

import json
from .contracts import require, digest
from .graph import validate_branches
from .storage import TERMINAL


def verify(db, run, events, mode="SCRIPTED"):
    require(events and events[0]["type"] == "initialize", "TRACE_INIT")
    status = db.snapshot(run)
    success = status["status"] in (
        "COMPLETED",
        "ANSWERED",
        "ABSTAINED",
        "REJECTED",
        "EXPIRED",
        "PENDING_APPROVAL",
    )
    prior = "sra.trace/1"
    tools = {}
    plans = {}
    executions = {}
    block_size = 0
    prior_inputs = []
    inflight = None
    calls = 0
    received = 0
    sent = 0
    committed = 0
    branches = []
    terminal = 0
    refs = []
    validated = None
    resolved = False
    approval = False
    approved = None
    effect = False
    with db.tx() as c:
        r = db.lookup(c, run)
        for i, entry in enumerate(events, 1):
            k = entry["type"]
            p = entry["payload"]
            require(
                not terminal
                and entry["run"] == run
                and i == entry["seq"]
                and entry["owner"] == db.owner,
                "TRACE_SCOPE",
            )
            prior = digest([run, db.owner, i, k, p, entry["ts"], prior])
            require(prior == entry["hash"], "TRACE_HASH")
            if k == "initialize":
                require(
                    i == 1
                    and p["snapshot"] == r["snapshot"]
                    and p["mode"] == mode
                    and p["policy"] == r["policy"],
                    "TRACE_INIT",
                )
            elif k == "handoff":
                require(
                    inflight is None
                    and p["step"] == str(calls)
                    and p["bytes"] <= 49152
                    and len(p["body"]) == 64,
                    "ATTEMPT",
                )
                inflight = p["step"]
                calls += 1
                sent = committed
            elif k in ("response", "model_error"):
                require(p["step"] == inflight, "ORPHAN_RESPONSE")
                inflight = None
                received += int(k == "response")
            elif k == "task_resolved":
                require(
                    not resolved and received == 1 and p["task"] == r["task"],
                    "TASK_MISMATCH",
                )
                resolved = p["task_kind"]
            elif k == "branch":
                branches.append(p)
            elif k in (
                "tool_requested",
                "tool_admitted",
                "tool_started",
                "tool_result",
            ):
                native = p["native"]
                sequence = (
                    "tool_requested",
                    "tool_admitted",
                    "tool_started",
                    "tool_result",
                )
                index = tools.get(native, 0)
                require(
                    resolved
                    and index < 4
                    and k == sequence[index]
                    and inflight is None,
                    "TOOL_CAUSE",
                )
                tools[native] = index + 1
                if k == "tool_requested":
                    plans[native] = (p["tool"], p["args"])
                if k == "tool_started":
                    require(p["tool"] == plans[native][0], "REQUEST_TOOL")
                if k == "tool_result":
                    row = c.execute(
                        "SELECT body FROM evidence_records WHERE run=? AND native=? AND execution_id=?",
                        (run, native, p["execution"]),
                    ).fetchone()
                    require(row, "MISSING_RECEIPT")
                    row = json.loads(row["body"])
                    intent = row["intent"]
                    require(
                        intent["id"] == native
                        and plans[native] == (intent["name"], digest(intent["args"]))
                        and p["execution"] == row["execution_id"]
                        and row["status"] == "OK"
                        and row["inputs"] == prior_inputs
                        and row["method_version"] == "science/2",
                        "REQUEST_SEMANTICS",
                    )
                    executions[native] = p["execution"]
                    require(
                        row["scope"]
                        == dict(
                            owner=r["owner"],
                            thread=run,
                            run=run,
                            task=r["task"],
                            snapshot=r["snapshot"],
                            policy=r["policy"],
                        )
                        and row["result_hash"] == p["result"] == digest(row["data"]),
                        "RESULT_HASH",
                    )
                    refs.append(p["execution"])
            elif k == "tool_block_committed":
                require(block_size == p["count"] and block_size > 0, "BLOCK_SIZE")
                prior_inputs = [executions[key] for key in plans]
                block_size = 0
                committed += p["count"]
                require(
                    committed == len(refs) and all(v == 4 for v in tools.values()),
                    "BLOCK",
                )
            elif k == "turn_validated":
                require(
                    1 <= p["count"] <= 3
                    and not inflight
                    and not block_size
                    and p["count"] == len(plans) - committed,
                    "TURN",
                )
                block_size = p["count"]
            elif k == "checkpoint":
                require(p["executed"] == committed, "CHECKPOINT_COUNT")
            elif k == "final_validation":
                require(
                    validated is None
                    and received == calls
                    and sent == committed == len(refs) == len(p["refs"])
                    and set(refs) == set(p["refs"])
                    and p["refs"] == prior_inputs,
                    "FINAL_REFS",
                )
                validated = p["output"]
            elif k == "approval_created":
                require(
                    not approval
                    and validated == p["draft"] == status["draft_digest"]
                    and p["op"] == status["approval_id"],
                    "BAD_APPROVAL",
                )
                approval = True
            elif k == "decision":
                require(
                    approval
                    and approved is None
                    and p["decision"] == status["decision"]
                    and p["op"] == status["approval_id"],
                    "BAD_DECISION",
                )
                approved = p["decision"]
            elif k == "operation_commit":
                require(
                    not effect
                    and approved == "approve"
                    and p["op"] == status["approval_id"]
                    and status["receipt"]
                    and digest(status["receipt"]) == p["receipt"],
                    "BAD_EFFECT",
                )
                effect = True
            elif k == "terminal":
                require(
                    p["status"] == status["status"]
                    and p["output"] == digest(status["output"]),
                    "BAD_TERMINAL",
                )
                terminal += 1
            else:
                require(False, "TRACE_SCHEMA")
        require(terminal == int(status["status"] in TERMINAL), "TERMINAL_COUNT")
        if success:
            require(
                resolved
                and calls == received
                and validated
                and not inflight
                and all(n == 4 for n in tools.values()),
                "TRACE_INCOMPLETE",
            )
            validate_branches(branches)
            require(
                {p["native"] for p in branches if p["phase"] == "planned"}
                == set(plans),
                "BRANCH_MISSING",
            )
            require(effect == (status["status"] == "COMPLETED"), "EFFECT")
            if status["status"] in ("ANSWERED", "ABSTAINED"):
                require(digest(status["output"]) == validated, "BAD_FINAL")
            else:
                require(approval, "MISSING_APPROVAL")
        if status["status"] == "CLARIFY":
            require(resolved == "clarify" and received == 1 and not refs, "BAD_CLARIFY")
    return dict(
        schema="sra.trace/1",
        run=run,
        status=status["status"],
        attempts=calls,
        received=received,
        tools=len(refs),
        delivered=sent,
        terminal=terminal,
        effects=int(effect),
        paid_posts=0,
        last=prior,
    )
