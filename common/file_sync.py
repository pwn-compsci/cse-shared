#! /usr/bin/env python3
import json
import os
import glob
import logging
import requests
import time
from time import sleep
import hashlib # for the sha256
from zipfile import ZipFile
import base64 # for hashing the zip contents
import traceback
import sqlite3

if os.path.isfile('/run/workspace/certs/egress-ca.pem') and os.path.isdir('/run/workspace/profile/etc/ssl/workspace-certs'):
    os.environ.setdefault('REQUESTS_CA_BUNDLE', '/run/workspace/profile/etc/ssl/workspace-certs')

CSE240_DIR = '/home/hacker/cse240/'
DATABASE = f'{CSE240_DIR}/.vscode/trdb.db'
 

def init_db():
    """
    Initializes the database
    """
    try:
        log.info("Initializing database...")
        conn = sqlite3.connect(DATABASE)
        executor = conn.cursor()
        executor.execute('''CREATE TABLE IF NOT EXISTS latestFiles (id INTEGER PRIMARY KEY, module TEXT, level TEXT, filename TEXT, sha256 TEXT);''')

        os.chmod(DATABASE, 0o644)
        executor.close()
        conn.commit()
        conn.close()
    except Exception as ex:
        log.info(f"Error in init_db: {ex}")
        traceback.print_exc()
        raise ex

def query_for_sha256(module, level, filename):
    """
    Ensures that there is only one row for the passed in module, level, and filename
    
    Args:
        module (str): Module Identifier, will be inserted. 
        level (str): Level Identifier, will be inserted.
        filename (str): The filename that will be inserted

    Returns:
        1. The stored sha256 if there is one row
        2. False if no rows
        3. None if error
    """
    try:
        conn = sqlite3.connect(DATABASE)
        executor = conn.cursor()
        sql = """ 
            SELECT sha256 FROM latestFiles 
            WHERE module = ? AND level = ? AND filename = ?
        """

        executor.execute(sql, (module, level, filename))
        result = executor.fetchone()
        conn.close()
        if result:
            return result[0]
        
        return False # has zero rows.
    except sqlite3.Error as e:
        log.info(f"Error in query_for_sha256: {e}")
        return None

def store_file(module, level, filename, sha256):
    """
    Used to store the file into the database.
    
    Args:
        module (str): Module Identifier, will be inserted.
        level (str): Level Identifier, will be inserted.
        filename (str): The filename that will be inserted
        sha256 (str): The sha256 hash that will be inserted.
    """
    try:
        conn = sqlite3.connect(DATABASE)
        executor = conn.cursor()
        sql = """ 
            INSERT INTO latestFiles (module, level, filename, sha256)
            VALUES (?, ?, ?, ?)
        """

        executor.execute(sql, (module, level, filename, sha256))
        conn.commit()
        conn.close()
    except sqlite3.Error as e:
        log.info(f"Error in store_file: {e}")
        return

def update_row(module, level, filename, sha256):
    """
    Updates the sha256 row based on module, level, and filename.
    
    Args:
        module (str): Module Identifier.
        level (str): Level Identifier.
        filename (str): The filename of the row that needs to be updated
        sha256 (str): The sha256 hash that will be updated.    
    """
    try:
        conn = sqlite3.connect(DATABASE)
        executor = conn.cursor()
        sql = """
            UPDATE latestFiles 
            SET sha256 = ?
            WHERE module = ? AND level = ? and filename = ?
        """

        executor.execute(sql, (sha256, module, level, filename))
        conn.commit()
        conn.close()
    except sqlite3.Error as e:
        log.info(f"Error in update_row: {e}")
        return

