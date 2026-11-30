"""Prove an answer against the regulation, with Amazon Bedrock Automated Reasoning checks.

The rulebook (reasoning/cacfp_meal_pattern.txt) was compiled into formal logic once, by
deploy/reasoning_policy.py. This module asks the guardrail that carries it whether a draft answer
follows from the rules. The reply is a proof, not an opinion: VALID comes with the rules that prove
it, INVALID with the rules it breaks, and the two undecided verdicts with the fact that would decide
it. The model is never asked to grade itself.

Nothing here touches the store or the trace; prove() is a pure call so the tool and the API can
share it and the tests can run it against a fake client.
"""

from __future__ import annotations

import json
import os
import random
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import ClassVar

ROOT = Path(__file__).resolve().parents[2]
DEPLOYED = ROOT / "reasoning" / "deployed.json"
DEFINITION = ROOT / "reasoning" / "policy_definition.json"
if not DEFINITION.exists():
    # In the Lambda bundle this file sits one level down (task/tally/prove.py), so the definition
    # is beside the package rather than two levels up. Without it a receipt quotes a rule id.
    _alt = Path(__file__).resolve().parents[1] / "reasoning" / "policy_definition.json"
    if _alt.exists():
        DEFINITION = _alt

# Worst first. One check can return several findings; the verdict is the worst of them, which is
# the order the Bedrock documentation gives.
SEVERITY = ["translationAmbiguous", "tooComplex", "impossible", "invalid", "satisfiable", "valid",
            "noTranslations"]
VERDICT_OF = {
    "valid": "VALID",
    "invalid": "INVALID",
    "satisfiable": "SATISFIABLE",
    "translationAmbiguous": "AMBIGUOUS",
    "impossible": "IMPOSSIBLE",
    "tooComplex": "UNVERIFIED",
    "noTranslations": "UNVERIFIED",
}


def enabled() -> bool:
    """TALLY_PROVE=off runs Tally exactly as it was before the tool existed. That is the Before."""
    return os.environ.get("TALLY_PROVE", "on").lower() not in ("0", "off", "false", "no")


def short_arn(arn: str) -> str:
    """'automated-reasoning-policy/<id>:<version>' without the region and account, so a proof
    receipt or a public response never carries the account id."""
    parts = arn.split(":", 5)
    return parts[5] if arn.startswith("arn:") and len(parts) == 6 else arn


def config() -> dict:
    """Guardrail id and version: from the environment in production, from deployed.json locally."""
    d = json.loads(DEPLOYED.read_text()) if DEPLOYED.exists() else {}
    # The policy version comes from the build's record either way. Production names the guardrail in
    # the environment, and without this its receipts said "policy unversioned".
    policy = (f"{d['policy_arn']}:{d['policy_version']}" if d.get("policy_arn") and d.get("policy_version")
              else os.environ.get("TALLY_POLICY_VERSION", ""))
    gid = os.environ.get("TALLY_GUARDRAIL_ID")
    ver = os.environ.get("TALLY_GUARDRAIL_VERSION")
    if gid and ver:
        cfg = {"guardrail_id": gid, "guardrail_version": ver}
    elif d.get("guardrail_id") and d.get("guardrail_version"):
        cfg = {"guardrail_id": d["guardrail_id"], "guardrail_version": str(d["guardrail_version"])}
    else:
        return {}
    if policy:
        cfg["policy_version"] = short_arn(policy)
    return cfg


_RULES: dict[str, str] | None = None


def rule_text(identifier: str, definition: dict | None = None) -> str:
    """The rulebook's words for a rule id, so a receipt quotes a sentence, not a hash.

    The finding carries only the id. The natural-language form lives in the exported policy
    definition, which the build step saves next to the rulebook.
    """
    global _RULES
    if definition is not None:
        table = {r["id"]: r.get("alternateExpression") or r["expression"] for r in definition.get("rules", [])}
    else:
        if _RULES is None:
            _RULES = {}
            if DEFINITION.exists():
                d = json.loads(DEFINITION.read_text())
                _RULES = {r["id"]: r.get("alternateExpression") or r["expression"]
                          for r in d.get("rules", [])}
        table = _RULES
    return table.get(identifier, identifier)


