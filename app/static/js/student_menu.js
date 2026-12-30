"use strict";
function show(now) {
  $("where").hidden = !now;
  const waiting = now?.poll?.open && now.poll.choice === null;
  $("poll").textContent = waiting ? "New question!" : now?.poll && !now.poll.open ? "See the results" : "Answer your lecturer";
  $("poll").classList.toggle("new", Boolean(waiting));
}
