#!/usr/bin/env sh
# Stop the identity providers start.sh started (both kinds). The full provider keeps its sessions
# in memory, so they end too; its people, clients and grants stay in idp/data/directory.db.
set -eu
cd "$(dirname "$0")"
for pid in run/*.pid; do
  [ -f "$pid" ] || continue
  kill "$(cat "$pid")" 2>/dev/null || :
  rm "$pid"
done
