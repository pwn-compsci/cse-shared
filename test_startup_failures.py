import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch, MagicMock

ROOT = Path(__file__).parent
spec = importlib.util.spec_from_file_location('report_startup_failure', ROOT / 'common/bin/report_startup_failure.py')
reporter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reporter)


class StartupFailureTests(unittest.TestCase):
    def test_log_tail_is_bounded_redacted_and_rejects_links_and_pipes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'log'
            path.write_text('x' * 20000 + '\nnormal\napi_token=hidden\npwn.college{hidden}\ntest-token\n')
            tail = reporter.log_tail(path, 'test-token')
            self.assertLessEqual(len(tail), 8192)
            self.assertIn('normal', tail)
            self.assertNotIn('hidden', tail)
            self.assertNotIn('test-token', tail)
            link = Path(directory) / 'link'
            link.symlink_to(path)
            self.assertEqual(reporter.log_tail(link, 'token'), '[log unavailable]')
            pipe = Path(directory) / 'pipe'
            os.mkfifo(pipe)
            self.assertEqual(reporter.log_tail(pipe, 'token'), '[not a regular log file]')

    def test_reporter_is_packaged_by_both_web_directories(self):
        expected = (ROOT / 'common/bin/report_startup_failure.py').read_bytes()
        for variant in ('common', 'exam_common'):
            bundled = ROOT / variant / 'web/report_startup_failure.py'
            self.assertFalse(bundled.is_symlink(), 'Docker rejects a symlink escaping /challenge/web')
            self.assertEqual(bundled.read_bytes(), expected)

    def test_upload_budget_and_network_failure(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"report_id":"test-report"}'
        with patch.object(reporter.Path, 'read_text', return_value='test-token'), \
                patch.object(reporter, 'log_tail', return_value='\x01' * 8192), \
                patch('sys.argv', ['reporter', '--stage', 'exam_web', '--reason', 'timeout']), \
                patch.dict(os.environ, dict(PWN_COLLEGE_ID='0', MODULE='test', CHALLENGE='test', STARTUP_ID='test')), \
                patch.object(reporter.urllib.request, 'urlopen', return_value=response) as send:
            self.assertEqual(reporter.main(), 0)
            request = send.call_args.args[0]
            self.assertLessEqual(len(request.data), 60000)
            self.assertEqual(send.call_args.kwargs['timeout'], 2)
            send.side_effect = TimeoutError('test')
            self.assertEqual(reporter.main(), 1)

    def test_failed_examsetup_exits_init(self):
        source = (ROOT / 'common/.init').read_text()
        start = source.index('        source /challenge/bin/.examsetup')
        end = source.index('        echo "[i] Completed .examsetup"', start)
        block = source[start:end].replace('source /challenge/bin/.examsetup', 'false')
        script = 'startup_timing_end() { :; }\n' + block + '\necho should-not-continue'
        result = subprocess.run(['bash', '-c', script], text=True, capture_output=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn('Exam web services failed to start', result.stdout)
        self.assertNotIn('should-not-continue', result.stdout)

    def test_nginx_configuration_failure_stops_before_start(self):
        source = (ROOT / 'common/.examsetup').read_text()
        checks = source[source.index('if ! command -v nginx'):source.index('nohup nginx -c')]
        script = '''
report_exam_startup_failure() { echo "reported:$1"; }
nginx() { return 1; }
run_checks() {
''' + checks.replace('/challenge/web/nginx.log', '/dev/null') + '''
echo should-not-start
}
run_checks
'''
        result = subprocess.run(['bash', '-c', script], text=True, capture_output=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn('reported:nginx_configuration_invalid', result.stdout)
        self.assertNotIn('should-not-start', result.stdout)

    def test_readiness_exhaustion_reports_and_returns_failure(self):
        source = (ROOT / 'common/.examsetup').read_text()
        checks = source[source.index('count=0\nmax_attempts=10'):source.index('# Add session status check')]
        checks = checks.replace('/bin/curl', 'mock_curl')
        for exit_code in (0, 7):
            with self.subTest(exit_code=exit_code):
                script = f'''
STARTUP_LOG=/dev/null
report_exam_startup_failure() {{ echo "reported:$1"; }}
mock_curl() {{ return {exit_code}; }}
sleep() {{ :; }}
run_checks() {{
{checks}
}}
run_checks
'''
                result = subprocess.run(['bash', '-c', script], text=True, capture_output=True)
                self.assertEqual(result.returncode, 1 if exit_code else 0)
                self.assertEqual('reported:web_readiness_timeout' in result.stdout, bool(exit_code))


if __name__ == '__main__':
    unittest.main()
