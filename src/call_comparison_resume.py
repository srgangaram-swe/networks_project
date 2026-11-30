"""Explicit continuation into a fresh directory, preserving validated phases."""

import shutil
from dataclasses import asdict
from pathlib import Path

from src.artifacts import atomic_json, digest, read_json
from src.call_comparison import KIND, validate_trial


def prepare_resume(previous: Path, output: Path, current_plan):
    """Copy the completed prefix byte for byte; never edit the original campaign.

    A continuation may change only source provenance, not the recorded design.
    The operator explicitly selects this path after reviewing a stopped run.
    Copying costs O(bytes retained), with bounded per-file copy buffers.
    """
    old = read_json(previous / "plan.json")
    status = read_json(previous / "status.json")
    progress = read_json(previous / "collection/progress.json")
    if old.get("kind") != KIND or status.get("state") not in {"failed", "cancelled"}:
        raise ValueError("resume requires a stopped call-comparison campaign")
    keys = ("schema_version", "kind", "topology", "seed", "matching", "differences")
    if any(old[k] != current_plan[k] for k in keys):
        raise ValueError("continuation changes the recorded comparison design")
    cells = old["cells"]
    if len(cells) != len(current_plan["cells"]) or any(
        (a["block"], a["configuration"]) != (b["block"], b["configuration"])
        for a, b in zip(cells, current_plan["cells"], strict=True)
    ):
        raise ValueError("continuation changes the recorded comparison schedule")
    attempts = progress["attempts"]
    if not 1 <= len(attempts) <= len(cells):
        raise ValueError("invalid continuation attempt count")
    completed = []
    for i, attempt in enumerate(attempts):
        if attempt["state"] != "completed":
            if i != len(attempts) - 1:
                raise ValueError("continuation requires a completed prefix")
            break
        _validate_retained(previous, i, attempt, cells[i], old)
        completed.append(attempt)
    if len(completed) == len(cells):
        raise ValueError("all comparison phases are already completed")
    collection = output / "collection"
    collection.mkdir(mode=0o700)
    for i, attempt in enumerate(completed):
        name = attempt["directory"]
        shutil.copytree(previous / "collection" / name, collection / name)
        current_plan["cells"][i]["retained_source"] = cells[i].get("retained_source", old["source"])
    receipt = {
        "previous_directory": str(previous.resolve()),
        "previous_plan_sha256": digest(previous / "plan.json"),
        "previous_progress_sha256": digest(previous / "collection/progress.json"),
        "previous_status": status,
        "retained_phases": len(completed),
        "previous_progress": progress,
        "previous_plan": old,
        "reason": (
            "explicit continuation; stopped and failed evidence remains in its original directory"
        ),
    }
    current_plan["continuation"] = {
        "receipt_sha256": None,
        "retained_phases": len(completed),
    }
    atomic_json(output / "continuation.json", receipt)
    current_plan["continuation"]["receipt_sha256"] = digest(output / "continuation.json")
    atomic_json(collection / "progress.json", {"attempts": completed})
    return completed


def _validate_retained(previous, index, attempt, cell, plan):
    name = f"trial-{index + 1:03d}"
    if attempt["directory"] != name or attempt["block"] != cell["block"]:
        raise ValueError("retained phase does not match the schedule")
    directory = previous / "collection" / name
    manifest, config, _ = validate_trial(directory, cell["configuration"])
    if (
        manifest["state"] != "completed"
        or manifest["source"] != cell.get("retained_source", plan["source"])
        or attempt["configuration"] != asdict(config)
        or digest(directory / "manifest.json") != attempt["manifest_sha256"]
    ):
        raise ValueError("retained phase provenance or ledger mismatch")
