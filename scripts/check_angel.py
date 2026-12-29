#!/usr/bin/env python3
"""Browser checks for the ASCII angel statue (angel.js, angel-renderer.js).

Why this exists: the renderer has Node unit tests, but where the statue
shows, whether it turns with scrolling, follows the theme and stays out of
the reader's way can only be seen in a real browser.

Prerequisite (dev only, never shipped with the site): Playwright for Python
and a local Google Chrome.
    pip install playwright

The script serves the site itself on 127.0.0.1 and checks:
  - margin layout (1920, 1440, 1280 and 1200 px, both themes):
    fixed, behind the content,
    aria-hidden, ignores the pointer, no overlap with the content, fits the
    window height, no horizontal overflow, actually visible (pixels change
    without it); at 1440 the frame turns with scroll and a full scroll gives
    a full turn
  - angel size: at 1920 x 900 the font reaches its cap; in a short window
    (1920 x 600) the window height limits it and the frame still fits
  - theme switch: same silhouette, different characters (the ramp flips)
  - footer layout (1199, 768, 390 and 320 px; 390 also light): in the
    footer, one still front view that ignores scrolling, visible, no
    overflow, theme switch flips the ramp; phone widths run with the CPU
    slowed down to phone speed
  - an angel enlarged by a browser minimum font size stays behind the cards
  - printed pages: the angel is hidden
  - reduced motion: one still frame
  - without requestIdleCallback: the setTimeout fallback still renders
  - a laptop at half speed (1440, CPU slowed 2x): every frame read while the
    pre-render runs is whole, and the angel's work causes no long tasks
  - everywhere: no long tasks after load that contain angel work (others are
    printed as INFO), no CSP violations, no console errors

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

from png_diff import changed_pixels

SITE_ROOT = Path(__file__).resolve().parent.parent
HOST = "127.0.0.1"
VIEWPORT_HEIGHT = 900
MARGIN_WIDTHS = (1920, 1440, 1280, 1200)
WIDE_WIDTH = MARGIN_WIDTHS[0]
SHOWN_WIDTH = 1440  # the turn and theme checks run at a common laptop width
SHORT_VIEWPORT_HEIGHT = 600
FOOTER_WIDTHS = (1199, 768, 390, 320)
PHONE_WIDTHS = (390, 320)
PHONE_CPU_SLOWDOWN = 4  # a mid-range phone is roughly four times slower
SLOW_LAPTOP_CPU_SLOWDOWN = 2  # an older laptop; one whole frame took 50-184 ms here
SLOW_PRERENDER_WAIT_MS = 8000  # the idle pre-render takes longer at half speed
ENLARGED_FONT = "12px"  # a common browser minimum font size
# Compared area starts this far inside the card: its rounded corners let the page
# background (and so the angel) show through, by design.
CARD_EDGE_PX = 12
EXPECTED_ROWS = 52
SETTLE_MS = 300
SCROLL_SETTLE_MS = 120
PRERENDER_WAIT_MS = 2500
SCROLL_STEPS = 40
ANGEL = "document.querySelector('.angel')"
ANGEL_TEXT = f"{ANGEL}.textContent"
ANGEL_BOX = f"{ANGEL}.getBoundingClientRect().toJSON()"
CONTENT_BOX = "document.querySelector('.page').getBoundingClientRect().toJSON()"
PAGE_WIDTH = "document.documentElement.scrollWidth"
FIRST_FRAME_DRAWN = f"{ANGEL_TEXT} !== ''"
FIRST_FRAME_POLLS = 50
POLL_INTERVAL_MS = 50
# Name of the performance measure angel.js puts around its work; mirrors
# WORK_MEASURE in angel.js.
WORK_MEASURE = "angel-work"
ANGEL_WORK = f"performance.getEntriesByName('{WORK_MEASURE}').map(e => [e.startTime, e.duration])"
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
    """Scroll to a fraction of the page's scroll height and let it settle.

    Instant, not the page's smooth scrolling, so measurements and screenshots
    never catch the page mid-scroll.
    """
    page.evaluate(
        "window.scrollTo({ top: (document.documentElement.scrollHeight - innerHeight)"
        f" * {fraction}, behavior: 'instant' }})"
    )
    page.wait_for_timeout(SCROLL_SETTLE_MS)


def open_page(browser: Browser, url: str, options: dict[str, object]) -> tuple[Page, list[str]]:
    """Open the site with the given viewport width and media settings.

    options: width (int), and optionally height (int, default
    VIEWPORT_HEIGHT), scheme, motion, init (extra script), slowdown (CPU
    throttling rate, 1 = full speed).
    Returns the page and a list that fills with console and page errors.
    """
    page = browser.new_page(
        viewport={"width": options["width"], "height": options.get("height", VIEWPORT_HEIGHT)},
        color_scheme=options.get("scheme", "dark"),
        reduced_motion=options.get("motion", "no-preference"),
    )
    slowdown = options.get("slowdown", 1)
    if slowdown != 1:
        page.context.new_cdp_session(page).send("Emulation.setCPUThrottlingRate", {"rate": slowdown})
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


def angel_shows(page: Page) -> bool:
    """True when hiding the angel changes the pixels inside its box.

    Proves the angel is painted where people can see it, not covered by a
    background at z-index -1.
    """
    box = page.evaluate(ANGEL_BOX)
    clip = {"x": box["x"], "y": box["y"], "width": box["width"], "height": box["height"]}
    with_angel = page.screenshot(clip=clip)
    page.evaluate(f"{ANGEL}.style.visibility = 'hidden'")
    without_angel = page.screenshot(clip=clip)
    page.evaluate(f"{ANGEL}.style.visibility = ''")
    return changed_pixels(with_angel, without_angel) > 0


def check_quiet(report: Report, page: Page, errors: list[str], label: str) -> None:
    """Check that the angel caused no long tasks, and no CSP violations or errors.

    A long task after load fails only when it overlaps angel work (the
    WORK_MEASURE entries angel.js records). Every other long task is printed
    as an INFO line. Why: measured on 2026-12-30, long tasks at 320 px with
    the CPU slowed 4x appeared with angel.js running and with it blocked
    alike, and contained no angel work (that layout renders nothing), so
    failing on them blamed the angel for browser work. Long tasks before the
    load event are reported only: they occur with angel.js blocked
    (2026-12-29), and the angel does nothing until the browser is idle.
    """
    long_tasks = page.evaluate("window.__longtasks")
    work = page.evaluate(ANGEL_WORK)
    # Proves WORK_MEASURE still matches angel.js: with no entries, the long-task
    # check below would pass without checking anything. Every caller shows the
    # angel, and each draw records a measure.
    report.check(f"{label}: angel work is measured", work != [], f"{len(work)} entries")
    load_end = page.evaluate("Math.round(performance.getEntriesByType('navigation')[0].loadEventEnd)")
    after_load = [task for task in long_tasks if task[0] >= load_end]
    angel_tasks = [task for task in after_load if overlaps_work(task, work)]
    report.check(f"{label}: no long tasks with angel work", angel_tasks == [], f"[start ms, duration ms] {angel_tasks}")
    for task in after_load:
        if task not in angel_tasks:
            print(f"INFO  {label}: long task without angel work at {task[0]} ms, {task[1]} ms long")
    during_load = [task for task in long_tasks if task[0] < load_end]
    if during_load:
        print(f"INFO  {label}: long tasks during page load {during_load}, load ended {load_end} ms")
    report.check(f"{label}: no CSP violations", page.evaluate("window.__csp") == [], page.evaluate("window.__csp"))
    report.check(f"{label}: no errors", errors == [], errors)


def overlaps_work(task: list[int], work: list[list[float]]) -> bool:
    """True when a long task [start, duration] overlaps any angel work entry.

    Long-task times are rounded to whole milliseconds, so the comparison
    allows one millisecond either side.
    """
    task_start, task_end = task[0] - 1, task[0] + task[1] + 1
    return any(start < task_end and start + duration > task_start for start, duration in work)


def check_margin_turns(report: Report, browser: Browser, url: str) -> None:
    """At 1440 px: rotation with scroll, full turn, theme switch."""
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
    report.check("1440: full frame", len(top.splitlines()) == EXPECTED_ROWS, len(top.splitlines()))
    report.check("1440: frame turns with scroll", top != middle)
    report.check("1440: full scroll is a full turn", bottom == top)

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


def check_margin_placement(report: Report, browser: Browser, url: str) -> None:
    """Margin widths, both themes: fixed, behind, visible, beside the content."""
    cases = [(width, scheme) for width in MARGIN_WIDTHS for scheme in ("dark", "light")]
    for width, scheme in cases:
        label = f"{width} {scheme}"
        page, errors = open_page(browser, url, {"width": width, "scheme": scheme})
        wait_for_first_frame(page)
        angel = page.evaluate(ANGEL_BOX)
        content = page.evaluate(CONTENT_BOX)
        traits = page.evaluate(
            f"(() => {{ const el = {ANGEL}; const s = getComputedStyle(el);"
            " return [s.position, s.zIndex, s.pointerEvents, el.getAttribute('aria-hidden')]; })()"
        )
        report.check(f"{label}: fixed, behind, no pointer, aria-hidden", traits == ["fixed", "-1", "none", "true"], traits)
        report.check(f"{label}: no overlap with content", angel["left"] >= content["right"], (round(angel["left"]), round(content["right"])))
        report.check(f"{label}: fits the window height", fits_height(angel, VIEWPORT_HEIGHT), (round(angel["top"]), round(angel["bottom"])))
        report.check(f"{label}: no horizontal overflow", page.evaluate(PAGE_WIDTH) == width)
        # Long tasks first: the screenshots below are the test's own work.
        check_quiet(report, page, errors, label)
        report.check(f"{label}: visible", angel_shows(page), f"font {page.evaluate(f'getComputedStyle({ANGEL}).fontSize')}")
        page.close()


def fits_height(box: dict[str, float], height: int) -> bool:
    """True when the box lies fully inside a window of the given height."""
    return box["top"] >= 0 and box["bottom"] <= height


def angel_font_px(page: Page) -> float:
    """The angel's computed font size in CSS pixels."""
    return float(page.evaluate(f"parseFloat(getComputedStyle({ANGEL}).fontSize)"))


