# Keeps the version that works until the new one has answered. Used by installera.sh.
# $OLD_APP exists only while an update is unfinished, so if it is there when the installer
# starts, the last one was cut off, and it is still the version that is known to work.
FAILED_LOG="$HOME_DIR/misslyckad-uppdatering.txt"
updating=""
was_on=""

# update_begin FRESH: puts the new program in place, and the old one aside.
# Everything that can be checked beforehand is checked by now.
update_begin() {
  local fresh=$1 name cut_off=""
  if [ ! -d "$APP" ] && [ ! -d "$OLD_APP" ]; then  # the first time: nothing to go back to
    for name in "$CONTAINER" "$SEARCH_CONTAINER"; do
      if has_container "$name"; then docker rm -f "$name" >/dev/null; fi
    done
    mv -- "$fresh" "$APP"
    return
  fi
  if systemctl is-enabled --quiet "$SERVICE" 2>/dev/null; then was_on=1; fi
  updating=1
  if [ -f "$UNIT" ]; then sudo systemctl stop "$SERVICE"; fi
  if [ -d "$OLD_APP" ]; then
    say "Den förra uppdateringen blev avbruten. Versionen före den finns kvar som reserv."
    cut_off=1
    rm -rf -- "$APP"
  else
    if [ -f "$UNIT" ]; then cp -- "$UNIT" "$APP/forra.service"; fi
    mv -- "$APP" "$OLD_APP"
  fi
  for name in "$CONTAINER" "$SEARCH_CONTAINER"; do
    if has_container "$name-gammal"; then
      if [ -n "$cut_off" ]; then
        if has_container "$name"; then docker rm -f "$name" >/dev/null; fi
        continue
      fi
      docker rm -f "$name-gammal" >/dev/null  # left by an update that succeeded
    fi
    if has_container "$name"; then
      docker stop "$name" >/dev/null
      docker rename "$name" "$name-gammal"
    fi
  done
  mv -- "$fresh" "$APP"
}

# The new version has answered.
update_done() {
  local name
  updating=""
  rm -rf -- "$OLD_APP.bort"
  if [ -d "$OLD_APP" ]; then mv -- "$OLD_APP" "$OLD_APP.bort"; fi  # all at once, unlike rm
  rm -rf -- "$OLD_APP.bort" "$FAILED_LOG"
  for name in "$CONTAINER" "$SEARCH_CONTAINER"; do
    if has_container "$name-gammal"; then docker rm -f "$name-gammal" >/dev/null; fi
  done
}

# Runs when the installer ends, however it ends. Does nothing unless an update is unfinished.
update_undo() {
  [ -n "$updating" ] || return 0
  updating=""
  set +e  # as much as possible is put back
  trap '' INT TERM HUP
  printf '\n== Uppdateringen blev inte klar. Tar tillbaka den förra versionen\n'
  local name
  (
    umask 077
    {
      journalctl -u "$SERVICE" -n 80 --no-pager
      for name in "$CONTAINER" "$SEARCH_CONTAINER"; do
        printf '\n== %s\n' "$name"
        docker logs --tail 80 "$name"
      done
    } > "$FAILED_LOG" 2>&1
  )
  if [ -f "$UNIT" ]; then sudo systemctl stop "$SERVICE"; fi
  if [ -d "$OLD_APP" ]; then
    rm -rf -- "$APP"
    mv -- "$OLD_APP" "$APP"
  fi
  for name in "$CONTAINER" "$SEARCH_CONTAINER"; do
    if has_container "$name-gammal"; then
      if has_container "$name"; then docker rm -f "$name" >/dev/null; fi
      docker rename "$name-gammal" "$name"
    fi
  done
  if [ -f "$APP/forra.service" ]; then sudo install -m 644 "$APP/forra.service" "$UNIT"; fi
  sudo systemctl daemon-reload
  if [ -z "$was_on" ]; then
    sudo systemctl disable --quiet "$SERVICE"
    box_off
    say "Den förra versionen är tillbaka. Den var avstängd och är det fortfarande."
  else
    docker start "$CONTAINER" "$SEARCH_CONTAINER" >/dev/null
    sudo systemctl enable --quiet "$SERVICE"
    sudo systemctl start "$SERVICE"
    (  # with the walls of that version
      . "$APP/gemensamt.sh"
      . "$APP/sandlada.sh"
      box_install
      bash "$APP/max-lite.sh" sandlada >/dev/null || box_off
    )
    if wait_for "http://127.0.0.1:$PORT/api/health" 40; then
      say "Den förra versionen är igång igen. Modellen behöver någon minut innan den svarar."
    else
      say "OBS: Den förra versionen svarar inte heller. Se: max-lite logg"
    fi
  fi
  say "Vad den nya versionen skrev finns i $FAILED_LOG"
}
