set -eu
test ! -e /workspace/staging/supported-preservation-watcher.json
test ! -e /workspace/staging/supported-preservation-watcher.log
python3 - <<'PYTHON' > /workspace/staging/supported-preservation-watcher.log 2>&1
from datetime import datetime,timezone
from pathlib import Path
import json,subprocess,time
root=Path('/workspace/staging');deadline=time.monotonic()+7200
status={'started_at':datetime.now(timezone.utc).isoformat(),'scope':'One-shot preservation after the single combined confirmation. No new inference, retry or rental.'}
while time.monotonic()<deadline:
 p=root/'supported-confirmation-supervisor.json'
 try:complete=p.exists() and bool(json.loads(p.read_text()).get('finished_at'))
 except json.JSONDecodeError:complete=False
 if complete:
  try:status['restore_exit_code']=subprocess.run(['bash',str(root/'restore-supported.sh')],timeout=1900).returncode
  except subprocess.TimeoutExpired:status['error']='Preservation exceeded its deadline'
  break
 time.sleep(30)
else:status['error']='Combined confirmation did not finish within the preservation wait bound'
status['finished_at']=datetime.now(timezone.utc).isoformat()
(root/'supported-preservation-watcher.json').write_text(json.dumps(status,indent=2)+'\n')
print(json.dumps(status))
PYTHON
