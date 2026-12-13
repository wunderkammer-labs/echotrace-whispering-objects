for (const [selector, key] of [["#tokens .table-toolbar", "toolbar"], ["#tokens .page-footer", "page-footer"], ["#tokens .field", "find-field"]]) {
  document.querySelector(selector).dataset.compare = key;
}
