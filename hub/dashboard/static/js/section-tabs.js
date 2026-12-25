function sectionOf(tab) {
  return document.getElementById(tab.hash.slice(1));
}

function atPageEnd() {
  return window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 1;
}

function watch(row) {
  const tabs = [...row.querySelectorAll(".tab")];
  let chosen = null;

  function mark(current) {
    for (const tab of tabs) {
      if (tab === current) tab.setAttribute("aria-current", "true");
      else tab.removeAttribute("aria-current");
    }
  }

  function reached(section) {
    const covered = parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0;
    const line = covered + parseFloat(getComputedStyle(section).scrollMarginTop) + 1;
    return section.getBoundingClientRect().top <= line;
  }

  function inView() {
    return tabs.filter((tab) => reached(sectionOf(tab))).at(-1) ?? tabs[0];
  }

  function follow() {
    const natural = inView();
    const chosenShown = chosen && sectionOf(chosen).getBoundingClientRect().top < window.innerHeight;
    if (atPageEnd() && chosenShown) {
      mark(chosen);
      return;
    }
    chosen = null;
    mark(natural);
  }

  for (const tab of tabs) {
    tab.addEventListener("click", () => {
      chosen = tab;
      mark(tab);
    });
  }
  let pending = false;
  window.addEventListener(
    "scroll",
    () => {
      if (pending) return;
      pending = true;
      requestAnimationFrame(() => {
        pending = false;
        follow();
      });
    },
    { passive: true },
  );
  follow();
}

for (const row of document.querySelectorAll(".section-tabs[data-jump]")) watch(row);
