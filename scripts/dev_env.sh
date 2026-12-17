# Sourced by the start_* and stop_* scripts: the environment of the PyCharm run configuration
# (.run/egt-gday-sync.run.xml) and the project's Python. Not meant to be run on its own.
project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_dir"
export PORT=3457
export VITE_PORT=5174
export EGT_GDA_SYNC_DEV=1
export PYTHONUNBUFFERED=1
if [[ -x "$project_dir/.venv/bin/python" ]]; then
  python="$project_dir/.venv/bin/python"
else
  python="$(command -v python3 || command -v python)"
fi
