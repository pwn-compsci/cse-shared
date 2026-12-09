"""Bounded, untrusted browser observations; no access-control side effects."""
from flask import request
from time import monotonic
import os
import stat

EVENTS = frozenset({
    "probe_loaded", "sdk_load_started", "sdk_load_failed", "sdk_init_started",
    "sdk_init_succeeded", "sdk_init_failed", "sdk_probe_failed",
    "sdk_extension_offline", "sdk_extension_removed", "sdk_extension_verified", "honorlock:instructions:launchProctoring",
    "honorlock:extension:installedSuccessfully", "honorlock:extension:sessionSetupSuccess",
    "honorlock:extension:sessionSetupError", "honorlock:extension:beginExam",
    "honorlock:extension:contentScriptInjected", "honorlock:extension:removed",
    "honorlock:extension:offline", "honorlock:extension:installed", "honorlock:exam:loaded",
})


def register_routes(app, log_event):
    # Per-process bound: at most 60 accepted records/minute across all browsers.
    bucket = [monotonic(), 0]

    @app.route('/exam_api/honorlock-probe-config', methods=['GET'])
    def honorlock_probe_config():
        enabled = False
        try:
            # /run is root-owned; reject symlinks and writable marker files.
            info = os.lstat('/run/cse-honorlock-sdk-probe')
            enabled = (stat.S_ISREG(info.st_mode) and info.st_uid == 0
                       and not (info.st_mode & 0o022))
        except Exception:
            pass
        return {'initialize': bool(enabled)}, 200, {'Cache-Control': 'no-store'}

    @app.route('/exam_api/honorlock-observation', methods=['POST'])
    def honorlock_observation():
        try:
            if request.content_length is None or request.content_length > 256:
                return '', 204
            data = request.get_json(silent=True)
            event = data.get('event') if isinstance(data, dict) else None
            if not isinstance(event, str) or event not in EVENTS:
                return '', 204
            now = monotonic()
            if now - bucket[0] >= 60:
                bucket[:] = [now, 0]
            if bucket[1] >= 60:
                return '', 204
            bucket[1] += 1
            fields = {}
            if type(data.get('initialized')) is bool:
                fields['initialized'] = data['initialized']
            log_event('honorlock_observation', observation=event,
                      trust='unverified_browser_report',
                      mode='sdk_diagnostic' if event.startswith('sdk_') else 'passive', **fields)
        except Exception:
            pass
        return '', 204