_VAR = re.compile(r"\b([a-z][A-Za-z0-9]*[A-Z][A-Za-z0-9]*)\b")
"""Variable names as the solver writes them: camelCase with at least one capital."""

_EXPR: dict[str, str] | None = None


def rule_vars(identifier: str, definition: dict | None = None) -> set[str]:
    """The variables a rule's formal expression mentions, so a receipt can lead with the rule that
    speaks to the claim rather than the first one the solver happened to list."""
    global _EXPR
    if definition is not None:
        table = {r["id"]: r["expression"] for r in definition.get("rules", [])}
    else:
        if _EXPR is None:
            _EXPR = {}
            if DEFINITION.exists():
                _EXPR = {r["id"]: r["expression"] for r in json.loads(DEFINITION.read_text()).get("rules", [])}
        table = _EXPR
    return set(_VAR.findall(table.get(identifier, "")))


@dataclass
class Checked:
    """What the solver said about one answer. The tool turns this into a stored Proof."""

    verdict: str
    rules: list[str] = field(default_factory=list)
    premises: list[str] = field(default_factory=list)
    claims: list[str] = field(default_factory=list)
    untranslated: list[str] = field(default_factory=list)
    missing_facts: list[str] = field(default_factory=list)
    policy_version: str = ""
    guardrail_version: str = ""
    latency_ms: int = 0
    text_units: int = 0
    raw_kinds: list[str] = field(default_factory=list)
    request_id: str = ""
    """The AWS request id of the ApplyGuardrail call, so a receipt can be matched to the account's
    own CloudTrail record by someone who trusts neither Tally nor this page."""
    attempts: list[dict] = field(default_factory=list)
    """Every call this check took: {n, reason, ms, waited_ms}. One entry when AWS was healthy."""

    def summary(self) -> str:
        if self.verdict == "VALID":
            return "Proved. " + (f"Rule: {self.rules[0]}" if self.rules else "")
        if self.verdict == "INVALID":
            return "Contradicts the rules. " + (f"Rule: {self.rules[0]}" if self.rules else "")
        if self.verdict in ("SATISFIABLE", "AMBIGUOUS"):
            return "Cannot be decided yet. It turns on: " + ("; ".join(self.missing_facts) or "a missing fact")
        if self.verdict == "IMPOSSIBLE":
            return "The facts given contradict each other."
        if self.verdict == "SKIPPED":
            return "Not checked."
        return "Outside the rulebook, so it cannot be proved or disproved."


def _nl(items: list[dict]) -> list[str]:
    return [x.get("naturalLanguage") or x.get("logic") or "" for x in items if x]


