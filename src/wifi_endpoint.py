"""Inspect native Mac Wi-Fi and lease bounded workloads without changing the network."""

import hashlib
import ipaddress
import os
import platform
import re
import socket
from pathlib import Path

from src.artifacts import atomic_json, read_json
from src.macos_endpoint import _text, lock, route_fields, workload
from src.processes import run_command
from src.run_bundle import source_identity
from src.topology import Topology
from src.wifi_profile import physical_item, validate_item

ROOT = Path(__file__).resolve().parents[1]


def check_link(text, hardware, item):
    """Check the selected private subnet in O(B) time and memory, B <= 16 KiB."""
    matching = [
        block
        for block in hardware.split("\n\n")
        if f"Device: {item['interface']}\n" in block + "\n"
    ]
    if len(matching) != 1 or "Hardware Port: Wi-Fi\n" not in matching[0] + "\n":
        raise PermissionError("select the Mac's actual Wi-Fi interface")
    if not re.search(r"flags=\d+<[^>]*\bUP\b", text) or "status: active" not in text:
        raise PermissionError("Wi-Fi must be up and connected")
    addresses = re.findall(r"^\s*inet (\S+) netmask (0x[0-9a-f]+)", text, re.M)
    masks = [mask for address, mask in addresses if address == item["address"]]
    if len(masks) != 1:
        raise PermissionError("the configured private address is not on this Wi-Fi interface")
    mask = str(ipaddress.IPv4Address(int(masks[0], 16)))
    network = ipaddress.IPv4Network(f"{item['address']}/{mask}", strict=False)
    peers = [ipaddress.IPv4Address(item[key]) for key in ("address", "peer")]
    if any(
        ip not in network or ip in (network.network_address, network.broadcast_address)
        for ip in peers
    ):
        raise PermissionError("both Macs need usable addresses on the same Wi-Fi subnet")
    return str(network)


def inspect(item, role):
    validate_item(role, item)
    if platform.system() != "Darwin" or Path(item["repository"]).resolve() != ROOT.resolve():
        raise PermissionError("run the Wi-Fi helper from the configured checkout on macOS")
    route = route_fields(_text(("/sbin/route", "-n", "get", item["peer"])))
    if route.get("interface") != item["interface"]:
        raise PermissionError("the peer must be reached through the selected Wi-Fi interface")
    subnet = check_link(
        _text(("/sbin/ifconfig", item["interface"])),
        _text(("/usr/sbin/networksetup", "-listallhardwareports")),
        item,
    )
    return {
        "platform": "Darwin",
        "network_host": hashlib.sha256(socket.gethostname().encode()).hexdigest(),
        "interface": item["interface"],
        "address": item["address"],
        "peer": item["peer"],
        "subnet": subnet,
        "peer_route": route,
        "iperf3": _text((item["iperf3"], "--version")).splitlines()[0],
        "kernel": platform.release(),
        "source": source_identity(ROOT),
        "network_changes": False,
    }


def paths(item, token):
    parent = Path(item["repository"]) / ".local"
    return parent, parent / f"wifi-{token}", parent / "wifi-active.json"


def prepare(item, role, token):
    evidence = inspect(item, role)
    parent, directory, active = paths(item, token)
    parent.mkdir(mode=0o700, exist_ok=True)
    with lock(parent / "wifi.lock"):
        if active.exists():
            raise FileExistsError("a Wi-Fi attempt retains its lease; inspect it before retrying")
        directory.mkdir(mode=0o700)
        state = {
            "token": token,
            "role": role,
            "item": item,
            "evidence": evidence,
            "phase": "active",
        }
        atomic_json(directory / "lease.json", state)
        atomic_json(active, {"token": token})
    return state


def retained(item, role, token):
    parent, directory, active = paths(item, token)
    info = directory.lstat()
    if directory.is_symlink() or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise PermissionError("Wi-Fi lease must be private and owned by this account")
    state = read_json(directory / "lease.json", 65536)
    if (state["token"], state["role"], state["item"]) != (token, role, item):
        raise PermissionError("Wi-Fi lease ownership differs from the request")
    return parent, directory, active, state


def cleanup(item, role, token):
    parent, directory, active = paths(item, token)
    if not directory.exists():
        return {"state": "absent"}
    retained(item, role, token)
    with lock(directory / "lock"), lock(parent / "wifi.lock"):
        _, _, _, state = retained(item, role, token)
        if active.exists():
            if read_json(active, 4096) != {"token": token}:
                raise PermissionError("another Wi-Fi attempt owns the active lease")
            active.unlink()
        state["phase"] = "closed"
        atomic_json(directory / "lease.json", state)
    return {"state": "closed"}


def act(action, request, cancel):
    item, role = request["item"], request["role"]
    validate_item(role, item)
    if Path(item["repository"]).resolve() != ROOT.resolve():
        raise PermissionError("Wi-Fi helper checkout differs from the requested repository")
    token = Topology(request["token"]).token
    if action == "inspect":
        return inspect(item, role)
    if action == "prepare":
        return prepare(item, role, token)
    if action == "cleanup":
        return cleanup(item, role, token)
    if action != "exec":
        raise ValueError("unsupported Wi-Fi helper action")
    _, directory, _, state = retained(item, role, token)
    with lock(directory / "lock", shared=True):
        _, _, _, state = retained(item, role, token)
        if state["phase"] != "active" or inspect(item, role) != state["evidence"]:
            raise PermissionError("Wi-Fi configuration changed during collection")
        from src.physical_worker import _forward

        command = workload(physical_item(item), request["args"])
        if platform.system() == "Darwin":
            command = ("/usr/bin/caffeinate", "-i", *command)
        return run_command(
            command,
            timeout=180,
            limit=1024 * 1024,
            check=False,
            observe=_forward,
            stop=cancel,
        ).returncode
