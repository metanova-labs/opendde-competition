set -eu
python3 - <<'WAIT'
from pathlib import Path
from datetime import datetime,timezone
import json,time
root=Path('/workspace/staging/evidence')
while not (root/'calibration-selection-v21/selection.json').exists():
 if datetime.now(timezone.utc)>datetime.fromisoformat('2026-12-09T04:00:00+00:00'):raise TimeoutError('Calibration analysis has not finished')
 time.sleep(30)
for name in ('service-tests.json','evaluator-tests.json'):
 assert json.loads((root/'service-v21'/name).read_text())['exit_code']==0
WAIT
test -z "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader)"
/workspace/staging/venv/bin/python /workspace/staging/check-service-image-v21.py > /workspace/staging/evidence/service-images-v21.log 2>&1
