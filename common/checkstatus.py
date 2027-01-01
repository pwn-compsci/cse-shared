#!/usr/bin/env python3
"""
Hidden gate-status implementation for exam environments.

The real gate logic lives in class_sync's REST API. This command only gathers
local identity and asks what recent unfinished exam work still needs before the
student can regain access.
"""

import argparse
from datetime import datetime
import json
import os
import re
import shutil
import sys
import textwrap
import unicodedata

import requests

try:
    from wcwidth import wcswidth
except Exception:
    wcswidth = None


API_URL = os.environ.get("EXAM_STUDENT_CHECKSTATUS_API_URL", "https://api.cse545.com/exam-gates/student-checkstatus")
DEFAULT_TOKEN = "08b26e01b8d9cb4f262da37836912504104296c33ab658dca836d032bc47b2ff"
USER_INFO_PATH = "/.user_info"
RING_PATH = "/opt/.ring"


class Color:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"


def colorize(text, color, enabled=True):
    if not enabled:
        return text
    return f"{color}{text}{Color.RESET}"


def read_api_token():
    try:
        with open(RING_PATH, "r") as token_file:
            token = token_file.read().strip()
            if token:
                return token
    except Exception:
        pass
    return os.environ.get("CSE240_API_TOKEN", DEFAULT_TOKEN)


def read_pwn_college_id():
    with open(USER_INFO_PATH, "r") as user_info:
        match = re.search(r"pwn_college_id='((?:[0-9]{1,32}|[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}))'", user_info.read())
    if not match:
        raise RuntimeError(f"Could not find pwn_college_id in {USER_INFO_PATH}")
    return match.group(1)


def fetch_status(pwn_college_id, limit):
    response = requests.post(
        API_URL,
        headers={
            "Content-Type": "application/json",
            "X-API-Token": read_api_token(),
        },
        json={
            "pwn_college_id": pwn_college_id,
            "limit": limit,
        },
        timeout=15,
    )

    try:
        payload = response.json()
    except Exception:
        payload = {
            "status": "error",
            "message": response.text,
        }

    return response.status_code, payload


def terminal_width():
    return max(64, min(shutil.get_terminal_size((88, 24)).columns, 120))


def print_box(title, lines, color=Color.CYAN, color_enabled=True):
    width = terminal_width()
    inner_width = width - 4
    top = "╭" + "─" * (width - 2) + "╮"
    sep = "├" + "─" * (width - 2) + "┤"
    bottom = "╰" + "─" * (width - 2) + "╯"
    print(colorize(top, color, color_enabled))
    print(
        colorize("│ ", color, color_enabled)
        + visible_ljust(colorize(title[:inner_width], Color.BOLD, color_enabled), inner_width)
        + colorize(" │", color, color_enabled)
    )
    print(colorize(sep, color, color_enabled))
    for line in lines:
        for wrapped in wrap_visible(str(line), inner_width):
            print(
                colorize("│ ", color, color_enabled)
                + visible_ljust(wrapped, inner_width)
                + colorize(" │", color, color_enabled)
            )
    print(colorize(bottom, color, color_enabled))


def strip_ansi(text):
    return re.sub(r"\033\[[0-9;]*m", "", text)


def cell_width(text):
    plain = strip_ansi(str(text))
    if wcswidth:
        width = wcswidth(plain)
        if width >= 0:
            return width

    width = 0
    for char in plain:
        if unicodedata.combining(char):
            continue
        if unicodedata.east_asian_width(char) in ("F", "W"):
            width += 2
        elif unicodedata.category(char) == "So" and char not in "│─╭╮├┤╰╯":
            width += 2
        else:
            width += 1
    return width


def visible_ljust(text, width):
    return text + " " * max(0, width - cell_width(text))


def wrap_visible(text, width):
    if not text:
        return [""]
    plain = strip_ansi(text)
    indent_match = re.match(r"^(\s+)", plain)
    subsequent_indent = indent_match.group(1) if indent_match else ""
    wrapper = textwrap.TextWrapper(
        width=width,
        replace_whitespace=False,
        drop_whitespace=False,
        subsequent_indent=subsequent_indent,
    )
    if plain == text:
        return wrapper.wrap(text) or [""]
    if cell_width(plain) <= width:
        return [text]
    # ANSI-bearing lines are usually short status labels. If one is long, wrap
    # the plain text rather than slicing through escape sequences.
    return wrapper.wrap(plain) or [""]


