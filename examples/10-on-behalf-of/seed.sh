#!/usr/bin/env sh
# Build payroll/data/app.db from payroll/seeds/, replacing what was there. Stop the apps first.
set -eu
cd "$(dirname "$0")/payroll"
mkdir -p data
rm -f data/app.db data/app.db-wal data/app.db-shm
sqlite3 -bail data/app.db ".read seeds/schema.sql" ".read seeds/seed.sql"
echo "seeded payroll/data/app.db"
