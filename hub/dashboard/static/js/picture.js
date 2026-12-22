function fileSize(bytes) {
  if (bytes < 1_000_000) return `${Math.max(1, Math.round(bytes / 1000))} KB`;
  return `${(bytes / 1_000_000).toFixed(1)} MB`;
}

const dialog = document.querySelector("[data-picture-dialog]");

if (dialog) {
  const base = dialog.dataset.pictureBase;
  const form = document.querySelector("#object-form");
  const draft = form.elements.draft.value;
  let candidate = null;
  let attempt = 0;
  const title = dialog.querySelector("[data-picture-title]");
  const drop = dialog.querySelector("[data-picture-drop]");
  const choose = dialog.querySelector("[data-picture-choose]");
  const filePicker = dialog.querySelector("[data-picture-input]");
  const urlInput = dialog.querySelector("#picture-url");
  const importButton = dialog.querySelector("[data-picture-import]");
  const urlError = dialog.querySelector("[data-picture-url-error]");
  const urlErrorText = dialog.querySelector("[data-picture-url-error-text]");
  const fileRow = dialog.querySelector("[data-picture-file]");
  const thumb = dialog.querySelector("[data-picture-thumb]");
  const blank = dialog.querySelector("[data-picture-blank]");
  const nameSpan = dialog.querySelector("[data-picture-name]");
  const statusSpan = dialog.querySelector("[data-picture-status]");
  const spinner = dialog.querySelector("[data-picture-spinner]");
  const errorLine = dialog.querySelector("[data-picture-error]");
  const errorText = dialog.querySelector("[data-picture-error-text]");
  const check = dialog.querySelector("[data-picture-check]");
  const useButton = dialog.querySelector("[data-picture-use]");
  const csrf = dialog.querySelector('input[name="csrf"]').value;
  const addressError = "We couldn’t open that address. Check the link, or download the picture and choose the file.";
  const transferError = "The picture didn’t finish arriving. Check the connection and try again.";

  let busy = false;
  let used = false;

  const post = (path, entries) => {
    const body = new FormData();
    body.append("csrf", csrf);
    body.append("draft", draft);
    for (const [key, value] of entries) body.append(key, value);
    return fetch(path, { method: "POST", body }).then((response) => response.json());
  };

  const show = (state, name = "", status = "", spinning = false, error = "") => {
    urlError.hidden = state !== "empty" || !urlErrorText.textContent;
    fileRow.hidden = state === "empty";
    fileRow.dataset.state = error ? "error" : "ok";
    thumb.hidden = state !== "ready";
    blank.hidden = state === "ready";
    nameSpan.textContent = name;
    statusSpan.textContent = status;
    spinner.hidden = !spinning;
    errorLine.hidden = !error;
    errorText.textContent = error;
    check.hidden = state !== "ready";
    useButton.disabled = busy || state !== "ready";
  };

  const reset = () => {
    busy = false;
    candidate = null;
    filePicker.value = "";
    urlInput.value = "";
    importButton.disabled = true;
    urlErrorText.textContent = "";
    urlError.hidden = true;
    errorText.textContent = "";
    thumb.removeAttribute("src");
    choose.disabled = false;
    show("empty");
  };

  const discard = (id) => post(`${base}/discard`, [["staged_picture", id]]);
  const accepted = (result, started) => {
    if (started !== attempt || !dialog.open) {
      if (result.staged) discard(result.staged);
      return;
    }
    if (candidate) discard(candidate);
    candidate = result.staged;
    busy = false;
    thumb.src = result.url;
    show("ready", result.name, `${fileSize(result.size)} · Ready`);
  };

  const failed = (name, message) => {
    busy = false;
    importButton.disabled = !urlInput.value.trim();
    choose.disabled = false;
    show("failed", name, "", false, message);
  };

  const upload = (file) => {
    const started = ++attempt;
    busy = true;
    importButton.disabled = true;
    choose.disabled = true;
    show("progress", file.name, "Uploading · 0%", true);
    const body = new FormData();
    body.append("csrf", csrf);
    body.append("draft", draft);
    body.append("picture", file);
    const request = new XMLHttpRequest();
    request.open("POST", base);
    request.upload.onprogress = (event) => {
      if (!event.lengthComputable) return;
      const percent = Math.round((event.loaded / event.total) * 100);
      statusSpan.textContent = percent >= 100 ? "Checking picture…" : `Uploading · ${percent}%`;
    };
    request.onerror = () => failed(file.name, transferError);
    request.onload = () => {
      try {
        const result = JSON.parse(request.responseText);
        if (result.staged) accepted(result, started);
        else if (started === attempt) failed(file.name, result.error || transferError);
      } catch {
        if (started === attempt) failed(file.name, transferError);
      }
    };
    request.send(body);
  };

  const importUrl = () => {
    const started = ++attempt;
    busy = true;
    importButton.disabled = true;
    choose.disabled = true;
    urlErrorText.textContent = "";
    urlError.hidden = true;
    let target;
    try {
      target = new URL(urlInput.value);
    } catch {
      failed("", addressError);
      return;
    }
    const host = target.host;
    const fileName = target.pathname.split("/").filter(Boolean).pop() ?? "";
    show("progress", fileName, `Importing from ${host}…`, true);
    post(`${base}/url`, [["url", urlInput.value]])
      .then((result) => {
        if (started !== attempt) {
          if (result.staged) discard(result.staged);
          return;
        }
        if (result.error) {
          busy = false;
          importButton.disabled = !urlInput.value.trim();
          choose.disabled = false;
          show("empty");
          urlErrorText.textContent = result.error;
          urlError.hidden = false;
          urlInput.setAttribute("data-invalid", "");
        } else {
          accepted(result, started);
          urlInput.removeAttribute("data-invalid");
        }
      })
      .catch(() => {
        if (started !== attempt) return;
        busy = false;
        importButton.disabled = !urlInput.value.trim();
        choose.disabled = false;
        show("empty");
        urlErrorText.textContent = addressError;
        urlError.hidden = false;
        urlInput.setAttribute("data-invalid", "");
      });
  };

  const bindOpeners = () => {
    for (const opener of document.querySelectorAll("[data-picture-open]")) {
      if (opener.dataset.pictureBound) continue;
      opener.dataset.pictureBound = "true";
      opener.addEventListener("click", () => {
        reset();
        used = false;
        title.textContent = dialog.dataset.hasPicture === "1" ? "Replace picture" : "Upload picture";
        dialog.showModal();
      });
    }
  };
  bindOpeners();

  choose.addEventListener("click", () => filePicker.click());
  filePicker.addEventListener("change", () => {
    if (filePicker.files.length) upload(filePicker.files[0]);
  });
  importButton.addEventListener("click", importUrl);
  urlInput.addEventListener("input", () => {
    importButton.disabled = busy || !urlInput.value.trim();
    urlInput.removeAttribute("data-invalid");
  });
  drop.addEventListener("dragover", (event) => event.preventDefault());
  drop.addEventListener("drop", (event) => {
    event.preventDefault();
    if (!busy && event.dataTransfer.files.length) upload(event.dataTransfer.files[0]);
  });

  const refreshPicture = async (id) => {
    const url = new URL(window.location.href);
    url.searchParams.set("draft", draft);
    if (id) url.searchParams.set("picture", id);
    else url.searchParams.delete("picture");
    const response = await fetch(url);
    if (!response.ok) throw new Error(transferError);
    const fresh = new DOMParser().parseFromString(await response.text(), "text/html");
    const cell = fresh.querySelector("[data-picture]");
    if (!cell) throw new Error(transferError);
    const description = form.elements.picture_description?.value;
    document.querySelector("[data-picture]").replaceWith(cell);
    if (description !== undefined && form.elements.picture_description) {
      form.elements.picture_description.value = description;
    }
    window.history.replaceState(null, "", url);
    if (id) form.dataset.unsavedStaged = `${base}/discard`;
    else delete form.dataset.unsavedStaged;
    form.dispatchEvent(new Event("input", { bubbles: true }));
    bindOpeners();
  };

  useButton.addEventListener("click", async () => {
    if (!candidate) return;
    busy = true;
    useButton.disabled = true;
    const previous = form.elements.staged_picture?.value;
    try {
      await refreshPicture(candidate);
      if (previous && previous !== candidate) discard(previous);
      used = true;
      dialog.close();
    } catch {
      failed(nameSpan.textContent, transferError);
    }
  });

  form.addEventListener("click", async (event) => {
    if (!event.target.closest("[data-picture-discard]")) return;
    const selected = form.elements.staged_picture?.value;
    if (selected) {
      await discard(selected);
      await refreshPicture(null);
    }
  });

  for (const cancel of document.querySelectorAll("[data-picture-cancel]")) {
    cancel.addEventListener("click", () => dialog.close());
  }
  dialog.addEventListener("close", () => {
    attempt += 1;
    if (!used && candidate) discard(candidate);
  });
}