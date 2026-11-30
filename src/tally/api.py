"""FastAPI app: the provider app's backend and the public API.

Sponsors and child care software vendors can post a photograph and get back a compliant record, so
the useful part of Tally is available to systems that already hold a provider's data.

Run: uvicorn tally.api:app --port 8001
"""

from __future__ import annotations

import contextlib
import os
import tempfile
from pathlib import Path

from fastapi import Body, Depends, FastAPI, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from tally import demo, keys, observability, prove
from tally.limits import limited
from tally.service import service

# F02: no secret has a default any more. In production the app refuses to start without them.
keys.require_secrets()
SANDBOX_KEY = keys.sandbox_key()
ROOT = Path(__file__).resolve().parents[2]
WEB_DIR = ROOT / "web"
PLATES_DIR = ROOT / "data" / "plates"

app = FastAPI(
    title="Tally API",
    version="1.0.0",
    description=(
        "Tally is a hands-free agent for home child care providers. Photograph the plate, say who "
        "is here, and the meal record, the attendance, the ratio check, the parent notes and the "
        "monthly claim are done.\n\n"
        "Post a photograph to /api/meals and you get back the components, whether the meal is "
        "reimbursable, and the smallest change that would make it qualify. The rules are published "
        "at /api/rules so a sponsor can check them against the USDA tables.\n\n"
        "Demo data is synthetic. Rosa's Family Child Care and every child are fictional."
    ),
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])



@app.middleware("http")
async def revalidate_pages(request, call_next):
    """Pages, styles and scripts are revalidated on every visit, so a returning visitor never mixes
    a cached stylesheet with a new page. Without a Cache-Control header browsers guess a lifetime."""
    response = await call_next(request)
    path = request.url.path
    if path == "/" or path.endswith((".html", ".css", ".js")):
        response.headers["Cache-Control"] = "no-cache"
    return response


# Off unless an OTLP endpoint is configured. See tally/observability.py for why.
observability.setup()

def check_key(x_api_key: str | None) -> None:
    """Accept a key this deployment minted, or the standing sandbox key, or no key at all.

    Omitting the header still works, deliberately: a judge should not have to authenticate to read
    a demo. What a key adds is that the path is real. A minted key is signed rather than stored, so
    one that was not issued here fails, and the failure says which of those things went wrong.
    """
    if not x_api_key or (SANDBOX_KEY and x_api_key == SANDBOX_KEY):
        return
    if keys.valid(x_api_key):
        return
    raise HTTPException(status_code=401, detail={
        "error": "unknown api key",
        "reason": keys.why_invalid(x_api_key),
        "hint": "generate one at POST /api/keys, or omit the header entirely",
    })


@app.post("/api/keys", tags=["ops"])
def new_key() -> dict:
    """Issue a sandbox API key. Anyone may call this, and that is the point.

    The key is signed, not stored, and it expires in a day. It proves nothing about who is calling,
    because this is a sandbox over synthetic data that anybody can reset. It exists so the
    authentication path is something you can exercise rather than something this page claims.
    """
    issued = keys.mint()
    return {
        **issued,
        "header": "x-api-key",
        "try_it": "curl -H \"x-api-key: <key>\" <host>/api/rules",
        "note": "Sandbox key. Anyone can mint one, it expires in a day, and the data behind it is "
                "synthetic.",
    }

@app.get("/api/health", tags=["ops"])
def health() -> dict:
    s = service.state()
    held = service.rt.store.list_held("held") + service.rt.store.list_held("checking")
    return {"ok": True, "now": s["now"], "headline": s["headline"],
            "meals": s["counts"]["logged"], "steps_done": sum(1 for x in s["steps"] if x["done"]),
            "tracing": observability.status(),
            "proof": {"held_outstanding": len(held), "breaker": prove.breaker.state(),
                      "oldest_held": held[0].at.isoformat() if held else None}}

@app.get("/api/state", tags=["read"])
def get_state(x_api_key: str | None = Header(default=None)) -> dict:
    """Everything the provider app shows: headline, children, ratio, meals, questions, month."""
    check_key(x_api_key)
    return service.state()

