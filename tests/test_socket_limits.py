"""Socket transport request and response bounds."""

import asyncio
import json
import socket
import sys
import threading
from types import SimpleNamespace
from unittest.mock import Mock

from isaac_sim_mcp_extension.socket_server import SocketServer, encode_bounded_response


class _Client:
    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.sent = []
        self.closed = False

    def settimeout(self, _value):
        pass

    def recv(self, _size):
        return self.chunks.pop(0) if self.chunks else b""

    def sendall(self, data):
        self.sent.append(data)

    def close(self):
        self.closed = True


def test_stop_wakes_idle_client_and_closes_its_connection_before_next_request():
    server = SocketServer("localhost", 0, Mock())
    server.running = True
    waiting = threading.Event()
    local, peer = socket.socketpair()
    with local, peer:
        client = Mock(wraps=local)

        def recv(size):
            waiting.set()
            return local.recv(size)

        client.recv.side_effect = recv
        worker = threading.Thread(target=server._handle_client, args=(client,), daemon=True)
        worker.start()
        try:
            assert waiting.wait(timeout=3)
            server.stop()
            peer.settimeout(3)
            assert peer.recv(1) == b""
            worker.join(timeout=3)
            assert not worker.is_alive()
            assert not server._clients
            server._command_handler.assert_not_called()
        finally:
            peer.close()


def test_request_arriving_during_unload_is_not_dispatched():
    server = SocketServer("localhost", 0, Mock())
    server.running = True
    server._dispatch_command = Mock()
    client = _Client([])

    def stop_during_receive(_size):
        server.running = False
        return b'{"type":"scene.clear"}'

    client.recv = stop_during_receive
    server._handle_client(client)
    server._dispatch_command.assert_not_called()
    assert client.closed and not server._clients


def test_queued_callback_cannot_reach_an_unloaded_extension(monkeypatch):
    pending = []
    monkeypatch.setitem(sys.modules, "omni.kit.async_engine", SimpleNamespace(run_coroutine=pending.append))
    server = SocketServer("localhost", 0, Mock())
    server.running = True
    server._dispatch_command(_Client([]), {"type": "scene.clear"})
    server.stop()
    asyncio.run(pending.pop())
    server._command_handler.assert_not_called()


def test_oversized_request_fails_closed_before_dispatch():
    dispatched = []
    server = SocketServer("localhost", 0, lambda command: dispatched.append(command))
    server.running = True
    server.max_request_bytes = 16
    client = _Client([b'{"type":"' + b"x" * 32])
    server._handle_client(client)

    response = json.loads(client.sent[0].decode("utf-8"))
    assert response["code"] == "REQUEST_TOO_LARGE"
    assert dispatched == []
    assert client.closed is True


def test_oversized_response_is_replaced_by_bounded_envelope():
    encoded = encode_bounded_response(
        {"status": "success", "data": {"pixels": "x" * 1024}},
        512,
        "cmd-1",
    )
    response = json.loads(encoded.decode("utf-8"))
    assert response["code"] == "RESPONSE_TOO_LARGE"
    assert response["command_id"] == "cmd-1"
    assert response["data"]["response_bytes"] > 512
