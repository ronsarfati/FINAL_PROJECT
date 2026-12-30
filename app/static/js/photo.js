"use strict";
const $ = id => document.getElementById(id);
const URL_ = document.body.dataset.session;
const SHOWN = 3600, SENT = 2000; // pixels: sharp on this screen, lighter for the server
const canvas = $("picture");
let frames = [], found = 0, history = [], zoom = 1, takenAt = 0, saving = Promise.resolve();

function say(text, kind = "") { $("status").textContent = text; $("status").className = `status ${kind}`; }

function draw(picture, target, side) {
  const scale = Math.min(1, side / Math.max(picture.width, picture.height));
  target.width = Math.round(picture.width * scale);
  target.height = Math.round(picture.height * scale);
  target.getContext("2d").drawImage(picture, 0, 0, target.width, target.height);
}

function show() {
  drawFrames($("frames"), frames);
  $("heads").textContent = frames.length;
  const added = frames.filter(f => f[4]).length, removed = found - (frames.length - added);
  $("detail").textContent = [`${found} found`, added && `${added} added`, removed && `${removed} removed`].filter(Boolean).join(", ");
  $("undo").disabled = !history.length;
}

/* One save after the other, so that the last count always wins. */
function save() {
  const body = JSON.stringify({frames, at: takenAt});
  say("Saving...");
  saving = saving.then(async () => {
    try {
      const response = await fetch(`${URL_}/heads`, {method: "POST", headers: {"Content-Type": "application/json"}, body});
      if (response.status === 409) return void say("This photo was deleted or replaced. Reload the page.", "no");
      if (!response.ok) throw new Error();
      say("Saved.", "ok");
    } catch { say("Not saved. Check the connection, then tap again.", "no"); }
  });
}

function change(next) { history.push(frames); frames = next; show(); save(); }

/* A new frame takes the size of the closest faces: people at the back are smaller. */
function frameAt(x, y) {
  const near = [...frames].sort((a, b) => Math.hypot(a[0] - x, a[1] - y) - Math.hypot(b[0] - x, b[1] - y)).slice(0, 3).sort((a, b) => a[2] - b[2]);
  const [, , w, h] = near.length ? near[near.length >> 1] : [0, 0, .04, .05 * canvas.width / canvas.height];
  return [...[x - w / 2, y - h / 2, w, h].map(v => Math.round(v * 1e5) / 1e5), 1];
}

$("frames").onclick = event => {
  const area = $("frames").getBoundingClientRect();
  const x = (event.clientX - area.left) / area.width, y = (event.clientY - area.top) / area.height;
  const hit = frames.filter(([a, b, w, h]) => x >= a && x <= a + w && y >= b && y <= b + h)
    .sort((a, b) => Math.hypot(a[0] + a[2] / 2 - x, a[1] + a[3] / 2 - y) - Math.hypot(b[0] + b[2] / 2 - x, b[1] + b[3] / 2 - y))[0];
  change(hit ? frames.filter(f => f !== hit) : [...frames, frameAt(x, y)]);
};
$("undo").onclick = () => { frames = history.pop(); show(); save(); };

/* Zoom around the middle of what is on the screen; a finger moves the photo. */
function setZoom(value) {
  const view = $("view"), before = zoom;
  zoom = Math.min(8, Math.max(1, value));
  const middle = [view.scrollLeft + view.clientWidth / 2, view.scrollTop + view.clientHeight / 2].map(v => v * zoom / before);
  $("sheet").style.width = `${zoom * 100}%`;
  view.scrollTo(middle[0] - view.clientWidth / 2, middle[1] - view.clientHeight / 2);
  $("wider").disabled = zoom === 1; $("closer").disabled = zoom === 8;
}
/* Start on the group: ceilings and tables take half of a class photo. */
function showGroup() {
  setZoom(1);
  if (!frames.length) return;
  const left = Math.min(...frames.map(f => f[0])), right = Math.max(...frames.map(f => f[0] + f[2]));
  const top = Math.min(...frames.map(f => f[1])), bottom = Math.max(...frames.map(f => f[1] + f[3]));
  setZoom(Math.min(4, .85 / Math.max(right - left, bottom - top)));
  const view = $("view"), sheet = $("sheet");
  view.scrollTo((left + right) / 2 * sheet.clientWidth - view.clientWidth / 2, (top + bottom) / 2 * sheet.clientHeight - view.clientHeight / 2);
}
$("closer").onclick = () => setZoom(zoom * 1.6);
$("wider").onclick = () => setZoom(zoom / 1.6);

function open(answer) {
  frames = answer.frames; found = answer.found; takenAt = answer.at; history = [];
  $("result").hidden = false; $("intro").hidden = true;
  $("pick").firstChild.textContent = "Take another photo";
  showGroup(); show();
}

$("file").onchange = async () => {
  const file = $("file").files[0];
  $("file").value = ""; // the same photo can be chosen again
  if (!file) return;
  $("pick").classList.add("off"); $("file").disabled = true; $("result").hidden = true;
  say("Looking for faces...");
  try {
    let picture;
    try { picture = await createImageBitmap(file); } catch { throw new Error("This photo could not be read. Try another one."); }
    draw(picture, canvas, SHOWN);
    const small = document.createElement("canvas");
    draw(picture, small, SENT);
    picture.close();
    const body = await new Promise(resolve => small.toBlob(resolve, "image/jpeg", .88)); // a fresh picture: no place or date inside
    const response = await fetch(`${URL_}/faces`, {method: "POST", headers: {"Content-Type": "image/jpeg"}, body});
    if (response.status === 401) return void location.assign("/lecturer/login");
    const answer = await response.json();
    if (!response.ok) throw new Error(answer.error);
    open(answer);
    say("Saved.", "ok");
  } catch (problem) {
    say(problem instanceof TypeError || problem instanceof SyntaxError ? "No connection. Try again." : problem.message, "no");
  } finally { $("pick").classList.remove("off"); $("file").disabled = false; }
};

/* The photo already kept for this session can still be corrected. */
async function reopen() {
  say("Opening the photo...");
  try {
    const [picture, answer] = await Promise.all([`${URL_}/photo.jpg`, `${URL_}/faces`].map(async (url, i) => {
      const response = await fetch(url);
      if (!response.ok) throw new Error();
      return i ? response.json() : createImageBitmap(await response.blob());
    }));
    draw(picture, canvas, SHOWN);
    open(answer);
    say("");
  } catch { say("The photo could not be opened. Reload the page.", "no"); }
}
if (document.body.dataset.kept) reopen();
