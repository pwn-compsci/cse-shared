"""Run student cases locally before an official tester run."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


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


def run_local_tests(source_dir, level_config):
    """Run the same user-case matcher without executing any model or system test."""
    from tester_main import demote, run_test, validate_user_test_files

    cases = case_paths(source_dir, level_config)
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
        inputs = [(tuple(case.get("args", [])), json.dumps(case.get("input", [])))
                  for case in case_data]
        if len(inputs) != len(set(inputs)):
            raise ValueError("Give each local test a different input or command-line argument")
        before = snapshot_digest(source_dir, cases)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Local test setup: {exc}")
        return 1
    print(f"Running {len(cases)} local test case(s) against your code.")
    source_dir = Path(source_dir)
    if (source_dir / "Makefile").is_file():
        clean = subprocess.run(["make", "clean"], cwd=source_dir, capture_output=True,
                               text=True, preexec_fn=demote)
        if clean.returncode:
            print(clean.stdout + clean.stderr)
            print("Build cleanup failed. Fix the Makefile and rerun selftest.")
            return 1
        build_command = ["make"]
    elif (source_dir / "main.cpp").is_file():
        build_command = ["/usr/bin/g++", "-O0", "-Wall", "-Werror", "-g", "main.cpp", "-o", "main.bin"]
    elif (source_dir / "main.c").is_file():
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
    executable = str(Path(source_dir) / "main.bin")
    passes = 0
    for path in cases:
        result = run_test(str(source_dir), str(source_dir), str(path), executable,
                          case_sensitive=level_config.get("caseSensitive", False))
        if result is not True:
            print(f"Local tests: {passes}/{len(cases)} passed. Fix the failure and rerun selftest.")
            return 1
        passes += 1
    try:
        after = snapshot_digest(source_dir, cases)
    except (OSError, ValueError) as exc:
        print(f"Local test setup changed: {exc}")
        return 1
    if after != before:
        print("Your source or test cases changed while selftest ran. Run it again.")
        return 1
    state = read_state()
    if state.get("challenge") != level_config.get("challenge"):
        state = {}
    if state.get("tester_attempts", 0) and state.get("last_tester_digest") == after:
        print("Your code, test cases, and input files have not changed since the last tester run.")
        print("Fix your code or add a different local case, then rerun selftest.")
        return 1
    state.update(challenge=level_config.get("challenge"), digest=after,
                 local_pass_for=state.get("tester_attempts", 0))
    write_state(state)
    print(f"Local tests: {passes}/{len(cases)} passed. Ready for one tester run.")
    return 0
