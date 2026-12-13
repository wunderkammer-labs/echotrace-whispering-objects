import { spawn } from "node:child_process";
import { mkdirSync, readFileSync, rmSync } from "node:fs";
import { join } from "node:path";

import { PNG } from "pngjs";

export const TOLERANCE = 8;
export const SESSION_COOKIE = {
  name: "echotrace_staff_session",
  value: "session-1",
  domain: "127.0.0.1",
  path: "/",
};

const RUN_ROOT = "/tmp/et-visual";

export function readManifest() {
  return JSON.parse(readFileSync("tests/visual/reference/manifest.json", "utf8"));
}

export function boardFrom(manifest, id) {
  const board = manifest.boards.find((item) => item.id === id);
  if (!board) throw new Error(`Missing reference board ${id}`);
  return board;
}

export function readReference(board) {
  return PNG.sync.read(readFileSync(join("tests/visual/reference", board.file)));
}

async function answers(port) {
  try {
    await fetch(`http://127.0.0.1:${port}/`);
    return true;
  } catch {
    return false;
  }
}

export async function startServer({ port, scenario, theme }) {
  if (await answers(port)) throw new Error(`Port ${port} is already in use`);
  const root = join(RUN_ROOT, `${scenario}-${theme}-${port}`);
  rmSync(root, { recursive: true, force: true });
  mkdirSync(root, { recursive: true });
  const child = spawn(
    join(process.cwd(), ".venv/bin/python"),
    [
      "scripts/staff_demo_server.py",
      "--root", root,
      "--port", String(port),
      "--scenario", scenario,
      "--theme", theme,
    ],
    { env: { ...process.env, PYTHONPATH: "." }, stdio: "ignore" },
  );
  const exited = new Promise((resolve) => child.once("exit", resolve));
  const deadline = Date.now() + 15000;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) break;
    if (await answers(port)) {
      return async () => {
        child.kill();
        await exited;
      };
    }
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  child.kill();
  throw new Error(`The demo server did not start for ${scenario} ${theme}`);
}

export function differs(reference, refAt, capture, capAt) {
  return Math.max(
    Math.abs(reference.data[refAt] - capture.data[capAt]),
    Math.abs(reference.data[refAt + 1] - capture.data[capAt + 1]),
    Math.abs(reference.data[refAt + 2] - capture.data[capAt + 2]),
  ) > TOLERANCE;
}

export function countDifferences(reference, capture, box) {
  let pixels = 0;
  for (let y = box.y; y < box.y + box.height; y += 1) {
    for (let x = box.x; x < box.x + box.width; x += 1) {
      const at = (y * reference.width + x) * 4;
      if (differs(reference, at, capture, at)) pixels += 1;
    }
  }
  return pixels;
}
