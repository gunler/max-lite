#!/usr/bin/env bash
# Installs, repairs or updates MAX Lite 007 on an Arduino UNO Q. Conversations, memories and
# documents are never touched. No models: the app asks which server to use.
#   bash installera.sh
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$HERE/gemensamt.sh"
. "$HERE/sandlada.sh"
. "$HERE/uppdatera.sh"
. "$HERE/ansikte.sh"

unit=""
finish() {
  local status=$?
  if [ -n "$unit" ]; then rm -f -- "$unit"; fi
  update_undo
  exit "$status"
}
trap finish EXIT

[ "$(id -u)" -ne 0 ] || die "Kör utan sudo. Skriptet frågar när det behövs."

step "1 av 4: Kontrollerar ditt UNO Q"
[ "$(uname -m)" = aarch64 ] || die "Paketet är byggt för Arduino UNO Q (aarch64), inte $(uname -m)."
# The libraries in the package are built for exactly this one.
python3 -c 'import sys; sys.exit(sys.version_info[:2] != (3, 13))' 2>/dev/null ||
  die "Python 3.13 behövs. Det följer med Debian 13 på ditt UNO Q."
for tool in curl systemctl sudo; do
  command -v "$tool" >/dev/null || die "Programmet $tool saknas."
done
if [ ! -f "$UNIT" ] && curl -s -m 3 -o /dev/null "http://127.0.0.1:$PORT/"; then
  die "Något annat använder redan port $PORT."
fi
mkdir -p "$HOME_DIR"
mkdir -p -m 700 "$DATA"
memory=$(awk '/MemAvailable/ {print int($2 / 1024)}' /proc/meminfo)
free=$(df -Pk "$HOME_DIR" | awk 'NR == 2 {print int($4 / 1024)}')
[ "$free" -ge 500 ] || die "Det finns $free MB ledigt på disken men det behövs 500 MB."
say "Allt som behövs finns. $memory MB ledigt minne, $free MB ledig disk."

step "2 av 4: Programmet"
say "Behöver administratörsrätt för att $NAME ska starta av sig själv."
sudo -v
fresh="$HOME_DIR/app.ny"
rm -rf -- "$fresh"
mkdir -p "$fresh"
cp -R "$HERE/bibliotek" "$HERE/ansikte" "$HERE"/*.sh "$HERE/LAS-MIG.txt" "$fresh/"
PYTHONPATH="$fresh/bibliotek" python3 -c 'import max_lite.app' ||
  die "Programmet går inte att starta. Paketet kan vara skadat. Inget har ändrats."
update_begin "$fresh"

# The router leads to the LED matrix, and only this group may use it.
router_group=""
if getent group arduino-router >/dev/null 2>&1; then
  router_group="SupplementaryGroups=arduino-router"
fi
unit=$(mktemp)
cat > "$unit" <<UNIT
[Unit]
Description=$NAME
After=network-online.target
Wants=network-online.target

[Service]
User=$(id -un)
$router_group
Environment=PYTHONPATH=$APP/bibliotek
Environment=PYTHONDONTWRITEBYTECODE=1
Environment=MAX_LITE_DATA=$DATA
Environment=MAX_LITE_PORT=$PORT
Environment=MAX_LITE_COOKIE=$COOKIE
Environment=MAX_LITE_SANDBOX=$BOX_PATH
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

step "3 av 4: Startar"
sudo systemctl daemon-reload
sudo systemctl enable --quiet "$SERVICE"
sudo systemctl restart "$SERVICE"
wait_for "http://127.0.0.1:$PORT/api/health" 40 ||
  die "Programmet startade inte. Se: $ID logg"
update_done

say "Lägger ansiktet på LED-matrisen. Första gången tar det ett par minuter ..."
say "Det ersätter den skiss som ligger på mikrokontrollern."
face_note=""
face_install || face_note="OBS: Ansiktet på LED-matrisen gick inte att lägga in. Allt annat fungerar. Försök igen: $ID ansikte"

step "4 av 4: Klart!"
say "Öppna någon av adresserna på datorn eller mobilen:"
addresses
[ -z "$box_note" ] || say "$box_note"
[ -z "$face_note" ] || say "$face_note"
say ""
bash "$APP/max-lite.sh" kod
say "Sedan frågar appen efter servern med modellen, till exempel Ollama eller LM Studio."
