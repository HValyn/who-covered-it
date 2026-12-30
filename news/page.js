// The page works without this file. It adds search, filters and "2 hours ago".
"use strict";

const HOUR = 3600 * 1000;
const items = [...document.querySelectorAll(".item")];
const search = document.getElementById("search");
const buttons = [...document.querySelectorAll("[data-show]")];
let region = "";

function ago(date) {
  const minutes = Math.max(0, Math.round((Date.now() - date) / 60000));
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 48) return hours === 1 ? "1 hour ago" : `${hours} hours ago`;
  return `${Math.round(hours / 24)} days ago`;
}

function showTimes() {
  const times = [...document.querySelectorAll("time")];
  for (const time of times) {
    const date = new Date(time.dateTime);
    time.textContent = ago(date);
    time.title = date.toLocaleString();
  }
  document.getElementById("stale").hidden = Date.now() - new Date(times[0].dateTime) < 6 * HOUR;
}

function filter() {
  const wanted = search.value.toLowerCase().split(/\s+/).filter(Boolean);
  let shown = 0;
  for (const item of items) {
    const text = [...item.querySelectorAll("a, .source")].map((part) => part.textContent).join(" ").toLowerCase();
    const match = item.dataset.region.split(" ").includes(region || item.dataset.region.split(" ")[0]) && wanted.every((word) => text.includes(word));
    item.hidden = !match;
    shown += match;
  }
  for (const section of document.querySelectorAll("section")) {
    const inside = [...section.querySelectorAll(".item")];
    section.hidden = inside.length > 0 && inside.every((item) => item.hidden);
  }
  document.getElementById("none").hidden = shown > 0;
}

search.addEventListener("input", filter);
for (const button of buttons) {
  button.addEventListener("click", () => {
    region = button.dataset.show;
    for (const other of buttons) other.setAttribute("aria-pressed", String(other === button));
    filter();
  });
}
document.getElementById("tools").hidden = false;
showTimes();
setInterval(showTimes, 60000);