def angel_font_max_px(page: Page) -> float:
    """--angel-font-max from styles.css in CSS pixels, read in the page so the
    check follows the stylesheet instead of a copy of its value."""
    return float(page.evaluate(
        f"parseFloat(getComputedStyle({ANGEL}).getPropertyValue('--angel-font-max'))"
        " * parseFloat(getComputedStyle(document.documentElement).fontSize)"
    ))


def check_size(report: Report, browser: Browser, url: str) -> None:
    """Wide screens get the biggest angel; a short window limits it by height."""
    page, errors = open_page(browser, url, {"width": WIDE_WIDTH})
    wait_for_first_frame(page)
    font, cap = angel_font_px(page), angel_font_max_px(page)
    report.check(f"{WIDE_WIDTH}x{VIEWPORT_HEIGHT}: font at its cap", abs(font - cap) < 0.01, f"{font}px, cap {cap}px")
    check_quiet(report, page, errors, f"{WIDE_WIDTH}x{VIEWPORT_HEIGHT} size")
    page.close()

    label = f"{WIDE_WIDTH}x{SHORT_VIEWPORT_HEIGHT}"
    page, errors = open_page(browser, url, {"width": WIDE_WIDTH, "height": SHORT_VIEWPORT_HEIGHT})
    wait_for_first_frame(page)
    font, cap = angel_font_px(page), angel_font_max_px(page)
    angel = page.evaluate(ANGEL_BOX)
    report.check(f"{label}: height limits the font", font < cap, f"{font}px, cap {cap}px")
    report.check(f"{label}: fits the window height", fits_height(angel, SHORT_VIEWPORT_HEIGHT), (round(angel["top"]), round(angel["bottom"])))
    check_quiet(report, page, errors, label)
    page.close()


