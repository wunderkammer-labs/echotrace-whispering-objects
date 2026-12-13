(() => {
  const close = (root) => {
    const menu = root.querySelector(".ts-select-menu");
    const trigger = root.querySelector(".ts-select-trigger");
    if (menu.hidden) return;
    menu.hidden = true;
    trigger.setAttribute("aria-expanded", "false");
    root.querySelectorAll(".ts-select-options li.is-active").forEach((li) => {
      li.classList.remove("is-active");
    });
  };

  const open = (root) => {
    const menu = root.querySelector(".ts-select-menu");
    const trigger = root.querySelector(".ts-select-trigger");
    const find = root.querySelector(".ts-select-find");
    if (!menu.hidden) return;
    menu.hidden = false;
    trigger.setAttribute("aria-expanded", "true");
    find.value = "";
    filter(root, "");
    find.focus();
  };

  const options = (root) =>
    [...root.querySelectorAll(".ts-select-options li")].filter(
      (li) => !li.hidden,
    );

  const active = (root) => root.querySelector(".ts-select-options li.is-active");

  const filter = (root, words) => {
    const needle = words.trim().toLowerCase();
    root.querySelectorAll(".ts-select-options li").forEach((li) => {
      li.hidden = needle !== "" && !li.textContent.toLowerCase().includes(needle);
    });
    const first = options(root)[0];
    root.querySelectorAll(".ts-select-options li.is-active").forEach((li) => {
      li.classList.remove("is-active");
    });
    if (first) {
      first.classList.add("is-active");
      root.querySelector(".ts-select-find").setAttribute(
        "aria-activedescendant",
        first.id,
      );
    } else {
      root.querySelector(".ts-select-find").removeAttribute("aria-activedescendant");
    }
  };

  const move = (root, step) => {
    const list = options(root);
    if (!list.length) return;
    const current = active(root);
    let index = current ? list.indexOf(current) : -1;
    index = (index + step + list.length) % list.length;
    current?.classList.remove("is-active");
    list[index].classList.add("is-active");
    list[index].scrollIntoView({ block: "nearest" });
    root.querySelector(".ts-select-find").setAttribute(
      "aria-activedescendant",
      list[index].id,
    );
  };

  const choose = (root, li) => {
    const menu = root.querySelector(".ts-select-menu");
    const trigger = root.querySelector(".ts-select-trigger");
    root.querySelectorAll(".ts-select-options li").forEach((other) => {
      other.setAttribute("aria-selected", "false");
    });
    li.setAttribute("aria-selected", "true");
    root.querySelector(".ts-select-value").textContent = li.textContent;
    menu.hidden = true;
    trigger.setAttribute("aria-expanded", "false");
    trigger.focus();
  };

  document.addEventListener("click", (event) => {
    const root = event.target.closest(".ts-select");
    if (!root) {
      document.querySelectorAll(".ts-select").forEach(close);
      return;
    }
    if (event.target.closest(".ts-select-trigger")) {
      root.querySelector(".ts-select-menu").hidden
        ? open(root)
        : close(root);
      return;
    }
    const option = event.target.closest(".ts-select-options li");
    if (option) choose(root, option);
  });

  document.addEventListener("keydown", (event) => {
    const root = event.target.closest(".ts-select");
    if (!root) return;
    const trigger = root.querySelector(".ts-select-trigger");
    if (event.target === trigger) {
      if (["Enter", " ", "ArrowDown"].includes(event.key)) {
        event.preventDefault();
        open(root);
      }
      return;
    }
    if (event.target.classList.contains("ts-select-find")) {
      if (event.key === "ArrowDown") {
        event.preventDefault();
        move(root, 1);
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        move(root, -1);
      } else if (event.key === "Enter") {
        event.preventDefault();
        const li = active(root);
        if (li) choose(root, li);
      } else if (event.key === "Escape") {
        close(root);
        trigger.focus();
      }
      return;
    }
  });

  document.addEventListener("input", (event) => {
    if (event.target.classList.contains("ts-select-find")) {
      filter(event.target.closest(".ts-select"), event.target.value);
    }
  });
})();