set -euo pipefail
mkdir -p /workspace/competition
tar -xzf /workspace/competition-source.tar.gz -C /workspace/competition
cd /workspace/competition
export UV_CACHE_DIR=/workspace/uv-cache
/workspace/tools/bin/uv sync --frozen --group dev
export CONTEST_DOCKER_IMAGE
CONTEST_DOCKER_IMAGE=$(docker image inspect python:3.12-slim --format '{{.Id}}')
.venv/bin/pytest -q --junitxml=/workspace/contest-evidence/tests.xml > /workspace/contest-evidence/tests.log 2>&1
cat /workspace/contest-evidence/tests.log
