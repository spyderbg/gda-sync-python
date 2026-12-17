#!/usr/bin/env bash
# Start the development backend: python scripts/dev.py start backend. Options such as --no-open reach the backend.
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/dev_env.sh"
exec "$python" scripts/dev.py start backend "$@"
