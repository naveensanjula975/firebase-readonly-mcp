#!/bin/sh
set -eu
image=${1:-firebase-reader:ci}
test "$(docker inspect -f '{{.Config.User}}' "$image")" = "10001:10001"

# Use the real entry point in an isolated network namespace with no published ports.
MCP_API_KEY=$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')
CURSOR_SIGNING_KEY=$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')
export MCP_API_KEY CURSOR_SIGNING_KEY
container=$(docker run --rm -d --network none --read-only --tmpfs /tmp --cap-drop ALL \
    --security-opt no-new-privileges:true --env MCP_API_KEY --env CURSOR_SIGNING_KEY \
    --env APP_HOST=127.0.0.1 --env APP_ENV=development --env FIRESTORE_AUTH_MODE=emulator \
    --env FIREBASE_PROJECT_ID=demo-firebase-mcp --env FIRESTORE_EMULATOR_HOST=127.0.0.1:8080 \
    "$image")
trap 'docker stop --timeout 45 "$container" >/dev/null' EXIT
docker exec -i "$container" python - < scripts/probe.py
