#!/usr/bin/env bash
# The command on the UNO Q: what ID is in variant.sh.
set -euo pipefail
. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/gemensamt.sh"
. "$APP/sandlada.sh"
. "$APP/ansikte.sh"

run() {
  MAX_LITE_DATA="$DATA" MAX_LITE_SANDBOX="$BOX_PATH" PYTHONPATH="$APP/bibliotek" PYTHONDONTWRITEBYTECODE=1 python3 -m max_lite "$@"
}

help() { printf '%s %-14s %s\n' "$ID" "$1" "$2"; }

case "${1:-}" in
  kod) run kod ;;
  version) run version ;;
  sandlada) run prova-sandlada ;;
  status)
    say "Programmet: $(systemctl is-active "$SERVICE" || true)"
    say "Sandlådan:  $(systemctl is-active "$BOX_SOCKET" || true)"
    awk '/MemAvailable/ {print "Ledigt minne: " int($2 / 1024) " MB"}' /proc/meminfo
    say "Adresser:"
    addresses ;;
  ansikte)
    if [ "${2:-}" = vand ]; then
      if [ -e "$DATA/ansikte-vand" ]; then rm -- "$DATA/ansikte-vand"; else touch "$DATA/ansikte-vand"; fi
      say "Ansiktet är vänt."
    else
      say "Lägger in ansiktet. Det ersätter den skiss som ligger på mikrokontrollern ..."
      face_install again || die "Det gick inte."
      say "Klart. Ansiktet syns inom en halv minut."
    fi ;;
  logg) journalctl -u "$SERVICE" -n 80 --no-pager ;;
  # Enabled and disabled too, so a restart of the board does not change what was chosen.
  starta)
    sudo systemctl enable --quiet --now "$SERVICE"
    # Only when it holds: the installer turns it off otherwise.
    sudo systemctl enable --quiet --now "$BOX_SOCKET"
    run prova-sandlada >/dev/null || { box_off; say "Sandlådan klarade inte provet och är avstängd."; }
    say "Startat." ;;
  stoppa)
    sudo systemctl disable --quiet --now "$SERVICE"
    box_off
    say "Stoppat, även efter omstart. Starta igen med: $ID starta" ;;
  kopia)
    run kopia "${2:-$HOME}"
    say "Kopian är inte krypterad. Den som har filen kan läsa allt. Lägg den på en annan disk." ;;
  aterstall)
    [ -n "${2:-}" ] || die "Skriv vilken kopia: $ID aterstall FIL"
    run prova-kopia "$2"
    say "Den ersätter samtal, minne, dokument och utseende här. Det du har nu sparas i en egen mapp."
    read -rp "Skriv ja för att fortsätta: " answer
    [ "$answer" = ja ] || die "Inget har ändrats."
    # Started again however it goes, but only if it was running.
    if systemctl is-active --quiet "$SERVICE"; then
      trap 'sudo systemctl start "$SERVICE"' EXIT
      sudo systemctl stop "$SERVICE"
    fi
    run aterstall "$2" ;;
  avinstallera)
    say "Det här tar bort $NAME. Samtal, minne och dokument ligger kvar i $DATA."
    read -rp "Skriv ja för att fortsätta: " answer
    [ "$answer" = ja ] || die "Inget har ändrats."
    if [ -f "$UNIT" ]; then
      sudo systemctl disable --now "$SERVICE"
      sudo rm -f -- "$UNIT"
      sudo systemctl daemon-reload
    fi
    box_remove
    sudo rm -f -- "$COMMAND"
    rm -rf -- "$APP" "$OLD_APP" "$FACE_DONE"
    say "Borttaget. Vill du även radera samtal, minne och dokument: rm -r $DATA" ;;
  *)
    help "kod" "ny engångskod för att koppla en enhet"
    help "status" "visar om allt är igång, och adresserna"
    help "sandlada" "provar att sandlådan för kod håller tätt"
    help "ansikte" "lägger tillbaka ansiktet på LED-matrisen, efter en annan Arduino-app"
    help "ansikte vand" "vänder ansiktet upp och ner"
    help "logg" "de senaste raderna i loggen"
    help "stoppa" "stänger av och frigör minnet"
    help "starta" "startar igen"
    help "version" "visar versionen"
    help "kopia" "sparar samtal, minne, dokument och utseende i en fil"
    help "aterstall FIL" "hämtar tillbaka allt från en sådan fil"
    help "avinstallera" "tar bort allt utom samtal, minne och dokument" ;;
esac
