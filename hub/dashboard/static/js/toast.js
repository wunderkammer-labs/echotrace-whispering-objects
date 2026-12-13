const STAYS_OPEN = "toast-error";
const SHOWN_FOR = 5000;

function watch(toast) {
  toast.querySelector(".toast-close").addEventListener("click", () => toast.remove());
  if (!toast.classList.contains(STAYS_OPEN)) setTimeout(() => toast.remove(), SHOWN_FOR);
}

for (const toast of document.querySelectorAll(".toast-region .toast")) watch(toast);
