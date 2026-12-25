import { dateFields } from "./date-fields.js";
import { toast } from "./object-check.js";

const PREPARE_ATTEMPTS = 290;

function setPreparing(button, text) {
  const label = button.querySelector("span:not(.icon)");
  button.dataset.label ??= label.textContent;
  button.querySelector(".button-spinner")?.remove();
  button.disabled = Boolean(text);
  button.classList.toggle("is-loading", Boolean(text));
  label.textContent = text || button.dataset.label;
  if (!text) return;
  const spinner = document.createElement("span");
  spinner.className = "icon button-spinner";
  spinner.style.setProperty("--icon", 'url("/static/icons/spinner.svg")');
  spinner.setAttribute("aria-hidden", "true");
  button.prepend(spinner);
}

async function save(response) {
  const name = (response.headers.get("Content-Disposition") || "").match(/filename="?([^";]+)"?/)?.[1];
  const link = document.createElement("a");
  link.href = URL.createObjectURL(await response.blob());
  link.download = name || "";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

async function answer(url, options) {
  const response = await fetch(url, { cache: "no-store", ...options });
  if (!response.ok) throw new Error();
  return response.json();
}

async function prepared(form) {
  const { id } = await answer(form.action, {
    method: "POST", body: new URLSearchParams(new FormData(form)),
  });
  const address = `${form.dataset.logPrepare}${id}`;
  for (let attempt = 0; attempt < PREPARE_ATTEMPTS; attempt += 1) {
    const { state, filename } = await answer(address, { signal: AbortSignal.timeout(5000) });
    if (state === "failed") throw new Error();
    if (state === "ready") {
      const link = document.createElement("a");
      link.href = `${address}/file`;
      link.download = filename;
      link.click();
      return;
    }
    await new Promise(resolve => setTimeout(resolve, 2000));
  }
  throw new Error();
}

function preparedDownload(form) {
  const button = form.querySelector('button[type="submit"]');
  const words = form.dataset;
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (button.disabled) return;
    setPreparing(button, words.working);
    try {
      await prepared(form);
      toast(words.done, "success");
    } catch {
      toast(words.failed, "error");
    } finally {
      setPreparing(button, "");
    }
  });
}

function downloads(area, form, finished) {
  const submit = form.querySelector('button[type="submit"]');
  const words = area.dataset;
  let request;
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (request) return;
    const controller = new AbortController();
    request = controller;
    setPreparing(submit, words.working);
    try {
      const response = await fetch(form.action, {
        method: "POST", body: new URLSearchParams(new FormData(form)), signal: controller.signal,
      });
      if (!response.ok || !(response.headers.get("Content-Type") || "").startsWith(words.type)) {
        throw new Error();
      }
      await save(response);
      finished();
      toast(words.done, "success");
    } catch {
      if (!controller.signal.aborted) toast(words.failed, "error");
    } finally {
      request = undefined;
      setPreparing(submit, "");
    }
  });
  return () => request?.abort();
}

function chooser(area, form) {
  const summary = area.querySelector("[data-log-summary]");
  const opener = area.querySelector("[data-log-open]");
  const latest = area.querySelector("[data-report-calendar]").dataset.max;
  const chips = [...form.querySelectorAll("[data-log-days]")];
  const press = chosen => {
    for (const chip of chips) chip.setAttribute("aria-pressed", String(chip === chosen));
  };
  const dates = dateFields(area, form, () => press());

  function choosePreset(chip) {
    const start = new Date(`${latest}T12:00:00Z`);
    start.setUTCDate(start.getUTCDate() - Number(chip.dataset.logDays) + 1);
    dates.set(start.toISOString().slice(0, 10), latest);
    press(chip);
  }

  function close() {
    dates.close();
    form.hidden = true;
    summary.hidden = false;
    opener.focus();
  }

  const cancel = downloads(area, form, close);
  const standard = chips.find(chip => chip.dataset.logDays === "7");
  opener.addEventListener("click", () => {
    choosePreset(standard);
    summary.hidden = true;
    form.hidden = false;
    standard.focus();
  });
  form.querySelector("[data-log-cancel]").addEventListener("click", () => {
    cancel();
    close();
  });
  for (const chip of chips) chip.addEventListener("click", () => choosePreset(chip));
}

for (const form of document.querySelectorAll("[data-log-prepare]")) preparedDownload(form);
for (const area of document.querySelectorAll("[data-log-download]")) {
  if (area.matches("form")) downloads(area, area, () => {});
  else chooser(area, area.querySelector("[data-log-form]"));
}
