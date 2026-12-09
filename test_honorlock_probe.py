"""The passive probe cannot change exam authorization or persist arbitrary payloads."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch, mock_open
from types import SimpleNamespace
from flask import Flask

ROOT = Path(__file__).parent

class ProbeTests(unittest.TestCase):
    def test_bounded_events_and_logging_failures(self):
        for variant in ('common', 'exam_common'):
            spec = importlib.util.spec_from_file_location('probe', ROOT / variant / 'web/honorlock_probe.py')
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            app = Flask(variant)
            records = []
            module.register_routes(app, lambda *a, **kw: records.append((a, kw)))
            client = app.test_client()
            config_url = '/exam_api/honorlock-probe-config'
            with patch.object(module.os, 'lstat', side_effect=FileNotFoundError):
                self.assertFalse(client.get(config_url).json['initialize'])
            for mode, uid, enabled in ((0o100644, 0, True), (0o100666, 0, False),
                                       (0o100644, 1000, False), (0o120777, 0, False)):
                with patch.object(module.os, 'lstat', return_value=SimpleNamespace(st_mode=mode, st_uid=uid)):
                    response = client.get(config_url)
                    self.assertEqual(response.json['initialize'], enabled)
                    self.assertEqual(response.headers['Cache-Control'], 'no-store')
            with patch.object(module.os, 'lstat', return_value=SimpleNamespace(st_mode=0o100644, st_uid=0)):
                for content, expected in (('', 'observe'), ('exam-loaded\n', 'exam-loaded'), ('other', 'observe')):
                    with patch('builtins.open', mock_open(read_data=content)):
                        self.assertEqual(client.get(config_url).json['mode'], expected)
            url = '/exam_api/honorlock-observation'
            for value in ({'event': []}, {'event': 'arbitrary'}, {'event': 'probe_loaded', 'secret': 'x' * 3000}):
                self.assertEqual(client.post(url, json=value).status_code, 204)
            self.assertEqual(records, [])
            response = client.post(url, json={'event': 'honorlock_message',
                'message_name': 'honorlock:session:unknownState', 'payload': 'secret-token',
                'fields': [{'name': 'session_id', 'type': 'string', 'value': 'secret-token'},
                           {'name': 'bad', 'type': 'secret-token'}, {'name': 'status', 'type': 'string'}]})
            self.assertEqual(response.status_code, 204)
            self.assertEqual(records[0][1]['message_name'], 'honorlock:session:unknownState')
            self.assertNotIn('secret-token', str(records))
            self.assertEqual(len(records[0][1]['fields']), 2)
            records.clear()
            for _ in range(130):
                self.assertEqual(client.post(url, json={'event': 'probe_loaded', 'secret': 'discard me', 'initialized': True}).status_code, 204)
            self.assertEqual(len(records), 119)
            self.assertTrue(records[0][1]['initialized'])
            self.assertNotIn('secret', str(records))
            app2 = Flask(variant + 'failure')
            def fail(*a, **kw):
                raise OSError('log unavailable')
            module.register_routes(app2, fail)
            self.assertEqual(app2.test_client().post(url, json={'event': 'probe_loaded'}).status_code, 204)

    def test_script_has_no_session_lifecycle_calls(self):
        for variant in ('common', 'exam_common'):
            script = (ROOT / variant / 'web/js/honorlock-probe.js').read_text()
            for forbidden in ('.setupSession(', '.reload(', '.examSubmit(', '.examClosed('):
                self.assertNotIn(forbidden, script)

if __name__ == '__main__':
    unittest.main()
