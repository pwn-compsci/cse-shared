#!/bin/bash

course_code=${course_code:-$(jq -r '.course_code // "cse240"' /challenge/.config/level.json 2>/dev/null || echo cse240)}
course_home=${course_home:-"/home/hacker/$course_code"}
course_env_file=${course_env_file:-"$course_home/.${course_code}env"}

# Read the log file path created by .init
if [ -f /tmp/.startup_log_path ]; then
    STARTUP_LOG=$(cat /tmp/.startup_log_path)
else
    # Fallback if .init hasn't run yet
    STARTUP_LOG="$course_home/.vscode/logs/startup-$(date +%Y%m%d-%H%M%S).log"
    mkdir -p "$course_home/.vscode/logs"
fi

echo "[c] Attempting to start code-server..." >> $STARTUP_LOG
if [ -z "${DOJO_AUTH_TOKEN:-}" ]; then
    echo "[c] WARNING: DOJO_AUTH_TOKEN is missing before landrun" >> "$STARTUP_LOG"
fi

root_mutation_log() {
  local message="$1"
  if [ -n "${STARTUP_LOG:-}" ]; then
    echo "[guard] $message" >> "$STARTUP_LOG" 2>/dev/null || true
  else
    echo "[guard] $message" >&2
  fi
}

path_has_symlink_component() {
  local path="${1%/}"
  local probe=""
  local part=""

  [ -n "$path" ] || return 1
  case "$path" in
    /home/hacker|/home/hacker/*) ;;
    *) [ -L "$path" ] && return 0; return 1 ;;
  esac

  path="/${path#/}"
  IFS='/' read -r -a parts <<< "${path#/}"
  for part in "${parts[@]}"; do
    [ -n "$part" ] || continue
    probe="${probe}/${part}"
    if [ -L "$probe" ]; then
      root_mutation_log "blocked root mutation through symlink: $probe -> $(readlink "$probe" 2>/dev/null || echo unknown) while handling $1"
      return 0
    fi
    [ -e "$probe" ] || break
  done
  return 1
}

safe_root_mutation_path() {
  path_has_symlink_component "$1" && return 1
  return 0
}

safe_root_mutation_tree() {
  local path="$1"
  local link=""
  safe_root_mutation_path "$path" || return 1
  if [ -d "$path" ]; then
    link=$(find "$path" -type l -print -quit 2>/dev/null)
    if [ -n "$link" ]; then
      root_mutation_log "blocked root mutation in tree containing symlink: $link -> $(readlink "$link" 2>/dev/null || echo unknown)"
      return 1
    fi
  fi
  return 0
}

safe_chown() {
  local seen_owner=false
  local arg
  for arg in "$@"; do
    [ -n "$arg" ] || continue
    if [ "$seen_owner" = false ]; then
      [[ "$arg" == -* ]] && continue
      seen_owner=true
      continue
    fi
    [[ "$arg" == -* ]] && continue
    safe_root_mutation_path "$arg" || return 1
  done
  command chown "$@"
}

safe_chmod() {
  local seen_mode=false
  local arg
  for arg in "$@"; do
    [ -n "$arg" ] || continue
    [[ "$arg" == -* ]] && continue
    if [ "$seen_mode" = false ]; then
      seen_mode=true
      continue
    fi
    safe_root_mutation_path "$arg" || return 1
  done
  command chmod "$@"
}

safe_touch() {
  local arg
  for arg in "$@"; do
    [ -n "$arg" ] || continue
    [[ "$arg" == -* ]] && continue
    safe_root_mutation_path "$arg" || return 1
  done
  command touch "$@"
}

safe_mkdir_p() {
  local args=()
  local arg
  for arg in "$@"; do
    [ -n "$arg" ] || continue
    if [[ "$arg" == -* ]]; then
      args+=("$arg")
      continue
    fi
    safe_root_mutation_path "$arg" || return 1
    args+=("$arg")
  done
  command mkdir -p "${args[@]}"
}

configure_python_interpreter() {
  [ "$course_code" = "cse545" ] || return 0

  local interpreter="/run/workspace/profile/bin/python3"
  local settings_dir="${code_server_data_dir%/}/User"
  local settings_file="$settings_dir/settings.json"
  local tmp_file
  local locator
  local legacy_discovery=true

  [ -x "$interpreter" ] || interpreter="$(command -v python3 2>/dev/null || true)"
  [ -n "$interpreter" ] || return 0

  # Some packaged Python extensions omit the native environment locator.
  # Keep interpreter selection working through the Python extension in that case.
  for locator in "$EXTENSIONS_DIR"/ms-python.python-*/python-env-tools/bin/pet; do
    if [ -x "$locator" ]; then
      legacy_discovery=false
      break
    fi
  done

  safe_mkdir_p "$settings_dir" || return 0
  safe_touch "$settings_file" || return 0
  tmp_file=$(mktemp /tmp/code-settings.XXXXXX) || return 0

  if ! jq -s --arg interpreter "$interpreter" --argjson legacy_discovery "$legacy_discovery" \
      '(.[0] // {})
       | (if type == "object" then . else {} end)
       | .["python.defaultInterpreterPath"] = $interpreter
       | if $legacy_discovery then .["python.useEnvironmentsExtension"] = false else . end' \
      "$settings_file" > "$tmp_file" 2>/dev/null; then
    printf '{\n  "python.defaultInterpreterPath": "%s"\n}\n' "$interpreter" > "$tmp_file"
    if [ "$legacy_discovery" = true ]; then
      jq '.["python.useEnvironmentsExtension"] = false' "$tmp_file" > "$tmp_file.updated" && mv "$tmp_file.updated" "$tmp_file"
    fi
  fi

  mv "$tmp_file" "$settings_file"
  safe_chown hacker:hacker "$settings_file" 2>/dev/null || true
  echo "[c] Python interpreter preset: $interpreter" >> "$STARTUP_LOG"
}

