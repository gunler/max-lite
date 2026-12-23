#!/usr/bin/env bash
# Tries ways to shut /run in the sandbox, and installs the first that holds. Run on the Jetson.
#   bash prov-sandlada.sh
set -euo pipefail
. "$HOME/.local/share/max-lite/app/gemensamt.sh"
. "$APP/sandlada.sh"
TRY=/run/systemd/system  # gone after a restart
sudo -v

# variant NAME: the unit with that change
variant() {
  case "$1" in
    utan-apivfs) box_service | sed -e '/^MountAPIVFS=/d' -e 's| -\?/run$||' ;;
    tom-run) box_service | sed -e 's| -\?/run$||' -e 's|^MountAPIVFS=yes|&\nTemporaryFileSystem=/run:ro,mode=755|' ;;
    las-run) box_service | sed -e 's| -\?/run$||' -e 's|^MountAPIVFS=yes|&\nReadOnlyPaths=/run|' ;;
    nu) box_service ;;
  esac
}

clean() {
  sudo systemctl stop max-lite-prov.socket 2>/dev/null || true
  sudo rm -f -- "$TRY/max-lite-prov.socket" "$TRY/max-lite-prov@.service"
  sudo systemctl daemon-reload
}
trap clean EXIT

winner=""
for name in nu utan-apivfs tom-run las-run; do
  say "" ; say "== $name"
  since=$(date '+%Y-%m-%d %H:%M:%S')
  variant "$name" | sudo tee "$TRY/max-lite-prov@.service" >/dev/null
  box_socket | sed 's|max-lite-kod.sock|max-lite-prov.sock|' | sudo tee "$TRY/max-lite-prov.socket" >/dev/null
  sudo systemctl daemon-reload
  sudo systemctl restart max-lite-prov.socket
  if MAX_LITE_SANDBOX=/run/max-lite-prov.sock bash "$APP/max-lite.sh" sandlada; then
    [ -n "$winner" ] || winner=$name
  else
    sudo journalctl --no-pager -o cat --since "$since" -u 'max-lite-prov@*' | grep -v -e Started -e Deactivated | head -n 6 || true
  fi
done

say ""
if [ -z "$winner" ]; then
  say "RESULTAT: ingen variant höll. Sandlådan är fortfarande avstängd."
  exit 0
fi
unit=$(variant "$winner")
box_service() { printf '%s\n' "$unit"; }
box_install
if bash "$APP/max-lite.sh" sandlada; then
  say "RESULTAT: $winner är inlagd och på."
else
  box_off
  say "RESULTAT: $winner höll i provet men inte på plats. Sandlådan är avstängd."
fi
