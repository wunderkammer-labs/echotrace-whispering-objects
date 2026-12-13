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

const STAY = "Made from the full name.";

for (const row of document.querySelectorAll("[data-regenerate]")) {
  const fullName = document.getElementById(row.dataset.regenerate);
  const username = row.querySelector(".field-input");
  const helper = row.querySelector(".field-helper");
  const chosen = row.querySelector("input[name=regenerate]");
  const describe = () => {
    const next = usernameFrom(fullName.value);
    if (chosen.value) username.value = next;
    helper.textContent = next === username.value
      ? STAY
      : `${STAY} Regenerate to make it ${next}; they log in with the new username from then on.`;
  };
  fullName.addEventListener("input", describe);
  row.querySelector("[data-regenerate-button]").addEventListener("click", () => {
    chosen.value = "1";
    describe();
  });
}
