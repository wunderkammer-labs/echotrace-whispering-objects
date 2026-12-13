for (const button of document.querySelectorAll("[data-demo-toast]")) {
  button.addEventListener("click", () => {
    const detail = { message: button.dataset.message, tone: button.dataset.demoToast };
    document.dispatchEvent(new CustomEvent("toast", { detail }));
  });
}
