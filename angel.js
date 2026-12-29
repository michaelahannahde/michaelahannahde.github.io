/**
 * The ASCII angel: turning in the right margin on wide screens, still in the
 * footer on narrow ones (the stylesheet decides which, see styles.css).
 *
 * Fills the decorative <pre class="angel"> with frames from angel-renderer.js
 * and turns the statue one full rotation from the top of the page to the
 * bottom. Frames are rendered ahead in idle time, a few rows per idle task,
 * and cached only once complete, so scrolling only looks up whole frames.
 * With prefers-reduced-motion: reduce, or where the stylesheet sets
 * --angel-motion: none for the current layout, the statue shows one still
 * frame and ignores scrolling.
 *
 * Progressive enhancement: without JavaScript the <pre> stays hidden.
 */
import {
  COLS,
  FRAME_COUNT,
  FRONT_ANGLE,
  ROWS,
  SLICE_BUDGET_MS,
} from "./angel-config.js";
import { FRONT_VIEW } from "./angel-front.js";
import { renderAngel, renderAngelRows } from "./angel-renderer.js";

const ANGEL_SELECTOR = ".angel";
const FULL_TURN = 2 * Math.PI;
const REDUCED_MOTION_QUERY = "(prefers-reduced-motion: reduce)";
const DARK_QUERY = "(prefers-color-scheme: dark)";
const LIGHT_TEXT_LUMINANCE = 0.5;
/** Custom property the stylesheet uses to ask for a still frame in a layout. */
const MOTION_PROPERTY = "--angel-motion";
const NO_MOTION = "none";
/**
 * Name of the performance measure around each piece of rendering work. It
 * exists for scripts/check_angel.py, which fails only on long tasks that
 * contain angel work (the check mirrors this name).
 */
const WORK_MEASURE = "angel-work";

/**
 * Frame cache, one array per ramp direction, filled lazily. Frame 0 is the
 * front view, which ships pre-rendered (angel-front.js): the still layouts
 * (footer, reduced motion) show only it and never render anything.
 * @type {{ light: (string|undefined)[], dark: (string|undefined)[] }}
 */
const FRONT_FRAME = Math.round((FRONT_ANGLE / FULL_TURN) * FRAME_COUNT);
const frames = { light: [], dark: [] };
frames.light[FRONT_FRAME] = FRONT_VIEW.light;
frames.dark[FRONT_FRAME] = FRONT_VIEW.dark;

/**
 * True when the page's text colour is light, i.e. light text on a dark page.
 * Read from the computed colour of <body> rather than the theme setting, so it
 * always matches what is on screen, whichever way the theme was chosen. Not
 * the statue's own colour: a layout may draw it faint, which says nothing
 * about the theme.
 * @returns {boolean}
 */
function hasLightText() {
  const channels = getComputedStyle(document.body).color.match(/[\d.]+/g);
  if (!channels || channels.length < 3) {
    return true;
  }
  const [r, g, b] = channels.slice(0, 3).map((value) => Number(value) / 255);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > LIGHT_TEXT_LUMINANCE;
}

/**
 * Returns a frame, rendering and caching it on first use.
 * @param {number} index 0 to FRAME_COUNT - 1
 * @param {boolean} denseIsBright
 * @returns {string}
 */
function getFrame(index, denseIsBright) {
  const cache = denseIsBright ? frames.dark : frames.light;
  if (cache[index] === undefined) {
    cache[index] = renderAngel(frameOptions(index, denseIsBright));
  }
  return cache[index];
}

/**
 * The frame for the current scroll position: one full turn over the page.
 * @returns {number}
 */
function frameForScroll() {
  const scrollable = document.documentElement.scrollHeight - window.innerHeight;
  const progress = scrollable > 0 ? window.scrollY / scrollable : 0;
  return Math.round(progress * FRAME_COUNT) % FRAME_COUNT;
}

/**
 * The cached frame closest to index, searching both ways round the circle.
 * @param {(string|undefined)[]} cache
 * @param {number} index
 * @returns {string|undefined} undefined only when nothing is cached yet
 */
function nearestCachedFrame(cache, index) {
  for (let offset = 0; offset <= FRAME_COUNT / 2; offset += 1) {
    const ahead = cache[(index + offset) % FRAME_COUNT];
    if (ahead !== undefined) {
      return ahead;
    }
    const behind = cache[(index - offset + FRAME_COUNT) % FRAME_COUNT];
    if (behind !== undefined) {
      return behind;
    }
  }
  return undefined;
}

/**
 * The renderer options of one frame.
 * @param {number} index 0 to FRAME_COUNT - 1
 * @param {boolean} denseIsBright
 * @returns {{ angle: number, cols: number, rows: number, denseIsBright: boolean }}
 */
function frameOptions(index, denseIsBright) {
  return {
    angle: (index / FRAME_COUNT) * FULL_TURN,
    cols: COLS,
    rows: ROWS,
    denseIsBright,
  };
}

