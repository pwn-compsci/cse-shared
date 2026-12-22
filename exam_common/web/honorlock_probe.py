"""Bounded, untrusted browser observations; no access-control side effects."""
from flask import request
from time import monotonic
import os
import stat
import re

EVENTS = frozenset({
    "sdk_exam_loaded_requested", "sdk_exam_loaded_callback", "sdk_exam_loaded_failed",
    "honorlock_message", "probe_loaded", "sdk_load_started", "sdk_load_failed", "sdk_init_started",
    "sdk_init_succeeded", "sdk_init_failed", "sdk_probe_failed",
    "sdk_extension_offline", "sdk_extension_removed", "sdk_extension_verified", "honorlock:instructions:launchProctoring",
    "honorlock:extension:installedSuccessfully", "honorlock:extension:sessionSetupSuccess",
    "honorlock:extension:sessionSetupError", "honorlock:extension:beginExam",
    "honorlock:extension:contentScriptInjected", "honorlock:extension:removed",
    "honorlock:extension:offline", "honorlock:extension:installed", "honorlock:exam:loaded",
})


def register_routes(app, log_event):
    # Per-process bound: at most 120 accepted records/minute across all browsers.
    bucket = [monotonic(), 0]

    @app.route('/exam_api/honorlock-probe-config', methods=['GET'])
    def honorlock_probe_config():
        enabled = False
        mode = 'passive'
        try:
            # /run is root-owned; reject symlinks and writable marker files.
            info = os.lstat('/run/cse-honorlock-sdk-probe')
            enabled = (stat.S_ISREG(info.st_mode) and info.st_uid == 0
                       and not (info.st_mode & 0o022))
        except Exception:
            pass
        if enabled:
            mode = 'observe'
            try:
                with open('/run/cse-honorlock-sdk-probe', encoding='ascii') as marker:
                    if marker.read(32).strip() == 'exam-loaded':
                        mode = 'exam-loaded'
            except Exception:
                pass
        return {'initialize': bool(enabled), 'mode': mode}, 200, {'Cache-Control': 'no-store'}

    @app.route('/exam_api/honorlock-observation', methods=['POST'])
    def honorlock_observation():
        try:
            if request.content_length is None or request.content_length > 2048:
                return '', 204
            data = request.get_json(silent=True)
            event = data.get('event') if isinstance(data, dict) else None
            if not isinstance(event, str) or event not in EVENTS:
                return '', 204
            now = monotonic()
            if now - bucket[0] >= 60:
                bucket[:] = [now, 0]
            if bucket[1] >= 120:
                return '', 204
            bucket[1] += 1
            fields = {}
            if type(data.get('initialized')) is bool:
                fields['initialized'] = data['initialized']
            if event == 'honorlock_message':
                name = data.get('message_name')
                sdk_names = {'platformInit', 'sessionSetup', 'launchCamera', 'questionLoaded',
                             'clearExamBrowserHistory', 'examSubmit', 'examLoaded', 'examClosed'}
                if not isinstance(name, str) or len(name) > 120 or not (
                    re.fullmatch(r'honorlock[:._-][A-Za-z0-9:._-]+', name, re.I) or name in sdk_names
                ):
                    return '', 204
                fields['message_name'] = name
                fields['protocol'] = 'sdk_outbound_name' if name in sdk_names else 'honorlock_prefixed_name'
                schema = data.get('fields')
                fields['fields'] = []
                if isinstance(schema, list):
                    for entry in schema[:16]:
                        if not isinstance(entry, dict):
                            continue
                        key, kind = entry.get('name'), entry.get('type')
                        if (isinstance(key, str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,47}', key)
                            and isinstance(kind, str) and kind in {'string', 'number', 'boolean', 'object',
                                                                  'array', 'null', 'undefined', 'function', 'bigint', 'symbol'}):
                            fields['fields'].append({'name': key, 'type': kind})
            log_event('honorlock_observation', observation=event,
                      trust='unverified_browser_report',
                      mode='sdk_diagnostic' if event.startswith('sdk_') else 'passive', **fields)
        except Exception:
            pass
        return '', 204
