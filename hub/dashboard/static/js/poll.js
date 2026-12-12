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

const tablet = window.matchMedia("(max-width: 820px)");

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
  paintIssues(payload.issues);
}

function paintIssues(issues) {
  const list = document.querySelector(".issue-list");
  const empty = document.querySelector(".issue-empty");
  if (!list && !empty) return;
  const levelLabel = {
    fix_now: "Fix now",
    check_today: "Check today",
    reminder: "Reminder",
  };
  if (!issues.length) {
    list?.remove();
    if (empty) return;
    const paragraph = document.createElement("p");
    paragraph.className = "issue-empty type-interface-body";
    paragraph.textContent = "Nothing needs attention";
    document.querySelector(".page-header").after(paragraph);
    return;
  }
  empty?.remove();
  let rows = list;
  if (!rows) {
    rows = document.createElement("ul");
    rows.className = "issue-list";
    document.querySelector(".page-header").after(rows);
  }
  rows.textContent = "";
  for (const issue of issues) {
    const row = document.createElement("li");
    row.className = "issue-row";
    row.dataset.level = issue.level;
    const severity = document.createElement("span");
    severity.className = "issue-severity type-interface-label";
    severity.textContent = levelLabel[issue.level];
    const text = document.createElement("p");
    text.className = "issue-text type-interface-heading-3";
    text.textContent = issue.text;
    row.append(severity, text);
    rows.append(row);
  }
}

function schedule() {
  clearTimeout(timer);
  const base = Math.min(INTERVAL_MS * 2 ** failures, BACKOFF_LIMIT_MS);
  const jitter = 1 + (Math.random() * 2 - 1) * JITTER;
  timer = setTimeout(tick, Math.round(base * jitter));
}

async function tick() {
  if (inFlight) {
    schedule();
    return;
  }
  if (document.hidden) return;
  inFlight = true;
  const controller = new AbortController();
  const deadline = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    const response = await fetch("/api/status", {
      cache: "no-store",
      signal: controller.signal,
    });
    if (!response.ok) throw new Error("status request failed");
    paint(await response.json());
    failures = 0;
  } catch {
    failures += 1;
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

schedule();