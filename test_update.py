import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import shabi_update as u
from build import merge
from test_build import BASE

NEW = merge(BASE, {"stream-antigravity": ["a.com"], "stream-netflix": ["b.com"]})


class UpdateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for key, path in dict(ROOT=root, DB=root/"geosite.db", OLD=root/".geosite.previous",
                              BIN=root/"bin"/"tool", UNITS=root).items():
            p = patch.object(u, key, path)
            p.start()
            self.addCleanup(p.stop)
        u.DB.write_bytes(BASE)
        for name in ["poke.json", "poke.yml"]:
            (root/name).write_text("{}")
        self.stage = root/"stage"
        self.stage.mkdir()
        self.calls = []
        self.bad = None

        def mock(*args, **kwargs):
            self.calls.append(args)
            if args[0] == "curl":
                target = Path(args[-2])
                if target.suffix == ".db":
                    target.write_bytes(NEW)
                else:
                    import hashlib
                    h = hashlib.sha256(NEW).hexdigest()
                    target.write_text(("0"*64 if self.bad == "hash" else h)+"  geosite.db\n")
            if args[1] == "check" and self.bad == "config":
                raise RuntimeError("invalid")
            if args[1] == "show" and "ActiveState" in args:
                return getattr(self, "state", "active")
            if args[1] == "show":
                if self.bad == "crash" and u.DB.read_bytes() == NEW:
                    return str(len(self.calls))
                return "321"
            return ""
        for p in (patch.object(u, "run", mock), patch.object(u.time, "sleep")):
            p.start()
            self.addCleanup(p.stop)

    def test_preflight(self):
        u.apply(self.stage, "check")
        self.assertEqual(u.DB.read_bytes(), BASE)
        self.assertFalse(any(c[0] == "systemctl" for c in self.calls))

    def test_failures(self):
        for reason in ("hash", "config", "crash"):
            self.bad = reason
            with self.assertRaises((RuntimeError, ValueError)):
                u.apply(self.stage, "update")
            self.assertEqual(u.DB.read_bytes(), BASE)

    def test_update_and_rollback(self):
        u.apply(self.stage, "install")
        u.install()
        self.assertTrue((u.UNITS/u.TIMER).exists())
        self.assertEqual(u.DB.read_bytes(), NEW)
        self.assertEqual(u.OLD.read_bytes(), BASE)
        self.calls.clear()
        u.apply(self.stage, "update")
        self.assertFalse(any(c[1] == "restart" for c in self.calls))
        u.apply(self.stage, "rollback")
        self.assertEqual(u.DB.read_bytes(), BASE)

    def test_first_install_stopped(self):
        self.state = "inactive"
        u.DB.unlink()
        u.apply(self.stage, "install")
        self.assertEqual(u.DB.read_bytes(), NEW)
        u.apply(self.stage, "install")
        self.assertFalse(u.OLD.exists())
        self.assertFalse(any(c[1] == "restart" for c in self.calls))
