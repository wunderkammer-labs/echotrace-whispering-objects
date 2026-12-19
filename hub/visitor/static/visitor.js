(() => {
  const menu = document.querySelector(".visitor-language-menu");
  if (!menu) return;
  const summary = menu.querySelector("summary");
  const sheet = menu.querySelector("[data-language-sheet]");
  const overlay = menu.querySelector("[data-language-overlay]");
  const close = menu.querySelector("[data-language-close]");
  if (!summary || !sheet || !overlay) return;

  const focusable = () => [...sheet.querySelectorAll("a, button")].filter(element => !element.hidden);

  function closeMenu({ restoreFocus = true } = {}) {
    menu.open = false;
    document.documentElement.classList.remove("visitor-sheet-open");
    if (restoreFocus && summary) summary.focus();
  }

  menu.addEventListener("toggle", () => {
    if (menu.open) {
      document.documentElement.classList.add("visitor-sheet-open");
      sheet.focus({ preventScroll: true });
    } else {
      document.documentElement.classList.remove("visitor-sheet-open");
    }
  });

  overlay.addEventListener("click", event => {
    if (event.target === overlay) closeMenu();
  });

  close?.addEventListener("click", event => {
    event.preventDefault();
    closeMenu();
  });

  menu.addEventListener("keydown", event => {
    if (!menu.open) return;
    if (event.key === "Escape") {
      event.preventDefault();
      closeMenu();
      return;
    }
    if (event.key !== "Tab") return;
    const elements = focusable();
    if (!elements.length) {
      event.preventDefault();
      sheet.focus();
      return;
    }
    const first = elements[0];
    const last = elements[elements.length - 1];
    if (event.shiftKey && (document.activeElement === first || document.activeElement === sheet)) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });
})();
