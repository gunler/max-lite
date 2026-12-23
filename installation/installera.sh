#!/usr/bin/env bash
# Installs, repairs or updates MAX Lite. Conversations, memories and documents are never touched.
#   bash installera.sh
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$HERE/gemensamt.sh"
. "$HERE/sandlada.sh"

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
docker image inspect "$IMAGE" >/dev/null 2>&1 || need=$((need + 12))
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
  # The tests may have fetched the same file already.
  while IFS= read -r found; do
    if matches "$found" "$sha"; then
      say "Hittade $what från proven och kopierar den ..."
      cp -L -- "$found" "$part"
      break
    fi
  done < <(find "$HOME/.cache/huggingface" "$HOME/.cache/max-lite" -type f -size "${bytes}c" 2>/dev/null || true)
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
docker image inspect "$IMAGE" >/dev/null 2>&1 || docker pull "$IMAGE"

step "3 av 5: Programmet"
say "Behöver administratörsrätt för att MAX Lite ska starta av sig själv."
sudo -v
[ ! -f "$UNIT" ] || sudo systemctl stop "$SERVICE"
fresh="$HOME_DIR/app.ny"
rm -rf -- "$fresh"
mkdir -p "$fresh"
cp -R "$HERE/bibliotek" "$HERE/gemensamt.sh" "$HERE/sandlada.sh" "$HERE/max-lite.sh" "$HERE/sticka.sh" \
  "$HERE/starta-jetson.sh" "$HERE/LAS-MIG.txt" "$fresh/"
PYTHONPATH="$fresh/bibliotek" python3 -c 'import max_lite.app' ||
  die "Programmet går inte att starta. Paketet kan vara skadat."
rm -rf -- "$APP"
mv -- "$fresh" "$APP"

unit=$(mktemp)
trap 'rm -f -- "$unit"' EXIT
cat > "$unit" <<UNIT
[Unit]
Description=MAX Lite
After=network-online.target docker.service
Wants=network-online.target

[Service]
User=$(id -un)
Environment=PYTHONPATH=$APP/bibliotek
Environment=PYTHONDONTWRITEBYTECODE=1
Environment=MAX_LITE_DATA=$DATA
Environment=MAX_LITE_PORT=$PORT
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
for name in "$CONTAINER" "$SEARCH_CONTAINER"; do
  if has_container "$name"; then docker rm -f "$name" >/dev/null; fi
done
# Only 127.0.0.1: the model servers have no login of their own.
serve() {
  local name=$1
  shift
  docker run -d --name "$name" --restart unless-stopped --runtime nvidia --network host \
    --log-opt max-size=10m --log-opt max-file=2 -v "$MODELS:/modeller:ro" \
    "$IMAGE" llama-server --host 127.0.0.1 --parallel 1 --n-gpu-layers 999 --cache-ram 0 "$@" >/dev/null
}
serve "$CONTAINER" -m "/modeller/$MODEL" --mmproj "/modeller/$VISION" --alias chatt \
  --port "$MODEL_PORT" --ctx-size 36864 --jinja --lazy-mode on --load-mode mmap --temp 1.0 --top-p 0.95
serve "$SEARCH_CONTAINER" -m "/modeller/$SEARCH" --alias bge-m3 --port "$SEARCH_PORT" --embeddings \
  --pooling cls --ctx-size 2048 --batch-size 2048 --ubatch-size 2048
sudo systemctl daemon-reload
sudo systemctl enable --quiet "$SERVICE"
sudo systemctl restart "$SERVICE"
wait_for "http://127.0.0.1:$PORT/api/health" 40 ||
  die "Programmet startade inte. Se: max-lite logg"
say "Programmet är igång. Väntar på modellerna, det kan ta ett par minuter ..."
wait_for "http://127.0.0.1:$MODEL_PORT/health" 300 ||
  die "Modellen startade inte inom fem minuter. Se: docker logs $CONTAINER"
wait_for "http://127.0.0.1:$SEARCH_PORT/health" 120 ||
  die "Sökmodellen startade inte. Se: docker logs $SEARCH_CONTAINER"
rm -f -- "$MODELS/$OLD_SEARCH"

step "5 av 5: Klart!"
say "Öppna någon av adresserna på datorn eller mobilen:"
addresses
[ -z "$box_note" ] || say "$box_note"
say ""
bash "$APP/max-lite.sh" kod
