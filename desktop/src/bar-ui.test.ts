import assert from 'node:assert/strict';
import { test } from 'node:test';
import { BarAutoHide } from './bar-auto-hide.ts';
import { registerBarUiActions } from './bar-ui.ts';
import { CHANNELS } from './shared/ipc.ts';

test('trusted bar IPC holds auto-hide through recording and releases it afterward', () => {
  let listener: ((event: unknown, action: unknown) => void) | undefined;
  const scheduled: Array<{ callback: () => void; active: boolean }> = [];
  let hidden = 0;
  const autoHide = new BarAutoHide(
    12_000,
    () => hidden++,
    (callback) => {
      const timer = { callback, active: true };
      scheduled.push(timer);
      return timer as unknown as ReturnType<typeof setTimeout>;
    },
    (id) => {
      const timer = id as unknown as (typeof scheduled)[number];
      timer.active = false;
    },
  );
  autoHide.update('idle');
  const trustedEvent = { senderFrame: { url: 'trusted' } };
  const ipc = {
    on(channel: string, callback: (event: never, action: unknown) => void) {
      assert.equal(channel, CHANNELS.ui);
      listener = callback as (event: unknown, action: unknown) => void;
    },
  };

  registerBarUiActions(ipc as never, {
    trusted: (event) => event === trustedEvent,
    show: () => {},
    hide: () => {},
    hold: () => autoHide.hold(),
    release: () => autoHide.release(),
    openSettings: () => {},
    closeSettings: () => {},
  });

  listener?.({}, 'bar:hold');
  assert.equal(scheduled[0]?.active, true); // untrusted IPC cannot suspend the timer
  listener?.(trustedEvent, 'bar:hold');
  assert.equal(scheduled[0]?.active, false);
  scheduled[0]?.callback(); // a stale timeout already queued before the hold cannot hide the bar
  assert.equal(hidden, 0);
  listener?.(trustedEvent, 'bar:release');
  assert.equal(scheduled.length, 2);
  scheduled[1]?.callback();
  assert.equal(hidden, 1);
});

test('trusted bar IPC routes hide and rejects unknown actions', () => {
  let listener: ((event: unknown, action: unknown) => void) | undefined;
  const calls: string[] = [];
  const ipc = {
    on(_channel: string, callback: (event: never, action: unknown) => void) {
      listener = callback as (event: unknown, action: unknown) => void;
    },
  };
  registerBarUiActions(ipc as never, {
    trusted: () => true,
    show: () => calls.push('show'),
    hide: () => calls.push('hide'),
    hold: () => calls.push('hold'),
    release: () => calls.push('release'),
    openSettings: () => calls.push('settings:open'),
    closeSettings: () => calls.push('settings:close'),
  });

  listener?.({}, 'bar:hide');
  listener?.({}, 'unknown');
  assert.deepEqual(calls, ['hide']);
});
