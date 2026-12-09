set -eu
test ! -e /workspace/staging/integration-controls-supervisor.json
test ! -e /workspace/staging/integration-controls.log
test -z "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader)"
export PYTHONPATH=/workspace/release-code-v47/opendde-competition/src:/workspace/release-code-v47/opendde-competition-api/src:/workspace/release-code-v47/opendde-competition/scripts
export OPENBLAS_NUM_THREADS=2
export OMP_NUM_THREADS=2
/workspace/staging/venv/bin/python - <<'RUN' > /workspace/staging/integration-controls.log 2>&1
from datetime import datetime,UTC
from pathlib import Path
import hashlib,json,signal,subprocess,time
root=Path('/workspace/staging')
plan_path=root/'integration-controls-plan.json';plan=json.loads(plan_path.read_text())
assert plan['scientific_gate_validated'] is False and plan['batch']==[6,6] and plan['submissions']==['fast','slow','bad']
panel=root/'targeted-controls/cases.json';gate=Path('/workspace/release-confirmation-v1/gate.json');native=Path('/workspace/expanded-topology/prepared/experimental.jsonl')
for path,key in ((panel,'panel_sha256'),(gate,'gate_sha256'),(native,'native_sha256')):
 with path.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==plan[key]
script=Path('/workspace/release-code-v47/opendde-competition/scripts/staging_e2e.py')
assert hashlib.sha256(script.read_bytes()).hexdigest()==json.loads((root/'integration-approval-guards.json').read_text())['source_sha256']
assert datetime.now(UTC).timestamp()<datetime.fromisoformat('2026-12-09T14:00:00+00:00').timestamp()
command=['/workspace/staging/venv/bin/python',str(script),'--model-panel',str(panel),'--candidate-gate',str(gate),'--test-contract-approval','--experimental',str(native),'--slow-incumbent','--model-submissions',*plan['submissions'],'--batch','6','6']
evidence=root/'evidence';before={p.name for p in evidence.glob('model-*') if p.is_dir()}
receipt={'started_at':datetime.now(UTC).isoformat(),'plan_sha256':hashlib.sha256(plan_path.read_bytes()).hexdigest(),'scientific_gate_validated':False,'scope':plan['scope']}
(root/'integration-controls-start.json').write_text(json.dumps(receipt,indent=2)+'\n')
process=subprocess.Popen(command,start_new_session=True)
timed_out=False
try:status=process.wait(timeout=plan['deadline_seconds'])
except subprocess.TimeoutExpired:
 timed_out=True;process.send_signal(signal.SIGINT)
 try:status=process.wait(timeout=180)
 except subprocess.TimeoutExpired:process.kill();status=process.wait()
created={p.name for p in evidence.glob('model-*') if p.is_dir()}-before
receipt.update(campaign=next(iter(created)) if len(created)==1 else None,created_campaigns=sorted(created),finished_at=datetime.now(UTC).isoformat(),exit_code=status,deadline_exceeded=timed_out)
(root/'integration-controls-supervisor.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt),flush=True)
if timed_out or status:raise SystemExit(status or 1)
RUN
