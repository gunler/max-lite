#!/usr/bin/env bash
# The max-lite command on the Jetson.
set -euo pipefail
. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/gemensamt.sh"
. "$APP/sandlada.sh"

run() {
  MAX_LITE_DATA="$DATA" PYTHONPATH="$APP/bibliotek" PYTHONDONTWRITEBYTECODE=1 python3 -m max_lite "$@"
}

case "${1:-}" in
  kod) run kod ;;
  version) run version ;;
  sandlada) run prova-sandlada ;;
  status)
    say "Programmet: $(systemctl is-active "$SERVICE" || true)"
    say "Modellen:   $(docker inspect -f '{{.State.Status}}' "$CONTAINER" 2>/dev/null || echo saknas)"
    say "Sökningen:  $(docker inspect -f '{{.State.Status}}' "$SEARCH_CONTAINER" 2>/dev/null || echo saknas)"
    say "Sandlådan:  $(systemctl is-active "$BOX_SOCKET" || true)"
    awk '/MemAvailable/ {print "Ledigt minne: " int($2 / 1024) " MB"}' /proc/meminfo
    say "Adresser:"
    addresses ;;
  logg) journalctl -u "$SERVICE" -n 80 --no-pager ;;
  # Enabled and disabled too, so a restart of the Jetson does not change what was chosen.
  starta)
    docker start "$CONTAINER" "$SEARCH_CONTAINER" >/dev/null
    sudo systemctl enable --quiet --now "$SERVICE"
    # Only when it holds: the installer turns it off otherwise.
    sudo systemctl enable --quiet --now "$BOX_SOCKET"
    run prova-sandlada >/dev/null || { box_off; say "Sandlådan klarade inte provet och är avstängd."; }
    say "Startat. Modellen behöver någon minut innan den svarar." ;;
  stoppa)
    sudo systemctl disable --quiet --now "$SERVICE"
    box_off
    docker stop "$CONTAINER" "$SEARCH_CONTAINER" >/dev/null
    say "Stoppat, även efter omstart. Starta igen med: max-lite starta" ;;
  kopia)
    run kopia "${2:-$HOME}"
    say "Kopian är inte krypterad. Den som har filen kan läsa allt. Lägg den på en annan disk." ;;
  aterstall)
    [ -n "${2:-}" ] || die "Skriv vilken kopia: max-lite aterstall FIL"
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
  sticka) shift; exec bash "$APP/sticka.sh" "$@" ;;
  avinstallera)
    say "Det här tar bort MAX Lite och modellerna. Samtal, minne och dokument ligger kvar i $DATA."
    read -rp "Skriv ja för att fortsätta: " answer
    [ "$answer" = ja ] || die "Inget har ändrats."
    if [ -f "$UNIT" ]; then
      sudo systemctl disable --now "$SERVICE"
      sudo rm -f -- "$UNIT"
      sudo systemctl daemon-reload
    fi
    box_remove
    for name in "$CONTAINER" "$SEARCH_CONTAINER" "$CONTAINER-gammal" "$SEARCH_CONTAINER-gammal"; do
      if has_container "$name"; then docker rm -f "$name" >/dev/null; fi
    done
    sudo rm -f -- "$COMMAND"
    rm -rf -- "$APP" "$OLD_APP" "$MODELS"
    say "Borttaget. Vill du även radera samtal, minne och dokument: rm -r $DATA" ;;
  *)
    say "max-lite kod           ny engångskod för att koppla en enhet"
    say "max-lite status        visar om allt är igång, och adresserna"
    say "max-lite sandlada      provar att sandlådan för kod håller tätt"
    say "max-lite logg          de senaste raderna i loggen"
    say "max-lite stoppa        stänger av och frigör minnet"
    say "max-lite starta        startar igen"
    say "max-lite version       visar versionen"
    say "max-lite sticka        gör eller uppdaterar en USB-sticka som kör utan installation"
    say "max-lite kopia         sparar samtal, minne, dokument och utseende i en fil"
    say "max-lite aterstall FIL hämtar tillbaka allt från en sådan fil"
    say "max-lite avinstallera  tar bort allt utom samtal, minne och dokument" ;;
esac
