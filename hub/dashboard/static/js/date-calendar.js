const format = new Intl.DateTimeFormat("en", { dateStyle: "long", timeZone: "UTC" });

export function dateLabel(iso) {
  return format.format(new Date(`${iso}T12:00:00Z`));
}

export function calendar(dialog, apply) {
  const grid = dialog.querySelector("[data-report-calendar]");
  let first = grid.dataset.from;
  let last = grid.dataset.to;
  let current = new Date(`${first}T12:00:00Z`);
  let selectingEnd = false;
  const { today: localToday, min = "", max = "9999-12-31" } = grid.dataset;
  const month = new Intl.DateTimeFormat("en", { month: "long", year: "numeric", timeZone: "UTC" });

  function paint(focusDate = "") {
    const year = current.getUTCFullYear();
    const index = current.getUTCMonth();
    const offset = (new Date(Date.UTC(year, index, 1)).getUTCDay() + 6) % 7;
    const length = new Date(Date.UTC(year, index + 1, 0)).getUTCDate();
    const days = Array.from({ length }, (_unused, day) => {
      const date = new Date(Date.UTC(year, index, day + 1, 12));
      const iso = date.toISOString().slice(0, 10);
      const picked = iso >= first && iso <= (selectingEnd ? first : last);
      const edge = iso === first || (!selectingEnd && iso === last);
      return `<button type="button" data-day="${iso}" aria-label="${format.format(date)}" aria-pressed="${picked}"${edge ? " data-date-edge" : ""}${iso === localToday ? ' aria-current="date"' : ""}${iso < min || iso > max ? " disabled" : ""}>${day + 1}</button>`;
    });
    const titles = ["M", "T", "W", "T", "F", "S", "S"].map(day => `<span>${day}</span>`).join("");
    grid.innerHTML = `<div class="report-calendar-heading"><button type="button" data-step="-1" aria-label="Previous month">‹</button><strong>${month.format(current)}</strong><button type="button" data-step="1" aria-label="Next month">›</button></div><div class="report-calendar-grid">${titles}${"<span></span>".repeat(offset)}${days.join("")}</div>`;
    const start = new Date(`${first}T12:00:00Z`);
    const end = new Date(`${last}T12:00:00Z`);
    let description = format.format(start);
    if (last !== first) {
      description = start.getUTCFullYear() === end.getUTCFullYear() && start.getUTCMonth() === end.getUTCMonth()
        ? description.replace(/,.*$/, ` to ${end.getUTCDate()}, ${end.getUTCFullYear()}`)
        : `${description} to ${format.format(end)}`;
    }
    dialog.querySelector("[data-report-date-range]").textContent = description;
    if (focusDate) grid.querySelector(`[data-day="${focusDate}"]`)?.focus();
  }

  grid.onclick = (event) => {
    const step = event.target.closest("[data-step]");
    if (step) {
      current = new Date(Date.UTC(current.getUTCFullYear(), current.getUTCMonth() + Number(step.dataset.step), 1, 12));
      paint();
      grid.querySelector(`[data-step="${step.dataset.step}"]`).focus();
      return;
    }
    const day = event.target.closest("[data-day]")?.dataset.day;
    if (!day) return;
    if (!selectingEnd) { first = day; last = day; }
    else if (day < first) { last = first; first = day; }
    else last = day;
    selectingEnd = !selectingEnd;
    paint(day);
  };
  dialog.querySelector("form").onsubmit = (event) => {
    event.preventDefault();
    dialog.close();
    apply(first, last);
  };
  paint();
}
