// The path of OpenSky's own cursor from one target to the next: pure numbers, no DOM.

export type Point = { x: number; y: number };
export type Pose = Point & { tilt: number };
export type Flight = { poses: Pose[]; duration: number };

const SPEED = 3.2; // pixels per ms on a long flight
const SHORTEST_MS = 160; // about when a real click lands, so the cursor and the click arrive together
const LONGEST_MS = 420;
const LIFT = 0.16; // how far the path arcs up, as a share of its length
const MAX_LIFT = 110;
const MAX_TILT = 22; // degrees
const STEPS = 24;

const between = (low: number, value: number, high: number) => Math.min(Math.max(value, low), high);
const easeOut = (t: number) => 1 - (1 - t) ** 3;

/** An arc over the straight line, quick at first and slowing into the target, leaning into the turn on the way. */
export function flight(from: Point, to: Point): Flight {
  const dx = to.x - from.x;
  const dy = to.y - from.y;
  const distance = Math.hypot(dx, dy);
  if (distance < 1) return { poses: [{ ...to, tilt: 0 }], duration: 0 };
  const lift = Math.min(distance * LIFT, MAX_LIFT);
  const over = { x: (from.x + to.x) / 2, y: (from.y + to.y) / 2 - lift * 2 }; // a curve reaches half way to its control point
  const lean = between(-MAX_TILT, dx / 12, MAX_TILT);
  const poses = Array.from({ length: STEPS + 1 }, (_, i): Pose => {
    const t = easeOut(i / STEPS);
    const [a, b, c] = [(1 - t) ** 2, 2 * (1 - t) * t, t ** 2];
    return {
      x: a * from.x + b * over.x + c * to.x,
      y: a * from.y + b * over.y + c * to.y,
      tilt: lean * Math.sin(Math.PI * t),
    };
  });
  return { poses, duration: between(SHORTEST_MS, distance / SPEED, LONGEST_MS) };
}