# Setup logging
def setup_logging():
    """
    Set up logging to write to /var/log/sync.log
    """
    try:

        log_handler = logging.FileHandler('/var/log/sync.log')
        log_formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
        log_handler.setFormatter(log_formatter)
        
        logger = logging.getLogger('sync')
        logger.setLevel(logging.INFO)
        logger.addHandler(log_handler)
        
        return logger
    except PermissionError:
        print("Error: Permission denied when trying to write to /var/log/sync.log")
        # Fall back to a temporary log file
        temp_handler = logging.FileHandler('/tmp/sync.log')
        temp_handler.setFormatter(log_formatter)
        logger.addHandler(temp_handler)
        logger.warning("Logging to /tmp/sync.log due to permission issues")
        return logger
    except Exception as e:
        print(f"Error setting up logging: {str(e)}")
        return None

def ensure_api_host_entry():
    """
    Ensures that 'api.cse545.com' is present in /etc/hosts.
    If not, adds '206.206.192.179   api.cse545.com' to the end of the file.
    """
    if os.path.isdir('/run/workspace/profile'):
        return
    hosts_path = '/etc/hosts'
    entry = '206.206.192.179   api.cse545.com'
    try:
        with open(hosts_path, 'r') as f:
            lines = f.readlines()
        if any('api.cse545.com' in line for line in lines):
            log.info("'api.cse545.com' already present in /etc/hosts")
            return
        with open(hosts_path, 'a') as f:
            f.write('\n' + entry + '\n')
        log.info("Added 'api.cse545.com' entry to /etc/hosts")
    except PermissionError:
        log.error("Permission denied: cannot modify /etc/hosts")
    except Exception as e:
        log.error(f"Error updating /etc/hosts: {str(e)}")
        pass

def read_level_config():
    """
    Opens /challenge/.config/level.json and reads the JSON data into a variable.
    
    Returns:
        dict: The parsed JSON data from the level configuration file.
    """
    try:
        with open('/challenge/.config/level.json', 'r') as f:
            config_data = json.load(f)
        return config_data
    except FileNotFoundError:
        log.info("Error: Config file not found at /challenge/.config/level.json")
        return {}
    except json.JSONDecodeError:
        log.info("Error: Invalid JSON format in config file")
        return {}
    except Exception as e:
        log.info(f"Error reading config file: {str(e)}")
        return {}

def get_all_files(directory):
    """
    Find all the .c, .cpp, .h, .rkt, .pl, .dat, .json, .log files and Makefile in the provided directory and return a list of the files name that has been modified in the past 2 minutes.
    
    Args:
        directory (str): Path to the directory to search in.
        
    Returns:
        list: filename of all the files in the provided directory, or None if no files found.
    """
    try:
        # Ensure directory exists
        if not os.path.isdir(directory):
            log.info(f"Error: Directory '{directory}' does not exist")
            return None
        
        # Get all .c, .cpp, .h, .rkt, .pl, .dat, .json, .log files and Makefile
        c_files = glob.glob(os.path.join(directory, "*.c"))
        cpp_files = glob.glob(os.path.join(directory, "*.cpp"))
        h_files = glob.glob(os.path.join(directory, "*.h"))
        rkt_files = glob.glob(os.path.join(directory, "*.rkt"))
        pl_files = glob.glob(os.path.join(directory, "*.pl"))
        dat_files = glob.glob(os.path.join(directory, "*.dat"))
        json_files = glob.glob(os.path.join(directory, "*.json"))
        log_files = glob.glob(os.path.join(directory, "*.log"))
        makefile = glob.glob(os.path.join(directory, "Makefile"))
        all_files = c_files + cpp_files + h_files + rkt_files + pl_files + dat_files + json_files + log_files + makefile
        
        threshold = time.time() - 120 # The current time - 2 minutes ago.

        if not all_files:
            log.info(f"No .c, .cpp, .h, .rkt, .pl, .dat, .json, .log files or Makefile found in '{directory}'")
            return None
            
        return [file for file in all_files if os.path.getmtime(file) >= threshold]
        
    except Exception as e:
        log.info(f"Error finding most recent script: {str(e)}")
        return None

