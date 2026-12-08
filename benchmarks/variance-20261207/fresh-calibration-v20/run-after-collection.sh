set -eu
python3 - <<'CHECK_CALIBRATION_COMPLETE'
from datetime import datetime,timezone
from pathlib import Path
import json,time
while True:
 complete=Path('/workspace/fresh-calibration/complete.json').exists()
 archived=Path('/workspace/staging/archives/fresh-calibration/manifest.json').exists()
 supersession=Path('/workspace/staging/evidence/fresh-analysis-supersession-v20.json')
 if supersession.exists():
  record=json.loads(supersession.read_text())
  assert record['collection_source_changed'] is False and record['old_analysis_started'] is False
  assert record['collection_protocol_sha256']=='da4e56d03661b13bb5fd1653975f50097cccf377a669d1431e8fdc4b0c8cf6d5'
 active=[]
 for process in Path('/proc').iterdir():
  if not process.name.isdecimal():continue
  try:args=(process/'cmdline').read_bytes().split(b'\0')
  except (FileNotFoundError,PermissionError):continue
  if any(a.endswith(b'/analyze_equivalence.py') for a in args):active.append(int(process.name))
 if complete and archived and supersession.exists() and not active:break
 if datetime.now(timezone.utc)>datetime.fromisoformat('2026-12-09T04:00:00+00:00'):raise TimeoutError('Original calibration collection or analysis incomplete')
 time.sleep(30)
CHECK_CALIBRATION_COMPLETE
test -z "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader)"
test -z "$(docker ps -aq --filter label=opendde.contest=worker)"
python3 - <<'EXTRACT_VERIFIED_SOURCE'
from pathlib import Path
import hashlib,json,tarfile
archive=Path('/workspace/staging/code-v20.tar.gz')
assert hashlib.sha256(archive.read_bytes()).hexdigest()=='d0fa4288bcc605510d00e4dc7c9f0e957e9bc9a27c84d4e4ba74a3ca5f22ce2e'
manifest=json.loads(Path('/workspace/staging/code-v20-source.json').read_text())
assert manifest['archive_sha256']=='d0fa4288bcc605510d00e4dc7c9f0e957e9bc9a27c84d4e4ba74a3ca5f22ce2e'
root=Path('/workspace/release-code-v20');root.mkdir(exist_ok=False)
with tarfile.open(archive) as tar:tar.extractall(root,filter='data')
assert {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}==set(manifest['files'])
assert all(hashlib.sha256((root/name).read_bytes()).hexdigest()==sha for name,sha in manifest['files'].items())
EXTRACT_VERIFIED_SOURCE
mkdir /workspace/staging/evidence/service-v20
/workspace/staging/venv/bin/python /workspace/staging/run-service-tests-v20.py > /workspace/staging/evidence/service-v20/orchestration.log 2>&1
export PYTHONPATH=/workspace/release-code-v20/opendde-competition/src
export OPENBLAS_NUM_THREADS=2
export OMP_NUM_THREADS=2
/workspace/staging/venv/bin/python /workspace/staging/fresh-analyses-v20.py > /workspace/staging/evidence/fresh-analyses-v20.log 2>&1
/workspace/staging/venv/bin/python /workspace/release-code-v20/opendde-competition/scripts/select_equivalence.py /workspace/fresh-calibration /workspace/staging/evidence /workspace/staging/evidence/calibration-selection-v20 --feature-version 4 --reanalyze-calibration > /workspace/staging/evidence/calibration-selection-v20.log 2>&1
