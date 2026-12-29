"""No daemon, live host, production storage or network required."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from agent import Agent, exclusive
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from feed import accept, finalize
from release import FIXED, sign, verify
from runtime import Compose, backup_review, reference, snapshot


class Simulation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.key = Ed25519PrivateKey.generate()
        self.host = Mock()
        self.host.dependencies.return_value = {"Miniflux": True, "English": True}
        self.host.idle.return_value = True
        self.now = 1800000000
        self.agent = Agent(
            self.root / "deployment", self.key.public_key(), self.host, lambda: self.now
        )
        self.first = self.release(1)
        self.second = self.release(2)
        self.agent.initialize(self.first)
        self.agent.run("resume")
        self.host.reset_mock()

    def release(self, n, success=True, **changes):
        record = {
            **FIXED,
            "sequence": n,
            "run": n,
            "version": "3h.26",
            "revision": f"{n:040x}",
            "digest": f"sha256:{n:064x}",
            "automatic": True,
            "rollback_compatible": True,
            "migration": "none",
            "rehearsed": False,
            "schema": 1,
            "from_schema": 1,
            **changes,
        }
        receipt = {
            "sha": record["revision"],
            "digest": record["digest"],
            "tag": "v3h.26-" + record["revision"],
        }
        run = {
            "id": n,
            "status": "success" if success else "failed",
            "ref": "refs/heads/main",
            "commit_sha": record["revision"],
            "repository": "lawipac/news-intelligence-reader",
        }
        return sign(record, self.key, receipt, run)

    def test_identity(self):
        for field, value in (
            ("image", "other.invalid/reader"),
            ("branch", "dev"),
            ("digest", "invalid"),
            ("automatic", 1),
            ("ci", "failed"),
        ):
            with self.assertRaises(ValueError):
                self.release(2, **{field: value})
        with self.assertRaises(ValueError):
            self.release(2, False)
        with self.assertRaises(InvalidSignature):
            verify(self.first, Ed25519PrivateKey.generate().public_key())
        self.second["release"]["sequence"] = 99
        with self.assertRaises(InvalidSignature):
            self.agent.run("update", self.second)
        self.host.start.assert_not_called()

    def test_signed_handoff(self):
        out = self.root / "publisher.json"
        inbox = self.root / "stable.json"
        record = self.second["release"]
        receipt = {
            "sha": record["revision"],
            "tag": "v3h.26-" + record["revision"],
            "digest": record["digest"],
        }
        run = {
            "status": "success",
            "repository": "lawipac/news-intelligence-reader",
            "commit_sha": record["revision"],
            "ref": "refs/heads/main",
            "id": 2,
        }
        finalize(record, receipt, run, self.key, out)
        envelope = json.loads(out.read_bytes())
        self.assertTrue(accept(envelope, self.key.public_key(), inbox))
        self.assertFalse(accept(envelope, self.key.public_key(), inbox))
        with self.assertRaises(ValueError):
            accept(self.first, self.key.public_key(), inbox)
        self.assertEqual(
            self.agent.run("poll", json.loads(inbox.read_bytes())), "healthy"
        )

    def test_digest_or_disk_rejection_before_stop(self):
        for problem in (RuntimeError("wrong digest"), OSError("storage")):
            self.host.preflight.side_effect = problem
            self.assertEqual(self.agent.run("poll", self.second), "failed")
        self.host.backup.assert_not_called()
        self.host.start.assert_not_called()

    def test_health_failure_after_start(self):
        self.host.health.side_effect = [RuntimeError("missing assets"), None]
        self.assertEqual(self.agent.run("poll", self.second), "rolled-back")
        self.host.observe.assert_not_called()
        self.assertEqual(
            self.agent.run("status")["failed"], [self.second["release"]["digest"]]
        )

    def test_death_during_backup(self):
        self.host.backup.side_effect = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.agent.run("poll", self.second)
        self.assertEqual(self.agent.run("poll"), "failed")
        self.host.start.assert_called_once_with(self.first["release"])

    def test_policy(self):
        for changes in (
            {"migration": "manual"},
            {"schema": 2},
            {"automatic": False},
            {"rollback_compatible": False},
            {"migration": "additive", "schema": 2},
            {"from_schema": 3},
        ):
            self.assertEqual(
                self.agent.run("poll", self.release(2, **changes)), "blocked"
            )
        safe = self.release(2, migration="additive", schema=2, rehearsed=True)
        self.assertEqual(self.agent.run("dry-run", safe), "eligible")
        self.assertFalse(self.host.mock_calls)

    def test_automatic_and_rollback(self):
        self.assertEqual(self.agent.run("poll", self.second), "healthy")
        self.assertEqual(self.agent.run("poll", self.second), "healthy")
        self.host.backup.assert_called_once()
        with self.assertRaises(ValueError):
            self.agent.run("poll", self.first)
        self.assertEqual(self.agent.run("rollback"), "rolled-back")
        self.assertEqual(self.agent.run("poll", self.second), "failed")
        self.assertEqual(self.agent.run("status")["current"], self.first["release"])
        self.assertEqual(self.agent.run("poll", self.release(3)), "healthy")

    def test_busy_and_race(self):
        self.host.idle.side_effect = [False, True, False, True, True]
        self.assertEqual(self.agent.run("poll", self.second), "deferred")
        self.now += 1801
        self.assertEqual(self.agent.run("poll", self.second), "overdue")
        self.host.drain.assert_called_with(False)
        self.host.backup.assert_not_called()
        self.assertEqual(self.agent.run("poll", self.second), "healthy")

    def test_lock_and_pause(self):
        with exclusive(self.root / ".maintenance.lock"), self.assertRaises(OSError):
            self.agent.run("update", self.second)
        self.agent.run("pause")
        self.assertEqual(self.agent.run("poll", self.second), "paused")
        self.assertFalse(self.host.mock_calls)

    def test_backup_failure(self):
        self.host.backup.side_effect = OSError("disk full")
        self.assertEqual(self.agent.run("poll", self.second), "failed")
        self.host.start.assert_called_once_with(self.first["release"])
        self.assertFalse(self.agent.run("status")["failed"])

    def test_dependency_outage_does_not_revert_image(self):
        self.host.dependencies.side_effect = [
            {"Miniflux": True},
            {"Miniflux": True, "Mandarin": False},
        ]
        self.assertEqual(self.agent.run("poll", self.second), "degraded")
        self.host.start.assert_called_once_with(self.second["release"])
        self.assertEqual(self.agent.run("status")["current"], self.second["release"])

    def test_failed_candidate(self):
        self.host.observe.side_effect = RuntimeError("unstable")
        self.assertEqual(self.agent.run("update", self.second), "rolled-back")
        self.assertEqual(self.agent.run("poll", self.second), "failed")
        self.host.start.assert_called_with(self.first["release"])
        self.assertEqual(self.host.start.call_count, 2)

    def test_failed_recovery(self):
        self.host.start.side_effect = RuntimeError("cannot start")
        self.assertEqual(self.agent.run("poll", self.second), "blocked")
        self.assertEqual(self.agent.run("resume"), "blocked")
        self.assertTrue(self.agent.run("status")["paused"])
        self.assertEqual(self.agent.run("poll", self.release(3)), "blocked")
        self.assertEqual(self.host.start.call_count, 2)

    def test_power_loss(self):
        self.host.start.side_effect = [KeyboardInterrupt(), None]
        with self.assertRaises(KeyboardInterrupt):
            self.agent.run("poll", self.second)
        restarted = Agent(self.root / "deployment", self.key.public_key(), self.host)
        self.assertEqual(restarted.run("poll"), "rolled-back")
        self.host.start.assert_called_with(self.first["release"])
        self.assertEqual(restarted.run("status")["phase"], "idle")

    def test_offline_compose(self):
        run = Compose(self.root)
        run.docker = Mock()
        run.compose = Mock()
        run.space = Mock()
        run.health = Mock()
        old = self.first["release"]
        new = self.second["release"]
        run.docker.return_value = json.dumps(
            [
                {
                    "Os": "linux",
                    "Architecture": "amd64",
                    "Config": {
                        "User": "10001:10001",
                        "Labels": {
                            "org.opencontainers.image.revision": new["revision"]
                        },
                    },
                }
            ]
        )
        run.preflight(old, new)
        self.assertIn("--network=none", run.docker.call_args.args)
        env = self.root / ".env"
        env.write_text("READER_IMAGE=example\nOTHER=preserve\n")
        run.compose.return_value = reference(new)
        run.start(new)
        self.assertIn("OTHER=preserve", env.read_text())
        self.assertIn("--no-deps", run.compose.call_args.args)
        self.assertEqual(run.compose.call_args.args[-1], "reader")
        run.docker.return_value = run.docker.return_value.replace("amd64", "arm64")
        with self.assertRaises(RuntimeError):
            run.preflight(old, new)

    def test_health_window_and_restart(self):
        run = Compose(self.root)
        record = self.second["release"]
        run.compose = Mock(return_value="test-reader")
        run.probe = Mock()
        run.docker = Mock(
            side_effect=lambda *args: {
                "{{json .State}}": '{"Running":true,"Health":{"Status":"healthy"}}',
                "{{.Config.Image}}": reference(record),
                "{{.RestartCount}}": "0",
            }[args[2]]
        )
        with patch("runtime.time.sleep") as sleep:
            run.observe(record)
            self.assertEqual(sleep.call_count, 10)
            sleep.assert_called_with(30)
            self.assertEqual(run.probe.call_count, 10)
            run.docker.side_effect = [
                '{"Running":true,"Health":{"Status":"healthy"}}',
                reference(record),
                "1",
            ]
            with self.assertRaises(RuntimeError):
                run.observe(record)
        run.docker.side_effect = ['{"Running":false}']
        with self.assertRaises(RuntimeError):
            run.health(record)

    def test_disk_and_copy(self):
        for sub in ("data", "secrets"):
            (self.root / sub).mkdir()
        for name in (
            "data/queue.sqlite",
            "data/sample.wav",
            "secrets/key",
            ".env",
            "compose.yaml",
        ):
            (self.root / name).write_text("synthetic")
        with (
            patch("runtime.shutil.disk_usage", return_value=Mock(free=0)),
            self.assertRaises(RuntimeError),
        ):
            Compose(self.root).space()
        a = snapshot(self.root)
        (self.root / "data/queue.sqlite").write_text("updated")
        b = snapshot(self.root)
        self.assertTrue(os.path.samefile(a / "data/sample.wav", b / "data/sample.wav"))
        self.assertEqual((a / "data/queue.sqlite").read_text(), "synthetic")
        self.assertEqual((b / "data/queue.sqlite").read_text(), "updated")
        (self.root / "data/sample.wav").write_text("new")
        self.assertEqual((a / "data/sample.wav").read_text(), "synthetic")

    def test_weekly_and_recent_retention(self):
        paths = [
            self.root / f"agent-{(1700000000 + week * 604800) * 10**9}"
            for week in range(13)
        ]
        self.assertEqual(backup_review(paths), [paths[1].name, paths[0].name])
