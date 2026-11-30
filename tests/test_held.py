"""Held, not skipped: the Well-Architected fix (review/before, F04 and F05), tested with no AWS.

Every failure here is a real botocore exception object built by prove.FaultyClient, so the code
under test cannot tell it from AWS. Time is a fake clock, so the budget tests take milliseconds.
"""

from __future__ import annotations

import importlib.util
import json
import threading
from pathlib import Path
from typing import ClassVar

import pytest
from fastapi.testclient import TestClient

from tally import keys, limits, prove, runtime
from tally.service import setup

ROOT = Path(__file__).resolve().parents[1]
Q = "Can I serve yogurt with 17 g of added sugars per 6 oz as the meat alternate at snack?"
DRAFT = "Yes, 17 grams is under the 23 gram limit."
CFG = {"guardrail_id": "g", "guardrail_version": "1"}


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(prove, "_clock", c)
    monkeypatch.setattr(prove, "_sleep", c.sleep)
    return c


@pytest.fixture
def rt(monkeypatch):
    monkeypatch.setenv("TALLY_PROVE", "on")
    r, _ = setup()
    runtime.configure(r)
    return r


class Healthy:
    """The real client's healthy answer, for a FaultyClient to fall through to."""

    def apply_guardrail(self, **kw):
        return {}


def healthy(verdict="VALID"):
    def _prove(question, answer, facts="", client=None, cfg=None):
        if isinstance(client, prove.FaultyClient):
            client.apply_guardrail()  # raises if the fault says so
        return prove.Checked(verdict=verdict, rules=["Yogurt: no more than 12 g added sugars per 6 oz"])
    return _prove


# --- classification, one layer, the cap and the budget ---------------------------------------

@pytest.mark.parametrize("mode,reason,retryable", [
    ("throttle", "throttled", True), ("quota", "quota", True), ("unavailable", "unavailable", True),
    ("timeout", "timeout", True), ("denied", "denied", False), ("misconfigured", "misconfigured", False),
])
def test_each_error_maps_to_its_reason(mode, reason, retryable):
    assert prove.classify(prove.FaultyClient().error(mode)) == (reason, retryable)
    assert prove.classify(RuntimeError("anything else")) == ("unknown", False)


def test_one_retry_layer():
    """botocore's own retries are off; prove_within_budget is the only layer (review REL05-BP03)."""
    prove._clients.clear()
    c = prove.client_for(9)
    assert c.meta.config.retries["total_max_attempts"] == 1
    assert c.meta.config.retries["mode"] == "standard"
    assert c.meta.config.read_timeout == 9 and c.meta.config.connect_timeout == prove.CONNECT_TIMEOUT_S


def test_attempts_capped(clock, monkeypatch):
    monkeypatch.setattr(prove, "prove", healthy())
    fc = prove.FaultyClient(mode="throttle")
    with pytest.raises(prove.ProofUnavailable) as e:
        prove.prove_within_budget(Q, DRAFT, cfg=CFG, client=fc)
    assert fc.calls == prove.MAX_TRIES == 3
    assert e.value.reason == "throttled" and len(e.value.attempts) == 3
    assert clock.t < 4, "a throttled check holds in seconds, not at the end of the budget"


def test_budget_is_enforced(clock, monkeypatch):
    """Every call hangs until its read timeout. The connect plus read time of every attempt is
    computed from what is left, so the total never passes the budget."""
    seen = []

    class Hangs:
        def __init__(self, read):
            self.read = read

        def apply_guardrail(self, **kw):
            seen.append(self.read)
            clock.t += prove.CONNECT_TIMEOUT_S + self.read
            raise prove.FaultyClient().error("timeout")

    monkeypatch.setattr(prove, "client_for", lambda read_s: Hangs(read_s))
    monkeypatch.setattr(prove, "prove", lambda q, a, f="", client=None, cfg=None: client.apply_guardrail())
    with pytest.raises(prove.ProofUnavailable) as e:
        prove.prove_within_budget(Q, DRAFT, cfg=CFG)
    assert clock.t <= prove.BUDGET_S
    assert seen[0] == prove.READ_TIMEOUT_CAP_S and e.value.reason == "timeout"