def extract_pwn_college_id():
    """
    Extracts the pwn_college_id from /.user_info file
    
    Returns:
        str: The pwn_college_id value, or None if not found
    """
    try:
        with open('/.user_info', 'r') as file:
            for line in file:
                if line.startswith('pwn_college_id='):
                    # Extract the ID from the line in the format pwn_college_id='$pwn_college_id'
                    # Split by single quote to get the value between quotes
                    parts = line.strip().split("'")
                    if len(parts) >= 2:
                        return parts[1]
        # If we got here, we didn't find the ID
        log.info("Error: pwn_college_id not found in /.user_info")
        return None
    except FileNotFoundError:
        log.info("Error: /.user_info file not found")
        return None
    except Exception as e:
        log.info(f"Error reading /.user_info file: {str(e)}")
        return None

def sync_to_server(filename, content, module, level, pwn_college_id, isZipped, compileLog, testerLog, challenge):
    """
    Sends the file content, module, level, pwn_college_id, and isZipped to the sync API
    
    Args:
        filename (str): Name of the script file
        content (str): Content of the script file
        module (str): Module identifier
        level (str): Level identifier
        pwn_college_id (str): PWN College user ID
        isZipped (bool): If the passed in filename is a zip file, this value will be true, else false.
        compileLog (str): Contents of compile.log if the file exists, a default string if not.
        testerLog (str): COntents of tester.log if the file exists, a default string if not
        challenge (str): Challenge identifier from level.json

    Returns:
        bool: True if sync was successful, False otherwise
    """
    ensure_api_host_entry()  # Ensure the API host entry is present

    if not all([filename, content, module, level, pwn_college_id]):
        log.error(f"Missing required data for syn {filename=}, {module=}, {level=}, {pwn_college_id=} {compileLog=} {testerLog=}")
        return False
        
    try:
        url = "https://api.cse545.com/codesync"
        
        payload = {
            'filename': filename,
            'content': content,
            'module': module,
            'level': level,
            'pwn_college_id': pwn_college_id,
            'isZipped': isZipped,
            'compile_log': compileLog,
            'tester_log': testerLog,
            'challenge': challenge
        }
        
        log.info(f"Syncing {filename} for {module}/{level} {challenge} to server...")
        
        response = requests.post(url, json=payload, timeout=10)
        
        if response.status_code == 200:
            log.info("Sync successful")
            return True
        else:
            log.error(f"Sync failed with status code: {response.status_code}")
            log.error(f"Response: {response.text}")
            return False
            
    except requests.exceptions.RequestException as e:
        log.error(f"Request error: {str(e)}")
        return False
    except Exception as e:
        log.error(f"Error during sync: {str(e)}")
        return False

def computeSHA256(filename):
    """
    Computes the SHA256 of the passed in file.
    
    Args:
        filename (str): The file name that will be used to compute the SHA256
    
    Returns:
        The sha256sum of the file contents
    """
    h = hashlib.sha256()

    with open(filename, 'rb') as f:
        for chunk in iter(lambda: f.read(4096), b''):
            h.update(chunk)
    return h.hexdigest()

