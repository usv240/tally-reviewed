"""The outage simulator: a visitor's own question, under a fault they choose, through both builds.

Two lanes for the same input:
  october   the code at tag before-review: a proof that cannot run becomes SKIPPED and the answer
            is said anyway, marked "not checked" in a record she never sees.
  reviewed  the code after the Well-Architected fix: one capped retry layer, then the answer is
            held, she hears a code-written line, and it is delivered once the proof runs.

Nothing here touches the provider's store, the live breaker or the live metrics. A held answer is
handed back to the page as a signed token instead of being stored, so a visitor's simulated hold
can never be rechecked or said by anyone else's request, and its metrics carry source=demo, which
the alarm ignores. With fault "none" both lanes call the real proof service.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from types import SimpleNamespace

from tally import keys, observability, prove
from tally.house import held_message
from tally.recheck import _delivery

FAULTS = ("none", "burst", "throttle", "unavailable", "timeout", "denied", "slow")
TOKEN_TTL_S = 30 * 60


def _client(fault: str):
    if fault == "none":
        return None
    inner = prove.client_for(prove.READ_TIMEOUT_CAP_S)
    if fault == "slow":
        return prove.FaultyClient(inner, mode="slow", slow_s=8.0)
    if fault == "burst":
        return prove.FaultyClient(inner, mode="burst", fail_first=1)
    return prove.FaultyClient(inner, mode=fault)


def _sign(payload: bytes) -> str:
    return hmac.new(keys._secret(), payload, hashlib.sha256).hexdigest()[:24]


def _token(question: str, answer: str, facts: str) -> str:
    body = json.dumps({"q": question, "a": answer, "f": facts, "exp": int(time.time()) + TOKEN_TTL_S}).encode()
    return base64.urlsafe_b64encode(body).decode().rstrip("=") + "." + _sign(body)


def _untoken(token: str) -> dict:
    data, _, sig = token.rpartition(".")
    body = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
    if not hmac.compare_digest(sig, _sign(body)):
        raise ValueError("this held answer was not issued here")
    out = json.loads(body)
    if out["exp"] < time.time():
        raise ValueError("this held answer has expired; run it again")
    return out


def _verdict(c: prove.Checked) -> dict:
    return {"verdict": c.verdict, "rules": c.rules[:2], "missing_facts": c.missing_facts[:2],
            "latency_ms": c.latency_ms, "request_id": c.request_id}


def october(question: str, answer: str, facts: str, fault: str) -> dict:
    """What the October code did, step for step: one call, any error becomes SKIPPED, say it anyway."""
    t0 = time.monotonic()
    try:
        c = prove.prove(question, answer, facts, client=_client(fault) or prove.client_for(prove.READ_TIMEOUT_CAP_S))
    except Exception as exc:  # exactly October's `except Exception`
        return {"build": "october", "verdict": "SKIPPED", "she_hears": answer, "checked": False,
                "timeline": [{"n": 1, "reason": prove.classify(exc)[0],
                              "ms": int((time.monotonic() - t0) * 1000)}],
                "receipt": "Proving was off", "error": type(exc).__name__}
    return {"build": "october", **_verdict(c), "she_hears": answer, "checked": True,
            "timeline": [{"n": 1, "reason": "ok", "ms": int((time.monotonic() - t0) * 1000)}]}


def reviewed(question: str, answer: str, facts: str, fault: str) -> dict:
    try:
        c = prove.prove_within_budget(question, answer, facts, client=_client(fault))
    except prove.ProofUnavailable as exc:
        observability.metric("ProofHeld", source="demo", reason=exc.reason)
        return {"build": "reviewed", "verdict": "HELD", "reason": exc.reason, "she_hears": held_message(),
                "checked": False, "timeline": exc.attempts, "elapsed_ms": exc.elapsed_ms,
                "held_token": _token(question, answer, facts)}
    observability.metric("ProofChecked", source="demo", verdict=c.verdict)
    said, _tone, _status = _delivery(SimpleNamespace(question=question, draft=answer, facts=facts), c)
    return {"build": "reviewed", **_verdict(c), "checked": True, "timeline": c.attempts,
            "she_hears": answer if c.verdict == "VALID" else said.split("Checked now", 1)[-1].lstrip(": ,")}


def run(question: str, answer: str, facts: str, fault: str, build: str = "both") -> dict:
    if fault not in FAULTS:
        raise ValueError(f"fault must be one of {', '.join(FAULTS)}")
    out = {"fault": fault, "simulated": fault != "none"}
    if build in ("both", "october"):
        out["october"] = october(question, answer, facts, fault)
    if build in ("both", "reviewed"):
        out["reviewed"] = reviewed(question, answer, facts, fault)
    return out


def recover(token: str) -> dict:
    """End the outage for one held answer: prove it with the real service and say what she hears."""
    d = _untoken(token)
    try:
        c = prove.prove_within_budget(d["q"], d["a"], d["f"])
    except prove.ProofUnavailable as exc:
        # This one is real: the simulated outage is over, and the proof service still did not answer.
        return {"verdict": "HELD", "reason": exc.reason, "real": True, "she_hears": held_message(),
                "timeline": exc.attempts, "held_token": token}
    observability.metric("ProofChecked", source="demo", verdict=c.verdict)
    said, _tone, _status = _delivery(SimpleNamespace(question=d["q"], draft=d["a"], facts=d["f"]), c)
    return {**_verdict(c), "she_hears": said, "timeline": c.attempts}
