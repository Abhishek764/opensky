"""One client for every provider: the OpenAI-compatible chat completions API, or a vendor CLI."""

from __future__ import annotations

from openai import DEFAULT_CONNECTION_LIMITS, APIStatusError, DefaultHttpxClient, OpenAI

from opensky.config import Config

REPLY_TIMEOUT = 120
WARM_TIMEOUT = 10
# How long an idle connection stays open. The default, 5 s, is shorter than the gap between two tasks and often
# between two steps, and each new connection costs 50 to 230 ms (measured) before the request is even sent.
KEEP_CONNECTION = 120.0


class ApiClient(OpenAI):
    """An OpenAI-compatible endpoint that can be connected to ahead of the first request."""

    def warm(self, *_ahead) -> None:
        """Open the connection ahead of the first task. Only the key is sent, nothing of the user's."""
        try:
            self.with_options(timeout=WARM_TIMEOUT, max_retries=0).get("/models", cast_to=object)
        except APIStatusError:  # no model list here, or a bad key, which the first task reports: it is connected
            pass


def _keeping_connection() -> DefaultHttpxClient:
    default = DEFAULT_CONNECTION_LIMITS
    # type(default): which HTTP library the limits belong to depends on the openai version
    limits = type(default)(max_connections=default.max_connections,
                           max_keepalive_connections=default.max_keepalive_connections,
                           keepalive_expiry=KEEP_CONNECTION)
    return DefaultHttpxClient(limits=limits, timeout=REPLY_TIMEOUT)


def make_client(cfg: Config):
    from opensky.bridges import BACKENDS, CliClient

    if cfg.provider in BACKENDS:
        backend = BACKENDS[cfg.provider]
        return backend.client(backend) if backend.client else CliClient(backend)
    base_url, _, key = cfg.resolve()
    return ApiClient(base_url=base_url, api_key=key, timeout=REPLY_TIMEOUT, http_client=_keeping_connection())


def list_models(base_url: str, api_key: str) -> list[str]:
    """Model ids the endpoint offers to this key, for the settings picker."""
    client = OpenAI(base_url=base_url, api_key=api_key or "not-needed", timeout=15)
    return sorted(m.id for m in client.models.list())


def make_stt_client(cfg: Config):
    base_url, key = cfg.resolve_stt()
    return OpenAI(base_url=base_url, api_key=key, timeout=60)
