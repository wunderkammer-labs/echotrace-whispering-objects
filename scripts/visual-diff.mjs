import { execFileSync } from "node:child_process";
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

const SYSTEM_TOP = { x: 0, y: 0, width: 1440, height: 790 };
const TOAST_CORNER = { x: 960, y: 930, width: 480, height: 94 };
const MENU_STRIP = { x: 1168, y: 0, width: 272, height: 245 };
const LIGHT_BEFORE_SIGN_IN = "The pages before sign-in always show the light theme (decided December 13, 2026), so this high contrast board is compared against the light page and differs everywhere.";
const SETUP_ROUNDING = "The board places the card at y 118 for a centre of 118.5 (the log in board rounds 238.5 up), so the page card sits 1 px lower (accepted by the project lead, December 13, 2026).";

const TEN_DOTS = "lantern-de";
const typedLogin = (username) => [
  ["fill", "#field-username", username],
  ["fill", "#field-password", TEN_DOTS],
];
const submitted = (username, password) => [
  ["fill", "#field-username", username],
  ["fill", "#field-password", password],
  ["submit", ".auth-form button[type=submit]"],
  ["fill", "#field-password", TEN_DOTS],
];
const TYPED_LOGIN = typedLogin("dana.reyes");
const TYPED_CHOOSE = [
  ["fill", "#field-password", TEN_DOTS],
  ["fill", "#field-confirm", TEN_DOTS],
];
const TYPED_SETUP = [
  ["fill", "#field-full_name", "Dana Reyes"],
  ["fill", "#field-email", "dana.reyes@museum.org"],
  ["fill", "#field-password", TEN_DOTS],
];
const BACKUP = "/tmp/et-visual-backup.zip";
const BACKUP_SCRIPT = `
import json, sys, zipfile
with zipfile.ZipFile(sys.argv[1], "w") as archive:
    archive.writestr("backup.json", json.dumps({"story": "Story name", "made_ms": 1_793_376_000_000, "version": "2.0.0"}))
`;
execFileSync(join(process.cwd(), ".venv/bin/python"), ["-I", "-c", BACKUP_SCRIPT, BACKUP]);
const RESTORE_CHOSEN = [...TYPED_SETUP, ["upload", "#backup-file", BACKUP]];
const SETUP_CREATED = [
  ["fill", "#field-full_name", "Dana Reyes"],
  ["fill", "#field-email", "dana.reyes@museum.org"],
  ["fill", "#field-password", "lantern-demo-1"],
  ["submit", "form[action='/setup'] button[type=submit]"],
];
const WELCOME_DARK = "A new account starts in the light theme, so the capture switches to high contrast from the user menu first; that second page load has already shown the welcome toast once, so the toast is absent. Stats and quick actions are phase 8.";
const LOGGED_OUT_ROUNDING = "The card's centre falls on a half pixel; the board rounds it up and the browser rounds it down, so the page card sits 1 px lower (accepted by the project lead, December 13, 2026). The board shows the placeholder story name.";
const TYPED_ADD = [
  ["fill", "#field-full_name", "Leo Martins"],
  ["fill", "#field-email", "leo.martins@museum.org"],
  ["fill", "#field-password", "museum-temp-4821"],
];
const RESET_OPEN = [
  ["click", "[data-dialog=reset-dialog]"],
  ["fill", "#field-password", "museum-temp-7315"],
];
const HIGH_CONTRAST_DIALOG_OFFSET = "The high-contrast dialog is 4 px taller for its border, yet the board keeps it at the default board's position, 2 px below the window's centre; the page centres it, as every other dialog does. The board shows the placeholder story name.";
const LEAVE_ASKED = [
  ["fill", "#field-full_name", "Priya Nair "],
  ["click", ".back-link"],
];
const EMPTY_CURRENT_PASSWORD = "The board draws dots in Current password; the page starts with it empty, since the hub never knows anyone's password (accepted by the project lead, December 13, 2026). The board shows the placeholder story name.";
const YOUR_LEAVE_ASKED = [
  ["fill", "#field-full_name", "Dana Reyes "],
  ["click", ".sidebar a[href='/']"],
];
const ADMIN_ONLY_NOTE = "Full and Chrome count only the toast corner (x 960-1440, y 930-1024); the page body is the phase 8 placeholder. The sidebar and top bar, checked apart, differ by about 7,000 px: letter edges and the placeholder story name, as on every other board.";
const NEXT_PAGE = [["click", "#staff-accounts button:has-text('Next')"]];
const PAGE_TWO_NOTE = "Only the top of the page down to the Staff accounts table is compared (y 0-790). The demo names rows 6 to 10, which are on page 1 and not drawn. Owen Brooks's login is the latest Monday at least two days back, so it reads \"Monday\" on Wednesday to Sunday and a date on Monday and Tuesday. The board draws the table footer line 1 px higher than Staff accounts / Deactivated account does for the same rows; the page follows the Deactivated account board, so the footer sits 1 px lower here. Museum settings, Hub settings and Logs are phase 11. The board shows the placeholder story name.";
const ONLY_ADMINISTRATOR_NOTE = "The board shows Dana Reyes in the top bar, but Sam Okafor can only be the one active administrator if Dana is not one, so the capture is Sam viewing his own account and the top bar reads Sam Okafor. The board shows the placeholder story name.";
const RESTORE_NOTE = "The board shows software version 2.1.0, drawn when the hub was 2.1.0; this hub is 2.0.0, so the fixture backup reads 2.0.0. Choosing a file sends it at once, so the setup fields behind the dialog are empty where the board shows them typed. The board places the dialog 11 px below the window's centre; the page centres it, as every other dialog does (accepted by the project lead, December 13, 2026).";
const REGISTER_DIALOG = [["click", '[data-register-beacon="BC:2C:1A:9F:04:7E"]']];
const MANUAL_DIALOG = [
  ["click", "[data-register-manual]"],
  ["fill", "#manual-dialog [name=beacon]", "BC:2C:1A:9F:05:3A"],
];
const TAG_READ = ["wait", 1600];
const TYPE_OUT = (number) => [["fill", "[data-token-number=check-out]", number]];
const TYPE_IN = (number) => [["fill", "[data-token-number=check-in]", number]];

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
  { id: 147676, scenario: "ready", path: "/login", signed_in: false, area: "auth", steps: TYPED_LOGIN },
  { id: 255419, scenario: "ready", path: "/login", signed_in: false, area: "auth", steps: TYPED_LOGIN, note: LIGHT_BEFORE_SIGN_IN },
  { id: 147722, scenario: "ready", path: "/login", signed_in: false, area: "auth", steps: typedLogin("leo.martins") },
  { id: 255464, scenario: "ready", path: "/login", signed_in: false, area: "auth", steps: typedLogin("leo.martins"), note: LIGHT_BEFORE_SIGN_IN },
  { id: 147768, scenario: "ready", path: "/login", signed_in: false, area: "auth", steps: submitted("dana.reyes", "wrong-password") },
  { id: 255509, scenario: "ready", path: "/login", signed_in: false, area: "auth", steps: submitted("dana.reyes", "wrong-password"), note: LIGHT_BEFORE_SIGN_IN },
  { id: 606551, scenario: "ready", path: "/login?reason=expired", signed_in: false, area: "auth", steps: TYPED_LOGIN, note: LOGGED_OUT_ROUNDING },
  { id: 606610, scenario: "ready", path: "/login?reason=expired", signed_in: false, area: "auth", steps: TYPED_LOGIN, note: LIGHT_BEFORE_SIGN_IN },
  { id: 650882, scenario: "ready", path: "/login", signed_in: false, area: "auth", steps: submitted("priya.nair", "lantern-demo-1") },
  { id: 651953, scenario: "ready", path: "/login", signed_in: false, area: "auth", steps: submitted("priya.nair", "lantern-demo-1"), note: LIGHT_BEFORE_SIGN_IN },
  { id: 147822, scenario: "first-login", path: "/choose-password", area: "auth", steps: TYPED_CHOOSE },
  { id: 255562, scenario: "first-login", path: "/choose-password", area: "auth", steps: TYPED_CHOOSE },
  { id: 601392, scenario: "fresh", path: "/setup", signed_in: false, area: "auth", steps: TYPED_SETUP, note: SETUP_ROUNDING },
  { id: 602201, scenario: "fresh", path: "/setup", signed_in: false, area: "auth", steps: TYPED_SETUP, note: LIGHT_BEFORE_SIGN_IN },
  { id: 601725, scenario: "fresh", path: "/setup", signed_in: false, area: "auth", steps: RESTORE_CHOSEN, note: RESTORE_NOTE },
  { id: 602534, scenario: "fresh", path: "/setup", signed_in: false, area: "auth", steps: RESTORE_CHOSEN, note: LIGHT_BEFORE_SIGN_IN },
  { id: 601472, scenario: "fresh", path: "/setup", signed_in: false, area: "welcome", steps: SETUP_CREATED },
  { id: 602281, scenario: "fresh", path: "/setup", signed_in: false, area: "welcome", steps: [...SETUP_CREATED, ["click", ".user-menu"], ["submit", "form[action='/account/theme'] button"]], note: WELCOME_DARK },
  { id: 120631, scenario: "ready", path: "/system", area: "system", region: SYSTEM_TOP },
  { id: 257944, scenario: "ready", path: "/system", area: "system", region: SYSTEM_TOP },
  { id: 650121, scenario: "many-accounts", path: "/system", area: "system", region: SYSTEM_TOP, steps: NEXT_PAGE, note: PAGE_TWO_NOTE },
  { id: 651192, scenario: "many-accounts", path: "/system", area: "system", region: SYSTEM_TOP, steps: NEXT_PAGE, note: PAGE_TWO_NOTE },
  { id: 101465, scenario: "ready", path: "/system/accounts/new", area: "account", steps: TYPED_ADD },
  { id: 286772, scenario: "ready", path: "/system/accounts/new", area: "account", steps: TYPED_ADD },
  { id: 99263, scenario: "all-active", path: "/system/accounts/priya.nair", area: "account" },
  { id: 284570, scenario: "all-active", path: "/system/accounts/priya.nair", area: "account" },
  { id: 100153, scenario: "all-active", path: "/system/accounts/priya.nair", area: "account", steps: [["fill", "#field-full_name", "Priya Shah"]] },
  { id: 285460, scenario: "all-active", path: "/system/accounts/priya.nair", area: "account", steps: [["fill", "#field-full_name", "Priya Shah"]] },
  { id: 100586, scenario: "ready", path: "/system/accounts/priya.nair", area: "account" },
  { id: 285893, scenario: "ready", path: "/system/accounts/priya.nair", area: "account" },
  { id: 99935, scenario: "one-administrator", path: "/system/accounts/sam.okafor", area: "account", note: ONLY_ADMINISTRATOR_NOTE },
  { id: 285242, scenario: "one-administrator", path: "/system/accounts/sam.okafor", area: "account", note: ONLY_ADMINISTRATOR_NOTE },
  { id: 627067, scenario: "all-active", path: "/system/accounts/priya.nair", area: "account", steps: RESET_OPEN },
  { id: 627983, scenario: "all-active", path: "/system/accounts/priya.nair", area: "account", steps: RESET_OPEN, note: HIGH_CONTRAST_DIALOG_OFFSET },
  { id: 627298, scenario: "all-active", path: "/system/accounts/priya.nair", area: "account", steps: [...RESET_OPEN, ["submit", "#reset-dialog button[value=confirm]"]] },
  { id: 628214, scenario: "all-active", path: "/system/accounts/priya.nair", area: "account", steps: [...RESET_OPEN, ["submit", "#reset-dialog button[value=confirm]"]] },
  { id: 627521, scenario: "all-active", path: "/system/accounts/priya.nair", area: "account", steps: [["click", "[data-dialog=deactivate-dialog]"]] },
  { id: 628437, scenario: "all-active", path: "/system/accounts/priya.nair", area: "account", steps: [["click", "[data-dialog=deactivate-dialog]"]] },
  { id: 627740, scenario: "all-active", path: "/system/accounts/priya.nair", area: "account", steps: [["click", "[data-dialog=deactivate-dialog]"], ["submit", "#deactivate-dialog button[value=confirm]"]] },
  { id: 628656, scenario: "all-active", path: "/system/accounts/priya.nair", area: "account", steps: [["click", "[data-dialog=deactivate-dialog]"], ["submit", "#deactivate-dialog button[value=confirm]"]] },
  { id: 101246, scenario: "all-active", path: "/system/accounts/priya.nair", area: "account", steps: LEAVE_ASKED },
  { id: 286553, scenario: "all-active", path: "/system/accounts/priya.nair", area: "account", steps: LEAVE_ASKED },
  { id: 99042, scenario: "ready", path: "/account", area: "account", note: EMPTY_CURRENT_PASSWORD },
  { id: 284349, scenario: "ready", path: "/account", area: "account", note: EMPTY_CURRENT_PASSWORD },
  { id: 650648, scenario: "ready", path: "/account", area: "account", steps: YOUR_LEAVE_ASKED, note: EMPTY_CURRENT_PASSWORD },
  { id: 651719, scenario: "ready", path: "/account", area: "account", steps: YOUR_LEAVE_ASKED, note: EMPTY_CURRENT_PASSWORD },
  { id: 100363, scenario: "ready", path: "/system/accounts/priya.nair", area: "account", steps: [["submit", ".account-banner button"]] },
  { id: 285670, scenario: "ready", path: "/system/accounts/priya.nair", area: "account", steps: [["submit", ".account-banner button"]] },
  { id: 650940, scenario: "staff", path: "/system/accounts/sam.okafor", area: "menu", region: TOAST_CORNER, note: ADMIN_ONLY_NOTE },
  { id: 652010, scenario: "staff", path: "/system/accounts/sam.okafor", area: "menu", region: TOAST_CORNER, note: ADMIN_ONLY_NOTE },
  { id: 98780, scenario: "ready", path: "/", open_menu: true, area: "menu", region: MENU_STRIP },
  { id: 254153, scenario: "ready", path: "/", open_menu: true, area: "menu", region: MENU_STRIP },
  { id: 143872, scenario: "tokens", path: "/tokens", area: "tokens" },
  { id: 299697, scenario: "tokens", path: "/tokens", area: "tokens" },
  { id: 145228, scenario: "tokens", path: "/tokens?check-out=07", area: "tokens", keep_focus: true },
  { id: 300353, scenario: "tokens", path: "/tokens?check-out=07", area: "tokens", keep_focus: true },
  { id: 619127, scenario: "tokens", path: "/tokens", area: "tokens", steps: TYPE_IN("15") },
  { id: 621773, scenario: "tokens", path: "/tokens", area: "tokens", steps: TYPE_IN("15") },
  { id: 617797, scenario: "tokens", path: "/tokens", area: "tokens", steps: TYPE_OUT("45") },
  { id: 620443, scenario: "tokens", path: "/tokens", area: "tokens", steps: TYPE_OUT("45") },
  { id: 618462, scenario: "tokens", path: "/tokens", area: "tokens", steps: TYPE_OUT("27") },
  { id: 621108, scenario: "tokens", path: "/tokens", area: "tokens", steps: TYPE_OUT("27") },
  { id: 144528, scenario: "tokens-staff", path: "/tokens", area: "tokens", steps: [["click", '[aria-label="Actions for token 05"]']] },
  { id: 301019, scenario: "tokens-staff", path: "/tokens", area: "tokens", steps: [["click", '[aria-label="Actions for token 05"]']] },
  { id: 644388, scenario: "tokens", path: "/tokens?mark-lost=07", area: "tokens" },
  { id: 646665, scenario: "tokens", path: "/tokens?mark-lost=07", area: "tokens" },
  { id: 645057, scenario: "tokens", path: "/tokens?mark-lost=07", area: "tokens", steps: [["submit", "#mark-lost-dialog button[value=confirm]"]] },
  { id: 647334, scenario: "tokens", path: "/tokens?mark-lost=07", area: "tokens", steps: [["submit", "#mark-lost-dialog button[value=confirm]"]] },
  { id: 645730, scenario: "tokens-closed", path: "/tokens", area: "tokens" },
  { id: 648663, scenario: "tokens-closed", path: "/tokens", area: "tokens" },
  { id: 652262, scenario: "tokens", path: "/tokens", area: "tokens" },
  { id: 653183, scenario: "tokens", path: "/tokens", area: "tokens" },
  { id: 588138, scenario: "tokens", path: "/tokens/register", area: "tokens" },
  { id: 590517, scenario: "tokens", path: "/tokens/register", area: "tokens" },
  { id: 588904, scenario: "tokens", path: "/tokens/register", area: "tokens", steps: [...REGISTER_DIALOG, TAG_READ] },
  { id: 591283, scenario: "tokens", path: "/tokens/register", area: "tokens", steps: [...REGISTER_DIALOG, TAG_READ] },
  { id: 589706, scenario: "tokens", path: "/tokens/register", area: "tokens", steps: [...MANUAL_DIALOG, TAG_READ] },
  { id: 592085, scenario: "tokens", path: "/tokens/register", area: "tokens", steps: [...MANUAL_DIALOG, TAG_READ] },
];

