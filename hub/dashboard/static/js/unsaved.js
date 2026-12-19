import { unsaved } from "./form-state.js";
const form = document.querySelector("form[data-unsaved]");
const question = document.getElementById(form?.dataset.unsaved ?? "");
const bar = document.getElementById(form?.dataset.unsavedBar ?? "");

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

function askThen(leave) {
  nameTheQuestion();
  question.addEventListener("close", () => {
    if (question.returnValue === "confirm") discardThen(leave);
  }, { once: true });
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
    leave();
  } catch {
    document.dispatchEvent(new CustomEvent("toast", {
      detail: { message: "The draft couldn’t be discarded. Try again.", tone: "error" },
    }));
  }
}

const dirty = () => unsaved(form) || Boolean(form.dataset.unsavedStaged)
  || Boolean(form.querySelector('input[name="staged_audio"], input[name="staged_transcript"]'));

if (form && question) {
  document.addEventListener("click", (event) => {
    const link = event.target.closest("a[href]");
    if (!link || link.closest("dialog") || samePage(link) || !dirty()) return;
    event.preventDefault();
    askThen(() => window.location.assign(link.href));
  });

  document.addEventListener("submit", (event) => {
    const leaving = event.target;
    if (leaving === form || leaving.closest("dialog") || !dirty()) return;
    event.preventDefault();
    askThen(() => HTMLFormElement.prototype.submit.call(leaving));
  });

  if (bar) {
    const showBar = () => { bar.hidden = !dirty(); };
    form.addEventListener("input", showBar);
    form.addEventListener("reset", () => setTimeout(showBar, 0));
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
}
