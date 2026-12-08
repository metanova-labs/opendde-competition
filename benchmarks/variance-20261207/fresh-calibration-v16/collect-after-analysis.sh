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
while True:
 complete=[]
 for count in (8,12,16,20):
  folder=Path('/workspace/staging/evidence')/f'paired-{count}-v3'
  rows=[json.loads(p.read_text()) for p in folder.glob('*.json') if p.name!='scope.json']
  complete.append(len(rows)==24 and all(len(row['comparisons'])==29 for row in rows))
 active=[]
 for process in Path('/proc').iterdir():
  if not process.name.isdecimal():continue
  try:args=(process/'cmdline').read_bytes().split(b'\0')
  except (FileNotFoundError,PermissionError):continue
  if any(a.endswith((b'/analyze_equivalence.py',b'/summarize_paired_variance.py')) for a in args):active.append(int(process.name))
 if all(complete) and not active:break
 if datetime.now(timezone.utc)>datetime.fromisoformat('2026-12-08T10:00:00+00:00'):raise TimeoutError('CPU analysis completion deadline before timing collection')
 time.sleep(30)

CHECK
python3 - <<'PRESERVE_ANALYSES'
from pathlib import Path
from datetime import datetime,timezone
import gzip,hashlib,json,tarfile,time
archive=Path('/workspace/staging/paired-analyses-v12.tar.gz')
with tarfile.open(archive,'w:gz') as tar:
 for count in (8,12,16,20):
  root=Path('/workspace/staging/evidence')/f'paired-{count}-v3'
  reports={p.stem:json.loads(p.read_text()) for p in root.glob('*.json')}
  cases=[r for r in reports.values() if 'comparisons' in r]
  assert len(cases)==24 and all(len(r['comparisons'])==29 for r in cases)
  output=archive.parent/f'paired-{count}-v3.json.gz'
  output.write_bytes(gzip.compress(json.dumps(reports,sort_keys=True,separators=(',',':')).encode(),mtime=0))
  tar.add(output,arcname=output.name)
  tar.add(root/'sources',arcname=f'paired-{count}-sources')
  tar.add(root.with_suffix('.log'),arcname=f'paired-{count}.log')
sha=hashlib.sha256(archive.read_bytes()).hexdigest()
Path('/workspace/staging/evidence/paired-analyses-archive.json').write_text(json.dumps({'sha256':sha,'bytes':archive.stat().st_size},indent=2)+'\n')
ack=Path('/workspace/staging/evidence/paired-analyses-preserved.json')
while not ack.exists():
 if datetime.now(timezone.utc)>datetime.fromisoformat('2026-12-08T10:00:00+00:00'):raise TimeoutError('Local analysis preservation acknowledgement deadline')
 time.sleep(10)
assert json.loads(ack.read_text())=={'sha256':sha,'local_sha_verified':True}
protocol=Path('/workspace/fresh-calibration/prepared/protocol.json')
Path('/workspace/staging/evidence/fresh-timing-start.json').write_text(json.dumps({'started_at':datetime.now(timezone.utc).isoformat(),'paired_analyses_complete':True,'analysis_archive_sha256':sha,'analysis_archive_preserved_off_host':True,'protocol_sha256':hashlib.sha256(protocol.read_bytes()).hexdigest()},indent=2)+'\n')
PRESERVE_ANALYSES
test -z "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader)"
code=/workspace/release-code-v16/opendde-competition
/workspace/staging/venv/bin/python "$code/scripts/validate_equivalence.py" collect /workspace/fresh-calibration --assets /workspace/contest-assets --deadline 2026-12-08T21:00:00+00:00 > /workspace/staging/evidence/fresh-calibration-v16.log 2>&1
/workspace/staging/venv/bin/python "$code/scripts/archive_study.py" /workspace/fresh-calibration fresh-containers /workspace/staging/archives/fresh-calibration > /workspace/staging/evidence/archive-fresh-calibration-v16.log 2>&1
/workspace/staging/venv/bin/python /workspace/staging/fresh-analyses-v16.py
