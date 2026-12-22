let poll = null;

const iconUrl = (name) => new URL(`../icons/${name}.svg`, import.meta.url).href;

function stopPolling() {
  clearInterval(poll);
  poll = null;
}

function hideErrors(dialog) {
  for (const node of dialog.querySelectorAll("[data-dialog-error]")) node.hidden = true;
  for (const node of dialog.querySelectorAll(".field-error")) node.classList.remove("field-error");
}

function showError(dialog, field, message) {
  hideErrors(dialog);
  const line = dialog.querySelector(`[data-dialog-error="${field}"]`);
  if (line) {
    line.hidden = false;
    line.querySelector("[data-dialog-error-text]").textContent = message;
  }
  const input = dialog.querySelector(`[name="${field}"]`);
  input?.closest(".field")?.classList.add("field-error");
}

function actionButton(dialog) {
  return dialog.querySelector(".dialog-actions button:last-of-type");
}

function refreshSubmit(dialog) {
  const form = dialog.querySelector("form");
  const number = form.querySelector("[name=number]").value.trim();
  const beacon = form.querySelector("[name=beacon]").value.trim();
  const tag = !dialog.querySelector("[data-tag-read]").hidden;
  actionButton(dialog).disabled = !(number && beacon && tag);
}

function showChip(button) {
  const chip = document.createElement("span");
  chip.className = "status-tag register-chip";
  chip.setAttribute("role", "status");
  const icon = document.createElement("span");
  icon.className = "icon status-tag-icon";
  icon.style.setProperty("--icon", `url(${iconUrl("circle-dashed")})`);
  icon.setAttribute("aria-hidden", "true");
  chip.append(icon, "Registering");
  button.replaceWith(chip);
  return chip;
}

function open(dialog, beacon, button) {
  const form = dialog.querySelector("form");
  if (beacon) dialog.querySelector(".dialog-title").textContent = `Register ${beacon}`;
  form.querySelector("[data-attempt]").value = "";
  const beaconInput = form.querySelector("[data-register-beacon-value]");
  if (beaconInput) beaconInput.value = beacon ?? "";
  hideErrors(dialog);
  dialog.querySelector("[data-tag-read]").hidden = true;
  refreshSubmit(dialog);
  dialog.showModal();
  const chip = button ? showChip(button) : null;
  dialog.addEventListener("close", () => {
    stopPolling();
    chip?.replaceWith(button);
  }, { once: true });
  listen(dialog, beacon);
}

function listen(dialog, beacon) {
  const form = dialog.querySelector("form");
  const csrf = form.querySelector("input[name=csrf]").value;
  fetch("/tokens/register/attempt", { method: "POST", body: new URLSearchParams({ csrf, beacon: beacon ?? "" }) })
    .then((response) => response.json())
    .then(({ attempt }) => {
      if (!dialog.open) return;
      form.querySelector("[data-attempt]").value = attempt;
      poll = setInterval(() => {
        fetch(`/api/tokens/tag?attempt=${encodeURIComponent(attempt)}`).then((response) => response.json()).then((read) => {
          if (!read.tag || !dialog.open) return;
          stopPolling();
          if (read.error) {
            showError(dialog, "tag", read.error);
            listen(dialog, beacon);
            return;
          }
          const line = dialog.querySelector("[data-tag-read]");
          line.hidden = false;
          line.querySelector("[data-tag-read-text]").textContent = read.object
            ? `Tag read at ${read.object}: ${read.tag}`
            : `Tag read: ${read.tag}`;
          refreshSubmit(dialog);
        });
      }, 1000);
    });
}

for (const button of document.querySelectorAll("[data-register-beacon]")) {
  button.addEventListener("click", () => {
    open(document.getElementById("register-dialog"), button.dataset.registerBeacon, button);
  });
}

document.querySelector("[data-register-manual]")?.addEventListener("click", () => {
  open(document.getElementById("manual-dialog"), null, null);
});

document.querySelector("[data-check-again]")?.addEventListener("click", () => {
  window.location.reload();
});

for (const dialog of document.querySelectorAll("#register-dialog, #manual-dialog")) {
  const form = dialog.querySelector("form");
  form.addEventListener("input", () => {
    hideErrors(dialog);
    refreshSubmit(dialog);
  });
  form.addEventListener("submit", (event) => {
    if (event.submitter?.value === "cancel") return;
    event.preventDefault();
    fetch("/tokens/register", { method: "POST", body: new FormData(form) })
      .then(async (response) => {
        const result = await response.json();
        if (result.ok) {
          window.location.assign("/tokens/register");
          return;
        }
        showError(dialog, result.field, result.error);
      });
  });
}