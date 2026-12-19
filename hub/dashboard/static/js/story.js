const add = document.querySelector("[data-story-add]");
if (add) {
  const trigger = add.querySelector("[data-story-add-button]");
  const menu = add.querySelector(".story-add-menu");
  const close = () => {
    menu.hidden = true;
    trigger.setAttribute("aria-expanded", "false");
  };
  trigger.addEventListener("click", () => {
    menu.hidden = !menu.hidden;
    trigger.setAttribute("aria-expanded", String(!menu.hidden));
  });
  document.addEventListener("click", (event) => {
    if (!add.contains(event.target)) close();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !menu.hidden) {
      close();
      trigger.focus();
    }
  });
}

const renameInput = document.querySelector("[data-rename-input]");
if (renameInput) {
  const field = renameInput.closest("[data-rename-field]");
  const helper = field.querySelector("[data-rename-helper]");
  const warningIcon = helper.querySelector("[data-rename-warning-icon]");
  const errorIcon = helper.querySelector("[data-rename-error-icon]");
  const text = helper.querySelector("[data-rename-helper-text]");
  const save = renameInput.closest("form").querySelector('[value="confirm"]');
  const original = renameInput.dataset.original ?? "";
  const refresh = () => {
    const value = renameInput.value.trim();
    const empty = value === "";
    const changed = !empty && value !== original;
    save.disabled = empty || !changed;
    field.classList.toggle("field-error", empty);
    field.classList.toggle("field-warning", changed);
    renameInput.setAttribute("aria-invalid", String(empty));
    helper.hidden = empty || changed ? false : true;
    errorIcon.hidden = !empty;
    warningIcon.hidden = empty;
    text.textContent = empty
      ? "Enter a name for the story."
      : "Printed cards still show the old name until you print new ones.";
  };
  renameInput.addEventListener("input", refresh);
  refresh();
}
const orderList = document.querySelector("[data-story-order-list]");
if (orderList) {
  const rows = () => Array.from(orderList.querySelectorAll("[data-story-order-row]"));
  const savedOrder = rows();
  const dialog = orderList.closest("dialog");
  const status = dialog.querySelector("[data-story-order-status]");
  const slot = dialog.querySelector("[data-story-order-slot]");
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const label = (row) => row.querySelector(".story-cell-title").textContent.trim();
  const refresh = () => {
    const all = rows();
    all.forEach((row, index) => {
      row.querySelector("[data-story-order-number]").textContent = String(index + 1);
      row.querySelector('[data-story-order-move="up"]').disabled = index === 0;
      row.querySelector('[data-story-order-move="down"]').disabled = index === all.length - 1;
    });
  };
  const announce = (row) => {
    status.textContent = `${label(row)}, position ${rows().indexOf(row) + 1} of ${savedOrder.length}.`;
  };
  const reposition = (row, target, step, isDragging = false) => {
    const previous = new Map(rows().map((item) => [item, item.getBoundingClientRect().top]));
    target.insertAdjacentElement(step < 0 ? "beforebegin" : "afterend", row);
    refresh();
    announce(row);
    if (reducedMotion.matches) return;
    for (const item of rows()) {
      if (isDragging && item === row) continue;
      const offset = previous.get(item) - item.getBoundingClientRect().top;
      if (offset) item.animate(
        [{ transform: `translateY(${offset}px)` }, { transform: "translateY(0)" }],
        { duration: 200, easing: "ease-out" },
      );
    }
  };
  const move = (row, step) => {
    const target = step < 0 ? row.previousElementSibling : row.nextElementSibling;
    if (!target) return;
    const button = row.querySelector(`[data-story-order-move="${step < 0 ? "up" : "down"}"]`);
    reposition(row, target, step);
    const other = row.querySelector(`[data-story-order-move="${step < 0 ? "down" : "up"}"]`);
    (button.disabled ? other : button).focus();
  };
  orderList.addEventListener("click", (event) => {
    const button = event.target.closest("[data-story-order-move]");
    if (!button) return;
    move(button.closest("[data-story-order-row]"), button.dataset.storyOrderMove === "up" ? -1 : 1);
  });
  let drag = null;
  orderList.addEventListener("pointerdown", (event) => {
    const grip = event.target.closest(".story-order-grip");
    if (!grip || event.button !== 0) return;
    const row = grip.closest("[data-story-order-row]");
    drag = { row, pointer: event.pointerId, startY: event.clientY };
    orderList.setPointerCapture(event.pointerId);
    row.dataset.storyOrderDrag = "";
    slot.style.top = `${row.offsetTop}px`;
    slot.style.height = `${row.offsetHeight}px`;
    slot.hidden = false;
  });
  orderList.addEventListener("pointermove", (event) => {
    if (drag?.pointer !== event.pointerId) return;
    const row = drag.row;
    const offset = event.clientY - drag.startY;
    row.style.transform = `translateY(${offset}px)`;
    const all = rows();
    const index = all.indexOf(row);
    const step = Math.sign(offset);
    const candidates = step > 0 ? all.slice(index + 1) : all.slice(0, index).reverse();
    const reached = candidates.filter((candidate) => {
      const box = candidate.getBoundingClientRect();
      return step * (event.clientY - box.top - box.height / 2) > 0;
    });
    const target = reached.at(-1);
    if (target) {
      const before = row.offsetTop;
      reposition(row, target, step, true);
      drag.startY += row.offsetTop - before;
      slot.style.top = `${row.offsetTop}px`;
      row.style.transform = `translateY(${event.clientY - drag.startY}px)`;
    }
  });
  const endDrag = () => {
    if (!drag) return;
    drag.row.style.transform = "";
    delete drag.row.dataset.storyOrderDrag;
    slot.hidden = true;
    drag = null;
    refresh();
  };
  orderList.addEventListener("pointerup", endDrag);
  orderList.addEventListener("pointercancel", endDrag);
  orderList.addEventListener("lostpointercapture", endDrag);
  dialog.addEventListener("close", () => {
    endDrag();
    orderList.append(...savedOrder);
    refresh();
    status.textContent = "";
  });
  refresh();
}

