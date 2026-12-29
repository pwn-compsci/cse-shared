"""Check a student test suite against the reference and focused output faults."""

import json
from pathlib import Path
import re


def evaluate_suite(case_paths, checks, run_reference, match_output):
    """Return (passed, feedback) for the whole suite, not one mutant per file.

    Each check removes one class of observable output from the reference run.
    A student case catches the fault when its own prediction stops matching.
    """
    caught = set()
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
    missing = [check["name"] for check in checks if check["name"] not in caught]
    if missing:
        return False, "Your cases do not yet check: " + "; ".join(missing) + ". Add a predicted output line for each behavior."
    return True, f"Your cases check {len(checks)} focused behaviors against the correct model."
