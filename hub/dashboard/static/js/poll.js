const INTERVAL_MS = 5000;
const BACKOFF_LIMIT_MS = 60000;
const JITTER = 0.2;
const REQUEST_TIMEOUT_MS = 10000;
const ICON_BY_LEVEL = {
  ready: "circle-check",
  check_today: "triangle-alert",
  fix_now: "circle-x",
};

let failures = 0;
let inFlight = false;
let timer = null;
let latest = null;
let connectionLost = false;
let blockedSubmission = null;

const tablet = window.matchMedia("(max-width: 820px)");
const connectionState = document.querySelector("[data-connection-state]");
const blockedDialog = document.getElementById("connection-blocked");

function setConnectionLost(lost) {
  connectionLost = lost;
  if (connectionState) connectionState.hidden = !lost;
  if (document.documentElement) document.documentElement.dataset.connection = lost ? "lost" : "online";
}

function retryConnection() {
  return tick(true).then(ok => {
    if (!ok) {
      const error = blockedDialog?.querySelector("[data-connection-error]");
      if (error) {
        error.textContent = "The hub still can’t be reached. Check the connection and try again.";
        error.hidden = false;
      }
      return;
    }
    if (blockedSubmission && blockedDialog) {
      const { form, submitter } = blockedSubmission;
      blockedSubmission = null;
      blockedDialog.close();
      if (!form.isConnected) return;
      if (submitter) form.requestSubmit(submitter);
      else form.requestSubmit();
    }
  });
}

function iconUrl(name) {
  return `url("/static/icons/${name}.svg")`;
}

function paint(payload) {
  latest = payload;
  const badge = payload.badge;
  const link = document.querySelector(".badge");
  if (!link) return;
  link.dataset.level = badge.level;
  const stateLabel = link.querySelector("[data-badge-open]");
  stateLabel.textContent = badge.open ? "Exhibit open" : "Exhibit closed";
  link.querySelector(".badge-state .icon").style.setProperty(
    "--icon",
    iconUrl(badge.open ? "sunrise" : "moon"),
  );
  link.querySelector(".badge-health .icon").style.setProperty(
    "--icon",
    iconUrl(ICON_BY_LEVEL[badge.level]),
  );
  const label = link.querySelector(".badge-health-label");
  label.textContent = tablet.matches ? badge.tablet : badge.desktop;
  const navCount = document.querySelector(".nav-count");
  const issuesLink = document.querySelector('a[href="/issues"]');
  if (badge.count && !navCount && issuesLink) {
    const span = document.createElement("span");
    span.className = "nav-count type-interface-badge";
    issuesLink.append(span);
  }
  const current = document.querySelector(".nav-count");
  if (badge.count && current) current.textContent = String(badge.count);
  if (!badge.count && current) current.remove();
  paintIssues(payload.issues_summary, payload.issues_html);
}

function paintIssues(summary, html) {
  const area = document.querySelector("[data-issue-area]");
  if (!area) return;
  const heading = document.querySelector("[data-issues-summary]");
  if (heading) heading.textContent = summary;
  if (area.contains(document.activeElement) || area.querySelector('[aria-busy="true"]')) return;
  if (area.classList.contains("dashboard-issues")) {
    const content = document.createElement("template");
    content.innerHTML = html;
    content.content.querySelector(".issue-page-nav")?.remove();
    html = content.innerHTML;
  }
  if (area.innerHTML.trim() !== html.trim()) area.innerHTML = html;
}

function schedule() {
  clearTimeout(timer);
  const base = Math.min(INTERVAL_MS * 2 ** failures, BACKOFF_LIMIT_MS);
  const jitter = 1 + (Math.random() * 2 - 1) * JITTER;
  timer = setTimeout(tick, Math.round(base * jitter));
}

async function tick(force = false) {
  if (inFlight) {
    schedule();
    return false;
  }
  if (document.hidden && !force) return false;
  inFlight = true;
  const controller = new AbortController();
  const deadline = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    const url = location.pathname === "/issues" ? `/api/status${location.search || "?page=1"}` : "/api/status";
    const response = await fetch(url, {
      cache: "no-store",
      signal: controller.signal,
    });
    if (!response.ok) throw new Error("status request failed");
    paint(await response.json());
    failures = 0;
    setConnectionLost(false);
    return true;
  } catch {
    failures += 1;
    setConnectionLost(true);
    return false;
  } finally {
    clearTimeout(deadline);
    inFlight = false;
    schedule();
  }
}

const menuButton = document.querySelector(".menu-button");
const backdrop = document.querySelector(".nav-backdrop");
const sidebar = document.querySelector(".sidebar");

function navIsOpen() {
  return document.body.classList.contains("nav-open");
}

function setNav(open) {
  const focusWasInside = sidebar.contains(document.activeElement);
  document.body.classList.toggle("nav-open", open);
  menuButton.setAttribute("aria-expanded", String(open));
  backdrop.hidden = !open;
  if (open) sidebar.querySelector("a").focus();
  else if (focusWasInside) menuButton.focus();
}

menuButton.addEventListener("click", () => {
  setNav(!navIsOpen());
});
backdrop.addEventListener("click", () => setNav(false));
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && navIsOpen()) setNav(false);
});
document.addEventListener("visibilitychange", () => {
  if (document.hidden) clearTimeout(timer);
  else tick();
});
tablet.addEventListener("change", () => {
  if (latest) paint(latest);
});
document.addEventListener("submit", event => {
  if (!connectionLost) return;
  const form = event.target;
  if (!(form instanceof HTMLFormElement) || form.closest("#connection-blocked")) return;
  if ((form.getAttribute("method") || "").toLowerCase() === "dialog") return;
  if (event.submitter?.formMethod === "dialog") return;
  event.preventDefault();
  event.stopImmediatePropagation();
  blockedSubmission = { form, submitter: event.submitter || null };
  const error = blockedDialog?.querySelector("[data-connection-error]");
  if (error) error.hidden = true;
  if (blockedDialog && !blockedDialog.open) blockedDialog.showModal();
}, true);
document.querySelector("[data-connection-cancel]")?.addEventListener("click", () => {
  blockedSubmission = null;
  blockedDialog?.close();
});
blockedDialog?.addEventListener("close", () => {
  blockedSubmission = null;
});
for (const button of document.querySelectorAll("[data-connection-retry]")) {
  button.addEventListener("click", retryConnection);
}
window.addEventListener("offline", () => setConnectionLost(true));
window.addEventListener("online", () => {
  retryConnection();
});

schedule();
