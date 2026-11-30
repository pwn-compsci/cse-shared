# Practice problem variants

Practice exams reuse the existing `problems/X` directories, `.examsetup` staging,
`horse.json` selection cycles, and `starts.log`. No new challenge type, variant
manifest, database table, or separate practice module is required.

For example, `/cse/cse240-fc26/pex30/level-30-01/problems/` and
`level-30-02/problems/` already contain `a` through `j`. Each is a selectable
version of that level. Keep IDs stable: changing an ID makes it a new variant.

## Adding a variant

Add another directory such as `problems/k/` alongside the existing directories.
Use letters, digits, underscores, or hyphens for its ID. Supply the files that
version needs, for example:

```
level-30-01/
  .config/level.json
  .levelinit                 # shared setup fallback
  problems/
    a/
      template/main.cpp
      system_tests/...
    k/
      template/main.cpp
      system_tests/...
      .levelinit             # optional version-specific setup
```

The existing setup copies the selected directory's contents to `/challenge`,
then uses the existing rendering, test generation, and work-directory setup.
Keep framework scripts and common assets at challenge/shared level. Variant
files overlay that base; they do not need their own copies of the framework.
A variant's `.levelinit` takes precedence over the challenge-level fallback.
Concrete files work as in the current pex30 examples; Jinja files still use the
existing generator. One-directory problems continue to select that directory.

The level configuration must already have `examLevel` and either
`is_practice_exam: true` or `practice_exam: true`, as existing practice exams do.

## Student workflow

A normal challenge start automatically chooses a random version, preferring
versions not yet selected in the existing selection cycle. It avoids the most
recent version whenever another version is available, including when a cycle
resets. It is possible to receive an older version again after completing a
cycle; "new random" does not promise a never-before-seen version.

The editor's **Practice & review** button opens a page with two distinct actions:

- **New Random Variant** queues random selection for the next challenge start.
- **Retry a Previous Variant** lists only previously encountered, still available
  versions and queues the selected version for the next start.

Students save their work and restart the challenge from its course page after
choosing. The page explicitly explains this. No separate module is necessary.
Starting a variant fresh uses starter files. Saved attempts can also be reviewed
or resumed as described below. Resuming restores source/data files, rather than
compiled binaries, hidden tests, or a prior generator seed. Closing/reopening the editor, resetting its login,
or reloading the page does not choose another problem.

## Persistence and compatibility

`$course_home/.vscode/horse.json` remains the history file. Existing keys are JSON
encodings of `[module, level]` and retain their arrays of selections in the current
cycle. The reserved `__practice_variants__` object adds metadata under the same
keys: cumulative `encountered` IDs, `last`, `current`, `attempt_id`, `cycle`, and
optional `pending` selection. This retains compatibility with the legacy cycle
reader used by regular exams. Regular exam selection behavior is unchanged.

On first practice launch, metadata is seeded from the existing cycle and matching
entries in `$course_home/.vscode/starts.log`. This recovers earlier encounters
where records still exist. Missing or previously trimmed logs cannot reconstruct
lost encounters. Migration happens once, and subsequent cumulative history is
never reset when a cycle ends. Different modules and levels remain isolated.
Removed versions are retained in cumulative history but hidden from retry choices.
A queued version removed before the next start falls back to random selection.

The existing `/opt/exam_attempt_startup_id` pins the chosen version. Repeating
selection with the same startup ID returns the same version and leaves a pending
next-start request intact. A new challenge container/startup ID consumes that
request once; otherwise it selects randomly. An administrator's valid explicit
selection takes precedence. `/opt/practice_variant_attempt.json` holds the private
catalogue for the current container, since unselected problem directories are
removed by existing exam setup. It is not a second persistent history store.

History is locked and flushed before returning a selection. The file must be
root-owned and not group/world writable; symlink components and hard links are
rejected. Corrupt/untrusted history fails launch rather than silently ignoring a
retry. Preserve and repair that file if this occurs. There is no fallback that
silently chooses different requirements after a history error.

## Nginx and rollout

