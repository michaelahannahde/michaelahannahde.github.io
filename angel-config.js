/**
 * Shared numbers of the ASCII angel, used by angel.js, angel-renderer.js, the
 * generator of the baked front view (scripts/bake-angel-front.mjs) and the
 * unit tests, so they always agree. styles.css repeats COLS x CHAR_ASPECT as
 * --angel-frame-em; a unit test checks that it matches.
 */
export const COLS = 44;
export const ROWS = 52;
/** A character cell is about 0.6 times as wide as it is tall (line-height 1). */
export const CHAR_ASPECT = 0.6;
/** Frames per full turn: 5 degrees per frame. */
export const FRAME_COUNT = 72;
/**
 * The front view faces the reader: rotation angle 0. Must be a whole number
 * of frame steps (2 pi / FRAME_COUNT); a unit test checks it.
 */
export const FRONT_ANGLE = 0;
/**
 * Longest stretch, in milliseconds, that angel.js renders in one idle task
 * before yielding. Far below the 50 ms long-task limit, so even a machine
 * several times slower than the one it was measured on stays under it; one
 * row takes well under this (unit-tested).
 */
export const SLICE_BUDGET_MS = 8;
