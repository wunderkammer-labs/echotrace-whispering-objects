import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { chromium } from "@playwright/test";
import { PNG } from "pngjs";

import {
  SESSION_COOKIE,
  TOLERANCE,
  boardFrom,
  differs,
  readManifest,
  readReference,
  startServer,
} from "./visual-lib.mjs";

const PORT = Number(process.env.PORT ?? 8933);
const MANIFEST = readManifest();
const PLAN = JSON.parse(readFileSync("tests/visual/components.json", "utf8"));
const CAPTURES = "tests/visual/captures/components";
const SHIFTS = [-2, -1, 0, 1, 2];

function measure(element) {
  const box = element.getBoundingClientRect();
  const origin = { x: box.left + window.scrollX, y: box.top + window.scrollY };
  const relative = (rect) => ({
    x: rect.left + window.scrollX - origin.x,
    y: rect.top + window.scrollY - origin.y,
    width: rect.width,
    height: rect.height,
  });
  const letters = [];
  const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (!node.textContent.trim()) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    for (const rect of range.getClientRects()) letters.push(relative(rect));
  }
  for (const field of element.querySelectorAll("input")) {
    if (field.value || field.placeholder) letters.push(relative(field.getBoundingClientRect()));
  }
  const icons = [];
  for (const node of [element, ...element.querySelectorAll("*")]) {
    const style = getComputedStyle(node);
    const masked = style.maskImage && style.maskImage !== "none";
    const rect = node.getBoundingClientRect();
    const outline = rect.width === box.width && rect.height === box.height;
    if (masked || node.tagName === "IMG" || (node.tagName === "svg" && !outline)) {
      icons.push(relative(rect));
    }
  }
  return { ...origin, width: box.width, height: box.height, letters, icons };
}

async function forceStates(page) {
  const session = await page.context().newCDPSession(page);
  await session.send("DOM.enable");
  await session.send("CSS.enable");
  const { root } = await session.send("DOM.getDocument", { depth: -1 });
  const { nodeIds } = await session.send("DOM.querySelectorAll", {
    nodeId: root.nodeId,
    selector: "[data-force]",
  });
  for (const nodeId of nodeIds) {
    const { attributes } = await session.send("DOM.getAttributes", { nodeId });
    const states = attributes[attributes.indexOf("data-force") + 1].split(" ");
    await session.send("CSS.forcePseudoState", { nodeId, forcedPseudoClasses: states });
  }
}

function inside(rects, x, y) {
  return rects.some(
    (rect) => x >= rect.x - 1 && x < rect.x + rect.width + 1
      && y >= rect.y - 1 && y < rect.y + rect.height + 1,
  );
}

function crop(image, box) {
  const out = new PNG({ width: box.width, height: box.height });
  for (let y = 0; y < box.height; y += 1) {
    for (let x = 0; x < box.width; x += 1) {
      const sx = Math.min(Math.max(box.x + x, 0), image.width - 1);
      const sy = Math.min(Math.max(box.y + y, 0), image.height - 1);
      image.data.copy(out.data, (y * box.width + x) * 4, (sy * image.width + sx) * 4, (sy * image.width + sx) * 4 + 4);
    }
  }
  return out;
}

function regionDifference(reference, capture, rect, dx, dy) {
  let pixels = 0;
  const left = Math.floor(rect.x);
  const top = Math.floor(rect.y);
  for (let y = top; y < Math.ceil(rect.y + rect.height); y += 1) {
    for (let x = left; x < Math.ceil(rect.x + rect.width); x += 1) {
      const rx = x + dx;
      const ry = y + dy;
      if (rx < 0 || ry < 0 || rx >= reference.width || ry >= reference.height) continue;
      if (x < 0 || y < 0 || x >= capture.width || y >= capture.height) continue;
      if (differs(reference, (ry * reference.width + rx) * 4, capture, (y * capture.width + x) * 4)) {
        pixels += 1;
      }
    }
  }
  return pixels;
}

function offsets(reference, capture, rects) {
  const found = [];
  for (const rect of rects) {
    const still = regionDifference(reference, capture, rect, 0, 0);
    if (still === 0) continue;
    let best = { dx: 0, dy: 0, pixels: still };
    for (const dx of SHIFTS) {
      for (const dy of SHIFTS) {
        const pixels = regionDifference(reference, capture, rect, dx, dy);
        if (pixels < best.pixels) best = { dx, dy, pixels };
      }
    }
    if ((best.dx || best.dy) && best.pixels < still * 0.5) found.push(`${best.dx},${best.dy}`);
  }
  return found;
}