def interpret(response: dict, definition: dict | None = None) -> Checked:
    """Turn an ApplyGuardrail response into one verdict. Pure, so it is tested without AWS."""
    findings: list[dict] = []
    for a in response.get("assessments", []):
        findings += a.get("automatedReasoningPolicy", {}).get("findings", [])
    units = int((response.get("usage") or {}).get("automatedReasoningPolicyUnits") or 0)
    if not findings or units == 0:
        # The checks did not run. Saying "verified" here would be the one unforgivable bug.
        return Checked(verdict="SKIPPED", text_units=units)

    kinds = [next(iter(f)) for f in findings]
    worst_kind = min(kinds, key=SEVERITY.index)
    out = Checked(verdict=VERDICT_OF[worst_kind], text_units=units, raw_kinds=kinds)

    for f in findings:
        kind = next(iter(f))
        d = f[kind] or {}
        tr = d.get("translation") or {}
        claims = _nl(tr.get("claims", []))
        out.premises += _nl(tr.get("premises", []))
        out.claims += claims
        untranslated = tr.get("untranslatedPremises", []) + tr.get("untranslatedClaims", [])
        out.untranslated += [u.get("text", "") for u in untranslated]
        # Rules come only from the findings that decided the verdict. A side finding that proved the
        # claim "true" lists the entire policy as its support, and on the first live deploy that put
        # 87 rules on a receipt whose answer broke one.
        decisive = kind == worst_kind and any(c.strip().lower() != "true" for c in claims)
        ids = [r.get("identifier", "") for r in
               d.get("contradictingRules", []) + (d.get("supportingRules", []) if decisive else [])]
        if kind == worst_kind and ids:
            # A VALID finding lists every rule the solver touched, so a yogurt proof once quoted a
            # milk rule first. Rules that mention a variable in the claim come first: that is the
            # rule the answer actually rests on.
            claim_vars = {v for c in claims for v in _VAR.findall(c)}
            ids.sort(key=lambda i: not (rule_vars(i, definition) & claim_vars))
            out.rules += [rule_text(i, definition) for i in ids]
            arns = [r.get("policyVersionArn") for r in d.get("contradictingRules", []) + d.get("supportingRules", [])]
            out.policy_version = short_arn(next((a for a in arns if a), out.policy_version))
        if kind == "satisfiable":
            out.missing_facts += _nl((d.get("claimsFalseScenario") or {}).get("statements", []))
        if kind == "translationAmbiguous":
            for sc in d.get("differenceScenarios", []):
                out.missing_facts += _nl(sc.get("statements", []))
            for opt in d.get("options", []):
                for t in opt.get("translations", []):
                    out.claims += _nl(t.get("claims", []))
    # Keep order, drop repeats. A rule that proves two claims is one rule.
    for name in ("rules", "premises", "claims", "untranslated", "missing_facts"):
        seen: list[str] = []
        for x in getattr(out, name):
            if x and x not in seen:
                seen.append(x)
        setattr(out, name, seen)
    # A VALID whose only claim is the literal "true" proved nothing: the logic could not read the
    # answer, so it checked a tautology. That is how an off-topic answer about staff ratios came
    # back "proved" in the first live probe. It is UNVERIFIED, and the untranslated text says why.
    if out.verdict == "VALID" and not [c for c in out.claims if c.strip().lower() != "true"]:
        out.verdict = "UNVERIFIED"
        out.rules = []
    # An IMPOSSIBLE whose premises give one variable two values is the translator contradicting
    # itself, not the situation breaking a rule: "the limit is 12 g" read as a fact about a yogurt
    # that was said to have 17 g. The rule attached to such a finding is arbitrary. Report the
    # clash and let the agent restate, instead of quoting a milk rule under a yogurt question.
    if out.verdict == "IMPOSSIBLE":
        clash = _self_contradiction(out.premises + out.claims)
        if clash:
            out.verdict = "UNVERIFIED"
            out.rules = []
            out.missing_facts = clash
    return out


_EQ = re.compile(r"^\s*([A-Za-z][A-Za-z0-9_]*) is equal to (.+?)\s*$")


def _self_contradiction(statements: list[str]) -> list[str]:
    """Statements that give the same variable two different values, if any."""
    seen: dict[str, str] = {}
    clash: list[str] = []
    for s in statements:
        for part in s.split(" and "):
            m = _EQ.match(part)
            if not m:
                continue
            var, val = m.group(1), m.group(2)
            if var in seen and seen[var] != val:
                clash += [f"{var} is equal to {seen[var]}", part.strip()]
            seen.setdefault(var, val)
    return list(dict.fromkeys(clash))


