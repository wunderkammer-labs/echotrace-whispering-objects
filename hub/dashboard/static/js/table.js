const PAGE_SIZE = 10;

const state = {
  sort: null,
  direction: "asc",
  page: 0,
  find: "",
  chip: 0,
};

const config = JSON.parse(
  document.getElementById("table-config").textContent,
);

function matchesFind(row) {
  const needle = state.find.trim().toLowerCase();
  if (!needle) return true;
  return row.cells.some((cell) =>
    String(cell.t ?? "").toLowerCase().includes(needle),
  );
}

function matchesChip(row) {
  if (state.chip === 0) return true;
  return row.chips.includes(state.chip);
}

function filteredRows() {
  return config.rows.filter((row) => matchesFind(row));
}

function sortedRows(rows) {
  if (state.sort === null) return rows;
  const index = state.sort;
  const sign = state.direction === "asc" ? 1 : -1;
  return [...rows].sort((a, b) => {
    const av = a.sort[index];
    const bv = b.sort[index];
    const delta =
      typeof av === "number" && typeof bv === "number"
        ? av - bv
        : String(av).localeCompare(String(bv));
    return sign * delta;
  });
}

function chipCounts() {
  const searched = filteredRows();
  const counts = config.chips.map(() => 0);
  for (const row of searched) {
    counts[0] += 1;
    for (const chip of row.chips) counts[chip] += 1;
  }
  return counts;
}

function renderHead() {
  const head = document.querySelector("#table thead tr");
  head.replaceChildren();
  config.columns.forEach((column, index) => {
    const th = document.createElement("th");
    th.scope = "col";
    th.className = "ts-live-th";
    const button = document.createElement("button");
    button.type = "button";
    button.className = "ts-live-th-label";
    button.textContent = column.label;
    if (column.sortable) {
      button.addEventListener("click", () => {
        if (state.sort === index) {
          state.direction = state.direction === "asc" ? "desc" : "asc";
        } else {
          state.sort = index;
          state.direction = "asc";
        }
        state.page = 0;
        render();
      });
      if (state.sort === index) {
        th.setAttribute(
          "aria-sort",
          state.direction === "asc" ? "ascending" : "descending",
        );
        const arrow = document.createElement("span");
        arrow.className = `ts-arrow ts-arrow-${state.direction}`;
        arrow.style.setProperty("--icon", `url("/static/icons/chevron-down.svg")`);
        arrow.setAttribute("aria-hidden", "true");
        button.append(arrow);
        button.classList.add("is-sorted");
      }
    } else {
      button.disabled = true;
    }
    th.append(button);
    head.append(th);
  });
}

function renderBody(rows) {
  const body = document.querySelector("#table tbody");
  body.replaceChildren();
  const start = state.page * PAGE_SIZE;
  for (const row of rows.slice(start, start + PAGE_SIZE)) {
    const tr = document.createElement("tr");
    row.cells.forEach((cell, index) => {
      const td = document.createElement("td");
      if (cell.dash) {
        const dash = document.createElement("span");
        dash.className = "ts-dash";
        dash.textContent = "–";
        td.append(dash);
      } else {
        td.textContent = cell.t;
        if (cell.sub) {
          const sub = document.createElement("span");
          sub.className = "ts-td-sub";
          sub.textContent = cell.sub;
          td.append(sub);
        }
      }
      if (index === 0) td.className = "ts-td-key";
      tr.append(td);
    });
    body.append(tr);
  }
}

function renderFooter(total) {
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const first = total === 0 ? 0 : state.page * PAGE_SIZE + 1;
  const last = Math.min(total, (state.page + 1) * PAGE_SIZE);
  document.querySelector("[data-table-showing]").textContent =
    total === 0
      ? "Showing 0 of 0"
      : `Showing ${first}–${last} of ${total}`;
  const previous = document.querySelector("[data-table-previous]");
  const next = document.querySelector("[data-table-next]");
  previous.disabled = state.page === 0;
  next.disabled = state.page >= pages - 1;
}

function renderChips() {
  const counts = chipCounts();
  const holder = document.querySelector("[data-table-chips]");
  holder.replaceChildren();
  config.chips.forEach((chip, index) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `ts-chip${state.chip === index ? " is-selected" : ""}`;
    if (state.chip === index) button.setAttribute("aria-pressed", "true");
    const label = document.createElement("span");
    label.className = "ts-chip-label";
    label.textContent = chip;
    const count = document.createElement("span");
    count.className = "ts-chip-count";
    count.textContent = counts[index];
    button.append(label, count);
    button.addEventListener("click", () => {
      state.chip = index;
      state.page = 0;
      render();
    });
    holder.append(button);
  });
}

function render() {
  const rows = sortedRows(filteredRows().filter(matchesChip));
  const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  if (state.page >= pages) state.page = pages - 1;
  renderHead();
  renderBody(rows);
  renderFooter(rows.length);
  renderChips();
}

document.querySelector("[data-table-find]").addEventListener("input", (event) => {
  state.find = event.target.value;
  state.page = 0;
  render();
});

document.querySelector("[data-table-previous]").addEventListener("click", () => {
  state.page -= 1;
  render();
});

document.querySelector("[data-table-next]").addEventListener("click", () => {
  state.page += 1;
  render();
});

render();