"""The hook form: an agent with no prompt changes gets every answer proved.

Built the way Strands 1.18 builds the event: `AfterInvocationEvent(agent=...)`, nothing else. The
October version of these tests passed `result=` and `invocation_state=`, which 1.18 no longer
accepts, and the hook read both, so it raised for every caller.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from strands.hooks import AfterInvocationEvent, HookRegistry

from tally import prove
from tally.strands_hook import ProofHeld, ProveAnswers

CFG = {"guardrail_id": "g", "guardrail_version": "1"}


class FakeAgent:
    def __init__(self, *turns):
        self.messages = []
        for role, text in turns:
            self.messages.append({"role": role, "content": [{"text": text}]})


def fire(hook, agent):
    reg = HookRegistry()
    hook.register_hooks(reg)
    reg.invoke_callbacks(AfterInvocationEvent(agent=agent))


def test_the_hook_proves_the_answer_and_records_it(monkeypatch):
    monkeypatch.setattr(prove, "prove", lambda q, a, f="", cfg=None, client=None:
                        prove.Checked(verdict="INVALID", rules=["Yogurt must be under 12 g"], latency_ms=5))
    flagged = []
    hook = ProveAnswers(on_invalid=lambda q, a, c: flagged.append((q, a, c.verdict)), cfg=CFG)
    fire(hook, FakeAgent(("user", "Can I serve this yogurt?"), ("assistant", "Yes, 17 g is under 23 g.")))
    assert hook.proofs[0]["verdict"] == "INVALID" and hook.proofs[0]["rules"] == ["Yogurt must be under 12 g"]
    assert flagged == [("Can I serve this yogurt?", "Yes, 17 g is under 23 g.", "INVALID")]


def test_the_hook_stays_quiet_without_a_question(monkeypatch):
    monkeypatch.setattr(prove, "prove", lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not run")))
    hook = ProveAnswers(cfg=CFG)
    fire(hook, SimpleNamespace(messages=[]))
    assert hook.proofs == []


def test_the_hook_ignores_an_answer_from_an_earlier_turn(monkeypatch):
    """After a failed turn the last assistant text belongs to the previous question."""
    monkeypatch.setattr(prove, "prove", lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not run")))
    hook = ProveAnswers(cfg=CFG)
    fire(hook, FakeAgent(("user", "First?"), ("assistant", "First answer."), ("user", "Second?")))
    assert hook.proofs == []


def test_on_held_raises_by_default(monkeypatch):
    monkeypatch.setattr(prove, "_sleep", lambda s: None)
    hook = ProveAnswers(cfg=CFG, client=prove.FaultyClient(mode="throttle"))
    with pytest.raises(ProofHeld):
        fire(hook, FakeAgent(("user", "Can I serve this yogurt?"), ("assistant", "Yes.")))
    assert hook.proofs[0]["verdict"] == "HELD" and hook.proofs[0]["reason"] == "throttled"


def test_on_held_can_queue_instead(monkeypatch):
    monkeypatch.setattr(prove, "_sleep", lambda s: None)
    queued = []
    hook = ProveAnswers(cfg=CFG, client=prove.FaultyClient(mode="denied"),
                        on_held=lambda q, a, exc: queued.append((q, exc.reason)))
    fire(hook, FakeAgent(("user", "Is juice creditable?"), ("assistant", "Yes.")))
    assert queued == [("Is juice creditable?", "denied")]
