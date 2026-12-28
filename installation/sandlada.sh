# The sandbox for code from the model. Shared by installera.sh and the max-lite command.
# systemd starts runner.py for each run, behind the walls below, when the app connects to
# the socket. The app itself never gets any right to start programs.
BOX_USER=$ID-kod
BOX_SOCKET=$ID-kod.socket
BOX_PATH=/run/$ID-kod.sock
BOX_UNITS="${MAX_LITE_UNITS:-/etc/systemd/system}"

# An empty root with only Python in it: what is not listed here does not exist in there.
box_service() {
  cat <<UNIT
[Unit]
Description=$NAME kör kod i sandlådan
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
Description=$NAME sandlåda

[Socket]
ListenStream=$BOX_PATH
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
  box_service | sudo tee "$BOX_UNITS/$ID-kod@.service" >/dev/null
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
  sudo rm -f -- "$BOX_UNITS/$BOX_SOCKET" "$BOX_UNITS/$ID-kod@.service"
  sudo systemctl daemon-reload
  ! id "$BOX_USER" >/dev/null 2>&1 || sudo userdel "$BOX_USER"
}
