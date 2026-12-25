# Shared by installera.sh, the command and the stick. What differs between the two MAX Lite
# is in variant.sh.
. "$(dirname "${BASH_SOURCE[0]}")/variant.sh"
HOME_DIR="${HOME:?}/.local/share/$ID"
APP="$HOME_DIR/app"
OLD_APP="$HOME_DIR/app.gammal"  # only during an update, see uppdatera.sh
DATA="$HOME_DIR/data"
MODELS="$HOME_DIR/modeller"
CONTAINER=$ID-chatt
SEARCH_CONTAINER=$ID-sok
SERVICE=$ID.service
UNIT="${MAX_LITE_UNIT:-/etc/systemd/system/$SERVICE}"
COMMAND="${MAX_LITE_COMMAND:-/usr/local/bin/$ID}"
COOKIE=${ID//-/_}

# Exactly what the tests on the Jetson were run with.
IMAGE=ghcr.io/nvidia-ai-iot/llama_cpp@sha256:8b50673e377e1e78feb850dcab77ab54029f5f1f1a7b715e29526ab37b65d6ec
# The same, when it came from a USB stick instead of the internet: see motor.py.
STICK_IMAGE=max-lite-motor:${IMAGE##*:}
# Finds the right passage in the documents.
SEARCH=bge-m3-Q4_K_M.gguf
SEARCH_URL=https://huggingface.co/gpustack/bge-m3-GGUF/resolve/2d48f1737679ad900d5c26c5aad5410e9c70fdca/$SEARCH
SEARCH_SHA=6d39681b26c61279ac1f82db35a04a05009e94c415b51c858ff571489a82fc06
SEARCH_BYTES=437778496
# The search model in 0.3.0 and 0.3.1.
OLD_SEARCH=embeddinggemma-2-Q8_0.gguf

say() { printf '%s\n' "$*"; }
step() { printf '\n== %s\n' "$*"; }
die() { printf '\nSTOPP: %s\n' "$*" >&2; exit 1; }

# has_container NAME: running or not
has_container() { [ -n "$(docker ps -aq --filter "name=^$1\$")" ]; }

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

# The name of the engine in Docker, or nothing when it is not there.
engine_image() {
  local name
  for name in "$IMAGE" "$STICK_IMAGE"; do
    if docker image inspect "$name" >/dev/null 2>&1; then echo "$name"; return; fi
  done
}

# Two at once do not fit in the memory. Stopped also after a restart, as with "stoppa".
stop_other() {
  local name stopped=""
  for name in "$OTHER_ID.service" "$OTHER_ID-kod.socket"; do
    if systemctl is-active --quiet "$name" 2>/dev/null || systemctl is-enabled --quiet "$name" 2>/dev/null; then
      sudo systemctl disable --quiet --now "$name"
      stopped=1
    fi
  done
  for name in "$OTHER_ID-chatt" "$OTHER_ID-sok"; do
    if [ -n "$(docker ps -q --filter "name=^$name\$")" ]; then
      docker stop "$name" >/dev/null
      stopped=1
    fi
  done
  [ -z "$stopped" ] || say "$OTHER_NAME är stoppad, för båda får inte plats i minnet. Starta den igen med: $OTHER_ID starta"
}

# wait_for URL SECONDS
wait_for() {
  local end=$((SECONDS + $2))
  until curl -fsS -m 3 -o /dev/null "$1" 2>/dev/null; do
    [ "$SECONDS" -lt "$end" ] || return 1
    sleep 2
  done
}
