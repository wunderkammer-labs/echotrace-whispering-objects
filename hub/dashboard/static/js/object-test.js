import { unsaved } from "./form-state.js";
const testPill = document.querySelector("[data-test-request]");
const testButton = document.querySelector("[data-test-object]");
const saveTestDialog = document.getElementById("save-test-dialog");
const recordForm = document.getElementById("object-form");
const testPath = window.location.pathname;

function testToast(message, tone) {
  document.dispatchEvent(new CustomEvent("toast", { detail: { message, tone } }));
}

let testTimer = null;

function finishTesting() {
  if (testTimer) clearInterval(testTimer);
  const button = document.querySelector("[data-test-object]");
  if (button) button.hidden = false;
  testPill.remove();
}

async function startTest() {
  const csrf = recordForm.querySelector("input[name=csrf]").value;
  const response = await fetch(`${testPath}/test`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ csrf }),
  });
  const result = await response.json();
  if (!response.ok) {
    testToast(result.error, "error");
    return;
  }
  window.location.assign(`${testPath}?testing=${encodeURIComponent(result.request)}`);
}

if (testButton) {
  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-test-object]");
    if (!button) return;
    event.preventDefault();
    if (unsaved(recordForm) || recordForm.dataset.unsavedStaged) {
      saveTestDialog.returnValue = "";
      const scrollbar = window.innerWidth - document.documentElement.clientWidth;
      document.body.style.setProperty("--scrollbar-width", `${scrollbar}px`);
      saveTestDialog.showModal();
    } else {
      startTest();
    }
  });

  saveTestDialog.addEventListener("close", () => {
    if (saveTestDialog.returnValue !== "confirm") return;
    const then = document.createElement("input");
    then.type = "hidden";
    then.name = "then";
    then.value = "test";
    recordForm.append(then);
    recordForm.submit();
  });
}

if (testPill) {
  testTimer = setInterval(async () => {
    try {
      const response = await fetch(
        `${testPath}/test-status?request=${encodeURIComponent(testPill.dataset.testRequest)}`
      );
      const result = await response.json();
      if (result.state === "testing") return;
      finishTesting();
      if (result.message) testToast(result.message, result.tone);
    } catch {
      finishTesting();
    }
  }, 1000);
}

async function reconnect(button) {
  button.disabled = true;
  button.setAttribute("aria-busy", "true");
  try {
    const csrf = recordForm.querySelector("input[name=csrf]").value;
    const start = await fetch(`${testPath}/reconnect`, {
      method: "POST",
      body: new URLSearchParams({ csrf }),
    });
    if (!start.ok) throw new Error();
    const { request } = await start.json();
    for (let attempt = 0; attempt < 15; attempt += 1) {
      await new Promise((resolve) => setTimeout(resolve, 1000));
      const status = await fetch(`${testPath}/test-status?request=${encodeURIComponent(request)}`);
      if (!status.ok) throw new Error();
      const result = await status.json();
      if (result.state === "testing") continue;
      testToast(result.message, result.tone);
      return;
    }
    throw new Error();
  } catch {
    testToast("The reconnect check couldn’t finish. Try again.", "error");
  } finally {
    button.disabled = false;
    button.removeAttribute("aria-busy");
  }
}

document.querySelectorAll("[data-reconnect]").forEach((button) => {
  button.addEventListener("click", () => reconnect(button));
});
