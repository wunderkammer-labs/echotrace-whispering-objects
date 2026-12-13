for (const toggle of document.querySelectorAll("[data-password-toggle]")) {
  toggle.addEventListener("click", () => {
    const input = document.getElementById(toggle.getAttribute("aria-controls"));
    const shown = input.type === "text";
    input.type = shown ? "password" : "text";
    toggle.setAttribute("aria-pressed", String(!shown));
    toggle.setAttribute("aria-label", shown ? "Show password" : "Hide password");
  });
}
for (const input of document.querySelectorAll(".field-error .field-input")) {
  const field_box = input.closest(".field");
  const helper = field_box.querySelector(".field-helper");
  const fallback = input.dataset.helper || "";
  input.addEventListener("input", () => {
    field_box.classList.remove("field-error");
    input.removeAttribute("aria-invalid");
    helper.querySelector(".field-helper-icon")?.remove();
    helper.textContent = fallback;
  });
}

const fullName = document.getElementById("field-full_name");
const username = document.getElementById("field-username");
if (fullName && username) {
  fullName.addEventListener("input", () => {
    const plain = fullName.value.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();
    const words = plain.split(/\s+/).map((word) => word.replace(/[^a-z0-9]/g, ""));
    username.value = words.filter(Boolean).join(".").slice(0, 39).replace(/\.+$/, "");
  });
}

const backup = document.getElementById("backup-file");
if (backup) {
  backup.addEventListener("change", () => backup.form.requestSubmit());
}

const restoreDialog = document.getElementById("restore-dialog");
if (restoreDialog) {
  restoreDialog.showModal();
}