until [ -f /run/dojo/var/ready ]; do sleep 0.1; done

if [ -d /run/challenge/share/code/extensions ]; then
  EXTENSIONS_DIR="/run/challenge/share/code/extensions"
else
  EXTENSIONS_DIR="/nix/store/5b5cpsjwl6y8qbpypl5kgfdv8cab5zbw-code-service/share/code/extensions"
fi

prepare_landrun_paths() {
  # landrun refuses missing paths listed in any access rule.
  safe_mkdir_p \
    /home/hacker/.cache \
    /home/hacker/.local/share/ultima \
    "$(dirname "$coder_workspace_file")" \
    "$(dirname "$course_env_file")" \
    "$course_home/.vscode" \
    "$clevel_work_dir" \
    "$code_server_data_dir" \
    "$cs_user_data_dir" \
    /run
  safe_touch \
    "$coder_workspace_file" \
    "$course_env_file" \
    /home/hacker/.bashrc \
    /home/hacker/.profile \
    /home/hacker/.bash_history \
    /.admin_access \
    /.user_info
  [[ -p /run/landrun-cmd.fifo ]] || { rm -f /run/landrun-cmd.fifo; mkfifo /run/landrun-cmd.fifo; }
  safe_chmod 666 /run/landrun-cmd.fifo
  # BEGIN practice history ownership protection
  # horse.json is service-owned history, not an editable course file.
  if [ -d "$course_home" ] && [ ! -L "$course_home" ]; then
    find "$course_home" -path "$course_home/.vscode/horse.json" -prune -o \
      ! -type l \( ! -user hacker -o ! -group hacker \) \
      -exec chown hacker:hacker {} +
  fi
  # END practice history ownership protection
  safe_chown -R hacker:hacker \
    /home/hacker/.cache \
    /home/hacker/.local \
    "$course_env_file" \
    "$clevel_work_dir" \
    "$cs_user_data_dir" \
    /home/hacker/.profile \
    /home/hacker/.bash_history \
    /home/hacker/.bashrc
  safe_chmod 664 "$course_env_file" /home/hacker/.bashrc /home/hacker/.profile /home/hacker/.bash_history
}

