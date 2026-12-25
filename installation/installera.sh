#!/usr/bin/env bash
# Installs, repairs or updates MAX Lite. Conversations, memories and documents are never touched.
# From the USB stick, the models and the engine are copied from it and no internet is needed.
#   bash installera.sh
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$HERE/gemensamt.sh"
. "$HERE/sandlada.sh"
. "$HERE/uppdatera.sh"
STICK="$(dirname "$HERE")"
[ -f "$STICK/starta-jetson.sh" ] || STICK=""

unit=""
finish() {
  local status=$?
  if [ -n "$unit" ]; then rm -f -- "$unit"; fi
  update_undo
  exit "$status"
}
trap finish EXIT

[ "$(id -u)" -ne 0 ] || die "Kör utan sudo. Skriptet frågar när det behövs."

step "1 av 5: Kontrollerar din Jetson"
[ "$(uname -m)" = aarch64 ] || die "MAX Lite är byggt för Jetson (aarch64), inte $(uname -m)."
[ -f "${MAX_LITE_TEGRA:-/etc/nv_tegra_release}" ] || die "Hittar inte JetPack på den här datorn."
python3 -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))' 2>/dev/null ||
  die "Python 3.12 behövs. Det följer med JetPack 7."
for tool in curl sha256sum systemctl docker; do
  command -v "$tool" >/dev/null || die "Programmet $tool saknas."
done
docker info >/dev/null 2>&1 ||
  die "Kommer inte åt Docker. Prova: sudo usermod -aG docker $USER   och logga sedan in på nytt."
case "$(docker info --format '{{json .Runtimes}}')" in
  *nvidia*) ;;
  *) die "Docker saknar stöd för grafikkortet (nvidia-container-toolkit)." ;;
esac
memory=$(awk '/MemTotal/ {print int($2 / 1024)}' /proc/meminfo)
[ "$memory" -ge 7000 ] || die "Datorn har $memory MB minne. Det behövs 8 GB."
# From the tests before this product. Their search model had the name that ours has now.
trial=max-lite-modell
[ -z "$(docker ps -q --filter "name=^$trial\$")" ] ||
  die "Provmodellen $trial är igång och minnet räcker inte till båda.
Vänta tills provet är klart, eller stäng den med: docker rm -f $trial"
if [ ! -f "$UNIT" ] && curl -s -m 3 -o /dev/null "http://127.0.0.1:$PORT/"; then
  die "Något annat använder redan port $PORT."
fi

need=1
[ -f "$MODELS/$MODEL" ] || need=$((need + 5))
[ -f "$MODELS/$VISION" ] && [ -f "$MODELS/$SEARCH" ] || need=$((need + 1))
[ -n "$(engine_image)" ] || need=$((need + 12))
mkdir -p "$HOME_DIR" "$MODELS"
mkdir -p -m 700 "$DATA"
free=$(df -Pk "$HOME_DIR" | awk 'NR == 2 {print int($4 / 1048576)}')
[ "$free" -ge "$need" ] || die "Det finns $free GB ledigt men det behövs $need GB."
say "Allt som behövs finns. $memory MB minne, $free GB ledigt."

step "2 av 5: Modellerna"
matches() { echo "$2  $1" | sha256sum -c --status 2>/dev/null; }

# fetch WHAT FILE URL SHA BYTES
fetch() {
  local what=$1 target="$MODELS/$2" url=$3 sha=$4 bytes=$5 part="$MODELS/$2.del" found
  if [ -f "$target" ] && matches "$target" "$sha"; then
    say "$what finns redan och är hel."
    return
  fi
  # On the stick, in the other MAX Lite, or fetched by the tests. Read once: the copy is checked.
  while IFS= read -r found; do
    say "Hittade $what här och kopierar ($((bytes / 1000000)) MB): $(dirname "$found")"
    cp -L -- "$found" "$part"
    if matches "$part" "$sha"; then break; fi
    rm -f -- "$part"
  done < <(find ${STICK:+"$STICK/modeller"} "$HOME/.local/share/$OTHER_ID/modeller" "$HOME/.cache/huggingface" \
    "$HOME/.cache/max-lite" -type f -size "${bytes}c" 2>/dev/null || true)
  if ! { [ -f "$part" ] && matches "$part" "$sha"; }; then
    say "Hämtar $what ($((bytes / 1000000)) MB). Bryts det, kör samma kommando igen så fortsätter den."
    if [ "$(stat -c %s "$part" 2>/dev/null || echo 0)" -ge "$bytes" ]; then rm -f -- "$part"; fi
    curl -fL --retry 5 --retry-delay 3 -C - -o "$part" "$url" || die "Hämtningen misslyckades."
  fi
  if ! matches "$part" "$sha"; then
    rm -f -- "$part"
    die "Filen blev skadad på vägen. Kör samma kommando igen."
  fi
  mv -f -- "$part" "$target"
  say "Klar och kontrollerad: $what."
}
fetch "chattmodellen" "$MODEL" "$MODEL_URL" "$MODEL_SHA" "$MODEL_BYTES"
fetch "bildtillägget" "$VISION" "$VISION_URL" "$VISION_SHA" "$VISION_BYTES"
fetch "sökmodellen" "$SEARCH" "$SEARCH_URL" "$SEARCH_SHA" "$SEARCH_BYTES"
if [ -z "$(engine_image)" ] && [ -f "$STICK/motor/docker/${IMAGE##*:}" ]; then
  say "Lägger in motorn från stickan. Det tar några minuter ..."
  python3 "$HERE/motor.py" "$STICK/motor/docker" "${IMAGE##*:}" "$STICK_IMAGE" | docker load ||
    say "Det gick inte. Hämtar den från internet i stället."
