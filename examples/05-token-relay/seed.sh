#!/usr/bin/env sh
# Build each app's data/app.db from its seeds/, replacing what was there. Stop the apps first.
# The customers' accounts are at the provider PROVIDER names (see start.sh): seed again after
# changing it. start.sh does when it finds the seed was for another.
set -eu
cd "$(dirname "$0")"
. ../../provider/provider.sh
for app in portal meters; do
  mkdir -p "$app/data"
  rm -f "$app/data/app.db" "$app/data/app.db-wal" "$app/data/app.db-shm"
done
sqlite3 -bail portal/data/app.db ".read portal/seeds/schema.sql"
sqlite3 -bail meters/data/app.db ".read meters/seeds/schema.sql" ".read meters/seeds/seed.sql"
# Keycloak's ids are the seed's. The idp-mock's are the people's keys in its API file (maya).
case "$PROVIDER" in
  idp-mock) sub="lower(substr(name, 1, instr(name, ' ') - 1))" ;;
  *) sub=sub ;;
esac
sqlite3 -bail meters/data/app.db "UPDATE customer SET iss = '$(issuer vantage-oidc)', sub = $sub"
echo "$PROVIDER" >meters/data/provider
echo "seeded portal/data/app.db and meters/data/app.db, for $PROVIDER"
