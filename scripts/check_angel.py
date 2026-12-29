#!/usr/bin/env python3
"""Browser checks for the ASCII angel statue (angel.js, angel-renderer.js).

Why this exists: the renderer has Node unit tests, but whether the statue
shows only where it should, turns with scrolling, follows the theme and
costs nothing when hidden can only be seen in a real browser.

Prerequisite (dev only, never shipped with the site): Playwright for Python
and a local Google Chrome.
    pip install playwright

The script serves the site itself on 127.0.0.1 and checks:
  - 1440 px: visible, fixed, aria-hidden, ignores the pointer, no overlap
    with the content, no horizontal overflow; the frame changes with scroll
    and a full scroll gives a full turn
  - theme switch: same silhouette, different characters (the ramp flips)
  - 1280 px and 320 px: hidden and nothing rendered
  - reduced motion: one still frame
  - without requestIdleCallback: the setTimeout fallback still renders
  - everywhere: no long tasks after load, no CSP violations, no console errors

Usage:
    python3 scripts/check_angel.py

Exit code 0 when every check passes, 1 otherwise. Results go to stdout with
print(): this is a command-line report, not application logging.
"""

from __future__ import annotations

import functools
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    from playwright.sync_api import Browser, Page, sync_playwright
except ImportError:
    sys.exit("check_angel.py needs Playwright for Python: pip install playwright (and Google Chrome)")

SITE_ROOT = Path(__file__).resolve().parent.parent
HOST = "127.0.0.1"
VIEWPORT_HEIGHT = 900
SHOWN_WIDTH = 1440
HIDDEN_WIDTHS = (1280, 320)
EXPECTED_ROWS = 52
SETTLE_MS = 300
SCROLL_SETTLE_MS = 120
PRERENDER_WAIT_MS = 2500
SCROLL_STEPS = 40
ANGEL = "document.querySelector('.angel')"
ANGEL_TEXT = f"{ANGEL}.textContent"
ANGEL_VISIBLE = f"{ANGEL}.getClientRects().length > 0"
PAGE_WIDTH = "document.documentElement.scrollWidth"
FIRST_FRAME_DRAWN = f"{ANGEL_TEXT} !== ''"
FIRST_FRAME_POLLS = 50
POLL_INTERVAL_MS = 50
# Collects long tasks and CSP violations from the first moment of the page.
OBSERVERS = """
window.__longtasks = [];
new PerformanceObserver((list) => {
  for (const entry of list.getEntries()) window.__longtasks.push([Math.round(entry.startTime), Math.round(entry.duration)]);
}).observe({ type: "longtask", buffered: true });
window.__csp = [];
document.addEventListener("securitypolicyviolation", (e) => window.__csp.push(e.violatedDirective));
"""


class Report:
    """Collects pass/fail lines and the final exit code."""

    def __init__(self) -> None:
        self.failures = 0

    def check(self, name: str, passed: bool, detail: object = "") -> None:
        """Print one check result and count it when it fails."""
        if not passed:
            self.failures += 1
        print(f"{'PASS' if passed else 'FAIL'}  {name}  {detail}".rstrip())


def silhouette(frame: str) -> list[list[bool]]:
    """Return which character cells are drawn, ignoring which character."""
    return [[char != " " for char in line] for line in frame.splitlines()]


def changed_cells(first: str, second: str) -> int:
    """Count character cells that differ between two frames of equal shape."""
    return sum(a != b for a, b in zip(first, second) if a != "\n")