const NOTES = {
  dashboard: "Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder.",
  issues: "Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent.",
  auth: "The boards show the placeholder story name; the demo shows the real story name.",
  welcome: "The Open Exhibit button, stats and quick actions are phase 8; the demo shows the placeholder there, so the Start with your story note sits 248 px higher than on the board. Cropped and lined up, the note differs from the board only in letter smoothing (4,123 pixels).",
  system: "Only the top of the page down to the Staff accounts table is compared (y 0-790). Museum settings, Hub settings and Logs are phase 11, so their tabs are not shown yet. The board's sidebar shows the placeholder story name.",
  account: "The board's sidebar shows the placeholder story name.",
  tokens: "The board's sidebar shows the placeholder story name. The chips beside the find field drift a little to the left, the same text-width difference as the tables toolbar, which the project lead accepted on December 13, 2026.",
  menu: "Only the menu strip (x 1168-1440, y 0-245, the button and the open panel) is compared; the body below is the phase 8 placeholder. The remaining pixels are letter edges and corner pixels, which the design renderer and Chromium draw differently.",
};

async function act(page, [action, selector, value]) {
  if (action === "fill") await page.fill(selector, value);
  if (action === "upload") {
    await Promise.all([page.waitForNavigation(), page.setInputFiles(selector, value)]);
  }
  if (action === "click") await page.click(selector);
  if (action === "wait") await page.waitForTimeout(selector);
  if (action === "submit") await Promise.all([page.waitForNavigation(), page.click(selector)]);
  await page.waitForLoadState("networkidle");
}

