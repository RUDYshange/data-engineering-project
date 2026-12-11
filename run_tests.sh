
#!/usr/bin/env bash

# Stop the script if a command fails.
set -euo pipefail

# Get the project root directory.
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Run tests from the project root.
cd "$PROJECT_ROOT"

if [ -n "${VIRTUAL_ENV:-}" ] && [ -x "${VIRTUAL_ENV}/bin/python" ]; then
    PYTHON=("${VIRTUAL_ENV}/bin/python")
elif [ -n "${VIRTUAL_ENV:-}" ] && [ -x "${VIRTUAL_ENV}/Scripts/python.exe" ]; then
    PYTHON=("${VIRTUAL_ENV}/Scripts/python.exe")
elif command -v py.exe >/dev/null 2>&1; then
    PYTHON=(py.exe)
elif command -v py >/dev/null 2>&1; then
    PYTHON=(py)
elif command -v python3 >/dev/null 2>&1; then
    PYTHON=(python3)
elif command -v python >/dev/null 2>&1; then
    PYTHON=(python)
else
    echo "Python was not found in PATH." >&2
    exit 127
fi

# Check style for the shared logging utility and its focused test.
"${PYTHON[@]}" -m flake8 \
    shared/json_logging.py \
    tests/test_json_logging.py \
    scripts/register_debezium_connector.py \
    tests/test_debezium_registration.py \
    tests/test_debezium_integration.py \
    hvs/metrics.py \
    hvs/health.py \
    tests/test_worker_observability.py

# Run all automated tests.
"${PYTHON[@]}" -m pytest -v
