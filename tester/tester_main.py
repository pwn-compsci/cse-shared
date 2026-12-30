#!/usr/bin/env python3


# pylint: disable=line-too-long
# pylint: disable=unspecified-encoding
# pylint: disable=missing-function-docstring

from pathlib import Path
import argparse
import difflib
from datetime import datetime
import json
import os
import re
import random
import shutil
import subprocess
import sys
import time
import hashlib
import hmac
import secrets
import signal
import glob
import base64 
import filecmp
import urllib.request
import urllib.parse
import logging

# Configure logger
logger = logging.getLogger("tester_logger")
logger.setLevel(logging.INFO)
file_handler = logging.FileHandler("/tmp/tester.log", mode="a", encoding="utf-8")
formatter = logging.Formatter('%(asctime)s %(levelname)s %(message)s')
file_handler.setFormatter(formatter)
logger.addHandler(file_handler)

# Global variable to hold the workdir log file
_workdir_log_file = None

class TeeOutput:
    """
    A class that writes to both the original stdout/stderr and a log file.
    This captures all print() output to the tester.log file in the work directory.
    """
    def __init__(self, original_stream, log_file):
        self.original_stream = original_stream
        self.log_file = log_file
        
    def write(self, text):
        try:
            self.original_stream.write(text)
            self.original_stream.flush()
        except:
            # If writing to original stream fails, try writing directly to /dev/tty
            try:
                with open('/dev/tty', 'w') as tty:
                    tty.write(text)
                    tty.flush()
            except:
                pass
        
        if self.log_file and not self.log_file.closed:
            try:
                # Strip ANSI color codes for the log file
                ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
                clean_text = ansi_escape.sub('', text)
                self.log_file.write(clean_text)
                self.log_file.flush()
            except:
                pass  # Don't let log writing errors break the program
                
    def flush(self):
        try:
            self.original_stream.flush()
        except:
            pass
        if self.log_file and not self.log_file.closed:
            try:
                self.log_file.flush()
            except:
                pass

def add_workdir_log_handler(work_directory):
    """
    Add an additional file handler to write tester.log in the work directory.
    This allows file_sync.py to read and sync the log file.
    Also redirects stdout/stderr to capture all print statements.
    
    Args:
        work_directory (str): Path to the work directory (source_dir/hwdir)
    """
    global _workdir_log_file
    
    try:
        if work_directory and os.path.exists(work_directory):
            workdir_log_path = os.path.join(work_directory, "tester.log")
            
            # Open log file for writing
            _workdir_log_file = open(workdir_log_path, "w", encoding="utf-8")
            
            # Add timestamp header
            _workdir_log_file.write(f"=== Tester Run at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ===\n\n")
            _workdir_log_file.flush()
            
            # Redirect stdout and stderr to also write to the log file
            sys.stdout = TeeOutput(sys.__stdout__, _workdir_log_file)
            sys.stderr = TeeOutput(sys.__stderr__, _workdir_log_file)
            
            # Also add a logging handler
            for handler in logger.handlers:
                if isinstance(handler, logging.FileHandler) and handler.baseFilename == os.path.abspath(workdir_log_path):
                    return  # Handler already exists
            
            workdir_handler = logging.FileHandler(workdir_log_path, mode="a", encoding="utf-8")
            workdir_handler.setFormatter(formatter)
            logger.addHandler(workdir_handler)
            logger.info(f"Added work directory log handler: {workdir_log_path}")
    except Exception as e:
        logger.error(f"Failed to add work directory log handler: {e}")

if os.path.exists("/challenge/bin"):
    sys.path.append("/challenge/bin")
    from tester_db import save_results, init_db, save_test_results
else:


    def save_results(*args, **kwargs):
        pass
    

    def init_db():
        pass
    
    def save_test_results(*args, **kwargs):
        pass

RED = '\033[31m'
BLUE = '\033[1;94m'
GREEN = '\033[32m'
YELLOW = '\033[1;33m'
ORANGE = '\033[38;5;208m'
DARK_GREY = '\033[1;30m'
RESET_COLOR = '\033[0m'


OUTPUT_FILE_LINE_LIMIT = 20



NON_PRINTABLE_REGEX = re.compile(r'[^\x09\x0A\x0D\x20-\x7E]')


def format_nonprintable_chars(text):
    def replacer(match):
        char = match.group(0)
        codepoint = ord(char)
        if codepoint <= 0xFF:
            replacement = f"\\x{codepoint:02x}"
        else:
            replacement = f"\\u{codepoint:04x}"
        return f"{YELLOW}{replacement}{RESET_COLOR}"

    return NON_PRINTABLE_REGEX.sub(replacer, text)


def print_nonprintable_char_report(output_text, output_file=""):
    if not NON_PRINTABLE_REGEX.search(output_text):
        return

    print(f"{YELLOW}Non-printable characters found in output{RESET_COLOR}")
    print("The marked output below shows non-printable characters as hex values.")
    print("--------<[ Non-printable Character Check ]>--------")

    affected_lines = [
        (line_number, line)
        for line_number, line in enumerate(output_text.splitlines(), start=1)
        if NON_PRINTABLE_REGEX.search(line)
    ]

    for line_number, line in affected_lines[:OUTPUT_FILE_LINE_LIMIT]:
        print(f"{DARK_GREY}{line_number:<2}{RESET_COLOR} {format_nonprintable_chars(line)}")

    if len(affected_lines) > OUTPUT_FILE_LINE_LIMIT:
        print(f"{DARK_GREY}... truncated, see full output in {output_file or '<actual output file>'}{RESET_COLOR}")

    print(f"{DARK_GREY}↑ EOF ↑{RESET_COLOR}")
    print(DARK_GREY + f"-"*80 + RESET_COLOR)


# SQLite database
BASE_HOME_DIR = "/home/hacker"
BASE_CSE240_DIR = f"{BASE_HOME_DIR}/cse240"
DATABASE = f'{BASE_CSE240_DIR}/.vscode/trdb.db'
CHALLENGE_DIR = "/challenge"
SYSTEM_TESTS_DIR = f"{CHALLENGE_DIR}/system_tests"
LEVEL_CONFIG_FP = os.path.join(CHALLENGE_DIR, ".config", "level.json")
EXAM_TEMPLATE_STASH_DIR = "/opt/exam_template"
ED_ENV = False


def resolve_hidden_template_args(args):
    resolved_args = []
    temp_root = os.path.join("/tmp", f"tester_template_fallback_{os.getpid()}")

    for arg in args:
        if (
            isinstance(arg, str)
            and arg.startswith("/challenge/template/")
            and not os.path.exists(arg)
        ):
            relative_path = os.path.relpath(arg, "/challenge/template")
            stash_path = os.path.join(EXAM_TEMPLATE_STASH_DIR, relative_path)
            if os.path.exists(stash_path):
                fallback_path = os.path.join(temp_root, relative_path)
                os.makedirs(os.path.dirname(fallback_path), mode=0o755, exist_ok=True)
                shutil.copy2(stash_path, fallback_path)
                os.chmod(fallback_path, 0o444)
                logger.info("Using hidden template fallback %s for %s", fallback_path, arg)
                resolved_args.append(fallback_path)
                continue

        resolved_args.append(arg)

    return resolved_args


def is_practice_exam():
    if not os.path.exists(LEVEL_CONFIG_FP):
        return False

    try:
        with open(LEVEL_CONFIG_FP, "r") as cf:
            level_config = json.load(cf)
            return (
                level_config.get("is_practice_exam") is True
                or level_config.get("practice_exam") is True
            )
    except (OSError, json.JSONDecodeError):
        return False


# if not os.path.exists(BASE_HOME_DIR) and os.path.exists("/course"):
#     BASE_HOME_DIR = "/home/"
#     BASE_CSE240_DIR = f"{BASE_HOME_DIR}"
#     DATABASE = None
#     CHALLENGE_DIR = BASE_HOME_DIR
#     SYSTEM_TESTS_DIR = f"{CHALLENGE_DIR}/system_tests"
#     LEVEL_CONFIG_FP = os.path.join(CHALLENGE_DIR, ".config", "level.json")
#     with open(LEVEL_CONFIG_FP, 'r') as f:
#         labnum = json.load(f).get("labid", "")
#         if labnum == "":
#             labnum = json.load(f).get("hw", "")

#     # script is having difficulty removing the .fuse file on ed lessons
#     # the extra steps are an attempt to work around this issue and 
#     # still perform the renewal of the stest files.
#     if os.path.exists(SYSTEM_TESTS_DIR):
#         for root, dirs, files in os.walk(SYSTEM_TESTS_DIR, topdown=False):
#             for name in files + dirs:
#                 full_path = os.path.join(root, name)
#                 try:
#                     if os.path.isfile(full_path) or os.path.islink(full_path):
#                         os.remove(full_path)
#                     elif os.path.isdir(full_path):
#                         shutil.rmtree(full_path)
#                 except Exception as e:
#                     print(f"Error deleting {full_path}: {e}")
#         try:
#             shutil.rmtree(SYSTEM_TESTS_DIR)
#         except:
#             pass
    
#     if os.path.exists(SYSTEM_TESTS_DIR):
#         if os.path.exists(f"/course/grouplab{labnum}/system_tests"):
#             for item in os.listdir(f"/course/grouplab{labnum}/system_tests"):
#                 s = os.path.join(f"/course/grouplab{labnum}/system_tests", item)
#                 d = os.path.join(SYSTEM_TESTS_DIR, item)
#                 if os.path.isdir(s):
#                     shutil.copytree(s, d, dirs_exist_ok=True)
#                 else:
#                     shutil.copy2(s, d)
#     else:
#         shutil.copytree(f"/course/grouplab{labnum}/system_tests", SYSTEM_TESTS_DIR)

#     ED_ENV = True


def chown_recursive(path, uid, gid):
    if os.path.islink(path):
        return
    for root, dirs, files in os.walk(path):
        for dir_name in dirs:
            dir_path = os.path.join(root, dir_name)
            if os.path.islink(dir_path):
                continue
            try:
                shutil.chown(dir_path, uid, gid)
            except FileNotFoundError:
                pass
        for file_name in files:
            file_path = os.path.join(root, file_name)
            if os.path.islink(file_path):
                continue
            try:
                shutil.chown(file_path, uid, gid)
            except FileNotFoundError:
                pass


def calculate_md5(file_path):
    # Create an MD5 hash object
    md5 = hashlib.md5()

    # Open the file in binary mode
    with open(file_path, 'rb') as f:
        # Read the file in chunks
        while chunk := f.read(8192):
            md5.update(chunk)

    # Return the hexadecimal digest of the hash
    return md5.hexdigest()