fi
[ -n "$(engine_image)" ] || docker pull "$IMAGE"
engine=$(engine_image)
[ -n "$engine" ] || die "Motorn finns inte i Docker."

step "3 av 5: Programmet"
say "Behöver administratörsrätt för att $NAME ska starta av sig själv."
sudo -v
if [ -n "$STICK" ] && [ ! -f "$DATA/max-lite.db" ] && { [ -f "$STICK/data/max-lite.db" ] || [ -d "$STICK/data.olast" ]; }; then
  read -rp "Vill du ta med samtal, minne och dokument från stickan? (j/N) " answer || answer=""
  case "$answer" in
    [jJ]*)
      if MAX_LITE_DATA="$STICK/data" MAX_LITE_JOURNAL=DELETE PYTHONPATH="$HERE/bibliotek" PYTHONDONTWRITEBYTECODE=1 \
        python3 -m max_lite till-dator "$DATA"; then
        say "Kopierat. Här ligger de utan lösenord. Från och med nu är de två skilda åt."
      else
        die "Samtalen kopierades inte, och inget är installerat. Börja om, eller svara nej på frågan."
      fi ;;
  esac
fi
stop_other
fresh="$HOME_DIR/app.ny"
rm -rf -- "$fresh"
mkdir -p "$fresh"
cp -R "$HERE/bibliotek" "$HERE"/*.sh "$HERE/motor.py" "$HERE/LAS-MIG.txt" "$fresh/"
PYTHONPATH="$fresh/bibliotek" python3 -c 'import max_lite.app' ||
  die "Programmet går inte att starta. Paketet kan vara skadat. Inget har ändrats."
update_begin "$fresh"

unit=$(mktemp)
cat > "$unit" <<UNIT
[Unit]
Description=$NAME
After=network-online.target docker.service
Wants=network-online.target

[Service]
User=$(id -un)
Environment=PYTHONPATH=$APP/bibliotek
Environment=PYTHONDONTWRITEBYTECODE=1
Environment=MAX_LITE_DATA=$DATA
Environment=MAX_LITE_PORT=$PORT
Environment=MAX_LITE_COOKIE=$COOKIE
Environment=MAX_LITE_SANDBOX=$BOX_PATH
Environment=MAX_LITE_LLM_URL=http://127.0.0.1:$MODEL_PORT
Environment=MAX_LITE_SEARCH_URL=http://127.0.0.1:$SEARCH_PORT
ExecStart=/usr/bin/python3 -m max_lite starta
Restart=always
RestartSec=3
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths=$DATA
InaccessiblePaths=-/run/docker.sock
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
UNIT
sudo install -m 644 "$unit" "$UNIT"
sudo ln -sf "$APP/max-lite.sh" "$COMMAND"
chmod +x "$APP/max-lite.sh"

say "Bygger sandlådan för kod och provar att den håller tätt ..."
box_install
box_note=""
if ! bash "$APP/max-lite.sh" sandlada; then
  box_off
  box_note="OBS: Sandlådan klarade inte provet och är avstängd. Allt annat fungerar, men kod kan inte köras."
fi

step "4 av 5: Startar"
# Only 127.0.0.1: the model servers have no login of their own.
serve() {
  local name=$1
  shift
  docker run -d --name "$name" --restart unless-stopped --runtime nvidia --network host \
    --log-opt max-size=10m --log-opt max-file=2 -v "$MODELS:/modeller:ro" \
    "$engine" llama-server --host 127.0.0.1 --parallel 1 --n-gpu-layers 999 --cache-ram 0 "$@" >/dev/null
}
serve "$CONTAINER" -m "/modeller/$MODEL" --mmproj "/modeller/$VISION" --alias chatt \
  --port "$MODEL_PORT" --ctx-size 36864 --jinja --lazy-mode on --load-mode mmap --temp 1.0 --top-p 0.95
serve "$SEARCH_CONTAINER" -m "/modeller/$SEARCH" --alias bge-m3 --port "$SEARCH_PORT" --embeddings \
  --pooling cls --ctx-size 2048 --batch-size 2048 --ubatch-size 2048
sudo systemctl daemon-reload
sudo systemctl enable --quiet "$SERVICE"
sudo systemctl restart "$SERVICE"
wait_for "http://127.0.0.1:$PORT/api/health" 40 ||
  die "Programmet startade inte. Se: $ID logg"
say "Programmet är igång. Väntar på modellerna, det kan ta ett par minuter ..."
wait_for "http://127.0.0.1:$MODEL_PORT/health" 300 ||
  die "Modellen startade inte inom fem minuter. Se: docker logs $CONTAINER"
wait_for "http://127.0.0.1:$SEARCH_PORT/health" 120 ||
  die "Sökmodellen startade inte. Se: docker logs $SEARCH_CONTAINER"
update_done
rm -f -- "$MODELS/$OLD_SEARCH"

step "5 av 5: Klart!"
say "Öppna någon av adresserna på datorn eller mobilen:"
addresses
[ -z "$box_note" ] || say "$box_note"
say ""
bash "$APP/max-lite.sh" kod
[ -z "$STICK" ] || say "Stickan behövs inte längre här. Mata ut den innan du drar ur den."
