(() => {
  const root = document.querySelector(".visitor-mystery");
  if (!root) return;
  const feedUrl = root.dataset.feedUrl;
  const wifi = root.dataset.wifi || "museum Wi-Fi";
  const views = {
    closed: root.querySelector('[data-view="closed"]'),
    waiting: root.querySelector('[data-view="waiting"]'),
    placed: root.querySelector('[data-view="placed"]'),
  };
  const textContainer = root.querySelector("[data-mystery-text]");
  const band = root.querySelector("[data-mystery-band]");
  const bandText = root.querySelector("[data-mystery-band-text]");
  const bandDot = root.querySelector("[data-mystery-band-dot]");
  if (!feedUrl || !views.waiting || !views.closed || !views.placed || !textContainer || !band || !bandText) return;

  const tokenOutText = "Your token is out. You can keep reading; this page changes when a token is placed again.";
  const reconnectText = `Reconnecting to the exhibit. Check you’re on the museum’s Wi-Fi, ${wifi}.`;
  const state = {
    displayed: root.dataset.state === "placed",
    placed: null,
    view: root.dataset.state || "waiting",
    visible: !document.hidden,
    stopped: false,
    inFlight: false,
    attempts: 0,
    timer: 0,
    controller: null,
  };

  function setView(name) {
    state.view = name;
    for (const [key, element] of Object.entries(views)) {
      if (element) element.hidden = key !== name;
    }
  }

  function setBand(text, showDot) {
    const visible = Boolean(text);
    band.hidden = !visible;
    root.classList.toggle("has-band", visible);
    bandText.textContent = text || "";
    if (bandDot) bandDot.hidden = !showDot;
  }

  function setLanguage(language) {
    if (!language) return;
    root.lang = language.tag || "und";
    root.dir = language.direction === "rtl" ? "rtl" : "ltr";
  }

  function paragraphs(text) {
    return String(text)
      .replace(/\r\n?/g, "\n")
      .trim()
      .split(/\n[ \t]*\n/)
      .filter(Boolean);
  }

  function renderText(kind, text) {
    textContainer.replaceChildren();
    const values = paragraphs(text);
    values.forEach((value, index) => {
      const paragraph = document.createElement("p");
      paragraph.textContent = value;
      paragraph.className = kind === "conclusion" && index === 0 ? "visitor-lead" : "visitor-body";
      textContainer.append(paragraph);
    });
  }

  function renderPlaced(snapshot) {
    setLanguage(snapshot.language);
    renderText(snapshot.kind, snapshot.text);
    setView("placed");
    setBand("", false);
    root.dataset.state = "placed";
    state.placed = snapshot;
    state.displayed = true;
  }

  function renderClosed() {
    setView("closed");
    setBand("", false);
    root.lang = "en";
    root.dir = "ltr";
    root.dataset.state = "closed";
    state.placed = null;
    state.displayed = false;
  }

  function renderWaiting() {
    if (state.displayed) {
      setView("placed");
      setBand(tokenOutText, false);
      root.dataset.state = "waiting";
      return;
    }
    setView("waiting");
    setBand("", false);
    root.dataset.state = "waiting";
  }

  function apply(snapshot) {
    if (!snapshot || typeof snapshot !== "object") return;
    if (snapshot.state === "closed") {
      renderClosed();
      return;
    }
    if (snapshot.state === "waiting") {
      renderWaiting();
      return;
    }
    if (snapshot.state === "placed" && typeof snapshot.text === "string") {
      renderPlaced(snapshot);
    }
  }

  function showReconnect() {
    if (state.view === "closed") {
      setBand(reconnectText, false);
    } else if (state.displayed) {
      setView("placed");
      setBand(reconnectText, false);
    } else {
      setView("waiting");
      setBand(reconnectText, false);
    }
    root.dataset.state = "reconnecting";
  }

  function schedule(delay) {
    clearTimeout(state.timer);
    if (!state.visible || state.stopped) return;
    state.timer = window.setTimeout(poll, delay);
  }

  async function poll() {
    if (!state.visible || state.stopped || state.inFlight) return;
    state.inFlight = true;
    const controller = new AbortController();
    state.controller = controller;
    const timeout = window.setTimeout(() => controller.abort(), 4000);
    try {
      const response = await fetch(feedUrl, {
        signal: controller.signal,
        cache: "no-store",
        headers: { Accept: "application/json" },
      });
      if (response.status === 404) {
        state.inFlight = false;
        state.controller = null;
        state.stopped = true;
        window.location.reload();
        return;
      }
      if (!response.ok) throw new Error(`Feed returned ${response.status}`);
      const snapshot = await response.json();
      if (state.stopped) {
        state.inFlight = false;
        state.controller = null;
        return;
      }
      state.attempts = 0;
      apply(snapshot);
      state.inFlight = false;
      state.controller = null;
      schedule(1000 + Math.floor(Math.random() * 200));
    } catch {
      state.inFlight = false;
      state.controller = null;
      if (state.stopped || controller.signal.aborted && !state.visible) return;
      showReconnect();
      const delays = [1000, 2000, 4000, 5000];
      const base = delays[Math.min(state.attempts, delays.length - 1)];
      state.attempts += 1;
      const wait = Math.min(5000, Math.round(base * (0.85 + Math.random() * 0.3)));
      schedule(wait);
    } finally {
      window.clearTimeout(timeout);
    }
  }

  document.addEventListener("visibilitychange", () => {
    state.visible = !document.hidden;
    if (!state.visible) {
      window.clearTimeout(state.timer);
      state.timer = 0;
    } else if (!state.inFlight) {
      poll();
    }
  });

  window.addEventListener("pagehide", () => {
    state.stopped = true;
    window.clearTimeout(state.timer);
    state.controller?.abort();
  });

  poll();
})();
