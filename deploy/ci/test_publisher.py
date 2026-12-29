import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import publisher as p

SHA = "a" * 40
IMAGE = "sha256:" + "b" * 64
DIGEST = "sha256:" + "c" * 64


class Publisher(unittest.TestCase):
    def test_blob_integrity(self):
        data = b"test layer"
        descriptor = {"digest": p.checksum(data), "size": len(data)}
        self.assertEqual(p.checked(data, descriptor), data)
        for damaged in (b"Test layer", b"test"):
            with self.assertRaises(ValueError):
                p.checked(damaged, descriptor)
        with self.assertRaises(ValueError):
            p.blob_path("../outside")

    def test_ranged_upload_and_redirect_boundary(self):
        with patch.object(p.urllib.request, "build_opener") as client:
            opener = client.return_value
            reply = opener.open.return_value.__enter__.return_value
            reply.headers = {"Location": p.PREFIX + "/blobs/uploads/abc"}
            p.request(reply.headers["Location"], "synthetic", "PATCH", b"abc", offset=7)
            req = opener.open.call_args.args[0]
            self.assertEqual(req.get_header("Content-range"), "7-9")
            reply.headers = {
                "Location": "https://other.invalid" + p.PREFIX + "/blobs/uploads/id"
            }
            with self.assertRaises(ValueError):
                p.request(p.PREFIX + "/blobs/uploads/", "synthetic", "POST", b"")

    def test_tags(self):
        self.assertEqual(p.tag_for("3h.26", SHA), "v3h.26-" + SHA)
        for bad in ("latest/tag", "../secret", "a" * 65):
            with self.assertRaises(ValueError):
                p.tag_for(bad, SHA)
        with self.assertRaises(ValueError):
            p.tag_for("1", "short")

    def test_protection(self):
        records = [{"published": i, "digest": str(i), "tag": str(i)} for i in range(14)]
        self.assertEqual(p.retention(records, [], 40), [])
        self.assertEqual(p.retention(records, ["1"], 31 * 86400), ["3", "2", "0"])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "auth").write_bytes(b"synthetic:example")
        self.enterContext(patch.object(p, "STATE", self.root))
        self.enterContext(
            patch.object(
                p, "verify_image", return_value=(DIGEST, p.tag_for("3h.26", SHA))
            )
        )
        self.enterContext(patch("builtins.print"))
        self.docker = self.enterContext(patch.object(p, "docker"))
        self.upload = self.enterContext(patch.object(p, "upload"))
        self.pull = self.enterContext(patch.object(p, "pull"))
        self.manifest = self.enterContext(patch.object(p, "manifest"))

    def test_publish_verify_replay(self):
        self.manifest.side_effect = [
            None,
            (DIGEST, IMAGE),
            (DIGEST, IMAGE),
            (DIGEST, IMAGE),
        ]
        p.publish(SHA)
        p.publish(SHA, True)
        p.publish(SHA)
        records = json.loads((self.root / "releases.json").read_text())
        self.assertEqual([r["digest"] for r in records], [DIGEST])
        self.assertEqual(self.upload.call_count, 1)
        self.assertEqual(self.pull.call_count, 3)

    def test_conflicting_image(self):
        self.manifest.return_value = (IMAGE, DIGEST)
        with self.assertRaises(ValueError):
            p.publish(SHA)
        self.docker.assert_not_called()
        self.assertFalse((self.root / "releases.json").exists())

    def test_failed_pull(self):
        self.manifest.return_value = (DIGEST, IMAGE)
        self.pull.side_effect = OSError
        with self.assertRaises(OSError):
            p.publish(SHA)
        self.assertFalse((self.root / "releases.json").exists())

    def test_unknown_rollback(self):
        with self.assertRaises(ValueError):
            p.publish(SHA, True)
        self.manifest.assert_not_called()

    def test_rollback_rejects_retargeted_tag(self):
        self.manifest.return_value = (DIGEST, IMAGE)
        p.publish(SHA)
        self.docker.reset_mock()
        self.manifest.return_value = ("sha256:" + "d" * 64, IMAGE)
        with self.assertRaises(ValueError):
            p.publish(SHA, True)
        self.docker.assert_not_called()

    def test_registry_unavailable_never_pushes(self):
        self.manifest.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            p.publish(SHA)
        self.docker.assert_not_called()