attempts=0
max_attempts=5

clevel_work_dir=$1
cs_user_data_dir=$2
coder_workspace_file=$3

if [ -z "$clevel_work_dir" ] || [ -z "$cs_user_data_dir" ] || [ -z "$coder_workspace_file" ]; then
  echo "[c] ERROR: Missing required parameters" >> $STARTUP_LOG
  exit 1
fi

code_server_data_dir="${cs_user_data_dir%/}/"

prepare_landrun_paths
configure_python_interpreter

# Ensure code-service directory exists with correct ownership
mkdir -p /run/dojo/var/code-service
safe_chown hacker:hacker /run/dojo/var/code-service
safe_chmod 755 /run/dojo/var/code-service
echo "[c] Created /run/dojo/var/code-service with hacker ownership" >> $STARTUP_LOG

# Prepare practice-exam browser instrumentation before the existing sandboxed launch.
# Keep the service, port, workspace and user-data arguments below unchanged.
clipboard_code_server=/run/dojo/bin/code-server
clipboard_tracking_helper=/usr/local/lib/cse240/terminal_clipboard.py
if [ ! -f "$clipboard_tracking_helper" ]; then
    clipboard_tracking_helper=/challenge/bin/terminal_clipboard.py
fi
if [ -f "$clipboard_tracking_helper" ]; then
    if /run/workspace/profile/bin/python "$clipboard_tracking_helper" --prepare-launcher \
        --pwn-college-id "${pwn_college_id:-}" >> "$STARTUP_LOG" 2>&1; then
        if [ -x /run/ultima-code-server/ultima-code-server ]; then
            clipboard_code_server=/run/ultima-code-server/ultima-code-server
            echo "[c] Browser clipboard collector prepared for practice-exam launch" >> "$STARTUP_LOG"
        fi
    fi
fi

code_server_process_pattern='/(ultima-)?code-server/'

# Clean up any existing code-server processes
if pgrep -f "$code_server_process_pattern" >/dev/null; then
    echo "[c] Code-server already running - cleaning up" >> $STARTUP_LOG
    pkill -f "$code_server_process_pattern" || true
    rm -f /run/dojo/var/code-service/code-server.pid || true
    mv /run/dojo/var/code-service/code-server.log /challenge/old_code-server.log 2>/dev/null || true 
fi

