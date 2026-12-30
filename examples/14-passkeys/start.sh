#!/usr/bin/env sh
# Start the provider (with realm `kiosk` on http://localhost:8195 and its night desk on 8196),
# then the kiosk at http://127.0.0.1:8117. PYTHON names a Python with httpx. PROVIDER must be
# idp: see the README for the others.
set -eu
cd "$(dirname "$0")"
. ../../provider/provider.sh
if [ "$PROVIDER" != idp ]; then
  echo "PROVIDER=$PROVIDER: passkeys need Vantage's full provider, PROVIDER=idp (see the README)" >&2
  exit 2
fi
python="${PYTHON:-python3}"
"$python" -c 'import httpx' || { echo "$python needs httpx: pip install httpx" >&2; exit 2; }

provider_up
export ISSUER="${ISSUER:-$(issuer kiosk)}"
exec "$python" kiosk/app.py
