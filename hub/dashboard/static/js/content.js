const token = document.querySelector("[data-content-csrf]");
const TOO_LARGE = "That recording is larger than 100 MB.";
const AUDIO_LIMIT_BYTES = 100 * 1024 * 1024;

if (token) {
  const csrf = token.value;
  const objectId = token.dataset.objectId;
  const addPage = objectId === "";
  const draft = document.querySelector('input[name="draft"]')?.value;
  const audioInput = document.querySelector("[data-content-audio-input]");
  const transcriptDialog = document.querySelector("[data-transcript-dialog]");
  const transcriptInput = document.querySelector("[data-transcript-input]");
  const transcriptFileInput = document.querySelector("[data-transcript-file-input]");
  const removeDialog = document.querySelector("[data-remove-dialog]");

  const base = token.dataset.contentBase || `/story/objects/${objectId}/content`;
  const contentUrl = (kind) => `${base}/${kind}`;
  const rowQuery = (button) =>
    `purpose=${encodeURIComponent(button.dataset.purpose)}&language_id=${encodeURIComponent(button.dataset.languageId)}`;

  let player = null;
  const stopPlayer = () => {
    for (const button of document.querySelectorAll("[data-audio-play][data-playing]")) {
      delete button.dataset.playing;
    }
    if (player) player.pause();
    player = null;
  };

  for (const button of document.querySelectorAll("[data-audio-play]")) {
    button.addEventListener("click", () => {
      if (player && button.dataset.playing) {
        stopPlayer();
        return;
      }
      stopPlayer();
      player = new Audio(button.dataset.src);
      button.dataset.playing = "true";
      player.addEventListener("ended", stopPlayer);
      player.addEventListener("error", stopPlayer);
      player.play();
    });
  }

  const audioParts = (cell) => ({
    line: cell.querySelector("[data-audio-line]"),
    empty: cell.querySelector("[data-audio-empty]"),
    progress: cell.querySelector("[data-audio-progress]"),
    progressText: cell.querySelector("[data-audio-progress-text]"),
    error: cell.querySelector("[data-audio-error]"),
    errorText: cell.querySelector("[data-audio-error-text]"),
  });

  const setAudioError = (cell, message) => {
    const parts = audioParts(cell);
    parts.error.hidden = !message;
    parts.errorText.textContent = message ?? "";
  };

  const transcriptParts = (cell) => ({
    line: cell.querySelector("[data-transcript-line]"),
    empty: cell.querySelector("[data-transcript-empty]"),
    error: cell.querySelector("[data-transcript-error]"),
    errorText: cell.querySelector("[data-transcript-error-text]"),
  });

  const setTranscriptError = (cell, message) => {
    const parts = transcriptParts(cell);
    parts.error.hidden = !message;
    parts.errorText.textContent = message ?? "";
  };

  const setTranscriptDialogError = (message) => {
    const error = transcriptDialog.querySelector("[data-transcript-error]");
    const errorText = transcriptDialog.querySelector("[data-transcript-error-text]");
    error.hidden = !message;
    errorText.textContent = message ?? "";
  };

  const refreshMenu = (cell) => {
    const menu = cell.closest("tr").querySelector("[data-menu]");
    if (!menu) return;
    const row = cell.closest("tr");
    const hasAudio = row.querySelector('[data-content-cell="audio"] [data-audio-empty]').hidden;
    const hasTranscript = row.querySelector('[data-content-cell="transcript"] [data-transcript-empty]').hidden;
    menu.hidden = !(hasAudio || hasTranscript);
    menu.querySelector('[data-content-remove="audio"]').hidden = !hasAudio;
    menu.querySelector('[data-content-remove="transcript"]').hidden = !hasTranscript;
  };

  const formatDuration = (ms) =>
    `${Math.floor(ms / 60000)}:${String(Math.floor((ms % 60000) / 1000)).padStart(2, "0")}`;

  const clearStagedRef = (cell, kind) => {
    const name = kind === "audio" ? "staged_audio" : "staged_transcript";
    for (const input of cell.querySelectorAll(`input[name="${name}"]`)) {
      input.remove();
    }
  };

  const stagedId = (cell, kind) =>
    cell.querySelector(`input[name="staged_${kind}"]`)?.value.split("|")[0] || "";

  const setStagedRef = (cell, kind, staged) => {
    const name = kind === "audio" ? "staged_audio" : "staged_transcript";
    clearStagedRef(cell, kind);
    const input = document.createElement("input");
    input.type = "hidden";
    input.name = name;
    input.value = `${staged}|${cell.dataset.purpose}|${cell.dataset.languageId}`;
    cell.append(input);
  };

  let uploadButton = null;

  const startUpload = (cell, file) => {
    const parts = audioParts(cell);
    if (file.size > AUDIO_LIMIT_BYTES) {
      setAudioError(cell, TOO_LARGE);
      return;
    }
    const hadAudio = !parts.line.hidden;
    parts.line.hidden = true;
    parts.empty.hidden = true;
    parts.error.hidden = true;
    parts.progress.hidden = false;
    parts.progressText.textContent = `Uploading ${file.name} · 0%`;
    const body = new FormData();
    body.append("csrf", csrf);
    if (draft) body.append("draft", draft);
    body.append("purpose", cell.dataset.purpose);
    body.append("language_id", cell.dataset.languageId);
    body.append("audio", file);
    body.append("content_version", cell.closest("tr").dataset.contentVersion);
    const request = new XMLHttpRequest();
    request.open("POST", contentUrl("audio"));
    request.upload.addEventListener("progress", (event) => {
      if (!event.lengthComputable) return;
      const percent = Math.round((event.loaded / event.total) * 100);
      parts.progressText.textContent = `Uploading ${file.name} · ${percent}%`;
    });
    const settle = (result, failed) => {
      parts.progress.hidden = true;
      if (failed) {
        parts.line.hidden = !hadAudio;
        parts.empty.hidden = hadAudio;
        setAudioError(cell, result?.error || "The upload didn’t finish. Upload the file again.");
      } else {
        if (addPage) {
          const play = parts.line.querySelector("[data-audio-play]");
          play.dataset.src =
            `${base}/audio?draft=${encodeURIComponent(draft)}&staged=${encodeURIComponent(result.staged)}` +
            `&purpose=${encodeURIComponent(cell.dataset.purpose)}` +
            `&language_id=${encodeURIComponent(cell.dataset.languageId)}`;
          setStagedRef(cell, "audio", result.staged);
        }
        parts.line.hidden = false;
        parts.empty.hidden = true;
        parts.line.querySelector("[data-audio-name]").textContent =
          `${result.name} · ${formatDuration(result.duration_ms)}`;
        setAudioError(cell, "");
        if (!addPage) cell.closest("tr").dataset.contentVersion = result.version;
      }
      refreshMenu(cell);
    };
    request.addEventListener("load", () => {
      let result;
      try {
        result = JSON.parse(request.responseText || "null");
      } catch {
        result = null;
      }
      if (request.status === 413) result = { error: TOO_LARGE };
      settle(result, request.status !== 200 || !result?.ok);
    });
    request.addEventListener("error", () => settle(null, true));
    request.send(body);
  };

  for (const button of document.querySelectorAll("[data-content-upload]")) {
    button.addEventListener("click", () => {
      uploadButton = button;
      audioInput.click();
    });
  }

  audioInput.addEventListener("change", () => {
    const file = audioInput.files[0];
    audioInput.value = "";
    if (!file || !uploadButton) return;
    startUpload(uploadButton.closest('[data-content-cell="audio"]'), file);
    uploadButton = null;
  });

  let transcriptTarget = null;

  const openTranscriptDialog = (button) => {
    const cell = button.closest('[data-content-cell="transcript"]');
    const adding = button.hasAttribute("data-content-add");
    const { language, direction, tag, purpose } = button.dataset;
    const words = {
      whisper: "Whisper",
      prompt: "Prompt",
      conclusion: "Conclusion",
      general: "General prompt",
    };
    transcriptTarget = { cell, adding };
    transcriptDialog.querySelector("[data-transcript-title]").textContent =
      `${adding ? "Add the" : "Edit the"} ${language} transcript`;
    transcriptDialog.querySelector("[data-transcript-context]").textContent =
      `Visitors who read instead of listen see this ${words[purpose].toLowerCase()} in ${language}.`;
    transcriptInput.dir = direction === "rtl" ? "rtl" : "ltr";
    transcriptInput.lang = tag;
    transcriptInput.value = "";
    transcriptDialog.querySelector("[data-transcript-file]").hidden = true;
    setTranscriptError(cell, "");
    setTranscriptDialogError("");
    const stagedQuery = addPage ? `&draft=${encodeURIComponent(draft)}&staged=${encodeURIComponent(stagedId(cell, "transcript"))}` : "";
    const existing = adding
      ? Promise.resolve("")
      : fetch(`${contentUrl("transcript")}?${rowQuery(button)}${stagedQuery}`).then((response) =>
          response.ok ? response.json() : Promise.reject(null)
        ).then((data) => data.text ?? "").catch(() => "");
    existing.then((text) => {
      transcriptInput.value = text;
      transcriptDialog.showModal();
      transcriptInput.focus();
    });
  };

  for (const button of document.querySelectorAll("[data-content-edit], [data-content-add]")) {
    button.addEventListener("click", () => openTranscriptDialog(button));
  }

  document.querySelector("[data-transcript-choose]").addEventListener("click", () => transcriptFileInput.click());

  transcriptFileInput.addEventListener("change", () => {
    const file = transcriptFileInput.files[0];
    transcriptFileInput.value = "";
    if (!file) return;
    file.arrayBuffer().then((buffer) => {
      try {
        transcriptInput.value = new TextDecoder("utf-8", { fatal: true }).decode(buffer);
      } catch {
        setTranscriptDialogError("That file is not UTF-8 text. Upload it as UTF-8, or type the text instead.");
        return;
      }
      const line = transcriptDialog.querySelector("[data-transcript-file]");
      line.hidden = false;
      line.querySelector("[data-transcript-file-name]").textContent =
        `${file.name} loaded. Save to keep it.`;
      setTranscriptError(transcriptTarget.cell, "");
      setTranscriptDialogError("");
    });
  });

  document.querySelector("[data-transcript-cancel]").addEventListener("click", () => transcriptDialog.close());

  document.querySelector("[data-transcript-save]").addEventListener("click", () => {
    const text = transcriptInput.value;
    if (!text.trim()) {
      setTranscriptDialogError("Write the transcript before saving.");
      return;
    }
    const body = new FormData();
    body.append("csrf", csrf);
    if (draft) body.append("draft", draft);
    body.append("purpose", transcriptTarget.cell.dataset.purpose);
    body.append("language_id", transcriptTarget.cell.dataset.languageId);
    body.append("text", text);
    body.append("content_version", transcriptTarget.cell.closest("tr").dataset.contentVersion);
    fetch(contentUrl("transcript"), { method: "POST", body }).then((response) => response.json()).then((result) => {
      if (!result.ok) {
        setTranscriptDialogError(result.error || "That transcript could not be saved.");
        return;
      }
      setTranscriptDialogError("");
      setTranscriptError(transcriptTarget.cell, "");
      transcriptDialog.close();
      if (!addPage) transcriptTarget.cell.closest("tr").dataset.contentVersion = result.version;
      if (addPage) setStagedRef(transcriptTarget.cell, "transcript", result.staged);
      transcriptParts(transcriptTarget.cell).line.hidden = false;
      transcriptParts(transcriptTarget.cell).empty.hidden = true;
      refreshMenu(transcriptTarget.cell);
    });
  });

  let removeTarget = null;

  for (const item of document.querySelectorAll("[data-content-remove]")) {
    item.addEventListener("click", () => {
      const menu = item.closest("[data-menu]");
      menu.querySelector("[data-menu-panel]").hidden = true;
      menu.querySelector("[data-menu-button]").setAttribute("aria-expanded", "false");
      const row = menu.closest("tr");
      const kind = item.dataset.contentRemove;
      const language = row.querySelector('[data-content-cell="transcript"] [data-content-add]').dataset.language;
      const audio = kind === "audio";
      removeTarget = {
        kind,
        audio,
        purpose: menu.dataset.purpose,
        languageId: menu.dataset.languageId,
        cell: row.querySelector(`[data-content-cell="${kind === "audio" ? "audio" : "transcript"}"]`),
      };
      removeDialog.querySelector("[data-remove-title]").textContent =
        `Remove the ${language} ${audio ? "audio" : "transcript"}?`;
      removeDialog.querySelector("[data-remove-body]").textContent = audio
        ? "The recording is deleted from the hub, and the object stops playing it. This can’t be undone."
        : "The transcript text is deleted. You can add it again.";
      removeDialog.querySelector("[data-remove-confirm] span").textContent =
        audio ? "Remove audio" : "Remove transcript";
      removeDialog.showModal();
    });
  }

  document.querySelector("[data-remove-cancel]").addEventListener("click", () => removeDialog.close());

  document.querySelector("[data-remove-confirm]").addEventListener("click", () => {
    const body = new FormData();
    body.append("csrf", csrf);
    if (draft) body.append("draft", draft);
    body.append("purpose", removeTarget.purpose);
    body.append("language_id", removeTarget.languageId);
    body.append("kind", removeTarget.kind);
    if (addPage) body.append("staged", stagedId(removeTarget.cell, removeTarget.kind));
    body.append("content_version", removeTarget.cell.closest("tr").dataset.contentVersion);
    fetch(addPage ? contentUrl("discard") : contentUrl("remove"), { method: "POST", body }).then((response) => response.json()).then((result) => {
      removeDialog.close();
      if (!result.ok) {
        setAudioError(removeTarget.cell, result.error || "That file could not be removed.");
        return;
      }
      const parts = removeTarget.audio ? audioParts(removeTarget.cell) : transcriptParts(removeTarget.cell);
      parts.line.hidden = true;
      parts.empty.hidden = false;
      if (addPage) clearStagedRef(removeTarget.cell, removeTarget.kind);
      else removeTarget.cell.closest("tr").dataset.contentVersion = result.version;
      if (removeTarget.audio) setAudioError(removeTarget.cell, "");
      else setTranscriptError(removeTarget.cell, "");
      refreshMenu(removeTarget.cell);
    });
  });
}