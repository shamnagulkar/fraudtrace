#!/usr/bin/env bash
# `make env`: create .env from .env.example, replacing every `change-me…` value with a fresh random
# secret (openssl rand -hex 32). Refuses to overwrite an existing .env. No secret is ever printed.
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
[ -f "$ROOT_DIR/.env" ] && { echo ".env already exists: kept as it is (delete it first to make a new one)."; exit 0; }
umask 077                                    # .env is readable only by you
while IFS= read -r line || [ -n "$line" ]; do
  if [[ "$line" =~ ^([A-Z0-9_]+)=change-me ]]; then
    echo "${BASH_REMATCH[1]}=$(openssl rand -hex 32)"
  else
    echo "$line"
  fi
done < "$ROOT_DIR/.env.example" > "$ROOT_DIR/.env"
git -C "$ROOT_DIR" check-ignore -q .env || { echo "WARNING: .env is not git-ignored!"; exit 1; }
echo "OK: .env created with random secrets (git-ignored). Login passwords are the SEED_*_PASSWORD lines in .env."
