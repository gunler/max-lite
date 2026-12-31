#!/usr/bin/env bash
# Tries installera.sh with stand-ins for systemd, Docker, sudo and the network, in a
# temporary home. Nothing on the computer is touched, so it runs anywhere there is bash.
#   bash scripts/prov-uppdatering.sh [ONLY CASES WITH THIS IN THEIR NAME]
set -uo pipefail
ONLY="${1:-}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

. "$REPO/installation/gemensamt.sh"
export ID OTHER_ID PORT MODEL_PORT SEARCH_PORT ENGINE_VERSION
# The last version with the engine in Docker, as it was. Its engine goes by another name there.
LAST_DOCKER="v1.3.1${ID#max-lite}"  # v1.3.1-007 on that branch
git -C "$REPO" cat-file -e "$LAST_DOCKER^{commit}" 2>/dev/null || { echo "Taggen $LAST_DOCKER saknas: git fetch --tags"; exit 1; }
ALL=$(mktemp -d)
trap 'rm -rf -- "$ALL"' EXIT
export PATH="$ALL/bin:$PATH"
mkdir "$ALL/bin"

stub() { { echo '#!/usr/bin/env bash'; cat; } > "$ALL/bin/$1"; chmod +x "$ALL/bin/$1"; }
stub uname <<< 'echo aarch64'
stub sudo <<< '[ "$1" = -v ] || "$@"'
stub id <<< 'case "${1:-}" in -u) echo 1000 ;; -un) echo max ;; esac'
stub sleep <<< 'exec /usr/bin/sleep 0.1'
stub userdel <<< 'true'
stub hostname <<< 'echo jetson'
stub awk <<< 'case "$*" in *MemTotal*) echo 8000 ;; *) exec /usr/bin/awk "$@" ;; esac'
stub journalctl <<< 'echo "logg för $2"'
stub python3 <<'STUB'
case "$*" in
  *"import max_lite.app"*) [ ! -f "$PYTHONPATH/trasigt-paket" ] ;;
  *kod) echo "Engångskod: ABCD-EFGH" ;;
  *till-dator*) [ ! -f "$T/fel-losenord" ] && cp "$MAX_LITE_DATA/max-lite.db" "${!#}/" ;;
  *motor.py*)  # LIST TARGET [SOURCES]: a source is whole unless the test says so
    target=$3
    [ $# -gt 3 ] || { [ -x "$target/llama-server" ]; exit; }
    case "$4" in *.tar.gz) ;; *) [ ! -f "$T/trasig-motor" ] || exit 1 ;; esac
    mkdir -p "$target"
    printf '#!/usr/bin/env bash\n[ -f "$T/inget-grafikkort" ] || echo "  CUDA0: Orin"\n' > "$target/llama-server"
    chmod +x "$target/llama-server"
    echo "$4" > "$T/motorn-kom-fran" ;;
  *"max_lite version") echo 1 ;;
