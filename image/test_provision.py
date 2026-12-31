"""Run with python3 -B test_provision.py as an unprivileged user."""
import contextlib
import io
from pathlib import Path
import secrets
import stat
import tempfile
import unittest
from unittest.mock import patch

import provision


class FirstBoot(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.boot = self.root / "boot/firmware"
        self.boot.mkdir(parents=True)
        (self.root / "etc").mkdir()
        (self.root / "run").mkdir()
        self.setup = self.root / "etc/lanreader/setup"
        self.key = self.root / "etc/lanreader/key"
        self.flag = self.boot / "TALKBOX-OFF.TXT"
        self.power = self.root / "run/lanreader-poweroff"
        self.note = self.boot / "TALKBOX.TXT"
        self.issue = self.root / "etc/issue.d/90-talkbox.issue"
        self.marker = self.root / "var/lib/private/lanreader/paired"

    def execute(self, action="init"):
        def fake_command(args, **kwargs):
            if args == ["/usr/local/bin/lanreaderctl", "init"]:
                if not self.key.exists():
                    provision.replace(self.key, secrets.token_urlsafe(24))
            else:
                self.assertEqual(args, ["/usr/sbin/agetty", "--reload"])

        out = io.StringIO()
        with patch.object(provision.subprocess, "run", side_effect=fake_command), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            provision.provision(action, self.root)
        self.assertFalse(out.getvalue())

    def test_provision_reboot_pair_reboot(self):
        self.execute()
        self.assertFalse(self.power.exists())
        self.assertEqual(stat.S_IMODE(self.setup.stat().st_mode), 0o600)
        code, key = self.setup.read_text().strip(), self.key.read_text()
        self.assertRegex(code, r"^pair-[A-Za-z0-9_-]{24}$")
        self.assertNotEqual(key.strip(), code)
        for path in (self.note, self.issue):
            self.assertIn(code, path.read_text())
            self.assertNotIn(key.strip(), path.read_text())
        self.execute()
        self.assertEqual(self.setup.read_text().strip(), code)
        self.marker.parent.mkdir(parents=True)
        self.marker.touch()
        self.execute("cleanup")
        self.assertEqual(self.setup.read_text(), "")
        self.assertFalse(self.issue.exists())
        self.assertFalse(self.note.exists())
        self.marker.unlink()
        self.execute()
        self.assertEqual(self.key.read_text(), key)
        self.assertEqual(self.setup.read_text(), "")

    def test_first_boot_poweroff_once(self):
        self.flag.touch()
        self.execute()
        self.assertTrue(self.power.exists())
        self.assertFalse(self.flag.exists())
        self.power.unlink()
        self.execute()
        self.assertFalse(self.power.exists())

    def test_nonempty_flag_and_missed_cleanup(self):
        self.flag.write_text("preserve")
        self.execute()
        self.assertFalse(self.power.exists())
        self.assertTrue(self.flag.exists())
        self.marker.parent.mkdir(parents=True)
        self.marker.touch()
        self.execute()
        self.assertEqual(self.setup.read_text(), "")
        self.assertFalse(self.note.exists())
        self.assertFalse(self.issue.exists())

    def test_symlinks(self):
        self.setup.parent.mkdir()
        victim = self.root / "unrelated"
        victim.write_text("keep")
        self.setup.symlink_to(victim)
        with self.assertRaises(RuntimeError):
            self.execute()
        self.setup.unlink()
        self.note.symlink_to(victim)
        self.execute()
        self.assertFalse(self.note.is_symlink())
        self.assertEqual(victim.read_text(), "keep")

    def test_missing_boot(self):
        with patch.object(provision, "mounted_boot", return_value=False):
            with self.assertRaises(RuntimeError):
                provision.provision("init")


if __name__ == "__main__":
    unittest.main()