def prove(question: str, answer: str, facts: str = "", client=None, cfg: dict | None = None) -> Checked:
    """Ask the guardrail whether `answer` follows from the rules, given `question` and `facts`.

    The question and the facts enter as user-side context (premises); the answer is the claim. The
    answer alone is never sent without the question, because "yes" proves nothing on its own.
    """
    cfg = config() if cfg is None else cfg
    if not cfg:
        return Checked(verdict="SKIPPED")
    if client is None:
        client = client_for(READ_TIMEOUT_CAP_S)
    content = [{"text": {"text": question, "qualifiers": ["query"]}}]
    if facts.strip():
        content.append({"text": {"text": facts, "qualifiers": ["query"]}})
    content.append({"text": {"text": answer, "qualifiers": ["guard_content"]}})
    t0 = time.time()
    response = client.apply_guardrail(
        guardrailIdentifier=cfg["guardrail_id"], guardrailVersion=str(cfg["guardrail_version"]),
        source="OUTPUT", outputScope="FULL", content=content)
    checked = interpret(response)
    checked.latency_ms = int((time.time() - t0) * 1000)
    checked.request_id = str((response.get("ResponseMetadata") or {}).get("RequestId") or "")
    checked.guardrail_version = str(cfg["guardrail_version"])
    # An undecided finding lists no rules, so it carries no policy ARN; the receipt still names the
    # version it was checked under rather than printing "unversioned".
    checked.policy_version = checked.policy_version or str(cfg.get("policy_version") or "")
    return checked


# When the proof cannot run ------------------------------------------------------------------
#
# The Well-Architected review of this repository (review/before, findings F04 and F05) found that a
# failed call here became SKIPPED and the agent was told to answer anyway, recorded only in memory,
# with default SDK timeouts and retries stacked under the agent's own. Its trade-off 2 resolved the
# tension between short timeouts and proof coverage: "size timeouts from measured p99, alarm on the
# SKIPPED rate (F04), and define what the agent may say when a proof times out."
#
# So: one retry layer (botocore's own retries are off), at most three attempts, inside a time budget
# sized from October's measured checks (60 checks: median 5.8 s, p95 7.7 s, slowest 10.2 s). A call
# that still cannot run raises ProofUnavailable with one reason code per failure mode. It never
# returns a verdict for an error. What the agent may say then is decided in code, not by the model.

CONNECT_TIMEOUT_S = 2
READ_TIMEOUT_CAP_S = 15
"""Above the slowest healthy check October measured (10.2 s), so a slow check is never a hold."""
BUDGET_S = 18.0
MAX_TRIES = 3
"""At most three calls per check, whatever the budget allows: "control and limit retry calls"."""
MIN_ATTEMPT_S = 3

RETRYABLE = {"throttled", "quota", "unavailable", "timeout"}

_CODES = {
    "ThrottlingException": "throttled",
    "ServiceQuotaExceededException": "quota",
    "ServiceUnavailableException": "unavailable",
    "InternalServerException": "unavailable",
    "AccessDeniedException": "denied",
    "UnrecognizedClientException": "denied",
    "ExpiredTokenException": "denied",
    "ResourceNotFoundException": "misconfigured",
    "ValidationException": "misconfigured",
}
"""The errors the ApplyGuardrail API reference documents, plus the credential errors."""


class ProofUnavailable(Exception):
    """The proof could not run within the budget. Never a verdict: the caller holds the answer."""

    def __init__(self, reason: str, retryable: bool, detail: str = "",
                 attempts: list[dict] | None = None, elapsed_ms: int = 0) -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.retryable = retryable
        self.detail = detail
        self.attempts = attempts or []
        self.elapsed_ms = elapsed_ms


def classify(exc: BaseException) -> tuple[str, bool]:
    """One reason code per failure mode, and whether another attempt could help."""
    if isinstance(exc, ProofUnavailable):
        return exc.reason, exc.retryable
    from botocore import exceptions as bx

    if isinstance(exc, bx.ClientError):
        code = (exc.response.get("Error") or {}).get("Code", "")
        status = int((exc.response.get("ResponseMetadata") or {}).get("HTTPStatusCode") or 0)
        reason = _CODES.get(code) or ("throttled" if status == 429 else
                                      "unavailable" if status >= 500 else "unknown")
        return reason, reason in RETRYABLE
    if isinstance(exc, (bx.ReadTimeoutError, bx.ConnectTimeoutError, bx.EndpointConnectionError,
                        bx.ConnectionClosedError)):
        return "timeout", True
    if isinstance(exc, (bx.NoCredentialsError, bx.PartialCredentialsError)):
        return "denied", False
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return "timeout", True
    return "unknown", False