/**
 * Runs task when the browser is idle. Falls back to setTimeout where
 * requestIdleCallback is missing (Safari); the task then gets the whole
 * slice budget, since there is no deadline to ask.
 * @param {(timeLeft: () => number) => void} task gets a function that returns
 *   the milliseconds it may still use
 */
function whenIdle(task) {
  if (window.requestIdleCallback) {
    window.requestIdleCallback((deadline) => task(() => deadline.timeRemaining()));
  } else {
    setTimeout(() => {
      const start = performance.now();
      task(() => SLICE_BUDGET_MS - (performance.now() - start));
    }, 1);
  }
}

/**
 * Renders the remaining frames of one ramp in idle time. Each idle task
 * renders rows until its time is up, but at most SLICE_BUDGET_MS and at least
 * one row, so no task comes near the 50 ms long-task limit even on slow
 * machines (one whole frame took 50 to 184 ms at half CPU speed). A frame
 * enters the cache only when all its rows are done, so the page never shows
 * half a frame.
 * @param {boolean} denseIsBright
 * @param {() => void} onDone called once every frame of the ramp is cached
 */
function prerenderFrames(denseIsBright, onDone) {
  const cache = denseIsBright ? frames.dark : frames.light;
  let index = 0;
  let lines = [];
  const renderSlice = (timeLeft) => {
    const start = performance.now();
    const stopAt = start + Math.min(SLICE_BUDGET_MS, timeLeft());
    do {
      while (lines.length === 0 && index < FRAME_COUNT && cache[index] !== undefined) {
        index += 1;
      }
      if (index >= FRAME_COUNT) {
        performance.measure(WORK_MEASURE, { start });
        onDone();
        return;
      }
      lines.push(
        ...renderAngelRows({
          ...frameOptions(index, denseIsBright),
          firstRow: lines.length,
          endRow: lines.length + 1,
        }),
      );
      if (lines.length === ROWS) {
        cache[index] = lines.join("\n");
        lines = [];
      }
    } while (performance.now() < stopAt);
    performance.measure(WORK_MEASURE, { start });
    whenIdle(renderSlice);
  };
  whenIdle(renderSlice);
}

/**
 * False while CSS hides the angel (print), so no frames are rendered for
 * nobody. Fixed elements have no offsetParent, so the check uses
 * their boxes instead.
 * @param {HTMLElement} element
 * @returns {boolean}
 */
function isShown(element) {
  return element.getClientRects().length > 0;
}

/**
 * True when the stylesheet asks for a still frame in the current layout.
 * @param {HTMLElement} element
 * @returns {boolean}
 */
function wantsStill(element) {
  return (
    getComputedStyle(element).getPropertyValue(MOTION_PROPERTY).trim() ===
    NO_MOTION
  );
}

function initAngel() {
  const angel = document.querySelector(ANGEL_SELECTOR);
  if (!angel) {
    return;
  }
  const reducedMotion = window.matchMedia(REDUCED_MOTION_QUERY);
  const prerendering = { light: false, dark: false };
  let pending = false;

  /**
   * Scrolling never renders on the spot: every ramp starts with the shipped
   * front view, so draw shows the nearest cached frame while the idle
   * pre-render fills the rest. The getFrame fallbacks only run if that cache
   * entry were ever missing.
   */
  const draw = () => {
    pending = false;
    if (!isShown(angel)) {
      return;
    }
    const start = performance.now();
    showFrame();
    performance.measure(WORK_MEASURE, { start });
  };
  const showFrame = () => {
    const denseIsBright = hasLightText();
    if (reducedMotion.matches || wantsStill(angel)) {
      angel.textContent = getFrame(FRONT_FRAME, denseIsBright);
      return;
    }
    const ramp = denseIsBright ? "dark" : "light";
    const index = frameForScroll();
    angel.textContent =
      nearestCachedFrame(frames[ramp], index) ?? getFrame(index, denseIsBright);
    if (!prerendering[ramp]) {
      prerendering[ramp] = true;
      // Redraw at the end: a stopped scroll may still show a nearby frame.
      prerenderFrames(denseIsBright, requestDraw);
    }
  };
  const requestDraw = () => {
    if (!pending) {
      pending = true;
      window.requestAnimationFrame(draw);
    }
  };

  angel.hidden = false;
  // Not during page load: the first draw forces style and layout, which would
  // join the parser's task and could make it a long task.
  whenIdle(draw);

  window.addEventListener("scroll", requestDraw, { passive: true });
  window.addEventListener("resize", requestDraw);
  reducedMotion.addEventListener("change", requestDraw);
  window.matchMedia(DARK_QUERY).addEventListener("change", requestDraw);
  // The theme button changes data-theme on <html>; the ramp must follow it.
  new MutationObserver(requestDraw).observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["data-theme"],
  });
}

initAngel();
