"""Keep the exam Flask listener aligned with its loopback nginx upstream."""

import ast
from pathlib import Path
import socket
import subprocess
import sys
import time
import unittest
from urllib.request import urlopen


ROOT = Path(__file__).parent
VARIANTS = ('common', 'exam_common')


class ExamWebStartupTests(unittest.TestCase):
    def test_both_exam_variants_bind_to_nginx_loopback_upstream(self):
        for variant in VARIANTS:
            with self.subTest(variant=variant):
                source = (ROOT / variant / 'web/app.py').read_text()
                tree = ast.parse(source)
                runs = [node for node in ast.walk(tree)
                        if isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr == 'run'
                        and isinstance(node.func.value, ast.Name)
                        and node.func.value.id == 'app']
                self.assertEqual(len(runs), 1)
                args = {keyword.arg: ast.literal_eval(keyword.value)
                        for keyword in runs[0].keywords}
                self.assertEqual(args['host'], '127.0.0.1')
                self.assertEqual(args['port'], 5000)
                nginx = (ROOT / variant / 'web/nginx.conf').read_text()
                self.assertIn('proxy_pass http://127.0.0.1:5000;', nginx)

    def test_loopback_listener_serves_http_with_long_hostname(self):
        with socket.socket() as reservation:
            reservation.bind(('127.0.0.1', 0))
            port = reservation.getsockname()[1]

        script = '''
import socket
from flask import Flask
original_getfqdn = socket.getfqdn
def getfqdn(name=''):
    if name != '127.0.0.1':
        raise UnicodeError('label too long')
    return original_getfqdn(name)
socket.getfqdn = getfqdn
app = Flask(__name__)
@app.route('/')
def index():
    return 'exam web ready'
app.run(host='127.0.0.1', port=%d, debug=False, use_reloader=False)
''' % port
        process = subprocess.Popen(
            [sys.executable, '-c', script], stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE, text=True,
        )
        try:
            for _ in range(50):
                if process.poll() is not None:
                    self.fail(f'Flask exited during startup: {process.stderr.read()}')
                try:
                    with urlopen(f'http://127.0.0.1:{port}/', timeout=0.2) as response:
                        self.assertEqual(response.status, 200)
                        self.assertEqual(response.read(), b'exam web ready')
                    break
                except OSError:
                    time.sleep(0.1)
            else:
                self.fail('Flask did not answer on its loopback listener')
        finally:
            process.terminate()
            process.communicate(timeout=5)


if __name__ == '__main__':
    unittest.main()
