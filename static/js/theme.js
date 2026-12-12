// Run before the stylesheets so Bootstrap and native controls start in the same mode.
(() => {
  "use strict";
  const root = document.documentElement;
  const key = "flexc.theme";
  const system = window.matchMedia?.("(prefers-color-scheme: dark)");
  let choice;
  let button;
  let tooltip;

  function readChoice() {
    try {
      const stored = localStorage.getItem(key);
      choice = stored === "dark" || stored === "light" ? stored : null;
    } catch { /* Private browsing may disallow storage. Keep the in-page choice. */ }
  }

  function apply() {
    const mode = choice || (system?.matches ? "dark" : "light");
    const changed = root.dataset.bsTheme !== mode;
    root.dataset.bsTheme = mode;
    if (!button) return;

    const dark = mode === "dark";
    const label = dark ? "Switch to Light Mode" : "Switch to Dark Mode";
    button.querySelector("i").className = "bi fs-5 " + (dark ? "bi-sun" : "bi-moon");
    button.setAttribute("aria-label", label);
    if (tooltip) tooltip.hide();
    else button.title = label;
    if (changed) document.dispatchEvent(new Event("flexc:themechange"));
  }

  readChoice();
  apply();
  document.addEventListener("DOMContentLoaded", () => {
    button = document.querySelector("[data-theme-toggle]");
    if (!button) return;
    if (window.bootstrap?.Tooltip) {
      tooltip = new bootstrap.Tooltip(button, {
        placement: "bottom", title: () => button.getAttribute("aria-label")
      });
    }
    apply();
    button.addEventListener("click", () => {
      choice = root.dataset.bsTheme === "dark" ? "light" : "dark";
      apply();
      try { localStorage.setItem(key, choice); } catch { /* Use this page's choice. */ }
    });
  });

  system?.addEventListener?.("change", () => { if (!choice) apply(); });
  function restore() { readChoice(); apply(); }
  window.addEventListener("storage", event => {
    if (event.key === key || event.key === null) restore();
  });
  window.addEventListener("pageshow", event => { if (event.persisted) restore(); });
})();
