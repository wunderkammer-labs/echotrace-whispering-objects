const root = document.querySelector("[data-routine]");
const content = root.querySelector("[data-routine-content]");
const error = root.querySelector("[data-routine-error]");
const dialog = root.querySelector("#close-exhibit-dialog");
const base = `/routines/${root.dataset.routine}-exhibit`;
const isClose = root.dataset.routine === "close";
const interrupted = isClose
  ? "The gallery check didn’t finish. Nothing is checked in. Please try again."
  : "The object check didn’t finish. Please try again.";
const failure = isClose
  ? "The exhibit didn’t close. Nothing was changed. Please try again."
  : "The exhibit didn’t open. Please try again.";
let batch = "";
let proof = "";
let dialogProof = "";
let timer;
let reading;
let changing = false;
let previousHtml;
let page = 1;
let uncertain = false;
let finished = false;
let failures = 0;
const MAX_STATUS_FAILURES = 3;

function retryDelay() {
  return Math.min(1000 * 2 ** Math.max(failures - 1, 0), 4000);
}

function setButtonLoading(button, loading, text) {
  if (!button) return;
  button.classList.toggle("is-loading", loading);
  let spinner = button.querySelector(".button-spinner");
  if (loading && !spinner) {
    spinner = document.createElement("span");
    spinner.className = "icon button-spinner";
    spinner.style.setProperty("--icon", 'url("/static/icons/spinner.svg")');
    spinner.setAttribute("aria-hidden", "true");
    button.prepend(spinner);
  } else if (!loading && spinner) {
    spinner.remove();
  }
  if (text !== undefined) {
    const label = button.querySelector("span:not(.icon)");
    if (label) label.textContent = text;
    else button.textContent = text;
  }
}

function sticky() {
  const footer = content.querySelector(".routine-final");
  if (!footer?.previousElementSibling) return;
  const preceding = footer.previousElementSibling.getBoundingClientRect();
  const stuck = preceding.bottom + 48 + footer.offsetHeight > innerHeight;
  const bottom = scrollY + innerHeight >= document.documentElement.scrollHeight - 2;
  const released = footer.hasAttribute("data-stuck") && !stuck;
  footer.toggleAttribute("data-stuck", stuck);
  if (bottom && released) window.scrollTo(0, document.documentElement.scrollHeight);
}

function note(node, text) {
  if (!node) return;
  node.textContent = text;
  node.hidden = !text;
}

function paginate() {
  const items = [...content.querySelectorAll("[data-routine-item]")];
  const previous = content.querySelector("[data-routine-previous]");
  if (!previous) return;
  page = Math.min(page, Math.max(1, Math.ceil(items.length / 10)));
  const start = (page - 1) * 10;
  const end = Math.min(start + 10, items.length);
  items.forEach((item, index) => { item.hidden = index < start || index >= end; });
  previous.disabled = page === 1;
  content.querySelector("[data-routine-next]").disabled = end === items.length;
  const range = end > start + 1 ? `${start + 1}–${end}` : end;
  content.querySelector("[data-routine-count]").textContent = `Showing ${range} of ${items.length}`;
  sticky();
}

function paint(result) {
  proof = result.proof;
  finished = Boolean(result.complete);
  const time = root.querySelector("[data-routine-time]");
  if (time) time.textContent = result.complete ? `Checks ran at ${result.checked_at}.` : "Checking now.";
  if (result.html === previousHtml) return;
  previousHtml = result.html;
  const opened = new Set(
    [...content.querySelectorAll("details[open]")].map((row) => row.dataset.object),
  );
  const focused = document.activeElement;
  const focusRow = focused.closest?.("details")?.dataset.object;
  const focusControl = ["routineCheck", "routineConfirm", "routineNext", "routinePrevious"]
    .find((key) => focused.dataset[key] !== undefined);
  content.innerHTML = result.html;
  for (const row of content.querySelectorAll("details[data-object]")) {
    row.open = opened.has(row.dataset.object);
  }
  paginate();
  sticky();
  const selector = focusRow ? `details[data-object="${CSS.escape(focusRow)}"] summary` : null;
  if (selector) content.querySelector(selector)?.focus({ preventScroll: true });
  else if (focusControl) {
    const attr = focusControl.replace(/[A-Z]/g, (letter) => `-${letter.toLowerCase()}`);
    content.querySelector(`[data-${attr}]`)?.focus({ preventScroll: true });
  }
}

function halt(text) {
  clearTimeout(timer);
  batch = "";
  proof = "";
  finished = false;
  failures = 0;
  note(error, text);
  const confirm = content.querySelector("[data-routine-confirm]");
  if (confirm) confirm.disabled = true;
  if (!isClose) {
    const retry = content.querySelector("[data-routine-check]");
    retry.disabled = false;
    setButtonLoading(retry, false, "Check objects");
  }
}

async function read(force = false) {
  if (!batch || reading || changing || uncertain || (!force && (document.hidden || dialog?.open))) {
    return;
  }
  const id = batch;
  const controller = new AbortController();
  reading = controller;
  clearTimeout(timer);
  try {
    const response = await fetch(`/api${base}/status/${encodeURIComponent(id)}`, {
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(4000)]),
      cache: "no-store",
    });
    if (id !== batch || controller.signal.aborted) return;
    if (response.status >= 400 && response.status < 500) {
      halt(interrupted);
      return;
    }
    if (!response.ok) throw new Error("status request failed");
    failures = 0;
    paint(await response.json());
  } catch {
    if (!controller.signal.aborted && id === batch) {
      failures += 1;
      if (failures >= MAX_STATUS_FAILURES) halt(interrupted);
    }
  } finally {
    if (reading === controller) reading = null;
    if (
      batch && !finished && !dialog?.open && !document.hidden && failures < MAX_STATUS_FAILURES
    ) {
      timer = setTimeout(read, failures ? retryDelay() : 1000);
    }
  }
}

