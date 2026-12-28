#!/bin/bash
# Starts MAX Lite on a Mac. This window is MAX Lite as long as it is open.
# A newly downloaded version is in mac.ny, and replaces the old one here, before the start.
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1
die() { printf '\nSTOPP: %s\n' "$*" >&2; exit 1; }

[ "$(uname -s)" = Darwin ] || die "Det här är för en Mac."
[ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = 1 ] || die "MAX Lite behöver en Mac med Apple-chip (M1 eller senare)."
version=$(sw_vers -productVersion)
major=${version%%.*}
minor=${version#*.}
minor=${minor%%.*}
if [ "$major" -lt 13 ] || { [ "$major" -eq 13 ] && [ "${minor:-0}" -lt 3 ]; }; then
  die "MAX Lite behöver macOS 13.3 eller senare. Den här datorn har $version."
fi

# The file klar is empty until the last of the package is there, so a broken download is not used.
if [ -s mac.ny/klar ]; then
  if nc -z 127.0.0.1 "$(cat mac.ny/klar)" 2>/dev/null; then
    die "MAX Lite är redan igång. Stoppa den först, så blir den uppdaterad vid nästa start."
  fi
  rm -rf mac && mv mac.ny mac || die "Den nya versionen gick inte att lägga på plats."
elif [ -d mac.ny ]; then
  [ -d mac ] || die "Hämtningen blev inte hel. Hämta MAX Lite igen."
  echo "Den nya versionen blev inte hel. Startar den gamla."
fi
[ -x mac/python/bin/python3.12 ] || die "Programmet saknas. Hämta MAX Lite igen."

unset PYTHONHOME PYTHONSTARTUP
export PYTHONPATH="$PWD/mac/bibliotek" PYTHONNOUSERSITE=1 PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1
exec "$PWD/mac/python/bin/python3.12" "$PWD/mac/starta.py" "$@"
