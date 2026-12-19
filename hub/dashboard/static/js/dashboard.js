import { objectCheck, toast } from "./object-check.js";

const stats = document.querySelector("[data-dashboard-stats]");
const REFRESH_MS = 5000;
const REFRESH_LIMIT_MS = 60000;
const REFRESH_TIMEOUT_MS = 10000;
let refreshing = false;
let failures = 0;
let timer = null;

function scheduleRefresh() {
  clearTimeout(timer);
  if (document.hidden) return;
  const base = Math.min(REFRESH_MS * 2 ** failures, REFRESH_LIMIT_MS);
  timer = setTimeout(refresh, Math.round(base * (0.8 + Math.random() * 0.4)));
}

async function refreshCards() {
  if (refreshing || document.hidden) return;
  refreshing = true;
  try {
    const response = await fetch("/api/dashboard", {
      cache: "no-store",
      signal: AbortSignal.timeout(REFRESH_TIMEOUT_MS),
    });
    if (!response.ok) throw new Error("dashboard request failed");
    const result = await response.json();
    failures = 0;
    if (String(result.open) !== stats.dataset.open && !document.querySelector("dialog[open]")) {
      location.reload();
      return;
    }
    stats.querySelectorAll(".stat-card").forEach((card, index) => {
      card.querySelector(".stat-value").textContent = result.cards[index][1];
      card.querySelector(".stat-context").textContent = result.cards[index][2];
    });
  } catch {
    failures += 1;
  } finally {
    refreshing = false;
    scheduleRefresh();
  }
}

const refresh = () => {
  clearTimeout(timer);
  refreshCards().catch(() => {});
};
document.addEventListener("visibilitychange", () => {
  if (document.hidden) clearTimeout(timer);
  else refresh();
});
scheduleRefresh();

function setButtonLoading(button, loading, text) {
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
  if (text !== undefined) button.querySelector("span:not(.icon)").textContent = text;
}

function tokenDialog(dialog) {
  const mode = dialog.dataset.dashboardDialog;
  const form = dialog.querySelector("form");
  const input = form.elements[`${mode}-number`];
  const confirm = form.querySelector('[value="confirm"]');
  const line = form.querySelector("[data-dashboard-line]");
  const notice = form.querySelector("[data-token-notice]");
  const catchButton = form.querySelector("[data-dashboard-catch]");
  const region = document.querySelector(".toast-region");
  const regionParent = region.parentNode;
  let lookup;
  let busy = false;

  function show(hit) {
    const code = hit?.code ?? "";
    const warning = code === "out";
    const box = notice && (warning || code === "no_token");
    line.hidden = !hit || Boolean(box);
    line.textContent = hit?.message ?? "";
    const error = Boolean(hit && !box && hit.tone !== "note" && code !== "desk");
    input.closest(".field").classList.toggle("field-error", error);
    input.setAttribute("aria-invalid", String(error));
    confirm.disabled = Boolean(hit) || !input.value.trim() || busy;
    if (!notice) return;
    notice.hidden = !box;
    if (!box) return;
    notice.dataset.tone = warning ? "warning" : "error";
    notice.querySelector(".icon").style.setProperty(
      "--icon",
      `url("/static/icons/${warning ? "triangle-alert" : "circle-x"}.svg")`,
    );
    const token = hit.message.match(/Token (\S+)/)?.[1] ?? input.value.trim();
    notice.querySelector("[data-token-notice-title]").textContent = warning
      ? `Token ${token} is still checked out.` : `There’s no token ${token}.`;
    notice.querySelector("[data-token-notice-body]").textContent = warning
      ? "Check it in before it goes to another visitor."
      : "Check the number on the token. If it’s new, register it first.";
    catchButton.hidden = !warning;
    catchButton.textContent = `Check in token ${token}`;
    notice.querySelector("[data-dashboard-register]").hidden = warning;
  }

  async function check() {
    lookup?.abort();
    const number = input.value.trim();
    show(null);
    if (!number) return;
    confirm.disabled = true;
    const controller = new AbortController();
    lookup = controller;
    try {
      const params = new URLSearchParams({ number });
      const response = await fetch(`/api/tokens/check?${params}`, {
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(4000)]),
      });
      if (!response.ok) throw new Error();
      const results = await response.json();
      if (!controller.signal.aborted) show(results[mode]);
    } catch {
      if (!controller.signal.aborted) show({ message: "Couldn’t check the token. Please try again." });
    }
  }

  async function submit(action, inline = false) {
    if (busy) return;
    busy = true;
    confirm.disabled = true;
    if (catchButton) catchButton.disabled = true;
    try {
      const data = new URLSearchParams(new FormData(form));
      if (inline) data.set("check-in-number", input.value.trim());
      const response = await fetch(action, { method: "POST", body: data });
      const result = await response.json();
      busy = false;
      if (!response.ok) {
        show(result);
        return;
      }
      if (!inline) {
        dialog.close();
      } else {
        show(null);
        confirm.focus();
        dialog.append(region);
      }
      toast(result.message, "success");
      refresh();
    } catch {
      busy = false;
      show({ message: "Couldn’t save the token. Please try again." });
    } finally {
      if (catchButton) catchButton.disabled = false;
    }
  }

  input.addEventListener("input", check);
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && catchButton && !notice.hidden && !catchButton.hidden) {
      event.preventDefault();
      catchButton.focus();
    }
  });
  form.addEventListener("submit", (event) => {
    if (event.submitter?.value === "cancel") return;
    event.preventDefault();
    if (!confirm.disabled) submit(form.action);
  });
  catchButton?.addEventListener("click", () => submit("/tokens/check-in", true));
  dialog.addEventListener("close", () => {
    lookup?.abort();
    regionParent.append(region);
    form.reset();
    show(null);
  });
}

document.querySelectorAll('[data-dashboard-dialog^="check-"]').forEach(tokenDialog);

const test = document.querySelector('[data-dashboard-dialog="test"]');
const testForm = test.querySelector("form");
const selection = testForm.elements.object;
const testButton = testForm.querySelector('[value="confirm"]');
const testLabel = testButton.textContent;

selection.addEventListener("change", () => {
  testButton.disabled = !selection.value;
});
testForm.addEventListener("submit", async (event) => {
  if (event.submitter?.value === "cancel") return;
  event.preventDefault();
  if (testButton.disabled || !selection.value) return;
  testButton.disabled = true;
  setButtonLoading(testButton, true, "Playing at the object…");
  try {
    const path = `/story/objects/${encodeURIComponent(selection.value)}`;
    const result = await objectCheck(path, "test", testForm.elements.csrf.value);
    test.close();
    toast(result.message, result.tone);
  } catch (error) {
    test.close();
    toast(error.message, "error");
  } finally {
    setButtonLoading(testButton, false, testLabel);
    testButton.disabled = !selection.value;
  }
});