@app.get("/api/rules", tags=["read"])
def get_rules(x_api_key: str | None = Header(default=None)) -> dict:
    """The exact meal pattern data and payment rates a verdict was decided under.

    Published so a sponsor can check them against the USDA tables rather than trusting the agent.
    """
    check_key(x_api_key)
    import json

    return {
        "cacfp": json.loads((ROOT / "rules" / "cacfp_rules.json").read_text(encoding="utf-8")),
        "rates": json.loads((ROOT / "rules" / "rates.json").read_text(encoding="utf-8")),
        "state_rules": json.loads((ROOT / "rules" / "state_rules.json").read_text(encoding="utf-8")),
    }

@app.get("/api/month", tags=["read"])
def get_month(x_api_key: str | None = Header(default=None)) -> dict:
    """The month's claim: lines, total, and what the unpaid meals would have been worth."""
    check_key(x_api_key)
    return service.month()

@app.get("/api/trace", tags=["read"])
def get_trace(since: int = Query(default=0), x_api_key: str | None = Header(default=None)) -> dict:
    """Agent trace events. Pass the previous `next` value to poll for new ones."""
    check_key(x_api_key)
    return service.trace(since)

@app.post("/api/meals", tags=["write"])
async def post_meal(photo: UploadFile = File(...), meal_type: str = Form(default=""),
                    age_groups: str = Form(default=""),
                    x_api_key: str | None = Header(default=None)) -> dict:
    """Read a photograph of a plate and return a compliant meal record.

    This is the endpoint worth integrating: send the picture, get the components, whether it is
    reimbursable, and the smallest fix if it is not. Bring your own photograph.

    A meal pattern is defined per age group, so a verdict needs to know who is eating. If nobody is
    signed in and you do not say, this assumes a mixed group of one to two and three to five year
    olds, which is the common case in a child care home, and says so in the flags.
    """
    check_key(x_api_key)
    suffix = Path(photo.filename or "plate.jpg").suffix or ".jpg"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(await photo.read())
        path = tmp.name
    try:
        from tally import runtime
        from tally.tools.day import log_plate

        runtime.configure(service.rt)
        groups = age_groups
        assumed = False
        if not groups.strip() and not service.rt.store.present_ids(service.rt.now().date()):
            groups, assumed = "1-2,3-5", True
        out = log_plate(path, meal_type, "", groups)
        if out.get("status") == "pending_read":
            # Bedrock could not read the photo. Not a 500: the meal is kept and she is asked what is
            # on the plate, so the allergy check still runs (review/before, F05).
            return JSONResponse(status_code=202, content=out)
        if assumed:
            out.setdefault("flags", []).append(
                "Nobody is signed in, so this was judged for a mixed group of one to two and three "
                "to five year olds. Pass age_groups to change that.")
            out["assumed_age_groups"] = ["1-2", "3-5"]
        return out
    finally:
        # The upload is a temp file. If the OS has already taken it, that is the outcome we wanted.
        with contextlib.suppress(OSError):
            os.unlink(path)

@app.post("/api/children/parse", tags=["onboarding"])
def parse_children_endpoint(body: dict = Body(...),
                            x_api_key: str | None = Header(default=None)) -> dict:
    """Read a pasted list of children and report what was understood, before anything is saved.

    Accepts whatever the provider already has: an enrolment form, a note on the fridge, the
    spreadsheet the sponsor sent. Birthdays in any of the shapes people write them, subsidy days,
    allergies. Lines it cannot read come back in `unreadable` rather than being dropped, because a
    child missing from the roster is a child whose allergy is never checked.

    Body: {"text": "Maya, born 3 March 2025, subsidised Mon-Fri", "state": "TX",
           "license_type": "licensed"}
    """
    check_key(x_api_key)
    from tally.onboarding import parse_children, ratio_preview

    parsed = parse_children(body.get("text") or "")
    preview = ratio_preview(parsed.children, body.get("state", "TX"),
                            body.get("license_type", "licensed"))
    return {
        "children": [c.model_dump(mode="json") for c in parsed.children],
        "unreadable": parsed.unreadable,
        "warnings": parsed.warnings,
        "ratio": preview,
    }

