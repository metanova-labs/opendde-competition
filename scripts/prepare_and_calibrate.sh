set -euo pipefail
tar -xzf /workspace/competition-source.tar.gz -C /workspace/competition
bash /workspace/competition/scripts/prepare_panel.sh
bash /workspace/competition/scripts/calibrate_worker.sh
