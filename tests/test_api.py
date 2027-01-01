"""Local regression tests. Run in the engine venv with VOICE_DIR set."""
import io
import secrets
import json
import sys
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import wave

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'server'))
import app as service
from app import Application, Engine, saved_voice

KEY = secrets.token_urlsafe(24)


class WsgiTest(unittest.TestCase):
    def send(self, value=None, key=KEY, path='/v1/audio/speech', address='192.168.1.5'):
        body = json.dumps(value).encode()
        env = {'REQUEST_METHOD':'GET' if value is None else 'POST','PATH_INFO':path,
               'REMOTE_ADDR':address,'HTTP_AUTHORIZATION':'Bearer ' + key,
               'CONTENT_TYPE':'application/json','CONTENT_LENGTH':str(len(body)),
               'wsgi.input':io.BytesIO(body)}
        result = []
        response = self.app(env,lambda status,headers: result.append(int(status.split()[0])))
        return result[0], b''.join(response)


class TestPairing(WsgiTest):
    def setUp(self):
        state = tempfile.TemporaryDirectory()
        self.addCleanup(state.cleanup)
        self.state = Path(state.name)
        self.marker = self.state / 'paired'
        self.code = 'pair-' + secrets.token_urlsafe(18)
        self.restart()

    def restart(self):
        # Simulate a service restart before disk cleanup, with a stale setup file.
        self.app = Application(None, KEY, self.code, self.state)

    def assert_pairing(self, expected):
        status, body = self.send(path='/health', key='')
        self.assertEqual(status, 200)
        self.assertIs(json.loads(body)['pairing'], expected)
        self.assertNotIn(KEY.encode(), body)
        self.assertNotIn(self.code.encode(), body)

    def test_invalid_credentials_and_routes(self):
        for key in ('', 'pair-' + secrets.token_urlsafe(18), KEY):
            status, body = self.send({}, key=key, path='/pair')
            self.assertEqual(status, 401)
            self.assertNotIn(KEY.encode(), body)
            self.assertNotIn(self.code.encode(), body)
        self.assertEqual(self.send(key=self.code, path='/pair')[0], 404)
        self.assertEqual(self.send({}, key=self.code, path='/pair', address='203.0.113.12')[0], 403)
        self.assertEqual(self.send(key=self.code, path='/session')[0], 401)
        self.assertEqual(self.send({'input': 'Hello'}, key=self.code)[0], 401)
        self.assertFalse(self.marker.exists())
        self.assert_pairing(True)

    def test_retry_until_permanent_key_confirmation(self):
        for attempt in range(3):
            if attempt == 2:
                self.restart()
            status, body = self.send({}, key=self.code, path='/pair')
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body), {'setup_key': KEY})
            self.assertEqual(self.send(key='', path='/session')[0], 401)
            self.assertFalse(self.marker.exists())
            self.assert_pairing(True)

        status, response = self.send(key=json.loads(body)['setup_key'], path='/session')
        self.assertEqual(status, 200)
        self.assertNotIn(KEY.encode(), response)
        self.assertTrue(self.marker.is_file())
        self.assertEqual(self.marker.read_bytes(), b'')
        self.assertEqual(self.marker.stat().st_mode & 0o077, 0)
        for _ in range(2):
            self.assert_pairing(False)
            self.assertEqual(self.send({}, key=self.code, path='/pair')[0], 401)
            self.assertEqual(self.send(key=KEY, path='/session')[0], 200)
            self.restart()

    def test_missing_or_invalid_setup(self):
        for setup, state in [('', self.state), (self.code, None)]:
            self.app = Application(None, KEY, setup, state)
            self.assert_pairing(False)
            self.assertEqual(self.send({}, key=self.code, path='/pair')[0], 401)
            self.assertEqual(self.send(key=KEY, path='/session')[0], 200)
            self.assertFalse(self.marker.exists())
        for invalid in ('pair-short', 'wrong-' + KEY, self.code + 'é'):
            with self.assertRaises(RuntimeError):
                Application(None, KEY, invalid, self.state)


class FakeEngine:
    def __init__(self, name):
        self.name = name

    def render(self, text, speed):
        return b'RIFF'


