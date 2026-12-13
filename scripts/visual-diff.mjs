import { spawn } from "node:child_process";
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { chromium } from "@playwright/test";
import { PNG } from "pngjs";

const PORT = Number(process.env.PORT ?? 8932);
const RUN_ROOT = "/tmp/et-visual";
const TOLERANCE = 8;
const MANIFEST = JSON.parse(
  readFileSync("tests/visual/reference/manifest.json", "utf8"),
);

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
  { id: 420107, scenario: "ready", path: "/components/buttons", area: "components", crop: [66, 542, 1276, 348] },
  { id: 242105, scenario: "ready", path: "/components/buttons", area: "components", crop: [82, 428, 1276, 492] },
  { id: 420767, scenario: "ready", path: "/components/quick-actions", area: "components", crop: [40, 520, 1320, 270], note: "The board's sample box holds the state matrix only; the high-contrast sheet is missing from the design file, so the high-contrast demo is not compared. Left over: how the two renderers draw label, icon and chevron glyphs, and the board's focus card draws border-colour bands inside the ring gap that a plain focus ring does not repeat." },
  { id: 490137, scenario: "ready", path: "/components/tables/activity-row", area: "components", crop: [40, 528, 1260, 84], note: "Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs." },
  { id: 490153, scenario: "ready", path: "/components/tables/activity-table-header", area: "components", crop: [40, 528, 1260, 84], note: "Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs." },
  { id: 490182, scenario: "ready", path: "/components/tables/column-heading", area: "components", crop: [40, 528, 1260, 84], note: "Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs." },
  {id: 483750, scenario: "ready", path: "/components/chips/language", area: "components", crop: [64, 540, 113, 24], note: "Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs."},
  {id: 483760, scenario: "ready", path: "/components/chips/role", area: "components", crop: [64, 540, 229, 22], note: "Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs."},
  {id: 483902, scenario: "ready", path: "/components/chips/status", area: "components", crop: [64, 540, 1091, 24], note: "Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs."},
  {id: 456656, scenario: "ready", path: "/components/tabs", area: "components", crop: [64, 540, 1196, 190], note: "Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs."},
  {id: 479015, scenario: "ready", path: "/components/tabs-states", area: "components", crop: [64, 540, 576, 94], note: "Sample box only; the hover state is forced with a class so the capture can show it. Left over: how the two renderers draw glyphs."},
  { id: 490192, scenario: "ready", path: "/components/tables/filter-chip", area: "components", crop: [40, 528, 1260, 84], note: "Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs." },
  { id: 490205, scenario: "ready", path: "/components/tables/filter-chip-selected", area: "components", crop: [40, 528, 1260, 84], note: "Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs." },
  { id: 490218, scenario: "ready", path: "/components/tables/issue-history-row", area: "components", crop: [40, 528, 1260, 84], note: "Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs." },
  { id: 490513, scenario: "ready", path: "/components/tables/issue-history-table-header", area: "components", crop: [40, 528, 1260, 84], note: "Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs." },
  { id: 490554, scenario: "ready", path: "/components/tables/journey-table-header", area: "components", crop: [40, 528, 1260, 84], note: "Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs." },
  { id: 490595, scenario: "ready", path: "/components/tables/language-table-header", area: "components", crop: [40, 528, 1260, 84], note: "Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs." },
  { id: 490625, scenario: "ready", path: "/components/tables/staff-account-row", area: "components", crop: [40, 528, 1260, 84], note: "Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs." },
  { id: 490654, scenario: "ready", path: "/components/tables/staff-account-table-header", area: "components", crop: [40, 528, 1260, 84], note: "Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs." },
  { id: 490689, scenario: "ready", path: "/components/tables/token-table-header", area: "components", crop: [40, 528, 1260, 84], note: "Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs." },
  { id: 490736, scenario: "ready", path: "/components/tables/visitor-card-row", area: "components", crop: [40, 528, 1260, 84], note: "Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs." },
  { id: 490751, scenario: "ready", path: "/components/tables/visitor-card-table-header", area: "components", crop: [40, 528, 1260, 84], note: "Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs." },
  { id: 423782, scenario: "ready", path: "/components/fields", area: "components", crop: [60, 528, 1540, 250], note: "Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs." },
  { id: 420709, scenario: "ready", path: "/components/dialogs", area: "components", crop: [84, 560, 480, 196], note: "Sample box only; the board stacks three identical contexts and the first is compared. The high-contrast sheet is missing from the design file, so the high-contrast demo is not compared. Left over: how the two renderers draw glyphs and card shadows." },
  { id: 420755, scenario: "ready", path: "/components/toasts", area: "components", crop: [64, 540, 1056, 176], note: "Sample box only; the rest of the sheet is documentation text. The high-contrast sheet is missing from the design file, so the high-contrast demo is not compared. Left over: how the two renderers draw glyphs and card shadows." },
  { id: 424207, scenario: "ready", path: "/components/selects", area: "components", crop: [64, 540, 272, 70], note: "Sample box only; the board draws the closed state only, so the open menu is not compared. The high-contrast sheet is missing from the design file. Left over: how the two renderers draw glyphs." },
];

