python3 - <<'PY'
import json
from pathlib import Path
p=Path('/workspace/contest-evidence/calibration/worker/last-failure.private.json')
if p.exists():
 d=json.loads(p.read_text()); print(d['error']); print(d['stderr'][-12000:])
else: print('No saved failure')
PY
tail -n 8 /workspace/contest-evidence/calibration.log