def test_slow_healthy_check_is_not_held(clock, monkeypatch):
    """October's slowest real check took 10.2 s. It must come back as a verdict, not a hold."""
    def slow(q, a, f="", client=None, cfg=None):
        clock.t += 10.2
        return prove.Checked(verdict="VALID")
    monkeypatch.setattr(prove, "prove", slow)
    assert prove.prove_within_budget(Q, DRAFT, cfg=CFG).verdict == "VALID"


def test_brief_throttle_is_invisible(clock, monkeypatch):
    monkeypatch.setattr(prove, "prove", healthy())
    fc = prove.FaultyClient(Healthy(), mode="burst", fail_first=1)
    out = prove.prove_within_budget(Q, DRAFT, cfg=CFG, client=fc)
    assert out.verdict == "VALID" and fc.calls == 2
    assert [a["reason"] for a in out.attempts] == ["throttled", "ok"]


def test_denied_does_not_retry(clock, monkeypatch):
    monkeypatch.setattr(prove, "prove", healthy())
    fc = prove.FaultyClient(mode="denied")
    with pytest.raises(prove.ProofUnavailable) as e:
        prove.prove_within_budget(Q, DRAFT, cfg=CFG, client=fc)
    assert fc.calls == 1 and e.value.reason == "denied" and not e.value.retryable


def test_a_response_with_no_checks_is_not_a_proof(clock, monkeypatch):
    monkeypatch.setattr(prove, "prove", lambda *a, **k: prove.Checked(verdict="SKIPPED"))
    with pytest.raises(prove.ProofUnavailable) as e:
        prove.prove_within_budget(Q, DRAFT, cfg=CFG)
    assert e.value.reason == "not_run"


def test_healthy_path_unchanged(monkeypatch):
    """With AWS healthy, the budgeted call returns exactly what prove() returns."""
    response = {"usage": {"automatedReasoningPolicyUnits": 2}, "assessments": [{"automatedReasoningPolicy": {
        "findings": [{"invalid": {"translation": {
            "premises": [{"naturalLanguage": "yogurt added sugars is 17"}],
            "claims": [{"naturalLanguage": "yogurt is creditable"}]},
            "contradictingRules": [{"identifier": "R_Y3", "policyVersionArn": "arn:p:1"}]}}]}}]}

    class Fake:
        def apply_guardrail(self, **kw):
            return response
    a = prove.prove(Q, DRAFT, client=Fake(), cfg=CFG)
    b = prove.prove_within_budget(Q, DRAFT, cfg=CFG, client=Fake())
    assert (a.verdict, a.rules, a.missing_facts) == (b.verdict, b.rules, b.missing_facts)


# --- the tool, the gate and the recheck --------------------------------------------------------

def test_held_does_not_use_an_attempt(rt, clock, monkeypatch):
    from tally.tools.prove import MAX_ATTEMPTS, prove_answer

    monkeypatch.setattr(prove, "prove", healthy("INVALID"))
    rt.prove_client = prove.FaultyClient(mode="throttle")
    assert prove_answer(Q, DRAFT)["verdict"] == "HELD"
    rt.prove_client = None
    rt.turn += 1
    out = prove_answer(Q, DRAFT)
    assert out["verdict"] == "INVALID" and out["attempt"] == 1 and out["attempts_left"] == MAX_ATTEMPTS - 1


def test_held_twice_in_a_turn_calls_aws_once(rt, clock, monkeypatch):
    from tally.tools.prove import prove_answer

    monkeypatch.setattr(prove, "prove", healthy())
    fc = prove.FaultyClient(mode="throttle")
    rt.prove_client = fc
    first, second = prove_answer(Q, DRAFT), prove_answer(Q, DRAFT)
    assert first["held_id"] == second["held_id"] and fc.calls == 3


class ObstinateAgent:
    """A model that calls the tool, ignores its next_step, and answers with a limit anyway."""

    messages: ClassVar[list] = []

    def __call__(self, text):
        from tally.tools.prove import prove_answer

        prove_answer(text, DRAFT, "The meal is a snack.")
        return DRAFT


def test_gate_replaces_the_draft(rt, clock, monkeypatch):
    from tally.agents import graph

    monkeypatch.setattr(prove, "prove", healthy())
    rt.prove_client = prove.FaultyClient(mode="throttle")
    monkeypatch.setitem(graph._conversations, True, ObstinateAgent())
    out = graph.ask(Q, with_prove=True)
    assert out["verdict"] == "HELD" and "saved your question" in out["answer"]
    assert "23" not in out["answer"]
    assert not any("23 gram" in s["text"] for s in rt.spoken)