Both shared web apps register `/exam_api/practice-variants`. Existing nginx
`location /exam_api` forwards it to Flask regardless of editor login; no nginx
configuration change is necessary. Flask checks the server's practice flag,
validates retries against history and the private catalogue, and requires a
per-process CSRF token on POST. The HTTP page never includes unseen variant IDs.
The injected badge script displays the link only when the endpoint succeeds and
uses its own script URL to preserve a surrounding proxy path. Regular exams get
404 and no practice link. Existing attendance and editor access gates stay intact.

Changes live in `/cse/cse-shared`. Course repositories, including
`/cse/cse240-fc26/cse-shared`, have separate checkouts. Update those checkouts using
the normal course deployment process and rebuild/restart affected challenges to
include the shared `.examsetup`, both web apps, the new `practice_variants.py`
module (including the common-web symlink target), the new `practice_attempts.py` helper, and badge scripts together.
Updating only the web app will not create the launch catalogue. This change does
not update course checkouts or restart live student containers automatically.

## Verification

Run from this repository:

```
sudo -n /opt/class_sync/apivenv/bin/python -m unittest test_practice_variants -v
/opt/class_sync/apivenv/bin/python -m unittest discover -p 'test_exam_*.py'
node test_practice_variants_ui.js
bash -n common/.examsetup
```

Root is needed for persistence tests because production history must be owned by
root; the tests create and remove only temporary files. Pure selection tests also
run unprivileged. No live student history or services are used by these tests.


## Reviewing and resuming saved work

The **Practice & review** button is a green pill in the editor. It appears only
for practice levels with more than one available variant. The server-side
`/exam_api/practice-variants/available` check returns 404 for single-variant
practice levels and for ordinary levels/exams. Direct access to the history page
still works for a single-variant practice level.

The page lists **Saved attempts**, with a variant and a date such as
"Nov 21, 2026 at 2:53:00 PM MST". Display times use America/Phoenix explicitly;
new archive timestamps are recorded in UTC and include microseconds to prevent
same-minute backup collisions. Legacy directory timestamps are interpreted as
UTC, matching the exam container's server clock.

**Review attempt** opens a read-only file browser and previews source/text files
with HTML escaping. It does not alter the current attempt. Test summaries (passed,
failed and recorded error messages) are read from the existing `trdb.db` when a
known attempt interval can be matched by module, level and time. Missing database
records or unknown intervals are stated explicitly; terminal output that was
never saved cannot be reconstructed.

**Resume this saved attempt next start** queues its known variant and saved work.
On the next start, the active working directory is backed up first. After starter
files and level hooks finish, the selected source/data files are copied into the
new workspace. The old saved directory remains intact. Restore is applied once,
so editor reloads do not overwrite subsequent edits. The **Start this variant
fresh** action instead chooses clean starter files without restoring old code.
Binary executables, editor metadata, hidden files, framework/model directories
and system tests are neither previewed nor copied from old attempts. The current
variant's generated tests/framework remain in place; for generator-based variants,
this restores source work, not the original random seed or complete environment.

New backup directory references and attempt intervals live in the existing
`horse.json` metadata. Old timestamped directories are discovered alongside the
active level directory. Their folder timestamps alone do not prove which variant
they contained, so they are labelled **variant unknown** unless an indexed record
exists. Such folders can be reviewed but cannot automatically choose a variant
for resume. This avoids attaching old source to the wrong problem.

Backup moves, review reads and restore writes refuse symlink path components.
Previews also reject hard-linked, binary and oversized files. Hidden tests are
excluded. Requests can select only indexed attempts for the current level;
clients cannot supply arbitrary filesystem paths. Source restores replace files
rather than truncating them, preventing writes through pre-existing hard links.
Deploy `.init`, `.examsetup`, the web helper modules and badge scripts together.


## Practice toolbar

The information bar retains account information and the circular reload control,
with an uppercase practice variant in its identity, for example
`pex30 - 01F - <account ID> - <student name>`. Real exams retain the original purple; only confirmed practice environments use VS Code blue (`#007acc`). Both use an uppercase variant immediately after the level number, without a separate "variant" suffix.
The dark **Practice & review** control keeps its green border and text. Both are
28px tall; information starts at the top left and review at the top right, with
136px reserved for editor controls. Practice review is hidden on single-variant
levels, while the information bar remains visible.

