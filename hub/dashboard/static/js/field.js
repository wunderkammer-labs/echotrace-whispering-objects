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
  const field = input.closest(".field");
  const helper = field.querySelector(".field-helper");
  input.addEventListener(
    "input",
    () => {
      field.classList.remove("field-error");
      input.removeAttribute("aria-invalid");
      if (helper.dataset.hint) {
        helper.textContent = helper.dataset.hint;
      } else {
        input.removeAttribute("aria-describedby");
        helper.remove();
      }
    },
    { once: true },
  );
}
