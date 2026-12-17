#!/usr/bin/env bash
# Start the development frontend: python scripts/dev.py start frontend.
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/dev_env.sh"
exec "$python" scripts/dev.py start frontend "$@"
