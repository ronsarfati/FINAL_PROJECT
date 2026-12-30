"use strict";
const $ = id => document.getElementById(id);
const QUIET = 4; // white modules around the code, needed by scanners
let frames = new Map(), period = 500, offset = 0, shown = null;

async function load() {
  try {
    const sent = Date.now();
    const response = await fetch(document.body.dataset.frames);
    if (!response.ok) return;
    const data = await response.json();
    if (data.closed) return void location.assign(document.body.dataset.after);
    offset = data.now_ms - (sent + Date.now()) / 2;
    period = data.period_ms;
    $("present").textContent = data.present;
    frames = new Map(data.frames.map(f => [f.slot, f.rows]));
  } catch { /* the animation goes on with the codes already received */ }
}

function draw() {
  const slot = Math.floor((Date.now() + offset) / period);
  const rows = frames.get(slot);
  $("warn").hidden = Boolean(rows);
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
load().then(draw);
setInterval(load, 3000);
