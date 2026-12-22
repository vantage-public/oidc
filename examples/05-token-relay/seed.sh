#!/usr/bin/env sh
# Build each app's data/app.db from its seeds/, replacing what was there. Stop the apps first.
set -eu
cd "$(dirname "$0")"
for app in portal meters; do
  mkdir -p "$app/data"
  rm -f "$app/data/app.db" "$app/data/app.db-wal" "$app/data/app.db-shm"
done
sqlite3 -bail portal/data/app.db ".read portal/seeds/schema.sql"
sqlite3 -bail meters/data/app.db ".read meters/seeds/schema.sql" ".read meters/seeds/seed.sql"
echo "seeded portal/data/app.db and meters/data/app.db"