def check_footer(report: Report, browser: Browser, url: str) -> None:
    """Narrow widths: one still front view in the footer, visible in both themes."""
    cases = [(width, "dark") for width in FOOTER_WIDTHS] + [(PHONE_WIDTHS[0], "light")]
    for width, scheme in cases:
        slowdown = PHONE_CPU_SLOWDOWN if width in PHONE_WIDTHS else 1
        label = f"{width} {scheme}" + (f" (CPU /{slowdown})" if slowdown != 1 else "")
        page, errors = open_page(browser, url, {"width": width, "scheme": scheme, "slowdown": slowdown})
        first = wait_for_first_frame(page)
        place = page.evaluate(
            f"(() => {{ const el = {ANGEL}; return [Boolean(el.closest('.site-footer')),"
            " getComputedStyle(el).position]; })()"
        )
        report.check(f"{label}: in the footer, in flow", place == [True, "static"], place)
        report.check(f"{label}: frame drawn", len(first.splitlines()) == EXPECTED_ROWS, len(first.splitlines()))
        report.check(f"{label}: front view (left-right symmetric)", silhouette(first) == [row[::-1] for row in silhouette(first)])
        scroll_to(page, 1)
        page.wait_for_timeout(SETTLE_MS)
        report.check(f"{label}: still on scroll", page.evaluate(ANGEL_TEXT) == first)
        report.check(f"{label}: no horizontal overflow", page.evaluate(PAGE_WIDTH) == width)
        check_quiet(report, page, errors, label)  # before the screenshots, as above
        report.check(f"{label}: visible", angel_shows(page), f"font {page.evaluate(f'getComputedStyle({ANGEL}).fontSize')}")
        if width == PHONE_WIDTHS[0]:
            page.evaluate("document.querySelector('.theme-toggle').click()")
            page.wait_for_timeout(SETTLE_MS)
            switched = page.evaluate(ANGEL_TEXT)
            report.check(f"{label}: theme switch keeps the silhouette", silhouette(switched) == silhouette(first))
            report.check(f"{label}: theme switch flips the ramp", changed_cells(first, switched) > 0, f"{changed_cells(first, switched)} cells changed")
        page.close()


