const button = document.querySelector("[data-sheet-print]");
const status = document.querySelector("[data-print-status]");

button.addEventListener("click", async () => {
  button.disabled = true;
  try {
    window.print();
    const response = await fetch("/visitor-cards/printed", {
      method: "POST",
      body: new URLSearchParams({ csrf: button.dataset.csrf, job: button.dataset.job }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    status.textContent = result.marked ? "Print sheet recorded." : "The cards have changed.";
  } catch (error) {
    status.textContent = error.message || "The print sheet could not be recorded.";
  } finally {
    button.disabled = false;
  }
});
