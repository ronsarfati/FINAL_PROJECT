"use strict";
const $ = id => document.getElementById(id);
const QUIET = 4; // white modules around the code, needed by scanners
let frames = new Map(), period = 500, offset = 0, shown = null;

async function load() {
  try {
    const sent = Date.now();
    const data = await (await fetch("/projector/frames")).json();
    offset = data.now_ms - (sent + Date.now()) / 2;
    period = data.period_ms;
    $("period").value = period;
    frames = new Map(data.frames.map(f => [f.slot, f.rows]));
  } catch { /* the animation goes on with the codes already received */ }
}

function draw() {
  const slot = Math.floor((Date.now() + offset) / period);
  const rows = frames.get(slot);
  $("warn").textContent = rows ? "" : "Connection to the server lost";
  if (rows && slot !== shown) {
    const canvas = $("qr"), size = rows.length + 2 * QUIET, scale = 12;
    canvas.width = canvas.height = size * scale;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = "#000";
    rows.forEach((row, y) => [...row].forEach((cell, x) => {
      if (cell === "1") ctx.fillRect((x + QUIET) * scale, (y + QUIET) * scale, scale, scale);
    }));
    shown = slot;
  }
  requestAnimationFrame(draw);
}

async function results() {
  try {
    const list = await (await fetch("/projector/results")).json();
    const good = list.filter(r => r.accepted).length;
    if (list.length) $("rate").textContent = `${good} accepted out of ${list.length}`;
    $("rows").replaceChildren(...list.map(r => {
      const tr = document.createElement("tr");
      for (const text of [r.time, r.phone, r.seat, r.accepted ? "accepted" : r.reason,
        (r.total_ms / 1000).toFixed(1) + " s", r.period_ms / 1000 + " s"]) tr.insertCell().textContent = text;
      tr.cells[3].className = r.accepted ? "ok" : "no";
      return tr;
    }));
  } catch { /* retried in a second */ }
}

$("period").onchange = async e => {
  await fetch("/projector/period", {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({period_ms: Number(e.target.value)})});
  await load();
};
load().then(draw);
setInterval(load, 3000);
setInterval(results, 1000);
