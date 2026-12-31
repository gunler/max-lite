# Shared by installera.sh, the command and the stick. What differs between the two MAX Lite
# is in variant.sh.
. "$(dirname "${BASH_SOURCE[0]}")/variant.sh"
HOME_DIR="${HOME:?}/.local/share/$ID"
APP="$HOME_DIR/app"
OLD_APP="$HOME_DIR/app.gammal"  # only during an update, see uppdatera.sh
DATA="$HOME_DIR/data"
MODELS="$HOME_DIR/modeller"
SERVICE=$ID.service
UNIT="${MAX_LITE_UNIT:-/etc/systemd/system/$SERVICE}"
# The two model servers. SERVICE starts them and takes them with it when it stops.
CHAT=$ID-chatt
SEARCHER=$ID-sok
MODEL_UNITS="$(dirname "$UNIT")"
COMMAND="${MAX_LITE_COMMAND:-/usr/local/bin/$ID}"
COOKIE=${ID//-/_}

# llama.cpp, exactly what the tests on the Jetson were run with. The files are in motor.txt.
ENGINE_VERSION=b13849
ENGINE="$HOME_DIR/motor/$ENGINE_VERSION"
# The same wherever they run: installed, or from the stick. Only 127.0.0.1: they have no login.
SERVE_ARGS=(--host 127.0.0.1 --parallel 1 --n-gpu-layers 999 --cache-ram 0)
# 1120: with the default, letters and receipts are read worse.
CHAT_ARGS=(--alias chatt --port "$MODEL_PORT" --ctx-size 36864 --jinja --lazy-mode on --load-mode mmap
  --temp 1.0 --top-p 0.95 --image-max-tokens 1120)
SEARCH_ARGS=(--alias bge-m3 --port "$SEARCH_PORT" --embeddings --pooling cls --ctx-size 2048
  --batch-size 2048 --ubatch-size 2048)
# Until 1.3.1 the engine ran in Docker.
OLD_IMAGES="ghcr.io/nvidia-ai-iot/llama_cpp@sha256:8b50673e377e1e78feb850dcab77ab54029f5f1f1a7b715e29526ab37b65d6ec
max-lite-motor:8b50673e377e1e78feb850dcab77ab54029f5f1f1a7b715e29526ab37b65d6ec"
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

# has_container NAME: from 1.3.1 or older, running or not. Docker does not have to be there.
has_container() {
  command -v docker >/dev/null && [ -n "$(docker ps -aq --filter "name=^$1\$" 2>/dev/null)" ]
}

# What 1.3.1 or older left in Docker. An image that something else uses stays there.
remove_containers() {
  local name image
  for name in "$CHAT" "$SEARCHER" "$CHAT-gammal" "$SEARCHER-gammal"; do
    if has_container "$name"; then docker rm -f "$name" >/dev/null; fi
  done
  if command -v docker >/dev/null; then
    for image in $OLD_IMAGES; do docker image rm "$image" >/dev/null 2>&1 || true; done
  fi
}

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
    if has_container "$name" && [ -n "$(docker ps -q --filter "name=^$name\$")" ]; then  # 1.3.1 or older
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
