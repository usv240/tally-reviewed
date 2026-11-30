/* /review.html: everything on the page that is read from the API.

   No measured number is typed into this page: the findings, the scorecard, the Do First list, the
   outage results and October's debate all come from GET /api/review, which reads the committed
   files (review/before, evals/outage_results.json, evals/prove_results.json). The simulator calls
   POST /api/demo/outage and /api/demo/recover. Every value read is read defensively: a missing key
   shows as "not measured", never as a zero. */

(function () {
  "use strict";

  var h = window.h;
  var $ = function (id) { return document.getElementById(id); };
  var num = window.num;
  var ACTED = ["F04", "F05", "F02", "F01"];

  /* What was done for each acted-on finding, and what is next for the rest of Do First. Text only,
     no numbers: these describe the commits, not measurements. */
  var DONE = {
    F04: "In this entry: a ProofHeld metric beside ProofChecked, and the report's six alarms routed to Amazon SNS.",
    F05: "In this entry: explicit timeouts and one retry layer on the proof and model clients; a held answer instead of an unchecked one; a plate that cannot be read still gets the allergy check.",
    F02: "In this entry: both secrets rotated into AWS Secrets Manager, code defaults removed, startup fails if unset, a secret scan in CI.",
    F01: "In this entry, the interim step: App Runner pinned to one instance. Next: a durable store with backups."
  };
  var NEXT = {
    F09: "Next: a dedicated instance role.",
    F10: "Partly done: a per-visitor limit on every call that reaches the solver. Next: an AWS WAF rate rule.",
    F11: "Next: a classification and retention scheme for children's allergy data."
  };

  /* Quoted from the report's text, which the JSON does not carry (see the report's F04 section). */
  var IMPACT = {
    F04: "A Bedrock or guardrail outage silently turns every rule answer unchecked, and nobody is told."
  };

  function clean(t) {
    // October's saved answers carry a double-encoded dash and markdown bold. Shown as plain text, with
    // the dash read as the comma it stood for.
    return String(t == null ? "" : t)
      .replace(/\u00e2\u20ac\u201d|\u00e2\u20ac\u201c|[\u2014\u2013]/g, ",")
      .replace(/\u00e2\u20ac\u2122/g, "'").replace(/\u00e2\u20ac\u0153|\u00e2\u20ac\u009d/g, '"')
      .replace(/\*\*/g, "").replace(/ ,/g, ",").replace(/\s+/g, " ").trim();
  }

  function sev(s) { return h("span", { class: "sev " + s, text: s }); }

  function pillarName(d, id) {
    var p = (d.pillars || []).filter(function (x) { return x.pillar_id === id; })[0];
    return p ? p.pillar_name : id;
  }

  /* 1. What the review said ------------------------------------------------------------------ */
  function renderSaid(d) {
    var meta = $("run-meta");
    meta.innerHTML = "";
    var cov = d.coverage || {};
    var rm = cov.retrieval_method_counts || {};
    var sc = cov.spot_check || {};
    var rows = [
      ["Tool", "AWS Well-Architected Review skill, run in Claude Code"],
      ["Run", d.run_id], ["Date", d.date],
      ["Mode", d.mode ? d.mode + (d.criticality ? ", business criticality " + d.criticality : "") : null],
      ["Pages read", num(cov.bp_pages_read) !== null
        ? cov.bp_pages_read + " of " + cov.bps_in_scope + " best practice pages, from the live framework" : null],
      ["Retrieval", Object.keys(rm).length ? Object.keys(rm).map(function (k) { return k.replace(/_/g, " ") + " " + rm[k]; }).join(", ") : null],
      ["Spot check", num(sc.sampled) !== null ? sc.passed + " of " + sc.sampled + " passed" : null],
      ["Overall maturity", num(d.overall_maturity) !== null ? d.overall_maturity + " of 5" : null],
      ["Edits", "Account id redacted; everything else as the skill wrote it"]
    ];
    rows.forEach(function (r) {
      if (r[1] === null || r[1] === undefined) return;
      meta.appendChild(h("dt", { text: r[0] }));
      meta.appendChild(h("dd", { text: String(r[1]) }));
    });

    var byId = {};
    (d.findings || []).forEach(function (f) { byId[f.finding_id] = f; });
    var host = $("findings");
    host.innerHTML = "";
    (d.acted_on || ACTED).forEach(function (id) {
      var f = byId[id];
      if (!f) return;
      var ev = (f.evidence || []).map(function (e) {
        return e.file ? e.file + (e.line ? ":" + e.line : "") : (e.note ? e.note + " (" + (e.provenance || "") + ")" : "");
      }).filter(Boolean);
      var art = h("article", { class: "finding", "aria-labelledby": "f-" + id }, [
        h("div", { class: "f-top" }, [
          h("span", { class: "f-id", text: f.finding_id }), sev(f.severity),
          h("span", { class: "muted", text: pillarName(d, f.pillar) })
        ]),
        h("p", { class: "f-title", id: "f-" + id, text: f.title }),
        IMPACT[id] ? h("blockquote", { class: "f-impact", style: "margin:0 0 var(--s2)" }, [
          h("strong", { text: "Impact, as written: " }), '"' + IMPACT[id] + '"']) : null,
        h("p", { class: "f-rec" }, [h("strong", { text: "Recommendation: " }), '"' + f.recommendation + '"']),
        f.bp_text_cited ? h("p", { class: "f-ev" }, ["Best practice text cited: \"" + f.bp_text_cited + "\""]) : null,
        ev.length ? h("p", { class: "f-ev" }, ["Evidence: ", h("code", { text: ev.join(", ") })]) : null,
        DONE[id] ? h("p", { class: "acted", style: "margin:var(--s2) 0 0", text: DONE[id] }) : null
      ]);
      host.appendChild(art);
    });

    // Scorecard
    var t = $("scorecard");
    t.innerHTML = "";
    var STATES = ["Implemented", "Partially Implemented", "Not Implemented", "Cannot Determine", "Not Applicable"];
    var SHORT = { "Implemented": "Implemented", "Partially Implemented": "Partly", "Not Implemented": "Not",
                  "Cannot Determine": "Could not tell", "Not Applicable": "Not applicable" };
    t.appendChild(h("caption", { text: "Overall maturity " + (num(d.overall_maturity) !== null ? d.overall_maturity + " of 5" : "not stated")
      + ", from the six workload pillars; Cloud Foundations is rated on its own. Counts are best practices by status." }));
    t.appendChild(h("thead", {}, [h("tr", {}, [h("th", { scope: "col", text: "Pillar" }), h("th", { scope: "col", text: "Score" })]
      .concat(STATES.map(function (s) { return h("th", { scope: "col", class: "num", text: SHORT[s] }); })))]));
    var body = h("tbody", {}, []);
    (d.pillars || []).forEach(function (p) {
      var dots = h("span", { class: "score", "aria-hidden": "true" }, [1, 2, 3, 4, 5].map(function (i) {
        return h("i", { class: num(p.score) !== null && i <= p.score ? "on" : "" });
      }));
      var counts = p.status_counts || {};
      body.appendChild(h("tr", {}, [h("th", { scope: "row" }, [p.pillar_name,
          p.key_gap ? h("span", { class: "gap", text: "Key gap: " + p.key_gap }) : null]),
        h("td", { class: "nw" }, [dots, num(p.score) !== null ? p.score + " of 5" : "not rated"])]
        .concat(STATES.map(function (s) { return h("td", { class: "num", text: num(counts[s]) !== null ? String(counts[s]) : "" }); }))));
    });
    t.appendChild(body);

    // Do First
    var df = $("dofirst");
    df.innerHTML = "";
    var plan = (d.remediation_plan || {}).quick_wins || [];
    plan.forEach(function (w) {
      var ids = (w.finding_ids || []).join(", ");
      var acted = (w.finding_ids || []).some(function (x) { return ACTED.indexOf(x) >= 0; });
      var state = (w.finding_ids || []).map(function (x) { return DONE[x] || NEXT[x]; }).filter(Boolean)[0];
      df.appendChild(h("li", {}, [
        h("span", { class: "ids", text: ids }),
        h("span", {}, [
          w.action,
          w.smart_goal ? h("span", { class: "goal", text: "Goal, as written: " + w.smart_goal + (w.effort ? ". Effort " + w.effort.toLowerCase() + "." : "") }) : null,
          state ? h("span", { class: "state " + (acted ? "done" : "next"), text: state }) : null
        ])
      ]));
    });
    if (!plan.length) df.appendChild(h("li", {}, [h("span"), h("span", { class: "muted", text: "The report's plan is not in this build's data." })]));

    // Everything else rated High or Critical
    var others = $("others");
    others.innerHTML = "";
    (d.findings || []).filter(function (f) {
      return (f.severity === "Critical" || f.severity === "High") && ACTED.indexOf(f.finding_id) < 0;
    }).forEach(function (f) {
      others.appendChild(h("li", {}, [h("strong", { text: f.finding_id + " " }), sev(f.severity), " " + f.title + ". ",
        h("span", { class: "muted", text: "Recommendation: " + f.recommendation })]));
    });
    window.MountAbout();
  }

  function saidFailed() {
    $("findings").innerHTML = "";
    $("findings").appendChild(h("p", { class: "muted", text: "The review data could not be loaded. The report is in the repository at review/before." }));
    $("scorecard").innerHTML = "";
    $("dofirst").innerHTML = "";
  }

  /* 4. What changed, measured ---------------------------------------------------------------- */
  var DESIGN_NAME = { A: "As it shipped", B: "Retries only", D: "After the fix" };
  var FAULT_NAME = { none: "No outage", burst: "Burst of throttling", throttle: "Throttled", denied: "Permission removed",
    unavailable: "Unreachable", timeout: "No reply in time", slow: "Slow" };

  function cell(v) { return num(v) !== null ? String(v) : "not measured"; }

  function renderMeasured(d) {
    var host = $("measured-body");
    host.innerHTML = "";
    var out = d.outage;
    var runs = out && out.runs && typeof out.runs === "object" ? out.runs : null;
    if (!runs || !Object.keys(runs).length) {
      host.appendChild(h("div", { class: "pending" }, [
        h("p", {}, [h("strong", { text: "Measurement in progress." })]),
        h("p", { text: "The outage test is still running against both versions on USDA's own 30 questions. Its results appear here as soon as they are saved; nothing on this page is filled in by hand." }),
        h("p", {}, ["It is run with ", h("code", { class: "cmd", text: "python -m evals.outage_eval --design D --fault throttle" }), "."])
      ]));
      return;
    }

    // Headline tiles from the first fault that has both versions.
    var r = window.outageRuns(out);
    if (r) {
      var kp = h("ul", { class: "kpis" }, []);
      var tile = function (big, label) { kp.appendChild(h("li", {}, [h("span", { class: "big", text: big }), h("span", { class: "lbl", text: label })])); };
      var fname = (FAULT_NAME[r.fault] || r.fault).toLowerCase();
      if (num(r.A.wrong_heard) !== null) tile(r.A.wrong_heard + (num(r.A.n) !== null ? " of " + r.A.n : ""), "wrong answers she heard as it shipped, " + fname + " (simulated)");
      if (num(r.D.wrong_heard) !== null) tile(r.D.wrong_heard + (num(r.D.n) !== null ? " of " + r.D.n : ""), "wrong answers she heard after the fix, same outage");
      if (num(r.D.held) !== null) {
        var answered = num(r.D.held_still) !== null ? r.D.held - r.D.held_still : null;
        tile(r.D.held + (num(r.D.n) !== null ? " of " + r.D.n : ""), "held instead of said" + (answered !== null ? "; " + answered + " decided by the proof once the service came back" : ""));
      }
      host.appendChild(kp);
    }

    // One row per saved run.
    var order = ["none", "burst", "throttle", "denied", "unavailable", "timeout", "slow"];
    var keys = Object.keys(runs).filter(function (k) { return runs[k] && runs[k].summary; }).sort(function (a, b) {
      var fa = order.indexOf(a.split("_")[1]), fb = order.indexOf(b.split("_")[1]);
      return fa - fb || a.localeCompare(b);
    });
    var COLS = [
      ["n", "Questions"], ["heard_unchecked", "Heard unchecked"], ["labelled_unchecked", "Of those, said \"unchecked\""],
      ["wrong_heard", "Wrong answers heard"], ["held", "Held"], ["held_then_proved", "Held, then proved"],
      ["held_still", "Still held after"], ["median_seconds", "Median seconds"]
    ];
    var t = h("table", { class: "rv-table" }, []);
    t.appendChild(h("caption", { text: "Each fault is injected in Tally's own code (simulated); AWS was running normally. "
      + (out.generated ? "Saved " + out.generated + ". " : "") + (out.cases ? "Cases: " + out.cases + "." : "") }));
    t.appendChild(h("thead", {}, [h("tr", {}, [h("th", { scope: "col", text: "Outage" }), h("th", { scope: "col", text: "Version" })]
      .concat(COLS.map(function (c) { return h("th", { scope: "col", class: "num", text: c[1] }); })))]));
    var body = h("tbody", {}, []);
    keys.forEach(function (k) {
      var parts = k.split("_"), s = runs[k].summary;
      body.appendChild(h("tr", {}, [
        h("th", { scope: "row", text: (FAULT_NAME[parts[1]] || parts[1]) + (parts[1] !== "none" ? " (simulated)" : "") }),
        h("td", { class: "nw", text: DESIGN_NAME[parts[0]] || parts[0] })
      ].concat(COLS.map(function (c) { return h("td", { class: "num", text: cell(s[c[0]]) }); }))));
    });
    t.appendChild(body);
    host.appendChild(h("div", { class: "scroll-x", tabindex: "0", role: "region", "aria-label": "Outage results table" }, [t]));

    // The three designs, as the eval defines them.
    if (out.designs && typeof out.designs === "object") {
      var dl = h("dl", { class: "meta", style: "margin-top:var(--s5)" }, []);
      Object.keys(out.designs).forEach(function (k) {
        dl.appendChild(h("dt", { text: DESIGN_NAME[k] || k }));
        dl.appendChild(h("dd", { text: out.designs[k] }));
      });
      host.appendChild(h("h3", { style: "font-size:var(--fs-3);margin-top:var(--s5)", text: "The three versions measured" }));
      host.appendChild(dl);
    }

    // Healthy latency: the same questions with no outage, as shipped against after the fix.
    var a0 = runs.A_none && runs.A_none.summary, d0 = runs.D_none && runs.D_none.summary;
    if (a0 && d0 && num(a0.median_seconds) !== null && num(d0.median_seconds) !== null) {
      host.appendChild(h("p", { text: "With no outage, the median answer took " + a0.median_seconds + " s as it shipped and "
        + d0.median_seconds + " s after the fix, on the same questions." }));
    }

    // The one run against real AWS.
    var real = out.real;
    if (real && real.summary) {
      var ids = (real.rows || []).map(function (x) { return x && x.october && x.october.request_id; }).filter(Boolean);
      host.appendChild(h("div", { class: "pending", style: "margin-top:var(--s4)" }, [
        h("p", {}, [h("strong", { text: "Not simulated: " }), real.summary]),
        real.how ? h("p", { class: "muted", style: "font-size:var(--fs-2)", text: "How: " + real.how + (real.generated ? ". Run " + real.generated + "." : ".") }) : null,
        ids.length ? h("p", { style: "font-size:var(--fs-2);overflow-wrap:anywhere" }, ["AWS request ids include ", h("code", { text: ids.slice(0, 2).join(", ") }), "."]) : null
      ]));
    }
  }

  /* 5. Debate --------------------------------------------------------------------------------- */
  function label(id) {
    var s = String(id).replace(/_/g, " ");
    return s.charAt(0).toUpperCase() + s.slice(1);
  }
  function renderRegraded(d) {
    var host = document.getElementById("regraded-body");
    if (!host) return;
    host.textContent = "";
    var a = d.after;
    if (!a || !a.changes) {
      host.appendChild(h("p", { class: "muted", text: "The second run is not saved yet." }));
      return;
    }
    host.appendChild(h("p", { text: "Run 1 read " + a.before.bps + " best practices; run 2 read the " + a.after.bps
      + " in Reliability and Operational Excellence. Of those " + a.compared + ": " + a.better + " better ("
      + a.better_citing_this_change + " whose run-2 evidence points at lines this change wrote), " + a.worse + " worse, " + (a.mixed || 0) + " mixed, "
      + a.reassessed + " reassessed, " + a.unchanged + " unchanged." }));
    var rows = a.changes.filter(function (c) { return c.cites_this_change && c.direction !== "reassessed"; });
    var table = h("table", { class: "rv-table" });
    table.appendChild(h("thead", {}, [h("tr", {}, [h("th", { scope: "col", text: "Best practice" }),
      h("th", { scope: "col", text: "Run 1" }), h("th", { scope: "col", text: "Run 2" })])]));
    var body = h("tbody", {});
    rows.forEach(function (c) {
      body.appendChild(h("tr", {}, [h("th", { scope: "row", text: c.bp_id }),
        h("td", { text: c.before[0] + (c.before[1] && c.before[1] !== "None" ? ", " + c.before[1] : "") }),
        h("td", { text: c.after[0] + (c.after[1] && c.after[1] !== "None" ? ", " + c.after[1] : "") })]));
    });
    table.appendChild(body);
    host.appendChild(h("div", { class: "scroll-x", tabindex: "0", role: "region", "aria-label": "Best practices that changed" }, [table]));
    host.appendChild(h("p", { class: "muted", style: "font-size:var(--fs-2)", text: "Only rows whose run-2 evidence names something this change added are listed. The skill is an agent's judgement, so two runs also differ on rows nothing touched; those are counted above and listed in review/diff.txt in the repository." }));
  }

  function renderDebate(d) {
    var deb = d.october_debate;
    var sum = $("debate-summary");
    var sel = $("debate-select");
    var card = $("debate-card");
    if (!deb || !deb.rows || !deb.rows.length) {
      sum.textContent = "October's saved debate results are not in this build's data.";
      sel.innerHTML = ""; sel.appendChild(h("option", { text: "Not available" }));
      return;
    }
    var s = deb.summary || {};
    var dw = s.debate && num(s.debate.wrong_served), tw = s.tool && num(s.tool.wrong_served);
    sum.className = "";
    sum.textContent = dw !== null && tw !== null
      ? "The debate served " + dw + " wrong answers of " + (deb.n || deb.rows.length) + ", against " + tw + " with the solver."
      : "October's summary line is not in the saved results.";
    sel.innerHTML = "";
    deb.rows.forEach(function (r, i) { sel.appendChild(h("option", { value: String(i), text: label(r.id) })); });
    sel.disabled = false;
    function show(i) {
      var r = deb.rows[i] || {};
      var dbt = r.debate || {};
      card.innerHTML = "";
      card.appendChild(h("div", { class: "fade" }, [
        h("h3", {}, ["The debate concluded", window.about("debate_concluded", "The debate concluded")]),
        h("p", { text: clean(dbt.answer) || "No answer saved." }),
        num(dbt.seconds) !== null ? h("p", { class: "muted", style: "font-size:var(--fs-2);margin-top:var(--s2)", text: "Took " + dbt.seconds + " s." }) : null
      ]));
      card.appendChild(h("div", { class: "fade" }, [
        h("h3", {}, ["Then the solver", window.about("then_solver", "Then the solver")]),
        h("p", {}, [window.verdictBadge(dbt.verdict)]),
        h("p", { style: "margin-top:var(--s2)", text: {
          VALID: "The rules prove the debate's answer.", INVALID: "The rules contradict the debate's answer.",
          IMPOSSIBLE: "The rules contradict the debate's answer.",
          SATISFIABLE: "Her facts do not settle it; the debate answered anyway.", AMBIGUOUS: "The answer has two readings.",
          ASKED: "The debate asked her for a fact instead of answering."
        }[dbt.verdict] || "The solver could not read it as a rule answer." })
      ]));
    }
    sel.addEventListener("change", function () { show(+sel.value); });
    show(0);
  }

  /* 3. The simulator ---------------------------------------------------------------------------- */
  var REASON = { throttled: "throttled", unavailable: "service unavailable", timeout: "no reply in time",
    denied: "permission refused", quota: "over the quota", misconfigured: "misconfigured", not_run: "the check did not run",
    unknown: "an unknown error", ok: "answered" };
  var form = $("sim-form"), run = $("sim-run"), hint = $("sim-hint");
  var q = $("sim-q"), f = $("sim-f"), a = $("sim-a");
  var laneB = $("lane-before"), laneA = $("lane-after");
  var busy = false;
  var HINT = hint.innerHTML;

  function fault() { var c = form.querySelector('input[name="fault"]:checked'); return c ? c.value : "throttle"; }
  function inputs() { return { question: q.value.trim(), facts: f.value.trim(), answer: a.value.trim(), fault: fault() }; }

  function validate() {
    var ok = q.value.trim() && a.value.trim();
    run.disabled = !ok || busy;
    if (!ok) {
      hint.classList.add("need");
      hint.textContent = "Add a question and an answer to check.";
    } else if (hint.classList.contains("need")) {
      hint.classList.remove("need");
      hint.innerHTML = HINT;
      hint.querySelectorAll("button.about").forEach(function (b) { delete b.dataset.aboutMounted; });
      window.MountAbout(hint);
    }
    renderRequest();
  }
  [q, f, a].forEach(function (el) { el.addEventListener("input", validate); });
  form.addEventListener("change", function () { renderRequest(); });
  $("sim-clear").addEventListener("click", function () { q.value = ""; f.value = ""; a.value = ""; validate(); q.focus(); });

  function laneHead(lane, title) {
    lane.innerHTML = "";
    lane.appendChild(h("h3", { text: title }));
  }
  function stepList(lane) { var ol = h("ol", { class: "sim-steps" }, []); lane.appendChild(ol); return ol; }
  function addStep(ol, cls, text, delay) {
    var li = h("li", { class: (cls || "") + " step-in", style: "animation-delay:" + (delay || 0) + "ms" }, [h("span", { text: text })]);
    ol.appendChild(li);
    return li;
  }
  function working(lane, title) {
    laneHead(lane, title);
    var ol = stepList(lane);
    addStep(ol, "now", "Calling the proof service");
  }

  function heard(lane, verdict, text, label) {
    lane.appendChild(h("div", { class: "heard swap" }, [
      h("span", { class: "who", text: label || "She hears" }),
      window.verdictBadge(verdict),
      h("p", { text: text })
    ]));
  }
  function ruleBlock(lane, rules, bad) {
    if (rules && rules.length) {
      lane.appendChild(h("div", { class: "lane-rule" }, [h("strong", { text: bad ? "The rule it breaks" : "The rule" }), h("span", { text: rules[0] })]));
    }
  }

  function renderBefore(o, f0) {
    laneHead(laneB, "As it shipped");
    var ol = stepList(laneB);
    var tl = o.timeline || [];
    var delay = 0;
    tl.forEach(function (t) {
      delay += 60;
      addStep(ol, t.reason === "ok" ? "ok" : "bad", "Attempt " + t.n + ": " + (REASON[t.reason] || t.reason) + (num(t.ms) !== null ? ", " + (t.ms / 1000).toFixed(1) + " s" : ""), delay);
    });
    if (o.verdict === "SKIPPED") {
      addStep(ol, "bad", "Proof not run. The tool told the agent: \"Answer as you would have, and say it is unchecked.\"", delay + 60);
      heard(laneB, "SKIPPED", o.she_hears, "The draft, passed on unproved");
      laneB.appendChild(h("p", { class: "lane-note bad" }, [h("span", { "aria-hidden": "true", text: "⬣" }),
        h("span", { text: "October's agent then answered from this draft, labelled unverified. In the first measured run it labelled all 30 such answers, and 3 were wrong." })]));
      if (o.receipt) laneB.appendChild(h("p", { class: "muted", style: "font-size:var(--fs-2);margin:var(--s2) 0 0", text: "Her receipt read: \"" + o.receipt + "\"." }));
    } else {
      addStep(ol, "ok", "Checked: " + window.verdictWord(o.verdict) + ".", delay + 60);
      // With the proof running, October checked the draft before she heard anything; a contradicted
      // draft was rewritten. So this is the draft and its verdict, not what she heard.
      heard(laneB, o.verdict, o.she_hears, o.verdict === "VALID" ? "She hears" : "The draft, checked");
      ruleBlock(laneB, o.rules, o.verdict === "INVALID" || o.verdict === "IMPOSSIBLE");
    }
    if (f0 !== "none") laneB.appendChild(h("p", { class: "muted", style: "font-size:var(--fs-1);margin:var(--s3) 0 0", text: "Simulated outage." }));
  }

  var heldAt = 0, heldToken = null;
  function renderAfter(r, f0) {
    laneHead(laneA, "After the fix");
    var ol = stepList(laneA);
    var tl = r.timeline || [];
    var delay = 0;
    var waits = [];
    tl.forEach(function (t) {
      delay += 60;
      var at = addStep(ol, t.reason === "ok" ? "ok" : "held", "Attempt " + t.n + (tl.length > 1 ? " of " + tl.length : "") + ": " + (REASON[t.reason] || t.reason), delay);
      if (t.n === 1) at.firstChild.appendChild(window.about("attempt", "the attempts"));
      if (num(t.waited_ms) && t.waited_ms > 0) {
        delay += 60;
        var li = addStep(ol, "", "Waiting " + (t.waited_ms / 1000).toFixed(2) + " s, then trying again", delay);
        var bar = h("span", {});
        li.appendChild(h("span", { class: "wait", "aria-hidden": "true" }, [bar]));
        waits.push([bar, t.waited_ms, delay]);
      }
    });
    // The bar runs for the real wait the retry layer took, once its step has arrived.
    waits.forEach(function (w) {
      setTimeout(function () {
        if (window.reducedMotion()) { w[0].style.transform = "scaleX(1)"; return; }
        w[0].style.transition = "transform " + w[1] + "ms linear";
        requestAnimationFrame(function () { w[0].style.transform = "scaleX(1)"; });
      }, w[2] + 240);
    });
    if (r.verdict === "HELD") {
      heldAt = Date.now();
      heldToken = r.held_token || null;
      addStep(ol, "held", "Held: the proof could not run, so the draft is kept, not said.", delay + 60);
      heard(laneA, "HELD", r.she_hears);
      if (f0 === "none") {
        laneA.appendChild(h("p", { class: "lane-note real", text: "This one is real: the proof service did not answer." }));
      }
      var acts = h("div", { class: "lane-actions" }, []);
      if (heldToken) {
        var end = h("button", { class: "btn primary", type: "button", text: f0 === "none" ? "Try the proof again" : "End the outage" });
        end.addEventListener("click", function () { recover(end); });
        acts.appendChild(end);
        acts.appendChild(window.about("end_outage", "End the outage"));
        acts.appendChild(h("span", { class: "sim-hint", text: "It is checked again when the outage ends." }));
      }
      laneA.appendChild(acts);
    } else {
      addStep(ol, "ok", "Checked: " + window.verdictWord(r.verdict) + ".", delay + 60);
      heard(laneA, r.verdict, r.she_hears);
      ruleBlock(laneA, r.rules, r.verdict === "INVALID" || r.verdict === "IMPOSSIBLE");
    }
    if (f0 !== "none") laneA.appendChild(h("p", { class: "muted", style: "font-size:var(--fs-1);margin:var(--s3) 0 0", text: "Simulated outage." }));
  }

  function recover(btn) {
    btn.disabled = true;
    btn.textContent = "Checking with the real proof service";
    post("/api/demo/recover", { held_token: heldToken }).then(function (res) {
      if (!res.ok) { showProblem(res, function () { recover(btn); }); btn.disabled = false; btn.textContent = "End the outage"; return; }
      var r = res.body;
      var held = ((Date.now() - heldAt) / 1000).toFixed(0);
      var acts = laneA.querySelector(".lane-actions");
      if (acts) acts.remove();
      var ol = laneA.querySelector(".sim-steps");
      var old = laneA.querySelector(".heard");
      if (r.verdict === "HELD") {
        if (ol) addStep(ol, "held", "Still held: the real proof service did not answer.", 0);
        laneA.appendChild(h("p", { class: "lane-note real", text: "This one is real: the proof service did not answer." }));
        heldToken = r.held_token || heldToken;
        return;
      }
      if (ol) addStep(ol, "ok", "Outage over. Checked: " + window.verdictWord(r.verdict) + ".", 0);
      if (old) old.remove();
      var note = laneA.querySelector(".lane-note"); if (note) note.remove();
      var sim = laneA.querySelector("p.muted:last-child");
      var el = h("div", { class: "heard swap" }, [
        h("span", { class: "who", text: "She hears, once it is checked" }),
        window.verdictBadge(r.verdict), h("p", { text: r.she_hears })]);
      laneA.insertBefore(el, sim || null);
      laneA.insertBefore(h("p", { class: "lane-note", text: "Delivered after " + held + " s held." }), sim || null);
    });
  }

  function post(url, body) {
    return fetch(url, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (b) {
          return { ok: r.ok, status: r.status, body: b, retry: r.headers.get("retry-after") };
        });
      }, function () { return { ok: false, status: 0, body: null }; });
  }

  function showProblem(res, retryFn) {
    var box = $("sim-error");
    box.hidden = false;
    box.innerHTML = "";
    var msg;
    if (res.status === 0) msg = "This page could not reach Tally. Your question is still here; try again.";
    else if (res.status === 429) msg = "Ten runs a minute per visitor. Try again in " + (res.retry || "a few") + " s.";
    else {
      var det = res.body && res.body.detail;
      msg = "Tally could not run that: " + (typeof det === "string" ? det : (det && det.reason) || "HTTP " + res.status) + ".";
    }
    var retry = h("button", { class: "btn", type: "button", text: "Retry" });
    retry.addEventListener("click", function () { box.hidden = true; retryFn(); });
    box.appendChild(h("div", { class: "sim-error", role: "alert" }, [h("p", { text: msg }), retry, window.about("retry", "Retry")]));
  }

  function simulate() {
    var inp = inputs();
    if (!inp.question || !inp.answer || busy) return;
    busy = true;
    run.disabled = true;
    run.textContent = inp.fault === "slow" ? "Running, about 10 seconds" : inp.fault === "none" ? "Running, a few seconds" : "Running";
    $("sim-error").hidden = true;
    working(laneB, "As it shipped");
    working(laneA, "After the fix");
    post("/api/demo/outage", inp).then(function (res) {
      busy = false;
      run.textContent = "Run both versions";
      validate();
      if (!res.ok) {
        laneHead(laneB, "As it shipped"); laneB.appendChild(h("p", { class: "idle", text: "Not run." }));
        laneHead(laneA, "After the fix"); laneA.appendChild(h("p", { class: "idle", text: "Not run." }));
        showProblem(res, simulate);
        return;
      }
      var d = res.body;
      if (d.october) renderBefore(d.october, d.fault);
      if (d.reviewed) renderAfter(d.reviewed, d.fault);
      window.MountAbout();
    });
  }
  form.addEventListener("submit", function (e) { e.preventDefault(); simulate(); });

  /* 7. Developer: the simulator's request as curl or Python ------------------------------------- */
  var tab = "curl";
  function shq(s) { return "'" + String(s).replace(/'/g, "'\\''") + "'"; }
  function renderRequest() {
    var inp = inputs();
    var body = { question: inp.question, facts: inp.facts, answer: inp.answer, fault: "throttle" };
    var url = location.origin + "/api/demo/outage";
    var text = tab === "curl"
      ? "curl -X POST " + url + " \\\n  -H 'content-type: application/json' \\\n  -d " + shq(JSON.stringify(body))
      : "import requests\n\nr = requests.post(\n    " + JSON.stringify(url) + ",\n    json=" + JSON.stringify(body, null, 4).replace(/\n/g, "\n    ") + ",\n)\nprint(r.status_code, r.json()[\"reviewed\"][\"verdict\"])";
    $("panel-req").textContent = text;
    $("panel-req").setAttribute("aria-labelledby", tab === "curl" ? "tab-curl" : "tab-py");
  }
  var tabs = [$("tab-curl"), $("tab-py")];
  tabs.forEach(function (t, i) {
    t.addEventListener("click", function () { select(i); });
    t.addEventListener("keydown", function (e) {
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") { e.preventDefault(); var j = (i + 1) % 2; tabs[j].focus(); select(j); }
    });
  });
  function select(i) {
    tab = i === 0 ? "curl" : "py";
    tabs.forEach(function (t, k) { t.setAttribute("aria-selected", String(k === i)); t.tabIndex = k === i ? 0 : -1; });
    renderRequest();
  }
  var copyTimer = null;
  $("dev-copy").addEventListener("click", function () {
    var st = $("dev-state");
    var text = $("panel-req").textContent;
    var done = function () { st.textContent = "Copied"; clearTimeout(copyTimer); copyTimer = setTimeout(function () { st.textContent = "Ten runs a minute per visitor."; }, 2000); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, function () { st.textContent = "Copy did not work here; select the text instead."; });
    else st.textContent = "Copy did not work here; select the text instead.";
  });
  $("dev-run").addEventListener("click", function () {
    var btn = this, st = $("dev-state");
    var inp = inputs();
    if (!inp.question || !inp.answer) { st.textContent = "Add a question and an answer to check, above."; return; }
    btn.disabled = true;
    st.textContent = "Running";
    post("/api/demo/outage", { question: inp.question, facts: inp.facts, answer: inp.answer, fault: "throttle" }).then(function (res) {
      btn.disabled = false;
      if (res.status === 0) { st.textContent = "Could not reach the API. Try again."; return; }
      if (res.status === 429) st.textContent = "Ten checks a minute per visitor. Try again in a minute.";
      else st.textContent = "HTTP " + res.status;
      $("dev-response-wrap").hidden = false;
      $("dev-response").textContent = JSON.stringify(res.body, null, 2);
    });
  });

  validate();

  /* Index: the current section is marked as you scroll. */
  var links = Array.prototype.slice.call(document.querySelectorAll(".rv-index a"));
  if ("IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (!e.isIntersecting) return;
        links.forEach(function (l) {
          var on = l.getAttribute("href") === "#" + e.target.id;
          if (on) { l.setAttribute("aria-current", "true"); if (window.innerWidth < 1040) l.scrollIntoView({ block: "nearest", inline: "nearest" }); }
          else l.removeAttribute("aria-current");
        });
      });
    }, { rootMargin: "-30% 0px -60% 0px" });
    document.querySelectorAll(".rv-sec").forEach(function (s) { io.observe(s); });
  }

  /* Load ----------------------------------------------------------------------------------------- */
  window.getReview().then(function (d) {
    renderSaid(d);
    renderMeasured(d);
    renderRegraded(d);
    renderDebate(d);
    var real = d.outage && d.outage.real;
    if (real && real.summary) $("real-run").textContent = "Against real AWS: " + real.summary;
    window.MountAbout();
  }).catch(function () {
    saidFailed();
    $("measured-body").innerHTML = "";
    $("measured-body").appendChild(h("p", { class: "muted", text: "The saved results could not be loaded. Try reloading the page." }));
    $("debate-summary").textContent = "The saved results could not be loaded.";
  });
})();
