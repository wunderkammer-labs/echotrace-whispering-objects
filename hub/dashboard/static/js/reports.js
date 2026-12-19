const surface = document.querySelector("[data-reports]");
const detail = document.querySelector("[data-journey]");
const contents = surface?.querySelector("[data-report-content]");
const returnKey = "reports-return";
let params = new URLSearchParams();
let applied = new URLSearchParams();
let request;
let requestCount = 0;
let savedHtml;
let preparing = "";
let filterTimer;
let restoring = false;

function notify(message, tone = "success") {
  document.dispatchEvent(new CustomEvent("toast", { detail: { message, tone } }));
}

function swipe() {
  for (const scroll of document.querySelectorAll("[data-report-scroll]")) {
    const hint = scroll.closest(".report-table-wrap")?.nextElementSibling;
    if (hint?.hasAttribute("data-report-swipe")) hint.hidden = scroll.scrollWidth <= scroll.clientWidth;
  }
}
window.addEventListener("resize", swipe);
swipe();

function set(key, value) {
  params.delete(key);
  if (value && value !== "all") params.set(key, value);
  if (key === "range" || key === "language") {
    params.delete("object-page");
    params.delete("journey-page");
  } else if (key.startsWith("object-") && key !== "object-page") {
    params.delete("object-page");
  } else if (key.startsWith("journey-") && key !== "journey-page") {
    params.delete("journey-page");
  }
}

function configureMenus(reset = false) {
  for (const menu of contents.querySelectorAll("[data-report-language]")) {
    const all = menu.querySelector("[data-report-all]");
    const options = [...menu.querySelectorAll("input[value]")];
    if (reset) {
      const values = applied.getAll(menu.dataset.reportLanguage);
      all.checked = !values.length;
      for (const option of options) {
        option.checked = values.includes(option.value) || (all.checked && menu.dataset.reportLanguage === "language");
      }
    }
    const initial = options.some(option => option.checked);
    all.indeterminate = menu.dataset.reportLanguage === "language" && initial && !all.checked;
    if (reset) continue;
    all.addEventListener("change", () => {
      all.checked = true;
      all.indeterminate = false;
      options.forEach((option) => { option.checked = menu.dataset.reportLanguage === "language"; });
    });
    for (const option of options) {
      option.addEventListener("change", () => {
        const count = options.filter((item) => item.checked).length;
        if (!count) option.checked = true;
        all.checked = menu.dataset.reportLanguage === "language" && options.every((item) => item.checked);
        all.indeterminate = menu.dataset.reportLanguage === "language" && !all.checked;
      });
    }
    menu.addEventListener("toggle", () => {
      if (menu.open || !menu.isConnected) return;
      const key = menu.dataset.reportLanguage;
      const previous = params.getAll(key);
      const values = all.checked ? [] : options.filter((option) => option.checked).map((option) => option.value);
      if (previous.join() === values.join()) return;
      set(key, "");
      values.forEach((value) => params.append(key, value));
      refresh(true, `[data-report-language="${key}"] summary`);
    });
  }
}

function scrollPositions() {
  return [...contents.querySelectorAll("[data-report-scroll]")].map(table => table.scrollLeft);
}

function restoreScroll(positions) {
  contents.querySelectorAll("[data-report-scroll]").forEach((table, index) => {
    table.scrollLeft = positions[index] ?? 0;
  });
}

function editing() {
  return Boolean(contents.querySelector("details[open],dialog[open]")) ||
    Boolean(filterTimer && document.activeElement?.matches("[data-report-find], input, textarea, select"));
}

async function refresh(interaction = false, focus = "") {
  if (!contents || document.hidden) return;
  if (!interaction && (request || editing() || restoring)) return;
  request?.abort();
  const controller = new AbortController();
  const selection = new URLSearchParams(interaction ? params : applied);
  const active = document.activeElement;
  request = controller;
  const number = ++requestCount;
  try {
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(8000)]);
    const response = await fetch(`/api/reports?${selection}`, { signal, cache: "no-store" });
    if (number !== requestCount) return;
    if (response.status === 401) { location.assign("/login?reason=expired"); return; }
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    const focused = document.activeElement;
    const moved = focused !== active && Boolean(focused && contents.contains(focused));
    if (number !== requestCount || !contents.isConnected || (!interaction && (editing() || moved))) return;
    applied = selection;
    if (result.html === savedHtml) return;
    savedHtml = result.html;
    const controls = "button, summary, a, input, [data-report-scroll], .report-bar-column[tabindex]";
    const previous = [...contents.querySelectorAll(controls)].indexOf(active);
    const horizontal = scrollPositions();
    contents.innerHTML = result.html;
    configureMenus();
    exportLabel();
    restoreScroll(horizontal);
    const target = focus ? contents.querySelector(focus) : contents.querySelectorAll(controls)[previous];
    if (target && (focus || previous >= 0)) target.focus({ preventScroll: true });
    swipe();
  } catch (error) {
    if (interaction && !controller.signal.aborted) {
      params = new URLSearchParams(applied);
      const field = contents.querySelector("[data-report-find]");
      if (field) field.value = applied.get("object-find") ?? "";
      configureMenus(true);
      notify(error.message || "Reports couldn’t refresh. Please try again.", "error");
    }
  } finally {
    if (request === controller) request = null;
  }
}

