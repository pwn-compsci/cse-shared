#!/bin/bash
set -eu

workdir=$1
workspace=$2
user_data=$3
challenge=$4
pwn_id=$5
pwn_name=$6
launch_dir=/run/cse240-lab

mkdir -p "$launch_dir" /run/dojo/var/code-service
chown hacker:hacker /run/dojo/var/code-service

# Use the display name fetched by the shared runtime, never the SIS ID.
python3 - "$challenge" "$pwn_id" "$pwn_name" <<'PY'
import csv
import json
from pathlib import Path
import sys

challenge, pwn_id, name = sys.argv[1:]
try:
    with open("/challenge/.config/info.dat", encoding="utf-8", newline="") as stream:
        student = next(csv.reader(stream), [])
    if len(student) >= 3 and student[0] == pwn_id and student[2].strip():
        name = student[2]
except (OSError, UnicodeError, csv.Error):
    pass

info = {"challenge": challenge, "displayName": " ".join(name.split())[:100], "pwnId": pwn_id}
Path("/run/cse240-lab/identity.json").write_text(json.dumps(info) + "\n", encoding="utf-8")
PY
chmod 644 "$launch_dir/identity.json"

nginx -t -c /challenge/web/nginx.conf
nginx -c /challenge/web/nginx.conf

editor_target="$workdir"
if [[ -n "$workspace" && -f "$workspace" ]]; then
    editor_target="$workspace"
fi

args=(--auth=none --bind-addr=127.0.0.1:4200 --disable-telemetry --disable-update-check
      --disable-getting-started-override --user-data-dir="$user_data" --config=/dev/null)
if [[ -d /run/challenge/share/code/extensions ]]; then
    args+=(--extensions-dir=/run/challenge/share/code/extensions)
fi
# The editor only listens on loopback; pwn.college's authenticated workspace
# proxy reaches the lab nginx listener on 8080.
if [[ -x /run/dojo/bin/dojo-service ]]; then
    runuser -u hacker -- /run/dojo/bin/dojo-service start code-service/code-server \
        /run/dojo/bin/code-server "${args[@]}" "$editor_target"
else
    launcher=$(python3 - <<'EDITOR_PY'
import pathlib, re, tomllib
config = tomllib.loads(pathlib.Path('/run/workspace/profile/share/workspace/services/code.toml').read_text())
command = config.get('command', [])
if not command or not re.fullmatch(r'/nix/store/[^/]+/bin/workspace-code', command[0]):
    raise SystemExit('Invalid platform code service')
match = re.search(r'export PATH="(/nix/store/[^"\n]+/bin):\$PATH"', pathlib.Path(command[0]).read_text())
if not match:
    raise SystemExit('Cannot find platform code-server')
print(match[1] + '/code-server')
EDITOR_PY
)
    runuser -u hacker -- env HOME=/home/hacker LIBC=glibc "$launcher" "${args[@]}" "$editor_target" \
        >> /var/log/cse-workspace-editor.log 2>&1 &
fi
for ((attempt=0; attempt<32; attempt++)); do
    if python3 -c 'import urllib.request; urllib.request.urlopen("http://127.0.0.1:8080/", timeout=1).close()' 2>/dev/null; then
        echo "[lab] Editor overlay is ready on port 8080"
        exit 0
    fi
    sleep 0.25
done
echo "[lab] Editor did not become ready; check /var/log/cse-workspace-editor.log and nginx logs" >&2
exit 1
