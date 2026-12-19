const logoDialog = document.getElementById("upload-museum-logo");
if (logoDialog) {
  const fileForm = logoDialog.querySelector("[data-logo-file-form]");
  const urlForm = logoDialog.querySelector("[data-logo-url-form]");
  const fileInput = fileForm?.querySelector("input[name=logo]");
  const drop = logoDialog.querySelector(".system-logo-drop");
  const progress = logoDialog.querySelector("[data-logo-progress]");
  const error = logoDialog.querySelector("[data-logo-error]");
  const ready = logoDialog.querySelector("[data-logo-ready]");
  const thumbnail = logoDialog.querySelector("[data-logo-thumbnail]");
  const name = logoDialog.querySelector("[data-logo-name]");
  const bar = logoDialog.querySelector("[data-logo-bar]");
  const percent = logoDialog.querySelector("[data-logo-percent]");
  const time = logoDialog.querySelector("[data-logo-time]");
  const cancel = logoDialog.querySelector("[data-logo-cancel]");
  const use = logoDialog.querySelector("[data-logo-use]");
  let request = null;

  function formatBytes(size) {
    if (size >= 1000000) return `${(size / 1000000).toFixed(1)} MB`;
    if (size >= 1000) return `${Math.round(size / 1000)} KB`;
    return `${size} B`;
  }

  function resetLogo() {
    if (request) request.abort();
    request = null;
    progress.hidden = true;
    progress.classList.remove("is-ready", "is-refused");
    ready.hidden = true;
    error.hidden = true;
    thumbnail.removeAttribute("src");
    if (use) use.disabled = true;
    if (fileForm) {
      fileForm.querySelector("input[name=staged]").value = "";
      fileForm.querySelector("input[name=logo_name]").value = "";
    }
    if (fileInput) {
      fileInput.disabled = false;
      fileInput.required = true;
    }
  }

  function refuse(message) {
    progress.hidden = false;
    progress.classList.remove("is-ready");
    progress.classList.add("is-refused");
    ready.hidden = true;
    error.textContent = message;
    error.hidden = false;
    if (use) use.disabled = true;
    if (fileInput) {
      fileInput.disabled = false;
      fileInput.required = true;
    }
  }

  function startCheck(form, data) {
    resetLogo();
    const started = performance.now();
    const file = fileInput?.files?.[0];
    progress.hidden = false;
    progress.classList.remove("is-ready", "is-refused");
    ready.hidden = true;
    error.hidden = true;
    name.textContent = file ? `${file.name} · ${formatBytes(file.size)}` : "Checking the logo…";
    bar.value = 0;
    percent.textContent = "0%";
    time.textContent = file ? "Preparing…" : "A moment";
    if (use) use.disabled = true;
    const xhr = new XMLHttpRequest();
    request = xhr;
    xhr.open("POST", "/system/logo/check");
    xhr.setRequestHeader("X-Echotrace-Logo", "1");
    xhr.upload.addEventListener("progress", update => {
      if (!update.lengthComputable) return;
      const value = Math.min(100, Math.round((update.loaded / update.total) * 100));
      bar.value = value;
      percent.textContent = `${value}%`;
      const elapsed = (performance.now() - started) / 1000;
      if (value > 0 && value < 100) {
        const remaining = Math.max(1, Math.round((elapsed / value) * (100 - value)));
        time.textContent = `${remaining} s left`;
      }
    });
    xhr.addEventListener("load", () => {
      request = null;
      let answer;
      try { answer = JSON.parse(xhr.responseText); } catch { answer = {}; }
      if (xhr.status >= 200 && xhr.status < 300 && answer.ready) {
        bar.value = 100;
        percent.textContent = "100%";
        time.textContent = "";
        name.textContent = answer.name || "Museum logo";
        thumbnail.src = `/system/logo/preview/${answer.token}`;
        thumbnail.hidden = false;
        progress.classList.add("is-ready");
        ready.hidden = false;
        cancel.hidden = true;
        fileForm.querySelector("input[name=staged]").value = answer.token;
        fileForm.querySelector("input[name=logo_name]").value = answer.name || "logo";
        if (use) use.disabled = false;
        if (fileInput) {
          fileInput.disabled = true;
          fileInput.required = false;
        }
      } else {
        refuse(answer.error || "The logo couldn’t be checked. Try again.");
      }
    });
    xhr.addEventListener("error", () => {
      request = null;
      refuse("The logo couldn’t be checked. Try again.");
    });
    xhr.addEventListener("abort", () => {
      request = null;
      progress.hidden = true;
      error.hidden = true;
      if (use) use.disabled = true;
      if (fileInput) {
        fileInput.disabled = false;
        fileInput.required = true;
      }
    });
    xhr.send(data);
  }

  fileInput?.addEventListener("change", () => {
    if (fileInput.files.length) startCheck(fileForm, new FormData(fileForm));
  });
  if (drop) {
    drop.addEventListener("dragover", event => {
      event.preventDefault();
      drop.classList.add("is-dragging");
    });
    drop.addEventListener("dragleave", () => drop.classList.remove("is-dragging"));
    drop.addEventListener("drop", event => {
      event.preventDefault();
      drop.classList.remove("is-dragging");
      if (event.dataTransfer.files.length === 1) {
        fileInput.files = event.dataTransfer.files;
        fileInput.dispatchEvent(new Event("change"));
      }
    });
  }
  fileForm?.addEventListener("submit", event => {
    if (!fileForm.querySelector("input[name=staged]").value) event.preventDefault();
  });
  urlForm?.addEventListener("submit", event => {
    event.preventDefault();
    startCheck(urlForm, new FormData(urlForm));
  });
  cancel?.addEventListener("click", () => {
    resetLogo();
    if (fileInput) fileInput.focus();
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
          date.parentElement.firstElementChild.textContent = date.textContent;
          const helper = date.parentElement.querySelector(".system-help");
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
      error.textContent = message;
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

const deviceLogControl = document.querySelector("[data-device-log-control]");
if (deviceLogControl) {
  const openButton = deviceLogControl.querySelector("[data-device-log-open]");
  const form = deviceLogControl.querySelector("[data-device-log-form]");
  const cancelButton = deviceLogControl.querySelector("[data-device-log-cancel]");
  function closeDeviceLog() {
    form.hidden = true;
    openButton.hidden = false;
    openButton.focus();
  }
  openButton.addEventListener("click", () => {
    openButton.hidden = true;
    form.hidden = false;
    form.querySelector("input[name=from]")?.focus();
  });
  cancelButton.addEventListener("click", closeDeviceLog);
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const submit = form.querySelector('button[type="submit"]');
    const label = submit?.querySelector("span");
    const original = label?.textContent;
    if (submit) submit.disabled = true;
    if (label) label.textContent = "Preparing log…";
    try {
      const response = await fetch(form.action, {
        method: "POST",
        body: new URLSearchParams(new FormData(form)),
      });
      if (!response.ok || !(response.headers.get("Content-Type") || "").includes("application/zip")) {
        throw new Error();
      }
      const blob = await response.blob();
      const disposition = response.headers.get("Content-Disposition") || "";
      const match = disposition.match(/filename="?([^"]+)"?/);
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = match ? match[1] : "echotrace-device-log.zip";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
      closeDeviceLog();
      toast("Device log downloaded.");
    } catch {
      toast("The device log couldn’t be prepared.", "error");
    } finally {
      if (submit) submit.disabled = false;
      if (label) label.textContent = original;
    }
  });
}

