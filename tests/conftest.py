"""Shared test fixtures: fixture loading and fake HTTP/WebSocket transports."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlparse

import pytest

from nautilus_fyers.config import FyersConfig
from nautilus_fyers.http import FyersHttpClient

TEST_DATA = Path(__file__).resolve().parent.parent / "test_data"


def load_fixture(name: str):
    path = TEST_DATA / name
    if name.endswith(".json"):
        return json.loads(path.read_text())
    return path.read_text()


class FakeHttpTransport:
    """Records requests and replays canned payloads keyed by (METHOD, path)."""

    def __init__(self, responses: dict[tuple[str, str], object] | None = None):
        self.responses = responses or {}
        self.requests: list[dict] = []

    def __call__(self, method: str, url: str, headers: dict, data: bytes | None):
        parsed = urlparse(url)
        body = json.loads(data.decode()) if data else None
        self.requests.append({
            "method": method,
            "path": parsed.path,
            "query": parsed.query,
            "headers": headers,
            "body": body,
        })
        response = self.responses.get((method, parsed.path))
        if isinstance(response, Exception):
            raise response
        if callable(response):
            return response()
        return response if response is not None else {"s": "ok"}


class FakeSocket:
    def __init__(self, frames):
        self.sent: list[str] = []
        self._frames = list(frames)

    async def send(self, message: str) -> None:
        self.sent.append(message)

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self._frames:
            raise StopAsyncIteration
        frame = self._frames.pop(0)
        if isinstance(frame, Exception):
            raise frame
        if isinstance(frame, (dict, list)):
            return json.dumps(frame)
        return frame


class FakeConnector:
    """connector(url, headers=...) -> async context manager yielding a FakeSocket.

    Each entry in ``sessions`` is the list of frames one connection delivers;
    when sessions are exhausted further connect attempts raise OSError.
    Handshake headers are recorded per connection attempt.
    """

    def __init__(self, sessions: list[list]):
        self._sessions = [list(frames) for frames in sessions]
        self.sockets: list[FakeSocket] = []
        self.headers: list[dict | None] = []

    def __call__(self, url: str, headers: dict | None = None):
        self.headers.append(headers)
        connector = self

        class _Ctx:
            async def __aenter__(self):
                if not connector._sessions:
                    raise OSError("no more fake sessions")
                socket = FakeSocket(connector._sessions.pop(0))
                connector.sockets.append(socket)
                return socket

            async def __aexit__(self, *exc):
                return False

        return _Ctx()


@pytest.fixture
def config() -> FyersConfig:
    return FyersConfig(client_id="ABCD1234-100", access_token="test-token", retry_backoff_seconds=0.01)


@pytest.fixture
def fake_transport() -> FakeHttpTransport:
    return FakeHttpTransport()


@pytest.fixture
def http(config, fake_transport) -> FyersHttpClient:
    return FyersHttpClient(config, transport=fake_transport)