def start_server() -> ThreadingHTTPServer:
    """Serve SITE_ROOT on a free local port in a background thread."""
    handler = functools.partial(QuietHandler, directory=str(SITE_ROOT))
    server = ThreadingHTTPServer((HOST, 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class QuietHandler(SimpleHTTPRequestHandler):
    """Static file handler that does not print a line per request."""

    def log_message(self, *_args: object) -> None:
        """Drop request logs so the report stays readable."""


def scroll_to(page: Page, fraction: float) -> None:
    """Scroll to a fraction of the page's scroll height and let it settle."""
    page.evaluate(
        f"window.scrollTo(0, (document.documentElement.scrollHeight - innerHeight) * {fraction})"
    )
    page.wait_for_timeout(SCROLL_SETTLE_MS)


def open_page(browser: Browser, url: str, options: dict[str, object]) -> tuple[Page, list[str]]:
    """Open the site with the given viewport width and media settings.

    options: width (int), and optionally scheme, motion, init (extra script).
    Returns the page and a list that fills with console and page errors.
    """
    page = browser.new_page(
        viewport={"width": options["width"], "height": VIEWPORT_HEIGHT},
        color_scheme=options.get("scheme", "dark"),
        reduced_motion=options.get("motion", "no-preference"),
    )
    errors: list[str] = []
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.add_init_script(OBSERVERS + str(options.get("init", "")))
    page.goto(url)
    return page, errors


def wait_for_first_frame(page: Page) -> str:
    """Wait until angel.js has drawn its first frame (in idle time) and return it.

    Polls with page.evaluate: page.wait_for_function evaluates a string inside
    the page, which the site's CSP (no 'unsafe-eval') rightly blocks.
    """
    for _ in range(FIRST_FRAME_POLLS):
        if page.evaluate(FIRST_FRAME_DRAWN):
            return page.evaluate(ANGEL_TEXT)
        page.wait_for_timeout(POLL_INTERVAL_MS)
    return ""


def check_quiet(report: Report, page: Page, errors: list[str], label: str) -> None:
    """Check that the page had no long tasks, CSP violations or errors."""
    # Long tasks that start before the load event also occur with angel.js
    # blocked (measured 2026-12-29), so they are reported, not failed: the
    # angel draws nothing until the browser is idle.
    long_tasks = page.evaluate("window.__longtasks")
    load_end = page.evaluate("Math.round(performance.getEntriesByType('navigation')[0].loadEventEnd)")
    after_load = [task for task in long_tasks if task[0] >= load_end]
    during_load = [task for task in long_tasks if task[0] < load_end]
    report.check(f"{label}: no long tasks after load", after_load == [], f"[start ms, duration ms] {after_load}")
    if during_load:
        print(f"INFO  {label}: long tasks during page load {during_load}, load ended {load_end} ms")
    report.check(f"{label}: no CSP violations", page.evaluate("window.__csp") == [], page.evaluate("window.__csp"))
    report.check(f"{label}: no errors", errors == [], errors)


def check_shown(report: Report, browser: Browser, url: str) -> None:
    """At 1440 px: placement, rotation with scroll, full turn, theme switch."""
    page, errors = open_page(browser, url, {"width": SHOWN_WIDTH})
    scroll_to(page, 0.3)  # straight after load, before the frame cache is full
    page.wait_for_timeout(PRERENDER_WAIT_MS)
    scroll_to(page, 0)
    top = page.evaluate(ANGEL_TEXT)
    for step in range(1, SCROLL_STEPS + 1):
        scroll_to(page, step / SCROLL_STEPS)
    page.wait_for_timeout(SETTLE_MS)
    bottom = page.evaluate(ANGEL_TEXT)
    scroll_to(page, 0.5)
    page.wait_for_timeout(SETTLE_MS)
    middle = page.evaluate(ANGEL_TEXT)

    report.check("1440: visible", page.evaluate(ANGEL_VISIBLE))
    report.check("1440: full frame", len(top.splitlines()) == EXPECTED_ROWS, len(top.splitlines()))
    report.check("1440: frame turns with scroll", top != middle)
    report.check("1440: full scroll is a full turn", bottom == top)
    angel = page.evaluate(f"{ANGEL}.getBoundingClientRect().toJSON()")
    content = page.evaluate("document.querySelector('.page').getBoundingClientRect().toJSON()")
    report.check("1440: no overlap with content", angel["left"] >= content["right"], (angel["left"], content["right"]))
    traits = page.evaluate(
        f"(() => {{ const el = {ANGEL}; const s = getComputedStyle(el);"
        " return [s.position, s.pointerEvents, el.getAttribute('aria-hidden')]; })()"
    )
    report.check("1440: fixed, no pointer, aria-hidden", traits == ["fixed", "none", "true"], traits)
    report.check("1440: no horizontal overflow", page.evaluate(PAGE_WIDTH) == SHOWN_WIDTH)

    # The header is not sticky: a real click would scroll it into view and
    # change the angle, so compare at the top and click through the DOM.
    scroll_to(page, 0)
    page.wait_for_timeout(SETTLE_MS)
    before = page.evaluate(ANGEL_TEXT)
    page.evaluate("document.querySelector('.theme-toggle').click()")
    page.wait_for_timeout(SETTLE_MS)
    after = page.evaluate(ANGEL_TEXT)
    report.check("theme switch: same silhouette", silhouette(before) == silhouette(after))
    report.check("theme switch: ramp flips", changed_cells(before, after) > 0, f"{changed_cells(before, after)} cells changed")
    check_quiet(report, page, errors, "1440")
    page.close()


def check_hidden(report: Report, browser: Browser, url: str) -> None:
    """Below 1440 px: hidden, nothing rendered, no overflow."""
    for width in HIDDEN_WIDTHS:
        page, errors = open_page(browser, url, {"width": width})
        scroll_to(page, 0.5)
        page.wait_for_timeout(SETTLE_MS)
        report.check(f"{width}: hidden", not page.evaluate(ANGEL_VISIBLE))
        report.check(f"{width}: nothing rendered", page.evaluate(ANGEL_TEXT) == "")
        report.check(f"{width}: no horizontal overflow", page.evaluate(PAGE_WIDTH) == width)
        check_quiet(report, page, errors, str(width))
        page.close()


def check_reduced_motion(report: Report, browser: Browser, url: str) -> None:
    """Reduced motion: one still frame that ignores scrolling."""
    page, errors = open_page(browser, url, {"width": SHOWN_WIDTH, "motion": "reduce"})
    first = wait_for_first_frame(page)
    report.check("reduced motion: still frame drawn", first != "")
    scroll_to(page, 0.6)
    page.wait_for_timeout(SETTLE_MS)
    report.check("reduced motion: unchanged on scroll", page.evaluate(ANGEL_TEXT) == first)
    check_quiet(report, page, errors, "reduced motion")
    page.close()


def check_idle_fallback(report: Report, browser: Browser, url: str) -> None:
    """Without requestIdleCallback the setTimeout fallback still renders."""
    page, errors = open_page(browser, url, {"width": SHOWN_WIDTH, "init": "delete window.requestIdleCallback;"})
    first = wait_for_first_frame(page)
    page.wait_for_timeout(PRERENDER_WAIT_MS)
    scroll_to(page, 0.5)
    page.wait_for_timeout(SETTLE_MS)
    report.check("no requestIdleCallback: frame turns", page.evaluate(ANGEL_TEXT) != first)
    check_quiet(report, page, errors, "no requestIdleCallback")
    page.close()


def main() -> int:
    """Run every check against a local server and return the exit code."""
    server = start_server()
    url = f"http://{HOST}:{server.server_address[1]}/"
    report = Report()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome")
            check_shown(report, browser, url)
            check_hidden(report, browser, url)
            check_reduced_motion(report, browser, url)
            check_idle_fallback(report, browser, url)
            browser.close()
    finally:
        server.shutdown()
    print(f"\n{report.failures} failed")
    return 1 if report.failures else 0


if __name__ == "__main__":
    sys.exit(main())
