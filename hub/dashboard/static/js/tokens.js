const lines = new Map(
  [...document.querySelectorAll("[data-token-line]")].map((node) => [node.dataset.tokenLine, node]),
);
const submits = new Map(
  [...document.querySelectorAll("[data-token-submit]")].map((node) => [node.dataset.tokenSubmit, node]),
);
const requests = new Map();

function showLine(form, hit) {
  const line = lines.get(form);
  const input = document.querySelector(`[data-token-number="${form}"]`);
  input.closest(".field").classList.toggle("field-error", Boolean(hit && hit.tone === "error"));
  line.hidden = !hit;
  line.classList.remove("token-form-line-error", "token-form-line-warning", "token-form-line-note");
  if (hit) line.classList.add(`token-form-line-${hit.tone}`);
  line.dataset.tokenLineCode = hit ? hit.code : "";
  line.querySelector("[data-token-line-text]").textContent = hit ? hit.message : "";
  submits.get(form).disabled = Boolean(hit);
}

for (const input of document.querySelectorAll("[data-token-number]")) {
  const form = input.dataset.tokenNumber;
  input.addEventListener("input", () => {
    const number = input.value.trim();
    if (!number) {
      showLine(form, null);
      return;
    }
    const request = (requests.get(form) ?? 0) + 1;
    requests.set(form, request);
    fetch(`/api/tokens/check?number=${encodeURIComponent(number)}`).then((response) => response.json()).then((hit) => {
      if (requests.get(form) !== request) return;
      showLine(form, hit[form]);
      if (form === "check-out" && hit[form]?.code === "out") offerCheckIn(number);
    });
  });
}

function offerCheckIn(number) {
  const checkIn = document.querySelector('[data-token-number="check-in"]');
  checkIn.value = number;
  showLine("check-in", null);
}

function focusCheckIn() {
  const button = submits.get("check-in");
  button.focus();
  button.scrollIntoView({ block: "nearest" });
}

document.querySelector('[data-token-number="check-out"]').addEventListener("keydown", (event) => {
  if (event.key === "Enter" && lines.get("check-out").dataset.tokenLineCode === "out") {
    event.preventDefault();
    focusCheckIn();
  }
});

function keepCheckOut(event) {
  if (lines.get("check-out").dataset.tokenLineCode !== "out") return;
  const checkOut = document.querySelector('[data-token-form="check-out"]');
  for (const [name, value] of [
    ["keep", checkOut.querySelector("[data-token-number]").value],
    ["language", checkOut.querySelector("input[name=language]").value],
  ]) {
    const input = document.createElement("input");
    input.type = "hidden";
    input.name = name;
    input.value = value;
    event.target.append(input);
  }
}

document.querySelector('[data-token-form="check-in"]').addEventListener("submit", keepCheckOut);

if (document.querySelector("[data-token-catch]")) focusCheckIn();

for (const menu of document.querySelectorAll("[data-menu]")) {
  const button = menu.querySelector("[data-menu-button]");
  const panel = menu.querySelector("[data-menu-panel]");
  const close = () => {
    panel.hidden = true;
    button.setAttribute("aria-expanded", "false");
  };
  button.addEventListener("click", () => {
    for (const other of document.querySelectorAll("[data-menu] [data-menu-panel]:not([hidden])")) {
      other.hidden = true;
      other.closest("[data-menu]").querySelector("[data-menu-button]").setAttribute("aria-expanded", "false");
    }
    panel.hidden = !panel.hidden;
    button.setAttribute("aria-expanded", String(!panel.hidden));
  });
  document.addEventListener("click", (event) => {
    if (!panel.hidden && !menu.contains(event.target)) close();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !panel.hidden) {
      close();
      button.focus();
    }
  });
}

for (const item of document.querySelectorAll("[data-mark-lost], [data-retire]")) {
  item.addEventListener("click", () => {
    const kind = item.hasAttribute("data-mark-lost") ? "mark-lost" : "retire";
    const number = item.dataset.markLost ?? item.dataset.retire;
    const menu = item.closest("[data-menu]");
    if (menu) {
      menu.querySelector("[data-menu-panel]").hidden = true;
      menu.querySelector("[data-menu-button]").setAttribute("aria-expanded", "false");
    }
    const dialog = document.getElementById(`${kind}-dialog`);
    dialog.querySelector("[data-token-dialog-number]").value = number;
    dialog.querySelector(".dialog-title").textContent =
      kind === "mark-lost" ? `Mark Token ${number} lost?` : `Retire Token ${number}?`;
    const scrollbar = window.innerWidth - document.documentElement.clientWidth;
    document.body.style.setProperty("--scrollbar-width", `${scrollbar}px`);
    dialog.showModal();
  });
}