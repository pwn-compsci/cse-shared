"""Check a student test suite against the reference and focused output faults."""

import json
import os
from pathlib import Path
import re


def case_signature(case, source_dir, mud_world=False):
    """Identify equivalent executions and assertions, ignoring JSON labels."""
    args = [os.path.normpath(arg) for arg in case.get("args", [])]
    if mud_world and (not args or args[0] in (".", os.path.normpath(str(source_dir)))):
        args = ["<current-world>", *args[1:]]
    input_data = case.get("input", [])
    if isinstance(input_data, list):
        input_data = "\n".join(input_data)
    predictions = tuple(" ".join(value.split()).casefold() for value in case.get("output", []))
    forbidden = tuple(" ".join(value.split()).casefold() for value in case.get("unexpectedOutput", []))
    return (tuple(args), input_data.rstrip("\r\n"), predictions, forbidden,
            case.get("output_type", ""))


def evaluate_suite(case_paths, checks, run_reference, match_output, required_paths=()):
    """Return (passed, feedback) for the whole suite, not one mutant per file.

    Each check removes one class of observable output from the reference run.
    A student case catches the fault when its own prediction stops matching.
    """
    caught = set()
    caught_by_case = {}
    for path in case_paths:
        path = Path(path)
        try:
            case = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return False, f"Cannot read {path.name}: {exc}"
        if case.get("type", "output_search") != "output_search":
            return False, f"{path.name}: use an output-search JSON case for this level."
        expected = case.get("output")
        if not isinstance(expected, list) or not expected or not all(
            isinstance(line, str) and line.strip() for line in expected
        ):
            return False, f"{path.name}: predict at least one nonempty output line."
        try:
            actual = run_reference(path, case)
        except (OSError, ValueError) as exc:
            return False, f"Could not check {path.name} against the correct model: {exc}"
        lines = actual.splitlines()
        mode = case.get("output_type", "")
        unexpected = case.get("unexpectedOutput", [])
        if not match_output(expected, lines, unexpected, mode)["passed"]:
            return False, f"{path.name}: your predicted output does not match the correct model. Check your input and prediction."
        case_catches = set()
        for check in checks:
            pattern = re.compile(check["removeLines"])
            after = re.compile(check["afterLine"]) if check.get("afterLine") else None
            active = after is None
            faulty_lines = []
            for line in lines:
                if after and after.search(line):
                    active = True
                if not (active and pattern.search(line)):
                    faulty_lines.append(line)
            if len(faulty_lines) < len(lines) and not match_output(
                expected, faulty_lines, unexpected, mode
            )["passed"]:
                caught.add(check["name"])
                case_catches.add(check["name"])
        caught_by_case[path] = case_catches
    missing = [check["name"] for check in checks if check["name"] not in caught]
    if missing:
        return False, ("Your cases do not yet check: " + "; ".join(missing)
                       + ". Edit a case's 'input' list if different commands are needed. "
                       "Add a separate expected line to its 'output' list for each result you need to check.")
    required = [Path(path) for path in required_paths]
    if len(required) > 1:
        for path in required:
            other_behaviors = set().union(*(caught_by_case.get(other, set()) for other in required if other != path))
            if not caught_by_case.get(path, set()) - other_behaviors:
                return False, (f"{path.name} repeats behavior already checked by another guided case. "
                               "Give each guided case a distinct prediction.")
    return True, f"Your cases check {len(checks)} focused behaviors against the correct model."