@app.get("/api/sponsor/month", tags=["read"])
def sponsor_month(month: str = Query(default=""),
                  x_api_key: str | None = Header(default=None)) -> dict:
    """Everything a sponsor needs to review a month, read only.

    Every meal with its photograph, the components that were identified, the verdict, and the rule
    version it was decided under. This is what makes a claim auditable a year later rather than a
    number a provider has to be trusted on.
    """
    check_key(x_api_key)
    return service.sponsor_month(month or None)

@app.post("/api/prove", tags=["write"], dependencies=[Depends(limited)])
def post_prove(body: dict = Body(...), x_api_key: str | None = Header(default=None)):
    """Prove an answer about the meal pattern against the regulation. The one tool, over HTTP.

    Send a question and a draft answer and get back VALID, INVALID with the rule it breaks,
    SATISFIABLE or AMBIGUOUS with the fact that would decide it, or UNVERIFIED when the question
    is outside 7 CFR 226.20. The check is a formal proof by Amazon Bedrock Automated Reasoning,
    not a second model's opinion. Use it in front of your own agent's rule answers.

    Body: {"question": "Can I serve ...?", "answer": "Yes, because ...", "facts": "the label says ..."}
    """
    check_key(x_api_key)
    question, answer = (body.get("question") or "").strip(), (body.get("answer") or "").strip()
    if not question or not answer:
        raise HTTPException(status_code=400, detail="question and answer are required")
    out = service.prove(question, answer, body.get("facts") or "", body.get("meal_id") or "")
    if out.get("verdict") == "HELD":
        # The proof could not run. Not a pass: HTTP 503 with Retry-After, and the held id to poll.
        return JSONResponse(status_code=503, headers={"Retry-After": "10"},
                            content={**out, "retry_after_s": 10, "poll": f"/api/held/{out['held_id']}"})
    return out


@app.get("/api/held/{held_id}", tags=["read"])
def get_held(held_id: str) -> dict:
    """A held question: still waiting, or what she was told once it was proved. Reading never rechecks."""
    try:
        return service.held(held_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="no such held question") from exc


@app.post("/api/held/{held_id}/recheck", tags=["write"], dependencies=[Depends(limited)])
def post_recheck(held_id: str) -> dict:
    """Try the proof for one held question again now, with the service lock released around it."""
    if held_id not in service.rt.store.held:
        raise HTTPException(status_code=404, detail="no such held question")
    service.recheck_held(held_id)
    return service.held(held_id)


REVIEW_DIR = ROOT / "review"
ACTED_ON = ("F04", "F05", "F02", "F01")


def _json(path: Path) -> dict | None:
    import json

    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _scores(report: Path) -> dict:
    """The pillar scores from the report's own scorecard table, which the JSON does not carry."""
    import re

    out: dict = {}
    if not report.exists():
        return out
    text = report.read_text(encoding="utf-8")
    for name, score in re.findall(r"^\| ([A-Za-z ]+?)(?: \(not in overall maturity\))? \| (\d) \|", text, re.M):
        out[name.strip().lower()] = int(score)
    m = re.search(r"Overall Maturity[^\d]{0,40}(\d)", text)
    if m:
        out["overall"] = int(m.group(1))
    return out