def test_recheck_on_next_request_delivers_once(monkeypatch, clock):
    from tally.service import DemoService
    from tally.tools.prove import prove_answer

    monkeypatch.setenv("TALLY_PROVE", "on")
    monkeypatch.setattr(prove, "prove", healthy())
    svc = DemoService()
    runtime.configure(svc.rt)
    svc.rt.prove_client = prove.FaultyClient(mode="throttle")
    held_id = prove_answer(Q, DRAFT)["held_id"]
    svc.rt.prove_client = None
    svc.recheck_held()
    h = svc.rt.store.held[held_id]
    assert h.status == "answered" and DRAFT in h.delivered
    spoken = [s["text"] for s in svc.rt.spoken if "Earlier you asked" in s["text"]]
    assert len(spoken) == 1
    assert svc.recheck_held() == []


def test_recheck_calls_the_solver_outside_the_lock(monkeypatch, clock):
    from tally.service import DemoService
    from tally.tools.prove import prove_answer

    monkeypatch.setenv("TALLY_PROVE", "on")
    svc = DemoService()
    runtime.configure(svc.rt)
    monkeypatch.setattr(prove, "prove", healthy())
    svc.rt.prove_client = prove.FaultyClient(mode="throttle")
    prove_answer(Q, DRAFT)
    free = []

    def probe(q, a, f="", client=None, cfg=None):
        # An RLock is re-entrant for its owner, so ask from another thread, as another request would.
        def other():
            ok = svc.lock.acquire(timeout=0.5)
            if ok:
                svc.lock.release()
            free.append(ok)
        t = threading.Thread(target=other)
        t.start()
        t.join()
        return prove.Checked(verdict="VALID")
    svc.rt.prove_client = None
    monkeypatch.setattr(prove, "prove", probe)
    svc.recheck_held()
    assert free == [True], "another request could take the lock while the solver was being called"


def test_state_poll_never_rechecks(monkeypatch, clock):
    from tally import api
    from tally.tools.prove import prove_answer

    monkeypatch.setenv("TALLY_PROVE", "on")
    runtime.configure(api.service.rt)
    monkeypatch.setattr(prove, "prove", healthy())
    api.service.rt.prove_client = prove.FaultyClient(mode="throttle")
    held_id = prove_answer(Q, DRAFT)["held_id"]
    monkeypatch.setattr(prove, "prove", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no recheck")))
    c = TestClient(api.app)
    assert c.get("/api/state").status_code == 200
    assert c.get(f"/api/held/{held_id}").json()["status"] == "held"
    assert c.get("/api/health").json()["proof"]["held_outstanding"] >= 1
    api.service.rt.prove_client = None


def test_digest_lists_still_held(rt, clock, monkeypatch):
    from tally.tools.nightly import build_digest
    from tally.tools.prove import prove_answer

    monkeypatch.setattr(prove, "prove", healthy())
    rt.prove_client = prove.FaultyClient(mode="throttle")
    prove_answer(Q, DRAFT)
    out = build_digest()
    assert out["held"] and "Still saved for checking" in out["spoken"]


# --- metrics --------------------------------------------------------------------------------

def test_held_emits_an_emf_metric(rt, clock, monkeypatch, capsys):
    from tally.tools.prove import prove_answer

    monkeypatch.setattr(prove, "prove", healthy())
    rt.prove_client = prove.FaultyClient(mode="throttle")
    prove_answer(Q, DRAFT)
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines() if x.startswith('{"_aws"')]
    held = [x for x in lines if "ProofHeld" in x]
    assert held and held[0]["source"] == "live" and held[0]["reason"] == "throttled"
    spec = held[0]["_aws"]["CloudWatchMetrics"][0]
    assert spec["Namespace"] == "Tally/Proof" and ["source"] in spec["Dimensions"]


# --- the HTTP contract ----------------------------------------------------------------------

