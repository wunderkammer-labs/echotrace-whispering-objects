function refuse(input, message) {
  input.value = "";
  const line = input.form.parentElement.querySelector("[data-upload-error]");
  if (!line) {
    document.dispatchEvent(new CustomEvent("toast", { detail: { message, tone: "error" } }));
    return;
  }
  line.hidden = false;
  line.replaceChildren(line.querySelector(".form-message-icon"), message);
}

for (const opener of document.querySelectorAll("[data-choose-file]")) {
  const input = document.getElementById(opener.dataset.chooseFile);
  opener.addEventListener("click", () => input.click());
  input.addEventListener("change", () => {
    const file = input.files[0];
    if (file && file.size > Number(input.dataset.maxBytes)) {
      refuse(input, `${file.name} ${input.dataset.tooLarge}`);
      return;
    }
    input.form.requestSubmit();
  });
}
