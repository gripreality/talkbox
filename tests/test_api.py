"""Local regression tests. Run in the engine venv with VOICE_DIR set."""
import io
import secrets
import json
import sys
from pathlib import Path
import unittest
import wave

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'server'))
from app import Application, Engine

KEY = secrets.token_urlsafe(24)


class TestService(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = Application(Engine(), KEY)

    def send(self, value=None, key=KEY, path='/v1/audio/speech', address='192.168.1.5'):
        body = json.dumps(value).encode()
        env = {'REQUEST_METHOD':'GET' if value is None else 'POST','PATH_INFO':path,
               'REMOTE_ADDR':address,'HTTP_AUTHORIZATION':'Bearer ' + key,
               'CONTENT_TYPE':'application/json','CONTENT_LENGTH':str(len(body)),
               'wsgi.input':io.BytesIO(body)}
        result = []
        response = self.app(env,lambda status,headers: result.append(int(status.split()[0])))
        return result[0], b''.join(response)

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
