import contextlib
import hmac
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import mock_open, patch

from tester import local_test_gate, tester_db


class SelftestReportingTests(unittest.TestCase):
    def test_uuid_identity_is_queued_without_truncation(self):
        account = '123e4567-e89b-42d3-a456-426614174000'
        event = {'event_id': 'test-uuid'}
        with patch('builtins.open', mock_open(read_data=f"pwn_college_id='{account}'")), \
             patch.object(Path, 'read_text', side_effect=FileNotFoundError), \
             patch.object(tester_db, 'save_selftest_event') as save:
            local_test_gate.report_selftest_event(event)
        self.assertEqual(save.call_args.args[0]['pwn_college_id'], account)

    def test_setup_failure_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'main.c').write_text('int main(void) { return 0; }\n')
            config = {'module': 'weekly-labs', 'challenge': 'lab-03',
                      'level': '01', 'requiredUserTests': [], 'localTestMinCases': 1}
            with patch.dict('sys.modules', {'tester_main': __import__('tester.tester_main', fromlist=[''])}), \
                 patch.object(local_test_gate, 'report_selftest_event') as report, \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(local_test_gate.run_local_tests(root, config), 1)
            event = report.call_args.args[0]
            self.assertEqual(event['outcome'], 'setup_failed')
            self.assertEqual(event['build_status'], 'not_started')
            self.assertEqual(event['case_count'], 0)

    def test_reporting_failure_does_not_change_selftest_result(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'main.c').write_text('int main(void) { return 0; }\n')
            config = {'module': 'weekly-labs', 'challenge': 'lab-03',
                      'level': '01', 'requiredUserTests': [], 'localTestMinCases': 1}
            with patch.dict('sys.modules', {'tester_main': __import__('tester.tester_main', fromlist=[''])}), \
                 patch.object(local_test_gate, 'report_selftest_event', side_effect=RuntimeError('offline')), \
                 patch.object(local_test_gate.logging.getLogger('tester_logger'), 'exception'), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(local_test_gate.run_local_tests(root, config), 1)

    def test_local_event_is_retained_until_server_accepts_it(self):
        with tempfile.TemporaryDirectory() as directory:
            event = {'event_id': 'event-1', 'module': 'weekly-labs',
                     'challenge': 'lab-03', 'occurred_at': '2026-12-29T12:00:00+00:00'}
            with patch.object(tester_db, 'DATABASE', str(Path(directory) / 'trdb.db')):
                self.assertTrue(tester_db.save_selftest_event(event, 'mac'))
                self.assertEqual(tester_db.pending_selftest_events('weekly-labs', 'lab-03'), [(event, 'mac')])
                self.assertTrue(tester_db.mark_selftest_event_synced('event-1'))
                self.assertEqual(tester_db.pending_selftest_events('weekly-labs', 'lab-03'), [])

    def test_event_uses_challenge_key_and_marks_delivery(self):
        event = {'event_id': 'event-1', 'module': 'weekly-labs',
                 'challenge': 'lab-03', 'occurred_at': '2026-12-29T12:00:00+00:00'}
        key = b'k' * 32
        with patch('builtins.open', mock_open(read_data="pwn_college_id='123'")), \
             patch.object(Path, 'read_text', return_value=key.hex()), \
             patch.object(tester_db, 'save_selftest_event', return_value=True), \
             patch.object(tester_db, 'pending_selftest_events', return_value=[]), \
             patch.object(tester_db, 'mark_selftest_event_synced') as synced, \
             patch.object(local_test_gate.urllib.request, 'urlopen', return_value=io.BytesIO(b'{"status":"success"}')) as post:
            local_test_gate.report_selftest_event(event)
        request = post.call_args.args[0]
        self.assertEqual(request.full_url, 'https://api.cse545.com/selftestresult')
        self.assertEqual(json.loads(request.data)['pwn_college_id'], '123')
        signed = (request.get_header('X-tester-timestamp').encode()
                  + b'\n' + request.get_header('X-tester-nonce').encode()
                  + b'\nselftest-v1\n' + request.data)
        self.assertTrue(hmac.compare_digest(
            request.get_header('X-tester-signature'), hmac.new(key, signed, hashlib.sha256).hexdigest()))
        synced.assert_called_once_with('event-1')

    def test_tampered_local_queue_cannot_be_signed(self):
        event = {'event_id': 'current', 'module': 'weekly-labs',
                 'challenge': 'lab-03', 'occurred_at': '2026-12-29T12:00:00+00:00'}
        forged = {**event, 'event_id': 'forged', 'outcome': 'passed'}
        with patch('builtins.open', mock_open(read_data="pwn_college_id='123'")), \
             patch.object(Path, 'read_text', return_value=(b'k' * 32).hex()), \
             patch.object(tester_db, 'save_selftest_event', return_value=True), \
             patch.object(tester_db, 'pending_selftest_events', return_value=[(forged, '0' * 64)]), \
             patch.object(tester_db, 'mark_selftest_event_synced'), \
             patch.object(local_test_gate.urllib.request, 'urlopen', return_value=io.BytesIO(b'{"status":"success"}')) as post:
            local_test_gate.report_selftest_event(event)
        self.assertEqual(post.call_count, 1)
        self.assertEqual(json.loads(post.call_args.args[0].data)['event_id'], 'current')


if __name__ == '__main__':
    unittest.main()
