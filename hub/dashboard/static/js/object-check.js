export function toast(message, tone) {
  document.dispatchEvent(new CustomEvent("toast", { detail: { message, tone } }));
}

export async function objectCheck(path, action, csrf) {
  const start = await fetch(`${path}/${action}`, {
    method: "POST",
    body: new URLSearchParams({ csrf }),
    signal: AbortSignal.timeout(10000),
  });
  const started = await start.json();
  if (!start.ok) throw new Error(started.error || "The object check couldn’t finish. Please try again.");
  const query = new URLSearchParams({ request: started.request });
  for (let attempt = 0; attempt < 18; attempt += 1) {
    await new Promise((resolve) => setTimeout(resolve, 1000));
    const status = await fetch(`${path}/test-status?${query}`, { signal: AbortSignal.timeout(3000) });
    if (!status.ok) break;
    const result = await status.json();
    if (result.state !== "testing") return result;
  }
  throw new Error("The object check couldn’t finish. Please try again.");
}
