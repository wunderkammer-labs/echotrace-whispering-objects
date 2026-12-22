import { unsaved } from "./form-state.js";
const form = document.querySelector("form[data-unsaved]");
const question = document.getElementById(form?.dataset.unsaved ?? "");
const bar = document.getElementById(form?.dataset.unsavedBar ?? "");

const dirty = () => Boolean(form) && (unsaved(form) || Boolean(form.dataset.unsavedStaged)
  || Boolean(form.querySelector('input[name="staged_audio"], input[name="staged_transcript"]')));

let allowLeave = false;
let guardArmed = false;

function samePage(link) {
  const target = new URL(link.href, window.location.href);
  return target.pathname === window.location.pathname && target.search === window.location.search
    && target.hash !== "";
}

function nameTheQuestion() {
  const source = document.getElementById(question.dataset.nameFrom ?? "");
  if (!source) return;
  const fallback = question.dataset.nameFallback ?? "This account";
  const name = source.value.trim().replace(/\s+/g, " ") || fallback;
  const prefix = question.dataset.namePrefix ?? "";
  question.querySelector(".dialog-body").textContent = `${prefix}${name}${question.dataset.nameRest}`;
}

function pushGuard() {
  if (guardArmed || allowLeave || !form || !question || !dirty()) return;
  window.history.pushState({ ...window.history.state, unsavedGuard: true }, "", window.location.href);
  guardArmed = true;
}

let answer = null;

function answered() {
  if (question.open || !answer) return;
  const { leave, stay } = answer;
  answer = null;
  if (question.returnValue === "confirm") discardThen(leave);
  else stay();
}

function askThen(leave, stay = () => {}) {
  nameTheQuestion();
  answer = { leave, stay };
  question.returnValue = "";
  const scrollbar = window.innerWidth - document.documentElement.clientWidth;
  document.body.style.setProperty("--scrollbar-width", `${scrollbar}px`);
  question.showModal();
}

async function discardThen(leave) {
  const destination = form.dataset.draftDiscard || form.dataset.unsavedStaged;
  try {
    if (destination) {
      const response = await fetch(destination, { method: "POST", body: new FormData(form) });
      if (!response.ok || !(await response.json()).ok) throw new Error();
    }
    allowLeave = true;
    leave();
  } catch {
    document.dispatchEvent(new CustomEvent("toast", {
      detail: { message: "The draft couldn’t be discarded. Try again.", tone: "error" },
    }));
  }
}

if (form && question) {
  question.addEventListener("close", answered);

  document.addEventListener("click", (event) => {
    const link = event.target.closest("a[href]");
    if (!link || link.closest("dialog") || samePage(link) || !dirty()) return;
    event.preventDefault();
    askThen(() => window.location.assign(link.href));
  });

  document.addEventListener("submit", (event) => {
    const leaving = event.target;
    if (leaving === form) {
      allowLeave = true;
      return;
    }
    if (leaving.closest("dialog") || !dirty()) return;
    event.preventDefault();
    askThen(() => HTMLFormElement.prototype.submit.call(leaving));
  });

  const refresh = () => {
    if (bar) bar.hidden = !dirty();
    if (dirty()) pushGuard();
  };
  form.addEventListener("input", refresh);
  form.addEventListener("change", refresh);
  form.addEventListener("reset", () => setTimeout(refresh, 0));

  window.addEventListener("popstate", () => {
    const wasArmed = guardArmed;
    guardArmed = false;
    if (!wasArmed || allowLeave) return;
    if (!dirty()) {
      window.history.back();
      return;
    }
    askThen(
      () => window.history.back(),
      () => pushGuard(),
    );
  });

  window.addEventListener("beforeunload", (event) => {
    if (allowLeave || !dirty()) return;
    event.preventDefault();
    event.returnValue = "";
  });

  if (bar) {
    bar.querySelector("[data-unsaved-cancel]").addEventListener("click", () => {
      if (!form.dataset.unsavedStaged) {
        form.reset();
        return;
      }
      discardThen(() => {
        const saved = new URL(window.location.href);
        saved.searchParams.delete("picture");
        window.location.replace(saved);
      });
    });
  }

  refresh();
}
