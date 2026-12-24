#!/usr/bin/env bash
# Rehearse a release on this machine: build the production images, start them
# as a stack of their own with throwaway secrets and empty data, check that
# the product works end to end, then remove everything again.
#
#   scripts/prod_check.sh            build, start, check, remove
#   scripts/prod_check.sh --keep     leave it running on http://localhost:3100 to look at
#   scripts/prod_check.sh --down     remove a stack left running by --keep
#
# It deploys nothing and never touches the development stack or its data.
set -euo pipefail
cd "$(dirname "$0")/.."

PROJECT=cadvisor-prodcheck
API_PORT="${API_PORT:-8100}"
WEB_PORT="${WEB_PORT:-3100}"
env_file="$(mktemp -t cadvisor-prodcheck.XXXXXX)"
compose() { docker compose -p "$PROJECT" -f docker-compose.prod.yml --env-file "$env_file" "$@"; }
remove() { compose down --volumes --remove-orphans >/dev/null 2>&1 || true; rm -f "$env_file"; }
secret() { openssl rand -hex 24; }

# Throwaway values, made here and deleted with the stack. ENVIRONMENT is
# "staging": production itself refuses http and localhost addresses.
cat > "$env_file" <<EOF
ENVIRONMENT=staging
POSTGRES_USER=cadvisor
POSTGRES_PASSWORD=$(secret)
POSTGRES_DB=cadvisor
MINIO_ROOT_USER=cadvisor-$(openssl rand -hex 4)
MINIO_ROOT_PASSWORD=$(secret)
JWT_SECRET=$(secret)
SESSION_SECRET=$(secret)
NEXTAUTH_SECRET=$(secret)
CORS_ORIGINS=http://localhost:${WEB_PORT}
FRONTEND_URL=http://localhost:${WEB_PORT}
NEXT_PUBLIC_API_URL=http://localhost:${API_PORT}
NEXT_PUBLIC_APP_URL=http://localhost:${WEB_PORT}
API_PORT=${API_PORT}
WEB_PORT=${WEB_PORT}
EOF
chmod 600 "$env_file"

if [ "${1:-}" = "--down" ]; then remove; echo "Removed."; exit 0; fi
[ "${1:-}" = "--keep" ] || trap remove EXIT

echo "== Building the production images"
compose build --quiet
echo "== Starting the stack"
compose up -d --wait --wait-timeout 240 >/dev/null 2>&1 || { compose logs --tail 60 >&2; echo "FAILED: the stack did not become healthy" >&2; exit 1; }

fail() { echo "FAILED: $1" >&2; compose logs --tail 40 api worker web >&2; exit 1; }
api="http://localhost:${API_PORT}"

echo "== Checking"
[ "$(curl -fsS "$api/health/ready" | python3 -c 'import json,sys; print(json.load(sys.stdin)["status"])')" = "ready" ] \
  || fail "the API is not ready"
echo "  API ready: database, Redis and storage answer"

curl -fsS -o /dev/null "http://localhost:${WEB_PORT}/" || fail "the web app does not answer"
echo "  web app answers"

[ "$(compose exec -T api id -un)" = "cadvisor" ] || fail "the API runs as root"
[ "$(compose exec -T web id -un)" = "node" ] || fail "the web app runs as root"
echo "  neither runs as root"

if compose exec -T api sh -c 'ls -a /app | grep -q "^\.env"' || compose exec -T web sh -c 'ls -a /app | grep -q "^\.env"'; then
  fail "an .env file is inside an image"
fi
echo "  no .env file inside the images"

[ "$(curl -s -o /dev/null -w '%{http_code}' "$api/docs")" = "404" ] || fail "the API documentation is public"
echo "  API documentation is not public"

# The main path, without a model: sign up, make a project, upload a drawing, let the worker read it
email="smoke-prodcheck-$(date +%s)@example.com"
password="Smoke-$(openssl rand -hex 6)-aA1!"
json() { python3 -c "import json,sys; print(json.load(sys.stdin)$1)"; }
token=$(curl -fsS -X POST "$api/api/v1/auth/register" -H 'content-type: application/json' \
  -d "{\"email\":\"$email\",\"password\":\"$password\",\"full_name\":\"Release Check\",\"organization_name\":\"Release Check\"}" \
  | json '["access_token"]') || fail "cannot register"
auth="authorization: Bearer $token"
project=$(curl -fsS -X POST "$api/api/v1/projects" -H "$auth" -H 'content-type: application/json' -d '{"name":"Check"}' | json '["id"]') \
  || fail "cannot create a project"
submission=$(curl -fsS -X POST "$api/api/v1/submissions" -H "$auth" -H 'content-type: application/json' \
  -d "{\"project_id\":\"$project\",\"name\":\"Check\"}" | json '["id"]') || fail "cannot create a submission"
echo "  sign-up, project and submission work (migrations ran)"

drawing="$(mktemp -t cadvisor-check.XXXXXX).dxf"
printf '0\nSECTION\n2\nENTITIES\n0\nLINE\n8\n0\n10\n0\n20\n0\n11\n5\n21\n0\n0\nENDSEC\n0\nEOF\n' > "$drawing"
file=$(curl -fsS -X POST "$api/api/v1/files/upload" -H "$auth" -F "submission_id=$submission" -F "file=@$drawing;type=application/dxf" | json '["id"]') \
  || fail "cannot upload a file"
rm -f "$drawing"
for _ in $(seq 1 30); do
  state=$(curl -fsS "$api/api/v1/submissions/$submission/processing-status" -H "$auth" | python3 -c '
import json, sys
files = json.load(sys.stdin).get("files", [])
print(files[0].get("processing_status", "") if files else "")')
  case "$state" in completed|processed|failed|error) break ;; esac
  sleep 2
done
case "$state" in completed|processed) echo "  the worker read an uploaded drawing" ;; *) fail "the worker did not process the upload (state: ${state:-none})" ;; esac

curl -fsS "$api/api/v1/files/$file/download" -H "$auth" | grep -q SECTION || fail "the stored file does not come back"
echo "  the stored file downloads again"

echo "== All checks passed."
if [ "${1:-}" = "--keep" ]; then
  echo "Left running: http://localhost:${WEB_PORT} (API $api). Remove it with scripts/prod_check.sh --down"
  echo "Its settings are in $env_file"
fi
