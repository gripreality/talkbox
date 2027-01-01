import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'panel'))
import first_screen as ui
import dashboard

class ScreenTest(unittest.TestCase):
    def test_retirement(self):
        with tempfile.TemporaryDirectory() as d:
            notice = Path(d)/'notice'
            pending = {'pairing': True}
            self.assertEqual(ui.setup_code(pending, notice), '')
            code = 'pair-' + 'a_Z-9B' * 4
            notice.write_text('One-time pairing code    ' + code + '\n')
            self.assertEqual(ui.setup_code(pending, notice), code)
            for state in ({'pairing': False}, {}):
                self.assertEqual(ui.setup_code(state, notice), '')
                self.assertEqual(ui.render('10.0.0.1',state,code).tobytes(),
                                 ui.render('10.0.0.1',state,'').tobytes())

    def test_output(self):
        for ip in ('No IPv4 address','192.168.111.222'):
            for state in ({}, {'pairing':True}, {'pairing': False, 'busy': True}):
                image = ui.render(ip,state,'pair-'+'W'*24)
                self.assertEqual(image.size, (480,320))
                self.assertEqual(len(dashboard.pixels(image,'RGB565')),307200)

    def test_only_spi(self):
        with tempfile.TemporaryDirectory() as d:
            node = Path(d)/'fb1'
            node.mkdir()
            (node/'name').write_text('vc4drmfb')
            with patch.object(Path,'glob',return_value=[node]):
                self.assertIsNone(ui.screen())
                (node/'name').write_text('fb_ili9486')
                self.assertIsNone(ui.screen())
                (node/'device').symlink_to('spi0.0')
                self.assertEqual(ui.screen(),Path('/dev/fb1'))

    def test_touch(self):
        self.assertIsNone(ui.open_touch(Path('/nonexistent')))
        self.assertFalse(ui.tapped(None, 0))
        r, w = os.pipe()
        try:
            self.assertFalse(ui.tapped(r, 0))
            os.write(w, dashboard.EVENT.pack(0, 1, 1, 0x14a, 1))
            self.assertTrue(ui.tapped(r, 0))
            os.write(w, dashboard.EVENT.pack(0, 1, 1, 0x14a, 0))
            self.assertFalse(ui.tapped(r, 0))
            os.close(w)
            w = None
            with self.assertRaises(OSError):
                ui.tapped(r, 0)
        finally:
            os.close(r)
            if w is not None:
                os.close(w)

    def test_hostname_and_saver(self):
        state = {'pairing': False}
        self.assertNotEqual(ui.render('10.0.0.1', state, '', 'talkbox').tobytes(),
                            ui.render('10.0.0.1', state, '', 'tts').tobytes())
        ui.render('10.0.0.1', state, '', 'w' * 63)
        for step in range(200):
            box = ui.saver(step, '12:58 PM').getbbox()
            self.assertTrue(box[0] >= 10 and box[2] <= 470 and box[1] >= 10 and box[3] <= 310, box)
        with patch.dict(os.environ, {'SCREEN_IDLE': '0'}):
            self.assertEqual(ui.idle_seconds(), 0)
        with patch.dict(os.environ, {'SCREEN_IDLE': 'x'}):
            self.assertEqual(ui.idle_seconds(), 300)

    def test_code_fits_without_mono_font(self):
        face = dashboard.font(30, True)
        self.assertLess(face.getlength('pair-' + 'W' * 10), 444)

if __name__=='__main__':
    unittest.main()
