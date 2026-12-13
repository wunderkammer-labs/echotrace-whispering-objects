function quoted(text) {
  return `“${text}”`;
}

function watch(select) {
  const trigger = select.querySelector(".select-trigger");
  const shown = select.querySelector(".select-value");
  const field = select.querySelector('input[type="hidden"]');
  const menu = select.querySelector(".select-menu");
  const find = select.querySelector(".select-find");
  const groups = [...select.querySelectorAll(".select-group")];
  const options = [...select.querySelectorAll(".select-option")];
  const empty = select.querySelector(".select-empty");
  const note = select.querySelector(".select-note");
  const { noun, nouns } = select.dataset;
  let active = null;

  const choosable = () => options.filter((option) => !option.hidden && option.getAttribute("aria-disabled") !== "true");

  function activate(option) {
    active?.classList.remove("is-active");
    active = option;
    if (option) {
      option.classList.add("is-active");
      option.scrollIntoView({ block: "nearest" });
      find.setAttribute("aria-activedescendant", option.id);
    } else {
      find.removeAttribute("aria-activedescendant");
    }
  }

  function filter() {
    const query = find.value.trim();
    const words = query.toLowerCase();
    let matches = 0;
    for (const option of options) {
      option.hidden = !option.dataset.find.toLowerCase().includes(words);
      if (!option.hidden) matches += 1;
    }
    for (const group of groups) {
      group.hidden = !group.querySelector(".select-option:not([hidden])");
      group.querySelector(".select-heading")?.toggleAttribute("hidden", query !== "");
    }
    empty.hidden = !query || matches > 0;
    empty.textContent = matches ? "" : `No ${noun} matches ${quoted(query)}.`;
    note.hidden = !query || matches === 0;
    note.textContent = `${matches} ${matches === 1 ? `${noun} matches` : `${nouns} match`} ${quoted(query)}`;
    activate(query ? choosable()[0] ?? null : null);
  }

  function open() {
    menu.hidden = false;
    trigger.setAttribute("aria-expanded", "true");
    find.value = "";
    filter();
    find.focus();
  }

  function close() {
    menu.hidden = true;
    trigger.setAttribute("aria-expanded", "false");
    activate(null);
    trigger.focus();
  }

  function choose(option) {
    for (const each of options) each.setAttribute("aria-selected", String(each === option));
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
      open();
    }
  });
  find.addEventListener("input", filter);
  find.addEventListener("keydown", (event) => {
    const moves = { ArrowDown: 1, ArrowUp: -1 };
    if (event.key in moves) {
      event.preventDefault();
      step(moves[event.key]);
    } else if (event.key === "Enter") {
      event.preventDefault();
      if (active) choose(active);
    } else if (event.key === "Escape") {
      event.preventDefault();
      close();
    } else if (event.key === "Tab") {
      menu.hidden = true;
      trigger.setAttribute("aria-expanded", "false");
    }
  });
  for (const option of options) {
    option.addEventListener("mousedown", (event) => event.preventDefault());
    option.addEventListener("click", () => {
      if (option.getAttribute("aria-disabled") !== "true") choose(option);
    });
  }
  document.addEventListener("pointerdown", (event) => {
    if (!menu.hidden && !select.contains(event.target)) {
      menu.hidden = true;
      trigger.setAttribute("aria-expanded", "false");
    }
  });
}

for (const select of document.querySelectorAll("[data-select]")) watch(select);