_lock = threading.Lock()
_session = None
_clients: dict[int, object] = {}


def client_for(read_timeout_s: int):
    """A bedrock-runtime client with this read timeout, from one shared session.

    botocore fixes timeouts when a client is created, so there is one client per whole-second
    timeout. Botocore's own retries are off (total_max_attempts 1): prove_within_budget is the only
    retry layer, which is what the review recommended (REL05-BP03).
    """
    global _session
    with _lock:
        if read_timeout_s not in _clients:
            import boto3
            from botocore.config import Config

            if _session is None:
                _session = boto3.session.Session()
            _clients[read_timeout_s] = _session.client(
                "bedrock-runtime", region_name=os.environ.get("AWS_REGION", "us-east-1"),
                config=Config(retries={"mode": "standard", "total_max_attempts": 1},
                              connect_timeout=CONNECT_TIMEOUT_S, read_timeout=read_timeout_s))
        return _clients[read_timeout_s]


_clock = time.monotonic
_sleep = time.sleep
_random = random.Random()


class Breaker:
    """After three checks in a row could not run for a retryable reason, hold the next ones at once.

    In a sustained outage every question would otherwise spend three attempts and up to the whole
    budget before it is held, and every request rechecks the held ones too. Open, the breaker holds
    immediately (reason circuit_open) for COOLDOWN_S; then one check is let through, and a success
    closes it. It guards the live service's own client only: tests, evals and the simulator pass
    their own client and never touch it.
    """

    THRESHOLD = 3
    COOLDOWN_S = 30.0

    def __init__(self) -> None:
        self.failures = 0
        self.opened_at: float | None = None
        self.lock = threading.Lock()

    def allow(self) -> bool:
        with self.lock:
            if self.opened_at is None:
                return True
            if _clock() - self.opened_at >= self.COOLDOWN_S:
                self.opened_at = _clock()  # half open: this one check goes through
                return True
            return False

    def record(self, ok: bool, retryable: bool = False) -> None:
        with self.lock:
            if ok:
                self.failures, self.opened_at = 0, None
            elif retryable:
                self.failures += 1
                if self.failures >= self.THRESHOLD:
                    self.opened_at = _clock()

    def state(self) -> dict:
        with self.lock:
            return {"open": self.opened_at is not None, "consecutive_unavailable": self.failures}


breaker = Breaker()


def prove_within_budget(question: str, answer: str, facts: str = "", cfg: dict | None = None,
                        client=None, budget_s: float = BUDGET_S, max_tries: int = MAX_TRIES) -> Checked:
    """prove(), tried at most `max_tries` times inside `budget_s` seconds, or ProofUnavailable.

    Each attempt's read timeout comes from what is left of the budget after its connect timeout, so
    the budget holds by construction. Backoff is full jitter, and a wait happens only if another
    whole attempt still fits after it.
    """
    cfg = config() if cfg is None else cfg
    if not cfg:
        raise ProofUnavailable("misconfigured", False, "no guardrail is configured")
    if client is None:
        if not breaker.allow():
            raise ProofUnavailable("circuit_open", True, "recent checks could not run; holding at once")
        try:
            checked = _within_budget(question, answer, facts, cfg, None, budget_s, max_tries)
        except ProofUnavailable as exc:
            breaker.record(False, exc.retryable)
            raise
        breaker.record(True)
        return checked
    return _within_budget(question, answer, facts, cfg, client, budget_s, max_tries)


