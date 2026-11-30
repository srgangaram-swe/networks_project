import errno
import selectors
import unittest
from collections import Counter
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src import rpc_tcp as client
from src import rpc_tcp_server as server
from src.basic_rpc_protocol.rpc_client import RpcClient
from src.basic_rpc_protocol.rpc_packet_protocol import HEADER, Packet, PacketKind, encode_packet
from src.basic_rpc_protocol.rpc_server import RpcServer


class TcpBoundaryTests(unittest.TestCase):
    def test_client_validation_cancellation_and_deadline(self):
        with self.assertRaises(TypeError):
            client.run_client(None, b"", ("127.0.0.1", 0), ("127.0.0.1", 1))
        with self.assertRaises(ValueError):
            client.run_client(RpcClient(1, 1), b"", ("127.0.0.1", 0), ("127.0.0.1", 0))
        stop = Event()
        stop.set()
        with self.assertRaises(InterruptedError):
            client._wait(Mock(), 10**20, stop)
        with self.assertRaises(TimeoutError):
            client._wait(Mock(), 0, Event())
        with patch.object(client.select, "select", side_effect=[([], [], []), ([1], [], [])]):
            client._wait(Mock(), 10**20, Event())
        with self.assertRaises(ValueError):
            client.frame_size(HEADER.pack(b"BRPC", 1, 1, 0, 1, 1, 1, 600))

    def test_short_writes_and_transient_would_block_preserve_every_byte(self):
        sock = Mock()
        sock.send.side_effect = [BlockingIOError(), 1, 2]
        with patch.object(client, "_wait"):
            client._send(sock, b"abc", 10, Event())
        self.assertEqual(sock.send.call_args.args[0], b"bc")
        sock.send.side_effect = [0]
        with patch.object(client, "_wait"), self.assertRaises(ConnectionResetError):
            client._send(sock, b"abc", 10, Event())
        sock.recv.side_effect = [BlockingIOError(), b"a", b"bc"]
        with patch.object(client, "_wait"):
            self.assertEqual(client._receive(sock, 3, 10, Event()), b"abc")
        sock.recv.side_effect = [b""]
        with patch.object(client, "_wait"), self.assertRaises(ConnectionResetError):
            client._receive(sock, 3, 10, Event())

    def test_connection_failures_preserve_errno(self):
        for immediate in (True, False):
            sock = Mock()
            sock.__enter__ = Mock(return_value=sock)
            sock.__exit__ = Mock(return_value=False)
            sock.connect_ex.return_value = errno.ECONNREFUSED if immediate else errno.EINPROGRESS
            sock.getsockopt.return_value = errno.ECONNREFUSED
            with (
                patch.object(client.socket, "socket", return_value=sock),
                patch.object(client, "_wait"),
            ):
                with self.assertRaises(OSError) as caught:
                    client.run_client(RpcClient(1, 1), b"x", ("127.0.0.1", 0), ("127.0.0.1", 5300))
                self.assertEqual(caught.exception.errno, errno.ECONNREFUSED)

    def test_server_accept_limit_and_peer_restriction(self):
        for wrong, full in [(True, False), (False, True), (False, False)]:
            sock, listener, poll, counts = Mock(), Mock(), Mock(), Counter()
            listener.accept.return_value = (sock, ("127.0.0.2" if wrong else "127.0.0.1", 9))
            poll.get_map.return_value = dict.fromkeys(range(65 if full else 1))
            server._accept(listener, poll, "127.0.0.1", counts)
            self.assertEqual(sock.close.called, wrong or full)
            self.assertEqual(poll.register.called, not (wrong or full))

    def test_server_frames_partial_header_payload_ack_and_invalid_kind(self):
        call = encode_packet(Packet(PacketKind.CALL, 1, 1, 1, b"hello"))
        state, sock, counts, rpc = server.Connection(), Mock(), Counter(), RpcServer(bytes)
        sock.recv.side_effect = [call[:5], call[5:30], call[30:]]
        for _ in range(3):
            self.assertTrue(server._read(sock, state, rpc, counts))
        self.assertTrue(state.pending)
        ack = encode_packet(Packet(PacketKind.ACK, 1, 1, 1))
        sock.recv.side_effect = [ack]
        self.assertFalse(server._read(sock, state, rpc, counts))
        sock.recv.side_effect = [b""]
        self.assertFalse(server._read(sock, server.Connection(), rpc, counts))
        result = encode_packet(Packet(PacketKind.RESULT, 1, 1, 1))
        sock.recv.side_effect = [result]
        with self.assertRaises(ValueError):
            server._read(sock, server.Connection(), rpc, counts)
        sock.recv.side_effect = [call[:30], call[30:]]
        fake = Mock(handle_packet=Mock(return_value=None))
        state = server.Connection()
        server._read(sock, state, fake, counts)
        with self.assertRaises(ValueError):
            server._read(sock, state, fake, counts)

    def test_server_step_errors_short_writes_and_read_completion(self):
        for effect in (BlockingIOError(), OSError(), ValueError()):
            poll, sock, counts = Mock(), Mock(), Counter()
            key = SimpleNamespace(fileobj=sock, data=server.Connection())
            with patch.object(server, "_read", side_effect=effect):
                server._step(poll, key, Mock(), counts)
            self.assertEqual(sock.close.called, not isinstance(effect, BlockingIOError))
        for sent in (0, 1, 3):
            poll, sock, counts = Mock(), Mock(), Counter()
            state = server.Connection(pending=b"abc")
            sock.send.return_value = sent
            server._step(poll, SimpleNamespace(fileobj=sock, data=state), Mock(), counts)
            self.assertEqual(sock.close.called, sent == 0)
            self.assertEqual(counts["replies_sent"], int(sent == 3))
        with patch.object(server, "_read", return_value=False):
            server._step(
                Mock(), SimpleNamespace(fileobj=Mock(), data=server.Connection()), Mock(), Counter()
            )

    def test_loop_expiry_limit_and_accept_race(self):
        stop, poll, sock = Event(), Mock(), Mock()
        key = SimpleNamespace(fileobj=sock, data=server.Connection(expires=0))
        listener_key = SimpleNamespace(fileobj=Mock(), data=None)
        poll.get_map.return_value = {1: key}

        def selected(_):
            stop.set()
            return [(listener_key, selectors.EVENT_READ), (key, selectors.EVENT_READ)]

        poll.select.side_effect = selected
        with (
            patch.object(server, "_accept", side_effect=BlockingIOError()),
            patch.object(server, "_step"),
        ):
            counts = Counter()
            self.assertEqual(
                server._loop(Mock(), poll, Mock(), "127.0.0.1", 10**20, stop, counts), "cancelled"
            )
            self.assertEqual(counts["expired_connections"], 1)
        self.assertEqual(
            server._loop(Mock(), Mock(), Mock(), "", 10**20, Event(), Counter(received=200000)),
            "packet_limit",
        )
        self.assertEqual(
            server._loop(Mock(), Mock(), Mock(), "", 0, Event(), Counter()), "completed"
        )
        with self.assertRaises(TypeError):
            server.run_server(None, ("127.0.0.1", 0), "127.0.0.1")

    def test_server_retains_socket_failure(self):
        with patch.object(server, "_loop", side_effect=OSError(errno.EIO, "failure")):
            result = server.run_server(RpcServer(bytes), ("127.0.0.1", 0), "127.0.0.1")
        self.assertEqual(result["status"], "io_error")
        self.assertEqual(result["socket_error_errno"], errno.EIO)