def test_api_prove_returns_503_and_poll(monkeypatch, clock):
    from tally import api

    monkeypatch.setenv("TALLY_PROVE", "on")
    monkeypatch.setattr(prove, "prove", healthy())
    api.service.rt.prove_client = prove.FaultyClient(mode="unavailable")
    limits.bucket._state.clear()
    r = TestClient(api.app).post("/api/prove", json={"question": Q, "answer": DRAFT, "simulate": "none"})
    api.service.rt.prove_client = None
    assert r.status_code == 503 and r.headers["retry-after"] == "10"
    assert r.json()["verdict"] == "HELD" and r.json()["poll"].startswith("/api/held/")


def test_prove_ignores_fault_fields(monkeypatch, clock):
    from tally import api

    monkeypatch.setenv("TALLY_PROVE", "on")
    monkeypatch.setattr(prove, "prove", healthy())
    limits.bucket._state.clear()
    r = TestClient(api.app).post("/api/prove", json={"question": Q, "answer": DRAFT, "fault": "throttle",
                                                     "simulate": "throttle"})
    assert r.status_code == 200 and r.json()["verdict"] == "VALID"


def test_lambda_returns_503_with_retry_after(monkeypatch, clock):
    monkeypatch.setenv("GUARDRAIL_ID", "g")
    monkeypatch.setenv("GUARDRAIL_VERSION", "1")
    spec = importlib.util.spec_from_file_location("prove_lambda", ROOT / "lambda" / "handler.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(prove, "prove", lambda *a, **k: (_ for _ in ()).throw(prove.FaultyClient().error("throttle")))
    out = mod.handler({"body": json.dumps({"question": Q, "answer": DRAFT})}, None)
    assert out["statusCode"] == 503 and out["headers"]["retry-after"] == "10"
    assert json.loads(out["body"])["verdict"] == "HELD"


def test_rate_limit_uses_forwarded_ip(monkeypatch, clock):
    from tally import api

    monkeypatch.setattr(prove, "prove", healthy())
    limits.bucket._state.clear()
    c = TestClient(api.app)
    body = {"question": Q, "answer": DRAFT, "fault": "none"}
    a = [c.post("/api/demo/outage", json=body, headers={"x-forwarded-for": "9.9.9.9, 1.1.1.1"}).status_code
         for _ in range(limits.PER_MINUTE + 1)]
    b = c.post("/api/demo/outage", json=body, headers={"x-forwarded-for": "2.2.2.2"}).status_code
    assert a[:limits.PER_MINUTE] == [200] * limits.PER_MINUTE and a[-1] == 429 and b == 200


def test_reads_are_not_limited(monkeypatch):
    from tally import api

    limits.bucket._state.clear()
    c = TestClient(api.app)
    codes = {c.get("/api/health", headers={"x-forwarded-for": "3.3.3.3"}).status_code for _ in range(30)}
    assert codes == {200}


def test_startup_fails_without_secrets(monkeypatch):
    monkeypatch.setenv("TALLY_ENV", "production")
    monkeypatch.delenv("TALLY_KEY_SECRET", raising=False)
    monkeypatch.delenv("TALLY_SANDBOX_KEY", raising=False)
    with pytest.raises(RuntimeError, match="refusing to start"):
        keys.require_secrets()
    monkeypatch.setenv("TALLY_KEY_SECRET", "x" * 32)
    monkeypatch.setenv("TALLY_SANDBOX_KEY", "y" * 32)
    keys.require_secrets()


def test_no_secret_has_a_default():
    src = (ROOT / "src" / "tally" / "keys.py").read_text() + (ROOT / "src" / "tally" / "api.py").read_text()
    assert "tally-sandbox-key-signing-2026" not in src and '"tally-sandbox-2026"' not in src


# --- the outage simulator -------------------------------------------------------------------

def test_demo_holds_are_isolated(monkeypatch, clock, capsys):
    from tally import api, demo

    monkeypatch.setattr(prove, "prove", healthy())
    monkeypatch.setattr(prove, "client_for", lambda s: object())
    before = dict(api.service.rt.store.held)
    out = demo.run(Q, DRAFT, "The meal is a snack.", "throttle")
    assert out["october"]["verdict"] == "SKIPPED" and out["october"]["she_hears"] == DRAFT
    assert out["reviewed"]["verdict"] == "HELD" and "saved your question" in out["reviewed"]["she_hears"]
    assert api.service.rt.store.held == before, "a simulated hold never enters the live store"
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines() if x.startswith('{"_aws"')]
    assert lines and all(x["source"] == "demo" for x in lines)
    rec = demo.recover(out["reviewed"]["held_token"])
    assert rec["verdict"] == "VALID" and DRAFT in rec["she_hears"]


