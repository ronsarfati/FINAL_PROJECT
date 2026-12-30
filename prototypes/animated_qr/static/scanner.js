"use strict";
const $ = id => document.getElementById(id);
const REQUIRED = Number(document.body.dataset.required);
const STUCK_MS = 4000, GIVE_UP_MS = 30000, SIDE = 720;
const MESSAGES = {
  too_old: "Too late: these codes have expired. Scan the live screen.",
  too_spread: "Hold the phone still for a moment, then try again.",
};
const canvas = document.createElement("canvas");
const ctx = canvas.getContext("2d", {willReadFrequently: true});
let stream = null, codes = [], turn = 0, startedAt = 0, changedAt = 0;

function say(text, kind = "") { $("status").textContent = text; $("status").className = kind; }

function stop() {
  stream?.getTracks().forEach(track => track.stop());
  stream = null;
  $("video").hidden = $("bar").hidden = true;
  $("start").hidden = false;
  $("start").textContent = "Scan again";
}

/* Average each pixel with its neighbours: camera grain otherwise hides small codes from jsQR. */
function soften(image) {
  const {data, width, height} = image, row = width * 4;
  for (let y = 0; y < height - 1; y++) for (let x = 0; x < width - 1; x++) {
    const i = y * row + x * 4;
    for (let c = i; c < i + 3; c++) data[c] = (data[c] + data[c + 4] + data[c + row] + data[c + row + 4]) / 4;
  }
  return image;
}

/* One picture out of two is a close-up of the centre: it helps from the back of the room. */
function read(video) {
  const closeUp = turn++ % 2 === 1;
  const crop = Math.min(video.videoWidth, video.videoHeight) / (closeUp ? 2 : 1);
  const side = Math.min(SIDE, Math.round(crop));
  canvas.width = canvas.height = side;
  ctx.drawImage(video, (video.videoWidth - crop) / 2, (video.videoHeight - crop) / 2, crop, crop, 0, 0, side, side);
  const image = ctx.getImageData(0, 0, side, side);
  const found = jsQR((closeUp ? soften(image) : image).data, side, side, {inversionAttempts: "dontInvert"});
  try { return found && new URL(found.data).searchParams.get("k"); } catch { return null; }
}

async function send() {
  const total = Math.round(performance.now() - startedAt);
  const body = JSON.stringify({codes, seat: $("seat").value, total_ms: total});
  stop();
  say("Checking...");
  try {
    const response = await fetch("/api/scan", {method: "POST", headers: {"Content-Type": "application/json"}, body});
    if (!response.ok) throw new Error();
    const answer = await response.json();
    if (answer.accepted) say(`You are checked in (${(total / 1000).toFixed(1)} s).`, "ok");
    else say(MESSAGES[answer.reason] || "These codes were not accepted. Try again.", "no");
  } catch { say("No connection. Try again.", "no"); }
}

function loop() {
  if (!stream) return;
  const now = performance.now();
  if ($("video").videoWidth) {
    const code = read($("video"));
    if (code && !codes.includes(code)) {
      codes.push(code);
      changedAt = now;
      $("bar").value = codes.length;
      say(`${codes.length} of ${REQUIRED} codes read. Keep aiming.`);
      if (codes.length === REQUIRED) return void send();
    }
  }
  if (now - startedAt > GIVE_UP_MS) { stop(); return say("The code could not be read. Move closer and try again.", "no"); }
  if (codes.length && now - changedAt > STUCK_MS) {
    codes = []; $("bar").value = 0;
    say("The code is not moving. Aim at the live screen, not at a photo.", "no");
  }
  setTimeout(loop, 30);
}

$("start").onclick = async () => {
  if (!navigator.mediaDevices?.getUserMedia) return say("The camera needs a secure (https) address.", "no");
  $("start").hidden = true;
  try {
    stream = await navigator.mediaDevices.getUserMedia({audio: false,
      video: {facingMode: "environment", width: {ideal: 1920}, height: {ideal: 1080}}});
    $("video").srcObject = stream;
    $("video").hidden = $("bar").hidden = false;
    await $("video").play();
  } catch { stop(); return say("Please allow the camera for this page, then try again.", "no"); }
  codes = []; $("bar").value = 0; startedAt = changedAt = performance.now();
  say("Aim at the moving code.");
  loop();
};
