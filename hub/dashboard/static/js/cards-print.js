const button = document.querySelector("[data-sheet-print]");
const status = document.querySelector("[data-print-status]");
const printed = document.querySelector("[data-printed-dialog]");

function overflowingCards() {
  return [...document.querySelectorAll(".visitor-card")].filter(
    (card) => card.scrollHeight > card.clientHeight + 1,
  );
}

function blockOverflow() {
  const names = overflowingCards().map(
    (card) => card.querySelector(".card-object").textContent.trim(),
  );
  if (!names.length) return;
  button.disabled = true;
  const list = names.length === 1 ? names[0] : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
  const verb = names.length === 1 ? "doesn’t" : "don’t";
  status.textContent = `${list} ${verb} fit on this card layout. Shorten the name or location, or choose another layout.`;
}

async function recordPrinted() {
  try {
    const response = await fetch("/visitor-cards/printed", {
      method: "POST",
      body: new URLSearchParams({ csrf: button.dataset.csrf, job: button.dataset.job }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    status.textContent = result.marked ? "Print sheet recorded." : "The cards have changed.";
  } catch (error) {
    status.textContent = error.message || "The print sheet could not be recorded.";
  }
}

button.addEventListener("click", () => {
  window.print();
  printed.showModal();
});

printed.addEventListener("close", () => {
  if (printed.returnValue === "confirm") recordPrinted();
});

document.fonts.ready.then(blockOverflow);
