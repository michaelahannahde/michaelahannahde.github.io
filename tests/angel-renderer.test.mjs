/**
 * Unit tests for angel-renderer.js and the baked front view. Run with: node --test (on Node 22 a folder argument fails)
 * Uses only Node's built-in test runner, so the project stays dependency-free.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import {
  CHAR_ASPECT,
  COLS,
  FRAME_COUNT,
  FRONT_ANGLE,
  ROWS,
  SLICE_BUDGET_MS,
} from "../angel-config.js";
import { FRONT_VIEW } from "../angel-front.js";
import { renderAngel, renderAngelRows, statueDistance } from "../angel-renderer.js";

const QUARTER_TURN = Math.PI / 2;
const FULL_TURN = 2 * Math.PI;
const TEST_SLICE_ROWS = 5;

function frame(angle, denseIsBright = true) {
  return renderAngel({ angle, cols: COLS, rows: ROWS, denseIsBright });
}

function filledMask(text) {
  return text.split("\n").map((line) => [...line].map((ch) => ch !== " "));
}

test("returns exactly rows lines of cols characters", () => {
  const lines = frame(0).split("\n");

  assert.equal(lines.length, ROWS);
  for (const line of lines) {
    assert.equal(line.length, COLS);
  }
});

test("draws a figure with empty space around it", () => {
  const cells = filledMask(frame(0)).flat();

  const filled = cells.filter(Boolean).length;

  assert.ok(filled > cells.length * 0.15, `only ${filled} cells drawn`);
  assert.ok(
    filled < cells.length * 0.6,
    `${filled} cells drawn, no background`,
  );
  assert.equal(frame(0).split("\n")[0].trim(), "", "top line should be empty");
});

test("is deterministic for the same angle", () => {
  assert.equal(frame(1.234), frame(1.234));
});

test("rotation changes the picture", () => {
  assert.notEqual(frame(0), frame(QUARTER_TURN));
});

test("facing the viewer, the silhouette is left-right symmetric", () => {
  for (const row of filledMask(frame(0))) {
    assert.deepEqual(row, [...row].reverse());
  }
});

test("a full turn returns to the starting silhouette", () => {
  assert.deepEqual(filledMask(frame(FULL_TURN)), filledMask(frame(0)));
});

test("light-on-dark and dark-on-light ramps share the silhouette", () => {
  const lightOnDark = frame(0.7, true);
  const darkOnLight = frame(0.7, false);

  assert.deepEqual(filledMask(lightOnDark), filledMask(darkOnLight));
  assert.notEqual(lightOnDark, darkOnLight);
});

test("distance field is negative inside the statue and positive outside", () => {
  assert.ok(statueDistance(0, 0, 0) < 0, "body centre should be inside");
  assert.ok(statueDistance(0, 0.56, 0) < 0, "head should be inside");
  assert.ok(statueDistance(2, 0, 0) > 0, "far point should be outside");
});

test("joined row slices equal the whole frame, at several angles and both ramps", () => {
  for (const angle of [0, 0.4, QUARTER_TURN, 2.5, 4.1]) {
    for (const denseIsBright of [true, false]) {
      const options = { angle, cols: COLS, rows: ROWS, denseIsBright };
      const sliced = [];
      for (let firstRow = 0; firstRow < ROWS; firstRow += TEST_SLICE_ROWS) {
        sliced.push(
          ...renderAngelRows({
            ...options,
            firstRow,
            endRow: Math.min(ROWS, firstRow + TEST_SLICE_ROWS),
          }),
        );
      }

      assert.equal(
        sliced.join("\n"),
        renderAngel(options),
        `angle ${angle}, denseIsBright ${denseIsBright}`,
      );
    }
  }
});

test("a row slice has one line of cols characters per row", () => {
  const lines = renderAngelRows({
    angle: 1,
    cols: COLS,
    rows: ROWS,
    denseIsBright: true,
    firstRow: 10,
    endRow: 13,
  });

  assert.equal(lines.length, 3);
  for (const line of lines) {
    assert.equal(line.length, COLS);
  }
});

test("one row renders well within the idle slice budget", () => {
  frame(0); // warm up the JIT so the measurements are representative

  for (let row = 0; row < ROWS; row += 1) {
    const start = performance.now();
    renderAngelRows({
      angle: 0.4,
      cols: COLS,
      rows: ROWS,
      denseIsBright: true,
      firstRow: row,
      endRow: row + 1,
    });
    const elapsed = performance.now() - start;

    assert.ok(
      elapsed < SLICE_BUDGET_MS,
      `row ${row} took ${elapsed.toFixed(1)} ms`,
    );
  }
});

test("baked front view matches the renderer (else: node scripts/bake-angel-front.mjs)", () => {
  assert.equal(FRONT_VIEW.dark, frame(FRONT_ANGLE, true));
  assert.equal(FRONT_VIEW.light, frame(FRONT_ANGLE, false));
});

test("front angle is a whole number of frame steps", () => {
  const steps = (FRONT_ANGLE / FULL_TURN) * FRAME_COUNT;
  assert.ok(
    Math.abs(steps - Math.round(steps)) < 1e-9,
    `FRONT_ANGLE is ${steps} frame steps`,
  );
});

test("styles.css frame width matches COLS x CHAR_ASPECT", () => {
  const css = readFileSync(new URL("../styles.css", import.meta.url), "utf8");
  const declared = css.match(/--angel-frame-em:\s*([\d.]+)/);
  assert.ok(declared, "--angel-frame-em not found in styles.css");
  assert.ok(
    Math.abs(Number(declared[1]) - COLS * CHAR_ASPECT) < 1e-9,
    `${declared[1]} != ${COLS * CHAR_ASPECT}`,
  );
});

test("styles.css frame height matches ROWS", () => {
  const css = readFileSync(new URL("../styles.css", import.meta.url), "utf8");
  const declared = css.match(/--angel-frame-rows:\s*(\d+)/);
  assert.ok(declared, "--angel-frame-rows not found in styles.css");
  assert.equal(Number(declared[1]), ROWS);
});
