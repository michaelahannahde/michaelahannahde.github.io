/**
 * Display preferences for the micha_web portfolio: theme and CRT effect.
 *
 * The page works without this script: it then follows the visitor's system
 * theme through CSS light-dark() and shows the CRT effect. This script only
 * adds two buttons to change that and remembers the choices in localStorage.
 *
 * A classic script, not an ES module, on purpose: module scripts are always
 * deferred, but stored choices must be set on <html> before the body renders,
 * or the visitor sees a flash of the other state. The buttons are wired once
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

  const CRT_STORAGE_KEY = "micha-web-crt";
  const CRT_ON = "on";
  const CRT_OFF = "off";
  const CRT_TOGGLE_SELECTOR = ".crt-toggle";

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

  /**
   * Shows whether the CRT effect is on. The button keeps its fixed label
   * ("CRT effect"), so the state goes into aria-pressed instead of the text;
   * the CSS draws [x] or [ ] from that attribute.
   * @param {HTMLButtonElement} button
   */
  function renderCrtToggle(button) {
    button.setAttribute("aria-pressed", String(root.dataset.crt !== CRT_OFF));
  }

  function initCrtToggle() {
    const button = document.querySelector(CRT_TOGGLE_SELECTOR);
    if (!button) {
      return;
    }
    renderCrtToggle(button);
    button.hidden = false;

    button.addEventListener("click", () => {
      const next = root.dataset.crt === CRT_OFF ? CRT_ON : CRT_OFF;
      root.dataset.crt = next;
      storePreference(CRT_STORAGE_KEY, next);
      renderCrtToggle(button);
    });
  }

  function initToggles() {
    initThemeToggle();
    initCrtToggle();
  }

  const storedTheme = readPreference(THEME_STORAGE_KEY, [
    THEME_LIGHT,
    THEME_DARK,
  ]);
  if (storedTheme) {
    root.dataset.theme = storedTheme;
  }

  const storedCrt = readPreference(CRT_STORAGE_KEY, [CRT_ON, CRT_OFF]);
  if (storedCrt) {
    root.dataset.crt = storedCrt;
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initToggles);
  } else {
    initToggles();
  }
})();
