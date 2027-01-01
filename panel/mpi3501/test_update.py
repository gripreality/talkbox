"""Run install and rollback against a scratch root. Needs dtc. Changes nothing on the host."""
from pathlib import Path
import contextlib
import io
import tempfile
import unittest

import update

STOCK = "dtparam=audio=on\ndtoverlay=vc4-kms-v3d\n\n[all]\n"
SPI35 = STOCK + "dtparam=spi=on\ndtoverlay=fbtft,spi0-0,ili9486,regwidth=16,rotate=90,bgr\n"
CMD = "console=tty1 root=PARTUUID=1-02 rootwait ds=nocloud;i=talkbox-v11"


class UpdateTest(unittest.TestCase):
    def cycle(self, config, cmdline, old_screen):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            root = Path(d)
            boot = root / "boot/firmware"
            (boot / "overlays").mkdir(parents=True)
            panel = root / update.PANEL
            panel.mkdir(parents=True)
            (panel / "dashboard.py").write_text("old dashboard")
            if old_screen:
                (panel / "first_screen.py").write_text("old")
            (boot / "config.txt").write_text(config)
            (boot / "cmdline.txt").write_text(cmdline + "\n")
            before = {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}
            update.install(root, 90, 16000000)
            once = (boot / "config.txt").read_text()
            update.install(root, 270, 16000000)
            twice = (boot / "config.txt").read_text()
            self.assertEqual(once.replace("rotate=90,speed", "rotate=270,speed"), twice)
            live = [x for x in twice.splitlines() if x.startswith("dtoverlay=")]
            self.assertEqual(live, ["dtoverlay=vc4-kms-v3d",
                                    "dtoverlay=talkbox-mpi3501,rotate=270,speed=16000000"])
            words = (boot / "cmdline.txt").read_text().split()
            self.assertEqual(len(words), len(set(words)))
            self.assertTrue(set(CMD.split()) | set(update.TOKENS) <= set(words))
            self.assertEqual((root / update.DTBO).read_bytes()[:4], bytes.fromhex("d00dfeed"))
            update.rollback(root)
            after = {p.relative_to(root): p.read_bytes() for p in root.rglob("*")
                     if p.is_file() and not p.name.endswith(".before-mpi3501")}
            self.assertEqual(before, after)

    def test_standard_image(self):
        self.cycle(STOCK, CMD, False)

    def test_spi35_image(self):
        self.cycle(SPI35, CMD + " fbcon=map:9 consoleblank=0", True)

    def test_wrong_machine(self):
        with tempfile.TemporaryDirectory() as d, self.assertRaises(RuntimeError):
            update.install(Path(d), 90, 16000000)


if __name__ == "__main__":
    unittest.main()
