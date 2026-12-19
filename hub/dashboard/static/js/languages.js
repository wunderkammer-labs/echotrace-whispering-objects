const picker = document.querySelector("[data-language-picker]");

if (picker) {
  const select = picker.querySelector("[data-select]");
  const find = select.querySelector(".select-find");
  const list = select.querySelector(".select-list");
  const menu = select.querySelector(".select-menu");
  const empty = select.querySelector(".select-empty");
  const shown = select.querySelector(".select-value");
  const field = select.querySelector('input[type="hidden"]');
  const original = list.cloneNode(true);
  const nameInput = picker.querySelector("[data-language-name]");
  const direction = picker.querySelector("[data-language-direction]");
  const submit = picker.closest("dialog").querySelector("[data-language-submit]");
  const addButton = document.createElement("button");
  addButton.type = "button";
  addButton.className = "select-empty-action type-interface-body";
  addButton.hidden = true;
  empty.after(addButton);

  let activeRequest;
  let fullCatalogue;

  const reset = () => {
    activeRequest?.abort();
    list.replaceChildren(...original.cloneNode(true).children);
    shown.textContent = "Choose a language";
    shown.setAttribute("data-placeholder", "");
    field.value = "";
    nameInput.value = "";
    direction.hidden = true;
    direction.querySelector('input[value="ltr"]').checked = true;
    submit.disabled = true;
    addButton.hidden = true;
    find.value = "";
    select.refilter?.();
  };

  const showTyped = (name) => {
    if (!name) return;
    select.closeMenu?.();
    shown.textContent = name;
    shown.removeAttribute("data-placeholder");
    field.value = "";
    nameInput.value = name;
    direction.hidden = false;
    submit.disabled = false;
  };

  const rebuild = (entries) => {
    list.replaceChildren();
    const fragment = document.createDocumentFragment();
    let group = null;
    for (const [index, entry] of entries.entries()) {
      const key = String(entry.group);
      if (!group || group.dataset.languageGroup !== key) {
        group = document.createElement("div");
        group.dataset.languageGroup = key;
        group.className = "select-group";
        group.setAttribute("role", "group");
        if (key) group.setAttribute("aria-label", key);
        if (key) {
          const heading = document.createElement("div");
          heading.className = "select-heading";
          heading.setAttribute("aria-hidden", "true");
          heading.textContent = key;
          group.append(heading);
        }
        fragment.append(group);
      }
      const option = document.createElement("div");
      option.className = "select-option type-interface-body";
      option.id = `${list.id}-result-${index}`;
      option.setAttribute("role", "option");
      option.dataset.value = String(entry.tag);
      option.dataset.find = `${entry.label} ${entry.tag}`.toLowerCase();
      option.setAttribute("aria-selected", "false");
      if (entry.added) option.setAttribute("aria-disabled", "true");
      const main = document.createElement("span");
      main.className = "select-option-main";
      const label = document.createElement("bdi");
      label.className = "select-option-label";
      label.textContent = String(entry.label);
      main.append(label);
      option.append(main);
      if (entry.added) {
        const detail = document.createElement("span");
        detail.className = "select-option-detail";
        detail.textContent = "Added";
        option.append(detail);
      }
      group.append(option);
    }
    list.replaceChildren(fragment);
    select.refilter?.();
  };

  const loadEntries = async () => {
    const query = find.value.trim();
    activeRequest?.abort();
    const controller = new AbortController();
    activeRequest = controller;
    addButton.hidden = true;
    try {
      if (!query && fullCatalogue) {
        rebuild(fullCatalogue);
        return;
      }
      if (query) list.replaceChildren();
      const response = await fetch(`/story/languages/picker?q=${encodeURIComponent(query)}`, {
        headers: { Accept: "application/json" },
        signal: controller.signal,
      });
      if (!response.ok || response.redirected) throw new Error("catalogue unavailable");
      const entries = await response.json();
      if (controller.signal.aborted || menu.hidden) return;
      if (!query) fullCatalogue = entries;
      rebuild(entries);
      addButton.hidden = !query || entries.length > 0;
      addButton.textContent = `Add “${query}” as a language`;
    } catch {
      if (controller.signal.aborted || menu.hidden) return;
      empty.textContent = "Languages could not be loaded. Try again.";
      empty.hidden = false;
    }
  };
  find.addEventListener("input", loadEntries);
  select.addEventListener("select-open", loadEntries);
  select.addEventListener("select-close", () => activeRequest?.abort());

  addButton.addEventListener("click", () => showTyped(find.value.trim()));
  field.addEventListener("change", () => {
    submit.disabled = false;
    nameInput.value = "";
    direction.hidden = true;
  });

  const dialog = picker.closest("dialog");
  dialog.addEventListener("close", reset);
  document.querySelector('[data-dialog="add-language-dialog"]')?.addEventListener("click", reset);
}

const listenButtons = document.querySelectorAll("[data-listen]");
let playing = null;
for (const button of listenButtons) {
  button.addEventListener("click", () => {
    if (playing?.button === button) {
      playing.audio.pause();
      return;
    }
    playing?.audio.pause();
    const audio = new Audio(button.dataset.listen);
    const reset = () => {
      button.classList.remove("is-playing");
      button.ariaPressed = "false";
      if (playing?.audio === audio) playing = null;
    };
    audio.addEventListener("ended", reset);
    audio.addEventListener("pause", reset);
    playing = { audio, button };
    button.classList.add("is-playing");
    button.ariaPressed = "true";
    audio.play().catch((error) => {
      reset();
      if (error.name !== "AbortError") document.dispatchEvent(new CustomEvent("toast", {
        detail: { message: "The recording couldn’t play. Try again.", tone: "error" },
      }));
    });
  });
}
