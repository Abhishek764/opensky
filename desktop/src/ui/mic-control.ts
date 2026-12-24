type VoiceAction = "voice.start" | "voice.stop" | "voice.hold.start" | "voice.hold.stop";
type Command = (action: VoiceAction, payload?: { cancel: boolean }) => void;

export const HOLD_THRESHOLD_MS = 250;

/** Keeps the existing tap-to-toggle behavior and treats a sustained press as push-to-talk. */
export class MicPressGesture {
  private pressedAt: number | null = null;
  private wasListening = false;
  private readonly command: Command;
  private readonly listening: () => boolean;
  private readonly now: () => number;

  constructor(
    command: Command,
    listening: () => boolean,
    now: () => number = () => performance.now(),
  ) {
    this.command = command;
    this.listening = listening;
    this.now = now;
  }

  press(): void {
    if (this.pressedAt !== null) return;
    this.wasListening = this.listening();
    this.pressedAt = this.now();
    this.command("voice.hold.start");
  }

  release(): boolean {
    if (this.pressedAt === null) return false;
    const held = this.now() - this.pressedAt >= HOLD_THRESHOLD_MS;
    this.pressedAt = null;
    if (held) this.command("voice.hold.stop"); // submit the complete held recording
    else {
      this.command("voice.hold.stop", { cancel: true });
      if (this.wasListening) this.command("voice.stop", { cancel: true });
      else this.command("voice.start");
    }
    return held;
  }

  cancel(): void {
    if (this.pressedAt === null) return;
    this.pressedAt = null;
    this.command("voice.hold.stop", { cancel: true });
  }

  tap(): void {
    if (this.listening()) this.command("voice.stop", { cancel: true });
    else this.command("voice.start");
  }
}