function calendar(dialog, trigger) {
  const grid = dialog.querySelector("[data-report-calendar]");
  let first = grid.dataset.from;
  let last = grid.dataset.to;
  let current = new Date(`${first}T12:00:00Z`);
  let selectingEnd = false;
  const localToday = grid.dataset.today;
  const format = new Intl.DateTimeFormat("en", { dateStyle: "long", timeZone: "UTC" });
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
      return `<button type="button" data-day="${iso}" aria-label="${format.format(date)}" aria-pressed="${picked}"${edge ? " data-date-edge" : ""}${iso === localToday ? ' aria-current="date"' : ""}>${day + 1}</button>`;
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
    set("range", "custom");
    set("from", first);
    set("to", last);
    dialog.close();
    refresh(true, `[data-report-dates="${trigger.dataset.reportDates}"]`);
  };
  paint();
}

function exportLabel() {
  const menu = contents.querySelector("[data-report-export]");
  if (!menu) return;
  const label = menu.querySelector("summary");
  label.setAttribute("aria-busy", String(Boolean(preparing)));
  label.querySelector("[data-export-idle]").hidden = Boolean(preparing);
  const status = label.querySelector("[data-export-status]");
  status.hidden = !preparing;
  status.lastElementChild.textContent = preparing === "pdf" ? "Preparing report…" : "Preparing data…";
}

async function download(kind, button) {
  if (preparing) return;
  const menu = button.closest("details");
  menu.open = false;
  menu.querySelector("summary").focus({ preventScroll: true });
  preparing = kind;
  exportLabel();
  let failure = kind === "pdf" ? "The report couldn’t be prepared. Try again in a moment."
    : "The data couldn’t be prepared. Try again in a moment.";
  try {
    const data = new URLSearchParams(applied);
    const range = contents.querySelector("[data-report-calendar]");
    if (range) {
      data.set("from", range.dataset.from);
      data.set("to", range.dataset.to);
      data.set("fixed", "1");
    }
    data.set("csrf", surface.dataset.csrf);
    const started = await fetch(`/reports/export/${kind}`, { method: "POST", body: data });
    if (!started.ok) {
      const result = await started.json().catch(() => null);
      if (result?.error) failure = result.error;
      throw new Error();
    }
    const { id } = await started.json();
    for (let attempt = 0; attempt < 100; attempt += 1) {
      await new Promise((resolve) => setTimeout(resolve, 2000));
      const response = await fetch(`/api/reports/export/${id}`, { cache: "no-store", signal: AbortSignal.timeout(5000) });
      if (!response.ok) throw new Error();
      const state = await response.json();
      if (state.state === "failed") throw new Error();
      if (state.state === "ready") {
        const file = await fetch(`/api/reports/export/${id}/file`);
        if (!file.ok) throw new Error();
        const href = URL.createObjectURL(await file.blob());
        const link = document.createElement("a");
        link.href = href;
        link.download = state.filename;
        link.click();
        setTimeout(() => URL.revokeObjectURL(href), 15000);
        notify(kind === "pdf" ? "Report downloaded." : "Data downloaded.");
        return;
      }
    }
    throw new Error();
  } catch {
    notify(failure, "error");
  } finally {
    preparing = "";
    exportLabel();
  }
}

