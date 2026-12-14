const form = document.querySelector("form[data-unsaved]");
const question = document.getElementById(form?.dataset.unsaved ?? "");

function unsaved() {
  for (const control of form.elements) {
    if (control.disabled || !control.name) continue;
    if (control instanceof HTMLSelectElement) {
      for (const option of control.options) {
        if (option.selected !== option.defaultSelected) return true;
      }
    } else if (control.type === "checkbox" || control.type === "radio") {
      if (control.checked !== control.defaultChecked) return true;
    } else if (control.value !== control.defaultValue) {
      return true;
    }
  }
  return false;
}

function samePage(link) {
  const target = new URL(link.href, window.location.href);
  return target.pathname === window.location.pathname && target.search === window.location.search
    && target.hash !== "";
}

function nameTheQuestion() {
  const source = document.getElementById(question.dataset.nameFrom ?? "");
  if (!source) return;
  const name = source.value.trim().replace(/\s+/g, " ") || "This account";
  question.querySelector(".dialog-body").textContent = `${name}${question.dataset.nameRest}`;
}

function askThen(leave) {
  nameTheQuestion();
  question.addEventListener("close", () => {
    if (question.returnValue === "confirm") leave();
  }, { once: true });
  question.returnValue = "";
  const scrollbar = window.innerWidth - document.documentElement.clientWidth;
  document.body.style.setProperty("--scrollbar-width", `${scrollbar}px`);
  question.showModal();
}

if (form && question) {
  document.addEventListener("click", (event) => {
    const link = event.target.closest("a[href]");
    if (!link || link.closest("dialog") || samePage(link) || !unsaved()) return;
    event.preventDefault();
    askThen(() => window.location.assign(link.href));
  });

  document.addEventListener("submit", (event) => {
    const leaving = event.target;
    if (leaving === form || leaving.closest("dialog") || !unsaved()) return;
    event.preventDefault();
    askThen(() => HTMLFormElement.prototype.submit.call(leaving));
  });
}
