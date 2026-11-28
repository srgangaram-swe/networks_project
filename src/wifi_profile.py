"""Private two-Mac profiles and bounded SSH commands; no router configuration."""

from pathlib import Path

from src.foreground_io import endpoint
from src.physical_profile import _role, host_command, payload
from src.topology import Topology

ROLES = ("client", "server")


def validate_item(role, item):
    if role not in ROLES or not isinstance(item, dict):
        raise ValueError("Wi-Fi needs client and server endpoint objects")
    required = {"host", "repository", "interface", "address", "peer", "iperf3"}
    if not required <= item.keys() or not item.keys() <= required | {"ssh_config"}:
        raise ValueError("Wi-Fi endpoint fields differ from the private profile schema")
    _role(role, physical_item(item))
    for name in ("address", "peer"):
        address = endpoint(item[name], 42000, allow_isolated=True)[0]
        if address.startswith("127."):
            raise ValueError("Wi-Fi endpoints must use distinct private LAN addresses")
    if item["address"] == item["peer"]:
        raise ValueError("Wi-Fi endpoints must be different computers")


def physical_item(item):
    return {
        **{key: item[key] for key in ("host", "repository", "iperf3")},
        **({"ssh_config": item["ssh_config"]} if "ssh_config" in item else {}),
        "platform": "macos",
        "interfaces": {"eth0": item["interface"]},
    }


def validate_profile(raw):
    if not isinstance(raw, dict) or raw.keys() != {"schema_version", "roles"}:
        raise ValueError("Wi-Fi profile needs schema_version and roles")
    if type(raw["schema_version"]) is not int or raw["schema_version"] != 1:
        raise ValueError("unsupported Wi-Fi profile version")
    if not isinstance(raw["roles"], dict) or raw["roles"].keys() != set(ROLES):
        raise ValueError("Wi-Fi profile needs exactly two MacBooks")
    for role in ROLES:
        validate_item(role, raw["roles"][role])
    client, server = (raw["roles"][role] for role in ROLES)
    if client["host"] != "local" or server["host"] == "local":
        raise ValueError("launch Wi-Fi on the client Mac and use SSH for the server Mac")
    if (client["address"], client["peer"]) != (server["peer"], server["address"]):
        raise ValueError("Wi-Fi addresses and peer addresses must agree")
    return raw


def worker_command(profile, role, action, token, **details):
    Topology(token)
    item = profile["roles"][role]
    validate_item(role, item)
    root = Path(item["repository"])
    return host_command(
        item,
        (
            str(root / ".venv/bin/python"),
            str(root / "scripts/wifi_host.py"),
            action,
            "--request",
            payload({"role": role, "token": token, "item": item, **details}),
        ),
    )
