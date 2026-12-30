"use strict";
/* The class the student is in now. Each page gives its own `show(now)`; `now` is null outside a class. */
const $ = id => document.getElementById(id);
const EVERY_MS = 4000;
let before = "", busy = false, session = 0;

async function load() {
  if (busy || document.hidden) return;
  try {
    const response = await fetch("/student/live");
    if (!response.ok || busy) return;
    const now = await response.json(), text = JSON.stringify(now);
    if (text === before) return;
    before = text;
    session = now ? now.session : 0;
    if ($("outside")) { $("outside").hidden = Boolean(now); $("now").hidden = !now; }
    if (now) $("course").textContent = now.course;
    show(now);
  } catch { /* the next try is soon */ }
}
addEventListener("DOMContentLoaded", load);
document.addEventListener("visibilitychange", load);
setInterval(load, EVERY_MS);