def check_enlarged(report: Report, browser: Browser, url: str) -> None:
    """A browser minimum font size enlarges the margin angel: it must stay behind.

    Cards have their own background, so where the enlarged angel overlaps a
    card the card must look exactly the same with and without the angel. The
    right-most card of the first grid is the one nearest the margin.
    """
    page, errors = open_page(browser, url, {"width": MARGIN_WIDTHS[-1]})
    wait_for_first_frame(page)
    page.evaluate(f"{ANGEL}.style.fontSize = '{ENLARGED_FONT}'")
    page.evaluate("document.querySelector('.card-grid .card:last-child').scrollIntoView({ block: 'center', behavior: 'instant' })")
    page.wait_for_timeout(SETTLE_MS)
    overlap = page.evaluate(
        f"(() => {{ const a = {ANGEL}.getBoundingClientRect(); const c = document.querySelector('.card-grid .card:last-child').getBoundingClientRect();"
        f" const inset = {CARD_EDGE_PX};"
        " const x = Math.max(a.left, c.left + inset), y = Math.max(a.top, c.top + inset);"
        " const w = Math.min(a.right, c.right - inset) - x, h = Math.min(a.bottom, c.bottom - inset) - y;"
        " return w > 0 && h > 0 ? { x, y, width: w, height: h } : null; })()"
    )
    # Long tasks first: the screenshots below are the test's own work.
    check_quiet(report, page, errors, "enlarged angel")
    if overlap is None:
        report.check("enlarged angel: overlaps a card to test", False, "no overlap; test setup is wrong")
    else:
        with_angel = page.screenshot(clip=overlap)
        page.evaluate(f"{ANGEL}.style.visibility = 'hidden'")
        without_angel = page.screenshot(clip=overlap)
        changed = changed_pixels(with_angel, without_angel)
        report.check("enlarged angel: stays behind the cards", changed == 0, f"{changed} pixels changed")
    page.close()


def check_print(report: Report, browser: Browser, url: str) -> None:
    """Printed pages never show the angel, at a margin width and a footer width."""
    for width in (SHOWN_WIDTH, PHONE_WIDTHS[0]):
        page, _errors = open_page(browser, url, {"width": width})
        wait_for_first_frame(page)
        page.emulate_media(media="print")
        display = page.evaluate(f"getComputedStyle({ANGEL}).display")
        report.check(f"print at {width}: angel hidden", display == "none", display)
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


def check_slow_laptop(report: Report, browser: Browser, url: str) -> None:
    """At half CPU speed the frames stay whole and the angel's work stays short."""
    label = f"{SHOWN_WIDTH} (CPU /{SLOW_LAPTOP_CPU_SLOWDOWN})"
    page, errors = open_page(browser, url, {"width": SHOWN_WIDTH, "slowdown": SLOW_LAPTOP_CPU_SLOWDOWN})
    first = wait_for_first_frame(page)
    # Read frames while the pre-render is still running: each must be whole.
    row_counts = []
    for step in range(SCROLL_STEPS // 4 + 1):
        scroll_to(page, step / (SCROLL_STEPS // 4))
        row_counts.append(len(page.evaluate(ANGEL_TEXT).splitlines()))
    report.check(f"{label}: every frame read is whole", set(row_counts) == {EXPECTED_ROWS}, row_counts)
    page.wait_for_timeout(SLOW_PRERENDER_WAIT_MS)
    scroll_to(page, 0.5)
    page.wait_for_timeout(SETTLE_MS)
    report.check(f"{label}: frame turns", page.evaluate(ANGEL_TEXT) != first)
    check_quiet(report, page, errors, label)
    page.close()


def main() -> int:
    """Run every check against a local server and return the exit code."""
    server = start_server()
    url = f"http://{HOST}:{server.server_address[1]}/"
    report = Report()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome")
            check_margin_turns(report, browser, url)
            check_margin_placement(report, browser, url)
            check_size(report, browser, url)
            check_footer(report, browser, url)
            check_enlarged(report, browser, url)
            check_print(report, browser, url)
            check_reduced_motion(report, browser, url)
            check_idle_fallback(report, browser, url)
            check_slow_laptop(report, browser, url)
            browser.close()
    finally:
        server.shutdown()
    print(f"\n{report.failures} failed")
    return 1 if report.failures else 0


if __name__ == "__main__":
    sys.exit(main())
