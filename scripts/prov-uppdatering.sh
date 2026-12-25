#!/usr/bin/env bash
# Tries installera.sh with stand-ins for Docker, systemd, sudo and the network, in a
# temporary home. Nothing on the computer is touched, so it runs anywhere there is bash.
#   bash scripts/prov-uppdatering.sh
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

. "$REPO/installation/gemensamt.sh"
export STICK_IMAGE ID OTHER_ID PORT MODEL_PORT SEARCH_PORT
ALL=$(mktemp -d)
trap 'rm -rf -- "$ALL"' EXIT
export PATH="$ALL/bin:$PATH"
mkdir "$ALL/bin"

stub() { { echo '#!/usr/bin/env bash'; cat; } > "$ALL/bin/$1"; chmod +x "$ALL/bin/$1"; }
stub uname <<< 'echo aarch64'
stub sudo <<< '[ "$1" = -v ] || "$@"'
stub id <<< 'case "${1:-}" in -u) echo 1000 ;; -un) echo max ;; esac'
stub sleep <<< 'exec /usr/bin/sleep 0.1'
stub hostname <<< 'echo jetson'
stub awk <<< 'case "$*" in *MemTotal*) echo 8000 ;; *) exec /usr/bin/awk "$@" ;; esac'
stub journalctl <<< 'echo "programmets logg"'
stub python3 <<'STUB'
case "$*" in
  *"import max_lite.app"*) [ ! -f "$PYTHONPATH/trasigt-paket" ] ;;
  *kod) echo "Engångskod: ABCD-EFGH" ;;
  *till-dator*) [ ! -f "$T/fel-losenord" ] && cp "$MAX_LITE_DATA/max-lite.db" "${!#}/" ;;
  *motor.py*) echo "motorn: $*" ;;
  *"max_lite version") echo 1 ;;
esac
STUB
# A service is on, off or enabled as a file says.
stub systemctl <<'STUB'
[ "${1:-}" != is-enabled ] || { [ -f "$T/state/enabled-${!#}" ]; exit; }
[ "${1:-}" != is-active ] || { [ -f "$T/state/on-${!#}" ]; exit; }
[ "${1:-}" != daemon-reload ] || exit 0
name=${!#}; on="$T/state/on-$name" enabled="$T/state/enabled-$name"
case "$1" in
  start | restart) touch "$on" ;;
  stop) rm -f "$on" ;;
  enable) touch "$enabled"; case "$*" in *--now*) touch "$on" ;; esac ;;
  disable) rm -f "$enabled"; case "$*" in *--now*) rm -f "$on" ;; esac ;;
esac
STUB
# A container is a file: running or exited, and which version made it.
stub docker <<'STUB'
box="$T/docker"
case "$1" in
  info) echo '{"nvidia":{}}' ;;
  ps) name=${!#}; name=${name#name=^}; name=${name%\$}
    [ ! -f "$box/$name" ] || { [ "$2" = -q ] && ! grep -q running "$box/$name"; } || echo "id-$name" ;;
  image) [ ! -f "$T/utan-motor" ] || grep -qxF -- "$3" "$T/utan-motor" ;;
  load) cat > "$T/laddat"; grep -q '^motorn: ' "$T/laddat" && [ ! -f "$T/load-fel" ] && echo "$STICK_IMAGE" >> "$T/utan-motor" ;;
  pull) echo "$2" >> "$T/utan-motor"; touch "$T/hamtat" ;;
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
case "${!#}" in
  *:$PORT/*) [ -f "$T/state/on-$ID.service" ] && [ ! -f "$app/programmet-tiger" ] ;;
  *:$MODEL_PORT/*)
    if [ -f "$app/avbryt" ]; then kill "-$(cat "$app/avbryt")" "$PPID"; /usr/bin/sleep 0.3; exit 1; fi
    grep -q running "$T/docker/$ID-chatt" && [ ! -f "$app/modellen-tiger" ] ;;
  *:$SEARCH_PORT/*) grep -q running "$T/docker/$ID-sok" ;;
  *) exit 1 ;;
esac
STUB

# package VERSION [FAULT [CONTENT]]
package() {
  local to="$T/paket-$1"
  rm -rf "$to"
  mkdir -p "$to/bibliotek"
  cp "$REPO"/installation/*.sh "$REPO"/installation/*.txt "$REPO"/installation/*.py "$to/"
  sed -i -E "s/^((MODEL|VISION|SEARCH)_SHA)=.*/\1=$(printf x | sha256sum | cut -c1-64)/" "$to/gemensamt.sh" "$to/variant.sh"
  sed -i -E 's/(health" )(40|300|120) /\12 /' "$to/installera.sh" "$to/uppdatera.sh"
  sed -i -E 's/(health" )40;/\12;/' "$to/uppdatera.sh"
  echo "$1" > "$to/bibliotek/version"
  [ -z "${2:-}" ] || echo "${3:-}" > "$to/bibliotek/$2"
}

