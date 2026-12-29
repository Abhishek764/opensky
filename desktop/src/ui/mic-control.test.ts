import assert from 'node:assert/strict';
import { test } from 'node:test';
import { bindMicHold, HOLD_THRESHOLD_MS, MicPressGesture, type MicHoldButton } from './mic-control.ts';

function button() {
  const listeners = new Map<string, Array<(event: unknown) => void>>();
  const captures: number[] = [];
  const element = {
    addEventListener(type: string, listener: (event: never) => void) {
      const registered = listeners.get(type) ?? [];
      registered.push(listener as (event: unknown) => void);
      listeners.set(type, registered);
    },
    setPointerCapture(pointerId: number) {
      captures.push(pointerId);
    },
  } as unknown as MicHoldButton;
  return {
    element,
    captures,
    dispatch(type: string, event: object = {}) {
      for (const listener of listeners.get(type) ?? []) listener(event);
    },
  };
}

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

test('pill button keeps the same pointer recording through long holds and ignores other pointer releases', () => {
  const f = fixture(false);
  const mic = button();
  const ui: string[] = [];
  let clicksSuppressed = 0;
  bindMicHold(
    mic.element,
    f.gesture,
    (action) => ui.push(action),
    () => clicksSuppressed++,
  );

  mic.dispatch('pointerdown', { button: 0, pointerId: 7, preventDefault() {} });
  f.advance(90_000); // a long pause is still part of the same recording
  mic.dispatch('pointerdown', { button: 0, pointerId: 8, preventDefault() {} });
  mic.dispatch('pointerup', { pointerId: 8 });
  assert.deepEqual(f.calls, [['voice.hold.start', undefined]]);

  mic.dispatch('pointerup', { pointerId: 7 });
  assert.deepEqual(f.calls, [
    ['voice.hold.start', undefined],
    ['voice.hold.stop', undefined],
  ]);
  assert.deepEqual(mic.captures, [7]);
  assert.deepEqual(ui, ['bar:hold', 'bar:release']);
  assert.equal(clicksSuppressed, 1);
});

test('pill button cancels only on its own pointer cancel or matching keyboard release', () => {
  const f = fixture(false);
  const mic = button();
  const ui: string[] = [];
  bindMicHold(
    mic.element,
    f.gesture,
    (action) => ui.push(action),
    () => {},
  );

  mic.dispatch('pointerdown', { button: 0, pointerId: 3, preventDefault() {} });
  mic.dispatch('pointercancel', { pointerId: 4 });
  assert.deepEqual(f.calls, [['voice.hold.start', undefined]]);
  mic.dispatch('pointercancel', { pointerId: 3 });
  assert.deepEqual(f.calls, [
    ['voice.hold.start', undefined],
    ['voice.hold.stop', { cancel: true }],
  ]);

  mic.dispatch('keydown', { key: ' ', repeat: false, preventDefault() {} });
  mic.dispatch('keyup', { key: 'Enter', preventDefault() {} });
  assert.equal(f.calls.at(-1)?.[0], 'voice.hold.start');
  f.advance(HOLD_THRESHOLD_MS);
  mic.dispatch('keyup', { key: ' ', preventDefault() {} });
  assert.deepEqual(f.calls.slice(-2), [
    ['voice.hold.start', undefined],
    ['voice.hold.stop', undefined],
  ]);
  assert.deepEqual(ui, ['bar:hold', 'bar:release', 'bar:hold', 'bar:release']);
});
