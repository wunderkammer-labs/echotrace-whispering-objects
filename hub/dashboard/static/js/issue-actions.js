import { objectCheck, toast } from "./object-check.js";

document.addEventListener("click", async (event) => {
  const item = event.target.closest("[data-issue-reconnect]");
  if (!item || item.getAttribute("aria-busy") === "true") return;
  const previous = item.textContent;
  item.setAttribute("aria-busy", "true");
  item.textContent = "Checking…";
  try {
    const path = `/story/objects/${encodeURIComponent(item.dataset.issueReconnect)}`;
    const result = await objectCheck(path, "reconnect", item.dataset.csrf);
    toast(result.message, result.tone);
  } catch (error) {
    toast(error.message, "error");
  } finally {
    item.removeAttribute("aria-busy");
    item.textContent = previous;
  }
});
