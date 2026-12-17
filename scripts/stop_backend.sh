#!/usr/bin/env bash
# Stop the development backend: python scripts/dev.py stop backend.
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/dev_env.sh"
exec "$python" scripts/dev.py stop backend "$@"
