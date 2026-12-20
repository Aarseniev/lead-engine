#!/usr/bin/env bash
# Starts the real system (n8n, worker, Postgres, Redis, Caddy) next to stand-ins for the outside world
# and checks it end to end. Needs Docker and Python. Do not run it on a live server: it writes a test .env.
set -euo pipefail
cd "$(dirname "$0")/../.."
[ ! -f .env ] || { echo "There is already an .env here. This test needs an empty folder."; exit 1; }
export COMPOSE_FILE=docker-compose.yml:docker-compose.test.yml
failed() {
  docker compose ps -a; docker compose logs --tail 40 n8n n8n-worker mock mail
  curl -s http://127.0.0.1:8080/ | python3 -c 'import json,sys; s=json.load(sys.stdin); s["claude"]=len(s["claude"]); print(json.dumps(s, indent=1)[:9000])'
  docker compose exec -T db psql -U leads -c "select id,email,status,tries,claimed_until,next_at from crm.leads" -c "select id,lead_id,step,state from crm.messages" leads
  docker compose exec -T db psql -U postgres -At n8n -c "select e.id, e.status, w.name, left(d.data, 60000) from execution_entity e join execution_data d on d.\"executionId\"=e.id join workflow_entity w on w.id=e.\"workflowId\" where e.status<>'success' order by e.id desc limit 8" |
    python3 -c 'import re,sys
for l in sys.stdin: print(l[:60], sorted(set(re.findall(r"\"([^\"]*(?:rror|refused|ailed|nvalid|imeout|not found)[^\"]{0,200})\"", l)))[:12])'
}
trap 'code=$?; [ $code = 0 ] || failed; exit $code' EXIT
bash deploy/setup.sh
bash deploy/setup.sh | grep -q "already exists"
python3 tests/stack/prepare.py
docker compose up -d --quiet-pull
bash deploy/load.sh
bash deploy/load.sh | tee /dev/stderr | grep -q "8 of 8 workflows are on"      # loading twice must be safe
python3 tests/stack/check.py
docker compose logs n8n-worker | grep -qi "finished execution" && echo "the worker did the jobs"
echo "== memory"; docker stats --no-stream --format '{{.Name}} {{.MemUsage}}'
