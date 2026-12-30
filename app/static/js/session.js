"use strict";
const $ = id => document.getElementById(id);
const URL_ = document.body.dataset.session, TITLE = document.title;
const REASONS = {
  far: "outside the zone", vague: "location not precise enough", no_position: "no location", denied: "location not allowed on the phone",
  not_listed: "not on the class list", same_phone: "same phone as another student", lecturer: "set by you", ok: "",
};
let before = "";

const far = m => m >= 1000 ? `${m / 1000} km` : `${m} m`;
const time = s => new Date(s * 1000).toLocaleTimeString("en-GB", {hour: "2-digit", minute: "2-digit"});

function element(tag, text, className = "") {
  const e = document.createElement(tag);
  e.textContent = text; e.className = className; e.dir = "auto";
  return e;
}

function decideButton(student, present) {
  const button = element("button", present ? "Mark present" : "Mark absent", "second");
  button.setAttribute("aria-label", `${button.textContent}: ${student.name}`);
  button.onclick = async () => {
    button.disabled = true;
    try {
      await fetch(`${URL_}/students`, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({email: student.email, present})});
    } catch { /* the list shows what the server really has */ }
    button.disabled = false;
    load();
  };
  return button;
}

function show(students) {
  const count = status => students.filter(s => s.status === status).length;
  $("present").textContent = count("present");
  $("review").textContent = count("review");
  const byHand = students.filter(s => s.status === "present" && s.reason === "lecturer").length;
  $("by_hand").textContent = byHand;
  $("scanned").textContent = count("present") - byHand;
  $("missing").textContent = students.length - count("present") - count("review");
  $("empty").hidden = students.length > 0;

  const outside = students.filter(s => s.outside_at && s.reason !== "lecturer");
  document.title = outside.length ? `(${outside.length}) ${TITLE}` : TITLE;
  $("alerts").replaceChildren(...outside.map(s => {
    const box = element("div", "", "alert");
    const later = s.status === "present" ? " Later scanned from the room." : "";
    box.append(element("span", `${s.name} scanned at ${time(s.outside_at)} from outside the zone, about ${far(s.outside_m)} away.${later}`));
    if (s.status !== "present") box.append(decideButton(s, true));
    return box;
  }));

  $("rows").replaceChildren(...students.map(s => {
    const row = document.createElement("tr"), status = document.createElement("td"), action = document.createElement("td");
    const word = {present: "Present", review: "To check", refused: s.reason === "lecturer" ? "Absent" : "Refused"}[s.status] || "Absent";
    const why = [REASONS[s.reason], s.reason === "far" || s.reason === "vague" ? `about ${far(s.distance_m)}` : "", s.at ? time(s.at) : ""];
    status.append(element("b", word, s.status || "refused"), element("span", why.filter(Boolean).join(", "), "hint"));
    if (s.status !== "present") action.append(decideButton(s, true));
    if (s.status === "present" || s.status === "review") action.append(" ", decideButton(s, false));
    row.append(element("td", s.name), element("td", s.email, "mail"), status, action);
    return row;
  }));
}

async function showPhoto(photo, present) {
  $("photo").hidden = !photo;
  if (!photo) return;
  const gap = photo.heads - present, people = Math.abs(gap) === 1 ? "person" : "people";
  const result = gap === 0 ? "The two numbers match." : gap > 0 ? `${gap} more ${people} on the photo: some may not have scanned.`
    : `${-gap} ${people} missing on the photo: check who is really here.`;
  $("compare").textContent = `Class photo at ${time(photo.at)}: ${photo.heads} counted, ${present} present. ${result}`;
  $("kept").hidden = !photo.kept;
  if (!photo.kept) return;
  const address = `${URL_}/photo.jpg?${photo.at}`; // a new photo has a new address
  if ($("picture").getAttribute("src") !== address) $("picture").src = address;
  try { drawFrames($("frames"), (await (await fetch(`${URL_}/faces`)).json()).frames); } catch { /* the photo stays, without frames */ }
}

async function load() {
  try {
    const response = await fetch(`${URL_}/live`);
    if (!response.ok) throw new Error();
    const data = await response.json(), text = JSON.stringify([data.students, data.photo]);
    $("warn").hidden = true;
    $("comments").textContent = data.comments ? `\u00a0(${data.comments})` : "";
    if (text !== before) { before = text; show(data.students); showPhoto(data.photo, data.students.filter(s => s.status === "present").length); } // redraw only on change: buttons keep the focus
  } catch { $("warn").hidden = false; }
}
load();
setInterval(load, 2000);