function around(image, x, y) {
  const low = [255, 255, 255];
  const high = [0, 0, 0];
  for (let dy = -1; dy <= 1; dy += 1) {
    for (let dx = -1; dx <= 1; dx += 1) {
      const nx = Math.min(Math.max(x + dx, 0), image.width - 1);
      const ny = Math.min(Math.max(y + dy, 0), image.height - 1);
      const at = (ny * image.width + nx) * 4;
      for (let c = 0; c < 3; c += 1) {
        low[c] = Math.min(low[c], image.data[at + c]);
        high[c] = Math.max(high[c], image.data[at + c]);
      }
    }
  }
  return { low, high };
}

function blended(image, x, y) {
  const { low, high } = around(image, x, y);
  const at = (y * image.width + x) * 4;
  return [0, 1, 2].some(
    (c) => high[c] - low[c] > TOLERANCE
      && image.data[at + c] > low[c] + 1 && image.data[at + c] < high[c] - 1,
  );
}

function within(image, x, y, other) {
  const { low, high } = around(other, x, y);
  const at = (y * image.width + x) * 4;
  return [0, 1, 2].every(
    (c) => image.data[at + c] >= low[c] - TOLERANCE && image.data[at + c] <= high[c] + TOLERANCE,
  );
}

function edge(reference, capture, x, y) {
  return (blended(reference, x, y) || blended(capture, x, y))
    && within(reference, x, y, capture)
    && within(capture, x, y, reference);
}

function classify(reference, capture, layout, textEdgeFrom) {
  const counts = { letters: 0, icons: 0, edges: 0, elsewhere: 0 };
  const marks = new PNG({ width: capture.width, height: capture.height });
  for (let y = 0; y < capture.height; y += 1) {
    for (let x = 0; x < capture.width; x += 1) {
      const at = (y * capture.width + x) * 4;
      const grey = Math.floor((reference.data[at] + reference.data[at + 1] + reference.data[at + 2]) / 6) + 128;
      let colour = [grey, grey, grey];
      if (differs(reference, at, capture, at)) {
        if (inside(layout.letters, x, y)) {
          counts.letters += 1;
          colour = [230, 180, 0];
        } else if (inside(layout.icons, x, y)) {
          counts.icons += 1;
          colour = [0, 120, 230];
        } else if (x >= textEdgeFrom || edge(reference, capture, x, y)) {
          counts.edges += 1;
          colour = [200, 0, 200];
        } else {
          counts.elsewhere += 1;
          colour = [230, 0, 0];
        }
      }
      marks.data.set([...colour, 255], at);
    }
  }
  return { counts, marks };
}

function strip(images) {
  const width = images.reduce((sum, image) => sum + image.width + 8, 0);
  const height = Math.max(...images.map((image) => image.height));
  const out = new PNG({ width, height });
  out.data.fill(255);
  let left = 0;
  for (const image of images) {
    PNG.bitblt(image, out, 0, 0, image.width, image.height, left, 0);
    left += image.width + 8;
  }
  return out;
}

function describeSize(layout, width, height, textSized) {
  if (Math.abs(layout.height - height) >= 0.01) {
    return `${layout.width.toFixed(2)}x${layout.height.toFixed(2)} (board ${width}x${height})`;
  }
  const change = layout.width - width;
  if (Math.abs(change) < 0.01) return "same";
  const amount = `${Math.abs(change).toFixed(2)} px ${change > 0 ? "wider" : "narrower"}`;
  return textSized ? `${amount}: text measured differently` : `${amount} (board ${width}x${height})`;
}

