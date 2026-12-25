(() => {
  const KEY = "echotrace-problems";
  const LIMIT = 50;
  const DETAIL_LIMIT = 8000;
  const SEND_EVERY_MS = 2000;
  const RETRY_LIMIT_MS = 60000;
  const PATH = "/api/browser-problems";
  const send = window.fetch.bind(window);
  let sending = false;
  let wait = SEND_EVERY_MS;

  function saved() {
    try {
      const rows = JSON.parse(sessionStorage.getItem(KEY) || "[]");
      return Array.isArray(rows) ? rows : [];
    } catch {
      return [];
    }
  }

  function keep(rows) {
    try {
      sessionStorage.setItem(KEY, JSON.stringify(rows));
    } catch {
      sessionStorage.removeItem(KEY);
    }
  }

  function note(event, detail) {
    const rows = saved();
    const text = String(detail || "No details").slice(0, DETAIL_LIMIT);
    const page = `${location.pathname}${location.search}`.slice(0, 2000);
    const same = rows.find((row) => row.event === event && row.detail === text && row.page === page);
    if (same) same.count += 1;
    else if (rows.length < LIMIT) rows.push({ event, detail: text, page, at_ms: Date.now(), count: 1 });
    keep(rows);
  }

  function described(error) {
    if (!(error instanceof Error)) return String(error);
    const heading = `${error.name}: ${error.message}`;
    return error.stack?.includes(error.message) ? error.stack : `${heading}\n${error.stack || ""}`;
  }

  window.addEventListener("error", (event) => {
    if (event.target instanceof Element) {
      note("file_not_loaded", event.target.src || event.target.href || event.target.tagName);
    } else {
      note("script_error", event.error ? described(event.error) : `${event.message} (${event.filename}:${event.lineno})`);
    }
  }, true);

  window.addEventListener("unhandledrejection", (event) => {
    if (event.reason?.name !== "AbortError") note("promise_error", described(event.reason));
  });

  window.fetch = async (...request) => {
    try {
      return await send(...request);
    } catch (error) {
      if (error?.name !== "AbortError") {
        const target = request[0]?.url || String(request[0]);
        const method = request[1]?.method || request[0]?.method || "GET";
        note("hub_not_reached", `${method} ${target}\n${error?.name}: ${error?.message}`);
      }
      throw error;
    }
  };

  function remove(sent) {
    keep(saved().flatMap((row) => {
      const before = sent.find((item) => item.event === row.event && item.detail === row.detail && item.page === row.page);
      const left = row.count - (before?.count || 0);
      return left > 0 ? [{ ...row, count: left }] : [];
    }));
  }

  async function deliver() {
    const rows = saved();
    const csrf = document.querySelector('input[name="csrf"]')?.value;
    if (sending || !rows.length || !csrf) return;
    sending = true;
    try {
      const response = await send(PATH, {
        method: "POST", body: new URLSearchParams({ csrf, problems: JSON.stringify(rows) }),
        signal: AbortSignal.timeout(10000),
      });
      if (response.ok || response.status === 400) remove(rows);
      wait = response.ok ? SEND_EVERY_MS : Math.min(wait * 2, RETRY_LIMIT_MS);
    } catch {
      wait = Math.min(wait * 2, RETRY_LIMIT_MS);
    } finally {
      sending = false;
    }
  }

  function repeat() {
    setTimeout(() => deliver().finally(repeat), wait);
  }

  repeat();
})();