def field(label, value):
    return f"{label:<18} {value}"


def requirement_label(requirement):
    req_type = requirement.get("requirement_type", "requirement")
    name = requirement.get("required_assignment_name")
    module = requirement.get("required_assignment_module_id")
    if req_type == "assignment":
        return name or "Required assignment"
    if req_type == "pwn":
        return name or module or "Required pwn.college work"
    if req_type == "consultation":
        return "Instructor or TA consultation"
    return "Required gate"


def attempt_label(attempt_number):
    try:
        attempt_number = int(attempt_number)
    except (TypeError, ValueError):
        attempt_number = 2
    if attempt_number == 0:
        return "First Attempt"
    if attempt_number == 1:
        return "Attempt 1"
    return f"Retry {attempt_number - 1}"


def requirement_mode(requirement):
    mode = requirement.get("satisfaction_mode")
    if requirement.get("requirement_type") == "assignment":
        return "full credit" if mode == "complete" else "attempt/submitted"
    if requirement.get("requirement_type") == "pwn":
        return "attempt level" if mode == "attempt" else "complete level"
    return ""


def format_access_window_remaining(deadline_date):
    if not deadline_date:
        return ""
    try:
        deadline_day = datetime.strptime(str(deadline_date), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return ""
    closes_at = datetime.combine(deadline_day, datetime.max.time().replace(microsecond=0))
    remaining = closes_at - datetime.now()
    if remaining.total_seconds() <= 0:
        return ""
    total_minutes = max(1, int(remaining.total_seconds() // 60))
    days = total_minutes // (24 * 60)
    hours = (total_minutes % (24 * 60)) // 60
    minutes = total_minutes % 60
    if days:
        return f"{days} day{'s' if days != 1 else ''}, {hours} hour{'s' if hours != 1 else ''} left"
    if hours:
        return f"{hours} hour{'s' if hours != 1 else ''}, {minutes} minute{'s' if minutes != 1 else ''} left"
    return f"{minutes} minute{'s' if minutes != 1 else ''} left"


def access_windows_by_attempt(gate_status):
    windows = {}
    for req in gate_status.get("requirements") or []:
        attempt_number = req.get("attempt_number")
        deadline = req.get("attempt_deadline_date")
        detail = req.get("attempt_deadline_detail")
        if not deadline and not detail:
            continue
        if attempt_number not in windows:
            windows[attempt_number] = {
                "passed": bool(req.get("attempt_deadline_passed")),
                "detail": detail or f"Access window closes at {deadline} 11:59 PM Arizona time",
                "deadline": deadline,
            }

    for missed in gate_status.get("missed_attempt_deadlines") or []:
        attempt_number = missed.get("attempt_number")
        windows[attempt_number] = {
            "passed": True,
            "detail": missed.get("detail") or "Access window closed",
            "deadline": missed.get("attempt_deadline_date"),
        }
    return windows


def group_gate_requirements(requirements):
    groups = []
    for req in sorted(
        requirements,
        key=lambda item: (
            item.get("attempt_number") if item.get("attempt_number") is not None else 2,
            item.get("gate_requirement_id") or 0,
        )
    ):
        attempt_number = req.get("attempt_number") if req.get("attempt_number") is not None else 2
        if not groups or groups[-1]["attempt_number"] != attempt_number:
            groups.append({"attempt_number": attempt_number, "requirements": []})
        groups[-1]["requirements"].append(req)
    return groups


def build_requirement_lines(gate_status, color_enabled=True):
    requirements = gate_status.get("requirements") or []
    unmet = gate_status.get("unmet_requirements") or [req for req in requirements if not req.get("satisfied")]
    if not requirements:
        allowed = gate_status.get("allowed", False)
        return [
            colorize("No gate requirements are configured for this exam problem.", Color.GREEN, color_enabled)
            if allowed else colorize("No detailed requirements were returned. Ask course staff for help.", Color.YELLOW, color_enabled)
        ], unmet

    windows = access_windows_by_attempt(gate_status)
    groups = group_gate_requirements(requirements)

    lines = []
    for group in groups:
        attempt_number = group["attempt_number"]
        group_requirements = group["requirements"]
        missing_count = sum(1 for req in group_requirements if not req.get("satisfied"))
        complete_count = len(group_requirements) - missing_count
        summary = (
            f"{complete_count} complete, {missing_count} still needed"
            if missing_count
            else f"{complete_count} complete"
        )
        header = colorize(f"{attempt_label(attempt_number)}", Color.CYAN, color_enabled)
        window = windows.get(attempt_number)
        if window:
            detail = str(window.get("detail") or "Access window closed")
            if window.get("passed"):
                detail = detail.replace("Access window closed", "Access window expired", 1)
                header += colorize(f"  ·  {detail}", Color.RED, color_enabled)
            else:
                remaining = format_access_window_remaining(window.get("deadline"))
                if remaining:
                    detail = f"{detail} ({remaining})"
                header += colorize(f"  ·  {detail}", Color.RED, color_enabled)
        header += colorize(f"  ·  {summary}", Color.DIM, color_enabled)
        lines.append(header)

        for req in group_requirements:
            ok = bool(req.get("satisfied"))
            mark = colorize("✅ DONE", Color.GREEN, color_enabled) if ok else colorize("❌ TODO", Color.RED, color_enabled)
            detail = req.get("detail") or ("Complete" if ok else "Not complete")
            mode = requirement_mode(req)
            mode_suffix = f"  ·  {mode}" if mode else ""
            lines.append(f"  {mark}  {requirement_label(req)}{mode_suffix}")
            detail_color = Color.GREEN if ok else Color.YELLOW
            lines.append(colorize(f"        {detail}", detail_color, color_enabled))
            missing_levels = req.get("missing_levels") or []
            completed_levels = req.get("completed_levels") or []
            required_levels = req.get("required_levels") or []
            is_attempt_mode = req.get("satisfaction_mode") == "attempt"
            completed_label = "Attempted levels" if is_attempt_mode else "Completed levels"
            completed_count_label = "attempted" if is_attempt_mode else "completed"
            if required_levels or completed_levels or missing_levels:
                completed_count = len(completed_levels)
                missing_count = len(missing_levels)
                total_count = len(required_levels) or completed_count + missing_count
                lines.append(colorize(
                    f"        Level progress: {completed_count} {completed_count_label}, {missing_count} left to complete ({total_count} total)",
                    Color.CYAN,
                    color_enabled,
                ))
            if completed_levels:
                lines.append(colorize(f"        {completed_label}: {', '.join(str(level) for level in completed_levels)}", Color.GREEN, color_enabled))
            if missing_levels:
                lines.append(colorize(f"        Missing levels: {', '.join(str(level) for level in missing_levels)}", Color.YELLOW, color_enabled))
        lines.append("")
    return lines, unmet


def build_previous_gate_lines(gate_status, color_enabled=True):
    completions = gate_status.get("previous_gate_completions") or []
    if not completions:
        return []

    lines = [
        colorize("These requirements were completed and already applied to earlier retries.", Color.DIM, color_enabled)
    ]
    for group in group_gate_requirements(completions):
        lines.append(colorize(f"{attempt_label(group['attempt_number'])}  ·  already used", Color.CYAN, color_enabled))
        for req in group["requirements"]:
            mode = requirement_mode(req)
            mode_suffix = f"  ·  {mode}" if mode else ""
            detail = req.get("detail") or "Complete"
            lines.append(f"  {colorize('USED', Color.GREEN, color_enabled)}  {requirement_label(req)}{mode_suffix}")
            lines.append(colorize(f"        {detail}", Color.GREEN, color_enabled))
        lines.append("")
    return lines


def build_future_gate_lines(gate_status, color_enabled=True):
    future_requirements = gate_status.get("future_gate_requirements") or []
    if not future_requirements:
        return []

    lines = [
        colorize("These requirements may apply to later retries, so you can plan ahead.", Color.DIM, color_enabled)
    ]
    for group in group_gate_requirements(future_requirements):
        group_requirements = group["requirements"]
        missing_count = sum(1 for req in group_requirements if not req.get("satisfied"))
        complete_count = len(group_requirements) - missing_count
        summary = (
            f"{complete_count} complete, {missing_count} still needed"
            if missing_count
            else f"{complete_count} complete"
        )
        lines.append(colorize(f"{attempt_label(group['attempt_number'])}  ·  {summary}", Color.CYAN, color_enabled))
        for req in group_requirements:
            ok = bool(req.get("satisfied"))
            mark = colorize("DONE", Color.GREEN, color_enabled) if ok else colorize("PLAN", Color.YELLOW, color_enabled)
            mode = requirement_mode(req)
            mode_suffix = f"  ·  {mode}" if mode else ""
            detail = req.get("detail") or ("Complete" if ok else "Not complete")
            lines.append(f"  {mark}  {requirement_label(req)}{mode_suffix}")
            lines.append(colorize(f"        {detail}", Color.GREEN if ok else Color.YELLOW, color_enabled))
            missing_levels = req.get("missing_levels") or []
            completed_levels = req.get("completed_levels") or []
            required_levels = req.get("required_levels") or []
            if required_levels or completed_levels or missing_levels:
                total_count = len(required_levels) or len(completed_levels) + len(missing_levels)
                lines.append(colorize(
                    f"        Level progress: {len(completed_levels)} complete, {len(missing_levels)} left ({total_count} total)",
                    Color.CYAN,
                    color_enabled,
                ))
            if completed_levels:
                lines.append(colorize(f"        Completed levels: {', '.join(str(level) for level in completed_levels)}", Color.GREEN, color_enabled))
            if missing_levels:
                lines.append(colorize(f"        Missing levels: {', '.join(str(level) for level in missing_levels)}", Color.YELLOW, color_enabled))
        lines.append("")
    return lines


def build_target_header_lines(payload, target, color_enabled=True):
    student = payload.get("student_name", "Student")
    course = payload.get("course_code", "course")
    pwn_id = payload.get("pwn_college_id", "unknown")
    module = target.get("module", "unknown module")
    challenge = target.get("challenge", "unknown challenge")
    assignment = target.get("assignment_name") or "Exam"
    challenge_name = target.get("challenge_name") or challenge
    attempts = target.get("attempt_count", 0)
    last_attempt = target.get("last_attempt_at") or "unknown time"
    gate_status = target.get("gate_status") or {}
    allowed = gate_status.get("allowed", False)
    actual_attempts = gate_status.get("actual_attempt_count")
    expired_attempts = gate_status.get("expired_attempt_count", 0)
    effective_attempts = gate_status.get("effective_attempt_count")
    next_attempt = gate_status.get("next_attempt_number")

    lines = [
        field("Student", f"{student} ({pwn_id})"),
        field("Course", course),
        field("Exam", assignment),
        field("Problem", f"{module} / {challenge_name}"),
        field("Problem attempts", f"{attempts} recorded"),
        field("Last attempt", last_attempt),
    ]
    if actual_attempts is not None and next_attempt is not None:
        lines.extend([
            field("Actual attempts", actual_attempts),
            field("Expired windows", expired_attempts),
            field("Effective attempts", effective_attempts),
            field("Gate tier", attempt_label(next_attempt)),
        ])
    if allowed:
        lines.append(colorize("✅ Ready: requirements appear complete.", Color.GREEN, color_enabled))
    else:
        lines.append(colorize("⛔ Blocked: complete the items below before retrying.", Color.RED, color_enabled))
    return lines


def print_status(payload, color_enabled=True, details=False):
    if payload.get("status") != "success":
        print_box(
            "Exam Check Status",
            [
                colorize("ERROR", Color.RED, color_enabled),
                payload.get("message", "Unable to check exam status."),
            ],
            color=Color.RED,
            color_enabled=color_enabled,
        )
        return 1

    student = payload.get("student_name", "Student")
    course = payload.get("course_code", "course")
    pwn_id = payload.get("pwn_college_id", "unknown")
    target = payload.get("current_target")

    if not target:
        print_box(
            "Exam Check Status",
            [
                f"{student} ({pwn_id}) in {course}",
                colorize("✅ No recent attempted exam problems are waiting on completion.", Color.GREEN, color_enabled),
                "If you expected an exam here, ask course staff to confirm the exam attempt was recorded.",
            ],
            color=Color.GREEN,
            color_enabled=color_enabled,
        )
        return 0

    gate_status = target.get("gate_status") or {}
    allowed = gate_status.get("allowed", False)

    header_lines = build_target_header_lines(payload, target, color_enabled)
    print_box("Exam Access Checklist", header_lines, color=Color.CYAN if allowed else Color.YELLOW, color_enabled=color_enabled)

    previous_lines = build_previous_gate_lines(gate_status, color_enabled)
    if previous_lines:
        print_box("Previously Used Retry Unlocks", previous_lines, color=Color.BLUE, color_enabled=color_enabled)
    lines, unmet = build_requirement_lines(gate_status, color_enabled)
    print_box("Current Retry Requirements", lines, color=Color.GREEN if not unmet else Color.YELLOW, color_enabled=color_enabled)
    future_lines = build_future_gate_lines(gate_status, color_enabled)
    if future_lines:
        print_box("Future Retry Planning", future_lines, color=Color.BLUE, color_enabled=color_enabled)

    recent = payload.get("recent_unpassed_exams") or []
    if len(recent) > 1:
        if details:
            for index, exam in enumerate(recent[1:], start=2):
                gs = exam.get("gate_status") or {}
                exam_allowed = gs.get("allowed", False)
                print_box(
                    f"Unfinished Exam Problem {index}",
                    build_target_header_lines(payload, exam, color_enabled),
                    color=Color.CYAN if exam_allowed else Color.YELLOW,
                    color_enabled=color_enabled,
                )
                detail_lines, detail_unmet = build_requirement_lines(gs, color_enabled)
                previous_detail_lines = build_previous_gate_lines(gs, color_enabled)
                if previous_detail_lines:
                    print_box(
                        "Previously Used Retry Unlocks",
                        previous_detail_lines,
                        color=Color.BLUE,
                        color_enabled=color_enabled,
                    )
                print_box(
                    "Current Retry Requirements",
                    detail_lines,
                    color=Color.GREEN if not detail_unmet else Color.YELLOW,
                    color_enabled=color_enabled,
                )
                future_detail_lines = build_future_gate_lines(gs, color_enabled)
                if future_detail_lines:
                    print_box(
                        "Future Retry Planning",
                        future_detail_lines,
                        color=Color.BLUE,
                        color_enabled=color_enabled,
                    )
        else:
            lines = []
            for exam in recent[1:]:
                gs = exam.get("gate_status") or {}
                status = "ready" if gs.get("allowed") else "blocked"
                actual = gs.get("actual_attempt_count", exam.get("attempt_count", 0))
                expired = gs.get("expired_attempt_count", 0)
                effective = gs.get("effective_attempt_count", actual)
                lines.append(
                    f"{exam.get('module')} / {exam.get('challenge')}  "
                    f"({status}, actual={actual}, expired_windows={expired}, effective={effective})"
                )
            print_box("Other Recent Unfinished Exams", lines, color=Color.BLUE, color_enabled=color_enabled)

    print(colorize("\nTip: run `checkstatus --details --limit 20` for detailed status on more unfinished exam problems, or `checkstatus --json` for raw output.", Color.DIM, color_enabled))
    return 0 if allowed else 1


def main():
    parser = argparse.ArgumentParser(description="Show exam access gate status for your most recent unfinished exam.")
    parser.add_argument("--json", action="store_true", help="Print raw JSON from the status endpoint")
    parser.add_argument("--details", action="store_true", help="Show detailed requirement boxes for every returned unfinished exam problem")
    parser.add_argument("--all", action="store_true", help="Shortcut for --details --limit 20")
    parser.add_argument("--no-color", action="store_true", help="Disable ANSI colors")
    parser.add_argument("--limit", type=int, default=5, help="Number of recent unfinished exams to include")
    args = parser.parse_args()
    if args.all:
        args.details = True
        args.limit = 20

    try:
        pwn_college_id = read_pwn_college_id()
        status_code, payload = fetch_status(pwn_college_id, args.limit)
        if args.json:
            print(json.dumps(payload, indent=2, sort_keys=True))
            return 0 if status_code == 200 and payload.get("status") == "success" else 1
        return print_status(payload, color_enabled=not args.no_color, details=args.details)
    except Exception as exc:
        payload = {
            "status": "error",
            "message": str(exc),
        }
        if args.json:
            print(json.dumps(payload, indent=2, sort_keys=True))
        else:
            print_box("Exam Check Status", [colorize("ERROR", Color.RED, True), str(exc)], color=Color.RED)
        return 1


if __name__ == "__main__":
    sys.exit(main())
