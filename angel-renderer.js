/**
 * ASCII renderer for the angel statue beside the page (see angel.js).
 *
 * The statue is a small 3D scene described by signed distance functions
 * (pedestal, robe, torso, head, halo, praying arms, two wings). Each character
 * cell sends one orthographic ray into the scene; where it hits, the surface
 * is shaded by a fixed light and the brightness picks a character from a ramp.
 * Rotating the scene and re-rendering makes the statue turn, the way the
 * classic "spinning ASCII donut" works.
 *
 * Pure functions only, no DOM, so it can be tested in Node (tests/).
 *
 * Performance: the distance function runs tens of thousands of times per
 * frame, so it works on plain numbers instead of small arrays, uses the
 * statue's left-right symmetry (one arm and one wing, mirrored with |x|), and
 * precomputes its fixed rotations. Rays that miss the bounding sphere are
 * skipped before marching.
 *
 * Part dimensions are model data in world units, written inline like mesh
 * coordinates rather than as named constants. The distance helpers take
 * positional numbers rather than option objects so the hot path allocates
 * nothing.
 */

import { CHAR_ASPECT } from "./angel-config.js";

/** Characters from empty to densest. Index 0 is used only for misses. */
const RAMP = " .:-=+*#%@";


/** World units visible from the bottom to the top of the picture. */
const VIEW_HEIGHT = 2.3;

const CAMERA_DISTANCE = 2;
const MAX_STEPS = 48;
const HIT_EPSILON = 0.003;
const NORMAL_EPSILON = 0.002;
const AMBIENT_LIGHT = 0.08;

/** >1 darkens the mid-tones, so the shape reads instead of filling with "@". */
const SHADING_GAMMA = 1.6;

/** Every part of the statue lies inside this sphere; rays outside skip it. */
const BOUND_CENTER = [0, -0.1, 0];
const BOUND_RADIUS = 1.0;

/** Light from the upper left and slightly in front; fixed to the viewer. */
const LIGHT_DIRECTION = normalize([-0.8, 0.55, 0.45]);

/* Fixed rotations of the right wing and the halo, mirrored for the left. */
const WING_YAW = 0.35;
const WING_ROLL = -0.5;
const HALO_TILT = 0.3;
const COS_WING_YAW = Math.cos(WING_YAW);
const SIN_WING_YAW = Math.sin(WING_YAW);
const COS_WING_ROLL = Math.cos(WING_ROLL);
const SIN_WING_ROLL = Math.sin(WING_ROLL);
const COS_HALO_TILT = Math.cos(HALO_TILT);
const SIN_HALO_TILT = Math.sin(HALO_TILT);

/**
 * Renders the statue as text.
 * @param {object} options
 * @param {number} options.angle rotation around the vertical axis, in radians
 * @param {number} options.cols characters per line
 * @param {number} options.rows number of lines
 * @param {boolean} options.denseIsBright true when the text is light on a dark
 *   background, so dense characters mean bright; false inverts the ramp so the
 *   statue reads correctly as dark text on a light background.
 * @returns {string} rows lines of exactly cols characters, joined by "\n"
 */
export function renderAngel(options) {
  return renderAngelRows({ ...options, firstRow: 0, endRow: options.rows }).join("\n");
}

/**
 * Renders some rows of the statue, so a caller can spread one frame over
 * several short tasks (angel.js renders in idle-time slices). Joining the
 * slices of all rows gives exactly renderAngel's frame.
 * @param {object} options the options of renderAngel, plus:
 * @param {number} options.firstRow first row to render, from 0 at the top
 * @param {number} options.endRow row after the last one to render
 * @returns {string[]} one line of exactly cols characters per row
 */
export function renderAngelRows({ angle, cols, rows, denseIsBright, firstRow, endRow }) {
  const cellHeight = VIEW_HEIGHT / rows;
  const cellWidth = cellHeight * CHAR_ASPECT;
  const toObject = (v) => rotateY(v, -angle);
  const direction = toObject([0, 0, -1]);
  const light = toObject(LIGHT_DIRECTION);
  const lines = [];

  for (let row = firstRow; row < endRow; row += 1) {
    const y = (rows / 2 - row - 0.5) * cellHeight;
    let line = "";
    for (let col = 0; col < cols; col += 1) {
      const x = (col - cols / 2 + 0.5) * cellWidth;
      const origin = toObject([x, y, CAMERA_DISTANCE]);
      const hit = march(origin, direction);
      line += hit ? shadeCharacter(hit, light, denseIsBright) : RAMP[0];
    }
    lines.push(line);
  }
  return lines;
}