def send_test_results(passed_all_tests, test_message, flag_value="", test_failed="", missing_output=""):
    """
    Send test results to the API endpoint https://api.cse545.com/testresult
    
    Args:
        passed_all_tests (bool): Whether all tests passed
        test_message (str): Message about the test results
        flag_value (str): The flag value to submit
        test_failed (str): The name/identifier of the test that failed
        missing_output (str): The expected output that was not found
    """
    try:
        if os.path.exists("/home/me"):
            logger.info("Running in as_user mode (/home/me exists), results will not be reported.")
            return True
        
        logger.info("Sending test results to API...")
        # Read module and level from level.json
        level_config_path = "/challenge/.config/level.json"
        module = None
        level = None
        
        if os.path.exists(level_config_path):
            with open(level_config_path, 'r') as f:
                level_config = json.load(f)
                module = level_config.get('module', None)
                if module is None:
                    module = level_config.get('hwdir','').split('/')[-1] if level_config.get('hwdir') else None
                level = level_config.get('level')
                challenge = level_config.get('challenge', None)
                if challenge is None:
                    challenge = level 
        
        # Read pwn_college_id from /.user_info
        user_info_path = "/.user_info"
        pwn_college_id = None
        
        if os.path.exists(user_info_path):
            with open(user_info_path, 'r') as f:
                content = f.read()
                # Look for line like pwn_college_id='97168'
                match = re.search(r"pwn_college_id='([^']+)'", content)
                if match:
                    pwn_college_id = match.group(1)
        
        # Validate required fields
        if not all([module, level is not None, pwn_college_id, 
                   passed_all_tests is not None, test_message]):
            logger.warning("Missing required fields for API submission")
            logger.info(f"module: {module}, level: {level}, pwn_college_id: {pwn_college_id}")
            logger.info([module, level is not None, pwn_college_id, 
                   passed_all_tests is not None, test_message])
            return False
        
        # Prepare data for API
        data = {
            'module': module,
            'level': str(level),
            'challenge': challenge,
            'pwn_college_id': pwn_college_id,
            'passed_all_tests': str(passed_all_tests).lower(),
            'test_message': test_message,
            'flag_value': flag_value,
            'test_failed': test_failed,
            'missing_output': missing_output
        }
        
        # Log the data being sent (mask flag value for security)
        log_data = data.copy()
        if flag_value and len(flag_value) > 0:
            log_data['flag_value'] = '***REDACTED***'
        logger.info(f"Sending to API: {json.dumps(log_data, indent=2)}")
        
        # Encode data as JSON for POST request
        json_data = json.dumps(data).encode('utf-8')
        
        # Create request
        headers = {'Content-Type': 'application/json',
                   'User-Agent': 'CSE-Tester/1.0'}
        if passed_all_tests and isinstance(flag_value, str) and flag_value.startswith('pwn.college{'):
            try:
                with open('/challenge/.config/.tester_completion_key', encoding='ascii') as key_file:
                    receipt_key = bytes.fromhex(key_file.read().strip())
                if len(receipt_key) != 32:
                    raise ValueError('invalid receipt key length')
                timestamp = str(int(time.time()))
                nonce = secrets.token_hex(16)
                signed_body = timestamp.encode() + b'\n' + nonce.encode() + b'\n' + json_data
                headers['X-Tester-Timestamp'] = timestamp
                headers['X-Tester-Nonce'] = nonce
                headers['X-Tester-Signature'] = hmac.new(
                    receipt_key, signed_body, hashlib.sha256).hexdigest()
            except (OSError, ValueError) as exc:
                logger.warning('Immediate completion receipt unavailable: %s', type(exc).__name__)
        req = urllib.request.Request(
            'https://api.cse545.com/testresult',
            data=json_data,
            headers=headers,
            method='POST'
        )
        
        # Send request
        with urllib.request.urlopen(req, timeout=30) as response:
            response_data = response.read().decode('utf-8')
            response_json = json.loads(response_data)
            if response_json.get("status") == "error":
                logger.info(f"Status code is 200, but API Error: {response_json.get('message', '')} - {response_json.get('error', '')} - Test result not saved ")
            else:
                logger.info(f"{GREEN}Test results submitted successfully{RESET_COLOR}")
                if 'X-Tester-Signature' in headers:
                    if response_json.get('tester_receipt_verified') and response_json.get('completion_recorded'):
                        print('Class Sync completion recorded.')
                    else:
                        print('Class Sync receipt verified, but no mapped CSE240 completion was recorded.')
            return True
            
    except urllib.error.HTTPError as e:
        logger.info(f"{RED}HTTP Error submitting test results: {e.code} - {e.reason}{RESET_COLOR}")
        return False
    except urllib.error.URLError as e:
        logger.info(f"{RED}URL Error submitting test results: {e.reason}{RESET_COLOR}")
        return False
    except Exception as e:
        logger.info(f"{RED}Error submitting test results: {e}{RESET_COLOR}")
        return False


