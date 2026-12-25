import { dateFields } from "./date-fields.js";
import { toast } from "./object-check.js";

const TYPING_PAUSE = 300;
const REPLACED = ["[data-activity-results]", ".log-picks", "[data-log-download]"];
const area = document.querySelector("[data-activity-filters]");
const dates = area.querySelector("[data-activity-dates]");
const find = area.querySelector("[data-activity-find]");
let timer;
let request;

dateFields(area, dates, () => dates.requestSubmit());

async function filter() {
  request?.abort();
  const controller = new AbortController();
  request = controller;
  const address = `${location.pathname}?${new URLSearchParams(new FormData(find))}`;
  try {
    const response = await fetch(address, { signal: controller.signal, cache: "no-store" });
    if (!response.ok || response.redirected) throw new Error();
    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    for (const part of REPLACED) replace(part, page);
    dates.elements.find.value = find.elements.find.value;
    history.replaceState(null, "", address);
  } catch {
    if (!controller.signal.aborted) toast("Activity couldn’t refresh. Please try again.", "error");
  }
}

function replace(part, page) {
  const current = document.querySelector(part);
  const next = page.querySelector(part);
  if (!current.matches("form")) {
    current.replaceWith(next);
    return;
  }
  for (const field of current.querySelectorAll("input")) field.value = next.elements[field.name].value;
}

find.addEventListener("submit", event => {
  event.preventDefault();
  clearTimeout(timer);
  filter();
});
find.addEventListener("input", () => {
  clearTimeout(timer);
  timer = setTimeout(filter, TYPING_PAUSE);
});
