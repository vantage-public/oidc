#!/usr/bin/env sh
# Build data/app.db from seeds/, replacing what was there. Stop the app first. The members'
# accounts are at the provider PROVIDER names (keycloak, the default, or idp): seed again after
# changing it. start.sh does when it finds the seed was for another.
set -eu
cd "$(dirname "$0")"
PROVIDER="${PROVIDER:-keycloak}"
mkdir -p data
rm -f data/app.db data/app.db-wal data/app.db-shm
sqlite3 -bail data/app.db ".read seeds/schema.sql" ".read seeds/seed.sql"
# Each member's account: the issuer, and their `sub` there. Keycloak's are the users' ids in
# keycloak/realm.json; the Vantage provider's are the people's ids in idp/seeds/person.yaml.
case "$PROVIDER" in
  keycloak) iss=http://localhost:8180/realms/06-mcp
            maya=6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d0601 omar=6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d0602 ;;
  idp) iss="${IDP_ISSUER:-http://127.0.0.1:8206}" maya=maya omar=omar ;;
  *) echo "PROVIDER=$PROVIDER: use keycloak or idp" >&2; exit 2 ;;
esac
sqlite3 -bail data/app.db "INSERT INTO auth_method (person, kind, subject, created_at) VALUES
  ('m-318', '$iss', '$iss|$maya', unixepoch()),
  ('m-402', '$iss', '$iss|$omar', unixepoch());"
echo "$PROVIDER" >data/provider
echo "seeded data/app.db, for $PROVIDER"
