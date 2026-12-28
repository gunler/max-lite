# The face on the LED matrix. The sketch is built on the board, with Arduino's own tools and
# the libraries that come with it. Used by installera.sh and the command.
ROUTER="${MAX_LITE_ROUTER:-/run/arduino-router.sock}"
FACE_DONE="$HOME_DIR/ansikte.klar"

# face_install [again]: only when the sketch is new, or when asked to.
face_install() {
  local sum out
  if [ ! -e "$ROUTER" ] || ! command -v arduino-cli >/dev/null; then return 1; fi
  sum=$(cat "$APP/ansikte/"* | sha256sum)
  if [ -z "${1:-}" ] && [ "$(cat "$FACE_DONE" 2>/dev/null)" = "$sum" ]; then return 0; fi
  rm -f -- "$FACE_DONE"
  out=$(mktemp -d)
  if timeout 600 arduino-cli compile --output-dir "$out" "$APP/ansikte" > "$out/logg" 2>&1 &&
    timeout 120 arduino-cli upload --input-dir "$out" "$APP/ansikte" >> "$out/logg" 2>&1; then
    printf '%s\n' "$sum" > "$FACE_DONE"
    rm -rf -- "$out"
    return 0
  fi
  tail -n 5 "$out/logg"
  rm -rf -- "$out"
  return 1
}