if (surface) {
  configureMenus();
  const returning = new URLSearchParams(location.search).has("return");
  const saved = returning ? sessionStorage.getItem(returnKey) : null;
  sessionStorage.removeItem(returnKey);
  if (returning) history.replaceState(null, "", "/reports");
  if (saved) {
    const state = JSON.parse(saved);
    for (const [key, value] of new URLSearchParams(state.params)) params.append(key, value);
    restoring = true;
    refresh(true).then(() => {
      restoring = false;
      restoreScroll(state.horizontal ?? []);
      window.scrollTo(0, state.y);
      [...contents.querySelectorAll("[data-report-return]")].find((link) => link.href === state.href)?.focus({ preventScroll: true });
    });
  }

  surface.addEventListener("click", (event) => {
    const trigger = event.target.closest("button, a, [data-tooltip-open], .report-bar-column");
    if (preparing && event.target.closest("[data-report-export] summary")) event.preventDefault();
    const detailLink = event.target.closest("[data-report-return]");
    if (detailLink) {
      sessionStorage.setItem(returnKey, JSON.stringify({ params: applied.toString(), y: scrollY, href: detailLink.href, horizontal: scrollPositions() }));
    }
    if (!trigger) return;
    if (trigger.dataset.param) {
      set(trigger.dataset.param, trigger.dataset.value);
      refresh(true, `[data-param="${trigger.dataset.param}"][data-value="${trigger.dataset.value}"]`);
    } else if (trigger.dataset.sortObject) {
      const key = trigger.dataset.sortObject;
      const reverse = params.get("object-sort") === key && params.get("object-direction") !== "desc";
      set("object-sort", key);
      set("object-direction", reverse ? "desc" : "asc");
      refresh(true, `[data-sort-object="${key}"]`);
    } else if (trigger.hasAttribute("data-clear-objects")) {
      for (const key of ["object-find", "object-chip", "object-language", "object-page"]) params.delete(key);
      refresh(true, "[data-report-find]");
    } else if (trigger.hasAttribute("data-clear-journeys")) {
      for (const key of ["journey-chip", "journey-language", "journey-page"]) params.delete(key);
      refresh(true, '#report-journeys [data-param="journey-chip"]');
    } else if (trigger.hasAttribute("data-report-dates")) {
      const dialog = surface.querySelector("[data-date-dialog]");
      if (dialog.open) {
        dialog.close();
        return;
      }
      const field = trigger.getBoundingClientRect();
      const page = surface.getBoundingClientRect();
      const x = Math.max(0, Math.min(field.left - page.left, page.width - 312));
      dialog.style.setProperty("--date-x", `${x}px`);
      dialog.style.setProperty("--date-y", `${field.bottom - page.top + 6}px`);
      calendar(dialog, trigger);
      dialog.show();
      trigger.setAttribute("aria-expanded", "true");
      dialog.querySelector("[data-date-edge]")?.focus({ preventScroll: true });
      dialog.addEventListener("close", () => {
        trigger.setAttribute("aria-expanded", "false");
        if (dialog.contains(document.activeElement)) trigger.focus({ preventScroll: true });
      }, { once: true });
    } else if (trigger.dataset.reportDownload) {
      download(trigger.dataset.reportDownload, trigger);
    } else if (trigger.classList.contains("report-bar-column") && trigger.hasAttribute("tabindex")) {
      const wasOpen = trigger.hasAttribute("data-tooltip-open");
      surface.querySelectorAll("[data-tooltip-open]").forEach((bar) => bar.removeAttribute("data-tooltip-open"));
      if (!wasOpen) trigger.setAttribute("data-tooltip-open", "");
    }
  });

  surface.addEventListener("input", (event) => {
    if (!event.target.hasAttribute("data-report-find")) return;
    const field = event.target;
    clearTimeout(filterTimer);
    filterTimer = setTimeout(() => {
      filterTimer = null;
      set("object-find", field.value);
      refresh(true, "[data-report-find]");
    }, 300);
  });

  surface.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      const dialog = surface.querySelector("[data-date-dialog][open]");
      if (dialog) {
        dialog.close();
        surface.querySelector('[data-report-dates][aria-expanded="true"]')?.focus();
      }
      surface.querySelectorAll("details[open]").forEach((menu) => { menu.open = false; menu.querySelector("summary").focus(); });
      surface.querySelectorAll("[data-tooltip-open]").forEach((bar) => bar.removeAttribute("data-tooltip-open"));
    }
  });
}

document.addEventListener("click", (event) => {
  const dialog = surface?.querySelector("[data-date-dialog][open]");
  if (dialog && !event.composedPath().includes(dialog) && !event.target.closest("[data-report-dates]")) {
    dialog.close();
  }
  surface?.querySelectorAll("details[open]").forEach((menu) => {
    if (!menu.contains(event.target)) menu.open = false;
  });
});

let detailReading = false;
async function updateJourney() {
  if (!detail || document.hidden || detailReading || detail.contains(document.activeElement)) return;
  detailReading = true;
  try {
    const response = await fetch(`/api/reports/journeys/${encodeURIComponent(detail.dataset.journey)}`, {
      cache: "no-store", signal: AbortSignal.timeout(8000),
    });
    if (response.ok) {
      const data = await response.json();
      const node = detail.querySelector("[data-journey-content]");
      if (node.innerHTML.trim() !== data.html.trim()) node.innerHTML = data.html;
      swipe();
    }
  } finally {
    detailReading = false;
  }
}

function tick() {
  if (surface) refresh();
  if (detail) updateJourney().catch(() => {});
}
if (surface || detail) {
  window.setInterval(tick, 5000);
  document.addEventListener("visibilitychange", tick);
}
