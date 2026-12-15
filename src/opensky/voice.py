"""Push-to-talk voice input: record from the microphone, transcribe with a speech-to-text API.

Needs the optional extra: pip install "opensky[voice]".
"""

from __future__ import annotations

import io
import threading
import wave

SAMPLE_RATE = 16000


def available() -> bool:
    try:
        import numpy  # noqa: F401
        import sounddevice  # noqa: F401

        return True
    except Exception:
        return False


class Recorder:
    def __init__(self) -> None:
        self._chunks: list = []
        self._stream = None
        self._lock = threading.Lock()

    @property
    def recording(self) -> bool:
        return self._stream is not None

    def start(self) -> None:
        import sounddevice as sd

        self._chunks = []

        def callback(indata, frames, time_info, status):
            with self._lock:
                self._chunks.append(indata.copy())

        self._stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", callback=callback)
        self._stream.start()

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
