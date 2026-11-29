/* About buttons: an accessible disclosure for the review pages (plan 03-SITE_DESIGN.md 3.3).

   Used only on the new and changed pages; the older pages keep infotips.js and common.js's .info
   popover. Markup: <button type="button" class="about" data-about="key" data-label="what it is about">

   - The panel is inserted right after its button, so it is next in reading and tab order, with an
     id the button points at through aria-controls. It is not a dialog and does not trap focus.
   - The copy is set with textContent, never innerHTML.
   - It closes on Escape (focus returns to the button), on a click outside, and when focus leaves
     both the button and the panel.
   - On a phone or any coarse pointer it is a bottom sheet over a scrim, with a 48px Close button
     that takes focus. Elsewhere it is a small panel under the button, repositioned on scroll and
     resize so it never drifts from what it explains.

   Every text is 35 words or fewer (tests/test_pages.py counts them). */

(function () {
  "use strict";

  var COPY = {
    versions: "Switch between Tally as it shipped and Tally after the fix. Both get the same question during the same simulated AWS outage.",
    outage_example: "For this example the proof service is treated as down. AWS itself is running normally. It shows what each version does when its checker cannot answer.",
    held: "Tally keeps the answer instead of saying it. She hears that it could not be checked yet. When the check passes, she gets the proved answer.",
    not_checked: "The proof did not run, so nobody knows whether this answer follows the rules. As it shipped, Tally said it anyway.",
    wa_skill: "A skill from the Agent Toolkit for AWS. Run in Claude Code, it read Tally's code and account against every current AWS Well-Architected best practice and wrote a report.",
    proof: "The federal meal rules, written as logic a computer can check. Amazon Bedrock Automated Reasoning proves an answer against them before she hears it.",
    play_again: "Plays the example again from the start: the question, the held answer, then the checked reply. It is scripted from recorded replies and calls nothing.",
    reviewed_by: "The builder ran the AWS Well-Architected Review skill in Claude Code. It reads code against current AWS best practice and rates each one, with a risk level.",
    found: "A finding, quoted from the report the skill wrote. It sits in the report's own Do First list.",
    now_measured: "Results from a test that injected each failure into both versions. Generated from a saved run, not typed by hand.",
    review_report: "The text the AWS Well-Architected Review skill produced for Tally, quoted as written.",
    severity: "How serious the report rates a finding: Critical, High, Medium or Low, from its impact and how likely it is.",
    scorecard: "How the skill rated each pillar of the AWS Well-Architected Framework, from 1 to 5. The counts show how many best practices it found in each state.",
    do_first: "The report sorts its findings by importance and effort. Do First means high importance and low effort: the ones to fix within a week.",
    brief: "What the builder told the skill before it started: the workload, how critical it is, and the worry to look at first.",
    run_meta: "The run's own record: when it ran, how many best practice pages it read from the live framework, and how it fetched them.",
    flagged_lanes: "The same failed check, followed step by step through the code as it shipped and the code after the fix.",
    diff: "The lines of src/tally/tools/prove.py that changed. A minus marks a line removed, a plus marks a line added.",
    history: "The October commits, from the repository's own history. The failure was seen then; only its label was fixed.",
    question: "What a child care provider would ask at the table. Type your own, in plain words.",
    facts: "The facts she gave, one short sentence each, such as the meal and the number on the label. The checker reads only these.",
    answer: "The draft answer an agent wants to say. Tally checks it against the federal meal rules before she hears it.",
    clear_fields: "Empties the three fields so you can type a question of your own. The outage choice stays as it is.",
    outage_choice: "Pick what goes wrong with the proof service. Throttled means too many requests. Unreachable means no reply. Slow means a reply after 8 seconds. Permission removed means access was taken away.",
    run_both: "Sends your question to Tally as it shipped and to Tally after the fix, under the same outage, so you can compare what each one does.",
    rate_limit: "Each visitor gets ten runs a minute, so the live proof service is shared fairly. After that the page says how long to wait.",
    end_outage: "Brings the simulated service back. Watch the held answer get checked and delivered.",
    attempt: "A failed check is retried a few times, waiting a little longer each time, so a short AWS hiccup never reaches her.",
    retry: "Sends the same question again. Nothing you typed is lost.",
    measured: "Results from a test that injected each failure into both versions. Generated from a saved run, not typed by hand.",
    regraded: "The Well-Architected Review skill, run a second time after the fix. The table shows the skill's own status for each best practice in both runs.",
    recount: "Run this from the repository root to print every number in this section from the saved results.",
    debate_concluded: "Two models argued the answer and a third decided. This is what the third one said.",
    then_solver: "Automated Reasoning checks the same answer against the rules written as logic. It is a proof, not an opinion.",
    debate_picker: "Pick any of the 30 questions to see what the debating agents concluded in October, and what the solver said about it.",
    request_tabs: "The same request as a terminal command or as Python. Both call the outage demo with the simulator's current fields.",
    copy_request: "Copies a ready-to-run command with your question already filled in. No key is needed for the demo.",
    run_request: "Sends the request above from this page to the live demo API and shows exactly what came back.",
    response: "The raw reply from the API. The verdict field says proved, contradicts, needs one fact, or held.",
    held_shape: "What a caller gets when the proof cannot run: HTTP 503, a Retry-After header and verdict HELD, so no caller can mistake it for a pass.",
    strands_hook: "Strands Agents is the agent framework Tally uses. This hook proves every answer after the agent writes it, and hands you any answer it could not prove.",
    identity: "The review's next step for access: one central sign-in service instead of keys the app mints for itself.",
    theme: "Light, dark, or follow your device.",
    theme_quick: "Switches between the light and dark theme. The footer also offers following your device.",
    index: "Jump to any part of this page. The sections follow the order of the story: the finding, the gap, the fix, the measurement.",

    // What runs behind this: one line each, plain words first and the name after.
    stack_toolkit: "The kit of skills and tools AWS publishes for coding agents. It gave Claude Code the review skill, live AWS documentation and read-only account access.",
    stack_skill: "The skill that read Tally's code against every current AWS best practice, rated each one and named the gap this page is about.",
    stack_mcp: "The connection the coding agent used to fetch the skill and the live Well-Architected Framework pages. MCP is the Model Context Protocol.",
    stack_claude_code: "The coding agent that ran the review in a terminal, read the code and wrote the report.",
    stack_ar: "Checks an answer against the federal meal rules, written as logic. A proof, not a second opinion. Amazon Bedrock Guardrails, Automated Reasoning checks.",
    stack_bedrock: "Hosts the models that read the plate photograph and draft her answers.",
    stack_strands: "The open source agent framework that runs the day agent, the evening pipeline and the proof hook.",
    stack_agentcore: "Remembers what she has already answered, and computes the month's claim in a sandbox. Amazon Bedrock AgentCore Memory and Code Interpreter.",
    stack_apprunner: "Hosts the web app, and rechecks held questions on her next message and before the evening summary.",
    stack_lambda: "The proof as a small service any agent can call over HTTPS, deployed with AWS SAM.",
    stack_s3: "Keeps a write-once copy of every proof receipt for three years, so nobody can change one later. Amazon S3 with Object Lock.",
    stack_alarms: "Counts held answers and sends an alert when proofs keep failing, so a hold is never silent. Amazon CloudWatch and Amazon SNS.",
    stack_rulebook: "Lets other agents read the exact rules Tally applies, over the Model Context Protocol."
  };
  window.ABOUT_COPY = COPY;

  var seq = 0;
  var open = null; // { btn, panel, scrim }

  function sheetMode() {
    return window.matchMedia("(max-width: 640px), (pointer: coarse)").matches;
  }

  function place() {
    if (!open || open.sheet) return;
    var r = open.btn.getBoundingClientRect();
    var p = open.panel;
    var w = p.offsetWidth;
    var left = Math.max(16, Math.min(r.left - 12, window.innerWidth - w - 16));
    var below = r.bottom + 8;
    var top = below + p.offsetHeight > window.innerHeight - 8 ? Math.max(8, r.top - p.offsetHeight - 8) : below;
    p.style.left = left + "px";
    p.style.top = top + "px";
  }

  function close(returnFocus) {
    if (!open) return;
    var o = open;
    open = null;
    o.btn.setAttribute("aria-expanded", "false");
    o.btn.removeAttribute("aria-controls");
    o.panel.remove();
    if (o.scrim) o.scrim.remove();
    document.documentElement.classList.remove("about-sheet-open");
    if (returnFocus) o.btn.focus();
  }

  function show(btn) {
    close(false);
    var key = btn.getAttribute("data-about");
    var text = COPY[key] || btn.getAttribute("data-text") || "";
    var id = btn.dataset.aboutId || (btn.dataset.aboutId = "about-" + (++seq));
    var sheet = sheetMode();

    var panel = document.createElement("span");
    panel.className = "about-panel" + (sheet ? " sheet" : "");
    panel.id = id;
    var label = document.createElement("span");
    label.className = "about-title";
    label.textContent = btn.getAttribute("data-label") || "";
    var body = document.createElement("span");
    body.className = "about-text";
    body.textContent = text;
    var shut = document.createElement("button");
    shut.type = "button";
    shut.className = "about-close";
    shut.textContent = "Close";
    shut.addEventListener("click", function () { close(true); });
    if (label.textContent) panel.appendChild(label);
    panel.appendChild(body);
    panel.appendChild(shut);

    var scrim = null;
    if (sheet) {
      scrim = document.createElement("span");
      scrim.className = "about-scrim";
      scrim.setAttribute("aria-hidden", "true");
      scrim.addEventListener("click", function () { close(true); });
      document.body.appendChild(scrim);
      document.documentElement.classList.add("about-sheet-open");
    }
    btn.insertAdjacentElement("afterend", panel);
    btn.setAttribute("aria-expanded", "true");
    btn.setAttribute("aria-controls", id);
    open = { btn: btn, panel: panel, scrim: scrim, sheet: sheet };
    place();
    if (sheet) shut.focus();
  }

  document.addEventListener("click", function (e) {
    var btn = e.target.closest && e.target.closest("button.about");
    if (btn) {
      e.preventDefault();
      if (open && open.btn === btn) { close(false); return; }
      show(btn);
      return;
    }
    if (open && !open.panel.contains(e.target)) close(false);
  });

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && open) { e.preventDefault(); close(true); }
  });

  // Focus leaving both the button and its panel closes it. relatedTarget is null when focus goes to
  // the page itself, which also counts as leaving.
  document.addEventListener("focusout", function (e) {
    if (!open) return;
    var to = e.relatedTarget;
    if (!(e.target === open.btn || open.panel.contains(e.target))) return;
    if (to && (to === open.btn || open.panel.contains(to))) return;
    // A click on the scrim or the page moves focus to nothing first; the click handler closes it.
    if (!to) return;
    close(false);
  });

  var queued = false;
  function requeue() {
    if (queued || !open) return;
    queued = true;
    requestAnimationFrame(function () {
      queued = false;
      if (!open) return;
      // The pointer can change kind between a resize and the next one (a laptop folded to a tablet).
      if (open.sheet !== sheetMode()) { var b = open.btn; show(b); return; }
      place();
    });
  }
  window.addEventListener("resize", requeue);
  window.addEventListener("scroll", requeue, { passive: true });

  function mount(root) {
    (root || document).querySelectorAll("button.about").forEach(function (b) {
      if (b.dataset.aboutMounted) return;
      b.dataset.aboutMounted = "1";
      b.type = "button";
      b.setAttribute("aria-expanded", "false");
      if (!b.getAttribute("aria-label")) b.setAttribute("aria-label", "About " + (b.getAttribute("data-label") || "this"));
      if (!b.textContent.trim()) b.textContent = "i";
    });
  }

  // For content rendered after load.
  window.about = function (key, label) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = "about";
    b.setAttribute("data-about", key);
    b.setAttribute("data-label", label);
    b.dataset.aboutMounted = "1";
    b.setAttribute("aria-expanded", "false");
    b.setAttribute("aria-label", "About " + label);
    b.textContent = "i";
    return b;
  };
  window.MountAbout = mount;
  document.addEventListener("DOMContentLoaded", function () { mount(); });
})();
