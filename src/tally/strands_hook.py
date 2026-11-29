"""prove_answer as a Strands hook: one line, and every answer your agent gives is proved.

    from tally.strands_hook import ProveAnswers
    agent = Agent(tools=[...], hooks=[ProveAnswers()])

No prompt changes, no tool call for the model to remember to make. After each invocation the hook
takes the question the user asked and the answer the agent produced, proves the answer against the
guardrail, and records the verdict in `hook.proofs` (and in the invocation state, on Strands
versions whose event carries it). Your code decides what to do with INVALID: show the rule, ask
again, refuse to send. The hook never alters the answer itself, because a hook that silently
rewrote what the model said would be the thing this project exists to prevent.

**When the proof cannot run**, the hook calls `on_held(question, answer, exc)`. The default raises
`ProofHeld`, so an answer whose proof could not run cannot be sent by accident; pass your own
`on_held` to queue it, or to tell the user it is saved. Before the Well-Architected review this
case raised whatever botocore raised, which ended the agent's turn with an AWS traceback.

**Strands 1.18** reduced `AfterInvocationEvent` to a single field, `agent`, with no `result` and no
`invocation_state`. The hook read both, so it raised for every caller on 1.18; the review's F07
(unpinned dependencies) is how that happens. It now reads the answer from `event.result` when the
event has one and from the agent's messages otherwise, taking the last assistant message only if it
comes after the last user message: the event also fires after a failed turn, when the last
assistant text belongs to an earlier one.

The Day agent in Tally uses the tool form instead, so the model can act on the verdict mid-turn
(rewrite, ask for the missing fact). The hook form is for agents you do not control the prompt of.
"""

from __future__ import annotations

from collections.abc import Callable

from strands.hooks import AfterInvocationEvent, HookProvider, HookRegistry

from tally import prove


class ProofHeld(RuntimeError):
    """The answer's proof could not run. Do not send the answer; hold it, or say it is saved."""

    def __init__(self, question: str, answer: str, exc: prove.ProofUnavailable) -> None:
        super().__init__(f"proof held ({exc.reason}): the answer was not sent")
        self.question, self.answer, self.reason = question, answer, exc.reason


def _raise_held(question: str, answer: str, exc: prove.ProofUnavailable) -> None:
    raise ProofHeld(question, answer, exc)


class ProveAnswers(HookProvider):
    def __init__(self, on_invalid: Callable[[str, str, prove.Checked], None] | None = None,
                 on_held: Callable[[str, str, prove.ProofUnavailable], None] | None = None,
                 facts: str = "", cfg: dict | None = None, client=None) -> None:
        self.on_invalid = on_invalid
        self.on_held = on_held or _raise_held
        self.facts = facts
        self.cfg = cfg
        self.client = client
        self.proofs: list[dict] = []

    def register_hooks(self, registry: HookRegistry, **kwargs) -> None:
        registry.add_callback(AfterInvocationEvent, self.after_invocation)

    def after_invocation(self, event: AfterInvocationEvent) -> None:
        question, answer = _turn(event)
        if not question or not answer:
            return
        try:
            checked = prove.prove_within_budget(question, answer, self.facts, cfg=self.cfg, client=self.client)
        except prove.ProofUnavailable as exc:
            record = {"question": question, "answer": answer, "verdict": "HELD", "reason": exc.reason,
                      "attempts": exc.attempts}
            self._keep(event, record)
            self.on_held(question, answer, exc)
            return
        record = {"question": question, "answer": answer, "verdict": checked.verdict,
                  "rules": checked.rules, "missing_facts": checked.missing_facts,
                  "latency_ms": checked.latency_ms}
        self._keep(event, record)
        if checked.verdict in ("INVALID", "IMPOSSIBLE") and self.on_invalid:
            self.on_invalid(question, answer, checked)

    def _keep(self, event, record: dict) -> None:
        self.proofs.append(record)
        state = getattr(event, "invocation_state", None)
        if isinstance(state, dict):
            state["proof"] = record


def _text(message: dict) -> str:
    return " ".join(b.get("text", "") for b in message.get("content", []) or []
                    if isinstance(b, dict) and b.get("text")).strip()


def _turn(event) -> tuple[str, str]:
    """The last question and the answer to it, on any Strands 1.x event shape."""
    messages = list(getattr(event.agent, "messages", None) or [])
    last_user = max((i for i, m in enumerate(messages) if m.get("role") == "user"), default=None)
    if last_user is None:
        return "", ""
    question = _text(messages[last_user])
    result = getattr(event, "result", None)
    if result is not None:
        return question, str(result).strip()
    after = [m for m in messages[last_user + 1:] if m.get("role") == "assistant" and _text(m)]
    return question, (_text(after[-1]) if after else "")


def _last_user_text(agent) -> str:
    """Kept for callers of the October API."""
    for m in reversed(getattr(agent, "messages", []) or []):
        if m.get("role") == "user":
            return _text(m)
    return ""
