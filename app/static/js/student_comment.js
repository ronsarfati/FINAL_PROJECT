"use strict";
function show() { /* the form does not change: what is being typed stays */ }

const SENT = {
  sent: "Sent. Your lecturer sees it without your name.",
  wait: "Not sent: please wait a few seconds before writing again.",
  closed: "Not sent: this class has ended.",
};
$("now").onsubmit = async event => {
  event.preventDefault();
  const button = $("now").querySelector("button"), text = $("text").value.trim();
  if (!text || button.disabled) return;
  button.disabled = true;
  $("sent").textContent = "Sending...";
  try {
    const response = await fetch("/student/comment", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({session, text})});
    if (!response.ok) throw new Error();
    const {result} = await response.json();
    $("sent").textContent = SENT[result];
    if (result === "sent") $("text").value = "";
  } catch { $("sent").textContent = "Not sent. Check the connection, then try again."; }
  button.disabled = false;
};
