"""The passive probe cannot change exam authorization or persist arbitrary payloads."""
import importlib.util
from pathlib import Path
import unittest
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
            url = '/exam_api/honorlock-observation'
            for value in ({'event': []}, {'event': 'arbitrary'}, {'event': 'probe_loaded', 'secret': 'x' * 300}):
                self.assertEqual(client.post(url, json=value).status_code, 204)
            self.assertEqual(records, [])
            for _ in range(70):
                self.assertEqual(client.post(url, json={'event': 'probe_loaded', 'secret': 'discard me', 'initialized': True}).status_code, 204)
            self.assertEqual(len(records), 60)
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
            for forbidden in ('.setupSession(', '.examLoaded(', '.reload(', '.examSubmit(', '.examClosed('):
                self.assertNotIn(forbidden, script)

if __name__ == '__main__':
    unittest.main()
