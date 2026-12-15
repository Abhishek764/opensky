"""Voice input: record from the microphone, stop when the speaker goes quiet, transcribe.

Transcription runs on this PC with Whisper (faster-whisper, tiny.en): about 0.8 s for a
3 s command on a laptop CPU, measured, with no account. Without it, a speech-to-text API.
Needs the optional extra: pip install "opensky[voice]".
"""

from __future__ import annotations

import io
import os
import threading
import time
import wave
from typing import Callable

SAMPLE_RATE = 16000
SPEECH_LEVEL = 0.02  # RMS of a chunk, 0..1: never call anything quieter speech
QUIET_LEVEL = 0.012
SPEECH_OVER_NOISE = 2.5  # speech is this many times louder than the room
QUIET_OVER_NOISE = 1.6  # and quiet is anything this close to the room's own noise
QUIET_SECONDS = 0.7  # this much quiet after speech ends the sentence
MAX_SECONDS = 20.0
LOCAL_MODEL = "tiny.en"


def available() -> bool:
    try:
        import numpy  # noqa: F401
        import sounddevice  # noqa: F401

        return True
    except Exception:
        return False


class SilenceDetector:
    """Says when a sentence has ended: speech, then QUIET_SECONDS of quiet.

    Loud and quiet are judged against the room's own noise, tracked as it goes,
    so a fan or traffic does not keep a sentence open until the time limit.
    """

    def __init__(self) -> None:
        self.noise: float | None = None
        self.heard = False
        self.quiet_since: float | None = None

    def feed(self, level: float, now: float) -> bool:
        if self.noise is None:  # capped, in case the first sound is already the user talking
            self.noise = min(level, QUIET_LEVEL)
        speech = max(SPEECH_LEVEL, self.noise * SPEECH_OVER_NOISE)
        quiet = max(QUIET_LEVEL, self.noise * QUIET_OVER_NOISE)
        if level < speech:  # learn the room from everything that is not speech
            rate = 0.3 if level < self.noise else 0.02
            self.noise += (level - self.noise) * rate
        if level > speech:
            self.heard, self.quiet_since = True, None
        elif self.heard and level < quiet:
            self.quiet_since = self.quiet_since if self.quiet_since is not None else now
            if now - self.quiet_since >= QUIET_SECONDS:
                self.heard, self.quiet_since = False, None  # ready for the next sentence
                return True
        return False


class Recorder:
    def __init__(self) -> None:
        self._chunks: list = []
        self._stream = None
        self._lock = threading.Lock()

    @property
    def recording(self) -> bool:
        return self._stream is not None

    def start(self, on_level: Callable[[float], None] | None = None, on_done: Callable[[], None] | None = None,
              continuous: bool = False) -> None:
        """Record until stop(). on_done fires on its own thread after speech then quiet, or after MAX_SECONDS.

        By default it fires once. With continuous=True it fires after every sentence, and take()
        hands over that sentence while recording goes on.
        """
        import numpy as np
        import sounddevice as sd

        self._chunks = []
        detector = SilenceDetector()
        started, fired = time.monotonic(), False

        def finish() -> None:
            nonlocal fired, started
            if continuous:  # listen for the next sentence
                started = time.monotonic()
            elif fired:
                return
            fired = True
            if on_done is not None:
                threading.Thread(target=on_done, daemon=True).start()  # never stop the stream from its callback

        def callback(indata, frames, time_info, status):
            with self._lock:
                self._chunks.append(indata.copy())
            level = float(np.sqrt(np.mean((indata.astype(np.float32) / 32768.0) ** 2)))
            if on_level is not None:
                on_level(level)
            now = time.monotonic()
            if detector.feed(level, now) or now - started > MAX_SECONDS:
                finish()

        self._stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", callback=callback,
                                      blocksize=SAMPLE_RATE // 20)
        self._stream.start()

    def take(self) -> bytes:
        """The audio recorded since the last take(), as a WAV file; recording goes on."""
        import numpy as np

        with self._lock:
            chunks, self._chunks = self._chunks, []
        audio = np.concatenate(chunks) if chunks else np.zeros((0, 1), dtype="int16")
        return to_wav(audio.tobytes())

    def stop(self) -> bytes:
        """Stop recording and return the audio as a WAV file."""
        import numpy as np

        stream, self._stream = self._stream, None
        if stream is not None:
            stream.stop()
            stream.close()
        with self._lock:
            audio = np.concatenate(self._chunks) if self._chunks else np.zeros((0, 1), dtype="int16")
        return to_wav(audio.tobytes())


def to_wav(pcm16: bytes, rate: int = SAMPLE_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm16)
    return buf.getvalue()


def transcribe(client, model: str, wav: bytes) -> str:
    result = client.audio.transcriptions.create(model=model, file=("speech.wav", wav, "audio/wav"))
    return (getattr(result, "text", "") or "").strip()


def local_available() -> bool:
    try:
        import faster_whisper  # noqa: F401

        return True
    except Exception:
        return False


class LocalWhisper:
    """Whisper on the CPU. Load it ahead of time; the first load downloads about 75 MB once."""

    def __init__(self, model: str = LOCAL_MODEL) -> None:
        self.name = model
        self._model = None
        self._lock = threading.Lock()

    def load(self):
        with self._lock:
            if self._model is None:
                from faster_whisper import WhisperModel

                threads = min(8, os.cpu_count() or 4)  # measured: 8 threads 0.80 s, 16 threads 0.78 s
                self._model = WhisperModel(self.name, device="cpu", compute_type="int8", cpu_threads=threads)
            return self._model

    def warm(self) -> None:
        """Load and run once, so the first real command is as fast as the rest (1.3 s -> 0.8 s)."""
        import numpy as np

        segments, _ = self.load().transcribe(np.zeros(SAMPLE_RATE, dtype=np.float32), language="en", beam_size=1)
        list(segments)

    def transcribe(self, wav: bytes) -> str:
        import numpy as np

        with wave.open(io.BytesIO(wav)) as w:
            pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        if pcm.size < SAMPLE_RATE // 4:  # under a quarter second: nothing said
            return ""
        segments, _ = self.load().transcribe(
            pcm.astype(np.float32) / 32768.0, language="en", beam_size=1,
            without_timestamps=True, condition_on_previous_text=False, vad_filter=True,
        )
        return " ".join(s.text.strip() for s in segments).strip()
