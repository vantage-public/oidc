#!/usr/bin/env sh
# Build data/app.db from seeds/, replacing what was there. Stop the app first. The pickers'
# accounts are at the provider PROVIDER names (keycloak or idp, as in start.sh): seed again after
# changing it. start.sh does when it finds the seed was for another.
set -eu
cd "$(dirname "$0")"
PROVIDER="${PROVIDER:-keycloak}"
# Each picker's account: the provider's issuer, and their `sub` there. At Keycloak that is the
# user's id in keycloak/realm.json; at Vantage's provider, their row id in idp/seeds/person.yaml.
case "$PROVIDER" in
  keycloak) issuer=http://localhost:8180/realms/09-device-code
            maya=09d1f0a5-2c1e-4a53-9a0e-2f6b7c0d1a01 ines=09d1f0a5-2c1e-4a53-9a0e-2f6b7c0d1a02 ;;
  idp) issuer="${IDP_ISSUER:-http://127.0.0.1:8209}" maya=maya ines=ines ;;
  *) echo "PROVIDER=$PROVIDER: use keycloak or idp" >&2; exit 2 ;;
esac
mkdir -p data
rm -f data/app.db data/app.db-wal data/app.db-shm
sqlite3 -bail data/app.db ".read seeds/schema.sql" ".read seeds/seed.sql" \
  "INSERT INTO auth_method (person, kind, subject, created_at) VALUES
     ('p-21', '$issuer', '$issuer|$maya', 1767225600),
     ('p-14', '$issuer', '$issuer|$ines', 1767225600);"
echo "$PROVIDER" >data/provider
echo "seeded data/app.db, for $PROVIDER"
