import { createHash } from 'node:crypto';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { chromium } from '@playwright/test';
import { PNG } from 'pngjs';

const manifestPath = 'tests/visual/reference';
const { boards } = JSON.parse(readFileSync(join(manifestPath, 'manifest.json'), 'utf8'));
const board = boards.find(reference => reference.id === 490995);
if (board?.name !== 'Colour' || board?.page !== 'Foundations') {
  throw new Error('Missing the approved Foundations Colour board');
}
const buffer = readFileSync(join(manifestPath, board.file));
if (createHash('sha256').update(buffer).digest('hex') !== board.sha256) {
  throw new Error('The approved Colour export hash has changed');
}
const reference = PNG.sync.read(buffer);
const swatch = { id: 491001, token: '--color-vermilion-50', x: 80, y: 376, size: 32 };
const { x, y, size } = swatch;
if (reference.width !== board.pixelWidth || reference.height !== board.pixelHeight) {
  throw new Error('The Colour reference dimensions have changed');
}
const crop = new PNG({ width: size, height: size });
PNG.bitblt(reference, crop, x, y, size, size, 0, 0);

const started = performance.now();
const browser = await chromium.launch();
const chromiumVersion = browser.version();
let capture;
try {
  const page = await browser.newPage({ viewport: { width: size, height: size }, deviceScaleFactor: 1 });
  const css = readFileSync('hub/dashboard/static/css/design-tokens.css', 'utf8');
  await page.setContent(`<!doctype html><style>${css}
html, body { margin: 0; background: var(${swatch.token}); }
</style>`);
  capture = await page.screenshot();
} finally {
  await browser.close();
}

const actual = PNG.sync.read(capture);
const difference = new PNG({ width: size, height: size });
let mismatchedPixels = 0;
for (let i = 0; i < crop.data.length; i += 4) {
  const matches = crop.data.subarray(i, i + 4).equals(actual.data.subarray(i, i + 4));
  if (!matches) mismatchedPixels += 1;
  difference.data.set(matches ? [0, 0, 0, 0] : [255, 0, 0, 255], i);
}
const output = 'build/visual/phase-00';
mkdirSync(output, { recursive: true });
writeFileSync(join(output, 'placeholder.png'), capture);
writeFileSync(join(output, 'reference.png'), PNG.sync.write(crop));
writeFileSync(join(output, 'difference.png'), PNG.sync.write(difference));
const report = {
  board: board.id,
  reference: board.file,
  referenceSha256: board.sha256,
  swatch,
  chromiumVersion,
  mismatchedPixels,
  comparedPixels: size * size,
  milliseconds: Math.round(performance.now() - started),
};
writeFileSync(join(output, 'result.json'), JSON.stringify(report, null, 2) + '\n');
console.log(JSON.stringify(report));
if (mismatchedPixels > 0) process.exitCode = 1;