@app.get("/api/review", tags=["read"])
def get_review() -> dict:
    """The Well-Architected review as the skill wrote it, and what changed, for the review page.

    Everything here is read from committed files: the skill's JSON output (review/before, account id
    redacted), the second run if it exists (review/after), and the outage eval's saved results. No
    number on the page is typed by hand.
    """
    before = _json(REVIEW_DIR / "before" / "aws-well-architected-review.json") or {}
    scores = _scores(REVIEW_DIR / "before" / "aws-well-architected-review-report.md")
    after_path = REVIEW_DIR / "after" / "aws-well-architected-review.json"
    after = None
    if after_path.exists() and (REVIEW_DIR / "before" / "aws-well-architected-review.json").exists():
        import sys

        sys.path.insert(0, str(ROOT))
        from evals.review_diff import diff

        after = diff(REVIEW_DIR / "before" / "aws-well-architected-review.json", after_path)
    findings = before.get("findings", [])
    return {
        "run_id": before.get("run_id"), "date": before.get("date"), "mode": before.get("review_mode"),
        "criticality": before.get("business_criticality"), "coverage": before.get("coverage_audit"),
        "pillars": [{**{k: p.get(k) for k in ("pillar_id", "pillar_name", "key_strength", "key_gap",
                                              "status_counts")},
                     "score": scores.get(p.get("pillar_name", "").lower())} for p in before.get("pillars", [])],
        "overall_maturity": scores.get("overall"),
        "findings": [{k: f.get(k) for k in ("finding_id", "severity", "pillar", "title", "recommendation",
                                            "bp_ids", "bp_text_cited", "evidence", "impact", "quadrant", "effort",
                                            "aws_services")} for f in findings],
        "acted_on": list(ACTED_ON),
        "remediation_plan": before.get("remediation_plan"),
        "after": after,
        "outage": _json(ROOT / "evals" / "outage_results.json"),
        "october_debate": (_json(ROOT / "evals" / "prove_results.json") or {}).get("agents"),
    }


@app.post("/api/demo/outage", tags=["demo"], dependencies=[Depends(limited)])
def post_demo_outage(body: dict = Body(...)) -> dict:
    """Your own question, under a fault you choose, through the October build and the reviewed one.

    Body: {"question", "answer", "facts", "fault": none|burst|throttle|unavailable|timeout|denied|slow}.
    The fault is injected in Tally's own code; AWS itself is running normally. With "none" both
    builds call the real proof service. Nothing here touches the provider's records.
    """
    question, answer = (body.get("question") or "").strip(), (body.get("answer") or "").strip()
    if not question or not answer:
        raise HTTPException(status_code=400, detail="question and answer are required")
    try:
        return demo.run(question[:600], answer[:600], (body.get("facts") or "")[:600],
                        body.get("fault") or "throttle", body.get("build") or "both")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/demo/recover", tags=["demo"], dependencies=[Depends(limited)])
def post_demo_recover(body: dict = Body(...)) -> dict:
    """End the simulated outage for one held answer: prove it for real and say what she hears."""
    try:
        return demo.recover(body.get("held_token") or "")
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/api/ask", tags=["demo"])
def post_ask(body: dict = Body(...)) -> dict:
    """Ask Tally what the rules say. Body: {"text": "...", "prove": true}

    `prove: false` runs the Day agent exactly as it shipped before prove_answer existed, which is
    the Before in the before-and-after.
    """
    text = (body.get("text") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="text is required")
    prove_flag = body.get("prove")
    return service.ask(text, None if prove_flag is None else bool(prove_flag))

@app.post("/api/step", tags=["demo"])
def post_step(body: dict = Body(default={})) -> dict:
    """Run the next step of the demo day, or a named one."""
    return service.step(body.get("step"))

@app.post("/api/answer", tags=["demo"])
def post_answer(body: dict = Body(...)) -> dict:
    """Answer a question Tally asked. Body: {"question_id": "...", "answer": "..."}"""
    qid, answer = body.get("question_id"), body.get("answer")
    if not qid or answer is None:
        raise HTTPException(status_code=400, detail="question_id and answer are required")
    return service.answer(qid, answer)

@app.post("/api/substitute", tags=["demo"])
def post_substitute(body: dict = Body(...)) -> dict:
    """Record what one child had instead. Body: {meal_id, child_id, food, component}"""
    try:
        return service.substitute(body["meal_id"], body["child_id"], body["food"], body["component"])
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=f"missing {exc}") from exc

@app.post("/api/reset", tags=["demo"], dependencies=[Depends(limited)])
def post_reset() -> dict:
    """Put the day back to 07:38."""
    return service.reset()

@app.get("/api/openapi.json", include_in_schema=False)
def openapi_alias() -> JSONResponse:
    return JSONResponse(app.openapi())

if PLATES_DIR.is_dir():
    app.mount("/plates", StaticFiles(directory=str(PLATES_DIR)), name="plates")

if WEB_DIR.is_dir():
    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html")

    app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")
