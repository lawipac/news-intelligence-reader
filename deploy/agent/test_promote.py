import json
import unittest
from unittest.mock import patch

import promote


class Evidence(unittest.TestCase):
    def setUp(self):
        sha = "a" * 40
        self.row = {
            "id": 12,
            "status": "completed",
            "conclusion": "success",
            "head_sha": sha,
            "head_branch": "main",
            "event": "push",
            "path": "reader.yml@refs/heads/main",
            "repository": {"full_name": promote.REPO},
        }
        self.job = dict(
            self.row,
            run_id=12,
            name="reader",
            runner_id=1,
            runner_name="ubuntu-dev-reader-01",
        )
        self.sha = sha
        self.policy = promote.POLICY.copy()
        self.ledger = [{"sha": sha, "digest": "sha256:" + "1" * 64}]
        self.head = sha
        self.workflow = b"fixture"

    def get(self, path):
        if path == "branches/main":
            return {"commit": {"id": self.head}}
        if path.endswith("/jobs"):
            return {"jobs": [self.job]}
        if path.startswith("actions/"):
            return {"workflow_runs": [self.row]}
        if "reader.yml" in path:
            return self.workflow
        if "policy.json" in path:
            return json.dumps(self.policy)
        return b"3h.26"

    def run_check(self, floor=11):
        import hashlib

        with patch.object(promote, "WORKFLOW", hashlib.sha256(b"fixture").hexdigest()):
            return promote.candidate(self.get, lambda: self.ledger, floor)

    def test_success(self):
        self.assertEqual(self.run_check()[0]["sequence"], 12)
        self.assertIsNone(self.run_check(12))

    def test_run(self):
        for k in ("head_sha", "head_branch", "event", "path", "status", "conclusion"):
            with patch.dict(self.row, {k: "wrong"}):
                self.assertIsNone(self.run_check())

    def test_job(self):
        for k in (
            "runner_id",
            "runner_name",
            "run_id",
            "conclusion",
            "head_sha",
            "name",
        ):
            with patch.dict(self.job, {k: "wrong"}), self.assertRaises(ValueError):
                self.run_check()

    def test_policy(self):
        for k, v in [
            ("automatic", False),
            ("migration", "manual"),
            ("schema", True),
            ("schema", 2),
        ]:
            with patch.dict(self.policy, {k: v}), self.assertRaises(ValueError):
                self.run_check()

    def test_untrusted(self):
        self.ledger *= 2
        with self.assertRaises(ValueError):
            self.run_check()
        self.workflow = b"changed"
        with self.assertRaisesRegex(ValueError, "workflow"):
            self.run_check()
