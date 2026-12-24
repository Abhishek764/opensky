import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from openai import APIConnectionError, NotFoundError

from opensky import api_client
from opensky.config import Config
from opensky.llm import make_client


@pytest.fixture
def server():
    """A provider on this PC that counts connections; it has no model list, as some do not."""

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def setup(self):
            super().setup()
            http.connections += 1

        def do_GET(self):
            http.paths.append(self.path)
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_):
            pass

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    http.daemon_threads = True
    http.connections, http.paths = 0, []
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield http
    http.shutdown()
    http.server_close()


def _client(server):
    return make_client(Config(provider="mine", model="m", base_url=f"http://127.0.0.1:{server.server_port}/v1"))


def _ask(client):
    with pytest.raises(NotFoundError):  # the server above knows no paths at all
        client.with_options(max_retries=0).models.list()


def test_warming_opens_the_connection_the_first_request_uses(server):
    client = _client(server)
    client.warm("m", [], [])
    _ask(client)
    assert server.connections == 1 and len(server.paths) == 2


def test_warming_again_while_the_connection_is_open_asks_for_nothing(server):
    client = _client(server)
    client.warm()
    client.warm()
    assert len(server.paths) == 1


def test_the_connection_is_kept_for_as_long_as_asked(server, monkeypatch):
    assert api_client.KEEP_CONNECTION > 60  # the HTTP client's own 5 s is shorter than the gap between tasks
    monkeypatch.setattr(api_client, "KEEP_CONNECTION", 0.1)
    client = _client(server)
    client.warm()
    time.sleep(0.3)
    client.warm()
    assert server.connections == 2 and len(server.paths) == 2


def test_a_subscription_provider_starts_without_loading_the_api_library():
    code = ("import sys; from opensky.config import Config; from opensky.llm import make_client; "
            "make_client(Config(provider='chatgpt')); sys.exit('openai' in sys.modules)")
    assert subprocess.run([sys.executable, "-c", code], timeout=60).returncode == 0


@pytest.mark.parametrize("url, sends_key", [
    ("http://192.168.1.20:8000/v1", False), ("http://models.example.com/v1", False),
    ("https://models.example.com/v1", True), ("http://localhost:11434/v1", True), ("http://[::1]:1234/v1", True),
])
def test_the_key_is_not_sent_ahead_over_an_unencrypted_network(monkeypatch, url, sends_key):
    client = make_client(Config(provider="mine", model="m", base_url=url))
    sent = []
    monkeypatch.setattr(api_client.ApiClient, "get", lambda self, path, **_: sent.append(path))
    client.warm()
    assert bool(sent) is sends_key


def test_warming_an_endpoint_that_is_down_is_reported(server):
    client = make_client(Config(provider="mine", model="m", base_url="http://127.0.0.1:9/v1"))
    with pytest.raises(APIConnectionError):
        client.warm()
