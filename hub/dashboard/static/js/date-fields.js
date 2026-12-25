import { calendar, dateLabel } from "./date-calendar.js";

const PICKER_WIDTH = 312;
const PICKER_GAP = 6;

export function dateFields(area, form, picked) {
  const picker = area.querySelector("[data-log-picker]");
  const grid = picker.querySelector("[data-report-calendar]");
  const buttons = [...form.querySelectorAll("[data-log-date]")];
  const { from, to } = form.elements;

  function set(first, last) {
    from.value = first;
    to.value = last;
    for (const button of buttons) {
      const label = dateLabel(form.elements[button.dataset.logDate].value);
      button.querySelector("span").textContent = label;
      button.setAttribute("aria-label", `${button.dataset.logDate === "from" ? "From" : "To"}, ${label}`);
    }
  }

  function open(button) {
    const field = button.getBoundingClientRect();
    const edge = area.getBoundingClientRect();
    const left = Math.min(field.left - edge.left, edge.width - PICKER_WIDTH);
    picker.style.setProperty("--date-x", `${Math.max(0, left)}px`);
    picker.style.setProperty("--date-y", `${field.bottom - edge.top + PICKER_GAP}px`);
    grid.dataset.from = from.value;
    grid.dataset.to = to.value;
    calendar(picker, (first, last) => {
      set(first, last);
      button.focus();
      picked();
    });
    picker.show();
    button.setAttribute("aria-expanded", "true");
    picker.querySelector("[data-date-edge]")?.focus({ preventScroll: true });
    picker.addEventListener("close", () => button.setAttribute("aria-expanded", "false"), { once: true });
  }

  for (const button of buttons) {
    button.addEventListener("click", () => {
      if (picker.open) picker.close();
      else open(button);
    });
  }
  area.addEventListener("keydown", event => {
    if (event.key !== "Escape" || !picker.open) return;
    const button = buttons.find(item => item.getAttribute("aria-expanded") === "true");
    picker.close();
    button?.focus();
  });
  document.addEventListener("click", event => {
    const path = event.composedPath();
    if (picker.open && !path.includes(picker) && !buttons.some(item => path.includes(item))) picker.close();
  });
  set(from.value, to.value);
  return { set, close: () => picker.close() };
}
