type VoiceAction = 'voice.start' | 'voice.stop' | 'voice.hold.start' | 'voice.hold.stop';
type Command = (action: VoiceAction, payload?: { cancel: boolean }) => void;
export type BarHoldAction = 'bar:hold' | 'bar:release';
export type BarHoldUi = (action: BarHoldAction) => void;

interface PointerEventLike {
  button: number;
  pointerId: number;
  preventDefault(): void;
}

interface KeyEventLike {
  key: string;
  repeat: boolean;
  preventDefault(): void;
}

export interface MicHoldButton {
  addEventListener(type: 'pointerdown', listener: (event: PointerEventLike) => void): void;
  addEventListener(type: 'pointerup' | 'pointercancel', listener: (event: PointerEventLike) => void): void;
  addEventListener(type: 'keydown' | 'keyup', listener: (event: KeyEventLike) => void): void;
  addEventListener(type: 'blur', listener: () => void): void;
  setPointerCapture(pointerId: number): void;
}

export const HOLD_THRESHOLD_MS = 250;

/** Keeps the existing tap-to-toggle behavior and treats a sustained press as push-to-talk. */
export class MicPressGesture {
  private pressedAt: number | null = null;
  private wasListening = false;
  private readonly command: Command;
  private readonly listening: () => boolean;
  private readonly now: () => number;

  constructor(command: Command, listening: () => boolean, now: () => number = () => performance.now()) {
    this.command = command;
    this.listening = listening;
    this.now = now;
  }

  press(): void {
    if (this.pressedAt !== null) return;
    this.wasListening = this.listening();
    this.pressedAt = this.now();
    this.command('voice.hold.start');
  }

  release(): boolean {
    if (this.pressedAt === null) return false;
    const held = this.now() - this.pressedAt >= HOLD_THRESHOLD_MS;
    this.pressedAt = null;
    if (held)
      this.command('voice.hold.stop'); // submit the complete held recording
    else {
      this.command('voice.hold.stop', { cancel: true });
      if (this.wasListening) this.command('voice.stop', { cancel: true });
      else this.command('voice.start');
    }
    return held;
  }

  cancel(): void {
    if (this.pressedAt === null) return;
    this.pressedAt = null;
    this.command('voice.hold.stop', { cancel: true });
  }

  tap(): void {
    if (this.listening()) this.command('voice.stop', { cancel: true });
    else this.command('voice.start');
  }
}

/** Bind push-to-talk to the same pointer or key that started it. */
export function bindMicHold(button: MicHoldButton, gesture: MicPressGesture, ui: BarHoldUi, suppressClick: () => void): void {
  let active: { kind: 'pointer'; id: number } | { kind: 'keyboard'; key: string } | null = null;

  const finish = (cancel: boolean): void => {
    if (active === null) return;
    active = null;
    if (cancel) gesture.cancel();
    else {
      gesture.release();
      suppressClick();
    }
    ui('bar:release');
  };

  button.addEventListener('pointerdown', (event) => {
    if (event.button !== 0 || active !== null) return;
    event.preventDefault();
    active = { kind: 'pointer', id: event.pointerId };
    button.setPointerCapture(event.pointerId);
    ui('bar:hold');
    gesture.press();
  });
  button.addEventListener('pointerup', (event) => {
    if (active?.kind === 'pointer' && active.id === event.pointerId) finish(false);
  });
  button.addEventListener('pointercancel', (event) => {
    if (active?.kind === 'pointer' && active.id === event.pointerId) finish(true);
  });
  button.addEventListener('keydown', (event) => {
    if ((event.key !== ' ' && event.key !== 'Enter') || event.repeat || active !== null) return;
    event.preventDefault();
    active = { kind: 'keyboard', key: event.key };
    ui('bar:hold');
    gesture.press();
  });
  button.addEventListener('keyup', (event) => {
    if (active?.kind === 'keyboard' && active.key === event.key) {
      event.preventDefault();
      finish(false);
    }
  });
  button.addEventListener('blur', () => finish(true));
}
