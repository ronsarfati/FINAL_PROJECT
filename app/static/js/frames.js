"use strict";
/* Green frames over a class photo. A frame is [x, y, width, height, 1 if added by hand], as fractions of the picture. */
function drawFrames(svg, frames) {
  svg.setAttribute("viewBox", "0 0 1 1");
  svg.setAttribute("preserveAspectRatio", "none");
  svg.replaceChildren(...frames.map(frame => {
    const box = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    ["x", "y", "width", "height"].forEach((name, i) => box.setAttribute(name, frame[i]));
    return box;
  }));
}