while [ $attempts -lt $max_attempts ]; do
  echo "[c] Start attempt $((attempts + 1))/$max_attempts" >> $STARTUP_LOG
  
  cmd=$(printf "
    /run/workspace/profile/bin/landrun
      --best-effort --add-exec --unrestricted-network -env PATH --env HOME --env DOJO_AUTH_TOKEN --env DOJO_HOST
      --rox /bin,/lib,/nix,/lib64,/opt,/sys,/usr,/sbin,/etc
      --rwx /proc
      --rox /.admin_access
      --rw /run/landrun-cmd.fifo 
      --ro /.user_info
      --rw $coder_workspace_file
      --rw /home/hacker/.cache,/home/hacker/.local/
      --rw $cs_user_data_dir,/home/hacker/.local/share/ultima/ 
      --rw /home/hacker/.bashrc,$course_home/.vscode,$course_env_file,/home/hacker/.profile,/etc/bash.bashrc,/home/hacker/.bash_history
      --rwx $clevel_work_dir
      --rwx /dev/null,/dev/ptmx,/dev/pts,/dev/tty,/dev/urandom,/dev/random 
      --rwx /tmp 
      --rwx /run
      --rwx /challenge
      -- /run/dojo/bin/dojo-service start code-service/code-server
          $clipboard_code_server
          --auth=none 
          --bind-addr=127.0.0.1:4200 
          --trusted-origins='*' 
          --disable-update-check
          --disable-telemetry 
          --extensions-dir=$EXTENSIONS_DIR 
          --user-data-dir=$code_server_data_dir 
          --config=/dev/null
          $coder_workspace_file
    " | tr -d "\n" |tr -s " ")
  
  echo "[c] Command: $cmd" >> $STARTUP_LOG
  
  # Ensure PATH includes necessary directories
  export PATH="/run/challenge/bin:/run/dojo/bin:$PATH:/challenge/"
  
  # Write command to temp file to avoid quoting issues
  safe_root_mutation_path /tmp/vscode-cmd.sh && echo "$cmd" > /tmp/vscode-cmd.sh
  safe_chmod +x /tmp/vscode-cmd.sh
  
  # Execute as hacker user
  output=$(runuser -u hacker -- /tmp/vscode-cmd.sh 2>&1 | tee -a /challenge/vscode.log) 
  res=$?
  
  echo "[c] Exit code: $res" >> $STARTUP_LOG
  
  # Verify PID file was created
  if [ -f /run/dojo/var/code-service/code-server.pid ]; then
      pid=$(cat /run/dojo/var/code-service/code-server.pid 2>/dev/null)
      echo "[c] PID file created: $pid" >> $STARTUP_LOG
      ps -p "$pid" > /dev/null 2>&1 || echo "[c] WARNING: Process $pid not running" >> $STARTUP_LOG
  else
      echo "[c] WARNING: PID file not created" >> $STARTUP_LOG
  fi
  
  # Log any code-server output
  if [ -n "$output" ]; then
    echo "[c] Output: $output" >> $STARTUP_LOG
  fi
  
  # Check if already running error occurred
  if echo "$output" | grep -q "already running"; then
    echo "[c] Code-server already running - retrying..." >> $STARTUP_LOG
    attempts=$((attempts + 1))
    pkill -9 -f "$code_server_process_pattern" || true
    rm -f /run/dojo/var/code-service/code-server.pid || true
    
    # Wait for process to die
    for i in {1..10}; do
      pgrep -f "$code_server_process_pattern" > /dev/null || break
      sleep 1
    done
    
    sleep 1
    continue
  fi
  
  sleep .3

  # Verify process started
  success=0
  for i in {1..5}; do
    if pgrep -f "$code_server_process_pattern" > /dev/null; then
      echo "[c] Process verified running" >> $STARTUP_LOG
      success=1
      break
    fi
    sleep 1
  done

  if [ $res -eq 0 ] && [ $success -eq 1 ]; then
    echo "[c] Code-server started successfully" >> $STARTUP_LOG
    break
  else
    echo "[c] Start failed" >> $STARTUP_LOG
    if [ -f /run/dojo/var/code-service/code-server.log ]; then 
      cat /run/dojo/var/code-service/code-server.log >> $STARTUP_LOG
    fi
    attempts=$((attempts + 1))
    sleep $((1 * attempts))
  fi

done

# Wait for HTTP server to respond
if pgrep -f "$code_server_process_pattern"; then
  for i in {1..10}; do
    if /run/workspace/profile/bin/curl -s localhost:4200 >/dev/null; then
      echo "[c] Code-server ready on port 4200 (attempt $i)" >> $STARTUP_LOG
      echo "[c] User data: $code_server_data_dir | Extensions: $EXTENSIONS_DIR" >> $STARTUP_LOG
      echo "[c] Logs: /run/dojo/var/code-service/code-server.log" >> $STARTUP_LOG
      break
    fi
    echo "[c] Waiting for HTTP response on port 4200... ($i/10)" >> $STARTUP_LOG
    sleep 1
  done
  echo "[c] Code-server log available at: /run/dojo/var/code-service/code-server.log" >> $STARTUP_LOG
else
  echo "[c] ERROR: Failed to start code-server after $max_attempts attempts" >> $STARTUP_LOG
fi
