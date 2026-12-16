"""Stable service wire views, independent from private graph state."""

from typing import Literal
from pydantic import Field
from .contracts import Schema


class ReceiptView(Schema):
    run: str
    op: str
    draft: str
    task: str
    snapshot: str


class StatusView(Schema):
    run: str
    status: Literal[
        "RUNNING",
        "PENDING_APPROVAL",
        "ANSWERED",
        "CLARIFY",
        "ABSTAINED",
        "CANCELLED",
        "FAILED",
        "COMPLETED",
        "EXPIRED",
        "REJECTED",
        "RECOVERY_REQUIRED",
    ]
    kind: Literal["research/4"]
    thread: str
    approval_id: str | None
    expires: float | None
    decision: Literal["approve", "reject"] | None
    draft_digest: str | None
    receipt: ReceiptView | None
    output: dict | None


class EventView(Schema):
    run: str
    seq: int = Field(gt=0)
    ts: float
    type: str
    payload: dict
