const ADDRESS_ERROR = "We couldn’t open that address. Check the link, or download the logo and choose the file.";
const CHECK_ERROR = "The logo couldn’t be checked. Try again.";

function fileSize(bytes) {
  if (bytes >= 1_000_000) return `${(bytes / 1_000_000).toFixed(1)} MB`;
  return bytes >= 1000 ? `${Math.round(bytes / 1000)} KB` : `${bytes} B`;
}

function timeLeft(started, percent) {
  const elapsed = (performance.now() - started) / 1000;
  const seconds = Math.max(1, Math.round((elapsed / percent) * (100 - percent)));
  return `${seconds} ${seconds === 1 ? "second" : "seconds"} left`;
}

function parsedAddress(value) {
  try {
    return new URL(value);
  } catch {
    return null;
  }
}

function parsedAnswer(text) {
  try {
    return JSON.parse(text);
  } catch {
    return {};
  }
}

function logoDialog(dialog) {
  const find = name => dialog.querySelector(`[data-logo-${name}]`);
  const drop = find("drop");
  const choose = find("choose");
  const input = find("input");
  const row = find("row");
  const thumbnail = find("thumbnail");
  const blank = find("blank");
  const status = find("status");
  const percent = find("percent");
  const bar = find("bar");
  const cancel = find("cancel");
  const address = find("address");
  const importButton = find("import");
  const addressError = find("address-error");
  const warning = find("warning");
  const save = find("save");
  const use = find("use");
  let request = null;

  function show(state, words = "") {
    const ready = state === "ready";
    row.hidden = state === "empty";
    row.dataset.state = state;
    status.textContent = words;
    thumbnail.hidden = !ready;
    blank.hidden = ready;
    cancel.hidden = state !== "uploading" && state !== "importing";
    bar.hidden = state !== "uploading";
    percent.hidden = state !== "uploading";
    warning.hidden = !ready;
    use.disabled = !ready;
    importButton.disabled = state === "importing";
  }

  function progress(value) {
    percent.textContent = `${value}%`;
    bar.setAttribute("aria-valuenow", String(value));
    bar.firstElementChild.style.width = `${value}%`;
  }

  function refuseAddress(message) {
    address.classList.toggle("field-error", Boolean(message));
    address.elements.url.setAttribute("aria-invalid", String(Boolean(message)));
    addressError.lastElementChild.textContent = message;
    addressError.hidden = !message;
  }

  function reset() {
    const running = request;
    request = null;
    running?.abort();
    input.value = "";
    thumbnail.removeAttribute("src");
    save.elements.staged.value = "";
    save.elements.logo_name.value = "";
    refuseAddress("");
    show("empty");
  }

  function accept(answer, size) {
    find("name").textContent = answer.name;
    thumbnail.src = `/system/logo/preview/${answer.token}`;
    save.elements.staged.value = answer.token;
    save.elements.logo_name.value = answer.name;
    show("ready", `${fileSize(size ?? answer.size)} · Ready`);
  }

  function check(name, entry, size, uploading) {
    reset();
    find("name").textContent = name;
    const started = performance.now();
    const sending = new XMLHttpRequest();
    request = sending;
    const data = new FormData();
    data.append("csrf", save.elements.csrf.value);
    data.append(...entry);
    sending.open("POST", "/system/logo/check");
    if (uploading) {
      sending.upload.addEventListener("progress", update => {
        if (request !== sending || !update.lengthComputable) return;
        const value = Math.min(100, Math.round((update.loaded / update.total) * 100));
        progress(value);
        status.textContent = value > 0 && value < 100
          ? `${fileSize(size)} · ${timeLeft(started, value)}` : fileSize(size);
      });
    }
    sending.addEventListener("load", () => {
      if (request !== sending) return;
      request = null;
      const answer = parsedAnswer(sending.responseText);
      if (sending.status === 200 && answer.ready) {
        accept(answer, size);
      } else if (answer.field === "url") {
        show("empty");
        refuseAddress(answer.error);
      } else {
        show("refused", answer.error || CHECK_ERROR);
      }
    });
    sending.addEventListener("error", () => {
      if (request !== sending) return;
      request = null;
      show("refused", CHECK_ERROR);
    });
    sending.send(data);
  }

  function upload(file) {
    check(file.name, ["logo", file], file.size, true);
    progress(0);
    show("uploading", fileSize(file.size));
  }

  function importAddress() {
    const value = address.elements.url.value.trim();
    const target = parsedAddress(value);
    if (!target) {
      reset();
      refuseAddress(ADDRESS_ERROR);
      return;
    }
    const name = target.pathname.split("/").filter(Boolean).pop() ?? target.host;
    check(name, ["url", value], undefined, false);
    show("importing", `Importing from ${target.host}…`);
  }

  choose.addEventListener("click", () => input.click());
  input.addEventListener("change", () => {
    if (input.files.length) upload(input.files[0]);
  });
  drop.addEventListener("dragover", event => {
    event.preventDefault();
    drop.classList.add("is-dragging");
  });
  drop.addEventListener("dragleave", () => drop.classList.remove("is-dragging"));
  drop.addEventListener("drop", event => {
    event.preventDefault();
    drop.classList.remove("is-dragging");
    if (event.dataTransfer.files.length) upload(event.dataTransfer.files[0]);
  });
  address.addEventListener("submit", event => {
    event.preventDefault();
    if (!importButton.disabled) importAddress();
  });
  address.elements.url.addEventListener("input", () => refuseAddress(""));
  cancel.addEventListener("click", () => {
    reset();
    choose.focus();
  });
  dialog.addEventListener("close", () => {
    reset();
    address.reset();
  });
}

const dialog = document.querySelector("[data-logo-dialog]");
if (dialog) logoDialog(dialog);
