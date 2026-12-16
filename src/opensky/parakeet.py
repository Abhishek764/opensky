"""Speech to text on this PC with NVIDIA Parakeet TDT 0.6B v3, run by ONNX Runtime on the CPU.

It hears commands better than Whisper base.en and is about as quick (see the README for
the numbers). The model is about 670 MB: it is fetched once, in the background, from one
pinned revision, and every file is checked against its SHA-256 before it is used. Until
then the engine keeps using Whisper. After that nothing leaves the PC to transcribe.
Needs the voice extra (onnx-asr).
"""

from __future__ import annotations

import hashlib
import io
import logging
import os
import threading
import urllib.request
import wave
from pathlib import Path
from typing import Callable

log = logging.getLogger("opensky.parakeet")

NAME = "parakeet-tdt-0.6b-v3"
REPO = "istupakov/parakeet-tdt-0.6b-v3-onnx"
REVISION = "36f28a2de19134f6ff12d6fe9da639041b92ae7f"
FILES = {  # name: (bytes, sha256)
    "config.json": (131, "7bca5613d27a6afbd685bc7fed04a216e75370c5e62db1d14dbd97bbdc8b29cd"),
    "vocab.txt": (93939, "d58544679ea4bc6ac563d1f545eb7d474bd6cfa467f0a6e2c1dc1c7d37e3c35d"),
    "decoder_joint-model.int8.onnx": (18202004, "eea7483ee3d1a30375daedc8ed83e3960c91b098812127a0d99d1c8977667a70"),
    "encoder-model.int8.onnx": (652183999, "6139d2fa7e1b086097b277c7149725edbab89cc7c7ae64b23c741be4055aff09"),
}
THREADS = 4  # more threads were no faster, measured
SAMPLE_RATE = 16000
CHUNK = 1 << 20


def folder() -> Path:
    root = os.environ.get("OPENSKY_MODELS_DIR")
    base = Path(root).expanduser() if root else Path.home() / ".opensky" / "models"
    return base / "parakeet-tdt-0.6b-v3-int8"


def runtime_available() -> bool:
    try:
        import onnx_asr  # noqa: F401

        return True
    except Exception:
        return False


def installed() -> bool:
    return all((folder() / name).is_file() and (folder() / name).stat().st_size == size
               for name, (size, _) in FILES.items())


def install(opener: Callable = urllib.request.urlopen) -> None:
    """Fetch every missing file, checking its hash; a file that fails the check is never kept."""
    folder().mkdir(parents=True, exist_ok=True)
    for name, (size, sha) in FILES.items():
        dest = folder() / name
        if dest.is_file() and dest.stat().st_size == size:
            continue
        part = dest.with_name(dest.name + ".part")
        digest = hashlib.sha256()
        try:
            with opener(f"https://huggingface.co/{REPO}/resolve/{REVISION}/{name}") as response, open(part, "wb") as out:
                while chunk := response.read(CHUNK):
                    out.write(chunk)
                    digest.update(chunk)
            if digest.hexdigest() != sha:
                raise RuntimeError(f"{name} did not match its checksum; not using it")
            part.replace(dest)  # only a file that passed the check gets its name, so installed() trusts sizes
        finally:
            part.unlink(missing_ok=True)
        log.info("speech model: %s fetched", name)


class Parakeet:
    """The same interface as voice.LocalWhisper: warm(), then transcribe(wav)."""

    def __init__(self) -> None:
        self.name = NAME
        self._asr = None
        self._lock = threading.Lock()

    def load(self):
        with self._lock:
            if self._asr is None:
                import onnx_asr
                import onnxruntime as ort

                options = ort.SessionOptions()
                options.intra_op_num_threads = min(THREADS, os.cpu_count() or 1)
                self._asr = onnx_asr.load_model("nemo-conformer-tdt", str(folder()), quantization="int8",
                                                sess_options=options, providers=["CPUExecutionProvider"])
            return self._asr

    def warm(self) -> None:
        import numpy as np

        self.load().recognize(np.zeros(SAMPLE_RATE, dtype=np.float32), sample_rate=SAMPLE_RATE)

    def transcribe(self, wav: bytes) -> str:
        import numpy as np

        with wave.open(io.BytesIO(wav)) as w:
            pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        if pcm.size < SAMPLE_RATE // 4:  # under a quarter second: nothing said
            return ""
        return str(self.load().recognize(pcm.astype(np.float32) / 32768.0, sample_rate=SAMPLE_RATE)).strip()
