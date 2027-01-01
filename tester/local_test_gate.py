"""Run student cases locally before an official tester run."""

import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
import urllib.error
import urllib.request
import uuid


STATE_FILE = Path("/challenge/.config/.local_test_gate.json")
SOURCE_SUFFIXES = {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp"}
FIXTURE_SUFFIXES = {".txt", ".dat"}
ALLOWED_CASE_KEYS = {
    "args", "input", "output", "unexpectedOutput", "output_type", "returnCode",
    "type", "name", "description", "nameOfModelGoodTest",
    "descriptionOfModelGoodTest", "nameOfModelBadTest", "descriptionOfModelBadTest",
    "print_output", "allow_nonprintable_chars",
}


def case_paths(source_dir, level_config):
    required = []
    for name in level_config.get("requiredUserTests", []):
        required.append(Path(name.replace("<hwdir>", str(source_dir) + "/")))
    directory = Path(source_dir) / "user_tests"
    extras = sorted(path for path in directory.glob("*.json") if path not in required)
    return required + extras


def prepare_starter_cases(source_dir, level_config, template_dir="/challenge/template/user_tests"):
    """Supply missing required cases without replacing a student's edits."""
    for name in level_config.get("requiredUserTests", []):
        path = Path(name.replace("<hwdir>", str(source_dir) + "/"))
        starter = Path(template_dir) / path.name
        if path.exists() or path.is_symlink() or not starter.is_file():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        owner = path.parent.stat()
        try:
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            continue
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(starter.read_bytes())
            if (owner.st_uid, owner.st_gid) != (os.geteuid(), os.getegid()):
                os.chown(path, owner.st_uid, owner.st_gid)
        except Exception:
            path.unlink(missing_ok=True)
            raise
        print(f"Added starter case: {path}")


def prompt_for_predictions(cases, template_dir="/challenge/template/user_tests"):
    """Invite a prediction for untouched starters in an interactive terminal."""
    if not sys.stdin.isatty():
        return
    for path in cases:
        starter = Path(template_dir) / path.name
        if not starter.is_file() or not path.is_file():
            continue
        try:
            case = json.loads(path.read_text(encoding="utf-8"))
            original = json.loads(starter.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if case != original:
            continue
        print(f"\nWorking on {path.parent.name}/{path.name}: {case.get('description', 'Predict your program output.')}")
        print(f"Your answers will update the 'input' and 'output' lists in this same JSON file: {path}")
        print("You are predicting the output before the program runs; these prompts do not run it yet.")
        print("Once the required cases have predictions, selftest builds your program, runs each case,")
        print("and compares the output you predicted with what the program prints.")
        print("The JSON 'input' list sends these lines to your program in order:")
        print(f"  {case.get('input', [])}")
        print(f"Command-line arguments ('args'): {case.get('args', [])}")
        print("Press Enter to keep the starter input, or type yes to replace it.")
        try:
            edit_input = input("Change input lines? [yes/Enter]: ").strip().casefold()
        except EOFError:
            return
        if edit_input in ("yes", "y"):
            print("Enter one program input line at a time. Type /done when finished.")
            new_input = []
            while True:
                try:
                    line = input(f"Input line {len(new_input) + 1} (/done to finish): ")
                except EOFError:
                    return
                if line == "/done":
                    break
                new_input.append(line)
            case["input"] = new_input
        print("The JSON 'output' list holds the program output lines this case checks.")
        print("Enter one expected line per prompt, in output order. Add more lines to check multiple results.")
        print("Press Enter at the first prompt to edit the JSON file in VS Code instead.")
        try:
            prediction = input("Expected output line 1: ").strip()
        except EOFError:
            return
        if prediction:
            predictions = [prediction]
            while True:
                try:
                    prediction = input(f"Expected output line {len(predictions) + 1} (Enter when done): ").strip()
                except EOFError:
                    break
                if not prediction:
                    break
                predictions.append(prediction)
            case["output"] = predictions
            path.write_text(json.dumps(case, indent=2) + "\n", encoding="utf-8")
            print(f"Saved {path}. You can edit its input and output in VS Code anytime.")
        else:
            print(f"No changes saved to {path}. Edit its input and output in VS Code, then rerun selftest.")


def snapshot_digest(source_dir, cases):
    """Bind a local pass to the source and every case the student will submit."""
    source_dir = Path(source_dir)
    paths = sorted(
        path for path in source_dir.rglob("*")
        if path.name == "Makefile" or path.suffix in SOURCE_SUFFIXES | FIXTURE_SUFFIXES
    ) + sorted(cases)
    if not paths:
        raise ValueError("No C/C++ source files found")
    digest = hashlib.sha256()
    for path in paths:
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Cannot use linked or missing file: {path}")
        relative = path.relative_to(source_dir)
        digest.update(str(relative).encode() + b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def read_state():
    try:
        with STATE_FILE.open(encoding="utf-8") as stream:
            return json.load(stream)
    except (FileNotFoundError, ValueError, OSError):
        return {}


def write_state(state):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=".local-test-", dir=STATE_FILE.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(state, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(name, 0o600)
        os.replace(name, STATE_FILE)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def check_ready(source_dir, level_config):
    state = read_state()
    identity = level_config.get("challenge")
    try:
        digest = snapshot_digest(source_dir, case_paths(source_dir, level_config))
    except (OSError, ValueError) as exc:
        return False, str(exc)
    if state.get("challenge") != identity or state.get("digest") != digest:
        return False, "Run selftest on your current code and test cases before tester."
    if state.get("local_pass_for") != state.get("tester_attempts", 0):
        return False, "Run selftest again before another tester attempt."
    return True, ""


def consume_pass(source_dir, level_config):
    ready, message = check_ready(source_dir, level_config)
    if not ready:
        return False, message
    state = read_state()
    state["tester_attempts"] = state.get("tester_attempts", 0) + 1
    state["last_tester_digest"] = state["digest"]
    write_state(state)
    return True, ""


def validate_case(path):
    with path.open(encoding="utf-8") as stream:
        case = json.load(stream)
    if not isinstance(case, dict):
        raise ValueError(f"{path.name}: test must be a JSON object")
    unsupported = set(case) - ALLOWED_CASE_KEYS
    if unsupported or case.get("type", "output_search") != "output_search":
        raise ValueError(f"{path.name}: local tests support input, args, and expected output only")
    if not isinstance(case.get("output"), list) or not case["output"]:
        raise ValueError(f"{path.name}: add at least one expected output line")
    if not isinstance(case.get("args", []), list) or not isinstance(case.get("input", []), (str, list)):
        raise ValueError(f"{path.name}: args must be a list and input must be text or a list")
    for field in ("args", "input", "output", "unexpectedOutput"):
        value = case.get(field, [])
        if isinstance(value, list) and not all(isinstance(item, str) for item in value):
            raise ValueError(f"{path.name}: {field} must contain text values")
    if case.get("returnCode", 0) != 0:
        raise ValueError(f"{path.name}: local tests currently expect a normal exit")
    return case


def report_selftest_event(event):
    """Queue locally, then send signed attempts without affecting the test result."""
    try:
        from tester_db import save_selftest_event, pending_selftest_events, mark_selftest_event_synced
    except ModuleNotFoundError:
        from tester.tester_db import save_selftest_event, pending_selftest_events, mark_selftest_event_synced

    try:
        with open('/.user_info', encoding='utf-8') as stream:
            match = re.search(r"pwn_college_id='((?:[0-9]{1,32}|[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}))'", stream.read())
        if not match:
            return
        event['pwn_college_id'] = match.group(1)
        key_path = Path('/challenge/.config/.tester_completion_key')
        try:
            key = bytes.fromhex(key_path.read_text(encoding='ascii').strip())
        except (OSError, ValueError):
            save_selftest_event(event)
            return
        if len(key) != 32:
            save_selftest_event(event)
            return
        body = json.dumps(event, sort_keys=True, separators=(',', ':')).encode('utf-8')
        mac = hmac.new(key, b'selftest-outbox-v1\n' + body, hashlib.sha256).hexdigest()
        saved = save_selftest_event(event, mac)
        pending = pending_selftest_events(event['module'], event['challenge']) if saved else []
        if not any(item['event_id'] == event['event_id'] for item, _ in pending):
            pending.append((event, mac))
        for item, stored_mac in pending:
            body = json.dumps(item, sort_keys=True, separators=(',', ':')).encode('utf-8')
            expected_mac = hmac.new(key, b'selftest-outbox-v1\n' + body, hashlib.sha256).hexdigest()
            if not stored_mac or not hmac.compare_digest(stored_mac, expected_mac):
                continue
            timestamp = str(int(time.time()))
            nonce = secrets.token_hex(16)
            signed = timestamp.encode() + b'\n' + nonce.encode() + b'\nselftest-v1\n' + body
            signature = hmac.new(key, signed, hashlib.sha256).hexdigest()
            request = urllib.request.Request(
                'https://api.cse545.com/selftestresult', data=body, method='POST',
                headers={'Content-Type': 'application/json', 'User-Agent': 'CSE-Selftest/1.0',
                         'X-Tester-Timestamp': timestamp, 'X-Tester-Nonce': nonce,
                         'X-Tester-Signature': signature},
            )
            with urllib.request.urlopen(request, timeout=3) as response:
                accepted = json.load(response).get('status') == 'success'
            if accepted and saved:
                mark_selftest_event_synced(item['event_id'])
            if not accepted:
                break
    except (OSError, ValueError, UnicodeError, urllib.error.URLError, KeyError):
        # Reporting is best effort; a network error must not change the grade gate.
        pass


def run_local_tests(source_dir, level_config):
    event = {
        'event_id': str(uuid.uuid4()),
        'occurred_at': datetime.now(timezone.utc).isoformat(),
        'module': level_config.get('module', ''),
        'challenge': level_config.get('challenge', ''),
        'level': str(level_config.get('level', '')),
        'build_status': 'not_started',
        'outcome': 'setup_failed',
        'case_count': 0,
        'cases_passed': 0,
        'source_digest': None,
    }
    try:
        return _run_local_tests(source_dir, level_config, event)
    finally:
        try:
            report_selftest_event(event)
        except Exception:
            logging.getLogger('tester_logger').exception('Selftest reporting failed')


def _run_local_tests(source_dir, level_config, event):
    """Run the same user-case matcher without executing any model or system test."""
    from tester_main import demote, run_test, validate_user_test_files

    prepare_starter_cases(source_dir, level_config)
    cases = case_paths(source_dir, level_config)
    prompt_for_predictions(cases)
    event['case_count'] = len(cases)
    required = [Path(name.replace("<hwdir>", str(source_dir) + "/"))
                for name in level_config.get("requiredUserTests", [])]
    if required and not validate_user_test_files([str(path) for path in required]):
        return 1
    minimum = level_config.get("localTestMinCases", len(required))
    if len(cases) < minimum:
        print(f"Create at least {minimum} JSON test case(s) in user_tests before running selftest.")
        return 1
    if len(cases) > 50:
        print("Keep at most 50 local test cases in user_tests.")
        return 1
    try:
        case_data = [validate_case(path) for path in cases]
        if level_config.get("userTestQuality"):
            from user_test_quality import case_signature
            signatures = [case_signature(case, source_dir, mud_world=True) for case in case_data]
            if len(signatures) != len(set(signatures)):
                raise ValueError("Two JSON files repeat the same test. Change the commands or predicted output.")
        else:
            inputs = [(tuple(case.get("args", [])), json.dumps(case.get("input", [])))
                      for case in case_data]
            if len(inputs) != len(set(inputs)):
                raise ValueError("Give each local test a different input or command-line argument")
        before = snapshot_digest(source_dir, cases)
        event['source_digest'] = before
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Local test setup: {exc}")
        return 1
    print(f"Running {len(cases)} local test case(s) against your code.")
    source_dir = Path(source_dir)
    if (source_dir / "Makefile").is_file():
        event['build_status'] = 'failed'
        event['outcome'] = 'build_failed'
        clean = subprocess.run(["make", "clean"], cwd=source_dir, capture_output=True,
                               text=True, preexec_fn=demote)
        if clean.returncode:
            print(clean.stdout + clean.stderr)
            print("Build cleanup failed. Fix the Makefile and rerun selftest.")
            return 1
        build_command = ["make"]
    elif (source_dir / "main.cpp").is_file():
        event['build_status'] = 'failed'
        event['outcome'] = 'build_failed'
        build_command = ["/usr/bin/g++", "-O0", "-Wall", "-Werror", "-g", "main.cpp", "-o", "main.bin"]
    elif (source_dir / "main.c").is_file():
        event['build_status'] = 'failed'
        event['outcome'] = 'build_failed'
        flags = (["-std=c11", "-O0", "-Wall", "-Wextra", "-Werror", "-g"]
                 if level_config.get("strictC11Defaults") else ["-O0", "-Wall", "-Werror", "-g"])
        build_command = ["/usr/bin/gcc", *flags, "main.c", "-o", "main.bin"]
    else:
        print("Place main.c or main.cpp in your level directory before running selftest.")
        return 1
    build = subprocess.run(build_command, cwd=source_dir, capture_output=True,
                           text=True, preexec_fn=demote)
    if build.returncode:
        print(build.stdout + build.stderr)
        print("Build failed. Fix the compiler errors and rerun selftest.")
        return 1
    if not (source_dir / "main.bin").is_file():
        print("Build did not create main.bin. Fix the Makefile and rerun selftest.")
        return 1
    event['build_status'] = 'passed'
    event['outcome'] = 'case_failed'
    executable = str(Path(source_dir) / "main.bin")
    passes = 0
    for path in cases:
        result = run_test(str(source_dir), str(source_dir), str(path), executable,
                          case_sensitive=level_config.get("caseSensitive", False))
        if result is not True:
            print(f"Local tests: {passes}/{len(cases)} passed. Fix the failure and rerun selftest.")
            return 1
        passes += 1
        event['cases_passed'] = passes
    try:
        after = snapshot_digest(source_dir, cases)
    except (OSError, ValueError) as exc:
        print(f"Local test setup changed: {exc}")
        return 1
    if after != before:
        event['outcome'] = 'source_changed'
        print("Your source or test cases changed while selftest ran. Run it again.")
        return 1
    state = read_state()
    if state.get("challenge") != level_config.get("challenge"):
        state = {}
    if state.get("tester_attempts", 0) and state.get("last_tester_digest") == after:
        event['outcome'] = 'unchanged_after_tester'
        print("Your code, test cases, and input files have not changed since the last tester run.")
        print("Fix your code or add a different local case, then rerun selftest.")
        return 1
    state.update(challenge=level_config.get("challenge"), digest=after,
                 local_pass_for=state.get("tester_attempts", 0))
    write_state(state)
    event['outcome'] = 'passed'
    print(f"Local tests: {passes}/{len(cases)} passed. Ready for one tester run.")
    return 0
