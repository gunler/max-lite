#!/usr/bin/env bash
# Runs MAX Lite from the USB stick on a Jetson. Nothing is installed: it runs as long as
# this window is open, and everything it saves is on the stick.
#   bash starta-jetson.sh [--utan-kod] [--byt-losenord]
set -euo pipefail
STICK="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$STICK/program/gemensamt.sh"
APP="$STICK/program"
DATA="$STICK/data"
MODELS="$STICK/modeller"
ENGINE="$STICK/motor/jetson"
LOGS="$STICK/loggar"
. "$APP/sandlada.sh"
cd /
# Other addresses than an installation and the ordinary MAX Lite on the same stick (8080, 8100,
# 8101), so the browser keeps them apart. Only one at a time has room in the memory.
others=("$PORT" "$MODEL_PORT" "$SEARCH_PORT")
PORT=8087 MODEL_PORT=8107 SEARCH_PORT=8108

[ "$(id -u)" -ne 0 ] || die "Kör utan sudo."
[ "$(uname -m)" = aarch64 ] && [ -f /etc/nv_tegra_release ] || die "Det här startar bara på en Jetson."
python3 -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))' 2>/dev/null ||
  die "Python 3.12 behövs. Det följer med JetPack 7."
taken() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }
for port in "${others[@]}"; do
  if taken "$port"; then
    die "En annan MAX Lite är igång (port $port), och båda får inte plats i minnet.
Är den installerad, kör: max-lite stoppa   Körs den från stickan, tryck Ctrl+C i dess fönster."
  fi
done
for port in "$PORT" "$MODEL_PORT" "$SEARCH_PORT"; do
  if taken "$port"; then
    die "Port $port används redan. Är MAX Lite 007 redan igång?"
  fi
done
free=$(awk '/MemAvailable/ {print int($2 / 1024)}' /proc/meminfo)
[ "$free" -ge 4500 ] || die "Bara $free MB ledigt minne. Stäng andra program och försök igen."
[ -x "$ENGINE/llama-server" ] ||
  die "Programmet på stickan får inte köras. Montera stickan utan noexec."
mkdir -p "$DATA" "$LOGS"
touch "$DATA/.prov" 2>/dev/null || die "Stickan går inte att skriva på."
rm -f -- "$DATA/.prov"

pids=()
box=""
finish() {
  trap '' INT TERM HUP
  say "" ; say "Stänger ..."
  if [ ${#pids[@]} -gt 0 ]; then
    kill "${pids[@]}" 2>/dev/null || true
    for _ in $(seq 20); do
      kill -0 "${pids[@]}" 2>/dev/null || break  # false only when none is left
      sleep 0.5
    done
    kill -9 "${pids[@]}" 2>/dev/null || true
  fi
  [ -z "$box" ] || box_stick_off || true
  sync
  say "Stoppat. Mata ut stickan innan du drar ur den."
}
trap finish EXIT
trap 'exit 130' INT TERM HUP

export MAX_LITE_DATA="$DATA" MAX_LITE_PORT="$PORT" MAX_LITE_JOURNAL=DELETE MAX_LITE_COOKIE=max_lite_007_sticka
export MAX_LITE_SANDBOX="$BOX_STICK_PATH" MAX_LITE_LLM_URL="http://127.0.0.1:$MODEL_PORT"
export MAX_LITE_SEARCH_URL="http://127.0.0.1:$SEARCH_PORT"
export PYTHONPATH="$APP/bibliotek" PYTHONDONTWRITEBYTECODE=1

# Opens the data, or offers a password when there is none. The key is never saved anywhere.
case " $* " in
  *" --byt-losenord "*) python3 -m max_lite byt-las || die "Lösenordet är inte bytt." ;;
esac
key=$(python3 -m max_lite las) || die "Stickan är inte upplåst."

if [[ " $* " != *" --utan-kod "* ]]; then
  read -rp "Vill du kunna köra kod? Det kräver administratörslösenordet. (j/N) " answer || answer=""
  case "$answer" in
    [jJ]*)
      box=yes
      if ! { box_stick_on && python3 -m max_lite prova-sandlada; }; then
        box_stick_off || true
        box=""
        say "Sandlådan klarade inte provet, så kod går inte att köra. Allt annat fungerar."
      fi ;;
  esac
fi

# Only 127.0.0.1: the model servers have no login of their own.
serve() {
  local name=$1
  shift
  LD_LIBRARY_PATH="$ENGINE" "$ENGINE/llama-server" --host 127.0.0.1 --parallel 1 --n-gpu-layers 999 \
    --cache-ram 0 "$@" > "$LOGS/$name.txt" 2>&1 &
  pids+=($!)
}
say "Läser modellerna från stickan. Första gången tar det längst ..."
begun=$SECONDS
serve sok -m "$MODELS/$SEARCH" --alias bge-m3 --port "$SEARCH_PORT" --embeddings \
  --pooling cls --ctx-size 2048 --batch-size 2048 --ubatch-size 2048
serve chatt -m "$MODELS/$MODEL" --mmproj "$MODELS/$VISION" --alias chatt \
  --port "$MODEL_PORT" --ctx-size 36864 --jinja --lazy-mode on --load-mode mmap --temp 1.0 --top-p 0.95
# Not through a function: then its number would be that of a shell, and the app would live on.
python3 -m max_lite starta <<< "$key" > "$LOGS/max-lite.txt" 2>&1 &
pids+=($!)

alive() {
  local pid
  for pid in "${pids[@]}"; do kill -0 "$pid" 2>/dev/null || return 1; done
}
ready() { curl -fsS -m 3 -o /dev/null "$1" 2>/dev/null; }
for url in "http://127.0.0.1:$PORT/api/health" "http://127.0.0.1:$SEARCH_PORT/health" "http://127.0.0.1:$MODEL_PORT/health"; do
  until ready "$url"; do
    alive || die "Något stannade under starten. Se filerna i $LOGS"
    [ $((SECONDS - begun)) -lt 900 ] || die "Det tog för lång tid. Se filerna i $LOGS"
    sleep 1
  done
done

say "" ; say "MAX Lite 007 är igång från stickan ($((SECONDS - begun)) s). Öppna någon av adresserna:"
addresses
say ""
python3 -m max_lite kod <<< "$key"
unset key
say "" ; say "Låt fönstret vara öppet. Tryck Ctrl+C för att stoppa."
wait -n "${pids[@]}" || true
die "Något stannade. Se filerna i $LOGS"
