#!/bin/bash
CMD_FIFO="/run/landrun-cmd.fifo"
RESP_FIFO="/run/landrun-resp.fifo"
RESULT="/run/landrun-response.txt"

show_results_and_submit() {
    local line flag
    while IFS= read -r line || [[ -n "$line" ]]; do
        case "$line" in
            TESTER_AUTO_SUBMIT_FLAG=*)
                flag="${line#TESTER_AUTO_SUBMIT_FLAG=}"
                if [[ "$flag" == pwn.college\{*\} ]]; then
                    dojo submit "$flag"
                else
                    echo "Automatically submitting... ERROR: invalid flag from tester" >&2
                fi
                ;;
            *) printf '%s\n' "$line" ;;
        esac
    done
}

# Check if cserver.py exists and is running
if [[ -f "/challenge/bin/cserver.py" ]] && pgrep -f "cserver.py" > /dev/null; then
    echo "[sandbox] Using cserver.py"
    printf "tester\n" | nc 0.0.0.0 1040 | show_results_and_submit
else
    # Send command
    echo "run" > "$CMD_FIFO"

    # Wait for response signal
    if read -r status < "$RESP_FIFO"; then
        if [[ "$status" == "OK" ]]; then
            echo "[sandbox] test results available at $RESULT"
            show_results_and_submit < "$RESULT"
        else
            echo "[sandbox] Error: $status"
        fi
    else
        echo "[sandbox] No response from privileged listener."
    fi
fi