Both controls can be dragged. Dragging the information bar's text/background
leaves its utility buttons clickable. Dragging the review control does not open
its link and does not change its size. Positions are remembered per browser and
workspace URL; Alt + arrow keys also move the focused review control.

Default positioning uses CSS right/left anchors rather than initial iframe size
measurements. ResizeObserver, IntersectionObserver, page visibility and resize
signals schedule position recovery after two animation frames, supporting the
collapsed pwn.college panel on full refresh. Preferred manual positions are kept
separate from temporary viewport clamping. No polling timer repositions controls.
Toolbar scripts use no-store caching so a stale copy cannot overwrite the UI.


## Two-click saved-attempt editor

The main practice page lists previous attempts of the **current variant** at the
bottom, below the new-attempt controls. **View other variants and older attempts**
opens a separate page whose saved-attempt list and testing instructions are at
the top. That page excludes the current variant. Legacy unlabelled backups remain
available there without inventing variant assignments.

**Open saved attempt** opens the selected saved **directory** in another editable
VS Code workspace tab whose folder is that saved directory. It does not open a single file, copy the active
`main.cpp`, switch the active workspace, or restart the active editor. Its small `.practice-review.code-workspace` metadata file is opened automatically, avoiding the folder's "Open Workspace" notification. Valid existing settings and tasks are retained; the folder reference always points to the selected saved directory.

The active editor's Landlock sandbox only permits its working directory, so it
cannot serve archive folders. A separate review code-server starts on demand on
loopback port 4300 and is proxied through nginx at `/practice-editor/`, behind the
existing editor-authentication cookie. It runs as `hacker` with its own profile
and access to validated saved directories for this level, not the active working
directory. The active editor's sandbox is unchanged. Review process bookkeeping
is private and ephemeral under `/opt`; variant history remains in `horse.json`.

From the opened directory's terminal, run **`tester -u`**. This tests that saved
code against its archived `system_tests` and does not award a flag. The regular
system-test action follows the active challenge's configuration and should not
be used to test a different loaded variant. The other-variants page prominently
explains this; the same directory-mode command is also shown for current-variant
archives. Archived tests must exist. Edits update the saved directory directly.

No sandbox-module visit or container restart is required to review a saved folder.
**Start this variant fresh** remains a separate next-start action. The old read-only
preview URLs and deferred resume endpoint remain compatible with old links, but
are not the primary saved-attempt entry point.


The review editor uses a separate user-data profile and process, so opening its
workspace does not replace the active attempt's workspace or debugger session.
For C/C++ `main.c`/`main.cpp` attempts, the saved workspace includes **Debug saved
attempt**, targeting `${workspaceFolder}/main.bin` with GDB and that saved folder
as cwd. Single-file exercises get a `-g -O0` build task; Makefile exercises retain
their own build workflow and must be built with debug symbols. Other languages
require their appropriate debugger extension and configuration. No active-folder
absolute paths are copied into these generated debugger settings.


Saved work uses a **Saved practice shell** with the normal course prompt and
aliases, scoped to the saved directory. It skips active-level initialization and
starter-test copying, and replaces the exam tester alias after shell startup. Its `tester -u` command goes
through a practice-only local testing endpoint, which accepts only an indexed
saved directory and current-directory testing flags. It invokes the existing
tester with `--use-current-dir` and a directory-bound cwd, outside the editor's
no-new-privileges sandbox. The normal exam `tester` alias and command server are
unchanged. The shell retains the existing command-history hook. Review terminals are not restored across page sessions, so
reopening a saved attempt starts a fresh shell. This avoids the exam shell alias discarding `-u` and accidentally
testing the active source. The bridge cannot select arbitrary directories or
request flag-awarding normal-mode tests.

The assigned-variant toolbar data comes from a small local Flask endpoint for
both exam modes, rather than depending on startup DOM timing or static-file
permissions. It reads the same selected-problem record and actual practice flag.
Variant history still comes from the student's persisted `horse.json` and launch
records, not the primary application database.

## Practice Exam 40 prerequisites

