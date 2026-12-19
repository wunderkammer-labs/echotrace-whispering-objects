export function unsaved(form) {
  for (const control of form.elements) {
    if (control.disabled || !control.name) continue;
    if (control instanceof HTMLSelectElement) {
      for (const option of control.options) {
        if (option.selected !== option.defaultSelected) return true;
      }
    } else if (control.type === "checkbox" || control.type === "radio") {
      if (control.checked !== control.defaultChecked) return true;
    } else if (control.dataset.initial !== undefined) {
      if (control.value !== control.dataset.initial) return true;
    } else if (control.value !== control.defaultValue) {
      return true;
    }
  }
  return false;
}