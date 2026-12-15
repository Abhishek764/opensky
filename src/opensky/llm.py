"""One client for every provider, through the OpenAI-compatible chat completions API."""

from __future__ import annotations

from opensky.config import Config


def make_client(cfg: Config):
    from openai import OpenAI

    base_url, _, key = cfg.resolve()
    return OpenAI(base_url=base_url, api_key=key, timeout=120)


def make_stt_client(cfg: Config):
    from openai import OpenAI

    base_url, key = cfg.resolve_stt()
    return OpenAI(base_url=base_url, api_key=key, timeout=60)
