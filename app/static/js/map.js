"use strict";
/* A small map (OpenStreetMap pictures): the pin stays in the middle, the map moves under it. */
const map = document.getElementById("map"), form = map.closest("form"), SIZE = 256;
let zoom = 17, x, y; // centre, as a fraction of the world map

const toX = lon => (lon + 180) / 360;
const toY = lat => (1 - Math.asinh(Math.tan(lat * Math.PI / 180)) / Math.PI) / 2;
const lonOf = () => x * 360 - 180;
const latOf = () => Math.atan(Math.sinh(Math.PI * (1 - 2 * y))) * 180 / Math.PI;

function draw() {
  const world = SIZE * 2 ** zoom, left = x * world - map.clientWidth / 2, top = y * world - map.clientHeight / 2;
  const wanted = new Map();
  for (let i = Math.floor(left / SIZE); i * SIZE < left + map.clientWidth; i++)
    for (let j = Math.max(0, Math.floor(top / SIZE)); j * SIZE < top + map.clientHeight && j < 2 ** zoom; j++)
      wanted.set(`${zoom}/${(i % 2 ** zoom + 2 ** zoom) % 2 ** zoom}/${j}`, [i * SIZE - left, j * SIZE - top]);
  const tiles = document.getElementById("tiles");
  for (const image of [...tiles.children]) if (!wanted.has(image.dataset.key)) image.remove();
  const have = new Map([...tiles.children].map(image => [image.dataset.key, image]));
  for (const [key, [px, py]] of wanted) {
    let image = have.get(key);
    if (!image) {
      image = new Image(); image.alt = ""; image.dataset.key = key;
      image.src = `https://tile.openstreetmap.org/${key}.png`;
      tiles.append(image);
    }
    image.style.transform = `translate(${Math.round(px)}px, ${Math.round(py)}px)`;
  }
  const metresPerPixel = 40075016 * Math.cos(latOf() * Math.PI / 180) / world;
  const zone = document.getElementById("zone");
  zone.style.width = zone.style.height = `${2 * Number(map.dataset.radius) / metresPerPixel}px`;
  form.lat.value = latOf().toFixed(6);
  form.lon.value = lonOf().toFixed(6);
}

function move(dx, dy) {
  const world = SIZE * 2 ** zoom;
  x = (x + dx / world + 1) % 1;
  y = Math.min(.999, Math.max(.001, y + dy / world));
  draw();
}
function go(lat, lon) { x = toX(lon); y = toY(lat); draw(); }
function setZoom(value) { zoom = Math.min(19, Math.max(3, value)); draw(); }

let last = null;
map.addEventListener("pointerdown", e => { if (e.target.closest("button, a")) return; last = [e.clientX, e.clientY]; map.setPointerCapture(e.pointerId); });
map.addEventListener("pointermove", e => { if (last) { move(last[0] - e.clientX, last[1] - e.clientY); last = [e.clientX, e.clientY]; } });
for (const end of ["pointerup", "pointercancel"]) map.addEventListener(end, () => { last = null; });
map.addEventListener("keydown", e => {
  const step = {ArrowLeft: [-40, 0], ArrowRight: [40, 0], ArrowUp: [0, -40], ArrowDown: [0, 40]}[e.key];
  if (step && e.target === map) { e.preventDefault(); move(...step); }
});
document.getElementById("closer").onclick = () => setZoom(zoom + 1);
document.getElementById("wider").onclick = () => setZoom(zoom - 1);
document.getElementById("here").onclick = () => {
  const status = document.getElementById("here-status");
  if (!navigator.geolocation) { status.textContent = "Not available on this device."; return; }
  status.textContent = "Looking...";
  navigator.geolocation.getCurrentPosition(
    p => { go(p.coords.latitude, p.coords.longitude); status.textContent = `Found, give or take ${Math.round(p.coords.accuracy)} m. Check the pin.`; },
    () => { status.textContent = "Not found. Move the map by hand."; }, {enableHighAccuracy: true, timeout: 10000});
};
window.addEventListener("resize", draw);
go(Number(map.dataset.lat), Number(map.dataset.lon));
