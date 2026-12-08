set -eu
export PYTHONPATH=/workspace/release-code-v16/opendde-competition/src
export OPENBLAS_NUM_THREADS=2
export OMP_NUM_THREADS=2
python3 - <<'CHECK'
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,time
protocol=Path('/workspace/fresh-calibration/prepared/protocol.json')
assert hashlib.sha256(protocol.read_bytes()).hexdigest()=='da4e56d03661b13bb5fd1653975f50097cccf377a669d1431e8fdc4b0c8cf6d5'
assert json.loads(Path('/workspace/staging/evidence/service-v16/evaluator-tests.json').read_text())['exit_code']==0
resource=Path('/workspace/contest-evidence/model-envelope-v15/result.json')
cleanup=Path('/workspace/contest-evidence/gpu-isolation.json')
while True:
 if Path('/workspace/contest-evidence/model-envelope-v15/failure.json').exists():raise RuntimeError('Resource acceptance failed; collection will not start')
 if resource.exists() and cleanup.exists() and cleanup.stat().st_mtime>resource.stat().st_mtime:break
 if datetime.now(timezone.utc)>datetime.fromisoformat('2026-12-08T10:00:00+00:00'):raise TimeoutError('Hardware acceptance deadline')
 time.sleep(30)
assert json.loads(resource.read_text())['status']=='passed'
r=json.loads(cleanup.read_text())
assert r['broad_cleanup_check_passed'] and r['cross_context_canary_bytes']==4*1024**3
assert len(r['records'])==11
CHECK
test -z "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader)"
code=/workspace/release-code-v16/opendde-competition
/workspace/staging/venv/bin/python "$code/scripts/validate_equivalence.py" collect /workspace/fresh-calibration --assets /workspace/contest-assets --deadline 2026-12-08T21:00:00+00:00 > /workspace/staging/evidence/fresh-calibration-v16.log 2>&1
/workspace/staging/venv/bin/python "$code/scripts/archive_study.py" /workspace/fresh-calibration fresh-containers /workspace/staging/archives/fresh-calibration > /workspace/staging/evidence/archive-fresh-calibration-v16.log 2>&1
/workspace/staging/venv/bin/python /workspace/staging/fresh-analyses-v16.py
