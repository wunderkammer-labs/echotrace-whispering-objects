for (const opener of document.querySelectorAll("[data-choose-file]")) {
  const input = document.getElementById(opener.dataset.chooseFile);
  opener.addEventListener("click", () => input.click());
  input.addEventListener("change", () => input.form.requestSubmit());
}

for (const dialog of document.querySelectorAll("dialog[data-open]")) dialog.showModal();
