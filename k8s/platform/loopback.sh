#!/usr/bin/env bash
# Keep the original localhost ports available to the Mac SSH tunnel.
set -euo pipefail
umask 077
units="$HOME/.config/systemd/user"
mkdir -p "$units"
traefik=$(kubectl -n traefik get service traefik -o jsonpath='{.spec.clusterIP}')
api=$(kubectl -n autocheck get service api -o jsonpath='{.spec.clusterIP}')
[[ $traefik == 10.43.* && $api == 10.43.* ]]
test -x /usr/lib/systemd/systemd-socket-proxyd
sockets=()
for port in 5173 8080 8180 8333 9090; do
  remote=$traefik
  if [[ $port == 9090 ]]; then remote=$api; fi
  name=autocheck-$port
  cat >"$units/$name.socket" <<EOF
[Unit]
Description=AutoCheck localhost $port
[Socket]
ListenStream=127.0.0.1:$port
[Install]
WantedBy=sockets.target
EOF
  cat >"$units/$name.service" <<EOF
[Unit]
Requires=$name.socket
After=$name.socket
[Service]
ExecStart=/usr/lib/systemd/systemd-socket-proxyd --exit-idle-time=1min $remote:$port
NoNewPrivileges=yes
EOF
  sockets+=("$name.socket")
done
systemctl --user daemon-reload
systemctl --user enable --now "${sockets[@]}"