def test_demo_token_cannot_be_forged():
    from tally import demo

    with pytest.raises(ValueError):
        demo.recover("e30.deadbeef")


# --- a plate that cannot be read (F05) ------------------------------------------------------

@pytest.fixture
def unreadable(monkeypatch):
    from tally.tools import day

    def fail(*a, **k):
        raise prove.FaultyClient().error("throttle")
    monkeypatch.setattr(day, "read_plate", fail)
    return day


def test_bedrock_error_on_plate_is_not_500(rt, unreadable):
    from tally import api

    runtime.configure(api.service.rt)
    photo = next((ROOT / "data" / "plates").glob("*.jpg"))
    r = TestClient(api.app).post("/api/meals", files={"photo": (photo.name, photo.read_bytes(), "image/jpeg")},
                                 data={"meal_type": "breakfast"})
    assert r.status_code == 202 and r.json()["status"] == "pending_read"


def test_pending_meal_still_runs_the_allergy_check(rt, unreadable):
    out = unreadable.log_plate("plate.jpg", "breakfast")
    assert out["status"] == "pending_read"
    peanut = next(c for c in rt.store.list_children() if "peanut" in c.allergies)
    rt.store.get_meal(out["meal_id"]).children_served = [peanut.id]
    done = unreadable.answer_open_question(out["question_id"], "porridge with peanut butter and milk")
    assert peanut.id in done["meal"]["allergy_conflicts"]
    assert any(e["kind"] == "allergy_alert" for e in rt.trace)
    assert rt.store.get_meal(out["meal_id"]).status == "recorded"


def test_named_foods_use_her_vocabulary():
    from tally.tools.day import foods_named

    items, _ = foods_named("the usual crackers and apple", {"the usual crackers": "whole grain crackers"})
    assert {i.component.value for i in items} >= {"grain", "fruit"}


def test_receipt_unfiled_emits_metric(monkeypatch, capsys):
    """The sixth alarm F04 names, ledger filed False, needs a metric outside memory."""
    from datetime import datetime

    from tally import ledger
    from tally.models import Proof

    class Broken:
        def put_object(self, **kw):
            raise OSError("bucket unreachable")
    monkeypatch.setenv("TALLY_LEDGER_BUCKET", "b")
    monkeypatch.setattr(ledger, "_s3", lambda: Broken())
    p = Proof(id="proof-1", provider_id="p", at=datetime(2026, 11, 29), question=Q, answer=DRAFT, verdict="VALID")
    assert ledger.file(p, "p")["filed"] is False
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines() if x.startswith('{"_aws"')]
    assert any("ReceiptUnfiled" in x for x in lines)


def test_a_failed_model_call_holds_instead_of_500(rt, monkeypatch):
    """F05: when the drafting model fails, the question is held with no draft, never an HTTP 500."""
    from tally.agents import graph

    class Down:
        messages: ClassVar[list] = []

        def __call__(self, text):
            raise prove.FaultyClient().error("unavailable")

    class Up(ObstinateAgent):
        def __call__(self, text):
            return "Fine."

    monkeypatch.setitem(graph._conversations, True, Down())
    out = graph.ask(Q, with_prove=True)
    assert out["verdict"] == "HELD" and out["held_reason"] == "model_unavailable"
    assert "saved your question" in out["answer"]
    monkeypatch.setitem(graph._conversations, True, Up())
    graph.ask("Who is here today?", with_prove=True)
    assert any("ask me that one again" in s["text"] for s in rt.spoken)


def test_model_clients_have_explicit_timeouts():
    from tally.agents import models

    c = models.client_config()
    assert c.read_timeout == models.MODEL_READ_TIMEOUT_S and c.connect_timeout == models.MODEL_CONNECT_TIMEOUT_S
    assert c.retries["mode"] == "standard" and c.retries["total_max_attempts"] == models.MODEL_MAX_ATTEMPTS


def test_review_diff_of_a_run_against_itself_is_empty():
    from evals.review_diff import BEFORE, diff

    out = diff(BEFORE, BEFORE)
    assert out["compared"] == 261 and out["changes"] == []


