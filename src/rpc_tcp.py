"""TCP carriage of the existing call/result frames, without application retries.

Each call opens its own socket, as the UDP connector does. TCP connection setup
is therefore inside the recorded call duration. The kernel retains its normal
flow control, congestion control and retransmissions. Neither endpoint changes
the RPC packet encoding or the application admission scheduler.
"""

import errno
import select
import socket
import time
from threading import Event

from src.basic_rpc_protocol.rpc_client import RpcClient
from src.basic_rpc_protocol.rpc_packet_protocol import HEADER, MAX_PACKET_BYTES
from src.experiment_config import bounded_integer
from src.foreground_io import endpoint

POLL_SECONDS = 0.02


def frame_size(header):
    """Bound a stream frame before allocating or receiving its payload."""
    length = HEADER.unpack(header)[-1]
    if length > MAX_PACKET_BYTES - HEADER.size:
        raise ValueError("TCP call frame exceeds the packet budget")
    return HEADER.size + length


def _wait(sock, deadline, stop, *, writing=False):
    while True:
        if stop.is_set():
            raise InterruptedError("TCP call cancelled")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("TCP call exceeded its total deadline")
        readable, writable, _ = select.select(
            [] if writing else [sock],
            [sock] if writing else [],
            [],
            min(POLL_SECONDS, remaining),
        )
        if readable or writable:
            return


def _send(sock, data, deadline, stop):
    offset = 0
    while offset < len(data):
        _wait(sock, deadline, stop, writing=True)
        try:
            size = sock.send(data[offset:])
        except BlockingIOError:
            continue
        if size == 0:
            raise ConnectionResetError("TCP peer closed during frame transmission")
        offset += size


def _receive(sock, size, deadline, stop):
    result = bytearray()
    while len(result) < size:
        _wait(sock, deadline, stop)
        try:
            data = sock.recv(size - len(result))
        except BlockingIOError:
            continue
        if not data:
            raise ConnectionResetError("TCP peer closed before the complete result")
        result.extend(data)
    return bytes(result)


def run_client(
    client, payload, bind, peer, *, allow_isolated=False, stop=None, total_timeout_ms=2000
):
    """One bounded call; O(payload bytes) memory and no application retransmission."""
    if not isinstance(client, RpcClient):
        raise TypeError("client must be an RpcClient")
    bounded_integer(total_timeout_ms, "total_timeout_ms", 1, 200000)
    bind, peer = endpoint(*bind, allow_isolated), endpoint(*peer, allow_isolated)
    if not peer[1] or bind == peer:
        raise ValueError("TCP call requires a distinct server endpoint")
    stop = stop if stop is not None else Event()
    deadline = time.monotonic() + total_timeout_ms / 1000
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.bind(bind)
        sock.setblocking(False)
        code = sock.connect_ex(peer)
        if code not in (0, errno.EINPROGRESS, errno.EWOULDBLOCK, errno.EALREADY):
            raise OSError(code, "TCP connection failed")
        _wait(sock, deadline, stop, writing=True)
        code = sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
        if code:
            raise OSError(code, "TCP connection failed")
        _send(sock, client.start_call(payload, time.monotonic_ns()), deadline, stop)
        header = _receive(sock, HEADER.size, deadline, stop)
        result = header + _receive(sock, frame_size(header) - HEADER.size, deadline, stop)
        ack = client.handle_packet(result, time.monotonic_ns())
        if ack is None or client.has_pending_call:
            raise OSError("TCP peer returned an invalid or mismatched result")
        _send(sock, ack, deadline, stop)
        return client.take_result()
