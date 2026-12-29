/**
 * Theme toggle for the micha_web portfolio.
 *
 * The page works without this script: it then follows the visitor's system
 * theme through CSS light-dark(). This script only adds a button to override
 * that choice and remembers it in localStorage.
 *
 * A classic script, not an ES module, on purpose: module scripts are always
 * deferred, but the stored theme must be set on <html> before the body
 * renders, or a visitor who chose a theme sees a flash of the other one.
 * The button is wired once the DOM is ready.
 */
(() => {
  "use strict";

  const STORAGE_KEY = "micha-web-theme";
  const THEME_LIGHT = "light";
  const THEME_DARK = "dark";
  const DARK_QUERY = "(prefers-color-scheme: dark)";
  const TOGGLE_SELECTOR = ".theme-toggle";
  const LABEL_SELECTOR = ".theme-toggle__label";
  const root = document.documentElement;

  /**
   * Reads the saved theme.
   * @returns {"light"|"dark"|null} the saved theme, or null when none is saved
   *   or storage is blocked (private mode, disabled cookies).
   */
  function readStoredTheme() {
    try {
      const value = localStorage.getItem(STORAGE_KEY);
      return value === THEME_LIGHT || value === THEME_DARK ? value : null;
    } catch {
      // Blocked storage is expected in private mode; fall back to the system theme.
      return null;
    }
  }

  /**
   * Saves the theme. A blocked localStorage only means the choice is not
   * remembered after this page view, so the error is deliberately not surfaced.
   * @param {"light"|"dark"} theme
   */
  function storeTheme(theme) {
    try {
      localStorage.setItem(STORAGE_KEY, theme);
    } catch {
      // Private mode or storage disabled: the choice lasts for this page view only.
    }
  }

  /**
   * The theme currently shown: the explicit choice, else the system preference.
   * @returns {"light"|"dark"}
   */
  function currentTheme() {
    const chosen = root.dataset.theme;
    if (chosen === THEME_LIGHT || chosen === THEME_DARK) {
      return chosen;
    }
    return window.matchMedia(DARK_QUERY).matches ? THEME_DARK : THEME_LIGHT;
  }

  /**
   * Sets the button text to the action it performs, e.g. "Light theme" while
   * the dark theme is shown. The visible text is the accessible name.
   * @param {HTMLButtonElement} button
   */
  function renderToggle(button) {
    const label = button.querySelector(LABEL_SELECTOR);
    if (label) {
      label.textContent =
        currentTheme() === THEME_DARK ? "Light theme" : "Dark theme";
    }
  }

  function initToggle() {
    const button = document.querySelector(TOGGLE_SELECTOR);
    if (!button) {
      return;
    }
    renderToggle(button);
    button.hidden = false;

    button.addEventListener("click", () => {
      const next = currentTheme() === THEME_DARK ? THEME_LIGHT : THEME_DARK;
      root.dataset.theme = next;
      storeTheme(next);
      renderToggle(button);
    });

    // Keep the label right when the system theme changes and no choice was made.
    window
      .matchMedia(DARK_QUERY)
      .addEventListener("change", () => renderToggle(button));
  }

  const storedTheme = readStoredTheme();
  if (storedTheme) {
    root.dataset.theme = storedTheme;
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initToggle);
  } else {
    initToggle();
  }
})();
