"use strict";
/* The question of the class the student is in now. */
const $ = id => document.getElementById(id);
const EVERY_MS = 4000;
let before = "", busy = false;

function element(tag, text, className = "") {
  const e = document.createElement(tag);
  e.textContent = text; e.className = className; e.dir = "auto";
  return e;
}

function show(now) {
  $("now").hidden = !now;
  if (!now) return;
  $("course").textContent = now.course;
  const poll = now.poll;
  $("question").textContent = poll ? poll.question : "";
  $("wait").hidden = Boolean(poll);
  $("note").textContent = !poll ? "" : !poll.open ? "The poll has ended. Results of the class:"
    : poll.choice === null ? "Tap your answer. It is anonymous." : "Answer sent. You can change it until the poll ends.";
  $("answers").replaceChildren(...(poll ? poll.options.map((option, i) => {
    if (!poll.open) {
      const total = poll.counts.reduce((a, b) => a + b, 0), bar = element("div", "", "bar"), level = document.createElement("progress");
      Object.assign(level, {max: total || 1, value: poll.counts[i]});
      level.setAttribute("aria-hidden", "true");
      bar.append(element("span", option), element("b", `${total ? Math.round(100 * poll.counts[i] / total) : 0}%`), level);
      return bar;
    }
    const button = element("button", option, poll.choice === i ? "answer" : "answer second");
    button.setAttribute("aria-pressed", poll.choice === i);
    button.onclick = () => vote(poll.id, i);
    return button;
  }) : []));
}

async function vote(poll, choice) {
  if (busy) return;
  busy = true;
  $("note").textContent = "Sending...";
  let sent = false;
  try {
    const response = await fetch("/student/vote", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({poll, choice})});
    sent = response.ok || response.status === 409; // 409: the poll has just ended, the page will say so
  } catch { /* told below */ }
  busy = false; before = "";
  await load();
  if (!sent) $("note").textContent = "Not sent. Check the connection, then tap again.";
}

async function load() {
  if (busy || document.hidden) return;
  try {
    const response = await fetch("/student/live");
    if (!response.ok || busy) return;
    const now = await response.json(), text = JSON.stringify(now);
    if (text !== before) { before = text; show(now); }
  } catch { /* the next try is soon */ }
}
load();
document.addEventListener("visibilitychange", load);
setInterval(load, EVERY_MS);
