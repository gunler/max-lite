# Shared by installera.sh and the max-lite command.
HOME_DIR="${HOME:?}/.local/share/max-lite"
APP="$HOME_DIR/app"
OLD_APP="$HOME_DIR/app.gammal"  # only during an update, see uppdatera.sh
DATA="$HOME_DIR/data"
MODELS="$HOME_DIR/modeller"
CONTAINER=max-lite-chatt
SEARCH_CONTAINER=max-lite-sok
SERVICE=max-lite.service
UNIT="${MAX_LITE_UNIT:-/etc/systemd/system/$SERVICE}"
COMMAND="${MAX_LITE_COMMAND:-/usr/local/bin/max-lite}"
PORT=8080
MODEL_PORT=8100
SEARCH_PORT=8101

# Exactly what the tests on the Jetson were run with.
IMAGE=ghcr.io/nvidia-ai-iot/llama_cpp@sha256:8b50673e377e1e78feb850dcab77ab54029f5f1f1a7b715e29526ab37b65d6ec
MODEL=Nemotron-3.5-Bolt-E2B-Q4_K_M.gguf
MODEL_URL=https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Bolt-E2B-2GB/resolve/2d9e14bfc11f514814d65fd3c1f7126ded6cc524/$MODEL
MODEL_SHA=ca72b685d193c997f7a118aa00d95bf82b6ca69de7b91e540b4b602ac570c014
MODEL_BYTES=4094252352
# Lets the model see pictures.
VISION=NVIDIA-Nemotron-3.5-Bolt-E2B-BF16.mmproj-Q8_0.gguf
VISION_URL=https://huggingface.co/mradermacher/NVIDIA-Nemotron-3.5-Bolt-E2B-BF16-GGUF/resolve/97ac11af5611b2887ff5cb69b725bd2f241eb252/$VISION
VISION_SHA=0d31b023dfcd616828fc0910f2c8caafa9e57ef526884a2218873052885ee6ba
VISION_BYTES=557369088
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

# wait_for URL SECONDS
wait_for() {
  local end=$((SECONDS + $2))
  until curl -fsS -m 3 -o /dev/null "$1" 2>/dev/null; do
    [ "$SECONDS" -lt "$end" ] || return 1
    sleep 2
  done
}
