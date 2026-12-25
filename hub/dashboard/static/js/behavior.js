for (const group of document.querySelectorAll("[data-behavior-group]")) {
  const defaults = JSON.parse(group.dataset.defaults);
  const status = group.querySelector("[data-behavior-status]");
  const reset = group.querySelector("[data-behavior-default]");
  const note = group.querySelector("[data-behavior-note]");
  const keys = Object.keys(defaults).filter((key) => key !== "display");
  const control = (key) => group.querySelector(`[name="${key}"]`);
  const current = (key) => {
    const field = control(key);
    return field.type === "checkbox" ? (field.checked ? "on" : "off") : field.value.trim();
  };
  const changed = () => keys.some((key) => current(key) !== defaults[key]);
  const refresh = () => {
    status.textContent = changed()
      ? `Set for this object (default ${defaults.display}).`
      : "Using the System default.";
    reset.hidden = !changed();
    if (note) note.textContent = note.dataset[current("light") === "on" ? "noteOn" : "noteOff"];
  };
  for (const key of keys) {
    control(key).addEventListener("input", refresh);
    control(key).addEventListener("change", refresh);
  }
  reset.addEventListener("click", () => {
    for (const key of keys) {
      const field = control(key);
      if (field.type === "checkbox") field.checked = defaults[key] === "on";
      else field.value = defaults[key];
      field.dispatchEvent(new Event("input", { bubbles: true }));
      field.dispatchEvent(new Event("change", { bubbles: true }));
    }
    refresh();
  });
}


const behaviorFields = [...document.querySelectorAll("[data-behavior-field]")];

function behaviorErrors(fields) {
  const values = Object.fromEntries(fields.map((field) => [field.name, field.value.trim()]));
  const number = /^(?:[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)$/;
  const errors = {};
  const ranges = {
    notice_m: ["Notice", 1, 10],
    lean_m: ["Lean in", 0.3, 4],
    listen_cm: ["Listen", 10, Infinity],
    volume: ["volume", 0, 100],
  };
  for (const [name, raw] of Object.entries(values)) {
    const [label, low, high] = ranges[name];
    const value = Number(raw);
    if (!Number.isFinite(value) || !(name === "volume" ? /^[+-]?\d+$/.test(raw) : number.test(raw))) {
      errors[name] = `Enter ${label} as a number.`;
    } else if (name === "volume" && (value < low || value > high)) {
      errors[name] = "Volume must be between 0 and 100 per cent.";
    } else if (value < low) {
      errors[name] = `${label} must be at least ${low}.`;
    } else if (value > high) {
      errors[name] = name === "lean_m"
        ? "Lean in can be up to 4 m: the distance sensor can’t see further."
        : `${label} must be between ${low} and ${high}.`;
    }
  }
  if (!errors.lean_m && !errors.notice_m &&
      Math.round(Number(values.lean_m) * 1000) >= Math.round(Number(values.notice_m) * 1000)) {
    errors.lean_m = "Lean in has to be closer than Notice.";
  }
  if (!errors.listen_cm && !errors.lean_m &&
      Math.round(Number(values.listen_cm) * 10) >= Math.round(Number(values.lean_m) * 1000)) {
    errors.listen_cm = "Listen has to be closer than Lean in.";
  }
  return errors;
}

if (behaviorFields.length) {
  const fields = behaviorFields.map((wrapper) => wrapper.querySelector("input"));
  const show = (item, error) => {
    const wrapper = item.closest("[data-behavior-field]");
    const line = wrapper.querySelector("[data-behavior-error]");
    line.querySelector("span:last-child").textContent = error;
    line.hidden = !error;
    wrapper.classList.toggle("field-error", Boolean(error));
    item.setAttribute("aria-invalid", Boolean(error));
  };
  const visited = new Set(fields.filter((field) => field.getAttribute("aria-invalid") === "true"));
  for (const field of fields) {
    field.addEventListener("blur", () => {
      visited.add(field);
      const errors = behaviorErrors(fields);
      for (const item of visited) show(item, errors[item.name] || "");
    });
    field.form.addEventListener("reset", () => {
      visited.delete(field);
      show(field, "");
    });
  }
}
