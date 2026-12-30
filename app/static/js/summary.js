"use strict";
const {url, most, writing} = document.body.dataset, form = document.getElementById("write");

if (writing) setInterval(async () => {
  try {
    const response = await fetch(`${url}/live`);
    if (response.ok && !(await response.json()).writing) location.replace(url);
  } catch { /* the next try is soon */ }
}, 3000);

if (form) {
  const status = document.getElementById("status"), go = document.getElementById("go"), pdf = document.getElementById("pdf");
  form.onsubmit = event => {
    const size = [...pdf.files].reduce((sum, file) => sum + file.size, 0);
    let problem = "";
    if (size > most) problem = `These files are too big: ${Math.ceil(size / 1048576)} MB. The most is ${Math.floor(most / 1048576)} MB.`;
    else if (!pdf.files.length && !form.notes.value.trim()) problem = "Choose a PDF or write some notes.";
    status.className = problem ? "status no" : "status";
    status.textContent = problem || "Sending...";
    if (problem) event.preventDefault(); else go.disabled = true;
  };
  addEventListener("pageshow", () => { go.disabled = false; }); // back from the next page
}
