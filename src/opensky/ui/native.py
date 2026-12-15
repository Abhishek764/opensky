"""Platform tweaks for OpenSky's own windows."""

from __future__ import annotations

import os
import sys

WDA_EXCLUDEFROMCAPTURE = 0x11


def exclude_from_capture(widget) -> None:
    """Keep a window out of screenshots so the model never sees OpenSky itself.

    Windows 10 2004+ supports this natively. On other platforms OpenSky's windows
    can appear in screenshots; they sit at the screen edge and the prompt tells
    the model to ignore them.
    """
    if sys.platform != "win32" or os.environ.get("OPENSKY_SHOW_IN_CAPTURE"):
        return
    import ctypes

    try:
        ctypes.windll.user32.SetWindowDisplayAffinity(int(widget.winId()), WDA_EXCLUDEFROMCAPTURE)
    except Exception:
        pass
