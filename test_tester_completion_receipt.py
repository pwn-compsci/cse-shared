"""The root tester signs the exact report sent to Class Sync."""
import hashlib
import hmac
import io
import json
import unittest
from unittest.mock import patch

from tester.tester_main import send_test_results


class Response:
    def __enter__(self):
        return self
    def __exit__(self, *_):
        pass
    def read(self):
        return b'{"status":"success"}'


class ReceiptTests(unittest.TestCase):
    def test_success_report_has_challenge_bound_receipt(self):
        master = 'm' * 32
        identity = b'123\0module\0level-01'
        key = hmac.new(master.encode(),
                       b'cse240-tester-completion-v1\0' + identity,
                       hashlib.sha256).digest()
        config = json.dumps({'module':'module', 'level':'01',
                             'challenge':'level-01'})

        def source(path, *_, **__):
            if path == '/challenge/.config/level.json':
                return io.StringIO(config)
            if path == '/.user_info':
                return io.StringIO("pwn_college_id='123'")
            if path == '/challenge/.config/.tester_completion_key':
                return io.StringIO(key.hex())
            raise FileNotFoundError(path)

        with patch('tester.tester_main.os.path.exists',
                   side_effect=lambda path: path in ('/challenge/.config/level.json', '/.user_info')), \
             patch('builtins.open', side_effect=source), \
             patch('tester.tester_main.time.time', return_value=1798200000), \
             patch('tester.tester_main.secrets.token_hex', return_value='a' * 32), \
             patch('tester.tester_main.urllib.request.urlopen', return_value=Response()) as post:
            assert send_test_results(True, 'Passed', 'pwn.college{' + 'a' * 32 + '}')

        request = post.call_args.args[0]
        body = request.data
        self.assertEqual(json.loads(body)['challenge'], 'level-01')
        expected = hmac.new(key, b'1798200000\n' + b'a' * 32 + b'\n' + body,
                            hashlib.sha256).hexdigest()
        self.assertEqual(request.get_header('X-tester-signature'), expected)
        self.assertEqual(request.get_header('X-tester-nonce'), 'a' * 32)


if __name__ == '__main__':
    unittest.main()
