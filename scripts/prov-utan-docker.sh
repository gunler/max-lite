#!/usr/bin/env bash
# Trial for the USB stick: does llama-server run on the Jetson without Docker?
# Takes the program out of the tested container, with the libraries it needs, and measures it.
# The chat model in MAX Lite is stopped for a few minutes, and is started again afterwards.
#   bash prov-utan-docker.sh
set -euo pipefail
. "$HOME/.local/share/max-lite/app/gemensamt.sh"

OUT="${1:-$HOME/max-lite-usbprov}"
TEST_PORT=8190
server=""
stopped=""
finish() {
  if [ -n "$server" ]; then kill "$server" 2>/dev/null || true; wait "$server" 2>/dev/null || true; fi
  if [ -n "$stopped" ]; then docker start "$CONTAINER" >/dev/null && say "MAX Lites chattmodell startar igen."; fi
}
trap finish EXIT
trap 'exit 130' INT TERM

step "Datorn"
head -1 /etc/nv_tegra_release
ldd --version | sed -n 1p
lsblk -o NAME,TRAN,SIZE,FSTYPE,MOUNTPOINTS

step "Plockar ut programmet"
mkdir -p "$OUT/bin"
docker run --rm -i --runtime nvidia --network none -v "$OUT/bin:/ut" --entrypoint bash "$IMAGE" -s "$(id -u):$(id -g)" <<'INSIDE'
set -euo pipefail
program=$(readlink -f "$(command -v llama-server)")
echo "Program: $program"
cp -L "$program" /ut/
# The backends may be opened while running, so ldd on the program does not show them.
mapfile -t plugins < <(find "$(dirname "$program")" "$(dirname "$program")/../lib" /usr/local/lib -name 'libggml*.so*' 2>/dev/null | sort -u)
for file in "$program" "${plugins[@]}"; do
  ldd "$file" | awk '$3 ~ /^\// {print $3}'
done | sort -u > /tmp/libs
printf '%s\n' "${plugins[@]}" >> /tmp/libs
while IFS= read -r lib; do
  [ -n "$lib" ] || continue
  case "$(basename "$lib")" in
    # These belong to the system or to the driver, and must be the ones on the computer.
    ld-linux*|libc.so*|libm.so*|libdl.so*|libpthread.so*|librt.so*|libresolv.so*) continue ;;
    libcuda.so*|libnv*) continue ;;
  esac
  cp -L "$lib" /ut/
done < /tmp/libs
chown -R "$1" /ut
INSIDE
ls -lhS "$OUT/bin" | sed -n 1,25p
du -sh "$OUT/bin"

export LD_LIBRARY_PATH="$OUT/bin"
say "Saknas på datorn (ska vara tomt):"
for file in "$OUT"/bin/*; do ldd "$file" 2>/dev/null | grep "not found" || true; done | sort -u

# try NAME SECONDS ARGUMENTS...
try() {
  local name=$1 limit=$2 begun=$SECONDS
  shift 2
  "$OUT/bin/llama-server" --host 127.0.0.1 --port "$TEST_PORT" --parallel 1 --n-gpu-layers 999 \
    --cache-ram 0 "$@" > "$OUT/$name.logg" 2>&1 &
  server=$!
  until curl -fsS -m 2 -o /dev/null "http://127.0.0.1:$TEST_PORT/health" 2>/dev/null; do
    if ! kill -0 "$server" 2>/dev/null || [ $((SECONDS - begun)) -gt "$limit" ]; then
      say "MISSLYCKADES: $name"
      tail -25 "$OUT/$name.logg"
      return 1
    fi
    sleep 1
  done
  say "$name startade på $((SECONDS - begun)) s"
  grep -iE "CUDA[0-9]|offloaded|using device" "$OUT/$name.logg" | sed -n 1,6p || true
}
quit() { kill "$server"; wait "$server" 2>/dev/null || true; server=""; }
memory() { awk '/MemAvailable/ {print "Tillgängligt minne: " int($2 / 1024) " MB"}' /proc/meminfo; }

step "Sökmodellen, utan Docker"
try sok 90 -m "$MODELS/$SEARCH" --embeddings --pooling cls --ctx-size 2048 --batch-size 2048 --ubatch-size 2048
curl -fsS -m 30 "http://127.0.0.1:$TEST_PORT/v1/embeddings" -H 'Content-Type: application/json' \
  -d '{"input":"Hej"}' | cut -c1-120
echo
quit

step "Chattmodellen med bildstöd, utan Docker"
if [ -n "$(docker ps -q --filter "name=^$CONTAINER\$")" ]; then
  stopped=yes  # started again only if it was running
  docker stop "$CONTAINER" >/dev/null
fi
try chatt 300 -m "$MODELS/$MODEL" --mmproj "$MODELS/$VISION" --ctx-size 36864 --jinja \
  --lazy-mode on --load-mode mmap --temp 1.0 --top-p 0.95
memory
curl -fsS -m 120 "http://127.0.0.1:$TEST_PORT/v1/chat/completions" -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"Berätta kort om Göteborg."}],"max_tokens":200,"chat_template_kwargs":{"enable_thinking":false}}' |
  python3 -c '
import json, sys
answer = json.load(sys.stdin)
print(answer["choices"][0]["message"]["content"][:200])
print("Tokens/s:", round(answer.get("timings", {}).get("predicted_per_second", 0), 1), "(i proven med Docker: 25,7)")'
memory
quit
step "KLART: det fungerar utan Docker"
