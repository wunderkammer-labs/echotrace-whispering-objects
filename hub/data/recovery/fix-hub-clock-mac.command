#!/bin/bash
set -u

stick=$(cd "$(dirname "$0")" && pwd)
alias_name=echotrace-recovery
work=$(mktemp -d "${TMPDIR:-/tmp}/echotrace-recovery.XXXXXX") || exit 1
trap 'rm -rf "$work"' EXIT

close_window() {
    echo
    read -r -p "Press Return to close this window. " _
    exit "$1"
}

say_time() {
    seconds=$(($1 / 1000))
    date -r "$seconds" "+%B %-d, %Y at %-I:%M %p" 2>/dev/null || date -d "@$seconds" "+%B %-d, %Y at %-I:%M %p"
}

ask_hub() {
    printf '%s\n' "$1" | ssh -F none -T -p 22223 -i "$work/key" \
        -o StrictHostKeyChecking=yes -o GlobalKnownHostsFile=none -o UpdateHostKeys=no \
        -o CheckHostIP=no -o HostKeyAlgorithms=ssh-ed25519 -o HostKeyAlias="$alias_name" \
        -o UserKnownHostsFile="$work/known_hosts" -o IdentitiesOnly=yes \
        -o ClearAllForwardings=yes -o PreferredAuthentications=publickey \
        -o ConnectTimeout=10 -o BatchMode=yes -l "$alias_name" -- "$host" 2>"$work/error"
}

hub_said() {
    printf '%s' "$1" | sed -n 's/.*"error" *: *"\([^"]*\)".*/\1/p'
}

answer_from_hub() {
    reply=$(ask_hub "$1")
    if [ -z "$reply" ]; then
        if grep -qi "host key verification failed\|REMOTE HOST IDENTIFICATION" "$work/error"; then
            echo "This stick belongs to a different hub. Use the recovery stick made on this hub."
        elif grep -qi "permission denied" "$work/error"; then
            echo "The hub didn't accept this stick. Use the newest recovery stick made on this hub."
        else
            echo "Couldn't reach the hub at $host. Check that this computer is on the museum's staff network and the hub is switched on, then try again."
        fi
        close_window 1
    fi
    message=$(hub_said "$reply")
    if [ "$message" = "Recovery is unavailable" ]; then
        echo "The hub is still starting. Wait a minute, then try again."
        close_window 1
    elif [ -n "$message" ]; then
        echo "The hub couldn't make that change. If the exhibit is open, close it, then try again."
        close_window 1
    fi
}

has() {
    printf '%s' "$1" | grep -q "\"$2\" *: *true"
}

echo "Fix the echotrace hub clock"
echo
if ! cp "$stick/recovery-key" "$work/key" 2>/dev/null || [ ! -f "$stick/hub-key.pub" ]; then
    echo "This stick is missing its recovery files. Make a new recovery stick on the hub."
    close_window 1
fi
chmod 600 "$work/key"
printf '%s %s\n' "$alias_name" "$(cut -d ' ' -f 1,2 "$stick/hub-key.pub")" > "$work/known_hosts"

echo "Type the recovery passphrase, the one used when this stick was made."
tries=0
while :; do
    read -r -s -p "Recovery passphrase: " passphrase </dev/tty
    echo
    if ssh-keygen -q -p -P "$passphrase" -N "" -f "$work/key" >/dev/null 2>&1 </dev/null; then
        break
    fi
    tries=$((tries + 1))
    if [ "$tries" -ge 3 ]; then
        echo "That passphrase didn't work. Find the recovery passphrase, then try again."
        close_window 1
    fi
    echo "That passphrase didn't work. Try again."
done
passphrase=

echo
read -r -p "Hub address (press Return for echotrace.local): " host
host=${host:-echotrace.local}

echo
echo "1  Check the hub clock"
echo "2  Set the hub clock to this computer's time"
echo "3  Renew the hub's security certificates"
read -r -p "Type 1, 2 or 3, then press Return: " choice
echo

case "$choice" in
    1)
        answer_from_hub '{"action":"status"}'
        clock_ms=$(printf '%s' "$reply" | sed -n 's/.*"clock_ms" *: *\([0-9]*\).*/\1/p')
        echo "The hub clock reads $(say_time "$clock_ms")."
        echo "This computer reads $(say_time "$(($(date +%s) * 1000))")."
        if has "$reply" pause; then
            echo "The hub is paused until its clock or certificates are fixed."
        fi
        ;;
    2)
        now_ms=$(($(date +%s) * 1000))
        answer_from_hub "{\"action\":\"set_time\",\"utc_ms\":$now_ms}"
        if has "$reply" queued; then
            echo "The hub clock is set to $(say_time "$now_ms"). The hub finishes the fix when it restarts."
        elif has "$reply" verified; then
            echo "The hub clock is set to $(say_time "$now_ms"). The dashboard opens again."
        else
            answer_from_hub '{"action":"renew_certificates"}'
            echo "The hub clock is set to $(say_time "$now_ms") and its certificates are renewed. The dashboard opens again."
        fi
        ;;
    3)
        answer_from_hub '{"action":"renew_certificates"}'
        if has "$reply" queued; then
            echo "The certificates are renewed. The hub finishes the fix when it restarts."
        else
            echo "The certificates are renewed. The dashboard opens again."
        fi
        ;;
    *)
        echo "Type 1, 2 or 3. Open the tool again to try again."
        close_window 1
        ;;
esac
close_window 0