/**
 * Signed distance from a point to the statue's surface (negative inside).
 * Object space: y up, the statue faces +z, its base is near y = -1.
 * @param {number} x
 * @param {number} y
 * @param {number} z
 * @returns {number}
 */
export function statueDistance(x, y, z) {
  const ax = Math.abs(x);

  const pedestal = Math.min(
    box(ax, y + 0.95, z, 0.26, 0.07, 0.2),
    box(ax, y + 0.85, z, 0.2, 0.03, 0.16),
  );

  let figure = cappedCone(x, y + 0.33, z, 0.5, 0.27, 0.13);
  figure = smoothMin(figure, ellipsoid(x, y - 0.28, z, 0.17, 0.16, 0.11), 0.06);
  figure = smoothMin(figure, verticalCapsule(x, y - 0.38, z, 0.12, 0.04), 0.04);
  figure = smoothMin(figure, sphere(x, y - 0.56, z - 0.01, 0.095), 0.04);
  figure = smoothMin(figure, arm(ax, y, z), 0.05);

  const halo = haloRing(x, y, z);

  return Math.min(pedestal, smoothMin(figure, wing(ax, y, z), 0.03), halo);
}

/* Statue parts ----------------------------------------------------------- */

/** Right arm, shoulder to the praying hands in front of the chest. */
function arm(ax, y, z) {
  return capsule(ax, y, z, 0.15, 0.36, 0, 0.02, 0.3, 0.14, 0.042);
}

/** Right wing: a thin ellipsoid behind the shoulder, swept back and out. */
function wing(ax, y, z) {
  const px = ax - 0.21;
  const py = y - 0.42;
  const pz = z + 0.13;
  // Yaw around y, then roll around z.
  const yx = COS_WING_YAW * px + SIN_WING_YAW * pz;
  const yz = -SIN_WING_YAW * px + COS_WING_YAW * pz;
  const rx = COS_WING_ROLL * yx - SIN_WING_ROLL * py;
  const ry = SIN_WING_ROLL * yx + COS_WING_ROLL * py;
  return ellipsoid(rx, ry, yz, 0.11, 0.32, 0.025);
}

/** Halo above the head, tilted slightly towards the viewer. */
function haloRing(x, y, z) {
  const py = y - 0.74;
  const ty = COS_HALO_TILT * py - SIN_HALO_TILT * z;
  const tz = SIN_HALO_TILT * py + COS_HALO_TILT * z;
  return torus(x, ty, tz, 0.11, 0.016);
}

/* Ray marching and shading --------------------------------------------- */

/**
 * Sphere-traces a ray, starting where it enters the bounding sphere.
 * @param {number[]} origin
 * @param {number[]} direction unit vector
 * @returns {number[]|null} the hit point, or null when the ray misses
 */
function march(origin, direction) {
  const toCenter = sub(BOUND_CENTER, origin);
  const along = dot(toCenter, direction);
  const missSquared = dot(toCenter, toCenter) - along * along;
  const radiusSquared = BOUND_RADIUS * BOUND_RADIUS;
  if (missSquared > radiusSquared) {
    return null;
  }
  const halfChord = Math.sqrt(radiusSquared - missSquared);
  const exit = along + halfChord;
  let travelled = along - halfChord;
  for (let step = 0; step < MAX_STEPS && travelled < exit; step += 1) {
    const px = origin[0] + direction[0] * travelled;
    const py = origin[1] + direction[1] * travelled;
    const pz = origin[2] + direction[2] * travelled;
    const distance = statueDistance(px, py, pz);
    if (distance < HIT_EPSILON) {
      return [px, py, pz];
    }
    travelled += distance;
  }
  return null;
}

