"use strict";
const $ = id => document.getElementById(id);

async function load() {
  try {
    const response = await fetch(document.body.dataset.live);
    if (!response.ok) throw new Error();
    const {poll, present} = await response.json();
    if (!poll) return void location.reload(); // ended from another screen
    const total = poll.counts.reduce((a, b) => a + b, 0);
    $("answered").textContent = total;
    $("present").textContent = present;
    document.querySelectorAll("#results .bar").forEach((bar, i) => {
      const n = poll.counts[i];
      bar.querySelector(".n").textContent = n;
      bar.querySelector(".percent").textContent = `${total ? Math.round(100 * n / total) : 0}%`;
      Object.assign(bar.querySelector("progress"), {max: total || 1, value: n});
    });
    $("warn").hidden = true;
  } catch { $("warn").hidden = false; }
}
/* Hidden at first: students would follow the majority shown on the big screen. */
$("reveal").onclick = () => {
  const show = $("results").hidden;
  $("results").hidden = !show; $("choices").hidden = show;
  $("reveal").textContent = show ? "Hide results" : "Show results now";
};
setInterval(load, 2000);