def main():
    """
    Main function that reads the level configuration and controls the flow of the file sync.
    """
    log.info("Sleeping for 3 minutes to allow workspace to initialize...")
    # sleep(180)

    config = read_level_config()
    if config:
        module = config.get('module', 'module_unknown')
        level = config.get('level', 'level_unknown')
        hwdir = config.get('hwdir', 'hwdir_unknown')
        challenge = config.get('challenge', 'challenge_unknown')
        
        currentDirectory = os.path.join(hwdir, level)
        # Adds the current directory to a list so it can look at a subdirectories (for pokemud or bfs)
        workdir = [os.path.join(hwdir, level)] 

        if module in ("04-proj-pokemud", "33-proj-pokemud"):
            workdir.append(os.path.join(currentDirectory, "pokemud"))
        if module == '34-ec-muddydriver':
            workdir.append(os.path.join(currentDirectory, "muddydriver"))
        
        log.info(f"Module: {module}, Level: {level}, Workdir: {workdir}")
        while True:
            try:
                log.info(f"Module: {module}, Level: {level}, Workdir: {workdir}, CWD: {os.getcwd()}")
                fileList = []
                for directories in workdir:
                    lstOfFiles = get_all_files(directories)
                    if lstOfFiles is not None:
                        fileList += lstOfFiles
                
                syncTheseFiles = []
                
                for file in fileList:
                    fullFilePath = file
                    shaHash = computeSHA256(file)
                    baseFileName = os.path.basename(file)
                    databaseSha = query_for_sha256(module, level, baseFileName)
                    
                    if databaseSha == shaHash:
                        continue # goes to the next file in fileList
                    elif databaseSha is False: # Store the file if not in database.
                        if int(level) >= 2:
                            # This ensures that a file that hasn't been changed over the duration of the module will not be sent to the server.
                            currentLevel = int(level)
                            previousLevelSha = query_for_sha256(module, str(f"0{currentLevel-1}"), baseFileName)
                            while previousLevelSha == False and currentLevel != 1:
                                currentLevel -= 1
                                previousLevelSha = query_for_sha256(module, str(f"0{currentLevel}"), baseFileName)
                            if previousLevelSha == shaHash:
                                continue
                        store_file(module, level, baseFileName, shaHash) 
                    elif databaseSha != shaHash: # Update the sha256 in the database. 
                        update_row(module, level, baseFileName, shaHash)
                    
                    syncTheseFiles.append(fullFilePath)

                pwn_college_id = extract_pwn_college_id() 
                
                compileLog = ""
                testerLog = ""
                if os.path.isfile(os.path.join(currentDirectory, "compile.log")):
                    with open(os.path.join(currentDirectory, "compile.log"), "r") as f:
                        compileLog = f.read()
                if os.path.isfile(os.path.join(currentDirectory, "tester.log")):
                    with open(os.path.join(currentDirectory, "tester.log"), "r") as f:
                        testerLog = f.read()

                if len(syncTheseFiles) == 1:
                    file_contents = ""
                    with open(syncTheseFiles[0], "r") as f:
                        file_contents = f.read()
                    sync_result = sync_to_server(os.path.basename(syncTheseFiles[0]), file_contents, module, level, pwn_college_id, False, compileLog, testerLog, challenge)
                elif len(syncTheseFiles) > 1:
                    zipName = f'{pwn_college_id}_{module}_{level}.zip'
                    with ZipFile(zipName, 'w') as zip:
                        for file in syncTheseFiles:
                            baseFileName = os.path.basename(file)
                            directParentDir = os.path.basename(os.path.dirname(file))
                            if module in ("04-proj-pokemud", "33-proj-pokemud") and directParentDir == 'pokemud':
                                zip.write(file, arcname=os.path.join("pokemud", baseFileName))
                            elif module == '34-ec-muddydriver' and directParentDir == 'muddydriver':
                                zip.write(file, arcname=os.path.join("muddydriver", baseFileName))
                            else:
                                zip.write(file, arcname=baseFileName)
                    
                    zip_contents = ""
                    with open(zipName, 'rb') as zip:
                        zip_contents = zip.read()

                    zip_encoded = base64.b64encode(zip_contents).decode('utf-8')
                    sync_result = sync_to_server(zipName, zip_encoded, module, level, pwn_college_id, True, compileLog, testerLog, challenge)

                    os.remove(f'{pwn_college_id}_{module}_{level}.zip') # deletes the zip file.

                sleep(60)
            except Exception as e:
                log.error(f"Error during main loop: {str(e)}")
                log.exception(e)
                sleep(60)
        
    else:
        log.info("No configuration data available.")

if __name__ == "__main__":
    log = setup_logging()
    
    init_db()
    main()