# A computer with version 1 running
fresh() {
  export HOME="$T/hem"
  rm -rf "$HOME" "$T/state" "$T/docker" "$T/units"
  M="$HOME/.local/share/$ID"
  mkdir -p "$M/modeller" "$M/data" "$T/state" "$T/docker" "$T/units"
  touch "$MAX_LITE_TEGRA"
  echo samtal > "$M/data/max-lite.db"
  (. "$REPO/installation/gemensamt.sh"; for f in "$MODEL" "$VISION" "$SEARCH"; do printf x > "$MODELS/$f"; done)
  package 1
  install 1
}

install() { bash "$T/paket-$1/installera.sh" > "$T/ut.txt" 2>&1; status=$?; }

# is WHAT EXPECTED ACTUAL
is() { [ "$2" = "$3" ] || { bad=1; printf '  FEL %s: väntade "%s", fick "%s"\n' "$1" "$2" "$3"; }; }

# runs VERSION on|off: that version is all there is
runs() {
  is program "$1" "$(cat "$M/app/bibliotek/version")"
  local want=running
  [ "$2" = on ] || want=exited
  is chatt "$want $1" "$(cat "$T/docker/$ID-chatt")"
  is sök "$want $1" "$(cat "$T/docker/$ID-sok")"
  is containrar 2 "$(ls "$T/docker" | grep -cE "^$ID-(chatt|sok)")"
  is tjänst "$2" "$([ -f "$T/state/on-$ID.service" ] && echo on || echo off)"
  is autostart "$2" "$([ -f "$T/state/enabled-$ID.service" ] && echo on || echo off)"
  is sandlåda "$2" "$([ -f "$T/state/on-$ID-kod.socket" ] && echo on || echo off)"
  is data samtal "$(cat "$M/data/max-lite.db")"
  is mappar "app data modeller" "$(cd "$M" && ls -d app* data modeller | grep -v app.ny | xargs)"
}

# try WHAT: runs the case on standard input, at the same time as the others
count=0
try() {
  count=$((count + 1))
  local code
  code=$(cat)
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
fresh; echo gammal >> "$MAX_LITE_UNIT"; package 2 "$fault"; install 2
is slut 1 "$status"; runs 1 on
is enhetsfil gammal "$(tail -1 "$MAX_LITE_UNIT")"
is logg 2 "$(grep -c "containerns logg" "$M/misslyckad-uppdatering.txt")"
package 3; install 3; is slut 0 "$status"; runs 3 on
is "gammal logg" "" "$(ls "$M" | grep misslyckad)"
CASE
done

try "Avstängd före: fortfarande avstängd efter ett fel" <<'CASE'
fresh; docker stop $ID-chatt; docker stop $ID-sok; rm "$T"/state/*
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

# A stick with version 2, on a computer that has the other MAX Lite running. The answers
# are what is typed.
stick() {
  package 2
  T_STICK="$T/USB sticka/$FOLDER"
  mkdir -p "$T_STICK/modeller" "$T_STICK/motor/docker" "$T_STICK/data"
  mv "$T/paket-2" "$T_STICK/program"
  sed 's|/etc/nv_tegra_release|"$MAX_LITE_TEGRA"|' "$T_STICK/program/starta-jetson.sh" > "$T_STICK/starta-jetson.sh"
  (. "$REPO/installation/gemensamt.sh"; touch "$T_STICK/motor/docker/${IMAGE##*:}"
    for f in "$MODEL" "$VISION" "$SEARCH"; do printf x > "$T_STICK/modeller/$f"; done)
  # Models here are one byte.
  sed -i -E "s/^((MODEL|VISION|SEARCH)_BYTES)=.*/\1=1/" "$T_STICK/program/gemensamt.sh" "$T_STICK/program/variant.sh"
  echo stickans > "$T_STICK/data/max-lite.db"
  touch "$T/utan-motor"
}
other() {
  local x
  for x in chatt sok; do echo "running 9" > "$T/docker/$OTHER_ID-$x"; done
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
is chatt "running 2" "$(cat "$T/docker/$ID-chatt")"
is "inget hämtat" "" "$(ls "$T" | grep hamtat)"
is motor 1 "$(wc -l < "$T/utan-motor" | tr -d ' ')"
is kakan 1 "$(grep -c "MAX_LITE_COOKIE=${ID//-/_}\$" "$MAX_LITE_UNIT")"
other_is exited
CASE

try "Från stickan: börjar tom, och motorn hämtas om den på stickan är skadad" <<'CASE'
empty; stick; touch "$T/load-fel"; printf '2\nn\n' > "$T/svar"; from_stick < "$T/svar"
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

wait
for n in $(seq "$count"); do cat "$ALL/$n.txt"; done
[ ! -f "$ALL/fel" ] || exit 1
echo "Allt stämmer."
