#!/usr/bin/env bash
# Tries ways to run the sandbox from the USB stick, where no user may be added to the
# computer. Changes only /run, and cleans up after itself. Run on the Jetson.
#   bash prov-sticklada.sh
set -euo pipefail
. "$HOME/.local/share/max-lite/app/gemensamt.sh"
. "$APP/sandlada.sh"
UNITS=/run/systemd/system
ROOT=/run/max-lite-prov-rot
RUNNER=/run/max-lite-prov-runner.py
WHO=max-lite-prov
sudo -v

variant() {
  case "$1" in
    # An empty folder as the root, instead of an empty file system on top of the real one.
    rotmapp) box_stick_service | sed -e '/^TemporaryFileSystem=\/:ro$/d' -e "s|^DynamicUser=yes|&\nRootDirectory=$ROOT|" ;;
    # A user that only exists in /run.
    lanad) box_service | sed "s|^User=.*|User=$WHO|" ;;
  esac | sed "s|^BindReadOnlyPaths=.*:/kod/runner.py|BindReadOnlyPaths=$RUNNER:/kod/runner.py|"
}

clean() {
  sudo systemctl stop max-lite-prov.socket 2>/dev/null || true
  sudo rm -f -- "$UNITS/max-lite-prov.socket" "$UNITS/max-lite-prov@.service" "$RUNNER" \
    /run/userdb/$WHO.user /run/userdb/$WHO.group /run/userdb/64990.user /run/userdb/64990.group
  sudo find "$ROOT" -xdev -depth -delete 2>/dev/null || true
  sudo systemctl daemon-reload
}
trap clean EXIT

sudo install -m 644 "$APP/bibliotek/max_lite/runner.py" "$RUNNER"
sudo mkdir -p -m 755 "$ROOT" /run/userdb
getent passwd 64990 >/dev/null && die "Användarnumret 64990 är upptaget."
echo "{\"userName\":\"$WHO\",\"uid\":64990,\"gid\":64990,\"disposition\":\"system\",\"homeDirectory\":\"/\",\"shell\":\"/usr/sbin/nologin\",\"locked\":true}" |
  sudo tee /run/userdb/$WHO.user >/dev/null
echo "{\"groupName\":\"$WHO\",\"gid\":64990,\"disposition\":\"system\"}" | sudo tee /run/userdb/$WHO.group >/dev/null
sudo ln -sf $WHO.user /run/userdb/64990.user
sudo ln -sf $WHO.group /run/userdb/64990.group
say "Lånad användare: $(id "$WHO" 2>&1 || true)"

held=""
for name in rotmapp lanad; do
  say "" ; say "== $name"
  since=$(date '+%Y-%m-%d %H:%M:%S')
  variant "$name" | sudo tee "$UNITS/max-lite-prov@.service" >/dev/null
  box_socket | sed 's|max-lite-kod.sock|max-lite-prov.sock|' | sudo tee "$UNITS/max-lite-prov.socket" >/dev/null
  sudo systemctl daemon-reload
  sudo systemctl restart max-lite-prov.socket
  if MAX_LITE_SANDBOX=/run/max-lite-prov.sock bash "$APP/max-lite.sh" sandlada; then
    held="$held $name"
  else
    sudo journalctl --no-pager -o cat --since "$since" -u 'max-lite-prov@*' | grep -v -e Started -e Deactivated -e Consumed -e OOM | sort -u | head -n 6 || true
  fi
done
say "" ; say "RESULTAT: håller:${held:- ingen}"
