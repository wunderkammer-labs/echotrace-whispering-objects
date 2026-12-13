import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { chromium } from "@playwright/test";
import { PNG } from "pngjs";

import {
  SESSION_COOKIE,
  TOLERANCE,
  boardFrom,
  countDifferences,
  readManifest,
  readReference,
  startServer,
} from "./visual-lib.mjs";

const PORT = Number(process.env.PORT ?? 8932);
const MANIFEST = readManifest();

const BOARDS = [
  { id: 98545, scenario: "ready", path: "/" },
  { id: 253918, scenario: "ready", path: "/" },
  { id: 147141, scenario: "closed", path: "/" },
  { id: 254886, scenario: "closed", path: "/" },
  { id: 143611, scenario: "fix-now", path: "/" },
  { id: 254422, scenario: "fix-now", path: "/" },
  { id: 147372, scenario: "ready", path: "/" },
  { id: 255115, scenario: "ready", path: "/" },
  { id: 143452, scenario: "ready", path: "/issues" },
  { id: 253759, scenario: "ready", path: "/issues" },
  { id: 146938, scenario: "fix-now", path: "/issues" },
  { id: 254683, scenario: "fix-now", path: "/issues" },
  { id: 652950, scenario: "fix-now", path: "/issues" },
  { id: 653871, scenario: "fix-now", path: "/issues" },
  { id: 147676, scenario: "ready", path: "/login", signed_in: false, area: "auth" },
  { id: 255419, scenario: "ready", path: "/login", signed_in: false, area: "auth" },
  { id: 147822, scenario: "first-login", path: "/choose-password", area: "auth" },
  { id: 255562, scenario: "first-login", path: "/choose-password", area: "auth" },
  { id: 601392, scenario: "fresh", path: "/setup", signed_in: false, area: "auth" },
  { id: 602201, scenario: "fresh", path: "/setup", signed_in: false, area: "auth" },
];

const NOTES = {
  dashboard: "Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder.",
  issues: "Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent.",
  auth: "The boards show the placeholder story name and example typed text (a username and password dots); the demo shows the real story name and empty fields.",
};

async function capture(browser, board, path, signed_in = true) {
  const context = await browser.newContext({
    viewport: { width: board.width, height: board.height },
    deviceScaleFactor: 1,
  });
  if (signed_in) await context.addCookies([SESSION_COOKIE]);
  const page = await context.newPage();
  await page.goto(`http://127.0.0.1:${PORT}${path}`);
  await page.waitForLoadState("networkidle");
  const image = PNG.sync.read(await page.screenshot());
  await context.close();
  return image;
}

function compare(board, reference, image) {
  const whole = { x: 0, y: 0, width: reference.width, height: reference.height };
  const full = countDifferences(reference, image, whole);
  const chrome = board.width <= 820
    ? countDifferences(reference, image, { ...whole, height: 64 })
    : countDifferences(reference, image, { ...whole, width: 240 })
      + countDifferences(reference, image, {
        x: 240, y: 0, width: reference.width - 240, height: 64,
      });
  return { full, chrome };
}

const rows = [];
const browser = await chromium.launch();
try {
  for (const entry of BOARDS) {
    const board = boardFrom(MANIFEST, entry.id);
    const theme = board.theme === "high-contrast" ? "high_contrast" : "default";
    const stop = await startServer({ port: PORT, scenario: entry.scenario, theme });
    try {
      const image = await capture(browser, board, entry.path, entry.signed_in !== false);
      mkdirSync("tests/visual/captures", { recursive: true });
      writeFileSync(
        join("tests/visual/captures", `${board.id}-${board.theme}.png`),
        PNG.sync.write(image),
      );
      const reference = readReference(board);
      const area = entry.area ?? (board.name.startsWith("Issues") ? "issues" : "dashboard");
      const sized = reference.width === image.width && reference.height === image.height;
      const counts = sized ? compare(board, reference, image) : { full: null, chrome: null };
      rows.push({
        board,
        scenario: entry.scenario,
        ...counts,
        note: sized ? NOTES[area] : "size mismatch",
      });
    } finally {
      await stop();
    }
  }
} finally {
  await browser.close();
}

const lines = [
  "# Shell visual differences",
  "",
  `Run ${new Date().toISOString().slice(0, 10)}. Tool: scripts/visual-diff.mjs.`,
  "Playwright chromium, deviceScaleFactor 1, viewport equals the board size.",
  `A pixel counts as different when any channel differs by more than ${TOLERANCE}.`,
  "Chrome means the sidebar column plus the top bar. The Dashboard body is a placeholder until",
  "phase 8; the Issues body is built.",
  "",
  "| Board | Theme | Scenario | Viewport | Full px | Chrome px | Notes |",
  "| --- | --- | --- | --- | --- | --- | --- |",
];
for (const row of rows) {
  lines.push(
    `| ${row.board.id} ${row.board.name} | ${row.board.theme} | ${row.scenario} |`
      + ` ${row.board.width}x${row.board.height} | ${row.full} | ${row.chrome} | ${row.note} |`,
  );
}
mkdirSync("tests/visual/differences", { recursive: true });
writeFileSync("tests/visual/differences/shell.md", `${lines.join("\n")}\n`);
console.log(lines.join("\n"));