async function start() {
  if (changing) return;
  changing = true;
  reading?.abort();
  reading = null;
  batch = "";
  finished = false;
  failures = 0;
  clearTimeout(timer);
  note(error, "");
  for (const item of content.querySelectorAll("[data-routine-check], [data-routine-confirm]")) {
    item.disabled = true;
  }
  const retry = content.querySelector("[data-routine-check]");
  if (retry) setButtonLoading(retry, true, "Checking…");
  const request = crypto.randomUUID();
  let response = null;
  for (let attempt = 0; attempt < 2; attempt += 1) {
    try {
      response = await fetch(`${base}/check`, {
        method: "POST",
        body: new URLSearchParams({ csrf: root.dataset.csrf, request }),
        signal: AbortSignal.timeout(5000),
      });
      if ((response.status >= 400 && response.status < 500) || response.ok) break;
      response = null;
    } catch {
      response = null;
    }
    if (attempt === 0) await new Promise((resolve) => setTimeout(resolve, 300));
  }
  try {
    if (!response || !response.ok) throw new Error();
    batch = (await response.json()).batch;
  } catch {
    halt(interrupted);
  } finally {
    changing = false;
    read();
  }
}

function coverage() {
  note(dialog?.querySelector("[data-dialog-coverage]"),
    content.querySelector("[data-gallery-coverage]")?.textContent ?? "");
}

async function post(proof, ms) {
  return fetch(`${base}/confirm`, {
    method: "POST",
    body: new URLSearchParams({ csrf: root.dataset.csrf, proof }),
    signal: AbortSignal.timeout(ms),
  });
}

async function confirm(button, submittedProof) {
  if (changing || !submittedProof) return;
  changing = true;
  reading?.abort();
  reading = null;
  clearTimeout(timer);
  const warning = dialog?.querySelector("[data-dialog-warning]") ?? error;
  const label = button.querySelector("span:not(.icon)")?.textContent ?? button.textContent;
  button.disabled = true;
  setButtonLoading(button, true, isClose ? "Closing…" : "Opening…");
  note(warning, "");
  try {
    let response;
    try {
      response = await post(submittedProof, 8000);
    } catch {
      response = await post(submittedProof, 6000);
    }
    const result = await response.json();
    if (response.ok) {
      location.assign(result.location);
      return;
    }
    uncertain = false;
    changing = false;
    if (result.state === "changed") {
      await read(true);
      dialogProof = proof;
      coverage();
      note(warning, isClose
        ? "The list changed while this was open. Nothing is checked in. Please check the updated list and close again."
        : "Check the objects again before opening the exhibit.");
      dialog?.querySelector('[value="cancel"]').focus();
    } else if (result.state === "interrupted") {
      dialogProof = "";
      halt(interrupted);
      note(warning, interrupted);
    } else {
      note(warning, failure);
    }
  } catch {
    uncertain = true;
    note(warning, failure);
  } finally {
    changing = false;
    setButtonLoading(button, false, label);
    button.disabled = !(isClose ? dialogProof : proof);
    if (!dialog?.open && batch && !finished && !uncertain && failures < MAX_STATUS_FAILURES) {
      timer = setTimeout(read, failures ? retryDelay() : 1000);
    }
  }
}

root.addEventListener("click", (event) => {
  if (event.target.closest("[data-routine-check]")) start();
  if (event.target.closest("[data-routine-previous]")) { page -= 1; paginate(); }
  if (event.target.closest("[data-routine-next]")) { page += 1; paginate(); }
  const button = event.target.closest("[data-routine-confirm]");
  if (!button || button.disabled || !proof) return;
  if (!dialog) {
    confirm(button, proof);
    return;
  }
  reading?.abort();
  clearTimeout(timer);
  dialogProof = proof;
  dialog.querySelector('[value="confirm"]').disabled = false;
  note(dialog.querySelector("[data-dialog-warning]"), "");
  coverage();
  dialog.showModal();
  const careful = content.querySelector(".routine-seen-table, [data-gallery-coverage]");
  dialog.querySelector(careful ? '[value="cancel"]' : '[value="confirm"]').focus();
});

dialog?.querySelector("form").addEventListener("submit", (event) => {
  if (event.submitter?.value === "cancel") return;
  event.preventDefault();
  confirm(dialog.querySelector('[value="confirm"]'), dialogProof);
});
dialog?.addEventListener("close", () => {
  if (batch) read();
  else if (root.dataset.autoCheck === "true") start();
});
document.addEventListener("visibilitychange", () => {
  if (document.hidden) clearTimeout(timer);
  else if (batch) read();
  else if (root.dataset.autoCheck === "true") start();
});
root.addEventListener("toggle", sticky, true);
window.addEventListener("scroll", sticky, { passive: true });
window.addEventListener("resize", sticky);

paginate();
sticky();
if (root.dataset.autoCheck === "true") start();