class TestVoices(WsgiTest):
    NAMES = ['en_GB-cori-medium', 'en_US-ryan-medium']

    def setUp(self):
        state = tempfile.TemporaryDirectory()
        self.addCleanup(state.cleanup)
        self.state = Path(state.name)
        mock = patch.object(service, 'installed', return_value=self.NAMES)
        mock.start()
        self.addCleanup(mock.stop)
        self.code = 'pair-' + secrets.token_urlsafe(18)
        self.app = Application(FakeEngine(self.NAMES[0]), KEY, self.code, self.state)
        self.app.load = FakeEngine

    def health(self):
        return json.loads(self.send(path='/health')[1])

    def test_switch_and_persist(self):
        self.assertEqual(saved_voice(self.state), self.NAMES[0])
        self.assertEqual(self.send({'voice': self.NAMES[1]}, path='/voice')[0], 200)
        self.assertEqual(self.health()['voice'], self.NAMES[1])
        self.assertEqual(saved_voice(self.state), self.NAMES[1])
        listing = json.loads(self.send(path='/voices', key='')[1])
        self.assertEqual(listing['current'], self.NAMES[1])
        self.assertEqual(listing['labels'][self.NAMES[1]], 'Ryan / English (US)')
        self.assertEqual(self.send({'input': 'x', 'voice': 'cori'})[0], 400)
        for name in ('ryan', 'default', self.NAMES[1]):
            self.assertEqual(self.send({'input': 'x', 'voice': name})[0], 200)
        (self.state / 'voice').write_text('../../etc/passwd')
        self.assertEqual(saved_voice(self.state), self.NAMES[0])

    def test_rejected(self):
        for name in ('../key', 'en_US-amy-medium', None, 3, ''):
            self.assertEqual(self.send({'voice': name}, path='/voice')[0], 400)
        self.assertEqual(self.send({'voice': self.NAMES[1]}, path='/voice', key='bad')[0], 401)
        self.assertEqual(self.send({'voice': self.NAMES[1]}, path='/voice', key=self.code)[0], 401)

    def test_failed_load_keeps_old_voice(self):
        def broken(name):
            raise OSError
        self.app.load = broken
        with self.assertLogs(level='ERROR'):
            self.assertEqual(self.send({'voice': self.NAMES[1]}, path='/voice')[0], 500)
        self.assertEqual(self.health()['voice'], self.NAMES[0])
        self.assertEqual(self.send({'input': 'x'})[0], 200)

    def test_reading_finishes_pairing(self):
        self.assertEqual(self.send({'input': 'x'}, key=self.code)[0], 401)
        self.assertEqual(self.send({'input': 'x'}, address='127.0.0.1')[0], 200)
        self.assertTrue(self.health()['pairing'])
        self.assertEqual(self.send({'input': 'x'})[0], 200)
        self.assertFalse(self.health()['pairing'])
        self.assertEqual(self.send({}, key=self.code, path='/pair')[0], 401)


class TestKitten(unittest.TestCase):
    def test_names_and_partial_installs(self):
        import voices
        with tempfile.TemporaryDirectory() as d:
            for model, body in [('kitten08nano', '{"title":"K","voices":{"luna":{}}}'), ('kittenbad', '{'),
                                ('kittenevil', '{"title":"K","voices":{"../x":{}}}')]:
                folder = Path(d) / 'kitten' / model
                folder.mkdir(parents=True)
                (folder / 'meta.json').write_text(body)
            (Path(d) / 'kitten/kittenpart').mkdir()
            self.assertEqual(voices.installed(Path(d)), ['kitten08nano-luna'])
        self.assertIsNone(voices.kitten_parts('en_US-ryan-medium'))
        self.assertIsNone(voices.kitten_parts('kitten08nano-../key'))

    def test_sentences(self):
        from kitten import SYMBOLS, sentences
        self.assertEqual(len(SYMBOLS), 178)
        self.assertEqual(list(sentences('Dr. Smith left. J. Doe stayed', 220)), ['Dr. Smith left.', 'J. Doe stayed.'])
        parts = list(sentences('word ' * 200, 220))
        self.assertTrue(all(len(p) <= 221 for p in parts))
        self.assertEqual(sum(p.count('word') for p in parts), 200)
        self.assertEqual(list(sentences('?! ...', 220)), [])


class TestService(WsgiTest):
    @classmethod
    def setUpClass(cls):
        cls.app = Application(Engine(), KEY)

    def test_audio(self):
        for rate in [0.75, 1.5]:
            status,data = self.send({'input':'Hello world. This is the local reader.', 'speed':rate})
            self.assertEqual(status,200)
            with wave.open(io.BytesIO(data)) as w:
                self.assertEqual((w.getframerate(),w.getnchannels(),w.getsampwidth()), (22050,1,2))
                self.assertGreater(w.getnframes(), 10000)
                self.assertTrue(any(w.readframes(w.getnframes())))

    def test_busy(self):
        for _ in range(3):
            self.app.slots.acquire()
        try:
            self.assertEqual(self.send({'input':'test'})[0],429)
        finally:
            for _ in range(3):
                self.app.slots.release()

    def test_rejections(self):
        for v in [[],{}, {'input':0},{'input':'a'*1501},{'input':' '},{'input':'\ud800'},
                  {'input':'x','speed':True},{'input':'x','speed':0.2},{'input':'x','response_format':'mp3'}]:
            self.assertEqual(self.send(v)[0],400)
        self.assertEqual(self.send({'input':'a'*17000})[0],413)
        self.assertEqual(self.send({'input':'text'},key='bad')[0],401)
        self.assertEqual(self.send({'input':'text'},address='203.0.113.12')[0],403)

    def test_public_assets(self):
        for route in ['/','/icon.svg','/reader.js','/style.css','/health','/voices']:
            code,data = self.send(key='',path=route)
            self.assertEqual(code,200)
            self.assertNotIn(KEY.encode(),data)
        self.assertEqual(self.send(path='/session',key='')[0],401)
        self.assertEqual(self.send(path='/session')[0],200)
        self.assertEqual(self.send(path='/../key')[0],404)

    def test_shared_ui(self):
        for file in (root/'server/web').iterdir():
            self.assertEqual(file.read_bytes(), (root/'clients/browser'/file.name).read_bytes())


if __name__ == '__main__':
    unittest.main()
