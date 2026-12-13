for (const [selector, key] of [["#tokens .table-toolbar", "toolbar"], ["#tokens .page-footer", "page-footer"], ["#tokens .field", "find-field"], ["#tokens .filter-chips", "chips"], ["#tokens .table-hint", "hint"]]) {
  document.querySelector(selector).dataset.compare = key;
}
