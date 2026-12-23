# Current rollout: labs, projects, and PEX30 level 2

Aita is enabled on an explicit allowlist of labs and projects in opted-in
`/cse/cse240-*` courses. `intro-to-programming-languages`, lecture pages, and retired challenges
are excluded. A verified admin or an identified student in the running challenge can use it without current-term enrollment. Full exams are prohibited even for admins. One practice level is opted in: FC26 `pex30/level-30-02`. All other practice
exams, including the former PEX20 pilot, remain disabled.

`common/bin/practice_tutor/targets.json` is the bundle allowlist and matches the
backend manifest. `eligibility.py` rejects assessment flags and an exam runtime
marker before installation or serving the widget. Backend validation independently
rejects exam targets and revokes old exam capabilities.

The shared `.init` prepares the eligible editor and starts it late, after workspace
setup. Already-tracked projects keep their clipboard editor; other labs/projects use
a separate Aita copy without enabling clipboard tracking. Both use the normal
code-service, port and WebSockets. Scheme/Prolog/shell/C++ header files are collected
alongside C/C++. All request, safety-review and history policies are preserved.

Validate with the project Python: `pytest test_practice_tutor.py -q` (root staging
checks require root), plus `node test_practice_tutor_ui.js` and
`node test_mud_tutor_route.js`. Run backend `test_chatbot_rollout.py` for exam-denial
and capability-revocation checks. The practice rollout below applies only to that explicitly opted-in PEX30 level.

---

# Aita practice tutor

Shared assets are in `common/bin/practice_tutor/`. Link that directory and
`common/bin/install_practice_tutor.py` into the challenge's `bin` directory.
The current server pilot accepts only FC26 `pex30/level-30-02`, variants `a` through `j`.
The level links both `bin/install_practice_tutor.py` and `bin/practice_tutor`
to the shared installer and asset bundle; the opt-in alone does not install them.
Its `.config/level.json` opts in with:

```json
"practice_tutor": {"enabled": true, "course_dir": "/cse/cse240-fc26"}
```

`common/.init` installs the assets before `.examsetup` starts the web service,
and snapshots the rendered starter requirements before exam cleanup. The bridge
uses the existing Flask listener behind `/exam_api`; no extra port or container
process is required. nginx's overlay script is injected only into opted-in levels.

The 💬 Aita launcher opens a chat panel with blue student and teal Aita bubbles, and `/exam_api/tutor/` opens a standalone
chat page. Both retain the current `/workspace/proxy/8080/` URL prefix.

The root installer authenticates with the image's existing `/opt/.ring` credential
to obtain a signed, student/problem-specific 24-hour capability. It writes that
capability to `/opt/practice_tutor.json` (root:root, 0600); the bridge refreshes
it when expired. No global tutor key or OpenAI key is distributed through the
course repository, and no credential reaches the browser. Provisioning failure
leaves practice access working and is retried when the tutor is used.

The bridge resolves current or saved attempts from root-owned practice history.
The collector runs as `hacker` and reads only that attempt’s saved source, data,
local logs, and tester rows within its recorded start/end window. Unsaved editor
buffers are unavailable. The API loads only the selected variant’s starter files.
The saved-attempt review page links to a separate Aita tab for that attempt;
records without a known variant and start time are not offered chat help.
A visible question label and a context-key check prevent stale sends.
Each attempt uses a distinct history key (`letter:SHA256(started_at)[:32]`),
including repeated attempts at the same variant. The API strips
hidden and known injected prompt content and supplies the tutoring policy.

Validate using the project Python:

```sh
sudo /opt/class_sync/apivenv/bin/python -m pytest test_practice_tutor.py test_practice_variants.py
node test_practice_tutor_ui.js
bash -n common/.init
```

Push the shared commit, push the course submodule pointer and opt-in files,
then call the course's dojo update webhook. Restart the challenge to load it.

History is stored server-side per student/problem/variant and restored on every
open, with date/session separators and the view scrolled to the bottom. Older
turns can be loaded on demand. Enter sends and Shift+Enter inserts a newline.
Model context uses at most three recent completed exchanges, bounded to 6,000
characters; viewing full history makes no model call. The database enforces one
active request, a 10-second cooldown, 5 questions/5 minutes, 30/hour, and 100/day.
The UI displays retry countdowns returned by the API.

The chat now uses a compact drag bar with icon-only close and new-tab controls;
the launcher shrinks while open and also serves as a drag handle. Escape or an
outside click closes the popup. The standalone page loads the same saved history.
The introductory notice/visible heading were removed, and scrollbars are themed.
Requests for code/answers receive a policy warning. Backend detectors record
perceived attempts separately in `chatbot_answer_requests`, including reasons,
with counts in `chatbot_answer_request_summary` and an instructor-only report API.
These records are perceptions for review, not findings of misconduct.
