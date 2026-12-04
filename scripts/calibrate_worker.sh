set -euo pipefail
tar -xzf /workspace/competition-source.tar.gz -C /workspace/competition
cd /workspace/competition
.venv/bin/python scripts/run_real_calibration.py \
  > /workspace/contest-evidence/calibration.log 2>&1