esac
STUB
# A service is on or enabled as a file says. The one that starts takes those it wants with it,
# and the one that stops those that are part of it, as the unit files say.
stub systemctl <<'STUB'
state="$T/state"
full() { case "$1" in *.*) echo "$1" ;; *) echo "$1.service" ;; esac; }
start() {
  local x
  echo "running $(cat "$HOME/.local/share/$ID/app/bibliotek/version")" > "$state/on-$1"
  for x in $(sed -n 's/^Wants=//p' "$T/units/$1" 2>/dev/null); do
    if [ -f "$T/units/$x" ]; then start "$x"; fi
  done
}
stop() {
  local x
  rm -f "$state/on-$1"
  for x in $(grep -lx "PartOf=$1" "$T"/units/* 2>/dev/null); do stop "$(basename "$x")"; done
}
name=$(full "${!#}")
case "$1" in
  is-enabled) [ -f "$state/enabled-$name" ] ;;
  is-active) [ -f "$state/on-$name" ] ;;
  start) start "$name" ;;
  restart) stop "$name"; start "$name" ;;
  stop) stop "$name" ;;
  enable) touch "$state/enabled-$name"; case "$*" in *--now*) start "$name" ;; esac ;;
  disable) rm -f "$state/enabled-$name"; case "$*" in *--now*) stop "$name" ;; esac ;;
esac
STUB
# A container is a file: running or exited, and which version made it. Only 1.3.1 or older makes one.
stub docker <<'STUB'
box="$T/docker"
case "$1" in
  info) echo '{"nvidia":{}}' ;;
  ps) name=${!#}; name=${name#name=^}; name=${name%\$}
    [ ! -f "$box/$name" ] || { [ "$2" = -q ] && ! grep -q running "$box/$name"; } || echo "id-$name" ;;
  image) [ "$2" = inspect ] || { [ -z "$(ls "$box")" ] && touch "$T/bilden-borta"; } ;;
  rm) rm "$box/$3" ;;
  stop) sed -i 's/running/exited/' "$box/$2" ;;
  start) shift; for name; do sed -i 's/exited/running/' "$box/$name" || exit 1; done ;;
  rename) [ ! -f "$box/$3" ] && mv "$box/$2" "$box/$3" ;;
  run) [ ! -f "$box/$4" ] && echo "running $(cat "$HOME/.local/share/$ID/app/bibliotek/version")" > "$box/$4" ;;
  logs) echo "containerns logg" ;;
esac
STUB
# Answers when what it asks for runs, and that version is not told to fail.
stub curl <<'STUB'
app="$HOME/.local/share/$ID/app/bibliotek"
on() { [ -f "$T/state/on-$ID-$1.service" ] || grep -qs running "$T/docker/$ID-$1"; }
case "${!#}" in
  *.tar.gz) while [ "$1" != -o ]; do shift; done; printf xy > "$2"; touch "$T/hamtat" ;;
  *:$PORT/*) [ -f "$T/state/on-$ID.service" ] && [ ! -f "$app/programmet-tiger" ] ;;
  *:$MODEL_PORT/*)
    if [ -f "$app/avbryt" ]; then kill "-$(cat "$app/avbryt")" "$PPID"; /usr/bin/sleep 0.3; exit 1; fi
    on chatt && [ ! -f "$app/modellen-tiger" ] ;;
  *:$SEARCH_PORT/*) on sok ;;
  *) exit 1 ;;
esac
STUB

# package VERSION [FAULT [CONTENT]]
package() {
  mkdir -p "$T/paket-$1"
  cp "$REPO"/installation/*.sh "$REPO"/installation/*.txt "$REPO"/installation/*.py "$T/paket-$1/"
  sed -i -E "/^arkiv/s/[0-9a-f]{64}\|[0-9]+$/$(printf xy | sha256sum | cut -c1-64)|2/" "$T/paket-$1/motor.txt"
  prepare "$@"
}
# The same, but the real 1.3.1
old_package() {
  mkdir -p "$T/paket-$1"
  git -C "$REPO" archive "$LAST_DOCKER" installation | tar -x -C "$T/paket-$1" --strip-components=1
  prepare "$@"
}
prepare() {
  local to="$T/paket-$1"
  rm -rf "$to/bibliotek"
  mkdir "$to/bibliotek"
  sed -i -E "s/^((MODEL|VISION|SEARCH)_SHA)=.*/\1=$(printf x | sha256sum | cut -c1-64)/" "$to/gemensamt.sh" "$to/variant.sh"
  sed -i -E 's/(health" )(40|300|120) /\12 /' "$to/installera.sh" "$to/uppdatera.sh"
  sed -i -E 's/(health" )40;/\12;/' "$to/uppdatera.sh"
  echo "$1" > "$to/bibliotek/version"
  [ -z "${2:-}" ] || echo "${3:-}" > "$to/bibliotek/$2"
}

# A computer with version 1 running. With "docker", that is 1.3.1.
fresh() {
  export HOME="$T/hem"
  rm -rf "$HOME" "$T/state" "$T/docker" "$T/units"
  M="$HOME/.local/share/$ID"
  mkdir -p "$M/modeller" "$M/data" "$T/state" "$T/docker" "$T/units"
  touch "$MAX_LITE_TEGRA"
  echo samtal > "$M/data/max-lite.db"
  (. "$REPO/installation/gemensamt.sh"; for f in "$MODEL" "$VISION" "$SEARCH"; do printf x > "$MODELS/$f"; done)
  if [ "${1:-}" = docker ]; then
    old_package 1
    install 1
    is "gamla installationen" "running 1" "$(cat "$T/docker/$ID-chatt")"
  else
    package 1
    install 1
  fi
}

install() { bash "$T/paket-$1/installera.sh" > "$T/ut.txt" 2>&1; status=$?; }

# is WHAT EXPECTED ACTUAL
is() { [ "$2" = "$3" ] || { bad=1; printf '  FEL %s: väntade "%s", fick "%s"\n' "$1" "$2" "$3"; }; }

# runs VERSION on|off: that version is all there is
runs() {
  is program "$1" "$(cat "$M/app/bibliotek/version")"
  local want="" name
  [ "$2" = off ] || want="running $1"
  for name in chatt sok; do is "$name" "$want" "$(cat "$T/state/on-$ID-$name.service")"; done
  is containrar "" "$(ls "$T/docker" | grep "^$ID-[cs]")"
  is motorn "$ENGINE_VERSION" "$(ls "$M/motor")"
  around "$1" "$2"
}
# runs_docker VERSION on|off: the same, for 1.3.1
runs_docker() {
  is program "$1" "$(cat "$M/app/bibliotek/version")"
  local want=running name
  [ "$2" = on ] || want=exited
  for name in chatt sok; do
    is "$name" "$want $1" "$(cat "$T/docker/$ID-$name")"
    is "tjänsten $name" "" "$(ls "$T/units" "$T/state" | grep "$ID-$name")"
  done
  is containrar 2 "$(ls "$T/docker" | grep -c "^$ID-[cs]")"
  is "bilden kvar" "" "$(ls "$T" | grep bilden-borta)"
  around "$1" "$2"
}
around() {
  is tjänst "$2" "$([ -f "$T/state/on-$ID.service" ] && echo on || echo off)"
  is autostart "$2" "$([ -f "$T/state/enabled-$ID.service" ] && echo on || echo off)"
  is sandlåda "$2" "$([ -f "$T/state/on-$ID-kod.socket" ] && echo on || echo off)"
  is data samtal "$(cat "$M/data/max-lite.db")"
  is mappar "app data modeller" "$(cd "$M" && ls -d app* data modeller | grep -v app.ny | xargs)"
}

# try WHAT: runs the case on standard input, at the same time as the others
count=0
try() {
  local code
  code=$(cat)
  case "$1" in *"$ONLY"*) count=$((count + 1)) ;; *) return ;; esac
  (
    export T="$ALL/$count"
    export MAX_LITE_TEGRA="$T/tegra" MAX_LITE_UNIT="$T/units/$ID.service"
    export MAX_LITE_UNITS="$T/units" MAX_LITE_COMMAND="$T/kommando"
    mkdir "$T"
    bad=0
    printf '%s\n' "- $1"
    eval "$code"
    [ "$bad" = 0 ] || { echo "  Sista utskriften:"; tail -20 "$T/ut.txt"; touch "$ALL/fel"; }
  ) > "$ALL/$count.txt" 2>/dev/null &
}

