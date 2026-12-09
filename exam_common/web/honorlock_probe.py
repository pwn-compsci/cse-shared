"""Bounded, untrusted browser observations; no access-control side effects."""
from flask import request
from time import monotonic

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
