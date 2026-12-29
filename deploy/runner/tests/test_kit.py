"""Synthetic files and mocked OS interfaces only, even when run on Linux."""

import hashlib
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import runner as r


class Kit(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.stage = self.root / "fixtures"
        self.stage.mkdir()
        self.out = self.root / "preview"
        self.lock = {
            "versions": dict.fromkeys(
                ["runner", "engine", "buildx", "compose"], "1.2.3"
            ),
            "image": "git.lawipac.com/lawipac/test@sha256:" + "ac" * 32,
            "allow_ipv4": ["192.0.2.15"],
            "sha256": {},
        }
        for tool in r.TOOLS:
            data = ("fixture-" + tool).encode()
            (self.stage / tool).write_bytes(data)
            self.lock["sha256"][tool] = hashlib.sha256(data).hexdigest()
        self.save()
        block = patch.object(
            r.subprocess, "run", side_effect=AssertionError("real subprocess forbidden")
        )
        block.start()
        self.addCleanup(block.stop)

    def save(self):
        (self.stage / "lock.json").write_text(json.dumps(self.lock))

    def test_offline(self):
        r.main(["validate", str(self.stage)])
        r.render(self.stage, self.out)
        config = (self.out / "config.yaml").read_text()
        for term in [
            "capacity: 1",
            "insecure: false",
            "privileged: false",
            'docker_host: "-"',
            "valid_volumes: []",
            self.lock["image"],
        ]:
            self.assertIn(term, config)
        self.assertNotIn("token", config)
        budget = (self.out / "budget.conf").read_text()
        for term in [
            "MemoryMax=6G",
            "CPUQuota=300%",
            "IPAddressDeny=any",
            "IPAddressAllow=192.0.2.15",
        ]:
            self.assertIn(term, budget)
        for unit in r.UNITS:
            self.assertIn("ConditionUser=gitea-runner", (self.out / unit).read_text())
        self.assertFalse((self.out / ".runner").exists())

    def test_corrupt(self):
        (self.stage / "docker").write_text("tampered")
        with self.assertRaisesRegex(ValueError, "Digest"):
            r.main(["validate", str(self.stage)])

    def test_incomplete(self):
        (self.stage / "act_runner").unlink()
        with self.assertRaisesRegex(ValueError, "Missing"):
            r.render(self.stage, self.out)

    def test_access_policy(self):
        for address in [
            *r.FORBIDDEN,
            "0.0.0.0/0",
            "127.0.0.1",
            "169.254.169.254",
            "224.0.0.1",
            "::1",
            "8.8.8.8\nMemoryMax=infinity",
        ]:
            with self.subTest(address=address), self.assertRaises(ValueError):
                r.validate(dict(self.lock, allow_ipv4=[address]))

    def test_pin_policy(self):
        for change in [
            {"image": "docker:latest"},
            {"token": "forbidden"},
            {"sha256": {}},
            {"allow_ipv4": []},
            {"versions": dict(self.lock["versions"], runner="latest")},
        ]:
            with self.assertRaises(ValueError):
                r.validate(dict(self.lock, **change))

    def test_budget(self):
        def write(name, data):
            (self.root / name).write_text(data)

        for name, value in [
            ("cpu.max", "300000 100000"),
            ("memory.max", str(6 * 1024**3)),
            ("pids.max", "2048"),
            ("memory.swap.max", "0"),
        ]:
            write(name, value)
        with patch.object(
            r, "run", return_value="cgroup_inet_egress cgroup_inet_ingress"
        ):
            r.limits(self.root, 7777)
            write("memory.max", "max")
            with self.assertRaises(ValueError):
                r.limits(self.root, 7777)
            write("memory.max", str(6 * 1024**3))
        with (
            patch.object(r, "run", return_value=""),
            self.assertRaisesRegex(ValueError, "egress"),
        ):
            r.limits(self.root, 7777)

    def test_preflight_reserve(self):
        with (
            patch.object(r.platform, "system", return_value="Linux"),
            patch.object(r.platform, "machine", return_value="x86_64"),
            patch.object(
                r.platform,
                "freedesktop_os_release",
                create=True,
                return_value={"ID": "ubuntu", "VERSION_ID": "26.04"},
            ),
            patch.object(r.platform, "node", return_value="ubuntu-dev"),
            patch.object(Path, "exists", lambda p: "reboot-required" not in str(p)),
            patch.object(Path, "read_text", return_value="1"),
            patch.object(
                r.shutil, "disk_usage", return_value=Mock(free=r.MIN_FREE - 1)
            ),
            self.assertRaisesRegex(ValueError, "reserve"),
        ):
            r.preflight()

    def simulate(self, fail=False):
        home = self.root / "home"
        files = {name: self.root / "etc" / name for name in r.files(7777)}
        calls = []

        def recorder(*args):
            calls.append(args)
            if args[0] == "useradd":
                home.mkdir()
            return ""

        with (
            patch.dict(sys.modules, {"pwd": types.SimpleNamespace(getpwall=list)}),
            patch.object(r, "BASE", self.out),
            patch.object(r, "HOME", home),
            patch.object(r, "files", return_value=files),
            patch.object(r, "account", return_value=7777),
            patch.object(r, "run", side_effect=recorder),
            patch.object(r, "user", side_effect=recorder),
            patch.object(r, "verify", side_effect=ValueError("stop") if fail else None),
        ):
            if fail:
                with self.assertRaisesRegex(ValueError, "stop"):
                    r.provision(self.stage)
            else:
                r.provision(self.stage)
                with self.assertRaisesRegex(ValueError, "Existing"):
                    r.provision(self.stage)
            if fail:
                self.assertIn(("loginctl", "disable-linger", r.ACCOUNT), calls)
                self.assertIn(
                    (
                        "systemctl",
                        "--user",
                        "disable",
                        "--now",
                        "reader-disk.timer",
                        "reader-docker.service",
                    ),
                    calls,
                )
            self.assertTrue(all(path.exists() for path in files.values()))
            self.assertFalse(
                any("reader-runner.service" in c or "register" in c for c in calls)
            )
            self.assertIn(
                ("systemctl", "--user", "enable", "--now", "reader-docker.service"),
                calls,
            )
            self.assertEqual(
                ("systemctl", "--user", "enable", "--now", "reader-disk.timer")
                in calls,
                not fail,
            )

    def test_install_replay(self):
        self.simulate()

    def test_failed_verification(self):
        self.simulate(True)


if __name__ == "__main__":
    unittest.main()
