"use strict";
const $ = id => document.getElementById(id);
const REQUIRED = Number(document.body.dataset.required);
const STUCK_MS = 4000, GIVE_UP_MS = 30000, SIDE = 720;
const RETRY = {
  closed: "This session has ended.",
  too_old: "Too late: these codes have expired. Scan the live screen.",
  too_spread: "Hold the phone still for a moment, then try again.",
};
const RESULTS = {
  present: ["You are present.", "ok"],
  refused: ["Not accepted: you seem to be outside the classroom. If you are in class, tell your lecturer.", "no"],
  review: ["Scanned. Your lecturer will check it.", "wait"],
};
const REVIEW = {
  denied: "Scanned, but without your location: your lecturer will check it.",
  no_position: "Scanned, but without your location: your lecturer will check it.",
  vague: "Scanned, but your location is not precise enough: your lecturer will check it.",
  not_listed: "Scanned, but you are not on the class list: your lecturer will check it.",
  same_phone: "Scanned, but this phone already checked in another student: your lecturer will check it.",
};
const canvas = document.createElement("canvas");
const ctx = canvas.getContext("2d", {willReadFrequently: true});
let stream = null, position = null, denied = false, session = 0, codes = [], turn = 0, startedAt = 0, changedAt = 0;

function say(text, kind = "") { $("status").textContent = text; $("status").className = `status ${kind}`; }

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
  try {
    const url = new URL(found.data), code = url.searchParams.get("k"), id = Number(url.pathname.match(/^\/s\/(\d+)$/)[1]);
    if (id !== session) { session = id; codes = []; }
    return code;
  } catch { return null; } // no code in this picture, or a code that is not ours
}

async function send() {
  const body = JSON.stringify({session, codes, position, denied});
  stop();
  say("Checking...");
  try {
    const response = await fetch("/api/check-in", {method: "POST", headers: {"Content-Type": "application/json"}, body});
    if (response.status === 401) return void location.assign("/student/login");
    if (!response.ok) throw new Error();
    const answer = await response.json();
    if (answer.status === "retry") return say(RETRY[answer.reason] || "These codes were not accepted. Try again.", "no");
    const [text, kind] = RESULTS[answer.status];
    if (answer.reason === "lecturer" && answer.status === "refused") return say("Your lecturer marked you absent.", "no");
    say(REVIEW[answer.reason] || text, kind);
    $("next").hidden = answer.status === "refused"; // questions of the lecturer appear there
    if (answer.status === "present") $("start").hidden = true;
  } catch { say("No connection. Try again.", "no"); }
}

/* Read before the camera starts: the codes expire in seconds, so nothing may slow down their sending. */
function locate() {
  return new Promise(resolve => {
    denied = false;
    if (!navigator.geolocation) return resolve(null);
    navigator.geolocation.getCurrentPosition(
      p => resolve({lat: p.coords.latitude, lon: p.coords.longitude, accuracy: p.coords.accuracy}),
      error => { denied = error.code === 1; resolve(null); }, {enableHighAccuracy: true, timeout: 10000, maximumAge: 30000});
  });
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

/* After a refusal, browsers ask again only on a fresh page: the button reloads it and asks at once.
   If that fails too, the phone's own settings block it. A website cannot open them, so the steps are shown. */
const askedAgain = location.hash === "#ask";
if (askedAgain) history.replaceState(null, "", location.pathname);
function askAgain() { location.hash = "ask"; location.reload(); }

function noLocation() {
  $(denied ? "allow" : "start").hidden = $("without").hidden = false;
  $("start").textContent = "Try again";
  if (!denied) return say("Your location was not found. Move near a window, or turn on Wi-Fi, and try again.", "no");
  if (askedAgain) $(/iPhone|iPad|Macintosh/.test(navigator.userAgent) ? "help-iphone" : "help-android").hidden = false;
  say(askedAgain ? "Your phone settings block the location. Change them once, then tap the button."
    : "Your location is needed to confirm that you are in class. Tap the button, then Allow.", "no");
}

async function start(withLocation) {
  if (!navigator.mediaDevices?.getUserMedia) return say("The camera needs a secure (https) address.", "no");
  $("start").hidden = $("allow").hidden = $("without").hidden = $("help-iphone").hidden = $("help-android").hidden = true;
  if (withLocation) {
    say("Finding your location...");
    position = await locate();
    if (!position) return noLocation();
  }
  try {
    stream = await navigator.mediaDevices.getUserMedia({audio: false,
      video: {facingMode: "environment", width: {ideal: 1920}, height: {ideal: 1080}}});
    $("video").srcObject = stream;
    $("video").hidden = $("bar").hidden = false;
    await $("video").play();
  } catch { stop(); return say("Please allow the camera for this page, then try again.", "no"); }
  codes = []; session = 0; $("bar").value = 0; startedAt = changedAt = performance.now();
  say("Aim at the moving code.");
  loop();
}
$("start").onclick = () => start(true);
$("allow").onclick = askAgain;
$("without").onclick = () => start(false); // the lecturer then decides
if (askedAgain) start(true);
else navigator.permissions?.query({name: "geolocation"}).then(({state}) => {
  if (state !== "granted" && !stream) $("start").textContent = "Allow my location and scan";
}).catch(() => {}); // older phones: the button keeps its usual name
