for (const opener of document.querySelectorAll("[data-dialog]")) {
  opener.addEventListener("click", () => {
    const scrollbar = window.innerWidth - document.documentElement.clientWidth;
    document.body.style.setProperty("--scrollbar-width", `${scrollbar}px`);
    document.getElementById(opener.dataset.dialog).showModal();
  });
}

for (const dialog of document.querySelectorAll("dialog[data-open]")) dialog.showModal();
