# The sandbox for code from the model. Shared by installera.sh and the max-lite command.
# systemd starts runner.py for each run, behind the walls below, when the app connects to
# the socket. The app itself never gets any right to start programs.
BOX_USER=max-lite-kod
BOX_SOCKET=max-lite-kod.socket
BOX_UNITS="${MAX_LITE_UNITS:-/etc/systemd/system}"

# An empty root with only Python in it: what is not listed here does not exist in there.
box_service() {
  cat <<UNIT
[Unit]
Description=MAX Lite kör kod i sandlådan
CollectMode=inactive-or-failed

[Service]
User=$BOX_USER
ExecStart=/usr/bin/python3 -I -B /kod/runner.py
StandardInput=socket
StandardOutput=socket
StandardError=journal
WorkingDirectory=/
Environment=LANG=C.UTF-8 HOME=/tmp TMPDIR=/tmp

TemporaryFileSystem=/:ro
TemporaryFileSystem=/tmp:rw,size=64M,mode=1777,nosuid,nodev
BindReadOnlyPaths=/usr /lib /bin -/lib64 -/etc/ld.so.cache -/etc/localtime
BindReadOnlyPaths=$APP/bibliotek/max_lite/runner.py:/kod/runner.py
InaccessiblePaths=-/usr/local -/dev/shm
MountAPIVFS=yes
TemporaryFileSystem=/run:ro,mode=755
PrivateDevices=yes
ProtectProc=invisible
ProcSubset=pid

PrivateNetwork=yes
RestrictAddressFamilies=AF_UNIX
PrivateIPC=yes

NoNewPrivileges=yes
CapabilityBoundingSet=
RestrictSUIDSGID=yes
RestrictNamespaces=yes
RestrictRealtime=yes
LockPersonality=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectKernelLogs=yes
ProtectControlGroups=yes
ProtectClock=yes
ProtectHostname=yes
SystemCallArchitectures=native
SystemCallFilter=@system-service
SystemCallFilter=~@privileged @keyring
SystemCallErrorNumber=EPERM

MemoryMax=300M
MemorySwapMax=0
TasksMax=64
CPUQuota=200%
OOMPolicy=continue
OOMScoreAdjust=500
RuntimeMaxSec=35
TimeoutStopSec=2
UNIT
}

box_socket() {
  cat <<UNIT
[Unit]
Description=MAX Lite sandlåda

[Socket]
ListenStream=/run/max-lite-kod.sock
SocketUser=$(id -un)
SocketMode=0600
Accept=yes
MaxConnections=2
RemoveOnStop=yes

[Install]
WantedBy=sockets.target
UNIT
}

box_install() {
  id "$BOX_USER" >/dev/null 2>&1 ||
    sudo useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin "$BOX_USER"
  box_service | sudo tee "$BOX_UNITS/max-lite-kod@.service" >/dev/null
  box_socket | sudo tee "$BOX_UNITS/$BOX_SOCKET" >/dev/null
  sudo systemctl daemon-reload
  sudo systemctl enable --quiet "$BOX_SOCKET"
  sudo systemctl restart "$BOX_SOCKET"
}

# Off means that code cannot be run at all. There is no way around the sandbox.
box_off() {
  [ ! -f "$BOX_UNITS/$BOX_SOCKET" ] || sudo systemctl disable --quiet --now "$BOX_SOCKET"
}

box_remove() {
  box_off
  sudo rm -f -- "$BOX_UNITS/$BOX_SOCKET" "$BOX_UNITS/max-lite-kod@.service"
  sudo systemctl daemon-reload
  ! id "$BOX_USER" >/dev/null 2>&1 || sudo userdel "$BOX_USER"
}

# From the USB stick: the same walls, but only in /run, which is empty after a restart. The
# user is only there too. DynamicUser would be simpler, but it shows the real root again.
BOX_STICK_UNITS=/run/systemd/system
BOX_STICK_PATH=/run/max-lite-007-sticka.sock
BOX_STICK_RUNNER=/run/max-lite-007-sticka-runner.py
BOX_STICK_USER=max-lite-007-sticka
BOX_STICK_USERS=/run/userdb

box_stick_service() {
  box_service | sed \
    -e "s|^User=.*|User=$BOX_STICK_USER|" \
    -e "s|^BindReadOnlyPaths=.*:/kod/runner.py|BindReadOnlyPaths=$BOX_STICK_RUNNER:/kod/runner.py|"
}

box_stick_user() {
  local id
  for id in $(seq 64980 64999); do
    getent passwd "$id" >/dev/null || getent group "$id" >/dev/null || break
  done
  sudo mkdir -p -m 755 "$BOX_STICK_USERS" || return 1
  echo "{\"userName\":\"$BOX_STICK_USER\",\"uid\":$id,\"gid\":$id,\"disposition\":\"system\",\"homeDirectory\":\"/\",\"shell\":\"/usr/sbin/nologin\",\"locked\":true}" |
    sudo tee "$BOX_STICK_USERS/$BOX_STICK_USER.user" >/dev/null || return 1
  echo "{\"groupName\":\"$BOX_STICK_USER\",\"gid\":$id,\"disposition\":\"system\"}" |
    sudo tee "$BOX_STICK_USERS/$BOX_STICK_USER.group" >/dev/null || return 1
  sudo ln -sf "$BOX_STICK_USER.user" "$BOX_STICK_USERS/$id.user" || return 1
  sudo ln -sf "$BOX_STICK_USER.group" "$BOX_STICK_USERS/$id.group" || return 1
  id "$BOX_STICK_USER" >/dev/null 2>&1
}

box_stick_on() {
  # What is left if the computer lost its power is gone, but not after a crash.
  box_stick_off 2>/dev/null || true
  box_stick_user || return 1
  sudo install -m 644 "$APP/bibliotek/max_lite/runner.py" "$BOX_STICK_RUNNER" || return 1
  sudo mkdir -p "$BOX_STICK_UNITS" || return 1
  box_stick_service | sudo tee "$BOX_STICK_UNITS/max-lite-007-sticka@.service" >/dev/null || return 1
  box_socket | sed "s|^ListenStream=.*|ListenStream=$BOX_STICK_PATH|" |
    sudo tee "$BOX_STICK_UNITS/max-lite-007-sticka.socket" >/dev/null || return 1
  sudo systemctl daemon-reload && sudo systemctl restart max-lite-007-sticka.socket
}

box_stick_off() {
  sudo systemctl stop max-lite-007-sticka.socket || true
  sudo find "$BOX_STICK_USERS" -maxdepth 1 -type l -lname "$BOX_STICK_USER.*" -delete || true
  sudo rm -f -- "$BOX_STICK_UNITS/max-lite-007-sticka.socket" "$BOX_STICK_UNITS/max-lite-007-sticka@.service" \
    "$BOX_STICK_RUNNER" "$BOX_STICK_USERS/$BOX_STICK_USER.user" "$BOX_STICK_USERS/$BOX_STICK_USER.group"
  sudo systemctl daemon-reload
}
