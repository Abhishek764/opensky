import assert from 'node:assert/strict';
import { test } from 'node:test';
import { HOLD_THRESHOLD_MS, MicPressGesture } from './mic-control.ts';

function fixture(initiallyListening: boolean) {
  let now = 0;
  let listening = initiallyListening;
  const calls: Array<[string, { cancel: boolean }?]> = [];
  const gesture = new MicPressGesture(
    (action, payload) => {
      calls.push([action, payload]);
      if (action === 'voice.start') listening = true;
      if (action === 'voice.stop') listening = false;
    },
    () => listening,
    () => now,
  );
  return {
    calls,
    gesture,
    advance: (ms: number) => {
      now += ms;
    },
  };
}

test('press and hold starts recording immediately and release submits it', () => {
  const f = fixture(false);
  f.gesture.press();
  assert.deepEqual(f.calls, [['voice.hold.start', undefined]]);
  f.advance(HOLD_THRESHOLD_MS + 5_000); // silence/time passing while held does not stop capture
  assert.deepEqual(f.calls, [['voice.hold.start', undefined]]);
  assert.equal(f.gesture.release(), true);
  assert.deepEqual(f.calls, [
    ['voice.hold.start', undefined],
    ['voice.hold.stop', undefined],
  ]);
});

test('a short tap keeps the existing muted-to-listening behavior', () => {
  const f = fixture(false);
  f.gesture.press();
  f.advance(80);
  assert.equal(f.gesture.release(), false);
  assert.deepEqual(f.calls, [
    ['voice.hold.start', undefined],
    ['voice.hold.stop', { cancel: true }],
    ['voice.start', undefined],
  ]);
});

test('a short tap while listening still mutes and cancels', () => {
  const f = fixture(true);
  f.gesture.press();
  f.advance(80);
  assert.equal(f.gesture.release(), false);
  assert.deepEqual(f.calls, [
    ['voice.hold.start', undefined],
    ['voice.hold.stop', { cancel: true }],
    ['voice.stop', { cancel: true }],
  ]);
});

test('tap fallback toggles listening when no press gesture fired', () => {
  const f = fixture(false);
  f.gesture.tap();
  assert.deepEqual(f.calls, [['voice.start', undefined]]);
});
