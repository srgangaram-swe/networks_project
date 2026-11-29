"""Independent endpoint and provenance checks for unshaped Wi-Fi bundles."""

import ipaddress
import re

from src.foreground_io import endpoint


def validate_snapshot(raw, capture):
    if not isinstance(raw, dict) or raw.keys() != {
        "kind",
        "network_changes",
        "queue_verified",
        "endpoints",
    }:
        raise ValueError("Wi-Fi evidence needs two endpoint snapshots")
    if (
        raw["kind"] != "macos_wifi"
        or raw["network_changes"] is not False
        or raw["queue_verified"] is not False
    ):
        raise ValueError("Wi-Fi must not claim router or queue configuration")
    endpoints = raw["endpoints"]
    if not isinstance(endpoints, dict) or endpoints.keys() != {"client", "server"}:
        raise ValueError("Wi-Fi evidence needs exactly two endpoints")
    for role, expected, peer in (
        ("client", capture["bind"], capture["peer"]),
        ("server", capture["peer"], capture["bind"]),
    ):
        validate_endpoint(endpoints[role], expected, peer)
    if endpoints["client"]["network_host"] == endpoints["server"]["network_host"]:
        raise ValueError("Wi-Fi evidence needs two distinct hosts")
    if endpoints["client"]["subnet"] != endpoints["server"]["subnet"]:
        raise ValueError("Wi-Fi endpoint evidence describes different subnets")
    if capture["bind"][1] != 42001 or capture["peer"][1] != 42000:
        raise ValueError("Wi-Fi foreground ports differ from the contract")


def validate_endpoint(item, expected, peer):
    address = endpoint(item["address"], 42000, allow_isolated=True)[0]
    if ipaddress.IPv4Address(address).is_loopback:
        raise ValueError("Wi-Fi evidence cannot describe loopback")
    if (address, item["peer"]) != (expected[0], peer[0]):
        raise ValueError("Wi-Fi capture endpoints differ from retained interface evidence")
    if item["platform"] != "Darwin" or item["network_changes"] is not False:
        raise ValueError("Wi-Fi endpoints must be native unmodified Macs")
    if item["peer_route"].get("interface") != item["interface"]:
        raise ValueError("Wi-Fi evidence routes the peer through another interface")
    if not isinstance(item["network_host"], str) or not re.fullmatch(
        "[0-9a-f]{64}", item["network_host"]
    ):
        raise ValueError("Wi-Fi endpoint host identity is invalid")
    subnet = ipaddress.IPv4Network(item["subnet"])
    for value in (address, item["peer"]):
        ip = ipaddress.IPv4Address(value)
        if ip not in subnet or ip in (subnet.network_address, subnet.broadcast_address):
            raise ValueError("Wi-Fi endpoint evidence needs usable addresses in its subnet")


def validate_source_snapshots(artifacts, manifest):
    before = artifacts["queues-before.json"]["endpoints"]
    after = artifacts["queues-after.json"]["endpoints"]
    if before != after:
        raise ValueError("Wi-Fi endpoint configuration changed during collection")
    for item in before.values():
        if item["source"] != manifest["source"] or item["source"]["dirty"]:
            raise ValueError("Wi-Fi endpoint sources differ from the recorded clean source")
