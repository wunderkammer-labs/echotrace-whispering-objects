function quoted(text) {
  return `“${text}”`;
}

function watch(select) {
  const trigger = select.querySelector(".select-trigger");
  const shown = select.querySelector(".select-value");
  const field = select.querySelector('input[type="hidden"]');
  const menu = select.querySelector(".select-menu");
  const find = select.querySelector(".select-find");
  const empty = select.querySelector(".select-empty");
  const note = select.querySelector(".select-note");
  const box = select.querySelector("[data-select-open-box]");
  const initial = field?.value ?? "";
  const initialText = shown?.textContent ?? "";
  const initialPlaceholder = shown?.hasAttribute("data-placeholder") ?? false;
  if (field) field.dataset.initial = initial;
  const { noun, nouns } = select.dataset;
  let active = null;

  const groupsOf = () => [...select.querySelectorAll(".select-group")];
  const optionsOf = () => [...select.querySelectorAll(".select-option")];

  const swapBox = (open) => {
    if (!box) return;
    box.hidden = !open;
    trigger.hidden = open;
  };

  const choosable = () => optionsOf().filter((option) => !option.hidden && option.getAttribute("aria-disabled") !== "true");

  function activate(option) {
    active?.classList.remove("is-active");
    active = option;
    if (option) {
      option.classList.add("is-active");
      option.scrollIntoView({ block: "nearest" });
      find?.setAttribute("aria-activedescendant", option.id);
    } else {
      find?.removeAttribute("aria-activedescendant");
    }
  }

  function filter() {
    const query = (find?.value ?? "").trim();
    const words = query.toLowerCase();
    let matches = 0;
    for (const option of optionsOf()) {
      option.hidden = !select.hasAttribute("data-remote-filter") && !option.dataset.find.toLowerCase().includes(words);
      if (!option.hidden) matches += 1;
    }
    for (const group of groupsOf()) {
      group.hidden = !group.querySelector(".select-option:not([hidden])");
      group.querySelector(".select-heading")?.toggleAttribute("hidden", query !== "");
    }
    empty.hidden = !query || matches > 0;
    empty.textContent = matches ? "" : `No ${noun} matches ${quoted(query)}.`;
    const total = select.dataset.total;
    note.hidden = !query || matches === 0;
    note.textContent = total
      ? `${matches} of ${total} ${nouns} match ${quoted(query)}`
      : `${matches} ${matches === 1 ? `${noun} matches` : `${nouns} match`} ${quoted(query)}`;
    activate(query ? choosable()[0] ?? null : null);
  }

  select.refilter = filter;
  select.closeMenu = close;

  function open() {
    menu.hidden = false;
    trigger.setAttribute("aria-expanded", "true");
    swapBox(true);
    if (find) {
      find.value = "";
      find.focus();
    }
    select.dispatchEvent(new Event("select-open"));
  }

  function close() {
    menu.hidden = true;
    trigger.setAttribute("aria-expanded", "false");
    swapBox(false);
    activate(null);
    trigger.focus();
    select.dispatchEvent(new Event("select-close"));
  }

  function choose(option) {
    for (const each of optionsOf()) each.setAttribute("aria-selected", String(each === option));
    field.value = option.dataset.value;
    shown.textContent = option.querySelector(".select-option-label").textContent;
    shown.removeAttribute("data-placeholder");
    close();
    field.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function step(by) {
    const list = choosable();
    if (!list.length) return;
    const at = list.indexOf(active);
    activate(list[at === -1 ? (by > 0 ? 0 : list.length - 1) : Math.min(Math.max(at + by, 0), list.length - 1)]);
  }

  trigger.addEventListener("click", () => (menu.hidden ? open() : close()));
  trigger.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (menu.hidden) open();
      else step(event.key === "ArrowDown" ? 1 : -1);
    } else if (event.key === "Escape" && !menu.hidden) {
      event.preventDefault();
      close();
    }
  });
  if (!select.hasAttribute("data-remote-filter")) find?.addEventListener("input", filter);
  find?.addEventListener("keydown", (event) => {
    const moves = { ArrowDown: 1, ArrowUp: -1 };
    if (event.key in moves) {
      event.preventDefault();
      step(moves[event.key]);
    } else if (event.key === "Enter") {
      event.preventDefault();
      if (active) choose(active);
      else menu.querySelector(".select-empty-action:not([hidden])")?.click();
    } else if (event.key === "Escape") {
      event.preventDefault();
      close();
    } else if (event.key === "Tab") {
      if (!event.shiftKey && menu.querySelector(".select-empty-action:not([hidden])")) return;
      menu.hidden = true;
      trigger.setAttribute("aria-expanded", "false");
      swapBox(false);
    }
  });
  menu.addEventListener("mousedown", (event) => event.preventDefault());
  menu.addEventListener("click", (event) => {
    const option = event.target.closest?.(".select-option");
    if (option && option.getAttribute("aria-disabled") !== "true") choose(option);
  });
  document.addEventListener("pointerdown", (event) => {
    if (!menu.hidden && !select.contains(event.target)) {
      menu.hidden = true;
      trigger.setAttribute("aria-expanded", "false");
      swapBox(false);
    }
  });
  field?.form?.addEventListener("reset", () => {
    setTimeout(() => {
      field.value = initial;
      shown.textContent = initialText;
      if (initialPlaceholder) shown.setAttribute("data-placeholder", "");
      else shown.removeAttribute("data-placeholder");
      for (const each of optionsOf()) {
        each.setAttribute("aria-selected", String(each.dataset.value === initial));
      }
    }, 0);
  });
}

for (const select of document.querySelectorAll("[data-select]")) watch(select);
