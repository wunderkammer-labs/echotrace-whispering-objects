const SHOWN_FOR = 6000;

function watch(toast) {
  let timer;
  const held = () => toast.matches(":hover") || toast.contains(document.activeElement);
  const start = () => {
    clearTimeout(timer);
    timer = setTimeout(() => toast.remove(), SHOWN_FOR);
  };
  const hold = () => clearTimeout(timer);
  const release = () => {
    if (!held()) start();
  };
  toast.querySelector(".toast-close").addEventListener("click", () => toast.remove());
  toast.addEventListener("pointerenter", hold);
  toast.addEventListener("focusin", hold);
  toast.addEventListener("pointerleave", release);
  toast.addEventListener("focusout", (event) => {
    if (!toast.contains(event.relatedTarget)) release();
  });
  start();
}

function show({ message, tone = "success" }) {
  const region = document.querySelector(".toast-region");
  const toast = region.querySelector(`template[data-toast="${tone}"]`).content.firstElementChild.cloneNode(true);
  toast.querySelector(".toast-message").textContent = message;
  region.append(toast);
  watch(toast);
}

for (const toast of document.querySelectorAll(".toast-region .toast")) watch(toast);
document.addEventListener("toast", (event) => show(event.detail));
