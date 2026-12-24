import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from openai import APIConnectionError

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


def test_warming_opens_the_connection_the_first_request_uses(server):
    client = _client(server)
    client.warm("m", [], [])
    client.warm()
    assert server.connections == 1 and len(server.paths) == 2


def test_the_connection_outlives_a_pause_between_steps(server):
    client = _client(server)
    client.warm()
    time.sleep(5.5)  # the HTTP client's own default hangs up after 5 s
    client.warm()
    assert server.connections == 1


def test_warming_an_endpoint_that_is_down_is_reported(server):
    client = make_client(Config(provider="mine", model="m", base_url="http://127.0.0.1:9/v1"))
    with pytest.raises(APIConnectionError):
        client.warm()
