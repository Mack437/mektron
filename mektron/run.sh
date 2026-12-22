#!/usr/bin/env bash
set -e
DATA=/data
mkdir -p "$DATA" /share/mektron/incomplete
if [ ! -f "$DATA/torrc" ]; then
  printf 'SocksPort 0.0.0.0:9050\nSocksPolicy accept *\nLog notice stdout\n' > "$DATA/torrc"
fi
tor -f "$DATA/torrc" &
export MEKTRON_DATA="$DATA"
export MEKTRON_DB="$DATA/mektron.db"
exec uvicorn main:app --host 0.0.0.0 --port 8099 --proxy-headers --forwarded-allow-ips '*'