function shadeCharacter(point, light, denseIsBright) {
  const diffuse = Math.max(0, dot(surfaceNormal(point), light));
  const brightness =
    AMBIENT_LIGHT + (1 - AMBIENT_LIGHT) * diffuse ** SHADING_GAMMA;
  const levels = RAMP.length - 1;
  const level = Math.min(levels, 1 + Math.floor(brightness * levels));
  return RAMP[denseIsBright ? level : levels + 1 - level];
}

/** Surface normal from the distance field's gradient (tetrahedron method). */
function surfaceNormal([x, y, z]) {
  const e = NORMAL_EPSILON;
  const a = statueDistance(x + e, y - e, z - e);
  const b = statueDistance(x - e, y - e, z + e);
  const c = statueDistance(x - e, y + e, z - e);
  const d = statueDistance(x + e, y + e, z + e);
  return normalize([a - b - c + d, -a - b + c + d, -a + b - c + d]);
}

/* Distance functions (after Inigo Quilez's reference formulas) ---------- */

function sphere(x, y, z, radius) {
  return Math.hypot(x, y, z) - radius;
}

function box(x, y, z, hx, hy, hz) {
  const qx = Math.abs(x) - hx;
  const qy = Math.abs(y) - hy;
  const qz = Math.abs(z) - hz;
  const outside = Math.hypot(Math.max(qx, 0), Math.max(qy, 0), Math.max(qz, 0));
  return outside + Math.min(Math.max(qx, qy, qz), 0);
}

function ellipsoid(x, y, z, rx, ry, rz) {
  const k0 = Math.hypot(x / rx, y / ry, z / rz);
  const k1 = Math.hypot(x / (rx * rx), y / (ry * ry), z / (rz * rz));
  return (k0 * (k0 - 1)) / k1;
}

/** Capsule from a = (ax, ay, az) to b = (bx, by, bz). */
function capsule(x, y, z, ax, ay, az, bx, by, bz, radius) {
  const pax = x - ax;
  const pay = y - ay;
  const paz = z - az;
  const bax = bx - ax;
  const bay = by - ay;
  const baz = bz - az;
  const ratio =
    (pax * bax + pay * bay + paz * baz) / (bax * bax + bay * bay + baz * baz);
  const h = Math.min(1, Math.max(0, ratio));
  return Math.hypot(pax - bax * h, pay - bay * h, paz - baz * h) - radius;
}

/** Capsule from the origin straight up to height h. */
function verticalCapsule(x, y, z, h, radius) {
  const clampedY = y - Math.min(h, Math.max(0, y));
  return Math.hypot(x, clampedY, z) - radius;
}

/** Torus lying in the xz plane. */
function torus(x, y, z, majorRadius, minorRadius) {
  return Math.hypot(Math.hypot(x, z) - majorRadius, y) - minorRadius;
}

/** Cone along y, centred at the origin, height 2h, radius r1 below, r2 above. */
function cappedCone(x, y, z, h, r1, r2) {
  const qx = Math.hypot(x, z);
  const k2x = r2 - r1;
  const k2y = 2 * h;
  const cax = qx - Math.min(qx, y < 0 ? r1 : r2);
  const cay = Math.abs(y) - h;
  const t = Math.min(
    1,
    Math.max(0, ((r2 - qx) * k2x + (h - y) * k2y) / (k2x * k2x + k2y * k2y)),
  );
  const cbx = qx - r2 + k2x * t;
  const cby = y - h + k2y * t;
  const sign = cbx < 0 && cay < 0 ? -1 : 1;
  return (
    sign * Math.sqrt(Math.min(cax * cax + cay * cay, cbx * cbx + cby * cby))
  );
}

/** Union that blends the two shapes over a distance k, like carved stone. */
function smoothMin(a, b, k) {
  const h = Math.max(k - Math.abs(a - b), 0) / k;
  return Math.min(a, b) - (h * h * k) / 4;
}

/* Vector helpers (per ray, not in the hot loop) ------------------------- */

function sub(a, b) {
  return [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
}

function dot(a, b) {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}

function normalize(v) {
  const length = Math.hypot(v[0], v[1], v[2]);
  return [v[0] / length, v[1] / length, v[2] / length];
}

function rotateY([x, y, z], angle) {
  const c = Math.cos(angle);
  const s = Math.sin(angle);
  return [c * x + s * z, y, -s * x + c * z];
}
