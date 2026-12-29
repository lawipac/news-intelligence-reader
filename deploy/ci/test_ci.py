import io
import tarfile
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import dispatcher
import stage


class Pipeline(unittest.TestCase):
    def test_only_exact_branch(self):
        request = "refs/heads/main\n" + "a" * 40 + "\n" + "x" * 20
        self.assertEqual(dispatcher.validate(request, "main")[0], "a" * 40)
        for invalid in (
            request.replace("main", "other"),
            request.replace("a" * 40, "HEAD"),
            request + "\nextra",
        ):
            with self.assertRaises(ValueError):
                dispatcher.validate(invalid, "main")
        with patch.object(
            dispatcher, "fetch", return_value=b'{"commit":{"id":"other"}}'
        ) as get:
            with self.assertRaises(ValueError):
                dispatcher.source(request, "main", None)
            get.assert_called_once()

    def test_archive(self):
        for path in (
            "root/../outside",
            "root/backend/app/link.py",
            "root/.env",
            "root/backend/app/sample.py",
        ):
            stream = io.BytesIO()
            with tarfile.open(fileobj=stream, mode="w:gz") as tar:
                info = tarfile.TarInfo(path)
                if "link" in path:
                    info.type = tarfile.SYMTYPE
                tar.addfile(info)
            with TemporaryDirectory() as t:
                if ".." in path or "link" in path:
                    with self.assertRaises(ValueError):
                        dispatcher.extract(stream.getvalue(), Path(t))
                else:
                    dispatcher.extract(stream.getvalue(), Path(t))
                    self.assertEqual(
                        (Path(t) / path[5:]).exists(), path.endswith(".py")
                    )

    def test_locks(self):
        root = Path(__file__).resolve().parents[2]
        self.assertGreater(len(list(stage.inputs(root))), 100)
        with TemporaryDirectory() as t:
            lock = Path(t) / "frontend/package-lock.json"
            lock.parent.mkdir()
            lock.write_text("changed")
            with self.assertRaises(ValueError):
                dispatcher.prepare(Path(t), root)

    def test_build_failure_stops_before_smoke(self):
        with TemporaryDirectory() as t:
            (Path(t) / "deploy").mkdir()
            (Path(t) / "deploy/VERSION").write_text("test")
            with patch.object(dispatcher, "docker", side_effect=OSError) as docker:
                with self.assertRaises(OSError):
                    dispatcher.build(Path(t), "a" * 40)
                docker.assert_called_once()
                self.assertIn("--network=none", docker.call_args.args)
