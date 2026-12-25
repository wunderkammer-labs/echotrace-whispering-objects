for (const row of document.querySelectorAll("[data-row]")) {
  const summary = row.querySelector("[data-row-summary]");
  const form = row.querySelector("[data-row-form]");
  const change = row.querySelector("[data-row-change]");
  if (!form) continue;
  const edit = editing => {
    summary.hidden = editing;
    form.hidden = !editing;
  };
  change.addEventListener("click", () => {
    edit(true);
    (form.querySelector("input[type=radio]:checked")
      ?? form.querySelector("button, input:not([type=hidden])")).focus();
  });
  form.querySelector("[data-row-cancel]")?.addEventListener("click", () => {
    form.reset();
    edit(false);
    change.focus();
  });
}

for (const status of document.querySelectorAll("[data-usb-progress]")) {
  status.closest("form")?.addEventListener("submit", event => {
    if (event.submitter?.value === "later" || event.submitter?.formMethod === "dialog") return;
    status.hidden = false;
  });
}

const backup = document.querySelector("[data-backup-form]");
const firstButtons = document.querySelectorAll("[data-backup-download]");
let backingUp = false;

function toast(message, tone = "success") {
  document.dispatchEvent(new CustomEvent("toast", { detail: { message, tone } }));
}

async function prepareBackup(button, inDialog) {
  if (!backup || backingUp) return;
  const label = button.querySelector("span");
  const original = label.textContent;
  const error = button.closest("dialog")?.querySelector("[data-backup-error]");
  if (error) error.hidden = true;
  button.disabled = true;
  label.textContent = "Preparing backup…";
  backingUp = true;
  let downloaded = false;
  try {
    const started = await fetch("/system/backup/prepare", {
      method: "POST", body: new URLSearchParams(new FormData(backup)),
    });
    if (!started.ok) throw new Error();
    const { id } = await started.json();
    const endpoint = `/api/system/backup/${id}`;
    for (let attempt = 0; attempt < 290; attempt += 1) {
      const response = await fetch(endpoint, { cache: "no-store", signal: AbortSignal.timeout(5000) });
      if (!response.ok) throw new Error();
      const status = await response.json();
      if (status.state === "failed") throw new Error();
      if (status.state === "ready") {
        const link = document.createElement("a");
        link.href = `${endpoint}/file`;
        link.download = status.filename;
        link.click();
        downloaded = true;
        const date = document.querySelector("[data-backup-date]");
        if (date) {
          const row = date.closest(".system-setting");
          row.querySelector("p").textContent = date.textContent;
          const helper = row.querySelector(".system-help");
          if (helper) helper.textContent = "Save a copy of the exhibit and its settings.";
        }
        toast("Backup downloaded.");
        return;
      }
      await new Promise(resolve => setTimeout(resolve, 2000));
    }
    throw new Error();
  } catch {
    const message = "The backup didn’t download. Try again.";
    if (error) {
      error.replaceChildren(error.querySelector(".form-message-icon"), message);
      error.hidden = false;
    } else {
      toast(message, "error");
    }
  } finally {
    backingUp = false;
    button.disabled = downloaded && inDialog;
    label.textContent = button.disabled ? "Backup downloaded" : original;
  }
}

backup?.addEventListener("submit", event => {
  event.preventDefault();
  prepareBackup(backup.querySelector("button[type=submit]"), false);
});
for (const button of firstButtons) {
  button.addEventListener("click", () => prepareBackup(button, true));
}

const useClock = document.querySelector("[data-computer-time]");
if (useClock) {
  const { date, time, timezone, browser_ms: stamp } = useClock.form.elements;
  useClock.addEventListener("click", () => {
    const instant = new Date();
    const parts = new Intl.DateTimeFormat("en-US", {
      timeZone: timezone.value, year: "numeric", month: "long", day: "numeric",
      hour: "numeric", minute: "2-digit", hourCycle: "h12",
    }).formatToParts(instant);
    const values = Object.fromEntries(parts.map(item => [item.type, item.value]));
    date.value = `${values.month} ${values.day}, ${values.year}`;
    time.value = `${values.hour}:${values.minute} ${values.dayPeriod.toLowerCase()}`;
    stamp.value = instant.getTime();
  });
  for (const input of [date, time, timezone]) {
    input.addEventListener("input", () => { stamp.value = ""; });
  }
}
