import assert from 'node:assert/strict';
import { test } from 'node:test';
import { BarAutoHide } from './bar-auto-hide.ts';
import type { BarMode } from './shared/ipc';

function clock() {
  let next = 0;
  const callbacks = new Map<number, () => void>();
  const all = new Map<number, () => void>();
  const delays: number[] = [];
  return {
    schedule(callback: () => void, delay: number) {
      const id = ++next;
      callbacks.set(id, callback);
      all.set(id, callback);
      delays.push(delay);
      return id as unknown as ReturnType<typeof setTimeout>;
    },
    cancel(id: ReturnType<typeof setTimeout>) {
      callbacks.delete(id as unknown as number);
    },
    fireAll() {
      const ready = [...callbacks.values()];
      callbacks.clear();
      for (const callback of ready) callback();
    },
    fireCancelled() {
      for (const callback of all.values()) callback();
    },
    get pending() {
      return callbacks.size;
    },
    delays,
  };
}

test('a microphone hold suspends auto-hide and release starts a fresh linger', () => {
  const timers = clock();
  let hidden = 0;
  const hide = new BarAutoHide(12_000, () => hidden++, timers.schedule, timers.cancel);
  hide.update('idle');
  assert.equal(timers.pending, 1);

  hide.hold();
  assert.equal(timers.pending, 0);
  timers.fireCancelled(); // a timeout already queued before hold must not hide the held bar
  assert.equal(hidden, 0);

  hide.release();
  assert.equal(timers.pending, 1);
  assert.equal(timers.delays.at(-1), 12_000);
  timers.fireAll();
  assert.equal(hidden, 1);
});

test('release only schedules auto-hide for idle or done modes', () => {
  const timers = clock();
  const hide = new BarAutoHide(12_000, () => assert.fail('working bar should not hide'), timers.schedule, timers.cancel);
  hide.update('working' satisfies BarMode);
  hide.hold();
  hide.release();
  assert.equal(timers.pending, 0);
});
