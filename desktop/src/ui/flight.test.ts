import assert from 'node:assert/strict';
import { test } from 'node:test';
import { flight } from './flight.ts';

const corner = { x: 0, y: 0 };
const far = { x: 1920, y: 1080 };

test('starts where the cursor is and ends exactly on the target, upright', () => {
  const { poses } = flight({ x: 300, y: 700 }, { x: 1211, y: 95 });
  assert.deepEqual(poses[0], { x: 300, y: 700, tilt: 0 });
  const last = poses.at(-1)!;
  assert.deepEqual([last.x, last.y], [1211, 95]);
  assert.ok(Math.abs(last.tilt) < 1e-9);
});

test('crosses the whole screen in under half a second, and a short hop is quicker', () => {
  const across = flight(corner, far).duration;
  assert.ok(across < 500);
  assert.ok(flight(corner, { x: 40, y: 10 }).duration < across);
});

test('arcs above the straight line', () => {
  const { poses } = flight({ x: 0, y: 500 }, { x: 1000, y: 500 });
  assert.ok(poses.slice(1, -1).every((pose) => pose.y < 500));
});

test('a target it is already on needs no flight', () => {
  assert.deepEqual(flight(far, far), { poses: [{ ...far, tilt: 0 }], duration: 0 });
});
