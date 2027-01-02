#!/usr/bin/env sh
# Build data/app.db from seeds/, replacing what was there. Stop the app first.
set -eu
cd "$(dirname "$0")"
mkdir -p data
rm -f data/app.db data/app.db-wal data/app.db-shm
sqlite3 -bail data/app.db ".read seeds/schema.sql" ".read seeds/seed.sql"
echo "seeded data/app.db"
