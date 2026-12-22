for (const root of document.querySelectorAll("[data-completion]")) {
  const total = Number(root.dataset.total);
  const radios = [...root.querySelectorAll('input[name="completion_mode"]')];
  const countField = root.querySelector("[data-completion-count-field]");
  const countInput = root.querySelector("#field-completion_count");
  const countHelp = root.querySelector("[data-completion-count-help]");
  const countError = root.querySelector("[data-completion-count-error]");
  const rows = root.querySelector("[data-completion-rows]");
  const checks = [...root.querySelectorAll('input[name="completion_whisper"]')];
  const foot = root.querySelector("[data-completion-foot]");
  const footError = root.querySelector("[data-completion-foot-error]");
  const refresh = () => {
    const mode = radios.find((radio) => radio.checked).value;
    countField.hidden = mode !== "count";
    rows.classList.toggle("completion-rows-plain", mode !== "set");
    for (const check of checks) check.disabled = mode !== "set";
    countField.classList.remove("field-error");
    countHelp.hidden = false;
    countError.hidden = true;
    footError.hidden = true;
    foot.hidden = false;
    if (mode === "count") {
      const value = Number.parseInt(countInput.value.trim(), 10);
      const valid = Number.isInteger(value) && value >= 1 && value <= total;
      countField.classList.toggle("field-error", !valid);
      countHelp.hidden = valid;
      countError.hidden = valid;
      foot.hidden = true;
      if (valid) foot.textContent = `Any ${value} of these ${total} count.`;
    } else if (mode === "set") {
      const picked = checks.filter((check) => check.checked).length;
      foot.hidden = picked === 0;
      footError.hidden = picked !== 0;
      if (picked > 0) foot.textContent = `${picked} of ${total} chosen. Choose at least one.`;
    } else {
      foot.textContent = total === 1 ? "The one whisper counts." : `All ${total} count.`;
    }
  };
  root.addEventListener("input", refresh);
  root.addEventListener("change", refresh);
  refresh();
}