def compile_program(source_dir, other_compile_args=[], alt_target_name=""):
    
    binary_name = "main.bin"
    if len(alt_target_name) > 0:
        binary_name = alt_target_name
    output_path = os.path.join(source_dir, binary_name)
    if os.path.exists(output_path):
        os.remove(output_path)
    start_time = time.time()
    makefile_path = os.path.join(source_dir, "Makefile")
    if os.path.exists(makefile_path):
        # Use make to compile if a Makefile is present
        clean_command = ["make", "-C", source_dir, "clean"]
        if os.path.exists(output_path):
            os.remove(output_path)
        try:
            result = subprocess.run(clean_command, check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as e:
            print(f"make clean failed with return code {e.returncode}\n{e.stdout}\n{e.stderr}")
            send_test_results(passed_all_tests=False, test_message=f"make clean failed: {e.stdout} {e.stderr}")
            sys.exit(101)

        compile_command = ["make", "-j", "10", "-C", source_dir]
    else:
        # Find the source file
        source_file = None
        for file in os.listdir(source_dir):
            if file.endswith(".c") or file.endswith(".cpp") or file.endswith(".java"):
                source_file = file
                break

        if source_file is None:
            print("No C or C++ source file found in the provided directory.")
            return False

        # Compile the program
        source_path = os.path.join(source_dir, source_file)

        if source_file.endswith(".c"):
            c_flags = ["-O0", "-Wall", "-Werror", "-g"]
            if os.path.exists(LEVEL_CONFIG_FP):
                with open(LEVEL_CONFIG_FP, encoding="utf-8") as stream:
                    if json.load(stream).get("strictC11Defaults"):
                        c_flags = ["-std=c11", "-O0", "-Wall", "-Wextra", "-Werror", "-g"]
            compile_command = ["/usr/bin/gcc", source_path, *c_flags, "-o", output_path]
        elif source_file.endswith(".cpp"):
            compile_command = ["/usr/bin/g++", source_path, "-O0", "-Wall", "-Werror","-g", "-o", output_path]
        elif source_file.endswith(".java"):
            # Get all Java files in the source_dir
            java_files = [os.path.join(source_dir, f) for f in os.listdir(source_dir) if f.endswith(".java")]
            compile_command = ["/usr/bin/javac"] + java_files + ["-d", source_dir]
            # compile_command = ["/usr/bin/javac", output_path, "-d", source_dir]

        if other_compile_args and len(other_compile_args) > 0:
            compile_command.extend(other_compile_args)
        # print(f"Compile Command: {BLUE}{' '.join(compile_command)}{RESET_COLOR}")
    try:        
        subprocess.run(compile_command, check=True, capture_output=True, text=True, env=os.environ.copy())
        if not ED_ENV:
            chown_recursive(source_dir, 1000, 1000)
            
        print(f"Build: {GREEN}\u2714 PASS{RESET_COLOR} - {time.time() - start_time:.2f}s")
        return True
    except subprocess.CalledProcessError as e:
        print(f"Compilation failed: {e.returncode}\n{e.stdout}\n{e.stderr}")
        print(f"Compile Command:    {BLUE}{' '.join(compile_command)} {RESET_COLOR}")
        print(f"PATH: {os.environ.get('PATH', '')}")
        send_test_results(passed_all_tests=False, test_message=f"failed to compile: {e.stdout} {e.stderr}")
        sys.exit(102)


def normalize_whitespace_and_case(text, case_sensitive=False):
    if case_sensitive:
        return ' '.join(text.split())
    else:
        return ' '.join(text.split()).lower()


def run_icdiff(expected_file, actual_file, tmp_test_diff_results):

    with open(tmp_test_diff_results, 'w') as f:
        try:
            cmd = ["icdiff"]
            if os.environ.get("COLS", 0) == 0:
                cmd = cmd + ["--cols","100" ]
            cmd += ["--color-map", "subtract:yellow_bold,add:black_bold", "--label", "Expected Output", "--label","Actual Program Output"]
            cmd += [expected_file, actual_file]
            
            result = subprocess.run(cmd, text=True, capture_output=True)
            f.write(result.stdout)
            if result.stdout:
                output_lines = result.stdout.splitlines()
                if len(output_lines) > OUTPUT_FILE_LINE_LIMIT:
                    output = "\n".join(output_lines[:OUTPUT_FILE_LINE_LIMIT]) + f"\n{DARK_GREY}... truncated see the rest in {tmp_test_diff_results}{RESET_COLOR}"
                else:
                    output = "\n".join(output_lines)
                print(output)

        except FileNotFoundError:
            print("icdiff is not installed. Please contact support via discord")


def find_longest_match_all_subpatterns(pattern, input_string):
    longest_match = ""
    longest_pattern = ""
    pattern_length = len(pattern)

    for i in range(pattern_length):
        for j in range(i + 1, pattern_length + 1):
            sub_pattern = pattern[i:j]
            if len(sub_pattern) >= 5:  # Only consider sub-patterns of length 5 or more
                try:
                    match = re.search(sub_pattern, input_string)
                    if match and len(sub_pattern) > len(longest_pattern):
                        longest_pattern = sub_pattern
                        longest_match = match.group()
                except re.error:
                    pass

    return longest_pattern


def find_longest_match_start_to_end(pattern, input_string):
    longest_match = ""
    longest_pattern = ""
    pattern_length = len(pattern)

    for j in range(5, pattern_length + 1):  # Start from length 5
        sub_pattern = pattern[:j]
        try:
            match = re.search(sub_pattern, input_string)
            if match and len(sub_pattern) > len(longest_pattern):
                longest_pattern = sub_pattern
                longest_match = match.group()
        except re.error:
            pass

    return longest_pattern


def find_longest_regex_match(pattern, input_string, threshold=50):
    if len(pattern) > threshold:
        return find_longest_match_start_to_end(pattern, input_string)
    else:
        return find_longest_match_all_subpatterns(pattern, input_string)


def find_closest_match(expected_line, actual_lines, regex=False):
    # Function to apply blue color to matching text
    def highlight_match(text, start, end):
        if len(text) > (end + 4):
            return text[:start] + BLUE + text[start:end] + RED + text[end:end+2] + RESET_COLOR + text[end+2:]
        return text[:start] + BLUE + text[start:end] + RED + text[end:] + RESET_COLOR

    # Finding the closest match
    closest_index = -1
    highest_ratio = 0
    closest_match = None
    closest_match_start = 0
    closest_match_end = 0
    longest_sub_pattern_size = 3
    
    # Apartial match must match at least 40% of the expected line to qualify as a partial match
    MIN_MATCH_SIZE = round(len(expected_line) * .4, 0)

    for index, line in enumerate(actual_lines):
        if len(line) < 3:
            continue
        
        if regex:
            longest_expected_line_match = find_longest_regex_match(expected_line, line)
            try:
                match = re.search(longest_expected_line_match, line)
                if match and match.end() - match.start() > 3:
                    sub_pattern_size = len(longest_expected_line_match)
                    if sub_pattern_size > longest_sub_pattern_size:
                        longest_sub_pattern_size = sub_pattern_size
                        match_size = match.end() - match.start()
                        match_ratio = match_size / max(len(longest_expected_line_match), len(line))
                        if match_size > MIN_MATCH_SIZE and match_ratio > highest_ratio:
                            highest_ratio = match_ratio
                            closest_index = index
                            closest_match = line
                            closest_match_start = match.start()
                            closest_match_end = match.end()
            except re.error:
                print(f"Error with re.search on {longest_expected_line_match}")
        else:
            matcher = difflib.SequenceMatcher(None, expected_line, line)
            match = matcher.find_longest_match(0, len(expected_line), 0, len(line))
            if match.size > MIN_MATCH_SIZE and matcher.ratio() > highest_ratio:
                highest_ratio = matcher.ratio()
                closest_index = index
                closest_match = line
                closest_match_start = match.b
                closest_match_end = match.b + match.size

    if closest_index == -1:
        return None, None, None

    highlighted_match = highlight_match(closest_match, closest_match_start, closest_match_end)
    marker = " " * (closest_match_end-2) + "↑" * 5
    return closest_index, highlighted_match, marker


def match_file_output(expected_lines, actual_lines, output_type, case_sensitive):
    """Match expected lines to actual lines while allowing skips and ignoring case."""
    expected_lines = [normalize_whitespace_and_case(line, case_sensitive) for line in expected_lines]

    actual_lines = [normalize_whitespace_and_case(line, case_sensitive) for line in actual_lines]

    output_match_report = {"passed": False, "unexpected": [], "missing":[], "unexpectedToken": [], "matchesFound": 0 }

    # Check each unexpected line against all actual lines
    for expected_line in expected_lines:
        for actual_line in actual_lines:
            if output_type == "regex":
                if re.search(expected_line, actual_line):
                    output_match_report["matchesFound"] += 1
                    break
            else:
                if expected_line in actual_line:
                    output_match_report["matchesFound"] += 1
                    break
        else:
            output_match_report["missing"].append(expected_line)
            break


    output_match_report["passed"] = len(output_match_report["missing"]) == 0

    return output_match_report


def match_output(expected_lines, actual_lines, unexpected_output, output_type, case_sensitive=False):
    """Match expected lines to actual lines while allowing skips and ignoring case."""
    unexpected_lines = [normalize_whitespace_and_case(line, case_sensitive) for line in unexpected_output]
    expected_lines = [normalize_whitespace_and_case(line, case_sensitive) for line in expected_lines]
    actual_lines = [normalize_whitespace_and_case(line, case_sensitive) for line in actual_lines]

    output_match_report = {"passed": False, "unexpected": [], "missing":[], "unexpectedToken": [], "matchesFound": 0 }

    # Check each unexpected line against all actual lines
    for unexpected_line in unexpected_lines:
        for actual_line in actual_lines:
            if output_type == "regex":
                if re.search(unexpected_line, actual_line):
                    output_match_report["unexpectedToken"].append(unexpected_line)
                    output_match_report["unexpected"].append(actual_line)
                    return output_match_report
            else:
                if unexpected_line in actual_line:
                    output_match_report["unexpectedToken"].append(unexpected_line)
                    output_match_report["unexpected"].append(actual_line)
                    return output_match_report

    actual_iter = iter(actual_lines)

    # the unexpected line search goes through all actual lines once,
    # forcing each expected_line to come after the next line
    actual_index = 0
    for ex_line_index, expected_line in enumerate(expected_lines):
        # for actual_line in actual_iter:
        found = False
        last_actual_index = actual_index
        for x in range(actual_index, len(actual_lines)):
            actual_line = actual_lines[x]
            # print(f"#######    {expected_line}, {actual_line}, ")
            if output_type == "regex":
                if re.search(expected_line, actual_line):
                    output_match_report["matchesFound"] += 1
                    break
            else:
                if expected_line in actual_line:
                    output_match_report["matchesFound"] += 1
                    break
            actual_index += 1
        else: # if it completes (it does not find a match)
            output_match_report["missing"].append(expected_line)
            # did match occurr earlier in output?
            early_match_index = -1
            for x in range(last_actual_index-1, 0, -1):
                actual_line = actual_lines[x]
                if output_type == "regex":
                    if re.search(expected_line, actual_line):
                        early_match_index = x 
                        break
                else:
                    if expected_line in actual_line:
                        early_match_index = x 
                        break
            if early_match_index != -1:
                output_match_report["closestMatchIndex"] = early_match_index
                output_match_report["closestMatch"] = f"The expected output #{ex_line_index+1} \"{expected_line}\" is not being found after #{ex_line_index} \"{expected_lines[ex_line_index-1]}\". However, it is being found earlier in the output, which indicates the output is possibly printing the output in the wrong order. The output of the program should follow the order of the expected output (above)."
                output_match_report["closestMarker"] = " "
            else:
                
                closest_index, highlighted_text, marker = find_closest_match(expected_line, actual_lines, regex=(output_type=="regex"))

                if (closest_index is not None):
                    if last_actual_index > closest_index:
                        # if the partial match is being found before the prior expected line in the output, then we probably do not want to mention it, we will just claim it was not found.
                        pass
                    else:
                        output_match_report['closestMatchIndex'] = closest_index
                        output_match_report["closestMatch"] = highlighted_text
                        output_match_report["closestMarker"] = marker
                # else no partial match was found, so we will just tell them it was not found            
            
            # let's only find one missing thing
            break

    output_match_report["passed"] = len(output_match_report["unexpected"]) == 0 and len(output_match_report["missing"]) == 0

    return output_match_report


def is_on_path(filename):
    # Get the system's PATH environment variable
    path_dirs = os.environ.get("PATH", "").split(os.pathsep)

    # Iterate through each directory in PATH
    for directory in path_dirs:
        # Construct the full path to the file
        file_path = os.path.join(directory, filename)
        # Check if the file exists and is executable
        if os.path.isfile(file_path) and os.access(file_path, os.X_OK):
            return True

    return False


def extract_numbers_for_sorting(filename):
    match = re.search(r'(\d+)\.(\d+)\.(\d+)', os.path.basename(filename))
    if match:
        major, middle, minor = match.groups()
        # Construct a tuple with integer parts to ensure proper comparison
        return (int(major)*100+int(middle), int(minor))
    else:
        match = re.search(r'(\d+)\.(\d+)', os.path.basename(filename))
        if match:
            major, minor = match.groups()
            # Construct a tuple with integer parts to ensure proper comparison
            return (int(major), int(minor))
        return (-1, -1)


def extract_numbers(filename):
    match = re.search(r'(\d+)\.(\d+)\.(\d+)', os.path.basename(filename))
    if match:
        major, middle, minor = match.groups()
        # Construct a tuple with integer parts to ensure proper comparison
        return (int(major), int(middle), int(minor))
    else:
        match = re.search(r'(\d+)\.(\d+)', os.path.basename(filename))
        if match:
            major, minor = match.groups()
            # Construct a tuple with integer parts to ensure proper comparison
            return (int(major), int(minor), 0)
        return (-1, -1, -1)


def file_output_failed_test_information(target_path, test, args, input_data, expected_output_list, test_name, test_description, check_file, actual_output_list, out_match_report, case_sensitive=False, start_time=None, hidden_test=False, output_type=""):
    tmp_test_outputdir = os.path.join("/tmp", "test_output")
    os.makedirs(tmp_test_outputdir, mode=0o755, exist_ok=True)

    failed_test_message(target_path, args, input_data, test_name, test_description, start_time, expected_output=expected_output_list, message=f"missing output in {check_file}", hidden_test=hidden_test, output_type=output_type)

    if out_match_report["matchesFound"] > 0:
        print(f"\tMatches found    : {GREEN}{out_match_report['matchesFound']} {RESET_COLOR}out of {len(expected_output_list)}")

    if len(out_match_report["missing"]) > 0:
        print(f"\tMissing from file: {ORANGE}" + ', '.join(out_match_report["missing"]) + RESET_COLOR)

    if not hidden_test or os.path.exists("/home/me"):
        expected_normalized = '\n'.join(normalize_whitespace_and_case(line, case_sensitive) for line in expected_output_list)
        preprocessed_expected_filename = os.path.join(tmp_test_outputdir, f"{test}_expected_in_{os.path.basename(check_file)}.output")
        with open(preprocessed_expected_filename, 'w') as f:
            f.write(expected_normalized)

        # Write actual output to a temporary file for icdiff comparison
    actual_normalized = '\n'.join(normalize_whitespace_and_case(line, case_sensitive) for line in actual_output_list)

    pattern = r"pwn.college\{.*?\}"
        # Use re.sub to replace the pattern with an empty string
    actual_normalized = re.sub(pattern, "", actual_normalized, flags=re.DOTALL)

    preprocessed_actual_filename = os.path.join(tmp_test_outputdir, f"{test}_actual_{os.path.basename(check_file)}.output")

    with open(preprocessed_actual_filename, 'w') as f:
        f.write(actual_normalized)

    print(f"--------<[ {test} Output for {os.path.basename(check_file)} located at {preprocessed_actual_filename} ]>--------")
    print(actual_normalized)
    print(f"{DARK_GREY}↑ EOF ↑{RESET_COLOR}")
    print(DARK_GREY + f"-"*80 + RESET_COLOR)
    print_nonprintable_char_report(actual_normalized, preprocessed_actual_filename)
    


def output_failed_test_information(target_path, test, args, input_data, expected_output_list, test_name, test_description, actual_output_list, out_match_report, case_sensitive=False, start_time=None, hidden_test=False,output_type=""):
    tmp_test_outputdir = os.path.join("/tmp", "test_output")
    os.makedirs(tmp_test_outputdir, mode=0o755, exist_ok=True)

    failed_test_message(target_path, args, input_data, test_name, test_description, start_time, expected_output=expected_output_list, hidden_test=hidden_test,output_type=output_type, missing=out_match_report["missing"])

    if hidden_test and not os.path.exists("/home/me"):
        return

    closestMatchExist = False
    if out_match_report["matchesFound"] > 0:
        print(f"\tMatches found: {GREEN}{out_match_report['matchesFound']} {RESET_COLOR}out of {len(expected_output_list)}")

    if len(out_match_report["missing"]) > 0:
        if 'closestMatchIndex' in out_match_report:
            lineno = f"{out_match_report['closestMatchIndex']+1}"
            print(f"\tFailed to find in output {' ' * len(lineno)} : \"{YELLOW}" + ', '.join(out_match_report["missing"]) + '"' + RESET_COLOR)
            print(f"\tClosest match is at line {lineno} : {out_match_report['closestMatch']}")
            closestMatchExist = True
        else:
            print(f"\tFailed to find in output: {YELLOW}\"" + ', '.join(out_match_report["missing"]) + '"' + RESET_COLOR)
    
    # target_text_path = ' '.join([target_path])
    # target_text_path = target_text_path.replace("/challenge/system_tests/", "./")

    # print(f"\tRun simlar test: {target_text_path} {' '.join(args)} {RESET_COLOR}")
    
    if len(out_match_report["unexpected"]) > 0:
        print(f"\tShould not have found in output: {RED}" + ', '.join(out_match_report["unexpected"]) + RESET_COLOR)
        print(f"\tUnexpected output found using: {ORANGE}" + ', '.join(out_match_report["unexpectedToken"]) + RESET_COLOR)

    expected_normalized = '\n'.join(normalize_whitespace_and_case(line, case_sensitive) for line in expected_output_list)
    preprocessed_expected_filename = os.path.join(tmp_test_outputdir, f"{test}_expected_normalized.output")
    with open(preprocessed_expected_filename, 'w') as f:
        f.write(expected_normalized)

        # Write actual output to a temporary file for icdiff comparison
    actual_normalized = '\n'.join(normalize_whitespace_and_case(line, case_sensitive) for line in actual_output_list)

    pattern = r"pwn.college\{.*?\}"
        # Use re.sub to replace the pattern with an empty string
    actual_normalized = re.sub(pattern, "", actual_normalized, flags=re.DOTALL)

    preprocessed_actual_filename = os.path.join(tmp_test_outputdir, f"{test}_actual_normalized.output")

    with open(preprocessed_actual_filename, 'w') as f:
        f.write(actual_normalized)

    if closestMatchExist:
        print(f"--------<[ {test}   (marked output of {tmp_test_outputdir}/{test}_actual_normalized.output) ]>--------")
        closest_match_index = out_match_report["closestMatchIndex"]
        start = 0
        if closestMatchExist > OUTPUT_FILE_LINE_LIMIT:
            print(f"{DARK_GREY}...skipping (get the full output using `cat <filename>`)...{RESET_COLOR}")
            start = closestMatchExist - 10
        actual_normalized_list = [normalize_whitespace_and_case(line, case_sensitive) for line in actual_output_list]
        for index in range(start, closest_match_index+OUTPUT_FILE_LINE_LIMIT):
            if index >= len(actual_normalized_list):
                break
            if index == closest_match_index:
                print(f"{DARK_GREY}{index+1:<2}{RESET_COLOR} " + out_match_report["closestMatch"])
                print(f"   " + out_match_report["closestMarker"])
            else:
                print(f"{DARK_GREY}{index+1:<2}{RESET_COLOR} " + actual_normalized_list[index])
        else:
            print(f"{DARK_GREY}...skipping (get the full output using `cat <filename>`)...{RESET_COLOR}")
        print(f"{DARK_GREY}↑ EOF ↑{RESET_COLOR}")
        print(DARK_GREY + f"-"*80 + RESET_COLOR)
        print_nonprintable_char_report(actual_normalized, preprocessed_actual_filename)
    elif len(out_match_report["unexpected"]) > 0:
        # Unexpected output found, let's grep the output file to show the user
        env_vars = os.environ.copy()          # Start with a copy of the current environment
        env_vars['GREP_COLORS'] = 'mt=01;33'  # Change grep color to bold yellow
        skipped_lable = ""
        print(f"--------<[ {test} Unexpected token found in output ]>--------")
        if (len(actual_output_list) > OUTPUT_FILE_LINE_LIMIT):
            cmd=["grep","--color=always", "-n", "-A10", "-B10", "-P", f".*{out_match_report['unexpectedToken'][0]}.*", preprocessed_actual_filename]            
            skipped_lable = f"{DARK_GREY}Actual Output File   : ...skipped lines, get the full output using: cat {preprocessed_actual_filename}{RESET_COLOR}"
        else:
            cmd=["grep","--color=auto", "-n", "-P", f".*{out_match_report['unexpectedToken'][0]}+.*" + "|(?=.)", preprocessed_actual_filename]
            
        result = subprocess.run(cmd, env=env_vars, capture_output=True, text=True)
        print(result.stdout)
        if result.returncode != 0:
            print(result.stderr)
        print(f"{DARK_GREY}↑ EOF ↑{RESET_COLOR}")
        print(DARK_GREY + f"-"*80 + RESET_COLOR)
        print_nonprintable_char_report(actual_normalized, preprocessed_actual_filename)
        if len(skipped_lable) > 0:
            print(f"{skipped_lable}")
        else:
            print(f"{DARK_GREY}Actual Output File   : {preprocessed_actual_filename}{RESET_COLOR}")
    else:
        print(f"--------<[ {test} Difference between Expected Output and Actual Program Output ]>--------")
        tmp_test_diff_results = os.path.join(tmp_test_outputdir, f"{test}.diff")
        run_icdiff(preprocessed_expected_filename, preprocessed_actual_filename, tmp_test_diff_results)

        print(f"{DARK_GREY}↑ EOF ↑{RESET_COLOR}")
        print(DARK_GREY + f"-"*80 + RESET_COLOR)
        print_nonprintable_char_report(actual_normalized, preprocessed_actual_filename)
        print(f"{DARK_GREY}Expected Output File : {preprocessed_expected_filename}")
        print(f"Actual Output File   : {preprocessed_actual_filename}")
        print(f"Diff Results File    : {tmp_test_diff_results}{RESET_COLOR}")

    print("")


def failed_test_message(target_path, args, input_data, test_name, test_description, start_time=None, expected_output=None, message="", hidden_test=False, output_type="", missing=[]):
    print(f"{RED}FAIL{RESET_COLOR} {test_name} {message}")
    formmated_args = []

    for param in args:
        if target_path.endswith("gdb") and param == "-batch":
            continue
        if target_path.endswith("gdb") and param == "quit":
            param = "list"
        

        if ' ' in param:
            # Surround parameters with spaces in single quotes
            formmated_args.append(f"'{param}'")
        else:
            formmated_args.append(param)

    print(f"\tTest Desc        : {test_description}")
    # Check if os.path.basename(target_path) is found on the command path
    if is_on_path(os.path.basename(target_path)):
        local_path = os.path.basename(target_path)
    else:
        local_path = f"./{os.path.basename(target_path)}"
    #local_path = f"/challenge/bin/{os.path.basename(target_path)}"


    if hidden_test and not os.path.exists("/home/me"):
        print("\tProgram Input    : HIDDEN")
    else:
        if target_path.endswith("gdb"):
            print(f"\tManually Input (follow each command with a newline)   : {input_data.replace("\n"," ")}")    
            print(f"\tRun Test yourself:{BLUE} {' '.join([local_path])} {' '.join(formmated_args)}{RESET_COLOR}") 
        else:
            print(f"\tProgram Input    : {repr(input_data)}")
            if output_type == "regex":
                if expected_output:
                    print(f"\tRun Test yourself:{BLUE} printf {repr(input_data)} | {' '.join([local_path])} {' '.join(formmated_args)} {RESET_COLOR}\n\t\tLook for the missing output.")
            else:
                if target_path.endswith("main.bin"):
                    print(f"\tRun Test yourself:{BLUE} printf {repr(input_data)} | {' '.join([local_path])} {' '.join(formmated_args)}{RESET_COLOR}")
                
        if expected_output and not hidden_test:
            print("\t                   Compare your output with the expected output below.")
        if output_type == "regex":
            print("\t                   In expected output, `.*` matches any characters and `\\s*` matches any spaces.")

    if expected_output is not None:
        if hidden_test and not os.path.exists("/home/me"):
            print(f"\tExpected Output  : HIDDEN")
            # print(f"\tExpected Output  : {expected_output}")
        else:

            if len(missing) > 0:
                new_out = []
                first_match_index = -1
                match_index = -1
                mark_pre = False
                mark_post = False
                # highlight the missing expected output in RED
                for m in missing:
                    for ex_index, ex in enumerate(expected_output):
                        ex = f'"{ex}"'
                        higlighted_string = highlight_keyword(ex, m)
                        new_out.append(higlighted_string)
                        if ex.lower().find(m.lower()) > -1:
                            if first_match_index == -1:
                                first_match_index = ex_index
                            match_index = ex_index
                starting_point = max(0, first_match_index - 5)
                ending_point = min(len(expected_output), match_index + 5)
                # mark up to 5 predecessing and 5 succeeding output values in DARK_GREY
                for i in range(starting_point, first_match_index):
                    new_out[i] = f"{DARK_GREY}{new_out[i]}{RESET_COLOR}"
                    mark_pre = True
                for i in range(match_index+1, ending_point):
                    new_out[i] = f"{DARK_GREY}{new_out[i]}{RESET_COLOR}"
                    mark_post = True
                #print(f"{first_match_index=}, {match_index=}, {starting_point=}, {ending_point=}")
                print(f"\tExpected Output  : [ ", end="")
                if mark_pre:
                    print(f"{DARK_GREY}...{RESET_COLOR}", end="")
                # if we don't convert to string, it will not print the color                
                print(', '.join(new_out[starting_point:ending_point]), end="")
                if mark_post:
                    print(f"{DARK_GREY}...{RESET_COLOR}", end="")
                print(" ]")
            else:
                print(f"\tExpected Output  : All expected output was found in the program output")

    if start_time is not None:
        print(f"\tTest ran in      : {time.time()-start_time:.2f}s")

def highlight_keyword(text, keyword):
    idx = text.lower().find(keyword.lower())
    if idx == -1:
        return text
    end = idx + len(keyword)
    return text[:idx] + YELLOW + text[idx:end] + RESET_COLOR + text[end:]

def pick_random_word(file_path):
    try:
        with open(file_path, 'r') as file:
            words = file.read().splitlines()
            if not words:
                return "No words found in the file."
            rando =  random.choice(words)
            if "\n" not in rando:
                rando = rando + "\n"
            return rando
    except FileNotFoundError:
        return ""


def demote():
    """
    Change the user ID and group ID of the process.
    """
    user_uid = 1000  # UID for the user
    user_gid = 1000  # GID for the user
    os.setgid(user_gid)
    os.setuid(user_uid)


def check_if_direct_flag_access(command_args, cwd, input_data, env):
    # Include strace in the command with the specific tracing options
    strace_cmd = ["strace", "-e", "trace=openat,read", "-f"] + command_args

    try:
        # Run the command with strace under the given conditions
        process = subprocess.run(
            command_args,
            cwd=cwd,
            input=input_data if isinstance(input_data, bytes) else input_data.encode('utf-8'),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True
        )

        # Check stderr for attempts to read /flag
        if "/flag" in process.stderr:
            return True
        return False

    except subprocess.CalledProcessError as e:
        print(f"Error during command execution: {e}")
        return False


def run_target_program(test, working_directory, target_path, args, input_data, model_program=False, environmentVar={}, return_code=0, expected_output=None, hidden_test=False, test_type="normal"):
    result = None
    try:

        # Use longer timeout for valgrind tests (they run much slower)
        if test_type == "valgrind":
            timeout_command = ['timeout', '-k','2', '60']
            subprocess_timeout = 30
        else:
            timeout_command = ['timeout', '-k','2', '10']
            subprocess_timeout = 3
        command = timeout_command + [target_path] + args
        print(f"target_path: {target_path}")
        if ".class" in target_path:
            # If the target is a Java class, we need to run it with java
            command = ['java', '-cp', working_directory] 
            target_path = os.path.join(working_directory, target_path)
            command += [os.path.basename(target_path).replace('.class', '')] + args
            print(f"Running Java class: {command} ")

        # print("[run_target_program] " +" ".join(command))
        # print(f"[run_target_program]  {source_dir}")
        # print(f"[run_target_program] {input_data}")
        # print(f"[run_target_program] {environmentVar=}")
        environmentVar.update(os.environ)
        do_check = return_code == 0

        if hidden_test:
            print("Executing hidden test")
            # if check_if_direct_flag_access([target_path] + args, cwd=working_directory, input_data=input_data, env=environmentVar):
            #     print("Error direct access of /flag detected in program, this is not permitted, please remove the code opening /flag")
            #     with open("/home/hacker/.local/share/ultima/error.log", "a+") as wf:
            #         current_datetime = datetime.now()
            #         # Convert to ISO 8601 format
            #         iso_format_datetime = current_datetime.isoformat()
            #         wf.write(f"{iso_format_datetime} Error direct access of /flag detected in program, this is not permitted, please remove the code opening /flag\n")

            result = subprocess.run(command, cwd=working_directory, input=input_data, text=True, encoding='latin-1',
                                capture_output=True, timeout=subprocess_timeout, check=do_check, env=environmentVar)
        else:
            if ED_ENV:
                result = subprocess.run(command, cwd=working_directory, input=input_data, text=True, encoding='latin-1',
                                    capture_output=True, timeout=subprocess_timeout, check=do_check, env=environmentVar)
            else:
                result = subprocess.run(command, cwd=working_directory, input=input_data, text=True, encoding='latin-1',
                                    capture_output=True, timeout=subprocess_timeout, check=do_check, env=environmentVar, preexec_fn=demote)
        if result.returncode == 124:
            raise subprocess.TimeoutExpired("timeout caught it", 10)
        if not do_check:
            result.returncode == return_code

    except subprocess.TimeoutExpired as e:
        print(f"The execution ran for too long for {os.path.basename(target_path)}")
        if model_program:
            print("The execution of modelGood.bin took too long ")
            print("Try again if it occurrs again, please contact support via Discord")
        else:
            print("Your program did not finish within the test time limit. Check for a loop that never ends or input still being read after EOF.")
            formmated_args = []
            for param in args:
                if target_path.endswith("gdb") and param == "-batch":
                    continue
                if target_path.endswith("gdb") and param == "quit":
                    param = "list"

                if ' ' in param:
                    # Surround parameters with spaces in single quotes
                    formmated_args.append(f"'{param}'")
                else:
                    formmated_args.append(param)
            print(f"\tCommand          :{BLUE} {' '.join([target_path])} {' '.join(formmated_args)}{RESET_COLOR}")
            print(f"\tInput Data:      :{repr(input_data)}")

            # Create output directory
            tmp_test_outputdir = os.path.join("/tmp", "test_output")
            os.makedirs(tmp_test_outputdir, mode=0o755, exist_ok=True)

            if result is not None:
                if len(result.stdout) > 0:
                    stdout_file = os.path.join(tmp_test_outputdir, f"{test}_timeout_stdout.txt")
                    with open(stdout_file, 'w') as f:
                        f.write(result.stdout)
                    print("\tStandard Output:")
                    if len(result.stdout) > 5000:
                        print(result.stdout[:5000])
                        print(f"{DARK_GREY}... truncated, see full output in {stdout_file}{RESET_COLOR}")
                    else:
                        print(result.stdout)  
                
                if len(result.stderr) > 0:
                    stderr_file = os.path.join(tmp_test_outputdir, f"{test}_timeout_stderr.txt")
                    with open(stderr_file, 'w') as f:
                        f.write(result.stderr)
                    print("\tStandard Error:")
                    if len(result.stderr) > 5000:
                        print(result.stderr[:5000])
                        print(f"{DARK_GREY}... truncated, see full output in {stderr_file}{RESET_COLOR}")
                    else:
                        print(result.stderr)
            else:
                if e.stdout is not None and len(e.stdout) > 0:
                    stdout_file = os.path.join(tmp_test_outputdir, f"{test}_timeout_stdout.txt")
                    stdout_text = e.stdout if isinstance(e.stdout, str) else e.stdout.decode('utf-8', errors='replace')
                    with open(stdout_file, 'w') as f:
                        f.write(stdout_text)
                    print("\tStandard Output:")
                    if len(stdout_text) > 5000:
                        print(stdout_text[:5000])
                        print(f"{DARK_GREY}... truncated, see full output in {stdout_file}{RESET_COLOR}")
                    else:
                        print(stdout_text)
                
                if e.stderr is not None and len(e.stderr) > 0:
                    stderr_file = os.path.join(tmp_test_outputdir, f"{test}_timeout_stderr.txt")
                    stderr_text = e.stderr if isinstance(e.stderr, str) else e.stderr.decode('utf-8', errors='replace')
                    with open(stderr_file, 'w') as f:
                        f.write(stderr_text)
                    print("\tStandard Error:")
                    if len(stderr_text) > 5000:
                        print(stderr_text[:5000])
                        print(f"{DARK_GREY}... truncated, see full output in {stderr_file}{RESET_COLOR}")
                    else:
                        print(stderr_text)
        sys.exit(104)
    except subprocess.CalledProcessError as cpe:
        print(f"\n{test}: {YELLOW} ERROR {os.path.basename(target_path)} {RESET_COLOR}")
        formmated_args = []
        for param in args:
            if target_path.endswith("gdb") and param == "-batch":
                    continue
            if target_path.endswith("gdb") and param == "quit":
                param = "list"

            if ' ' in param or len(param) == 0:
                # Surround parameters with spaces in single quotes
                formmated_args.append(f"'{param}'")
            else:
                formmated_args.append(param)

        print(f"\tCommand          :{BLUE} {' '.join([target_path])} {' '.join(formmated_args)}{RESET_COLOR}")
        print(f"\tCommand returned non-zero exit status of {cpe.returncode}")
        print(f"\tProgram Input    : {'HIDDEN' if hidden_test else repr(input_data)}")

        if expected_output is not None:
            if hidden_test:
                print(f"\tExpected Output  : HIDDEN")
            else:
                print(f"\tExpected Output  : {expected_output}")

        if cpe.returncode == -signal.SIGSEGV:
            print(f"\tError: {RED}Segmentation fault (SIGSEGV){RESET_COLOR}")
            print("\tNext step: reproduce the crash under gdb and run `bt` to locate the failing call.")
            print("\tCheck pointer values, array bounds, and string termination near that call.")
        elif "stack smashing" in (cpe.stderr or "").lower():
            print(f"\tError: {RED}Stack smashing{RESET_COLOR}")
            print("\tNext step: check writes past local arrays and inspect the failing call under gdb.")
        elif cpe.returncode < 0:
            print(f"\tProgram terminated by signal {-cpe.returncode}.")
            print("\tNext step: reproduce the crash under gdb and run `bt` to locate the failing call.")
        else:
            print(f"\tProgram exited with status {cpe.returncode} before output could be compared.")
            print("\tNext step: inspect standard error and the program's return statements.")

        # Create output directory
        tmp_test_outputdir = os.path.join("/tmp", "test_output")
        os.makedirs(tmp_test_outputdir, mode=0o755, exist_ok=True)

        if len(cpe.stdout) > 0:
            stdout_file = os.path.join(tmp_test_outputdir, f"{test}_error_stdout.txt")
            with open(stdout_file, 'w') as f:
                f.write(cpe.stdout)
            print("\tStandard Output:")
            if len(cpe.stdout) > 5000:
                print(cpe.stdout[:5000])
                print(f"{DARK_GREY}... truncated, see full output in {stdout_file}{RESET_COLOR}")
            else:
                print(cpe.stdout)
        
        if len(cpe.stderr) > 0:
            stderr_file = os.path.join(tmp_test_outputdir, f"{test}_error_stderr.txt")
            with open(stderr_file, 'w') as f:
                f.write(cpe.stderr)
            print("\tStandard Error:")
            if len(cpe.stderr) > 5000:
                print(cpe.stderr[:5000])
                print(f"{DARK_GREY}... truncated, see full output in {stderr_file}{RESET_COLOR}")
            else:
                print(cpe.stderr)
        
        if (model_program):
            print("\nTry again if it occurrs again, please contact support via Discord")

        sys.exit(121)

    except Exception as ex:

        print(f"\n{test}: {YELLOW}Execution ERROR while running {os.path.basename(target_path)} {ex} {RESET_COLOR}")
        import traceback

        traceback.print_exc()

        if (model_program):
            print("\nTry again if it occurrs again, please contact support via Discord")

        sys.exit(121)

    actual_output = result.stdout
    if (len(result.stderr) > 0):
        actual_output = result.stdout + "-"*100 + "\n" + result.stderr

    return actual_output


def nonprintable_test(target_path, args, input_data, test_name, test_description, actual_output, start_time, output_type=""):
    if NON_PRINTABLE_REGEX.findall(actual_output):
        failed_test_message(target_path, args, input_data, test_name, test_description, start_time=start_time, output_type=output_type)

        print(f"Output contains non-printable characters. This is usually caused by using a c-string that's not terminated with a NULL ")
        print("or using a single character char as a string in a string function. See recent Lab where we created a function for ")
        print("printing non-printable characters in C, use the function to see where the non-printable characters are introduced.")
        print("The output below shows where the non-printable characters are appearing.")
        print("------- [ Marked Output ] -------")

        marked_output = format_nonprintable_chars(actual_output)
        print(f"{marked_output}")
        print("")
        return False
    return True


def run_reset_commands(reset_commands):

    for cmd in reset_commands:
        try:
            result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as e:
            print(f"Failed reset command {cmd} with return code {e.returncode}\n{e.stdout}\n{e.stderr}")
            send_test_results(passed_all_tests=False, test_message=f"Failed reset command: {cmd}")
            sys.exit(102)


# Get the list of test files and sort them numerically
def run_test(source_dir, test_dir, test_json_file, target_path=None, expect_failure=False, case_sensitive=False, hidden_test=False, skip_template_diffs=False):

    test = os.path.splitext(os.path.basename(test_json_file))[0]
    failed_test_info = {'test': test, 'test_name': '', 'missing_output': ''}
    working_dir = source_dir
    try:
        with open(test_json_file, "r") as tjf:
            test_json = json.load(tjf)
    except json.decoder.JSONDecodeError as jde:
        print(f"An error was encountered reading the test case {test_json_file}")
        print(jde)
        send_test_results(passed_all_tests=False, test_message=f"Malformed test JSON: {test_json_file}")
        sys.exit(27)

    # Check if this is a template diff test that should be skipped
    if skip_template_diffs:
        target_filename = test_json.get("target", "")
        args = test_json.get("args", [])
        if target_filename == "diff" and any("/challenge/template" in arg for arg in args):
            test_name = test_json.get('name', '')
            if len(test_name) > 1:
                test_name = f" - {test_name}"
            print(f"{YELLOW}SKIP{RESET_COLOR} {test_name} (template diff test skipped with -u option)")
            return "skipped"

    reset_commands = test_json.get("resetCommands",[])

    if len(reset_commands) > 0:
        run_reset_commands(reset_commands)

    other_compile_args = test_json.get("otherCompileArgs", [])    
    alt_target_name = test_json.get("altTargetName", "altmain.bin")
    if len(other_compile_args) > 0:
        compile_program(source_dir, other_compile_args=other_compile_args, alt_target_name=alt_target_name)
        source_alt_main_bin = os.path.join(source_dir, alt_target_name)
        system_alt_test_main_bin = os.path.join(SYSTEM_TESTS_DIR, alt_target_name)
        if (os.path.exists(source_alt_main_bin)):
            kill_process(system_alt_test_main_bin)
            kill_process(source_alt_main_bin)
            shutil.copy(source_alt_main_bin, system_alt_test_main_bin)

    if target_path is None:
        target_filename = test_json.get("target", "main.bin")
        source_binary_path = os.path.join(working_dir, target_filename)
        # this exception is because test cases using gdb receive ./main.bin (I'm not sure this is still needed)
        if working_dir == "/challenge/model" and (test_json.get("type", "normal") == "gdb"):
            # copying the debug version of model/main.bin to system_tests

            working_dir = test_dir


        elif working_dir == "/challenge/model" and (test_json.get("type", "normal") == "valgrind"):
            # in this case let's copy /challenge/modelGood.bin if exists to /challenge/system_tests, so that we can run the valgrind tests from /challenge/system_tests
            working_dir = test_dir
            temp_bin_check = os.path.join(working_dir, "main.bin")

        else:
            working_dir = test_dir

        if not os.path.exists(source_binary_path):
            # this little addition was because root did not have the nix path in its path thus
            # when executing as root which was finding the wrong gdb
            if (os.path.exists(f"/nix/var/nix/profiles/default/bin/{target_filename}")):
                exec_path = f"/nix/var/nix/profiles/default/bin/{target_filename}"
            else:
                exec_path = shutil.which(target_filename)
            if exec_path:
                target_path = exec_path
        else:
            test_binary_path = os.path.join(test_dir, target_filename)

            target_path = test_binary_path

    # print(f"{target_path=}")
    test_type = test_json.get("type", "output_search")

    create_files = test_json.get("createFiles",[])
    if len(create_files) > 0:
        for finfo in create_files:
            filepath = finfo["filepath"]
            if "<testsdir>" in filepath:
                filepath = filepath.replace("<testsdir>", test_dir + "/")
            else:
                filepath = os.path.join(test_dir, filepath)
            with open(filepath, "w") as wf:
                wf.write(finfo["filedata"])
            os.chmod(filepath, 0o666)
            tmp_test_outputdir = os.path.join("/tmp", "test_output")
            os.makedirs(tmp_test_outputdir, mode=0o755, exist_ok=True)
            test_file = os.path.join(tmp_test_outputdir, f"{test}_data_{os.path.basename(filepath)}")
            shutil.copy(filepath, test_file)

    args = [a.replace("<testsdir>", test_dir + "/").replace("<sourcedir>", source_dir + "/")
            for a in test_json.get("args",[])]
    args = resolve_hidden_template_args(args)

    input_data = test_json.get("input", "")

    if isinstance(input_data, list):
        input_data = '\n'.join(input_data)
    input_data += "\n"

    if test_json.get("type", "") == "model_good_compare":
        random_input = test_json.get("random_input", "")
        if len(random_input) > 0 and os.path.exists(random_input):
            input_data = pick_random_word(random_input)

        expected_output = run_target_program(test, "/challenge/", "/challenge/modelGood.bin", args, input_data, model_program=True, hidden_test=hidden_test, test_type=test_type)
        expected_output_list = [line for line in expected_output.splitlines() if len(line) > 1]
    else:
        expected_output_list = test_json.get("output", [])

    expected_output_list = [string for string in expected_output_list if string.strip()]

    if "/challenge/" in test_json_file:
        print(f"System {test}: ", end="")
        if len(expected_output_list) == 0 and test_type == "output_search":
           raise ImportError("Test case is misconfigured, it is missing expected output")
    else:
        print(f"User {test}: ", end="")
        if len(expected_output_list) == 0 and test_type == "output_search":
            print(f"{RED}FAIL{RESET_COLOR} because no output has been defined for user test yet.")
            return False

    return_code = test_json.get("returnCode", 0)
    start_time = time.time()
    
    # primary execution of the target program with the current system test
    actual_output = run_target_program( test, working_dir, target_path, args, input_data, environmentVar=test_json.get("testEnvironmentVars",{}),
                                       return_code=return_code, expected_output=expected_output_list, hidden_test=hidden_test, test_type=test_type)

    test_name = test_json.get('name', '')
    test_description = test_json.get('description', '')

    if len(test_name) == 0:
        if expect_failure:
            test_name = test_json.get('nameOfModelBadTest', '')
            test_description = test_json.get('descriptionOfModelBadTest', '')
        else:
            test_name = test_json.get('nameOfModelGoodTest', '')
            test_description = test_json.get('descriptionOfModelGoodTest', '')
    if len(test_name) > 1:
        test_name = f" - {test_name}"

    test_name = test_name.replace("<testfilename>", os.path.basename(target_path))
    test_description = test_description.replace("<testfilename>", os.path.basename(target_path))
    
    failed_test_info['test_name'] = test_name

    if not test_json.get("allow_nonprintable_chars", True) and not nonprintable_test(target_path, args, input_data, test_name, test_description, actual_output, start_time=start_time):
       failed_test_info['missing_output'] = 'non-printable characters'
       return (False, failed_test_info)

    if test_type == "output_exact":
        expected_exact = test_json.get("exactOutput")
        if not isinstance(expected_exact, str):
            raise ValueError(f"Test case {test_json_file} needs a string exactOutput")
        alternatives = test_json.get("exactOutputAlternatives", [])
        if not isinstance(alternatives, list) or not all(isinstance(value, str) for value in alternatives):
            raise ValueError(f"Test case {test_json_file} needs a list of string exactOutputAlternatives")
        matches = actual_output in [expected_exact, *alternatives]
        if matches != expect_failure:
            print(f"{GREEN}\u2714 PASS{RESET_COLOR} {test_name} ran in {time.time()-start_time:.2f}s")
            return True
        failed_test_message(target_path, args, input_data, test_name, test_description,
                            start_time, hidden_test=hidden_test, output_type="")
        print(f"Expected exact stdout: {expected_exact!r}")
        print(f"Actual stdout:         {actual_output!r}")
        failed_test_info['missing_output'] = 'exact stdout mismatch'
        return (False, failed_test_info)
    elif test_type == "output_size":
        if len(actual_output) < test_json["max_size"]:
            print(f"{GREEN}\u2714 PASS{RESET_COLOR} {test_name} ran in {time.time()-start_time:.2f}s")
            return True
        else:
            failed_test_message(target_path, args, input_data, test_name, test_description, start_time, hidden_test=hidden_test, output_type="")
            print(f"Output was too large {len(actual_output)}b, the maximum allowed is {test_json['max_size']}b. Please remove extra prints and resubmit.")
            failed_test_info['missing_output'] = 'output too large'
            return (False, failed_test_info)
    elif test_type == "output_lines":
        if len(actual_output.splitlines()) < test_json["max_lines"]:
            print(f"{GREEN}\u2714 PASS{RESET_COLOR} {test_name} ran in {time.time()-start_time:.2f}s")
            return True
        else:
            failed_test_message(target_path, args, input_data, test_name, test_description, start_time, hidden_test=hidden_test, output_type="")
            print(f"Output was too large {len(actual_output.splitlines())} lines, the maximum allowed is {test_json['max_lines']} lines. Please remove extra prints and resubmit.")
            failed_test_info['missing_output'] = 'too many output lines'
            return (False, failed_test_info)
    else:
        actual_output_list = actual_output.splitlines()
        check_file = test_json.get("checkFile", {})
        output_type = test_json.get("output_type", "")
        check_filepath = check_file.get("filepath", "")

        if check_filepath != "":
            check_filepath = check_filepath.replace("<testsdir>", test_dir + "/")
            with open(check_filepath, "r") as rf:
                actual_lines_in_file_list = rf.read().splitlines()

            expected_file_out_list = check_file.get("output",[])
            file_out_report = match_file_output(expected_file_out_list, actual_lines_in_file_list, output_type, case_sensitive)

            # if failed test then print error and exit
            if (not file_out_report["passed"]):
                file_output_failed_test_information(target_path, test, args, input_data, expected_file_out_list, test_name, test_description, check_filepath, actual_lines_in_file_list, file_out_report, case_sensitive=case_sensitive, start_time=start_time, hidden_test=hidden_test,output_type=output_type)
                missing_output_str = ', '.join(file_out_report.get("missing", []))
                failed_test_info['missing_output'] = missing_output_str
                return (False, failed_test_info)

        out_match_report = match_output(expected_output_list, actual_output_list,  test_json.get("unexpectedOutput",[]), output_type, case_sensitive=case_sensitive)

        if (out_match_report["passed"] and expect_failure == False) or (not out_match_report["passed"] and expect_failure==True):
            print(f"{GREEN}\u2714 PASS{RESET_COLOR} {test_name} ran in {time.time()-start_time:.2f}s")
            if test_json.get("print_output", False):
                print(f"Output for {test}")
                print(actual_output);
            return True
        else:
            output_failed_test_information(target_path, test, args, input_data, expected_output_list, test_name, test_description, actual_output_list, out_match_report, case_sensitive=case_sensitive, start_time=start_time, hidden_test=hidden_test,output_type=output_type)
            missing_output_str = ', '.join(out_match_report.get("missing", []))
            failed_test_info['missing_output'] = missing_output_str
            return (False, failed_test_info)
    return (False, failed_test_info)

#
def validate_user_test_files(user_test_paths, template_dir="/challenge/template/user_tests"):
    """Explain missing and unchanged starter tests before running the models."""
    valid = True
    for user_path in user_test_paths:
        template_path = os.path.join(template_dir, os.path.basename(user_path))
        if not os.path.isfile(user_path):
            print(f"{RED}User test missing:{RESET_COLOR} {user_path}")
            if os.path.isfile(template_path):
                print(f"Create it by copying {template_path}, then edit the new file.")
            else:
                print("Create the required JSON test file at that path.")
            valid = False
            continue

        if not os.path.isfile(template_path):
            continue
        try:
            with open(user_path, encoding="utf-8") as user_file, open(template_path, encoding="utf-8") as template_file:
                unchanged = json.load(user_file) == json.load(template_file)
        except (OSError, ValueError):
            # Let the normal test loader report a malformed JSON file.
            continue
        if unchanged:
            print(f"{RED}User test still matches the starter template:{RESET_COLOR} {user_path}")
            print("The 'input' list contains lines sent to your program in order; keep or edit them.")
            print("Replace the placeholder in the 'output' list with expected program output.")
            print("Use a separate list entry for each result you want to check. Save the JSON file, then run selftest.")
            valid = False
    return valid


def verify_user_tests_unique(user_test_paths, test_dir):

    if test_dir is None or not os.path.exists(test_dir):
        return True

    test_cases = sorted(
        [os.path.join(test_dir, file) for file in os.listdir(test_dir) if file.startswith("stest") and file.endswith(".json")],
        key=extract_numbers_for_sorting
    )

    for ut_path in user_test_paths:
        with open(ut_path, "r") as rj:
            ut_json = json.load(rj)
        for test_json_file in test_cases:
            with open(test_json_file, "r") as rj:
                systest_json = json.load(rj)
            for user_arg in ut_json.get("args",[]):
                if len(user_arg) < 4:
                    continue
                for sys_arg in systest_json.get("args",[]):
                    user_arg = normalize_whitespace_and_case(user_arg.strip())
                    sys_arg = normalize_whitespace_and_case(sys_arg.strip())
                    if (user_arg == sys_arg):
                        print(f"Error: Argument in {os.path.basename(ut_path)} matches a system test argument, please use different argument values")
                        return False
                    if os.path.exists(user_arg) and os.path.exists(sys_arg):
                        user_arg = os.path.realpath(user_arg)
                        user_arg = os.path.normpath(user_arg)
                        sys_arg = os.path.realpath(sys_arg)
                        sys_arg = os.path.normpath(sys_arg)
                        if (user_arg == sys_arg):
                            print(f"Error: Argument in {os.path.basename(ut_path)} matches a system test argument, you cannot use the system test files for testing, please create your own files.")
                            return False
                        if filecmp.cmp(user_arg, sys_arg, shallow=False):
                            print(f"Error: the contents of a file path used in {os.path.basename(ut_path)} matches a system test file. The files {user_arg} and {sys_arg} are identical. Please use different files for testing.")
                            return False
                    
            for user_input in ut_json.get("input",[]):
                if len(user_input) < 4:
                    continue
                for sys_input in systest_json.get("input",[]):
                    user_input = normalize_whitespace_and_case(user_input.strip())
                    sys_input = normalize_whitespace_and_case(sys_input.strip())
                    if (user_input == sys_input):
                        print(f"Error: Input in {os.path.basename(ut_path)} matches a system test with the same input, please use different values for this test's input values")
                        return False
                    
    return True


def clean_up(target_dir):
    if target_dir == "/challenge/model":
        return
    main_file = os.path.join(target_dir, "main.bin")
    if os.path.exists(main_file):
        # print(f"Removing {main_file}")
        delete_file(main_file)

    for gcov_file in glob.iglob(f'{target_dir}/**/*.gcda', recursive=True):
        # print(f"Removing {gcov_file}")
        delete_file(gcov_file)

    main_o_fp = os.path.join(target_dir, "main.o")
    if os.path.exists(main_o_fp):
        delete_file(main_o_fp)

    main_gcno_fp = os.path.join(target_dir, "main.gcno")
    if os.path.exists(main_gcno_fp):
        delete_file(main_gcno_fp)


def run_system_tests_on_user_bin(source_dir, test_dir, show_flag=False, case_sensitive=False, skip_template_diffs=False):
    # test_cases = [os.path.join(test_dir, file) for file in os.listdir(test_dir) if file.endswith(".json")]
    test_cases = sorted(
        [os.path.join(test_dir, file) for file in os.listdir(test_dir) if file.startswith("stest") and file.endswith(".json")],
        key=extract_numbers_for_sorting
    )

    passes = 0
    failures = 0
    skipped = 0
    failed_test_info = None
    test_count = len(test_cases)
    for test_json_file in test_cases:
        hidden_test = False
        if "hidden" in test_json_file:
            hidden_test = True
        result = run_test(source_dir, test_dir, test_json_file, case_sensitive=case_sensitive, hidden_test=hidden_test, skip_template_diffs=skip_template_diffs)
        if result == "skipped":
            skipped += 1
        elif result == True:
            passes += 1
        elif isinstance(result, tuple) and result[0] == False:
            failures += 1
            failed_test_info = result[1]
            # Stop on first failure
            if os.getenv("TEST_ALL", "") == "":
                print("")
                if passes > 0:
                    print(f"The program passed {passes} tests of {test_count - skipped}")
                if skipped > 0:
                    print(f"Skipped {skipped} template diff tests")
                print(f"{RED}Failed System Test {os.path.basename(test_json_file)} {RESET_COLOR} ")

                return failures, passes, test_json_file, failed_test_info
        else:
            failures += 1
            if os.getenv("TEST_ALL", "") == "":
                print("")
                if passes > 0:
                    print(f"The program passed {passes} tests of {test_count - skipped}")
                if skipped > 0:
                    print(f"Skipped {skipped} template diff tests")
                print(f"{RED}Failed System Test {os.path.basename(test_json_file)} {RESET_COLOR} ")

                return failures, passes, test_json_file, failed_test_info

    return failures, passes, None, failed_test_info


def is_elf_binary(file_path):
    try:
        with open(file_path, 'rb') as file:
            magic = file.read(4)
            if magic == b'\x7fELF':
                return True
            else:
                return False
    except Exception as e:
        print(f"An error occurred: {e}")
        return False


def kill_process(process_name):
    try:
        # Use pkill to terminate the process
        subprocess.run(["pkill", "-f", process_name], check=True)
        time.sleep(1)
        print(f"A previous running process {process_name} has been terminated.")
    except subprocess.CalledProcessError:
        # usually this will happen
        # print(f"The process {process_name} was not running")
        pass
    except Exception as e:
        print(f"An error occurred: {e}")


def verify_users_main(source_dir):
    target_path = os.path.join(source_dir, "main.bin")

    if not os.path.exists(target_path) :
        print(f"The file {target_path} does not exist.\nPlease compile the source code to create the file with the option `-o {target_path}` ")
        return False 

    if (os.path.exists(target_path) and not is_elf_binary(target_path)) :
        print(f"The {target_path} is not a compiled binary.\nPlease compile the source code to create the file with the option `-o {target_path}` ")
        return False 
    return True 


def log_test_run(passes, test_count):
    try :
        if ED_ENV:
            return
        inter_log_fp = "/home/hacker/.local/share/ultima/inter.dat"
        current_datetime = datetime.now()
        iso_format_datetime = current_datetime.isoformat()
        if os.path.exists(LEVEL_CONFIG_FP):
            with open(LEVEL_CONFIG_FP) as cf:
                level_config = json.load(cf)
            with open(inter_log_fp, "a+") as wf:
                pname = os.path.basename(level_config.get('hwdir', ''))
                level = level_config.get('level', '')
                wf.write(f"{iso_format_datetime}: {pname}-{level} : T {passes}p of {test_count}\n")
        else:
            with open(inter_log_fp, "a+") as wf:
                wf.write(f"{iso_format_datetime}: Unknown : Tester {passes}p of {test_count}\n")
        os.chmod(inter_log_fp, os.stat(inter_log_fp).st_mode | 0o666)

    except Exception as ex:
        with open("/home/hacker/.local/share/ultima/err.dat", "a+") as wf:
            wf.write(f"Error writing to inter, {ex}")


def check_for_execution(source_dir):
    main_gcda_fp = os.path.join(source_dir, "main.gcda")
    main_gcno_fp = os.path.join(source_dir, "main.gcno")
    if os.path.exists(main_gcno_fp) and os.path.exists(main_gcda_fp) :
        return True

    # no execution but build created gcno files
    if os.path.exists(main_gcno_fp) and not os.path.exists(main_gcda_fp) :
        print(f"You have not executed your program yet, you must execute it with input each time before running tester. ")
        print(f"After compiling in the terminal, run your program by entering ./main.bin ")
        # TODO: lookup up last test and suggest they run it with that input
        print("If you previously, failed a test, be sure to test your program with that input before re-running tester")
        if os.path.exists(os.path.join(source_dir, "main.bin-main.gcda")) or os.path.exists(os.path.join(source_dir, "main.bin-data.gcda")):
            if os.path.exists(os.path.join(source_dir, "Makefile")):
                print("\nThe tester has detected an issue with the submitted files, likely due to attempts to compile the binary ")
                print("using gcc directly instead of using make. To correct this problem, please do the following: ")
                print("\t1. run make clean\n\t2. run make\n\t3. execute and test your program.")            
        return False 
    elif not os.path.exists(main_gcno_fp):

        make_fp = os.path.join(source_dir, "Makefile")
        mf_contents = ""
        if os.path.exists(make_fp):
            with open(make_fp, "r") as rf:
                mf_contents = rf.read()
            if "ftest-coverage" not in mf_contents or "fprofile-arcs" not in mf_contents:
                print("The Makefile template was improperly altered and it is no longer enabling coverage checking; as a result, you cannot pass the tests. ")
                if "BASE_CFLAGS" not in mf_contents:
                    print("The Makefile has been irrepreably changed, you must copy the template Makefile located at /challenge/template/Makefile and then add the values for the OBJ variable and the dependencies.")
                elif "$(CC) $(CFLAGS)" not in mf_contents and "$(CXX) $(CFLAGS)" not in mf_contents:
                    print("The Makefile has been irrepreably changed, you must copy the template Makefile located at /challenge/template/Makefile and then add the values for the OBJ variable and the dependencies.")
                else:
                    print("To fix the issue verify that BASE_CFLAGS looks as follows\n\tBASE_CFLAGS = -Wall -Werror -g -ftest-coverage -fprofile-arcs")
                    print("After adding the coverage flags that, do a make clean, a make, and then execute your program. If you do an ls in the terminal you should have files with the extension .gcda and .gcno")
            else:
                print(f"Tester expected to find the file {main_gcno_fp} but it did not, please run make clean and make again. If the problem persists it is either a bug or a problem with your configuration please contact the course staff. ")
        else:
            print("Compile your program using the command \n\tgcc main.c -o main.bin \nMake sure you are only using 'gcc' in the command and not the full path to a gcc version. If the problem persists, it might be bug or a problem with your configuration, please contact the course staff.")
        return False 
    else:
        print("Found proof of execution")
    return True


def delete_file(file_path):
    try:
        os.remove(file_path)
        # print(f"File {file_path} has been deleted successfully.")
    except FileNotFoundError:
        print(f"The file {file_path} does not exist.")
    except PermissionError:
        print(f"Permission denied: unable to delete {file_path}.")
    except Exception as e:
        print(f"Error deleting the file: {e}")


def check_for_codecoverage(source_dir, minimum_code_coverage=20):

    c_files = glob.iglob(f'{source_dir}/**/*.c', recursive=True)
    cpp_files = glob.iglob(f'{source_dir}/**/*.cpp', recursive=True)
    try:
        # clean up gcov files before recreating
        for f in glob.iglob(f'{source_dir}/**/*.gcov', recursive=True):
            delete_file(f)

        cmd = ["gcov"]
        cmd.extend(c_files)
        cmd.extend(cpp_files)
        # print(cmd)
        result = subprocess.run(cmd, cwd=source_dir, capture_output=True, text=True, check=False)

        match = re.search(r'Line.*:(\d+\.\d+)%', result.stdout.splitlines()[-1])
        if match:
            coverage = float(match.group(1))
            print(f"Code coverage is {coverage}%")
            if coverage < minimum_code_coverage:
                print(f"Error: Code coverage is below the minimum required coverage of {minimum_code_coverage}%")
                print(f"Current code coverage is {coverage}%")
                if os.path.exists("/home/me") or os.path.exists("/challenge/model/data.h"):
                    print("Exception for Staff on code coverage requirement, passing test")
                    return True 
                print("This means not enough parts of your program were tested.")
                print("Before running the tester again, run your code with different inputs so more program paths are executed and tested.")
                print("Then run the tester again.")
                return False 
        else:
            print(f"Error: Could not determine code coverage")
            print(f"Output was: {result.stdout}")
            return False 
    except subprocess.CalledProcessError as e:
        print(f"Error running gcov: {e}")
        return False 

    return True

def xor_string(input_string, key):
    # Ensure the XOR result is within the valid byte range
    xor_bytes = bytes([(ord(char) ^ key) % 256 for char in input_string])
    # Convert the XORed bytes into a Base64 string
    base64_string = base64.b64encode(xor_bytes).decode('utf-8')
    return base64_string

def is_stripped(binary_path):
    try:
        # Use readelf to check for the presence of the .symtab section
        result = subprocess.run(["readelf", "-S", binary_path], capture_output=True, text=True)
        if ".symtab" not in result.stdout:
            return True
        return False
    except Exception as e:
        print(f"An error occurred while checking if the binary is stripped: {e}")
        return False

def check_if_session_active():
    if is_practice_exam():
        return True

    SESSION_FILE = "/challenge/.config/session.dat"
    try:
        # if no session file then we aren't worried about session
        if os.path.exists(SESSION_FILE):
            with open(SESSION_FILE, 'r') as f:
                status = f.read().strip()
            if status == "active":
                return True
            else:
                print(f"Session is not active: {status}")
        else:
            return True 
    except Exception as e:
        print(f"Error checking session status: {e}")
        return False

def submit_flag(flag):
    """Submit a printed flag and report the dojo CLI's final verdict."""
    try:
        result = subprocess.run(
            ["dojo", "submit", flag],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"Automatically submitting... ERROR: {exc}")
        return

    # The CLI exits 0 for both a new solve and an already solved challenge.
    output = (result.stdout + "\n" + result.stderr).strip()
    verdict = output.splitlines()[-1] if output else f"dojo submit exited with code {result.returncode}"
    status = "SUCCESS" if result.returncode == 0 else "ERROR"
    print(f"Automatically submitting... {status}: {verdict}")


def run_tests(args, system_test_dir, test_dir_provided=False):

    show_flag = True
    user_created_system_test = False
    level_config = None
    performCompile = True
    case_sensitive = False
    initial_files = None
    module_id = None
    level_id = None
    if args.source_dir and system_test_dir is not None:
        source_dir = args.source_dir
        show_flag = False
        
    if os.path.exists(LEVEL_CONFIG_FP):

        with open(LEVEL_CONFIG_FP) as cf:
            level_config = json.load(cf)
        module_id = os.path.basename(level_config.get("hwdir", ""))
        level_id = int(level_config.get('level', '0'))
        show_flag = level_config.get("testerShowsFlag", True)
        performCompile = level_config.get("performCompile", True)
        other_compile_args = level_config.get("otherCompileArgs", [])
        codecoverage = level_config.get("codecoverage", 0)
        checkForExecution = level_config.get("checkForExecution", False)
        case_sensitive = level_config.get("caseSensitive", False)
        initial_files = level_config.get("initial_files", None)
        java_level = level_config.get("javaLevel", False)
        user_created_system_test = level_config.get("user_created_system_test", False)
        if test_dir_provided:
            show_flag = False
            if not os.path.exists(system_test_dir):
                print(f"Error: Provided system test directory does not exist: {system_test_dir}")
                send_test_results(passed_all_tests=False, test_message=f"Test directory does not exist: {system_test_dir}")
                sys.exit(99)
            print(f"System test dir is {system_test_dir=}")
        else:
            if os.path.exists(level_config.get('testdir',"")):
                system_test_dir = level_config["testdir"]
            elif system_test_dir is None:
                # Default to SYSTEM_TESTS_DIR if no testdir is specified
                system_test_dir = SYSTEM_TESTS_DIR


        # if source_dir is provided in level.json then use it otherwise use hwdir + level
        source_dir = level_config.get("source_dir", "")
        if args.source_dir and system_test_dir is not None:
            source_dir = args.source_dir
            show_flag = False
        else:
            source_dir = level_config.get("source_dir", "")
        if len(source_dir) == 0:
            source_dir = os.path.join(level_config["hwdir"], level_config.get("level", "01"))
            if not os.path.exists(source_dir):
                source_dir = os.path.join(level_config["hwdir"])
                if not os.path.exists(source_dir):
                    if os.path.exists("/home/system_tests"):
                        source_dir = "/home"

        # Add log handler for work directory so tester.log is available for file_sync
        add_workdir_log_handler(source_dir)

        if level_config.get("localTestGate") and source_dir != "/challenge/model":
            from local_test_gate import check_ready
            ready, message = check_ready(source_dir, level_config)
            if not ready:
                print(f"{RED}{message}{RESET_COLOR}")
                print("Before tester can run, selftest must pass on your current code and user_tests.")
                print("If tester already ran, fix your code or add or improve a case, then run selftest again.")
                send_test_results(passed_all_tests=False,
                                  test_message="Local tests required before tester",
                                  flag_value="")
                sys.exit(193)

        if level_config.get("requireUsersMain", False):
            if not verify_users_main(source_dir):
                save_results(source_dir, -1,-1, initial_files, module_id, level_id, "No main.bin found")
                send_test_results(
                    passed_all_tests=False,
                    test_message="No main.bin found - file does not exist or is not compiled",
                    flag_value=""
                )
                sys.exit(123)

        if checkForExecution:
            if not check_for_execution(source_dir):
                save_results(source_dir, -1,-1, initial_files, module_id, level_id, "No execution done between calls")
                send_test_results(
                    passed_all_tests=False,
                    test_message="No execution detected - program must be executed before running tester",
                    flag_value=""
                )
                if os.path.exists(os.path.join(source_dir, "Makefile")):
                    if os.path.exists(os.path.join(source_dir, "main.bin-main.gcda")) or os.path.exists(os.path.join(source_dir, "main.bin-data.gcda")):
                        print(f"{RED}An error with detecting the program's execution has occurred. Please follow the instructions above to resolve this error.  {RESET_COLOR}")    
                    else:
                        print(f"{RED}Error: the main.bin program has not been executed since its last compile. Please execute and test your program before submitting to the tester {RESET_COLOR}")
                else:
                    print(f"{RED}Error: the main.bin program has not been executed since its last compile. Please execute and test your program before submitting to the tester {RESET_COLOR}")
                sys.exit(100)
        if codecoverage > 0:
            if check_for_codecoverage(source_dir, codecoverage):
                pass 
                # all good, continue on little soldier
            else:
                save_results(source_dir, -1,-1, initial_files, module_id, level_id, "code coverage check failed")
                send_test_results(
                    passed_all_tests=False,
                    test_message="Code coverage check failed - minimum coverage not met",
                    flag_value=""
                )
                sys.exit(221)

    else:
        return False

    total_failures = 0
    total_passes = 0
    failed_test_info = None

    compile_success = False
    compiled_users_code = False
    if source_dir != "/challenge/model":
        if performCompile:
            compile_success = compile_program(source_dir, other_compile_args=other_compile_args)
            compiled_users_code = True
        else:
            compile_success = True
        if os.path.exists(os.path.join(source_dir, "main.bin")):
            source_main_bin = os.path.join(source_dir, "main.bin")
            system_test_main_bin = os.path.join(system_test_dir, "main.bin")
            if (os.path.exists(source_main_bin)):
                kill_process(system_test_main_bin)
                kill_process(source_main_bin)
                shutil.copy(source_main_bin, system_test_main_bin)
                md5_chk = calculate_md5(system_test_main_bin)
                print(f"Copied {source_main_bin} to {system_test_main_bin} for system testing, with an md5 of {md5_chk}")
                main_source_files = sorted(
                    fp for fp in glob.glob(os.path.join(source_dir, "main.*"))
                    if os.path.isfile(fp) and os.path.basename(fp) != "main.bin"
                )
                for main_source_file in main_source_files:
                    source_md5 = calculate_md5(main_source_file)
                    print(f"Source {main_source_file} md5 is {source_md5}")
                if os.path.exists("/challenge/modelGood.bin"):
                    mg_md5 = calculate_md5("/challenge/modelGood.bin")
                    if md5_chk == mg_md5:
                        print(f"ModelGood.bin and main.bin are the same, stop trying to find ways to cheat and just work on the assignment. This attempt will be reported to the professor.")
                        (source_dir, -1, -1, initial_files, module_id, level_id, "")
                        save_test_results(source_dir, -1, -1, module_id, level_id, "", error_message = "Attmpted to use modelGood.bin as main.bin")
                        send_test_results(
                            passed_all_tests=False,
                            test_message=f"ModelGood.bin and main.bin are the same - cheating attempt",
                            flag_value=""
                        )
                        sys.exit(124)
                
                # Check if the binary is stripped
                if is_stripped(source_main_bin):
                    print(f"{RED}Error: You have either attempted to treat modelGood.bin as your own program or you stripped main.bin, if cheating then stop, if stripping then stop that too.{RESET_COLOR}")
                    send_test_results(
                            passed_all_tests=False,
                            test_message=f"main.bin is stripped - possible cheating attempt",
                            flag_value=""
                        )
                    sys.exit(125)
        else:
            # Copy all .class files to SYSTEM_TESTS_DIR
            class_files = [f for f in os.listdir(source_dir) if f.endswith(".class")]
            for class_file in class_files:
                src_class_fp = os.path.join(source_dir, class_file)
                dst_class_fp = os.path.join(SYSTEM_TESTS_DIR, class_file)
                shutil.copy(src_class_fp, dst_class_fp)
                                
        # elif java_level:
        #     kill_process(source_main_bin)

    else:
        # if we aren't doing a compile we will still want to run system tests, level-01-13
        compile_success = True



    if level_config is not None and level_config.get("localTestGate") and source_dir != "/challenge/model":
        from local_test_gate import consume_pass
        ready, message = consume_pass(source_dir, level_config)
        if not ready:
            print(f"{RED}{message}{RESET_COLOR}")
            sys.exit(193)

    if level_config is not None:
        # Check if user tests are disabled via command line
        if args.disable_user_tests:
            print("User tests are disabled via --disable-user-tests option")
        else:
            usertests = level_config.get("requiredUserTests",[])
            for utest_id, ut_path in enumerate(usertests):
                if "<hwdir>" in ut_path:
                    ut_path = ut_path.replace("<hwdir>", source_dir + "/")
                    usertests[utest_id] = ut_path

            if not validate_user_test_files(usertests):
                save_results(source_dir, -1, -1, initial_files, module_id, level_id, "")
                send_test_results(
                    passed_all_tests=False,
                    test_message="Required user test missing or unchanged from starter template",
                    flag_value=""
                )
                sys.exit(192)

            if not verify_user_tests_unique(usertests, system_test_dir):
                print("Please fix user test case")
                save_results(source_dir, -1, -1, initial_files, module_id, level_id, "")
                send_test_results(
                    passed_all_tests=False,
                    test_message="User test case validation failed - test matches system test",
                    flag_value=""
                )
                sys.exit(192)

            quality_checks = level_config.get("userTestQuality", [])
            if quality_checks:
                from local_test_gate import case_paths
                from user_test_quality import evaluate_suite
                suite = case_paths(source_dir, level_config)
                print("---------------[  User Tests  ]---------------")
                for ut in suite:
                    result = run_test(source_dir, str(ut.parent), str(ut),
                                      os.path.join(source_dir, "main.bin"), case_sensitive=case_sensitive)
                    if result is True:
                        total_passes += 1
                    else:
                        total_failures += 1
                        if isinstance(result, tuple):
                            failed_test_info = result[1]
                        break
                if total_failures == 0:
                    model_good = os.path.join(CHALLENGE_DIR, "modelGood.bin")

                    def run_reference(path, case):
                        case_args = [arg.replace("<sourcedir>", source_dir + "/")
                                     .replace("<testsdir>", str(path.parent) + "/")
                                     for arg in case.get("args", [])]
                        case_input = case.get("input", [])
                        if isinstance(case_input, list):
                            case_input = "\n".join(case_input)
                        try:
                            result = subprocess.run([model_good, *case_args], cwd=source_dir,
                                                    input=case_input + "\n", capture_output=True,
                                                    text=True, encoding="latin-1", timeout=3,
                                                    preexec_fn=demote)
                        except subprocess.TimeoutExpired as exc:
                            raise ValueError("the correct model timed out on this input") from exc
                        if result.returncode:
                            raise ValueError(f"the correct model exited with status {result.returncode}")
                        return result.stdout

                    passed, feedback = evaluate_suite(suite, quality_checks,
                                                      run_reference, match_output,
                                                      required_paths=usertests)
                    print(feedback)
                    if passed:
                        total_passes += 1
                    else:
                        total_failures += 1
                        failed_test_info = {"test": "user test quality", "test_name": "",
                                            "missing_output": feedback}
                print("")
            else:
                if len(usertests) > 0:
                    print("---------------[  User Tests  ]---------------")
                    print("Your JSON test is run against three programs: it should catch modelBad,")
                    print("pass modelGood, and pass your main.bin. PASS for modelBad means your test caught its bug.")
                    print("If modelGood fails, check your 'input', 'args', and 'output' against the correct result.")

                total_user_tests = len(usertests) * 3  # Each user test runs 3 sub-tests (modelBad, modelGood, user's main)
                for ut in usertests:
                    resfail, respass, user_failed_info = run_user_tests(source_dir, compile_success, compiled_users_code, ut, case_sensitive=case_sensitive)
                    total_failures += resfail
                    total_passes += respass
                    if user_failed_info is not None:
                        failed_test_info = user_failed_info
                        # Stop on first failure
                        break
                if len(usertests) > 0:
                    print("")

    last_test_json_fp = ""
    if compile_success and os.path.exists(SYSTEM_TESTS_DIR) and total_failures == 0:
        print("---------------[ System Tests ]---------------")
        skip_template_diffs = args.use_current_dir
        resfail, respass, last_test_json_fp, system_failed_info = run_system_tests_on_user_bin(source_dir, system_test_dir, case_sensitive=case_sensitive, skip_template_diffs=skip_template_diffs)
        total_failures += resfail
        total_passes += respass
        if system_failed_info is not None and failed_test_info is None:
            failed_test_info = system_failed_info

    # Calculate total tests and not executed count
    total_user_tests = 0
    total_system_tests = 0
    
    if level_config is not None and not args.disable_user_tests:
        usertests = level_config.get("requiredUserTests", [])
        if level_config.get("userTestQuality"):
            from local_test_gate import case_paths
            total_user_tests = len(case_paths(source_dir, level_config)) + 1
        else:
            total_user_tests = len(usertests) * 3  # Each user test runs 3 sub-tests
    
    if compile_success and os.path.exists(SYSTEM_TESTS_DIR):
        system_test_files = [f for f in os.listdir(SYSTEM_TESTS_DIR) if f.startswith("stest") and f.endswith(".json")]
        total_system_tests = len(system_test_files)
    
    total_tests = total_user_tests + total_system_tests
    tests_executed = total_passes + total_failures
    not_executed = max(0, total_tests - tests_executed)
    
    if user_created_system_test:
        print('Flag will be in output of program, test case must include `"print_output": true`')
    elif args.disable_user_tests:
        print(f"\nAll {total_passes} Tests Passed (User tests disabled - no flag provided)")
    elif total_failures == 0 and total_passes > 0:
        print(f"\nAll {total_passes} Tests Passed ")
        if ED_ENV:
            print("Copy this value to your clipboard and run ed_credit on pwn.college")
            #name = os.getenv("ED_USER_NAME")
            key = int(os.getenv("ED_USER_ID"))
            
            with open(LEVEL_CONFIG_FP, "r") as cf:
                level_config = json.load(cf)

            data = f"{key},{level_config['labid']},{level_config['level']}"
            ed_credit_string = xor_string(data, key)
            print(ed_credit_string)
            
            # Send success results to API for ED environment
            send_test_results(
                passed_all_tests=True,
                test_message=f"Passed: {total_passes}, Failed: {total_failures}, Not executed: {not_executed}",
                flag_value=ed_credit_string,
                test_failed="",
                missing_output=""
            )
        else:
            log_test_run(total_passes, total_passes+total_failures)
            print("Congrats, here's your flag")
            flag = None
            if show_flag:
                if check_if_session_active():
                    with open("/flag", "r") as ff:
                        flag = ff.read()
                        print(f"{GREEN}{flag}{RESET_COLOR}")
                    # Send success results to API with actual flag
                    send_test_results(
                        passed_all_tests=True,
                        test_message=f"Passed: {total_passes}, Failed: {total_failures}, Not executed: {not_executed}",
                        flag_value=flag.strip(),
                        test_failed="",
                        missing_output=""
                    )
                    if getattr(args, "defer_submit", False):
                        print(f"TESTER_AUTO_SUBMIT_FLAG={flag.strip()}")
                    elif not getattr(args, "noauth", False):
                        submit_flag(flag.strip())
                else:
                    print("No flag, you are not currently marked as attending a testing session.")
                    print("If you are currently attending a testing session, please ask the proctor for help")
                    send_test_results(
                            passed_all_tests=True,
                            test_message=f"Passed: {total_passes}, Failed: {total_failures}, Not executed: {not_executed} (no flag - session not active)",
                            flag_value="",
                            test_failed="",
                            missing_output=""
                        )
            else:
                print("pwn.college{...")
                print("No flag, must run without using either --source-dir and --test-dir, only works when default directory under /home/hacker/cse240 is used")
                
                # Send success results to API without flag
                send_test_results(
                    passed_all_tests=True,
                    test_message=f"Passed: {total_passes}, Failed: {total_failures}, Not executed: {not_executed}",
                    flag_value="pwn.college{...}",
                    test_failed="",
                    missing_output=""
                )
            save_results(source_dir, total_passes, total_failures, initial_files, module_id, level_id, flag)
    elif total_failures == 0 and total_passes == 0:
        print("Error: No failures or passes recorded, this is likely a bug, please report to course staff.")
        
        # Send error results to API
        send_test_results(
            passed_all_tests=False,
            test_message="No failures or passes recorded, likely a bug",
            flag_value="",
            test_failed="",
            missing_output=""
        )
    else:
        print(f"\nSummary: {total_passes} tests passed, {RED}{total_failures} {RESET_COLOR}tests failed")
        log_test_run(total_passes, total_passes+total_failures)

        print(f"{RED}Too many failures{RESET_COLOR} to receive flag, recording results")
        
        # Send failure results to API with first failed test info
        test_failed = ""
        test_name = ""
        missing_output = ""
        if failed_test_info is not None:
            test_failed = failed_test_info.get('test', '')
            test_name = failed_test_info.get('test_name', '')
            missing_output = failed_test_info.get('missing_output', '')
        
        # Format: Passed: X, Not executed: Y, Failed: Z (test name)
        failed_suffix = f"{total_failures}"
        if test_name:
            failed_suffix = f"{total_failures} ({test_failed}{test_name})"
        elif test_failed:
            failed_suffix = f"{total_failures} ({test_failed})"
        
        send_test_results(
            passed_all_tests=False,
            test_message=f"Passed: {total_passes}, Not executed: {not_executed}, Failed: {failed_suffix}",
            flag_value="",
            test_failed=test_failed,
            missing_output=missing_output
        )
        
        save_results(source_dir, total_passes, total_failures, initial_files, module_id, level_id, last_test_json_fp=last_test_json_fp)
        clean_up(source_dir)

    return True


def run_user_tests(source_dir, compile_success, compiled_users_code, ut, case_sensitive=False):
    failures = 0
    passes = 0
    failed_test_info = None
    module_num, level_num, test_num = extract_numbers(ut)
    model_good = os.path.join(CHALLENGE_DIR, "modelGood.bin")
    model_bad = os.path.join(CHALLENGE_DIR, f"modelBad{module_num}.{level_num}.{test_num}.bin")
    
    if not os.path.exists(model_bad):
        # Format level_num with a leading zero if less than 10
        level_num_str = f"{level_num:02d}"
        model_bad = os.path.join(CHALLENGE_DIR, f"modelBad{module_num}.{level_num_str}.{test_num}.bin")

    # the expectation is that the test will fail when running with model_bad, so we invert using expect_failure
    # User tests never skip template diffs
    # Note: run_test returns True on success, or (False, failed_test_info) on failure, or "skipped"
    result = run_test(source_dir, os.path.dirname(ut), ut, model_bad, expect_failure=True, case_sensitive=case_sensitive, skip_template_diffs=False)
    if result == True:
        passes += 1
    elif isinstance(result, tuple) and result[0] == False:
        failures += 1
        failed_test_info = result[1]
        return failures, passes, failed_test_info
    else:
        failures += 1
        return failures, passes, failed_test_info

    result = run_test(source_dir, os.path.dirname(ut), ut, model_good, case_sensitive=case_sensitive, skip_template_diffs=False)
    if result == True:
        passes += 1
    elif isinstance(result, tuple) and result[0] == False:
        failures += 1
        failed_test_info = result[1]
        return failures, passes, failed_test_info
    else:
        failures += 1
        return failures, passes, failed_test_info
        
    if compile_success and compiled_users_code:
        users_main_bin = os.path.join(source_dir, "main.bin")
        result = run_test(source_dir, os.path.dirname(ut), ut, users_main_bin, case_sensitive=case_sensitive, skip_template_diffs=False)
        if result == True:
            passes += 1
        elif isinstance(result, tuple) and result[0] == False:
            failures += 1
            failed_test_info = result[1]
            return failures, passes, failed_test_info
        else:
            failures += 1
            return failures, passes, failed_test_info

    return failures, passes, failed_test_info


def main():


    parser = argparse.ArgumentParser(description="C/C++ Program Tester")
    parser.add_argument("--source_dir", "--source-dir", "-s", help="Directory containing the source files")
    parser.add_argument("--test_dir", "--test-dir", "-t", help="Directory containing the test files")
    parser.add_argument("--disable-user-tests", action="store_true", help="Disable user tests and prevent flag giving")
    parser.add_argument("--use-current-dir", "-u", action="store_true", help="Use current directory as source_dir and ./system_tests as test_dir (auto-disables user tests)")
    parser.add_argument("-d", action="store_true", help="Shortcut for --disable-user-tests")
    parser.add_argument("--noauth", "-n", action="store_true", help="Do not automatically submit the flag with dojo submit")
    parser.add_argument("--defer-submit", action="store_true", help=argparse.SUPPRESS)

    args = parser.parse_args()
    test_dir_provided = False
    
    # Handle -d shortcut for disable user tests
    if args.d:
        args.disable_user_tests = True
    
    # Handle -u option (use current dir + auto-disable user tests)
    if args.use_current_dir:
        # Auto-disable user tests when using -u
        args.disable_user_tests = True
        print("\033[33m⚠️  Warning: -u option automatically disables user tests (no flag will be given)\033[0m")
    
    # Handle --use-current-dir option
    if args.use_current_dir:
        current_dir = os.getcwd()
        args.source_dir = current_dir
        test_dir = os.path.join(current_dir, "system_tests")
        test_dir_provided = True
        print(f"Using current directory mode: source_dir={current_dir}, test_dir={test_dir}")
    elif args.test_dir:
        test_dir = args.test_dir
        test_dir_provided = True
        print(f"Test dir is being provided {test_dir=}")
    elif os.path.exists(SYSTEM_TESTS_DIR):
        test_dir = os.path.join(SYSTEM_TESTS_DIR)
    else:
        test_dir = None

    init_db()
    
    if not run_tests(args, test_dir, test_dir_provided):
        print(f"For the tester to run there must be a level config file located under {LEVEL_CONFIG_FP} or the --source-dir and --test-dir options must be added ")
        parser.print_usage()
        sys.exit(10)


if __name__ == "__main__":
    main()
