#!/usr/bin/env bash
# make start: MySQL -> analytics -> backend -> frontend, each started only if it is not already
# running, and each waited for until it answers (healthy) before the next one starts.
# Logs go to logs/<service>.log. Stop with `make stop`.
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
source "$ROOT_DIR/scripts/env_value.sh"
[ -f "$ROOT_DIR/.env" ] || { echo "No .env: run 'cp .env.example .env' and fill it in first."; exit 1; }
mkdir -p "$ROOT_DIR/logs"
MYSQL_BIN="${MYSQL_BIN:-/opt/homebrew/opt/mysql@8.4/bin}"

listening() { lsof -ti "tcp:$1" -sTCP:LISTEN >/dev/null 2>&1; }

# wait_for <name> <seconds> <command...>: retry the command once a second until it succeeds
wait_for() {
  local name=$1 secs=$2; shift 2
  for ((i = 0; i < secs; i++)); do
    if "$@" >/dev/null 2>&1; then echo "  $name is up (${i}s)"; return 0; fi
    sleep 1
  done
  echo "  $name did not become healthy in ${secs}s; see logs/ for details"; return 1
}

# Start a long-running make target in the background, detached from this shell. Every standard
# stream is redirected, so `make start` returns as soon as the services are healthy.
launch() { nohup make -s -C "$ROOT_DIR" "$1" < /dev/null > "$ROOT_DIR/logs/$2.log" 2>&1 & disown; }

# 1. MySQL (host/port from MYSQL_URL; 3307 by default, D44)
URL="$(env_value MYSQL_URL)"; HOSTPORT="${URL#jdbc:mysql://}"; HOSTPORT="${HOSTPORT%%/*}"
DB_HOST="${HOSTPORT%%:*}"; DB_PORT="${HOSTPORT##*:}"
# mysqladmin ping exits 0 whenever the server answers (even "access denied": no login is needed here)
mysql_up() { "$MYSQL_BIN/mysqladmin" -h "$DB_HOST" -P "$DB_PORT" --connect-timeout=2 ping >/dev/null 2>&1; }
echo "MySQL ($DB_HOST:$DB_PORT)"
if ! mysql_up; then
  if [ "$(uname -s)" = Darwin ]; then brew services start mysql@8.4 >/dev/null; else sudo service mysql start; fi
fi
wait_for MySQL 60 mysql_up

# 2. Analytics: /health with the internal key (sent on stdin, so it is not in the process list)
analytics_up() { printf 'X-Internal-Key: %s\n' "$(env_value ANALYTICS_INTERNAL_KEY)" \
  | curl -sf -o /dev/null -H @- http://127.0.0.1:8001/health; }
echo "Analytics (127.0.0.1:8001)"
listening 8001 || launch run-analytics analytics
wait_for Analytics 90 analytics_up

# 3. Backend: any answer from the API (401 without a token) means Spring Boot is up
backend_up() { [ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/api/auth/me)" = 401 ]; }
echo "Backend (127.0.0.1:8080)"
listening 8080 || launch run-backend backend
wait_for Backend 180 backend_up

# 4. Frontend
frontend_up() { curl -sf -o /dev/null http://localhost:5173/; }
echo "Frontend (localhost:5173)"
listening 5173 || launch run-frontend frontend
wait_for Frontend 60 frontend_up

echo
echo "FraudTrace is running: http://localhost:5173"
echo "Sign in as inv1 (password: SEED_INV1_PASSWORD in .env) or admin (SEED_ADMIN_PASSWORD in .env)."