# --- the circuit breaker ----------------------------------------------------------------------

def test_breaker_holds_at_once_after_three_unavailable_checks(clock, monkeypatch):
    calls = []

    def throttled(question, answer, facts="", client=None, cfg=None):
        calls.append(1)
        raise prove.FaultyClient().error("throttle")

    monkeypatch.setattr(prove, "prove", throttled)
    monkeypatch.setattr(prove, "client_for", lambda s: None)
    cfg = {"guardrail_id": "g", "guardrail_version": "1"}
    for _ in range(3):
        with pytest.raises(prove.ProofUnavailable):
            prove.prove_within_budget(Q, DRAFT, cfg=cfg)
    spent = len(calls)
    with pytest.raises(prove.ProofUnavailable) as exc:
        prove.prove_within_budget(Q, DRAFT, cfg=cfg)
    assert exc.value.reason == "circuit_open" and len(calls) == spent
    assert prove.breaker.state()["open"]


def test_breaker_lets_one_check_through_after_cooldown_and_closes(clock, monkeypatch):
    cfg = {"guardrail_id": "g", "guardrail_version": "1"}
    for _ in range(3):
        prove.breaker.record(False, retryable=True)
    assert not prove.breaker.allow()
    clock.sleep(prove.Breaker.COOLDOWN_S)
    monkeypatch.setattr(prove, "prove", healthy())
    monkeypatch.setattr(prove, "client_for", lambda s: None)
    assert prove.prove_within_budget(Q, DRAFT, cfg=cfg).verdict == "VALID"
    assert prove.breaker.state() == {"open": False, "consecutive_unavailable": 0}


def test_denied_does_not_open_the_breaker():
    for _ in range(5):
        prove.breaker.record(False, retryable=False)
    assert prove.breaker.allow()


def test_breaker_never_touches_an_injected_client(clock, monkeypatch):
    for _ in range(3):
        prove.breaker.record(False, retryable=True)
    monkeypatch.setattr(prove, "prove", healthy())
    cfg = {"guardrail_id": "g", "guardrail_version": "1"}
    client = prove.FaultyClient(inner=Healthy())
    assert prove.prove_within_budget(Q, DRAFT, cfg=cfg, client=client).verdict == "VALID"


# --- held questions survive a restart ---------------------------------------------------------

class FakeS3:
    def __init__(self):
        self.objects = {}

    def put_object(self, Bucket, Key, Body, **kw):
        assert kw["ObjectLockMode"] == "COMPLIANCE"
        self.objects[Key] = Body

    def get_object(self, Bucket, Key):
        import io
        return {"Body": io.BytesIO(self.objects[Key])}

    def get_paginator(self, name):
        objects = self.objects

        class P:
            def paginate(self, Bucket, Prefix):
                return [{"Contents": [{"Key": k} for k in objects if k.startswith(Prefix)]}]
        return P()


def test_a_held_question_survives_a_restart(monkeypatch, clock):
    from tally import held_ledger, ledger
    from tally.service import DemoService
    from tally.tools.prove import prove_answer

    s3 = FakeS3()
    monkeypatch.setenv("TALLY_PROVE", "on")
    monkeypatch.setenv("TALLY_LEDGER_BUCKET", "ledger")
    monkeypatch.setattr(ledger, "_s3", lambda: s3)
    real_save = held_ledger.save
    monkeypatch.setattr(held_ledger, "save", lambda h, wait=False: real_save(h, wait=True))
    svc = DemoService()
    runtime.configure(svc.rt)
    svc.rt.prove_client = prove.FaultyClient(mode="throttle")
    held_id = prove_answer(Q, DRAFT)["held_id"]
    assert any(held_id in k for k in s3.objects)

    restarted = DemoService()  # a new container: empty memory, same ledger
    assert restarted.rt.store.held[held_id].draft == DRAFT
    assert restarted.rt.store.held[held_id].status == "held"


def test_the_simulator_never_writes_to_the_ledger(monkeypatch):
    from tally import ledger

    s3 = FakeS3()
    monkeypatch.setenv("TALLY_LEDGER_BUCKET", "ledger")
    monkeypatch.setattr(ledger, "_s3", lambda: s3)
    r, _ = setup()
    assert r.store.persist_held is False
