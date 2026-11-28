"""Coordinate native Wi-Fi endpoints using bounded, unprivileged helper leases."""

from pathlib import Path

from src.artifacts import parse_json
from src.processes import run_command
from src.run_bundle import source_identity
from src.trial import ROOT
from src.wifi_profile import ROLES, validate_profile, worker_command


def inspections(profile, token):
    return {
        role: parse_json(
            run_command(worker_command(profile, role, "inspect", token), timeout=30).stdout
        )
        for role in ROLES
    }


def preflight(profile, token="012345abcdef"):
    validate_profile(profile)
    expected = source_identity(ROOT)
    if expected["dirty"]:
        raise ValueError("Wi-Fi collection requires a clean committed checkout")
    evidence = inspections(profile, token)
    if evidence["client"]["network_host"] == evidence["server"]["network_host"]:
        raise ValueError("Wi-Fi collection requires two different MacBooks")
    for role, result in evidence.items():
        if result["source"] != expected:
            raise ValueError(
                f"{role} source differs; use the same clean tested commit on both Macs"
            )
    if evidence["client"]["subnet"] != evidence["server"]["subnet"]:
        raise ValueError("the MacBooks must be on the same private Wi-Fi subnet")
    return evidence


class WifiBackend:
    def __init__(self, profile, token):
        self.profile = validate_profile(profile)
        self.token = token
        self.client_address = profile["roles"]["client"]["address"]
        self.server_address = profile["roles"]["server"]["address"]
        self.prepared = []

    def setup(self):
        preflight(self.profile, self.token)
        for role in ROLES:
            self.prepared.append(role)
            run_command(worker_command(self.profile, role, "prepare", self.token), timeout=30)

    def command(self, role, args):
        if role not in self.prepared:
            raise RuntimeError("Wi-Fi endpoint has not been prepared")
        item = self.profile["roles"][role]
        if len(args) > 1 and Path(args[1]).name in {"foreground.py", "rpc.py"}:
            root = Path(item["repository"])
            args = (
                str(root / ".venv/bin/python"),
                str(root / "scripts" / Path(args[1]).name),
                *args[2:],
            )
        if args[0] == "iperf3":
            args = (item["iperf3"], *args[1:])
        return worker_command(self.profile, role, "exec", self.token, args=list(args))

    def snapshot(self):
        return {
            "kind": "macos_wifi",
            "network_changes": False,
            "queue_verified": False,
            "endpoints": inspections(self.profile, self.token),
        }

    def close(self):
        errors = []
        for role in self.prepared[::-1]:
            try:
                run_command(worker_command(self.profile, role, "cleanup", self.token), timeout=45)
            except (OSError, ValueError, RuntimeError) as error:
                errors.append(f"{role}: {error}")
        if errors:
            raise RuntimeError("Wi-Fi cleanup incomplete; retain leases: " + "; ".join(errors))
        self.prepared.clear()
