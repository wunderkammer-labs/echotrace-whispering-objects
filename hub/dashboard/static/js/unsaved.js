const form = document.querySelector("form[data-unsaved]");
const question = document.getElementById(form?.dataset.unsaved ?? "");

function snapshot() {
  return new URLSearchParams(new FormData(form)).toString();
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
  const saved = snapshot();
  const unsaved = () => snapshot() !== saved;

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
