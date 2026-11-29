"""Explicit fixtures for native Wi-Fi contracts, not observed wireless measurements."""

from pathlib import Path

from src.artifacts import read_json

ROOT = Path(__file__).resolve().parents[1]
SOURCE = {"commit": "a" * 40, "tree_sha256": "b" * 64, "dirty": False}
TOKEN = "a" * 12


def profile(root):
    value = read_json(ROOT / "configs/wifi-profile.example.json")
    for item in value["roles"].values():
        item["repository"] = str(root)
    return value


def evidence(item, role):
    return {
        "platform": "Darwin",
        "network_host": ("c" if role == "client" else "d") * 64,
        "interface": item["interface"],
        "address": item["address"],
        "peer": item["peer"],
        "subnet": "192.168.1.0/24",
        "peer_route": {"interface": item["interface"]},
        "iperf3": "iperf 3.20",
        "kernel": "fixture",
        "source": SOURCE.copy(),
        "network_changes": False,
    }


def snapshot(value):
    return {
        "kind": "macos_wifi",
        "network_changes": False,
        "queue_verified": False,
        "endpoints": {role: evidence(item, role) for role, item in value["roles"].items()},
    }