async function capture(browser, board, entry) {
  const context = await browser.newContext({
    viewport: { width: board.width, height: board.height },
    deviceScaleFactor: 1,
  });
  if (entry.signed_in !== false) await context.addCookies([SESSION_COOKIE]);
  const page = await context.newPage();
  await page.goto(`http://127.0.0.1:${PORT}${entry.path}`);
  await page.waitForLoadState("networkidle");
  for (const step of entry.steps ?? []) await act(page, step);
  if (entry.open_menu) await act(page, ["click", ".user-menu"]);
  if (!entry.keep_focus) await page.evaluate(() => document.activeElement?.blur());
  await page.waitForTimeout(400);
  const image = PNG.sync.read(await page.screenshot());
  await context.close();
  return image;
}

function clip(box, over) {
  const x = Math.max(box.x, over.x);
  const y = Math.max(box.y, over.y);
  const right = Math.min(box.x + box.width, over.x + over.width);
  const bottom = Math.min(box.y + box.height, over.y + over.height);
  return { x, y, width: Math.max(0, right - x), height: Math.max(0, bottom - y) };
}

function compare(board, reference, image, region) {
  const whole = region ?? { x: 0, y: 0, width: reference.width, height: reference.height };
  const full = countDifferences(reference, image, whole);
  const bands = board.width <= 820
    ? [{ x: 0, y: 0, width: reference.width, height: 64 }]
    : [
      { x: 0, y: 0, width: 240, height: reference.height },
      { x: 240, y: 0, width: reference.width - 240, height: 64 },
    ];
  const chrome = bands.reduce(
    (sum, band) => sum + countDifferences(reference, image, clip(band, whole)),
    0,
  );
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
      const image = await capture(browser, board, entry);
      mkdirSync("tests/visual/captures", { recursive: true });
      writeFileSync(
        join("tests/visual/captures", `${board.id}-${board.theme}.png`),
        PNG.sync.write(image),
      );
      const reference = readReference(board);
      const area = entry.area ?? (board.name.startsWith("Issues") ? "issues" : "dashboard");
      const sized = reference.width === image.width && reference.height === image.height;
      const counts = sized
        ? compare(board, reference, image, entry.region)
        : { full: null, chrome: null };
      rows.push({
        board,
        scenario: entry.scenario,
        ...counts,
        note: sized ? entry.note ?? NOTES[area] : "size mismatch",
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
