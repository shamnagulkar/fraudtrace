#!/usr/bin/env bash
# make demo-reset: wipes all cases, trace runs, notes, decisions, message evidence, reports (rows and
# PDF files) and audit rows from the DEMO database (users are kept), then re-creates the 40 seed
# cases with `make seed`. Asks for confirmation first. Needs analytics + backend running (make start).
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
source "$ROOT_DIR/scripts/env_value.sh"
MYSQL="${MYSQL_BIN:-/opt/homebrew/opt/mysql@8.4/bin}/mysql"

URL="$(env_value MYSQL_URL)"; HOSTPORT="${URL#jdbc:mysql://}"; DB="${HOSTPORT#*/}"; DB="${DB%%\?*}"
HOSTPORT="${HOSTPORT%%/*}"; DB_HOST="${HOSTPORT%%:*}"; DB_PORT="${HOSTPORT##*:}"
[[ "$DB" =~ ^[A-Za-z0-9_]+$ ]] || { echo "Cannot read the database name from MYSQL_URL"; exit 1; }

# The seed step needs both services: check before wiping anything.
curl -s -o /dev/null http://127.0.0.1:8001/health || { echo "Analytics is not running: run 'make start' first."; exit 1; }
[ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/api/auth/me)" = 401 ] \
  || { echo "Backend is not running: run 'make start' first."; exit 1; }

# MySQL credentials in a private temporary option file, so the password is never on a command line.
CNF="$(mktemp)"; chmod 600 "$CNF"; trap 'rm -f "$CNF"' EXIT
printf '[client]\nuser=%s\npassword=%s\nhost=%s\nport=%s\n' "$(env_value MYSQL_USER)" "$(env_value MYSQL_PASSWORD)" "$DB_HOST" "$DB_PORT" > "$CNF"
sql() { "$MYSQL" --defaults-extra-file="$CNF" -N "$DB" "$@"; }

TABLES="decisions notes message_evidence reports trace_runs cases audit_log"   # children before parents
echo "Demo database '$DB' on $DB_HOST:$DB_PORT currently holds:"
for t in $TABLES; do printf '  %-17s %s\n' "$t" "$(sql -e "SELECT count(*) FROM $t")"; done
echo "  users             $(sql -e "SELECT count(*) FROM users") (kept)"
printf 'This deletes all of the above (not users) and the report PDFs. Type RESET to continue: '
read -r answer || answer=""
[ "$answer" = RESET ] || { echo "Cancelled: nothing was changed."; exit 1; }

{
  for t in $TABLES; do echo "DELETE FROM $t;"; done
  for t in $TABLES; do echo "ALTER TABLE $t AUTO_INCREMENT = 1;"; done   # case refs start at FT-YYYY-0001 again
} | sql
REPORTS_DIR="$(env_value REPORTS_DIR)"; REPORTS_DIR="${REPORTS_DIR:-$ROOT_DIR/data/reports}"
rm -f "$REPORTS_DIR"/*.pdf
echo "Wiped. Re-creating the seed cases..."
cd "$ROOT_DIR" && make -s seed
