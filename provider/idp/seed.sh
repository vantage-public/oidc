#!/usr/bin/env sh
# Build data/directory.db from seeds/, replacing what was there. Stop the provider first.
set -eu
cd "$(dirname "$0")"
mkdir -p data
rm -f data/directory.db data/directory.db-wal data/directory.db-shm
sqlite3 -bail data/directory.db ".read seeds/schema.sql" ".read seeds/seed.sql"
echo "seeded data/directory.db"
