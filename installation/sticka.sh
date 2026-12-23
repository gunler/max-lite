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
  [ ${#found[@]} -eq 1 ] || die "Det finns flera. Ange en: max-lite sticka MAPP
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
docker image inspect "$IMAGE" >/dev/null 2>&1 || die "Motorn saknas i Docker. Kör installationen igen."

stick="$target/MAX-Lite"
need=7
[ ! -f "$stick/modeller/$MODEL" ] || need=2
free=$(df -Pk "$target" | awk 'NR == 2 {print int($4 / 1048576)}')
[ "$free" -ge "$need" ] || die "Stickan har $free GB ledigt men det behövs $need GB."
case "$(findmnt -no OPTIONS -T "$target")" in
  *noexec*) die "Stickan är monterad med noexec, så program på den går inte att köra." ;;
esac
say "Sticka: $target, $(findmnt -no FSTYPE -T "$target"), $free GB ledigt."
[ "$stick/data" -ef "$DATA" ] && die "Det där är installationens egen data."
read -rp "Lägg MAX Lite i $stick? Annat på stickan rörs inte. (j/N) " answer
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
if [ "$(cat "$stick/motor/jetson/version.txt" 2>/dev/null)" = "$IMAGE" ]; then
  say "Finns redan."
else
  work=$(mktemp -d)
  trap 'rm -rf -- "$work"' EXIT
  docker run --rm -i --network none --runtime nvidia -v "$work:/ut" --entrypoint bash "$IMAGE" -s "$(id -u):$(id -g)" <<'INSIDE'
set -euo pipefail
program=$(readlink -f "$(command -v llama-server)")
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
  rm -rf -- "$stick/motor/jetson.ny"
  mkdir "$stick/motor/jetson.ny"
  cp -- "$work"/* "$stick/motor/jetson.ny/"
  missing=$(for file in "$stick/motor/jetson.ny"/*; do
    LD_LIBRARY_PATH="$stick/motor/jetson.ny" ldd "$file" 2>/dev/null | grep "not found" || true
  done | sort -u)
  [ -z "$missing" ] || die "Motorn saknar filer: $missing"
  printf '%s\n' "$IMAGE" > "$stick/motor/jetson.ny/version.txt"
  rm -rf -- "$stick/motor/jetson"
  mv -- "$stick/motor/jetson.ny" "$stick/motor/jetson"
  say "$(du -sh "$stick/motor/jetson" | cut -f1) kopierat."
fi

step "3 av 4: Programmet"
rm -rf -- "$stick/program.ny"
mkdir "$stick/program.ny"
cp -R -- "$APP/bibliotek" "$APP/gemensamt.sh" "$APP/sandlada.sh" "$stick/program.ny/"
rm -rf -- "$stick/program"
mv -- "$stick/program.ny" "$stick/program"
cp -- "$APP/starta-jetson.sh" "$APP/LAS-MIG.txt" "$stick/"
say "Version $(PYTHONPATH="$stick/program/bibliotek" PYTHONDONTWRITEBYTECODE=1 python3 -m max_lite version)"

step "4 av 4: Samtal, minne och dokument"
if [ -f "$stick/data/max-lite.db" ]; then
  say "Stickan har redan egna. De är orörda."
else
  say "Stickan är inte krypterad. Den som hittar den kan läsa allt som sparas på den."
  read -rp "Vill du ta med det du har på den här datorn? (j/N) " answer
  case "$answer" in
    [jJ]*)
      rm -rf -- "$stick/data.ny"
      mkdir "$stick/data.ny"
      for folder in dokument bilder; do
        [ ! -d "$DATA/$folder" ] || cp -R -- "$DATA/$folder" "$stick/data.ny/"
      done
      # A whole copy even while MAX Lite runs. The stick pairs its own devices.
      python3 - "$DATA/max-lite.db" "$stick/data.ny/max-lite.db" <<'COPY'
import sqlite3, sys
old, new = sqlite3.connect(sys.argv[1]), sqlite3.connect(sys.argv[2])
old.backup(new)
new.execute("PRAGMA journal_mode = DELETE")
new.execute("DELETE FROM devices")
new.execute("DELETE FROM pairing_code")
new.commit()
new.execute("VACUUM")
new.close()
COPY
      rm -rf -- "$stick/data"
      mv -- "$stick/data.ny" "$stick/data"
      say "Kopierat. Från och med nu är de två skilda åt." ;;
    *) say "Stickan börjar tom." ;;
  esac
fi
say "Skriver klart till stickan ..."
sync -f "$stick/program"

step "Klart!"
say "Starta så här. Är MAX Lite igång på den här datorn stoppar du det först."
say "  max-lite stoppa"
say "  bash '$stick/starta-jetson.sh'"
