for (const select of document.querySelectorAll("[data-demo-open]")) {
  select.querySelector(".select-trigger").click();
  const find = select.querySelector(".select-find");
  find.value = select.dataset.demoOpen;
  find.dispatchEvent(new Event("input"));
  select.querySelector(".select-menu").dataset.compare = select.dataset.demoCompare;
}