def _within_budget(question: str, answer: str, facts: str, cfg: dict, client, budget_s: float,
                   max_tries: int) -> Checked:
    start = _clock()
    attempts: list[dict] = []
    reason, retryable, detail = "timeout", True, "budget spent"
    for n in range(1, max_tries + 1):
        remaining = budget_s - (_clock() - start)
        read_s = int(min(READ_TIMEOUT_CAP_S, remaining - CONNECT_TIMEOUT_S - 0.5))
        if read_s < MIN_ATTEMPT_S:
            break
        t0 = _clock()
        try:
            checked = prove(question, answer, facts,
                            client=client if client is not None else client_for(read_s), cfg=cfg)
        except Exception as exc:  # classified, never turned into a verdict
            reason, retryable = classify(exc)
            detail = f"{type(exc).__name__}: {str(exc)[:300]}"
            attempts.append({"n": n, "reason": reason, "ms": int((_clock() - t0) * 1000), "waited_ms": 0})
            if not retryable or n == max_tries:
                break
            wait = _random.uniform(0, min(2.0, 0.25 * 2 ** (n - 1)))
            if budget_s - (_clock() - start) - wait < MIN_ATTEMPT_S + CONNECT_TIMEOUT_S + 0.5:
                break
            attempts[-1]["waited_ms"] = int(wait * 1000)
            _sleep(wait)
            continue
        ms = int((_clock() - t0) * 1000)
        if checked.verdict == "SKIPPED":
            # The guardrail answered, but no Automated Reasoning check ran. That is not a proof.
            attempts.append({"n": n, "reason": "not_run", "ms": ms, "waited_ms": 0})
            reason, retryable, detail = "not_run", False, "no Automated Reasoning findings in the response"
            break
        checked.attempts = [*attempts, {"n": n, "reason": "ok", "ms": ms, "waited_ms": 0}]
        return checked
    raise ProofUnavailable(reason, retryable, detail, attempts, int((_clock() - start) * 1000))


class FaultyClient:
    """A bedrock-runtime stand-in that fails the way AWS fails, for tests, evals and the simulator.

    It raises real botocore exception objects with the error shape ApplyGuardrail returns, so the
    code under test cannot tell them from the real thing. Production code never builds one; only
    tests, evals and the /api/demo endpoints pass one in.
    """

    SHAPES: ClassVar[dict[str, tuple[str, int, str]]] = {
        "throttle": ("ThrottlingException", 429, "Rate exceeded"),
        "quota": ("ServiceQuotaExceededException", 400, "Your request exceeds the service quota"),
        "unavailable": ("ServiceUnavailableException", 503, "The service isn't currently available"),
        "denied": ("AccessDeniedException", 403, "Not authorized to perform bedrock:ApplyGuardrail"),
        "misconfigured": ("ResourceNotFoundException", 404, "The specified guardrail was not found"),
    }

    def __init__(self, inner=None, mode: str = "none", fail_first: int | None = None,
                 slow_s: float = 0.0, sleep=None) -> None:
        self.inner = inner
        self.mode = mode
        self.fail_first = fail_first
        self.slow_s = slow_s
        self.calls = 0
        self._sleep = sleep or time.sleep

    def error(self, mode: str) -> Exception:
        from botocore.exceptions import ClientError, ReadTimeoutError

        if mode == "timeout":
            return ReadTimeoutError(endpoint_url="https://bedrock-runtime.us-east-1.amazonaws.com")
        code, status, msg = self.SHAPES[mode]
        return ClientError({"Error": {"Code": code, "Message": f"{msg} (simulated)"},
                            "ResponseMetadata": {"HTTPStatusCode": status, "RequestId": "simulated"}},
                           "ApplyGuardrail")

    def apply_guardrail(self, **kwargs):
        self.calls += 1
        mode = self.mode
        if mode == "burst":
            mode = "throttle" if self.calls <= (self.fail_first or 1) else "none"
        elif self.fail_first is not None and self.calls > self.fail_first:
            mode = "none"
        if mode == "slow":
            self._sleep(self.slow_s)
            mode = "none"
        if mode != "none":
            raise self.error(mode)
        if self.inner is None:
            raise RuntimeError("FaultyClient has no real client for a healthy call")
        return self.inner.apply_guardrail(**kwargs)
