/* Try it: recorded answers, or the live demo server. */
(() => {
  const LIVE = "https://larkmoor-demo.denmarkeast.cloudapp.azure.com/lead-demo/";
  const $ = (id) => document.getElementById(id), out = document.querySelector(".out"), send = document.querySelector("#write button");
  const titles = { "kitchen-now": "New kitchen, $45,000", es: "A bathroom, in Spanish", "budget-low": "A kitchen for $4,000", roof: "A roof, not our work",
    "q-financing": "Asks about financing", "other-complaint": "A complaint", "spam-seo": "Advertising" };
  const none = { other: "No automatic reply. Your team gets this message in Telegram.", spam: "No reply. The message is marked as spam.", lead: "No reply was written." };
  let turn = 0;
  const show = (r) => {
    const a = r.answer, lead = a.kind === "lead";
    out.classList.remove("waiting");
    out.classList.toggle("hot", r.grade === "hot");
    $("points").textContent = r.score;
    $("grade").textContent = lead ? `of 100, ${r.grade} lead` : a.kind === "spam" ? "spam" : "for a person";
    $("why").replaceChildren(...r.reasons.map((t) => Object.assign(document.createElement("li"), { textContent: t })));
    $("subject").textContent = a.reply_body ? a.reply_subject : "What happens next";
    $("body").textContent = a.reply_body || none[a.kind];
  };
  const buttons = window.EXAMPLES.map((r) => {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = titles[r.id];
    b.onclick = () => {
      turn++;
      send.disabled = false;
      buttons.forEach((x) => x.setAttribute("aria-pressed", x === b));
      $("msg").value = r.message;
      show(r);
      $("state").textContent = `Recorded answer, ${r.seconds.toFixed(1)} s`;
    };
    return b;
  });
  $("picks").append(...buttons);
  buttons[0].click();
  $("msg").oninput = () => { buttons.forEach((x) => x.setAttribute("aria-pressed", false)); $("state").textContent = ""; };
  $("write").onsubmit = async (e) => {
    e.preventDefault();
    const mine = ++turn;
    send.disabled = true;
    out.classList.add("waiting");
    $("state").textContent = "Claude is reading…";
    let text = "The live demo did not answer. The recorded examples still work.";
    try {
      const r = await fetch(LIVE, { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: $("msg").value }), signal: AbortSignal.timeout(40000) });
      const d = await r.json();
      if (mine !== turn) return;
      if (r.ok) { show(d); text = `Live answer, ${d.seconds.toFixed(1)} s`; } else text = d.text || text;
    } catch { if (mine !== turn) return; }
    send.disabled = false;
    out.classList.remove("waiting");
    $("state").textContent = text;
  };
})();

/* Replay of one lead. The first part is the recorded example "kitchen-now", with a shortened reply. */
(() => {
  const steps = [
    ["msg me", "", "Hi, we just bought a house in Round Rock and want the whole kitchen redone. Budget is around $45,000 and we'd like to start next week if you can. I own the place alone so I can decide right away."],
    ["act", "Saves the lead", "Before anything else, so it cannot get lost"],
    ["act", "Claude reads it, rules score it", "95 of 100: fits our work, starts now, budget fits, decides alone, in our area"],
    ["msg bot", "", "Hi Megan,\n\nThank you for reaching out about renovating your kitchen in Round Rock. […] Could you tell us roughly which parts of the kitchen you want changed, such as cabinets, countertops or layout, and whether the kitchen is ready for work to begin? […]"],
    ["own", "Hot lead, 95 of 100", "Megan Ortiz, website\nFull kitchen renovation in Round Rock, budget about 45,000 dollars"],
    ["act", "Adds a row to the Google Sheet", "With the score and the reasons for it"],
    ["act", "2 days later: no answer yet", "Sends the first follow-up, in working hours only"],
    ["msg bot", "", "Hi Megan,\n\nJust checking that my last email reached you. Is there anything you would like to ask before you decide?"],
    ["msg me", "", "Sorry, busy week. Cabinets and countertops. Can we talk on Thursday?"],
    ["act", "Stops all follow-ups", "The customer answered, so a person takes over"],
    ["own", "Megan Ortiz replied", "Sorry, busy week. Cabinets and countertops. Can we talk on Thursday?"],
    ["act", "Your team writes “won” in the sheet", "The Monday report counts it"],
  ];
  const root = document.querySelector("#replay"), bar = root.querySelector("input"), play = root.querySelector("button");
  const nodes = steps.map(([kind, a, b]) => {
    const e = document.createElement("div");
    e.className = kind;
    if (a) { const t = document.createElement("b"); t.textContent = a; e.append(t, b); } else e.textContent = b;
    root.querySelector(`[data-pane=${kind.startsWith("msg") ? "chat" : kind}]`).append(e);
    return e;
  });
  bar.max = steps.length;
  let timer = null;
  const show = (n) => { bar.value = n; nodes.forEach((e, i) => e.classList.toggle("gone", i >= n)); };
  const stop = () => { clearInterval(timer); timer = null; play.textContent = +bar.value >= steps.length ? "Play again" : "Play"; };
  const start = () => {
    if (+bar.value >= steps.length) show(0);
    play.textContent = "Pause";
    timer = setInterval(() => { show(+bar.value + 1); if (+bar.value >= steps.length) stop(); }, 1900);
  };
  play.onclick = () => (timer ? stop() : start());
  bar.oninput = () => { stop(); show(+bar.value); };
  window.showStep = show;  // used to record the video
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) { show(steps.length); stop(); return; }
  show(1);
  new IntersectionObserver((seen, o) => { if (seen[0].isIntersecting) { o.disconnect(); if (!window.noAutoplay) start(); } }, { threshold: .4 }).observe(root.querySelector(".panes"));
})();
