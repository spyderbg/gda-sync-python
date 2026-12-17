#!/usr/bin/env bash
# Stop the development frontend: python scripts/dev.py stop frontend.
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/dev_env.sh"
exec "$python" scripts/dev.py stop frontend "$@"
