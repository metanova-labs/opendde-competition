set -euo pipefail
tar -xzf /workspace/competition-source.tar.gz -C /workspace/competition
cd /workspace/competition
.venv/bin/python scripts/run_gpu_isolation.py > /workspace/contest-evidence/gpu-isolation.log 2>&1
