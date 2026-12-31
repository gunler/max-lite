#!/usr/bin/env bash
# Makes or updates a USB stick that runs MAX Lite without installing anything.
# Takes everything from the installation on this Jetson. Never formats, and never touches
# the data that is already on the stick.
#   max-lite sticka [/media/max/STICKAN]
set -euo pipefail
. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/gemensamt.sh"

target="${1:-}"
if [ -z "$target" ]; then
  mapfile -t found < <(lsblk -rno TRAN,NAME | awk '$1 == "usb" {print $2}' | while read -r disk; do
    lsblk -rno MOUNTPOINT "/dev/$disk" | grep -v -e '^$' -e '^/$' -e '^/boot' || true
  done)
  [ ${#found[@]} -gt 0 ] || die "Hittar ingen monterad USB-sticka. Se vilka diskar som finns: lsblk
Montera den med: udisksctl mount -b /dev/sda1   (byt sda1 mot stickans namn)"
  [ ${#found[@]} -eq 1 ] || die "Det finns flera. Ange en: $ID sticka MAPP
$(printf '  %b\n' "${found[@]}")"
  target=$(printf '%b' "${found[0]}")  # lsblk writes a space as \x20
fi
[ -d "$target" ] || die "Mappen finns inte: $target"
target=$(readlink -f "$target")
[ "$(stat -c %d "$target")" != "$(stat -c %d "$HOME_DIR")" ] || die "$target ligger på datorns egen disk, inte på en sticka."
[ -w "$target" ] || die "Det går inte att skriva i $target."
for file in "$MODEL" "$VISION" "$SEARCH"; do
  [ -f "$MODELS/$file" ] || die "Modellen $file saknas. Kör installationen igen."
done
[ -x "$ENGINE/llama-server" ] || die "Motorn saknas. Kör installationen igen."

stick="$target/$FOLDER"  # the other MAX Lite has its own folder beside it
need=7
[ ! -f "$stick/modeller/$MODEL" ] || need=2
free=$(df -Pk "$target" | awk 'NR == 2 {print int($4 / 1048576)}')
[ "$free" -ge "$need" ] || die "Stickan har $free GB ledigt men det behövs $need GB."
case "$(findmnt -no OPTIONS -T "$target")" in
  *noexec*) die "Stickan är monterad med noexec, så program på den går inte att köra." ;;
esac
say "Sticka: $target, $(findmnt -no FSTYPE -T "$target"), $free GB ledigt."
[ "$stick/data" -ef "$DATA" ] && die "Det där är installationens egen data."
read -rp "Lägg $NAME i $stick? Annat på stickan rörs inte. (j/N) " answer
case "$answer" in [jJ]*) ;; *) die "Inget har ändrats." ;; esac
mkdir -p "$stick/modeller" "$stick/motor"

step "1 av 4: Modellerna"
# Read from the stick itself, not from what the computer remembers of the copy.
sum() {
  local how=iflag=direct
  dd if="$1" of=/dev/null bs=4M count=1 "$how" status=none 2>/dev/null || how=iflag=fullblock
  dd if="$1" bs=4M "$how" status=none | sha256sum | cut -d' ' -f1
}
put() {
  local file=$1 sha=$2 bytes=$3 to="$stick/modeller/$1"
  if [ "$(stat -c %s "$to" 2>/dev/null || echo 0)" = "$bytes" ] && [ "$(sum "$to")" = "$sha" ]; then
    say "$file finns redan och är hel."
    return
  fi
  say "Kopierar $file ($((bytes / 1000000)) MB) ..."
  local begun=$SECONDS
  cp -- "$MODELS/$file" "$to.del"
  sync "$to.del"
  say "  $((bytes / 1000000 / (SECONDS - begun + 1))) MB/s. Kontrollerar ..."
  begun=$SECONDS
  [ "$(sum "$to.del")" = "$sha" ] || die "Filen blev skadad på stickan. Prova igen, eller en annan sticka."
  say "  Hel. Stickan läser $((bytes / 1000000 / (SECONDS - begun + 1))) MB/s."
  mv -f -- "$to.del" "$to"
}
put "$SEARCH" "$SEARCH_SHA" "$SEARCH_BYTES"
put "$VISION" "$VISION_SHA" "$VISION_BYTES"
put "$MODEL" "$MODEL_SHA" "$MODEL_BYTES"

step "2 av 4: Motorn"
if python3 "$APP/motor.py" "$APP/motor.txt" "$stick/motor/jetson" 2>/dev/null; then
  say "Finns redan och är hel."
else
  say "Kopierar (1 GB) ..."
  python3 "$APP/motor.py" "$APP/motor.txt" "$stick/motor/jetson" "$ENGINE" ||
    die "Motorn blev inte hel på stickan. Prova igen, eller en annan sticka."
fi
rm -rf -- "$stick/motor/docker"  # from 1.3.1 or older, for installing with Docker

step "3 av 4: Programmet"
rm -rf -- "$stick/program.ny"
mkdir "$stick/program.ny"
cp -R -- "$APP/bibliotek" "$APP"/*.sh "$APP/motor.py" "$APP/motor.txt" "$APP/LAS-MIG.txt" "$stick/program.ny/"
rm -rf -- "$stick/program"
mv -- "$stick/program.ny" "$stick/program"
cp -- "$APP/starta-jetson.sh" "$APP/LAS-MIG.txt" "$stick/"
say "Version $(PYTHONPATH="$stick/program/bibliotek" PYTHONDONTWRITEBYTECODE=1 python3 -m max_lite version)"

step "4 av 4: Samtal, minne och dokument"
if [ -f "$stick/data/max-lite.db" ] || [ -f "$stick/data/las.json" ] || [ -d "$stick/data.olast" ]; then
  say "Stickan har redan egna. De är orörda."
else
  read -rp "Vill du ta med det du har på den här datorn? (j/N) " answer
  case "$answer" in
    [jJ]*)
      # A whole copy even while MAX Lite runs, and never readable on the stick if it gets a
      # password. The stick pairs its own devices.
      MAX_LITE_DATA="$stick/data" PYTHONPATH="$APP/bibliotek" PYTHONDONTWRITEBYTECODE=1 \
        python3 -m max_lite las "$DATA" >/dev/null || die "Inget kopierades. Kör $ID sticka igen."
      say "Kopierat. Från och med nu är de två skilda åt." ;;
    *) say "Stickan börjar tom. Du kan välja ett lösenord när du startar från den." ;;
  esac
fi
say "Skriver klart till stickan ..."
sync -f "$stick/program"

step "Klart!"
say "Starta så här. Är $NAME igång på den här datorn stoppar du det först."
say "  $ID stoppa"
say "  bash '$stick/starta-jetson.sh'"