`pex40` checks the enrolled course's `exam40` problem's database requirements with
`attempt_number = 0` before staging starter files. All variants of a problem use
the same prerequisites. Completion is required on every launch; exam attempts,
retry consultations, deadlines and manual attempt clearances do not substitute
for prerequisite flags. Missing enrollment/configuration or an unavailable API
locks the launch rather than allowing access. Earlier practice modules keep their
existing access behavior.

The private `/opt/practice_access.json` launch decision controls both web apps,
including practice review API access. The lock screen lists missing levels and
explains that newly submitted flags can take a few minutes to sync. Restart the
challenge after completion; refreshing the editor does not regenerate templates.
For non-admins, denied startup deletes every challenge `template` directory before
variant staging and removes any private template stash after hooks. Previously
saved student work is retained. Admin status comes from startup's existing admin
identity check, not a request parameter. Admins keep starter files and can click
the small square at the bottom right of the lock screen to open the editor.

Roll out the class_sync API change first, then deploy `.examsetup`, `.init`, both
web apps and `practice_access.py` (including its common-web symlink) together via
the normal course checkout/rebuild process. Existing containers do not acquire
these protections until rebuilt/restarted. `test_practice_access.py` exercises
student denial, admin preview, unavailable services and template-link safety;
`tests/test_practice_prerequisites.py` in class_sync covers database gate mapping.

Denied non-admin launches skip variant selection, archive creation, launch-history
updates, problem staging and problem initialization hooks. Generic editor setup
uses an ephemeral `/opt/practice-denied.*` directory, removed at the end of
initialization. The real level directory and any previous student work remain
untouched, so denied launches cannot become empty saved attempts on later starts.

## Opt-in development portal progress

The `dev/portal-practice-progress` branch adds structured progress without changing
regular exam selection or the legacy `trdb.db` / `/testresult` diagnostic logs.
Only practice configs with this explicit block participate:

```json
"practice_progress": {"course_id": 1500000000, "dojo": "cse240-dev~5f62d0b8"}
```

The course must package `bin/practice_progress.py` from `tester/practice_progress.py`
with the tester, plus the web helper symlink. The dev portal queues a selected
variant or `random_unattempted` for the next challenge start. Startup consumes it
through authenticated `/practice-progress/start`, passing the real startup ID and
available variant catalogue. The server chooses an unattempted variant if one
remains, or a random non-last variant when all have been attempted. Repeating the
same startup ID cannot consume the next request or change the current variant.
Existing `horse.json` encounters are retained as encountered, not as completed.

`tester_main` records passed, failed, expected counts, the selected variant, and
startup ID in a separate root-private persistent SQLite spool. A UUID identifies
each run; retries reuse that ID. `/practice-progress/result` stores structured
results separately from debugging logs. Completion requires a canonical full-suite
run with expected > 0, passed == expected, failed == 0, and no custom source/test
directory or disabled user tests. Zero-test, incomplete, failed and custom runs
cannot count as completions. Archived-folder tests do not earn variant completion.
Network/reporting failures do not prevent running practice; pending reports are
retried on a later tester run. No flag or source code is sent through this path.

Machine requests use the existing root-only `/opt/.ring` credential and fixed API
origin. The new server endpoints accept only the designated pc2 student enrolled
in the local dev course. Catalogue/selection/attempt/run data lives in
`portal_dev.practice_*`; production course data and existing students are not
updated. The central migration is `class_sync/migrations/create_dev_practice_progress.sql`.
The portal has a deployment copy. The portal UI is additionally gated by
`STUDENT_PORTAL_PRACTICE_PROGRESS=1`, dev environment and designated fixture IDs.

Queuing a selection does not itself restart a running workspace. The portal says
to restart from the course page when needed, and staff preview launches use the
browser's own pwn.college session (sign in as pc2); they do not impersonate users.
A legacy group flag proves that group was completed, but cannot identify which
variant passed. Such completions remain explicitly unattributed.

Verification: `sudo -n /opt/class_sync/apivenv/bin/python -m unittest
 test_practice_progress test_practice_variants -q` and `node test_practice_variants_ui.js`.
The server integration tests use a separate `portal_practice_test*` PostgreSQL DB
and verify random-unattempted selection, explicit selection, duplicate starts,
retry-safe runs, full-success-only completion, and exclusion of real students.
