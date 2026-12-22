const page = document.querySelector(".vc-page");

if (page) {
  const csrf = page.dataset.csrf;
  const heading = document.querySelector("[data-vc-heading]");
  const counter = document.querySelector("[data-vc-counter]");
  const counterText = counter.querySelector("[data-vc-counter-text]");
  const counterIcon = counter.querySelector(".field-helper-icon");
  const previewHeading = document.querySelector(".card-heading");
  const printButton = document.querySelector("[data-vc-print-button]");
  const limit = Number(heading.dataset.vcLimit);
  const defaultText = heading.dataset.vcDefaultHeading;
  const defaultNote = heading.dataset.vcDefaultNote;
  const objectId = heading.dataset.vcHeading;
  let saved = heading.value;
  let version = heading.dataset.version;
  let pending = Promise.resolve();
  let timer = null;

  const post = (url, fields) =>
    fetch(url, { method: "POST", body: new URLSearchParams({ csrf, ...fields }) }).then(
      (response) => (response.ok ? response.json() : response.json().then((body) => Promise.reject(body))),
    );

  const toast = (message, tone) =>
    document.dispatchEvent(new CustomEvent("toast", { detail: { message, tone } }));

  const flush = () => {
    clearTimeout(timer);
    const value = heading.value;
    if (!value.trim() || [...value].length > limit) return Promise.reject({ error: "Check the heading." });
    pending = pending.catch(() => {}).then(async () => {
      if (value === saved) return;
      const result = await post("/visitor-cards/heading", {
        object_id: objectId, heading: value, version,
      });
      saved = value;
      version = result.version;
    });
    return pending;
  };

  const refresh = () => {
    clearTimeout(timer);
    const length = [...heading.value].length;
    const over = length - limit;
    const empty = !heading.value.trim();
    const missing = heading.dataset.vcDefaultMissing;
    counterText.textContent =
      over > 0
        ? `${over} characters too many. Shorten the heading to save or print this card.`
        : missing && !length
          ? missing
          : `${length} of ${limit} characters. ${
              heading.value === defaultText ? defaultNote : "This card’s own heading."
            }`;
    counterIcon.toggleAttribute("hidden", over <= 0);
    heading.closest(".field").classList.toggle("field-error", over > 0);
    heading.setAttribute("aria-invalid", over > 0 ? "true" : "false");
    printButton.disabled = empty || over > 0 || Boolean(document.querySelector("[data-vc-copy-missing]"));
    if (previewHeading) previewHeading.textContent = heading.value;
    if (over > 0 || empty || heading.value === saved) return;
    timer = setTimeout(() => flush().catch((body) =>
      toast(body.error || "The heading could not be saved.", "error"),
    ), 400);
  };
  heading.addEventListener("input", refresh);
  refresh();

  const defaultButton = document.querySelector("[data-vc-default-heading]");
  if (defaultButton) {
    defaultButton.addEventListener("click", () => {
      clearTimeout(timer);
      pending.catch(() => {}).then(() =>
        post("/visitor-cards/default-heading", { object_id: defaultButton.dataset.vcDefaultHeading, version }),
      ).then(() => window.location.reload())
        .catch(() => toast("The heading could not be reset.", "error"));
    });
  }

  const settings = document.querySelector("[data-vc-settings]");
  if (settings) {
    settings.addEventListener("change", () => {
      const template = settings.querySelector('input[name="template"]').value;
      const language = settings.querySelector('input[name="language_id"]').value;
      const save = heading.value === saved ? pending : flush();
      save.then(() => post("/visitor-cards/settings", {
        template, language_id: language, version: page.dataset.settingsVersion,
      })).then(() => window.location.reload())
        .catch((body) => toast(body.error || "The settings could not be saved.", "error"));
    });
  }

  const copy = document.querySelector("[data-vc-language-copy]");
  const showFieldError = (input, message) => {
    const helper = document.getElementById(`${input.id}-helper`);
    input.closest(".field").classList.toggle("field-error", Boolean(message));
    input.setAttribute("aria-invalid", message ? "true" : "false");
    if (!helper) return;
    if (!helper.dataset.hint) helper.dataset.hint = helper.textContent;
    helper.replaceChildren(
      ...(message ? [counterIcon.cloneNode(true), message] : [helper.dataset.hint]),
    );
    helper.querySelector(".field-helper-icon")?.removeAttribute("hidden");
  };
  const countCopyHeading = (input) => {
    const length = [...input.value].length;
    const copyLimit = Number(input.dataset.vcCopyLimit);
    const helper = document.getElementById(`${input.id}-helper`);
    if (length > copyLimit) {
      showFieldError(input, `${length - copyLimit} characters too many. Use up to ${copyLimit}.`);
    } else {
      showFieldError(input, "");
      helper.textContent = `${length} of ${copyLimit} characters.`;
    }
  };
  copy?.querySelectorAll("[data-vc-copy-limit]").forEach((input) => {
    input.addEventListener("input", () => countCopyHeading(input));
  });
  copy?.querySelectorAll("input:not([type=hidden]):not([data-vc-copy-limit])").forEach((input) => {
    input.addEventListener("input", () => showFieldError(input, ""));
  });
  copy?.addEventListener("submit", (event) => {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(copy));
    post("/visitor-cards/language-copy", { ...fields, version: page.dataset.settingsVersion })
      .then(() => window.location.reload())
      .catch((body) => {
        const input = body.field && copy.querySelector(`[name="${body.field}"]`);
        if (input) {
          showFieldError(input, body.error);
          input.focus();
        } else {
          toast(body.error || "The card text could not be saved.", "error");
        }
      });
  });

  page.addEventListener("click", (event) => {
    const link = event.target.closest(".vc-print-item, .vc-steps a");
    if (!link || (heading.value === saved && !link.classList.contains("vc-print-item"))) return;
    event.preventDefault();
    flush().then(() => window.location.assign(link.href))
      .catch((body) => toast(body.error || "The heading could not be saved.", "error"));
  });

  const finder = document.querySelector("[data-vc-finder]");
  if (finder) {
    finder.addEventListener("change", () => {
      const url = `/visitor-cards?card=${encodeURIComponent(
        finder.querySelector('input[type="hidden"]').value,
      )}`;
      (heading.value === saved ? pending : flush()).then(() => window.location.assign(url))
        .catch((body) => toast(body.error || "The heading could not be saved.", "error"));
    });
  }

  const menu = document.querySelector(".vc-print-menu");
  const openMenu = (open) => {
    menu.hidden = !open;
    printButton.setAttribute("aria-expanded", open ? "true" : "false");
  };
  printButton.addEventListener("click", () => openMenu(menu.hidden));
  document.addEventListener("click", (event) => {
    if (!menu.hidden && !event.target.closest(".vc-print")) openMenu(false);
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !menu.hidden) openMenu(false);
  });
  if (page.dataset.openMenu === "true") openMenu(true);
}