const NOTES = {
  dashboard: "Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder.",
  issues: "Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent.",
  components: "The default board's sample box holds the state matrix only; the high-contrast sheet adds the Sizes row, its label and the caption. The demo page shows all of it in both themes; the default comparison covers the matrix, the high-contrast one the whole sample box.",
};

function boardOf(entry) {
  const board = MANIFEST.boards.find((item) => item.id === entry.id);
  if (!board) throw new Error(`Missing reference board ${entry.id}`);
  return { ...entry, board };
}

async function startServer(scenario, theme) {
  const root = join(RUN_ROOT, `${scenario}-${theme}`);
  rmSync(root, { recursive: true, force: true });
  mkdirSync(root, { recursive: true });
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    const child = spawn(
      join(process.cwd(), ".venv/bin/python"),
      [
        "scripts/staff_demo_server.py",
        "--root",
        root,
        "--port",
        String(PORT),
        "--scenario",
        scenario,
        "--theme",
        theme,
      ],
      { env: { ...process.env, PYTHONPATH: "." }, stdio: "ignore" },
    );
    const alive = await new Promise((resolve) => {
      const timer = setTimeout(() => resolve(true), 700);
      child.once("exit", () => {
        clearTimeout(timer);
        resolve(false);
      });
    });
    if (alive) return child;
  }
  throw new Error(`The demo server never started for ${scenario} ${theme}`);
}

async function waitReady() {
  const deadline = Date.now() + 15000;
  while (Date.now() < deadline) {
    try {
      await fetch(`http://127.0.0.1:${PORT}/`);
      return;
    } catch {
      await new Promise((resolve) => setTimeout(resolve, 200));
    }
  }
  throw new Error("The demo server never started");
}

function diff(reference, capture, box) {
  let pixels = 0;
  for (let y = box.y; y < box.y + box.height; y += 1) {
    for (let x = box.x; x < box.x + box.width; x += 1) {
      const at = (y * reference.width + x) * 4;
      const delta = Math.max(
        Math.abs(reference.data[at] - capture.data[at]),
        Math.abs(reference.data[at + 1] - capture.data[at + 1]),
        Math.abs(reference.data[at + 2] - capture.data[at + 2]),
      );
      if (delta > TOLERANCE) pixels += 1;
    }
  }
  return pixels;
}

const rows = [];
const browser = await chromium.launch();
try {
  for (const entry of BOARDS.map(boardOf)) {
    const { board } = entry;
    const theme = board.theme === "high-contrast" ? "high_contrast" : "default";
    const server = await startServer(entry.scenario, theme);
    try {
      await waitReady();
      const context = await browser.newContext({
        viewport: { width: board.width, height: board.height },
        deviceScaleFactor: 1,
      });
      await context.addCookies([
        {
          name: "echotrace_staff_session",
          value: "session-1",
          domain: "127.0.0.1",
          path: "/",
        },
      ]);
      const page = await context.newPage();
      await page.goto(`http://127.0.0.1:${PORT}${entry.path}`);
      await page.waitForLoadState("networkidle");
      const capture = PNG.sync.read(await page.screenshot());
      await context.close();
      const reference = PNG.sync.read(
        readFileSync(join("tests/visual/reference", board.file)),
      );
      mkdirSync("tests/visual/captures", { recursive: true });
      const name = `${board.id}-${board.theme}.png`;
      writeFileSync(join("tests/visual/captures", name), PNG.sync.write(capture));
      if (reference.width !== capture.width || reference.height !== capture.height) {
        rows.push({ board, full: null, chrome: null, note: "size mismatch" });
        continue;
      }
      const box = entry.crop
        ? { x: entry.crop[0], y: entry.crop[1], width: entry.crop[2], height: entry.crop[3] }
        : { x: 0, y: 0, width: reference.width, height: reference.height };
      const full = diff(reference, capture, box);
      const tablet = board.width <= 820;
      const chrome = entry.crop
        ? null
        : tablet
          ? diff(reference, capture, { x: 0, y: 0, width: reference.width, height: 64 })
          : diff(reference, capture, { x: 0, y: 0, width: 240, height: reference.height })
            + diff(reference, capture, {
                x: 240, y: 0, width: reference.width - 240, height: 64,
              });
      const area = entry.area ?? (board.name.startsWith("Issues") ? "issues" : "dashboard");
      rows.push({ board, scenario: entry.scenario, full, chrome, note: entry.note ?? NOTES[area] });
    } finally {
      server.kill();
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
  "phase 8; the Issues body is built. Entries with a crop compare only that region of the board.",
  "",
  "| Board | Theme | Scenario | Viewport | Full px | Chrome px | Notes |",
  "| --- | --- | --- | --- | --- | --- | --- |",
];
for (const row of rows) {
  lines.push(
    `| ${row.board.id} ${row.board.name} | ${row.board.theme} | ${row.scenario ?? ""} |`
      + ` ${row.board.width}x${row.board.height} | ${row.full} | ${row.chrome ?? "—"} | ${row.note} |`,
  );
}
mkdirSync("tests/visual/differences", { recursive: true });
writeFileSync("tests/visual/differences/shell.md", `${lines.join("\n")}\n`);
console.log(lines.join("\n"));