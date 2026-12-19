const PAGE_SIZE = 10;

function sortValue(row, column) {
  const cell = row.cells[column];
  return cell.dataset.sort ?? cell.textContent.trim();
}

function compare(a, b) {
  return a.localeCompare(b, undefined, { numeric: true, sensitivity: "base" });
}

function setUp(table) {
  const body = table.querySelector("tbody");
  const rows = [...body.rows];
  const headers = [...table.querySelectorAll("thead th")];
  const find = table.querySelector("[data-table-find]");
  const chips = [...table.querySelectorAll(".filter-chip")];
  const empty = table.querySelector(".table-empty");
  const range = table.querySelector(".page-footer-range");
  const [previous, next] = table.querySelectorAll(".page-footer .button");
  const paged = table.hasAttribute("data-paged");
  const state = { column: null, descending: false, chip: chips[0]?.dataset.chip ?? "all", page: 0 };

  const query = () => (find?.value ?? "").trim().toLowerCase();
  const found = (row) => (row.dataset.find ?? row.textContent).toLowerCase().includes(query());
  const inChip = (row, chip) => chip === "all" || (row.dataset.chips ?? "").split(" ").includes(chip);

  function ordered() {
    if (state.column === null) return rows;
    const sign = state.descending ? -1 : 1;
    return [...rows].sort((a, b) => sign * compare(sortValue(a, state.column), sortValue(b, state.column)));
  }

  function keepFocus(active) {
    if (!table.contains(active)) return;
    if (active.disabled) {
      const other = active === previous ? next : previous;
      if (!other.disabled) other.focus();
    } else if (active !== document.activeElement && !active.closest("[hidden]")) {
      active.focus({ preventScroll: true });
    }
  }

  function render() {
    const active = document.activeElement;
    const order = ordered();
    const matching = order.filter((row) => found(row) && inChip(row, state.chip));
    const pages = Math.max(1, Math.ceil(matching.length / PAGE_SIZE));
    state.page = Math.min(state.page, pages - 1);
    const first = paged ? state.page * PAGE_SIZE : 0;
    const shown = new Set(paged ? matching.slice(first, first + PAGE_SIZE) : matching);
    body.append(...order);
    for (const row of rows) row.hidden = !shown.has(row);
    empty.hidden = matching.length > 0;
    for (const chip of chips) {
      const key = chip.dataset.chip;
      chip.setAttribute("aria-pressed", String(key === state.chip));
      chip.querySelector(".filter-chip-count").textContent = rows.filter((row) => found(row) && inChip(row, key)).length;
    }
    headers.forEach((header, column) => {
      if (column === state.column) header.setAttribute("aria-sort", state.descending ? "descending" : "ascending");
      else header.removeAttribute("aria-sort");
    });
    if (range) {
      range.textContent = matching.length
        ? matching.length === 1
          ? "Showing 1 of 1"
          : `Showing ${first + 1}–${first + shown.size} of ${matching.length}`
        : "Showing 0 of 0";
      previous.disabled = state.page === 0;
      next.disabled = state.page >= pages - 1;
    }
    keepFocus(active);
    table.dataset.ready = "";
  }

  function restart(change) {
    change();
    state.page = 0;
    render();
  }

  headers.forEach((header, column) => {
    header.querySelector("button")?.addEventListener("click", () =>
      restart(() => {
        state.descending = state.column === column && !state.descending;
        state.column = column;
      }),
    );
  });
  find?.addEventListener("input", () => restart(() => {}));
  for (const chip of chips) chip.addEventListener("click", () => restart(() => (state.chip = chip.dataset.chip)));
  previous?.addEventListener("click", () => {
    state.page -= 1;
    render();
  });
  next?.addEventListener("click", () => {
    state.page += 1;
    render();
  });
  render();
}

function hintWhenWide(table) {
  const scroll = table.querySelector(".table-scroll");
  const hint = table.querySelector(".table-hint");
  const observer = new ResizeObserver(() => {
    hint.hidden = scroll.scrollWidth <= scroll.clientWidth;
  });
  observer.observe(scroll);
  observer.observe(scroll.firstElementChild);
}

for (const table of document.querySelectorAll("[data-table]")) {
  setUp(table);
  hintWhenWide(table);
}
