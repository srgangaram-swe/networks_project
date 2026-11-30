import copy
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

from src import call_comparison as cc
from src import call_comparison_resume as resume
from src.artifacts import atomic_json, digest, read_json
from src.pipeline import run
from src.telemetry import Telemetry
from tests.comparison_support import bundle, source


class ResumeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.old = self.root / "old"
        self.old.mkdir()
        with patch.object(cc, "source_identity", return_value=source()):
            self.plan = cc.comparison_plan("loopback", blocks=2, seconds=1)
        # The fixture retains one unloaded call phase at the front of its plan.
        first = next(c for c in self.plan["cells"] if not c["configuration"]["flows"])
        self.plan["cells"].remove(first)
        self.plan["cells"].insert(0, first)
        (self.old / "collection").mkdir()
        transport = first["configuration"]["transport"]
        result = bundle(self.old / "collection/trial-001", transport)
        self.attempt = {
            **first,
            "directory": "trial-001",
            "state": "completed",
            "manifest_sha256": digest(result.directory / "manifest.json"),
        }
        self.progress = {
            "attempts": [
                self.attempt,
                {
                    **self.plan["cells"][1],
                    "directory": "trial-002",
                    "state": "failed",
                },
            ]
        }
        atomic_json(self.old / "plan.json", self.plan)
        atomic_json(self.old / "status.json", {"state": "failed"})
        atomic_json(self.old / "collection/progress.json", self.progress)
        self.output = self.root / "new"
        self.output.mkdir()

    def test_copy_is_identical_and_continuation_skips_completed_prefix(self):
        original = digest(self.old / "collection/trial-001/manifest.json")
        stop = Event()
        with patch.object(
            cc, "run_comparison_trial", side_effect=ValueError("next phase")
        ) as trial:
            with self.assertRaisesRegex(ValueError, "next phase"):
                cc.collect_comparison(
                    self.output, self.plan, None, stop, Telemetry(self.output), previous=self.old
                )
        self.assertEqual(trial.call_args.args[0].name, "trial-002")
        self.assertEqual(digest(self.output / "collection/trial-001/manifest.json"), original)
        self.assertEqual(digest(self.old / "collection/trial-001/manifest.json"), original)
        self.assertEqual(self.plan["cells"][0]["retained_source"], source())
        self.assertEqual(read_json(self.output / "continuation.json")["retained_phases"], 1)

    def test_resume_rejects_changed_design_and_corrupt_prefix(self):
        cases = [
            ("plan.json", {**self.plan, "kind": "wrong"}),
            ("status.json", {"state": "completed"}),
            ("plan.json", {**self.plan, "seed": 9}),
            ("plan.json", {**self.plan, "cells": []}),
            ("collection/progress.json", {"attempts": []}),
            (
                "collection/progress.json",
                {"attempts": [{**self.attempt, "state": "failed"}, self.attempt]},
            ),
            (
                "collection/progress.json",
                {"attempts": [{**self.attempt, "directory": "../escape"}]},
            ),
            (
                "collection/progress.json",
                {"attempts": [{**self.attempt, "manifest_sha256": "0" * 64}]},
            ),
        ]
        originals = {name: read_json(self.old / name) for name, _ in cases}
        for name, value in cases:
            atomic_json(self.old / name, value)
            with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                resume.prepare_resume(self.old, self.output, copy.deepcopy(self.plan))
            atomic_json(self.old / name, originals[name])
        with self.assertRaisesRegex(ValueError, "resume requires"):
            run(self.root / "bad", "local", resume_comparison=self.old)

    def test_zero_completed_and_already_completed_are_distinct(self):
        atomic_json(
            self.old / "collection/progress.json",
            {"attempts": [{**self.attempt, "state": "failed"}]},
        )
        kept = resume.prepare_resume(self.old, self.output, copy.deepcopy(self.plan))
        self.assertEqual(kept, [])
        atomic_json(
            self.old / "collection/progress.json",
            {"attempts": [{**self.attempt} for _ in self.plan["cells"]]},
        )
        with patch.object(resume, "_validate_retained"):
            with self.assertRaisesRegex(ValueError, "already completed"):
                resume.prepare_resume(self.old, self.root / "other", copy.deepcopy(self.plan))
