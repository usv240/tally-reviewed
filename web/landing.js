/* The landing page's first screen: the scripted demonstration and the result strip.

   The demonstration calls nothing. Its three replies are in index.html as recorded from the real
   endpoints (see the comment there); this file only decides which one shows. The reply area is a
   grid with every reply stacked in one cell, so it is always as tall as the tallest and nothing
   below it moves when the reply changes. */

(function () {
  "use strict";

  var HOLD_MS = 2400;
  var demo = document.getElementById("demo");
  if (demo) setupDemo();

  function setupDemo() {
    var seg = demo.querySelector(".seg");
    var radios = Array.prototype.slice.call(seg.querySelectorAll('[role="radio"]'));
    var layers = {};
    demo.querySelectorAll(".msg-layer").forEach(function (l) { layers[l.dataset.state] = l; });
    var live = document.getElementById("demo-live");
    var play = document.getElementById("demo-play");
    var line = demo.querySelector(".hold-line");
    var holdCap = demo.querySelector("[data-hold-caption]");
    var afterCap = demo.querySelector("[data-after-caption]");
    var timers = [];
    var version = "after";
    var secs = (HOLD_MS / 1000).toFixed(1).replace(/\.0$/, "");

    line.style.setProperty("--hold-ms", HOLD_MS + "ms");
    afterCap.textContent = "Held " + secs + " s, then checked and delivered.";

    function clear() { timers.forEach(clearTimeout); timers = []; }
    function later(fn, ms) { timers.push(setTimeout(fn, ms)); }

    function show(state, announce) {
      Object.keys(layers).forEach(function (k) {
        var on = k === state;
        // Re-adding the class replays the entrance, so the same reply shown twice still visibly arrives.
        layers[k].classList.remove("on");
        if (on) { void layers[k].offsetWidth; layers[k].classList.add("on"); }
      });
      if (announce) live.textContent = announce;
    }

    function textOf(state) { return layers[state].querySelector(".msg-text").textContent; }

    function playAfter() {
      clear();
      show("held", "Saved for checking. " + textOf("held"));
      line.classList.remove("run");
      if (window.reducedMotion()) {
        // No travelling line: a plain countdown instead.
        var left = Math.ceil(HOLD_MS / 1000);
        holdCap.textContent = "Checking in " + left + " s";
        for (var i = 1; i < left; i++) {
          (function (n) { later(function () { holdCap.textContent = "Checking in " + (left - n) + " s"; }, n * 1000); })(i);
        }
      } else {
        holdCap.textContent = "Saved for checking.";
        void line.offsetWidth;
        line.classList.add("run");
      }
      later(function () { show("after", "Checked and delivered. " + textOf("after")); }, HOLD_MS);
    }

    function select(v, run) {
      version = v;
      radios.forEach(function (r) {
        var on = r.dataset.version === v;
        r.setAttribute("aria-checked", String(on));
        r.tabIndex = on ? 0 : -1;
      });
      seg.dataset.pos = v === "after" ? "1" : "0";
      if (!run) return;
      if (v === "before") { clear(); show("before", "As it shipped. " + textOf("before")); }
      else playAfter();
    }

    radios.forEach(function (r, i) {
      r.addEventListener("click", function () { select(r.dataset.version, true); });
      r.addEventListener("keydown", function (e) {
        var k = e.key, j = null;
        if (k === "ArrowRight" || k === "ArrowDown") j = (i + 1) % radios.length;
        if (k === "ArrowLeft" || k === "ArrowUp") j = (i - 1 + radios.length) % radios.length;
        if (j === null) return;
        e.preventDefault();
        radios[j].focus();
        select(radios[j].dataset.version, true);
      });
    });

    play.addEventListener("click", function () { select(version, true); });

    if (window.reducedMotion()) {
      // No autoplay: the final state, and a Play button.
      play.textContent = "Play";
    } else {
      requestAnimationFrame(function () { later(function () { if (version === "after") playAfter(); }, 600); });
    }
  }

  /* The result strip, from the review's own JSON and the outage eval's saved results. */
  var strip = document.querySelector(".lp-strip");
  if (strip && window.getReview) {
    window.getReview().then(function (d) {
      var pillars = {};
      (d.pillars || []).forEach(function (p) { pillars[p.pillar_id] = p; });
      var rel = pillars.reliability;
      if (rel && typeof rel.score === "number") {
        fill("reviewed", ". It scored " + rel.pillar_name + " " + rel.score + " of 5");
      }
      var f04 = (d.findings || []).filter(function (f) { return f.finding_id === "F04"; })[0];
      if (f04) {
        var pname = (pillars[f04.pillar] || {}).pillar_name || f04.pillar;
        fill("found", " Finding " + f04.finding_id + ", rated " + f04.severity + ", " + pname + ".");
      }
      var head = window.outageHeadline(d.outage);
      if (head) fill("now", head);
    }).catch(function () { /* the static lines stand on their own */ });
  }
  function fill(key, text) {
    var el = document.querySelector('[data-fill="' + key + '"]');
    if (el) el.textContent = text;
  }
})();
