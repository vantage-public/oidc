#!/usr/bin/env sh
# Build data/app.db from seeds/, replacing what was there. Stop the app first. The engineers'
# accounts are at the provider PROVIDER names (see start.sh): seed again after changing it.
# start.sh does when it finds the seed was for another.
set -eu
cd "$(dirname "$0")"
. ../../provider/provider.sh
mkdir -p data
rm -f data/app.db data/app.db-wal data/app.db-shm
sqlite3 -bail data/app.db ".read seeds/schema.sql" ".read seeds/seed.sql"
# Keycloak's ids are the seed's, and so are the full provider's. The idp-mock's are the people's
# keys in its API file (maya).
case "$PROVIDER" in
  idp-mock) sub="lower(substr(name, 1, instr(name, ' ') - 1))" ;;
  *) sub=sub ;;
esac
sqlite3 -bail data/app.db "UPDATE engineer SET iss = '$(issuer vantage-oidc)', sub = $sub"
echo "$PROVIDER" >data/provider
echo "seeded data/app.db, for $PROVIDER"
