"""Bounded selector-based TCP adapter for the unchanged RPC echo state machine."""

import selectors
import socket
import time
from collections import Counter
from dataclasses import dataclass, field
from threading import Event

from src.basic_rpc_protocol.rpc_packet_protocol import HEADER, PacketKind, decode_packet
from src.basic_rpc_protocol.rpc_server import RpcServer
from src.experiment_config import bounded_integer
from src.foreground_io import endpoint
from src.rpc_tcp import frame_size

MAX_CONNECTIONS = 64
MAX_FRAMES = 200000


@dataclass
class Connection:
    received: bytearray = field(default_factory=bytearray)
    pending: bytes = b""
    size: int = HEADER.size
    expires: float = field(default_factory=lambda: time.monotonic() + 3)


def _close(poll, sock):
    poll.unregister(sock)
    sock.close()


def _accept(listener, poll, peer, counts):
    sock, address = listener.accept()
    if address[0] != peer or len(poll.get_map()) - 1 >= MAX_CONNECTIONS:
        counts["rejected_connections"] += 1
        sock.close()
        return
    sock.setblocking(False)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    poll.register(sock, selectors.EVENT_READ, Connection())
    counts["connections"] += 1


def _read(sock, state, server, counts):
    data = sock.recv(state.size - len(state.received))
    if not data:
        return False
    state.received.extend(data)
    if len(state.received) == HEADER.size:
        state.size = frame_size(state.received)
    if len(state.received) != state.size:
        return True
    packet = decode_packet(bytes(state.received))
    if packet.kind not in (PacketKind.CALL, PacketKind.ACK):
        raise ValueError("TCP server expects CALL or ACK")
    counts["received"] += 1
    reply = server.handle_packet(bytes(state.received))
    state.received.clear()
    state.size = HEADER.size
    if packet.kind == PacketKind.ACK:
        return False
    if reply is None:
        raise ValueError("TCP server rejected the call state")
    state.pending = reply
    return True


def _step(poll, key, server, counts):
    sock, state = key.fileobj, key.data
    try:
        if state.pending:
            sent = sock.send(state.pending)
            if sent == 0:
                raise ConnectionResetError("TCP client closed during response")
            state.pending = state.pending[sent:]
            if not state.pending:
                counts["replies_sent"] += 1
        elif not _read(sock, state, server, counts):
            _close(poll, sock)
            return
        poll.modify(sock, selectors.EVENT_WRITE if state.pending else selectors.EVENT_READ, state)
    except BlockingIOError:
        return
    except (OSError, ValueError):
        counts["connection_errors"] += 1
        _close(poll, sock)


def _loop(listener, poll, server, peer, end, stop, counts):
    while time.monotonic() < end and not stop.is_set():
        if counts["received"] >= MAX_FRAMES:
            return "packet_limit"
        for key, _ in poll.select(min(0.02, max(0, end - time.monotonic()))):
            if key.data is None:
                try:
                    _accept(listener, poll, peer, counts)
                except BlockingIOError:
                    continue
            else:
                _step(poll, key, server, counts)
        for key in list(poll.get_map().values()):
            if key.data is not None and time.monotonic() >= key.data.expires:
                counts["expired_connections"] += 1
                _close(poll, key.fileobj)
    return "cancelled" if stop.is_set() else "completed"


def run_server(
    server, bind, peer_address, *, duration_ms=90000, allow_isolated=False, stop=None, ready=None
):
    """At most 64 live connections and 200,000 frames; no unbounded thread queue."""
    if not isinstance(server, RpcServer):
        raise TypeError("server must be an RpcServer")
    bounded_integer(duration_ms, "duration_ms", 1, 200000)
    bind = endpoint(*bind, allow_isolated)
    peer = endpoint(peer_address, 0, allow_isolated)[0]
    stop = stop if stop is not None else Event()
    counts = Counter()
    with (
        socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener,
        selectors.DefaultSelector() as poll,
    ):
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(bind)
        listener.listen(MAX_CONNECTIONS)
        listener.setblocking(False)
        poll.register(listener, selectors.EVENT_READ)
        if ready is not None:
            ready(listener.getsockname())
        failure_errno = None
        try:
            status = _loop(
                listener, poll, server, peer, time.monotonic() + duration_ms / 1000, stop, counts
            )
        except OSError as error:
            status, failure_errno = "io_error", error.errno
        finally:
            for key in list(poll.get_map().values()):
                if key.data is not None:
                    _close(poll, key.fileobj)
        return {
            "status": status,
            "counts": dict(counts),
            "protocol_counts": server.statistics(),
            "bind": listener.getsockname(),
            "socket_error_errno": failure_errno,
        }
