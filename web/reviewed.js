/* Shared by the review pages (index.html's first screen and review.html): the solid header's tone
   step, the phone's Dark or Light button, and the verdict words and shapes. Loaded after common.js. */

(function () {
  "use strict";

  /* The header steps to the second surface once the page has scrolled. */
  var header = document.querySelector("header.site.solid");
  if (header) {
    var onScroll = function () { header.classList.toggle("scrolled", window.scrollY > 4); };
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  /* The phone's one theme control: it names the theme it switches to. */
  function isDark() {
    var a = document.documentElement.getAttribute("data-theme");
    return a === "dark" || (!a && window.matchMedia("(prefers-color-scheme: dark)").matches);
  }
  function syncQuick() {
    document.querySelectorAll("[data-theme-quick]").forEach(function (b) {
      b.textContent = isDark() ? "Light" : "Dark";
      b.setAttribute("aria-label", isDark() ? "Switch to the light theme" : "Switch to the dark theme");
    });
  }
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("[data-theme-quick]");
    if (b && window.ThemeControl) { window.ThemeControl.apply(isDark() ? "light" : "dark"); syncQuick(); }
    if (e.target.closest && e.target.closest(".theme-toggle button")) setTimeout(syncQuick, 0);
  });
  document.addEventListener("DOMContentLoaded", syncQuick);

  /* Verdicts: a word and a shape, never colour alone. The diamond means held and nothing else. */
  var VERDICTS = {
    VALID: ["covered", "proved"],
    INVALID: ["critical", "contradicts"], IMPOSSIBLE: ["critical", "contradicts"],
    SATISFIABLE: ["elevated", "needs one fact"], AMBIGUOUS: ["elevated", "needs one fact"],
    UNVERIFIED: ["low", "not checked"], SKIPPED: ["low", "not checked"], UNCHECKED: ["low", "not checked"],
    ASKED: ["elevated", "asked her"],
    HELD: ["held", "held"]
  };
  window.verdictBadge = function (verdict) {
    var v = VERDICTS[verdict] || ["low", String(verdict || "not checked").toLowerCase()];
    return window.levelBadge(v[0], v[1]);
  };
  window.verdictWord = function (verdict) { return (VERDICTS[verdict] || [0, "not checked"])[1]; };

  window.reducedMotion = function () {
    return window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  };

  /* The outage eval's saved results (evals/outage_results.json, through /api/review). Read
     defensively: a run may be missing, and a summary may lack a key. Returns {A, D, fault} or null. */
  window.outageRuns = function (outage) {
    var runs = outage && outage.runs;
    if (!runs || typeof runs !== "object") return null;
    var pick = function (k) { return runs[k] && runs[k].summary ? runs[k].summary : null; };
    var faults = ["throttle", "denied", "burst"];
    for (var i = 0; i < faults.length; i++) {
      var a = pick("A_" + faults[i]), d = pick("D_" + faults[i]);
      if (a && d) return { A: a, D: d, fault: faults[i], B: pick("B_" + faults[i]) };
    }
    return null;
  };
  function num(x) { return typeof x === "number" && isFinite(x) ? x : null; }
  window.num = num;
  /* One sentence with the headline numbers, built only from what the summary holds. */
  window.outageHeadline = function (outage) {
    var r = window.outageRuns(outage);
    if (!r) return null;
    var aw = num(r.A.wrong_heard), dw = num(r.D.wrong_heard), n = num(r.A.n), dp = num(r.D.held_then_proved);
    if (aw === null || dw === null) return null;
    var name = { throttle: "throttle", denied: "permission failure", burst: "burst of throttling" }[r.fault];
    var s = "In a simulated " + name + ", " + aw + (n !== null ? " of " + n : "") +
      " answers she heard were wrong as it shipped; after the fix, " + dw + ".";
    var held = num(r.D.held), still = num(r.D.held_still);
    if (held !== null && held > 0) {
      var answered = still !== null ? held - still : null;
      s += " " + (n !== null && held === n ? "All " + held : held) + " " + (held === 1 ? "was" : "were") + " held instead";
      s += answered !== null ? (answered === held ? ", and the proof decided every one once the service was back" : ", and " + answered + " decided by the proof")
        + " once the service came back." : ".";
    } else if (dp !== null) {
      s += " " + dp + " held " + (dp === 1 ? "answer was" : "answers were") + " delivered proved once the service came back.";
    }
    return s;
  };

  /* One fetch of the review data per page, shared by every section that reads it. */
  var reviewPromise = null;
  window.getReview = function () {
    if (!reviewPromise) {
      reviewPromise = fetch("/api/review", { headers: { accept: "application/json" } })
        .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); });
    }
    return reviewPromise;
  };
})();
