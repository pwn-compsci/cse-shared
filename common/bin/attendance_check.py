#!/usr/bin/env python3

import json
import subprocess
import time
import re
import logging
import glob
from datetime import datetime, timezone
from pathlib import Path
import requests
import os

# Setup logging
logging.basicConfig(
    filename='/var/log/attendance_check.log',
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

API_URL = "https://api.cse545.com/validate_attendance"

# Read API token from /opt/.ring
try:
    with open('/opt/.ring', 'r') as f:
        API_TOKEN = f.read().strip()
except Exception as e:
    logging.error(f"Error reading API token from /opt/.ring: {e}")
    API_TOKEN = ""

USER_INFO_FILE = "/.user_info"
LEVEL_CONFIG = "/challenge/.config/level.json"
FLAG_FILE = "/flag"
SAVED_FLAG_FILE = "/.saved_flag"
ONE_SHOT = os.environ.get("ATTENDANCE_CHECK_ONCE", "").lower() in ("1", "true", "yes")
DOJO_METADATA_URL_TEMPLATE = "https://{host}/pwncollege_api/v1/docker"

def get_pwn_college_id():
    """Extract pwn_college_id from /.user_info"""
    try:
        with open(USER_INFO_FILE, 'r') as f:
            content = f.read()
        match = re.search(r"pwn_college_id='((?:[0-9]{1,32}|[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}))'", content)
        if match:
            return match.group(1)
        logging.error("Could not find pwn_college_id in /.user_info")
        return None
    except Exception as e:
        logging.error(f"Error reading {USER_INFO_FILE}: {e}")
        return None

def get_level_data():
    """Read the challenge level metadata bundled in the challenge image."""
    try:
        with open(LEVEL_CONFIG, 'r') as f:
            return json.load(f)
    except Exception as e:
        logging.error(f"Error reading {LEVEL_CONFIG}: {e}")
        return {}

def get_work_dir():
    """Get the lab's working directory from level.json"""
    level_data = get_level_data()
    hwdir = level_data.get('hwdir', '')
    level = level_data.get('level', '')
    return f"{hwdir}/{level}"

def get_dojo_current_challenge_metadata():
    """Return pwn.college's resolved wrapper module/challenge for this container."""
    token = os.environ.get("DOJO_AUTH_TOKEN")
    host = os.environ.get("DOJO_HOST")
    if not token or not host:
        logging.info("DOJO metadata unavailable: missing DOJO_AUTH_TOKEN or DOJO_HOST")
        return None

    try:
        response = requests.get(
            DOJO_METADATA_URL_TEMPLATE.format(host=host),
            headers={"Authorization": f"Bearer {token}"},
            timeout=5,
        )
        response.raise_for_status()
        metadata = response.json()
    except Exception as e:
        logging.warning(f"Could not get pwn.college current challenge metadata: {e}")
        return None

    if not metadata.get("success"):
        logging.warning(f"pwn.college current challenge metadata was unsuccessful: {metadata}")
        return None

    return metadata

def should_use_dojo_metadata(level_data, metadata):
    """Limit wrapper metadata overrides to CSE545 lab challenges only."""
    metadata = metadata or {}
    course_code = str(level_data.get("course_code") or "").lower()
    metadata_dojo = str(metadata.get("dojo") or "").lower()
    is_cse545 = (
        course_code == "cse545"
        or metadata_dojo == "cse545"
        or metadata_dojo.startswith("cse545-")
        or metadata_dojo.startswith("cse545~")
    )
    if not is_cse545:
        return False

    level_module = str(level_data.get("module") or "")
    metadata_module = str(metadata.get("module") or "")
    return level_module.startswith("lab") or metadata_module.startswith("lab")

def resolve_attendance_metadata(level_data):
    """Resolve module/challenge for attendance policy without affecting exams."""
    module = level_data.get('module')
    challenge = level_data.get('challenge')
    metadata = get_dojo_current_challenge_metadata()

    if metadata and should_use_dojo_metadata(level_data, metadata):
        metadata_module = metadata.get("module")
        metadata_challenge = metadata.get("challenge")
        if metadata_module and metadata_challenge:
            logging.info(
                "Using pwn.college wrapper metadata for CSE545 lab attendance: "
                f"{metadata_module}/{metadata_challenge} "
                f"(level.json had {module}/{challenge})"
            )
            return metadata_module, metadata_challenge

    logging.info(f"Using level.json metadata for attendance: {module}/{challenge}")
    return module, challenge

def validate_attendance(pwn_college_id, module=None, challenge=None):
    """Make API request to validate attendance"""
    try:
        payload = {
            "pwn_college_id": pwn_college_id,
            "api_token": API_TOKEN
        }
        if module:
            payload["module"] = module
        if challenge:
            payload["challenge"] = challenge
        level_data = get_level_data()
        course_code = level_data.get("course_code")
        if course_code:
            payload["course_code"] = course_code
        response = requests.post(API_URL, json=payload, timeout=10)
        return response.json()
    except Exception as e:
        logging.error(f"Error making API request: {e}")
        return None

def broadcast_message(message):
    """Send broadcast message to all TTYs"""
    for tty in glob.glob("/dev/pts/[0-9]*"):
        try:
            with open(tty, "w") as f:
                f.write(message)
            logging.info(f"Broadcasted to {tty}: {message.strip()}")
        except Exception as e:
            logging.info(f"Failed to write to {tty}: {e}")

def make_files_readonly(work_dir):
    """Make all .c and .cpp files in work_dir read-only and owned by root"""
    try:
        if not work_dir or not os.path.exists(work_dir):
            logging.warning(f"Work directory does not exist: {work_dir}")
            return
        
        file_count = 0
        for ext in ['*.c', '*.cpp']:
            for file in Path(work_dir).rglob(ext):
                try:
                    os.chown(file, 0, 0)  # Set owner to root:root
                    os.chmod(file, 0o444)  # r--r--r--
                    file_count += 1
                    logging.debug(f"Set {file} to read-only with owner root")
                except Exception as e:
                    logging.error(f"Error setting {file} to read-only: {e}")
        
        if file_count > 0:
            # Verify the first modified file's owner and permissions
            first_file = None
            for ext in ['*.c', '*.cpp']:
                files = list(Path(work_dir).rglob(ext))
                if files:
                    first_file = files[0]
                    break
            
            if first_file:
                stat_info = os.stat(first_file)
                logging.info(f"Set {file_count} files to read-only. Verified first file {first_file}: owner={stat_info.st_uid}:{stat_info.st_gid}, permissions={oct(stat_info.st_mode)[-3:]}")
            else:
                logging.info(f"Set {file_count} files to read-only (N/A) in {work_dir}")
    except Exception as e:
        logging.error(f"Error making files read-only: {e}")

def make_files_readwrite(work_dir):
    """Make all .c and .cpp files in work_dir read-write for owner and set owner to hacker (1000)"""
    try:
        if not work_dir or not os.path.exists(work_dir):
            logging.warning(f"Work directory does not exist: {work_dir}")
            return
        
        file_count = 0
        for ext in ['*.c', '*.cpp']:
            for file in Path(work_dir).rglob(ext):
                try:
                    os.chown(file, 1000, 1000)  # Set owner to hacker:hacker
                    os.chmod(file, 0o644)  # rw-r--r--
                    file_count += 1
                    logging.debug(f"Set {file} to read-write with owner hacker")
                except Exception as e:
                    logging.error(f"Error setting {file} to read-write: {e}")
        
        if file_count > 0:
            logging.info(f"Set {file_count} files to read-write (owner: hacker) in {work_dir}")
    except Exception as e:
        logging.error(f"Error making files read-write: {e}")

def add_notice_to_readme(reason):
    """Add attendance violation notice to readme.html if it exists"""
    readme_path = "/challenge/.config/readme.html"
    
    if not os.path.exists(readme_path):
        logging.info(f"readme.html not found at {readme_path}, skipping notice addition")
        return
    
    try:
        with open(readme_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Check if notice already exists
        notice_marker = "<!-- ATTENDANCE_VIOLATION_NOTICE -->"
        if notice_marker in content:
            logging.info("Attendance notice already present in readme.html")
            return
        
        # Create the notice HTML
        notice_html = f'''<!-- ATTENDANCE_VIOLATION_NOTICE -->
<div style="background-color: #ffebee; border: 3px solid #c62828; border-radius: 8px; padding: 20px; margin: 20px 0; font-family: Arial, sans-serif;">
    <h2 style="color: #c62828; margin-top: 0;">⚠️ CLASS LAB ATTENDANCE VIOLATION</h2>
    <p style="font-size: 16px; line-height: 1.6; color: #000;">
        <strong>Class labs must be completed during scheduled class time.</strong><br>
        No more work may be done on class labs outside of class. But you are welcome to review existing code and read the requirements.
    </p>
    <p style="font-size: 14px; color: #000; margin-bottom: 0;">
        <strong>Reason:</strong> {reason}<br>
        <strong>Status:</strong> All .c and .cpp files have been set to read-only.
    </p>
</div>
<!-- END_ATTENDANCE_VIOLATION_NOTICE -->

'''
        
        # Insert notice after <body> tag or at the beginning
        if '<body' in content:
            # Find the end of the <body> tag
            body_end = content.find('>', content.find('<body'))
            if body_end != -1:
                content = content[:body_end+1] + '\n' + notice_html + content[body_end+1:]
            else:
                content = notice_html + content
        else:
            content = notice_html + content
        
        # Write updated content back
        with open(readme_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        logging.info(f"Successfully added attendance violation notice to {readme_path}")
        
    except Exception as e:
        logging.error(f"Error adding notice to readme.html: {e}")

def save_and_replace_flag():
    """Save current flag and mangle the signature part to invalidate it while preserving account_id"""
    try:
        if os.path.exists(FLAG_FILE):
            with open(FLAG_FILE, 'r') as f:
                current_flag = f.read().strip()
            if os.path.exists(SAVED_FLAG_FILE):
                logging.info(f"{SAVED_FLAG_FILE} already exists; preserving original saved flag")
            else:
                with open(SAVED_FLAG_FILE, 'w') as f:
                    f.write(current_flag)
                os.chmod(SAVED_FLAG_FILE, 0o400)
                logging.info(f"Saved current flag to {SAVED_FLAG_FILE}")
            
            # Mangle only the signature part of the flag
            try:
                # Extract the serialized part between braces
                if '{' in current_flag and '}' in current_flag:
                    prefix = current_flag[:current_flag.index('{') + 1]  # "pwn.college{"
                    suffix = '}'
                    serialized_part = current_flag[current_flag.index('{') + 1:current_flag.rindex('}')]
                    
                    # Reverse to get original format (data.signature)
                    unreversed = serialized_part[::-1]
                    
                    # Split at the dot
                    parts = unreversed.split('.', 1)
                    if len(parts) >= 2:
                        data_part = parts[0]
                        # Mangle the signature part (keep it readable in the flag file)
                        mangled_signature = "INVALID_NOT_ATTENDING_CLASSLAB"
                        
                        # Reverse only the data part, keep signature readable
                        reversed_data = data_part[::-1]
                        # Reconstruct with readable signature first, then reversed data
                        new_serialized = f"{mangled_signature}.{reversed_data}"
                        
                        # Reconstruct full flag (signature will be readable)
                        mangled_flag = f"{prefix}{new_serialized}{suffix}"
                        
                        with open(FLAG_FILE, 'w') as f:
                            f.write(mangled_flag)
                        logging.info(f"Mangled flag signature (account_id preserved for tracking)")
                        logging.info(f"New flag: {mangled_flag}")
                    else:
                        # Fallback if parsing fails
                        new_flag = "pwn.college{INVALID_NOT_ATTENDING_CLASSLAB}"
                        with open(FLAG_FILE, 'w') as f:
                            f.write(new_flag)
                        logging.warning("Could not parse flag structure, used simple replacement")
                else:
                    # Fallback if not in expected format
                    new_flag = "pwn.college{ATTENDANCE_VIOLATION}"
                    with open(FLAG_FILE, 'w') as f:
                        f.write(new_flag)
                    logging.warning("Flag not in expected format, used simple replacement")
            except Exception as e:
                logging.error(f"Error mangling flag: {e}, using simple replacement")
                new_flag = "pwn.college{ATTENDANCE_VIOLATION}"
                with open(FLAG_FILE, 'w') as f:
                    f.write(new_flag)
        else:
            logging.warning(f"Flag file {FLAG_FILE} does not exist")
    except Exception as e:
        logging.error(f"Error handling flag: {e}")

def handle_invalid_attendance(reason, work_dir, first_time=False):
    """Handle invalid attendance"""
    logging.warning(f"Attendance invalid: {reason}")
    
    if first_time:
        message = (
            f"\n*** CLASS LAB ATTENDANCE VIOLATION ***\n"
            f"Class labs must be completed during scheduled class time.\n"
            f"No more work may be done on class labs outside of class.\n"
            f"Reason: {reason}\n"
            f"All .c and .cpp files have been set to read-only.\n"
        )
        broadcast_message(message)
        save_and_replace_flag()
        
        # Add message to /etc/bash.bashrc so it displays on every new bash session
        bashrc_marker = "# CLASS LAB ATTENDANCE VIOLATION MESSAGE"
        try:
            # Check if we've already added this message
            with open('/etc/bash.bashrc', 'r') as f:
                bashrc_content = f.read()
            
            if bashrc_marker not in bashrc_content:
                bashrc_statement = (
                    f'\n{bashrc_marker}\n'
                    f'echo -e "\\033[1;31m"\n'
                    f'echo "*** CLASS LAB ATTENDANCE VIOLATION ***"\n'
                    f'echo "Class labs must be completed during scheduled class time."\n'
                    f'echo "No more work may be done on class labs outside of class."\n'
                    f'echo "Reason: {reason}"\n'
                    f'echo "All .c and .cpp files have been set to read-only."\n'
                    f'echo -e "\\033[0m"\n'
                )
                with open('/etc/bash.bashrc', 'a') as f:
                    f.write(bashrc_statement)
                logging.info("Attendance violation message added to /etc/bash.bashrc")
            else:
                logging.info("Attendance violation message already in /etc/bash.bashrc")
        except Exception as e:
            logging.error(f"Failed to write to /etc/bash.bashrc: {e}")
    
    make_files_readonly(work_dir)

def parse_valid_until(valid_until_utc):
    """Parse ISO format datetime string and return timezone-aware UTC datetime"""
    try:
        # Remove timezone suffix for parsing, then explicitly set to UTC
        dt_str = valid_until_utc.replace('+00:00', '').replace('Z', '')
        dt_naive = datetime.fromisoformat(dt_str)
        # Make it timezone-aware in UTC
        return dt_naive.replace(tzinfo=timezone.utc)
    except Exception as e:
        logging.error(f"Error parsing valid_until: {e}")
        return None

def main():
    logging.info("=== Attendance check started ===")
    
    # Check for admin access - skip attendance checks for admins
    if os.path.exists("/home/me"):
        logging.info("Admin access detected (/home/me exists) - skipping all attendance checks")
        return
    
    # Get pwn_college_id
    pwn_college_id = get_pwn_college_id()
    if not pwn_college_id:
        logging.error("Cannot proceed without pwn_college_id")
        return
    
    logging.info(f"Checking attendance for pwn_college_id: {pwn_college_id}")
    
    # Check for /.admin_access file
    if os.path.exists("/.admin_access") and pwn_college_id != "97168":
        try:
            stat_info = os.stat("/.admin_access")
            # Check if owned by root (UID 0)
            if stat_info.st_uid == 0:
                with open("/.admin_access", 'r') as f:
                    content = f.read().strip().lower()
                if "you are now a digital god" in content:
                    logging.info("Admin access detected (/.admin_access owned by root with correct content) - skipping all attendance checks")
                    return
        except Exception as e:
            logging.debug(f"Error checking /.admin_access: {e}")

    # Get work directory and level info
    work_dir = get_work_dir()
    logging.info(f"Work directory: {work_dir}")
    
    # Set all .c and .cpp files to read-write at program start
    make_files_readwrite(work_dir)
    
    # Get module and challenge metadata for attendance policy. For CSE545 labs,
    # prefer pwn.college's wrapper metadata so imported challenges use the
    # containing course module instead of their source dojo module.
    level_data = get_level_data()
    module, challenge = resolve_attendance_metadata(level_data)
    logging.info(f"Attendance policy metadata: Module: {module}, Challenge: {challenge}")
    
    # Validate attendance
    result = validate_attendance(pwn_college_id, module, challenge)
    if not result:
        logging.error("Failed to get attendance validation result")
        handle_invalid_attendance("Failed to get attendance validation result", work_dir, first_time=True)
        return
    
    logging.info(f"Attendance check result: {json.dumps(result, indent=2)}")
    
    attendance = result.get('attendance')
    
    if attendance == 'exempted':
        exemption_reason = result.get('exemption_reason', 'Unknown')
        exemption_hours = result.get('exemption_hours', 0)
        time_remaining = result.get('time_remaining_minutes', 0)
        valid_until_utc = result.get('valid_until_utc', 'N/A')
        logging.info(f"Attendance is EXEMPTED - Reason: {exemption_reason}, Hours: {exemption_hours}, Time remaining: {time_remaining:.1f} minutes, Valid until: {valid_until_utc}")
        logging.info("Skipping all attendance enforcement due to exemption")
        return

    elif attendance == 'not_required':
        reason = result.get('reason', 'Assignment is not marked in class')
        logging.info(f"Attendance is NOT REQUIRED - Reason: {reason}")
        return
    
    elif attendance == 'valid':
        logging.info("Attendance is VALID")
        if ONE_SHOT:
            logging.info("One-shot attendance check complete; skipping validity monitoring loop")
            return

        valid_until_utc = result.get('valid_until_utc')
        time_remaining = result.get('time_remaining_minutes', 0)
        class_time = result.get('class_time', 'N/A')
        
        if not valid_until_utc:
            logging.error("No valid_until_utc in response")
            return
        
        expiration = parse_valid_until(valid_until_utc)
        if not expiration:
            return
        
        logging.info(f"Class time: {class_time}, Valid until: {valid_until_utc}, Time remaining: {time_remaining:.1f} minutes")
        
        # Loop until expiration
        while True:
            now = datetime.now(timezone.utc)
            if now >= expiration:
                logging.info("Attendance period has expired")
                break
            
            remaining = (expiration - now).total_seconds() / 60
            logging.info(f"Attendance check - Time remaining: {remaining:.1f} minutes")
            
            time.sleep(60)  # Check every minute
        
        logging.info("Attendance check completed - valid period ended")
    
    elif attendance == 'invalid':
        reason = result.get('reason', 'Unknown reason')
        logging.warning(f"Attendance is INVALID: {reason}")
        
        # Add notice to readme.html (only once)
        add_notice_to_readme(reason)
        
        # First time handling
        handle_invalid_attendance(reason, work_dir, first_time=True)
        if ONE_SHOT:
            logging.info("One-shot attendance enforcement complete; skipping reapply loop")
            return
        
        # Enforcement loop - aggressive at first, then periodic checks
        logging.info("Entering enforcement loop - will reapply read-only restrictions")
        
        # Run every 10 seconds for 3 times (30 seconds)
        for i in range(3):
            time.sleep(10)
            logging.info(f"Reapplying read-only restrictions (10s interval, attempt {i+1}/3)")
            make_files_readonly(work_dir)
        
        # Then run every minute for 5 minutes
        for i in range(5):
            time.sleep(60)
            logging.info(f"Reapplying read-only restrictions (60s interval, attempt {i+1}/5)")
            make_files_readonly(work_dir)
        
        logging.info("Enforcement loop completed - exiting attendance check")
        return
    
    else:
        logging.error(f"Unexpected attendance status: {attendance}")
        handle_invalid_attendance(f"Unexpected attendance status from API: {attendance}", work_dir, first_time=True)

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        logging.error(f"Unexpected error in main: {e}", exc_info=True)
