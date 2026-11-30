"""Answer a held question once its proof can run.

A question is held when the proof could not run (see tools/prove.py). It is rechecked lazily: on
her next question, when the page asks for it, and in the evening summary. There is no background
thread, because App Runner throttles a container's CPU when no request is in flight, so a thread
would sleep exactly when the service was back.

The proof call runs outside the service lock. The Well-Architected review (review/before, F05)
found one lock serialising every request, Bedrock calls included, and recommended releasing it
around model calls. So: take the question under the lock and mark it checking, prove it with the
lock released, then take the lock again to record the result and tell her.

What she hears when it resolves is written here, by code, from the verdict. The model's draft is
said only when the regulation proved it.
"""

from __future__ import annotations

from tally import observability, prove, runtime
from tally.models import HeldQuestion
from tally.tools.prove import _record, turns_on

RECHECK_BUDGET_S = 12.0
"""Above October's p95 check (7.7 s), so a healthy recheck is not mistaken for a second outage."""


def _take(service, held_id: str | None) -> HeldQuestion | None:
    with service.lock:
        store = service.rt.store
        if held_id:
            h = store.held.get(held_id)
        else:
            # A question held before any draft existed has nothing to prove; it is put to her again
            # once a model call succeeds (agents/graph.py _invite_undrafted).
            waiting = [x for x in store.list_held("held") if x.draft]
            h = waiting[0] if waiting else None
        if h is None or h.status != "held" or not h.draft:
            return None
        h.status = "checking"
        return h


def recheck(service, held_id: str | None = None, budget_s: float = RECHECK_BUDGET_S) -> dict | None:
    """Recheck one held question (the oldest, or `held_id`). Returns what happened, or None."""
    h = _take(service, held_id)
    if h is None:
        return None
    client = service.rt.prove_client
    checked, failure = None, None
    try:
        checked = prove.prove_within_budget(h.question, h.draft, h.facts, client=client, budget_s=budget_s)
    except prove.ProofUnavailable as exc:
        failure = exc
    with service.lock:
        r = runtime.configure(service.rt)
        if failure is not None:
            h.status = "held"
            h.attempts = h.attempts + failure.attempts
            r.store.put_held(h)
            r.emit("recheck_held", held_id=h.id, reason=failure.reason)
            return {"held_id": h.id, "status": h.status, "reason": failure.reason}
        attempt = len(r.store.proofs_for_question(h.question)) + 1
        p = _record(h.question, h.draft, h.facts, checked, attempt, h.meal_id)
        observability.metric("ProofChecked", source=r.source, verdict=p.verdict)
        text, tone, status = _delivery(h, p)
        h.status, h.resolved_at, h.resolved_proof_id, h.delivered = status, r.now(), p.id, text
        r.store.put_held(h)
        r.emit("held_resolved", held_id=h.id, proof_id=p.id, verdict=p.verdict)
        r.say(text, tone=tone)
        return {"held_id": h.id, "status": h.status, "verdict": p.verdict, "proof_id": p.id,
                "said": text}


def _delivery(h: HeldQuestion, p) -> tuple[str, str, str]:
    asked = f'Earlier you asked: "{h.question}"'
    rule = p.rules[0] if p.rules else ""
    if p.verdict == "VALID":
        return f"{asked} Checked now: {h.draft}", "ok", "answered"
    if p.verdict == "INVALID":
        return (f"{asked} Checked now, the rule says: {rule} Ask me again and I'll answer it with that "
                "rule.", "alert", "rewrite")
    if p.verdict in ("SATISFIABLE", "AMBIGUOUS"):
        names = turns_on(p.missing_facts, f"{h.question} {h.facts}")
        fact = " and ".join(names) if names else "one more fact"
        return f"{asked} Checked now: it depends on {fact}. Tell me that and I'll answer it.", "ask", "rewrite"
    if p.verdict == "IMPOSSIBLE":
        return f"{asked} Checked now: what you described is ruled out by this rule: {rule}", "alert", "answered"
    return (f"{asked} Checked now: that one is outside the meal pattern rules, so it can't be proved "
            "either way.", "info", "answered")


def still_held(store) -> list[HeldQuestion]:
    return store.list_held("held") + store.list_held("checking")