try "Första installationen" <<'CASE'
fresh; is slut 0 "$status"; runs 1 on
CASE

try "Uppdatering som lyckas" <<'CASE'
fresh; package 2; install 2; is slut 0 "$status"; runs 2 on
CASE

try "Paketet är trasigt: inget stoppas" <<'CASE'
fresh; package 2 trasigt-paket; before=$(ls -l --time-style=full-iso "$T/state")
install 2; is slut 1 "$status"; runs 1 on
is orörd "$before" "$(ls -l --time-style=full-iso "$T/state")"
CASE

for fault in programmet-tiger modellen-tiger; do
  try "Går tillbaka: $fault" <<'CASE'
fresh; echo "# gammal" >> "$MAX_LITE_UNIT"; echo "# gammal" >> "$T/units/$ID-chatt.service"; package 2 "$fault"; install 2
is slut 1 "$status"; runs 1 on
is enhetsfil "# gammal" "$(tail -1 "$MAX_LITE_UNIT")"
is "modellens enhetsfil" "# gammal" "$(tail -1 "$T/units/$ID-chatt.service")"
is logg 2 "$(grep -cE "logg för $ID-(chatt|sok)" "$M/misslyckad-uppdatering.txt")"
package 3; install 3; is slut 0 "$status"; runs 3 on
is "gammal logg" "" "$(ls "$M" | grep misslyckad)"
CASE
done

