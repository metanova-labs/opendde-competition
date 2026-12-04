set -euo pipefail
rm -f /workspace/contest-evidence/VALIDATION_COMPLETE
tar -xzf /workspace/competition-source.tar.gz -C /workspace/competition
cd /workspace/competition
export UV_CACHE_DIR=/workspace/uv-cache
/workspace/tools/bin/uv sync --frozen --group dev
export CONTEST_DOCKER_IMAGE
CONTEST_DOCKER_IMAGE=$(docker image inspect python:3.12-slim --format '{{.Id}}')
.venv/bin/pytest -q --junitxml=/workspace/contest-evidence/tests.xml > /workspace/contest-evidence/tests.log 2>&1
.venv/bin/python scripts/run_mock_e2e.py > /workspace/contest-evidence/mock-e2e.log 2>&1
.venv/bin/python scripts/analyze_calibration.py /workspace/contest-evidence/calibration > /workspace/contest-evidence/calibration-analysis.log 2>&1
touch /workspace/contest-evidence/VALIDATION_COMPLETE