for (const button of document.querySelectorAll("[data-log-days]")) {
  button.addEventListener("click", () => {
    const form = button.closest("form");
    const from = form?.querySelector("input[name=from]");
    const to = form?.querySelector("input[name=to]");
    if (!from || !to) return;
    const [year, month, day] = button.dataset.logEnd.split("-").map(Number);
    const end = new Date(Date.UTC(year, month - 1, day));
    const start = new Date(end);
    start.setUTCDate(end.getUTCDate() - (Number(button.dataset.logDays) - 1));
    const minimum = from.min;
    const candidate = start.toISOString().slice(0, 10);
    from.value = minimum && candidate < minimum ? minimum : candidate;
    to.value = button.dataset.logEnd;
    for (const chip of form.querySelectorAll("[data-log-days]")) {
      chip.setAttribute("aria-pressed", chip === button ? "true" : "false");
    }
  });
}

const useClock = document.querySelector("[data-computer-time]");
if (useClock) {
  const { date, time, timezone, browser_ms: stamp } = useClock.form.elements;
  useClock.addEventListener("click", () => {
    const instant = new Date();
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: timezone.value, year: "numeric", month: "2-digit", day: "2-digit",
      hour: "2-digit", minute: "2-digit", hourCycle: "h23",
    }).formatToParts(instant);
    const values = Object.fromEntries(parts.map(item => [item.type, item.value]));
    date.value = `${values.year}-${values.month}-${values.day}`;
    time.value = `${values.hour}:${values.minute}`;
    stamp.value = instant.getTime();
  });
  for (const input of [date, time, timezone]) {
    input.addEventListener("input", () => { stamp.value = ""; });
  }
}
