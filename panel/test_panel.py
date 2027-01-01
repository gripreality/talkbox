"""Static fixtures only. No developer machine display or input device is needed."""
import os
import struct
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image

import dashboard
import probe


class PanelTests(unittest.TestCase):
    def test_revision(self):
        for rev, size in [(None, None), (0x000f, None), (0xa03140, 1024), (0xb03140, 2048),
                          (0xc03140, 4096), (0xd03140, 8192)]:
            self.assertEqual(probe.board_mib(rev), size)

    def test_touch(self):
        with patch("probe.platform.machine", return_value="aarch64"):
            self.assertTrue(probe.has_bit("400 0 0 0 0 0", 0x14A))
            self.assertFalse(probe.has_bit("0 0 0 0 0", 0x14A))
        press = dashboard.EVENT.pack(0, 1, 1, 0x14a, 1)
        up = dashboard.EVENT.pack(0, 1, 1, 0x14a, 0)
        multi = dashboard.EVENT.pack(0, 1, 3, 57, 3)
        self.assertTrue(dashboard.pressed(up + press))
        self.assertTrue(dashboard.pressed(multi))
        self.assertFalse(dashboard.pressed(up))

    def test_pixel_order(self):
        im = Image.new("RGB", (3, 1))
        im.putdata([(255, 0, 0), (0, 255, 0), (0, 0, 255)])
        self.assertEqual(dashboard.pixels(im, "RGB565"), bytes.fromhex("00f8 e007 1f00"))
        self.assertEqual(dashboard.pixels(im, "BGR565"), bytes.fromhex("1f00 e007 00f8"))
        self.assertEqual(dashboard.pixels(im, "BGRA"), bytes.fromhex("0000ffff 00ff00ff ff0000ff"))

    def test_geometry(self):
        fixed = struct.pack("@16sLIIIIHHHI", b"test", 0, 644 * 241, 0, 0, 2, 0, 0, 0, 644)
        var = struct.pack("@21I", 320, 240, 322, 241, 1, 1, 16, 0,
                          11, 5, 0, 5, 6, 0, 0, 5, 0, 0, 0, 0, 0)
        shape = dashboard.layout(fixed, var)
        self.assertEqual(shape, (320, 240, "RGB565", 646, 644, 640))
        with self.assertRaises(ValueError):
            dashboard.layout(bytes(len(fixed)), var)
        with tempfile.TemporaryFile() as file:
            image = Image.new("RGB", (320, 240), "red")
            dashboard.write_frame(file.fileno(), image, shape)
            self.assertEqual(os.pread(file.fileno(), 8, 646 + 638), bytes.fromhex("00f8 00000000 00f8"))

    def test_fbtft_geometry(self):
        # Values set by drivers/staging/fbtft/fbtft-core.c for the 3.5 inch panel.
        def fixed(name):
            return struct.pack("@16sLIIIIHHHI", name, 0, 307200, 0, 0, 2, 0, 0, 0, 960)
        var = struct.pack("@21I", 480, 320, 480, 320, 0, 0, 16, 0,
                          11, 5, 0, 5, 6, 0, 0, 5, 0, 0, 0, 0, 1)
        self.assertEqual(dashboard.layout(fixed(b"fb_ili9486"), var),
                         (480, 320, "RGB565", 0, 960, 960))
        with self.assertRaises(ValueError):
            dashboard.layout(fixed(b"other"), var)

    def test_dashboard(self):
        for size in [(480, 320), (240, 320), (320, 240)]:
            for info in [True, False]:
                for status in [{}, {"status": "ok", "busy": True, "voice": "en_GB-cori-medium"}]:
                    im = dashboard.draw_frame(size, status, "192.168.100.123", info, True, 2048)
                    self.assertEqual(im.size, size)
                    self.assertEqual(len(dashboard.pixels(im, "RGB565")), 2 * size[0] * size[1])


if __name__ == "__main__":
    unittest.main()
