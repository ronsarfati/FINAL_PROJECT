"use strict";
const $ = id => document.getElementById(id);
const URL_ = document.body.dataset.url, TITLE = document.title;
let before = "";

function button(comment, text, action) {
  const b = document.createElement("button");
  b.textContent = text; b.className = "second";
  b.setAttribute("aria-label", `${text}: ${comment.text}`);
  b.onclick = async () => {
    b.disabled = true;
    try { await fetch(`${URL_}/${comment.id}/${action}`, {method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"}); }
    catch { /* the list shows what the server really has */ }
    b.disabled = false;
    load();
  };
  return b;
}

function card(comment) {
  const box = document.createElement("div"), text = document.createElement("p"), time = document.createElement("span"), actions = document.createElement("div");
  box.className = "card comment"; text.textContent = comment.text; text.dir = "auto";
  time.className = "hint"; time.textContent = new Date(comment.at * 1000).toLocaleTimeString("en-GB", {hour: "2-digit", minute: "2-digit"});
  actions.className = "row";
  const buttons = comment.answered ? [button(comment, "Put back", "reopen"), button(comment, "Delete for good", "delete")] : [button(comment, "Answered", "answer")];
  const group = document.createElement("div");
  group.className = "actions"; group.append(...buttons);
  actions.append(time, group);
  box.append(text, actions);
  return box;
}

async function load() {
  try {
    const response = await fetch(`${URL_}/live`);
    if (!response.ok) throw new Error();
    const list = await response.json(), text = JSON.stringify(list);
    $("warn").hidden = true;
    if (text === before) return; // redraw only on change: buttons keep the focus
    before = text;
    const waiting = list.filter(c => !c.answered), old = list.filter(c => c.answered);
    document.title = waiting.length ? `(${waiting.length}) ${TITLE}` : TITLE;
    $("waiting").replaceChildren(...waiting.map(card));
    $("answered").replaceChildren(...old.map(card));
    $("empty").hidden = waiting.length > 0;
    $("old").hidden = !old.length;
    $("count").textContent = old.length;
  } catch { $("warn").hidden = false; }
}
load();
setInterval(load, 2000);
