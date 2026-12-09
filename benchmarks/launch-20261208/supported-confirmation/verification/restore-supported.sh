set -eu
test -f /workspace/staging/supported-confirmation-supervisor.json
test ! -e /workspace/staging/supported-restore-supervisor.json
test ! -e /workspace/staging/supported-restore.log
test -z "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader)"
export PYTHONPATH=/workspace/staging:/workspace/release-code-v49/opendde-competition/src:/workspace/release-code-v49/opendde-competition-api/src:/workspace/release-code-v49/opendde-competition/scripts
/workspace/staging/venv/bin/python - <<'RUN' > /workspace/staging/supported-restore.log 2>&1
from datetime import datetime,UTC
from pathlib import Path
import json,re,subprocess,time
root=Path('/workspace/staging')
supervisor=json.loads((root/'supported-confirmation-supervisor.json').read_text());campaign=supervisor['campaign']
assert re.fullmatch(r'model-[0-9a-f]{12}',campaign)
assert supervisor.get('finished_at')
assert supervisor['created_campaigns']==[campaign] and not supervisor['deadline_exceeded']
assert supervisor['plan_sha256']=='c9f4df39ba2e5bef7c5bf3e5396111a4ced5cf7b8549c50b50793214e4a158aa'
source=root/'evidence'/campaign
completion=json.loads((source/'completion-check.json').read_text())
assert completion['fresh_authenticated_claim_returned_no_job'] and completion['active_attempts']==completion['cleanup_pending']==0
assert all(row['state']=='finished' for row in json.loads((source/'history.json').read_text()))
assert json.loads((source/'gate.json').read_text())['evaluator']=='single-structure-v3'
assert json.loads((source/'scope.json').read_text())['scientific_gate_validated'] is False
commands=[
 ['/workspace/staging/venv/bin/python','/workspace/staging/audit-supported.py'],
 ['/workspace/staging/venv/bin/python','/workspace/release-code-v49/opendde-competition/scripts/staging_backup.py',campaign],
 ['/workspace/staging/venv/bin/python','/workspace/staging/verify-restored-interface-staging.py',campaign],
 ['/workspace/staging/venv/bin/python','/workspace/staging/private-integration-backup.py',campaign],
 ['/workspace/staging/venv/bin/python','/workspace/staging/archive-supported.py',campaign],
]
started=datetime.now(UTC).isoformat();deadline=time.monotonic()+1800;stages=[]
for command in commands:
    try:
        result=subprocess.run(command,timeout=max(1,deadline-time.monotonic()))
        stages.append({'script':Path(command[1]).name,'exit_code':result.returncode})
    except subprocess.TimeoutExpired:
        stages.append({'script':Path(command[1]).name,'timeout':True});break
    if result.returncode:break
receipt={'campaign':campaign,'started_at':started,'finished_at':datetime.now(UTC).isoformat(),'stages':stages,'complete':len(stages)==len(commands) and all(s.get('exit_code')==0 for s in stages),'original_rehearsal_exit_code':supervisor['execution_exit_code'],'scope':'Preserve first integration outcomes, restore both databases and every object, verify authenticated history and exact prepared-input/native artifact readback. Private full backup remains separate from data-only research S3.'}
(root/'supported-restore-supervisor.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt))
if not receipt['complete']:raise SystemExit(1)
RUN
