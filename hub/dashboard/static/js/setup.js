function usernameFrom(fullName) {
  const plain = fullName.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();
  const words = plain.split(/\s+/).map((word) => word.replace(/[^a-z0-9]/g, ""));
  return words.filter(Boolean).join(".").slice(0, 39).replace(/\.+$/, "");
}

for (const username of document.querySelectorAll("[data-username-from]")) {
  const fullName = document.getElementById(username.dataset.usernameFrom);
  fullName.addEventListener("input", () => {
    username.value = usernameFrom(fullName.value);
  });
}

for (const opener of document.querySelectorAll("[data-choose-file]")) {
  const input = document.getElementById(opener.dataset.chooseFile);
  opener.addEventListener("click", () => input.click());
  input.addEventListener("change", () => input.form.requestSubmit());
}

for (const dialog of document.querySelectorAll("dialog[data-open]")) dialog.showModal();