try "Avstängd före: fortfarande avstängd efter ett fel" <<'CASE'
fresh; rm "$T"/state/*
package 2 modellen-tiger; install 2; is slut 1 "$status"; runs 1 off
CASE

for signal in INT TERM HUP; do
  try "Avbryts med $signal" <<'CASE'
fresh; package 2 avbryt "$signal"; install 2; runs 1 on
CASE
done

try "Strömmen går, och nästa uppdatering lyckas" <<'CASE'
fresh; package 2 avbryt KILL; install 2
is reserv 1 "$(cat "$M/app.gammal/bibliotek/version")"
package 3; install 3; is slut 0 "$status"; runs 3 on
CASE

try "Strömmen går, och nästa uppdatering misslyckas" <<'CASE'
fresh; package 2 avbryt KILL; install 2
package 3 modellen-tiger; install 3; is slut 1 "$status"; runs 1 on
CASE

try "Från 1.3.1 med Docker: lyckas, och Docker-delarna är borta" <<'CASE'
fresh docker; package 2; install 2; is slut 0 "$status"; runs 2 on
is "bilden borta" bilden-borta "$(ls "$T" | grep bilden-borta)"
package 3; install 3; is slut 0 "$status"; runs 3 on
CASE

for fault in programmet-tiger modellen-tiger; do
  try "Från 1.3.1 med Docker, går tillbaka: $fault" <<'CASE'
fresh docker; package 2 "$fault"; install 2; is slut 1 "$status"; runs_docker 1 on
package 3; install 3; is slut 0 "$status"; runs 3 on
CASE
done

try "Från 1.3.1 med Docker, avstängd: fortfarande avstängd efter ett fel" <<'CASE'
fresh docker; docker stop $ID-chatt; docker stop $ID-sok; rm "$T"/state/*
package 2 modellen-tiger; install 2; is slut 1 "$status"; runs_docker 1 off
CASE

try "Från 1.3.1 med Docker: strömmen går, och nästa misslyckas" <<'CASE'
fresh docker; package 2 avbryt KILL; install 2
package 3 modellen-tiger; install 3; is slut 1 "$status"; runs_docker 1 on
CASE

try "1.3.1 bröts mitt i sin egen uppdatering" <<'CASE'
fresh docker; old_package 2 avbryt KILL; install 2
package 3 modellen-tiger; install 3; is slut 1 "$status"; runs_docker 1 on
package 4; install 4; is slut 0 "$status"; runs 4 on
CASE

try "Grafikkortet hittas inte: inget stoppas" <<'CASE'
fresh docker; touch "$T/inget-grafikkort"; package 2; install 2; is slut 1 "$status"; runs_docker 1 on
CASE

try "Utan Docker på datorn" <<'CASE'
mkdir "$T/bin"; printf '#!/bin/sh\nexit 127\n' > "$T/bin/docker"; chmod +x "$T/bin/docker"; PATH="$T/bin:$PATH"
fresh; is slut 0 "$status"; runs 1 on; package 2 modellen-tiger; install 2; is slut 1 "$status"; runs 1 on
CASE

try "Avinstallera tar allt utom samtalen" <<'CASE'
fresh; sed -i "s|/var/cache|$T/cache|" "$M/app/max-lite.sh"; mkdir -p "$T/cache/$ID"
echo ja | bash "$M/app/max-lite.sh" avinstallera > "$T/ut.txt" 2>&1
is slut 0 $?; is kvar data "$(ls "$M")"; is enheter "" "$(ls "$T/units" | grep service)"
is igång "" "$(ls "$T/state" | grep on-)"; is cache "" "$(ls "$T/cache")"
CASE

# A stick with version 2, on a computer that has the other MAX Lite running. The answers
# are what is typed.
stick() {
  package 2
  T_STICK="$T/USB sticka/$FOLDER"
  mkdir -p "$T_STICK/modeller" "$T_STICK/motor/jetson" "$T_STICK/data"
  mv "$T/paket-2" "$T_STICK/program"
  sed 's|/etc/nv_tegra_release|"$MAX_LITE_TEGRA"|' "$T_STICK/program/starta-jetson.sh" > "$T_STICK/starta-jetson.sh"
  (. "$REPO/installation/gemensamt.sh"; touch "$T_STICK/motor/jetson/llama-server"
    for f in "$MODEL" "$VISION" "$SEARCH"; do printf x > "$T_STICK/modeller/$f"; done)
  # Models here are one byte.
  sed -i -E "s/^((MODEL|VISION|SEARCH)_BYTES)=.*/\1=1/" "$T_STICK/program/gemensamt.sh" "$T_STICK/program/variant.sh"
  echo stickans > "$T_STICK/data/max-lite.db"
}
other() {
  local x
  # 1.3.1 with Docker, or with "nya" as it is now
  for x in chatt sok; do
    if [ "${1:-}" = nya ]; then
      echo "PartOf=$OTHER_ID.service" > "$T/units/$OTHER_ID-$x.service"; touch "$T/state/on-$OTHER_ID-$x.service"
    else echo "running 9" > "$T/docker/$OTHER_ID-$x"; fi
  done
  touch "$T/state/on-$OTHER_ID.service" "$T/state/enabled-$OTHER_ID.service" "$T/state/on-$OTHER_ID-kod.socket"
}
other_is() {
  is "den andra" "$1" "$(cut -d' ' -f1 "$T/docker/$OTHER_ID-chatt")"
  is "den andras tjänst" "$1" "$([ -f "$T/state/on-$OTHER_ID.service" ] && echo running || echo exited)"
}
empty() {
  export HOME="$T/hem"; M="$HOME/.local/share/$ID"
  mkdir -p "$M/data" "$T/state" "$T/docker" "$T/units"  # mkdir -m does not work in Git Bash
  touch "$MAX_LITE_TEGRA"
}
from_stick() { bash "$T_STICK/starta-jetson.sh" > "$T/ut.txt" 2>&1; status=$?; }

