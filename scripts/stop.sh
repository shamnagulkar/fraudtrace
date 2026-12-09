#!/usr/bin/env bash
# make stop: stops the frontend, backend and analytics services (whatever listens on their ports).
# MySQL keeps running (other tools may use it); stop it with: brew services stop mysql@8.4
set -uo pipefail
for entry in "Frontend:5173" "Backend:8080" "Analytics:8001"; do
  name="${entry%%:*}"; port="${entry##*:}"
  pids="$(lsof -ti "tcp:$port" -sTCP:LISTEN 2>/dev/null || true)"
  if [ -z "$pids" ]; then echo "$name ($port): not running"; continue; fi
  kill $pids 2>/dev/null
  for _ in $(seq 1 20); do lsof -ti "tcp:$port" -sTCP:LISTEN >/dev/null 2>&1 || break; sleep 0.5; done
  if lsof -ti "tcp:$port" -sTCP:LISTEN >/dev/null 2>&1; then kill -9 $pids 2>/dev/null; fi
  echo "$name ($port): stopped"
done
echo "MySQL is still running (stop it with: brew services stop mysql@8.4)."
