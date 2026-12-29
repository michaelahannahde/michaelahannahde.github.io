/**
 * Display preference for the micha_web portfolio: the colour theme.
 *
 * The page works without this script: it then follows the visitor's system
 * theme through CSS light-dark(). This script only adds a button to change
 * that and remembers the choice in localStorage.
 *
 * A classic script, not an ES module, on purpose: module scripts are always
 * deferred, but the stored theme must be set on <html> before the body renders,
 * or the visitor sees a flash of the other theme. The button is wired once
 * the DOM is ready.
 */
(() => {
  "use strict";

  const THEME_STORAGE_KEY = "micha-web-theme";
  const THEME_LIGHT = "light";
  const THEME_DARK = "dark";
  const DARK_QUERY = "(prefers-color-scheme: dark)";
  const THEME_TOGGLE_SELECTOR = ".theme-toggle";
  const THEME_LABEL_SELECTOR = ".theme-toggle__label";
  // Left behind by the scanline overlay removed on 2026-12-29 (T-8); nothing
  // reads it any more. These are the intended "crt" hits in a repo-wide grep.
  // The cleanup can be removed once visitors from before that removal are
  // unlikely.
  const LEGACY_CRT_STORAGE_KEY = "micha-web-crt";

  const root = document.documentElement;

  /**
   * Reads a saved preference.
   * @param {string} key localStorage key
   * @param {string[]} allowed the only values accepted; anything else is ignored
   * @returns {string|null} the saved value, or null when none is saved, the
   *   value is not allowed, or storage is blocked (private mode).
   */
  function readPreference(key, allowed) {
    try {
      const value = localStorage.getItem(key);
      return allowed.includes(value) ? value : null;
    } catch {
      // Blocked storage is expected in private mode; fall back to the default.
      return null;
    }
  }

  /**
   * Saves a preference. A blocked localStorage only means the choice is not
   * remembered after this page view, so the error is deliberately not surfaced.
   * @param {string} key localStorage key
   * @param {string} value
   */
  function storePreference(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch {
      // Private mode or storage disabled: the choice lasts for this page view only.
    }
  }

  /**
   * Deletes a saved value. Blocked storage leaves nothing to delete, so the
   * error is deliberately not surfaced.
   * @param {string} key localStorage key
   */
  function removePreference(key) {
    try {
      localStorage.removeItem(key);
    } catch {
      // Private mode or storage disabled: nothing was stored.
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
  function renderThemeToggle(button) {
    const label = button.querySelector(THEME_LABEL_SELECTOR);
    if (label) {
      label.textContent =
        currentTheme() === THEME_DARK ? "Light theme" : "Dark theme";
    }
  }

  function initThemeToggle() {
    const button = document.querySelector(THEME_TOGGLE_SELECTOR);
    if (!button) {
      return;
    }
    renderThemeToggle(button);
    button.hidden = false;

    button.addEventListener("click", () => {
      const next = currentTheme() === THEME_DARK ? THEME_LIGHT : THEME_DARK;
      root.dataset.theme = next;
      storePreference(THEME_STORAGE_KEY, next);
      renderThemeToggle(button);
    });

    // Keep the label right when the system theme changes and no choice was made.
    window
      .matchMedia(DARK_QUERY)
      .addEventListener("change", () => renderThemeToggle(button));
  }

  const storedTheme = readPreference(THEME_STORAGE_KEY, [
    THEME_LIGHT,
    THEME_DARK,
  ]);
  if (storedTheme) {
    root.dataset.theme = storedTheme;
  }
  removePreference(LEGACY_CRT_STORAGE_KEY);

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initThemeToggle);
  } else {
    initThemeToggle();
  }
})();