try "Från stickan: installerar utan internet, tar med samtalen, den andra stoppas" <<'CASE'
empty; stick; other; printf '2\nj\n' > "$T/svar"; from_stick < "$T/svar"
is slut 0 "$status"
is program 2 "$(cat "$M/app/bibliotek/version")"
is samtal stickans "$(cat "$M/data/max-lite.db")"
is chatt "running 2" "$(cat "$T/state/on-$ID-chatt.service")"
is "inget hämtat" "" "$(ls "$T" | grep hamtat)"
is motor "$T_STICK/motor/jetson" "$(cat "$T/motorn-kom-fran")"
is kakan 1 "$(grep -c "MAX_LITE_COOKIE=${ID//-/_}\$" "$MAX_LITE_UNIT")"
other_is exited
CASE

try "Från stickan: börjar tom, och motorn hämtas om den på stickan är skadad" <<'CASE'
empty; stick; touch "$T/trasig-motor"; printf '2\nn\n' > "$T/svar"; from_stick < "$T/svar"
is slut 0 "$status"; is samtal "" "$(ls "$M/data")"; is hämtat hamtat "$(ls "$T" | grep hamtat)"
CASE

try "Från stickan: fel lösenord ändrar inget" <<'CASE'
empty; stick; other; touch "$T/fel-losenord"; printf '2\nj\n' > "$T/svar"; from_stick < "$T/svar"
is slut 1 "$status"; is program "" "$(ls "$M" | grep app)"; other_is running
CASE

try "Från stickan: uppdaterar, och samtalen här är orörda" <<'CASE'
fresh; stick; echo 2 > "$T/svar"; from_stick < "$T/svar"; is slut 0 "$status"; runs 2 on
CASE

try "Kommandot starta stoppar den andra, även när den är avstängd före" <<'CASE'
fresh; other; bash "$M/app/max-lite.sh" stoppa; bash "$M/app/max-lite.sh" starta > "$T/ut.txt" 2>&1
is slut 0 $?; runs 1 on; other_is exited
CASE

try "Kommandona stoppa och starta tar modellerna med sig, och den andra stoppas" <<'CASE'
fresh; bash "$M/app/max-lite.sh" stoppa > "$T/ut.txt" 2>&1; is slut 0 $?; runs 1 off
other nya; bash "$M/app/max-lite.sh" starta > "$T/ut.txt" 2>&1; is slut 0 $?; runs 1 on
is "den andra" "" "$(ls "$T/state" | grep -E "^on-$OTHER_ID(\.|-chatt|-sok|-kod)")"
CASE

try "En äldre 007 som startar stoppar även modellerna här" <<'CASE'
fresh; sudo systemctl disable --quiet --now $ID.service; sudo systemctl disable --quiet --now $ID-kod.socket; runs 1 off
CASE

wait
for n in $(seq "$count"); do cat "$ALL/$n.txt"; done
[ ! -f "$ALL/fel" ] || exit 1
echo "Allt stämmer."
