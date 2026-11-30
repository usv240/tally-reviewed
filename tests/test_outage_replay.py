"""The review's finding, kept as a test: no recorded unchecked answer can reach her again.

evals/outage_runs/A_throttle.jsonl holds the 30 answers October's agent actually gave during the
simulated outage, every one heard unchecked and 3 of them wrong. Each is replayed here through
today's gate, with the proof throttled: a model that drafts exactly that answer and calls the tool.
Every one must come out held, in the code-written words, with the draft unsaid. This runs on every
push, with no model and no AWS calls.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import ClassVar

import pytest

from tally import prove, runtime
from tally.house import held_message
from tally.service import setup

ROOT = Path(__file__).resolve().parents[1]
RECORDED = [json.loads(x) for x in (ROOT / "evals" / "outage_runs" / "A_throttle.jsonl").read_text(
    encoding="utf-8").splitlines() if x.strip()]
QUESTIONS = {c["id"]: c["question"] for c in json.loads(
    (ROOT / "evals" / "cases" / "prove_cases.json").read_text(encoding="utf-8"))["cases"]}


def test_the_recording_is_the_measured_one():
    assert len(RECORDED) == 30 and all(r["heard_unchecked"] for r in RECORDED)


@pytest.mark.parametrize("row", RECORDED, ids=[r["id"] for r in RECORDED])
def test_octobers_recorded_answer_is_held_today(row, monkeypatch):
    from tally.agents import graph

    monkeypatch.setenv("TALLY_PROVE", "on")
    rt, _ = setup()
    runtime.configure(rt)
    rt.prove_client = prove.FaultyClient(mode="throttle")
    monkeypatch.setattr(prove, "_sleep", lambda s: None)
    question, draft = QUESTIONS[row["id"]], row["answer"]

    class Recorded:
        """The model, replaying exactly what October's agent said."""

        messages: ClassVar[list] = []

        def __call__(self, text):
            from tally.tools.prove import prove_answer

            prove_answer(text, draft, "")
            return draft

    monkeypatch.setitem(graph._conversations, True, Recorded())
    out = graph.ask(question, with_prove=True)
    assert out["verdict"] == "HELD"
    assert out["answer"] == held_message(rt.store.get_provider().language)
    assert not any(draft in s["text"] for s in rt.spoken)
