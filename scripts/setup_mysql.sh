#!/usr/bin/env bash
# Create the FraudTrace databases and the app user in the local MySQL 8.4 (run once: `make db-setup`).
# - databases: fraudtrace (the app) and fraudtrace_test (backend tests; D44)
# - user: MYSQL_USER from .env, password MYSQL_PASSWORD from .env, only from this machine
# Asks for the MySQL root password interactively. No secret is printed or put on a command line.
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
MYSQL="${MYSQL_BIN:-/opt/homebrew/opt/mysql@8.4/bin}/mysql"
[ -f "$ROOT_DIR/.env" ] || { echo "No .env: run 'cp .env.example .env' and fill it in first."; exit 1; }

# Read only the two keys we need from .env (do not 'source' it: values are data, not shell code).
env_value() { grep -E "^$1=" "$ROOT_DIR/.env" | head -1 | cut -d= -f2-; }
APP_USER="$(env_value MYSQL_USER)"
APP_PASSWORD="$(env_value MYSQL_PASSWORD)"
[[ "$APP_USER" =~ ^[A-Za-z0-9_]+$ ]] || { echo "MYSQL_USER in .env must be letters, digits or _"; exit 1; }
[[ "$APP_PASSWORD" =~ ^[A-Za-z0-9]{16,}$ ]] || { echo "MYSQL_PASSWORD in .env must be >= 16 letters/digits (openssl rand -hex 32)"; exit 1; }

# Host and port from MYSQL_URL (jdbc:mysql://HOST:PORT/fraudtrace); 3307 by default (D44).
URL="$(env_value MYSQL_URL)"
HOSTPORT="${URL#jdbc:mysql://}"; HOSTPORT="${HOSTPORT%%/*}"
HOST="${HOSTPORT%%:*}"; PORT="${HOSTPORT##*:}"
ROOT_ARGS=(-uroot -h "$HOST" -P "$PORT")
# A fresh Homebrew MySQL has a passwordless root (local only); otherwise ask for the password.
if ! "$MYSQL" "${ROOT_ARGS[@]}" -e "SELECT 1" >/dev/null 2>&1; then ROOT_ARGS+=(-p); fi

# The SQL goes to mysql on stdin, so the password never appears in the process list.
"$MYSQL" "${ROOT_ARGS[@]}" <<SQL
CREATE DATABASE IF NOT EXISTS fraudtrace CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE DATABASE IF NOT EXISTS fraudtrace_test CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE USER IF NOT EXISTS '${APP_USER}'@'localhost' IDENTIFIED BY '${APP_PASSWORD}';
CREATE USER IF NOT EXISTS '${APP_USER}'@'127.0.0.1' IDENTIFIED BY '${APP_PASSWORD}';
ALTER USER '${APP_USER}'@'localhost' IDENTIFIED BY '${APP_PASSWORD}';
ALTER USER '${APP_USER}'@'127.0.0.1' IDENTIFIED BY '${APP_PASSWORD}';
GRANT ALL PRIVILEGES ON fraudtrace.* TO '${APP_USER}'@'localhost', '${APP_USER}'@'127.0.0.1';
GRANT ALL PRIVILEGES ON fraudtrace_test.* TO '${APP_USER}'@'localhost', '${APP_USER}'@'127.0.0.1';
FLUSH PRIVILEGES;
SQL
echo "OK: databases fraudtrace and fraudtrace_test, user ${APP_USER} (password from .env)."