async function compareTarget(page, reference, board, key, design) {
  const [padX, padY] = board.pad ?? [6, 6];
  const element = page.locator(`[data-compare="${key}"]`);
  if ((await element.count()) !== 1) throw new Error(`${key}: expected one element on ${board.page}`);
  const layout = await element.evaluate(measure);
  const [x, y, width, height] = design;
  const textSized = layout.letters.length > 0 && Math.abs(width - layout.width) <= 1;
  const box = { width: width + padX * 2, height: height + padY * 2 };
  const shot = PNG.sync.read(await page.screenshot({
    fullPage: true,
    clip: { x: layout.x - padX, y: layout.y - padY, ...box },
  }));
  const shift = (rect) => ({ ...rect, x: rect.x + padX, y: rect.y + padY });
  const padded = { letters: layout.letters.map(shift), icons: layout.icons.map(shift) };
  const want = crop(reference, {
    x: Math.round(x - board.origin[0]) - padX,
    y: Math.round(y - board.origin[1]) - padY,
    ...box,
  });
  const textEdgeFrom = textSized ? Math.floor(padX + Math.min(width, layout.width)) - 3 : Infinity;
  const { counts, marks } = classify(want, shot, padded, textEdgeFrom);
  const moved = [...offsets(want, shot, padded.letters), ...offsets(want, shot, padded.icons)];
  mkdirSync(CAPTURES, { recursive: true });
  writeFileSync(join(CAPTURES, `${board.id}-${key}.png`), PNG.sync.write(strip([want, shot, marks])));
  return {
    key,
    size: describeSize(layout, width, height, textSized),
    ...counts,
    moved: [...new Set(moved)].join(" "),
  };
}

async function compareBoard(browser, board) {
  const context = await browser.newContext({
    viewport: { width: board.viewport?.[0] ?? 1440, height: board.viewport?.[1] ?? 1024 },
    deviceScaleFactor: 1,
  });
  await context.addCookies([SESSION_COOKIE]);
  const page = await context.newPage();
  await page.goto(`http://127.0.0.1:${PORT}${board.page}`);
  await page.waitForLoadState("networkidle");
  await page.evaluate(() => document.fonts.ready);
  await forceStates(page);
  const reference = readReference(board.reference);
  const results = [];
  for (const [key, design] of Object.entries(board.targets)) {
    results.push(await compareTarget(page, reference, board, key, design));
  }
  await context.close();
  return results;
}

const only = process.argv[2];
const rows = [];
const browser = await chromium.launch();
try {
  for (const theme of ["default", "high-contrast"]) {
    const boards = PLAN.boards
      .map((board) => ({ ...board, reference: boardFrom(MANIFEST, board.id) }))
      .filter((board) => board.reference.theme === theme)
      .filter((board) => !only || board.page.includes(only));
    if (!boards.length) continue;
    const stop = await startServer({
      port: PORT,
      scenario: "ready",
      theme: theme === "high-contrast" ? "high_contrast" : "default",
    });
    try {
      for (const board of boards) {
        for (const result of await compareBoard(browser, board)) {
          rows.push({ board, ...result });
        }
      }
    } finally {
      await stop();
    }
  }
} finally {
  await browser.close();
}

const lines = [
  "# Component visual differences",
  "",
  `Run ${new Date().toISOString().slice(0, 10)}. Tool: scripts/visual-components.mjs, plan: tests/visual/components.json.`,
  "Each component is captured on its demo page and compared with the same component on its",
  "Components board, cut out at the component's exact place on the board plus a small margin.",
  "Playwright chromium, deviceScaleFactor 1.",
  `A pixel counts as different when any channel differs by more than ${TOLERANCE}.`,
  "Letters: differences inside the box of a line of text. Icons: inside an icon's box.",
  "Edges: outside letters and icons, where one picture has a smoothed blend colour and each",
  "picture's colour is found right beside the same spot in the other: the two renderers",
  "smoothing a curve, or an edge that lands between two pixels. A border, ring or fill",
  "that is a whole pixel out, or the wrong colour, is not an edge. The design file fixes",
  "each text box at a whole-pixel width measured by its own text engine, and the browser",
  "measures the same words up to 1 px differently; when a component that wraps text is",
  "within 1 px of the board's width, the size column says so and the strip from 3 px",
  "inside its right edge outward is counted as edges.",
  "Elsewhere: every other difference (backgrounds, borders, rings, shadows, spacing).",
  "Moved: text or icons that match better when shifted, by x,y pixels. A match needs",
  "the same size, nothing elsewhere and nothing moved.",
  "",
  "| Board | Theme | Component | Size | Letters px | Icons px | Edges px | Elsewhere px | Moved | Notes |",
  "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
];
for (const row of rows) {
  const note = row.board.notes?.[row.key] ?? "";
  lines.push(
    `| ${row.board.id} ${row.board.reference.name} | ${row.board.reference.theme} | ${row.key} |`
      + ` ${row.size} | ${row.letters} | ${row.icons} | ${row.edges} | ${row.elsewhere} | ${row.moved || "none"} | ${note} |`,
  );
}
if (!only) {
  mkdirSync("tests/visual/differences", { recursive: true });
  writeFileSync("tests/visual/differences/components.md", `${lines.join("\n")}\n`);
}
console.log(lines.join("\n"));
