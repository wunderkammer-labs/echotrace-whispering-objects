const card = document.querySelector("[data-restart-card]");
const startKey = `restart:${location.pathname}`;
const stored = Number(sessionStorage.getItem(startKey));
const startMs = Number(card?.dataset.startMs) || stored || Date.now();
sessionStorage.setItem(startKey, String(startMs));
const heading = document.querySelector("[data-restart-heading]");
const normal = document.querySelector("[data-restart-normal]");
const longer = document.querySelector("[data-restart-longer]");
const longerLine = document.querySelector("[data-restart-longer-line]");
const failure = document.querySelector("[data-restart-failure]");
const status = document.querySelector("[data-restart-status]");
const exit = document.querySelector("[data-restart-exit]");
const reason = card?.dataset.reason || "restore";
const software = card?.dataset.software || "";

function elapsedText(milliseconds) {
  const minutes = Math.max(1, Math.floor(milliseconds / 60000));
  return minutes === 1 ? "1 minute" : `${minutes} minutes`;
}

function startedText(milliseconds) {
  return new Date(milliseconds).toLocaleTimeString("en-US", {
    hour: "numeric", minute: "2-digit",
  }).toLowerCase();
}

function showLonger(elapsed) {
  if (!heading || !normal || !longer || !longerLine || !failure) return;
  heading.textContent = "This is taking longer than expected";
  normal.hidden = true;
  longer.hidden = false;
  const action = reason === "update" ? "update" : "restore";
  longerLine.textContent = `The ${action} started at ${startedText(startMs)}, ${elapsedText(elapsed)} ago. It usually takes about 10 minutes.`;
  failure.textContent = reason === "update"
    ? `If the update fails, the hub stays on version ${software}.`
    : "If the restore fails, nothing is changed.";
}

async function check() {
  const elapsed = Date.now() - startMs;
  if (elapsed >= 45 * 60 * 1000) {
    showLonger(elapsed);
    if (exit) exit.hidden = false;
    return;
  }
  if (elapsed >= Number(status?.dataset.restartStatus ?? 20) * 60 * 1000) {
    showLonger(elapsed);
    if (status) status.textContent = "Waiting for the hub…";
  }
  const response = await fetch(location.href, {
      cache: "no-store", signal: AbortSignal.timeout(4000),
  }).catch(() => null);
  if (response?.redirected || (response?.ok && !(await response.text()).includes("data-restart-status"))) {
    sessionStorage.removeItem(startKey);
    location.reload();
    return;
  }
  setTimeout(check, 3000);
}

check();
