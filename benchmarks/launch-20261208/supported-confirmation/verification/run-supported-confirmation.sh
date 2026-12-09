set -eu
test ! -e /workspace/staging/supported-confirmation-start.json
test ! -e /workspace/staging/supported-confirmation-supervisor.json
test -z "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader)"
export PYTHONPATH=/workspace/release-code-v49/opendde-competition/src:/workspace/release-code-v49/opendde-competition-api/src:/workspace/release-code-v49/opendde-competition/scripts
export OPENBLAS_NUM_THREADS=2
export OMP_NUM_THREADS=2
/workspace/staging/venv/bin/python - <<'RUN' > /workspace/staging/supported-confirmation.log 2>&1
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,signal,subprocess,time
from opendde_competition.codec import digest

workspace=Path('/workspace');root=workspace/'supported-confirmation-v1';staging=workspace/'staging'
plan=json.loads((root/'plan.json').read_text())
assert digest(plan)=='c9f4df39ba2e5bef7c5bf3e5396111a4ced5cf7b8549c50b50793214e4a158aa'
assert plan['batch']==[24,24] and plan['submissions']==['fast'] and plan['maximum_executions']==7
preparation=json.loads((staging/'supported-preparation.json').read_text())
assert preparation['prepare_exit_code']==0 and not preparation.get('error')
assert all(v==0 for v in json.loads((staging/'supported-source-tests.json').read_text())['checks'].values())
manifest=json.loads((root/'source-manifest.json').read_text())
assert manifest['sha256']=='6d189f988fe8ebcf39bbf61a1180f6167e9fc41c2f626347bc090adeb8953e39'
for row in manifest['files']:
 path=workspace/'release-code-v49'/row['path']
 with path.open('rb') as stream:assert hashlib.file_digest(stream,'sha256').hexdigest()==row['sha256']
for path,key in ((root/'cases.json','cases_sha256'),(root/'source-manifest.json','source_manifest_sha256'),(workspace/'expanded-topology/prepared/experimental.jsonl','native_sha256')):
 with path.open('rb') as stream:assert hashlib.file_digest(stream,'sha256').hexdigest()==plan[key]
assert digest(json.loads((root/'gate.json').read_text()))==plan['gate_sha256']
assert time.time()<datetime.fromisoformat('2026-12-09T14:30:00+00:00').timestamp()
code=workspace/'release-code-v49/opendde-competition/scripts'
command=['/workspace/staging/venv/bin/python',str(code/'staging_e2e.py'),'--model-panel',str(root/'cases.json'),'--candidate-gate',str(root/'gate.json'),'--test-contract-approval','--experimental',str(workspace/'expanded-topology/prepared/experimental.jsonl'),'--slow-incumbent','--model-submissions','fast','--batch','24','24']
evidence=staging/'evidence';before={p.name for p in evidence.glob('model-*') if p.is_dir()}
receipt={'started_at':datetime.now(timezone.utc).isoformat(),'plan_sha256':digest(plan),'source_sha256':manifest['sha256'],'scope':plan['purpose'],'scientific_gate_validated_before_rehearsal':False}
(staging/'supported-confirmation-start.json').write_text(json.dumps(receipt,indent=2)+'\n')
process=subprocess.Popen(command,start_new_session=True)
timed_out=False
try:status=process.wait(timeout=plan['execution_deadline_seconds'])
except subprocess.TimeoutExpired:
 timed_out=True;process.send_signal(signal.SIGINT)
 try:status=process.wait(timeout=180)
 except subprocess.TimeoutExpired:process.kill();status=process.wait()
created={p.name for p in evidence.glob('model-*') if p.is_dir()}-before
receipt.update(campaign=next(iter(created)) if len(created)==1 else None,created_campaigns=sorted(created),execution_finished_at=datetime.now(timezone.utc).isoformat(),execution_exit_code=status,deadline_exceeded=timed_out)
(staging/'supported-confirmation-supervisor.json').write_text(json.dumps(receipt,indent=2)+'\n')
if len(created)==1 and (evidence/receipt['campaign']/'result.json').exists() and not timed_out:
 command=['/workspace/staging/venv/bin/python',str(code/'rehearsal_confirmation.py'),str(root),str(evidence/receipt['campaign']),str(workspace/'expanded-topology/prepared/experimental.jsonl'),str(root/'report.json')]
 try:receipt['analysis_exit_code']=subprocess.run(command,timeout=1200).returncode
 except subprocess.TimeoutExpired:receipt['analysis_timeout']=True
 if (root/'report.json').exists():receipt['numerical_accepted']=json.loads((root/'report.json').read_text())['accepted']
receipt['finished_at']=datetime.now(timezone.utc).isoformat()
(staging/'supported-confirmation-supervisor.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt),flush=True)
if timed_out or status or receipt.get('analysis_exit_code')!=0 or not receipt.get('numerical_accepted'):raise SystemExit(status or 1)
RUN
