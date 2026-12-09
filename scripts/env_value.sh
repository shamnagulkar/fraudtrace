# Shared helper for the scripts: read ONE key from .env without sourcing it (values are data, not code).
# A key that is not in .env gives an empty value (not an error, which would stop a `set -e` script).
env_value() { { grep -E "^$1=" "$ROOT_DIR/.env" || true; } | head -1 | cut -d= -f2-; }
