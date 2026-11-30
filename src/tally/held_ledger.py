"""Held questions, kept where a restart cannot lose them.

While a proof cannot run she hears, in code-written words, that her question is saved and will be
answered "at the latest in tonight's summary". The first fix kept that question in the container's
memory, so a restart or a deploy would have broken the promise. Now the live service writes every
held question, and every change to it, to the same S3 ledger the proof receipts go to, under
held/<provider>/<id>.json, and reads the open ones back when it starts.

Off unless TALLY_LEDGER_BUCKET is set. The simulator and the tests use their own stores and never
write here. A write that cannot be made is counted (HeldUnsaved) and never raised: the question is
still held in memory, exactly as before.
"""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime, timedelta

from tally import ledger

RETENTION_DAYS = 30
"""Long enough to outlive any outage; the receipt of the final answer is kept for three years."""


def key_for(h) -> str:
    return f"held/{h.provider_id}/{h.id}.json"


def _write(h_json: str, key: str, bucket: str) -> None:
    try:
        ledger._s3().put_object(
            Bucket=bucket, Key=key, Body=h_json.encode("utf-8"), ContentType="application/json",
            ObjectLockMode="COMPLIANCE",
            ObjectLockRetainUntilDate=datetime.now(UTC) + timedelta(days=RETENTION_DAYS))
    except Exception as exc:
        from tally import observability

        observability.metric("HeldUnsaved", reason=type(exc).__name__)


def save(h, wait: bool = False) -> None:
    """Write the question's current state. The live store waits for the write
    (tens of ms), so the hold is on S3 before she hears that her question is saved."""
    bucket = ledger.bucket()
    if not bucket:
        return
    t = threading.Thread(target=_write, args=(h.model_dump_json(), key_for(h), bucket), daemon=True)
    t.start()
    if wait:
        t.join()


def restore(store, provider_id: str) -> int:
    """Load every question still held for this provider. Returns how many came back."""
    bucket = ledger.bucket()
    if not bucket:
        return 0
    from tally.models import HeldQuestion

    n = 0
    try:
        s3 = ledger._s3()
        pages = s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"held/{provider_id}/")
        for page in pages:
            for obj in page.get("Contents", []):
                h = HeldQuestion.model_validate(json.loads(s3.get_object(Bucket=bucket, Key=obj["Key"])["Body"].read()))
                if h.status in ("held", "checking"):
                    h.status = "held"  # a check that was running when the container stopped
                    store.held[h.id] = h
                    n += 1
    except Exception as exc:
        from tally import observability

        observability.metric("HeldUnrestored", reason=type(exc).__name__)
    return n
