# Shared by installera.sh and the command.
. "$(dirname "${BASH_SOURCE[0]}")/variant.sh"
HOME_DIR="${HOME:?}/.local/share/$ID"
APP="$HOME_DIR/app"
OLD_APP="$HOME_DIR/app.gammal"  # only during an update, see uppdatera.sh
DATA="$HOME_DIR/data"
SERVICE=$ID.service
UNIT="${MAX_LITE_UNIT:-/etc/systemd/system/$SERVICE}"
COMMAND="${MAX_LITE_COMMAND:-/usr/local/bin/$ID}"
COOKIE=${ID//-/_}

say() { printf '%s\n' "$*"; }
step() { printf '\n== %s\n' "$*"; }
die() { printf '\nSTOPP: %s\n' "$*" >&2; exit 1; }

addresses() {
  local ip
  say "  http://$(hostname):$PORT"
  for ip in $(hostname -I 2>/dev/null); do
    case "$ip" in
      172.1[7-9].*|172.2[0-9].*|172.3[01].*|*:*) ;;  # Docker's own networks, and IPv6
      *) say "  http://$ip:$PORT" ;;
    esac
  done
}

# wait_for URL SECONDS
wait_for() {
  local end=$((SECONDS + $2))
  until curl -fsS -m 3 -o /dev/null "$1" 2>/dev/null; do
    [ "$SECONDS" -lt "$end" ] || return 1
    sleep 2
  done
}