document.querySelectorAll("[data-earlier-link]").forEach((link) => {
  link.addEventListener("click", async (event) => {
    event.preventDefault();
    if (link.dataset.busy) return;
    link.dataset.busy = "1";
    link.setAttribute("aria-disabled", "true");
    const label = link.textContent;
    const status = document.createElement("span");
    status.setAttribute("role", "status");
    status.textContent = "Preparing…";
    link.replaceChildren(status);
    try {
      const response = await fetch(link.href, { cache: "no-store" });
      if (!response.ok || response.redirected || response.headers.get("Content-Type") !== link.dataset.type) {
        throw new Error("download failed");
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = link.download;
      document.body.append(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      const kind = link.href.endsWith("/pdf") ? "PDF report" : "CSV data";
      document.dispatchEvent(
        new CustomEvent("toast", { detail: { message: `${kind} downloaded.` } })
      );
    } catch {
      document.dispatchEvent(
        new CustomEvent("toast", {
          detail: { message: "The download didn't finish. Try again.", tone: "error" },
        })
      );
    } finally {
      delete link.dataset.busy;
      link.removeAttribute("aria-disabled");
      link.textContent = label;
    }
  });
});

const startNameInput = document.querySelector("[data-start-name-input]");
if (startNameInput) {
  const spans = document.querySelectorAll("[data-new-name]");
  const refresh = () => {
    const value = startNameInput.value.trim();
    spans.forEach((span) => {
      span.textContent = value || "NEW STORY NAME";
    });
  };
  startNameInput.addEventListener("input", refresh);
  refresh();
}

const retirementStatus = document.querySelector("[data-retirement-status]");
if (retirementStatus) {
  const statusUrl = retirementStatus.dataset.retirementStatus;
  let pollTimer;
  let polling = false;
  const check = async () => {
    if (document.hidden || polling) return;
    polling = true;
    try {
      const response = await fetch(statusUrl, {
        headers: { Accept: "application/json" },
        cache: "no-store",
      });
      if (!response.ok || response.redirected || !(await response.json()).pending) {
        window.location.replace(statusUrl);
        return;
      }
    } catch {
      window.location.replace(statusUrl);
      return;
    } finally {
      polling = false;
    }
    pollTimer = window.setTimeout(check, 750);
  };
  document.addEventListener("visibilitychange", () => {
    window.clearTimeout(pollTimer);
    if (!document.hidden) check();
  });
  pollTimer = window.setTimeout(check, 750);
}
