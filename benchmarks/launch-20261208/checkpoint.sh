set -eu
python3 - <<'CHECKPOINT'
import fcntl, hashlib, json, os, signal, subprocess, time
from datetime import datetime, timezone
from pathlib import Path

root = Path('/workspace/fresh-calibration')
receipt = Path('/workspace/staging/evidence/revised-launch-checkpoint.json')
assert not receipt.exists()
protocol_sha = hashlib.sha256((root/'prepared/protocol.json').read_bytes()).hexdigest()
assert protocol_sha == 'da4e56d03661b13bb5fd1653975f50097cccf377a669d1431e8fdc4b0c8cf6d5'

def process(pid):
    p = Path('/proc')/str(pid)
    try:
        fields = dict(line.split(':', 1) for line in (p/'status').read_text().splitlines() if ':' in line)
        return {'pid':pid, 'ppid':int(fields['PPid']), 'state':fields['State'].strip(), 'command':(p/'cmdline').read_bytes()}
    except FileNotFoundError:
        return None

cancelled=[]
for pid, marker in ((352593,b'CHECK_CALIBRATION_COMPLETE'),(391056,b'calibration-selection-v21/selection.json')):
    parent=process(pid)
    assert parent and marker in parent['command'] and parent['state'][0] != 'Z', (pid,'identity changed')
    children=[p for path in Path('/proc').iterdir() if path.name.isdecimal() and (p:=process(int(path.name))) and p['ppid']==pid]
    assert children and all(p['command'].startswith(b'python3\x00-\x00') for p in children), 'Queued stage already advanced'
    os.kill(pid,signal.SIGSTOP)
    for p in children: os.kill(p['pid'],signal.SIGTERM)
    os.kill(pid,signal.SIGTERM)
    os.kill(pid,signal.SIGCONT)
    cancelled.append({'wrapper_pid':pid,'waiting_children':[p['pid'] for p in children]})

fd=os.open('/tmp/opendde-contest-docker.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
deadline=time.monotonic()+600
while True:
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        break
    except BlockingIOError:
        if time.monotonic()>deadline: raise TimeoutError('Active execution has not finished; collector left intact')
        time.sleep(.1)
acquired=datetime.now(timezone.utc).isoformat()
while (p:=process(296656)) and p['state'][0]!='Z':
    if time.monotonic()>deadline: raise TimeoutError('Collector has not closed after boundary lock')
    time.sleep(.5)
assert not (root/'complete.json').exists(), 'Do not mislabel partial study complete'
failures=[{'name':p.name,**json.loads(p.read_text())} for p in (root/'calls').glob('*.failure.json')]
assert len(failures)==1 and failures[0]['reason']=='Another process owns the Docker evaluation worker', failures
gpu=subprocess.check_output(['nvidia-smi','--query-compute-apps=pid','--format=csv,noheader'],text=True).strip()
containers=subprocess.check_output(['docker','ps','-aq','--filter','label=opendde.contest=worker'],text=True).strip()
assert not gpu and not containers, 'Cleanup not confirmed'
rows=[]
for p in sorted((root/'calls').glob('*.json')):
    if p.name.endswith(('.started.json','.failure.json')): continue
    row=json.loads(p.read_text()); raw=p.with_suffix('.json.gz')
    with raw.open('rb') as stream: sha=hashlib.file_digest(stream,'sha256').hexdigest()
    assert sha==row['output_sha256']
    rows.append({'receipt':p.name,'receipt_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'output':raw.name,'output_sha256':sha,'bytes':raw.stat().st_size,'cases':row['cases']})
record={'status':'administratively_stopped_at_completed_execution_boundary','reason':'User approved simpler one-prediction launch plan; retain partial ensemble research without further collection','recorded_at':datetime.now(timezone.utc).isoformat(),'lock_acquired_at':acquired,'protocol_sha256':protocol_sha,'cancelled_waiters':cancelled,'completed_executions':len(rows),'completed_target_calls':sum(len(r['cases']) for r in rows),'completed_target_structures':5*sum(len(r['cases']) for r in rows),'outputs':rows,'administrative_failure':failures,'gpu_idle':True,'worker_containers_removed':True,'untouched_holdout_started':Path('/workspace/final-validation').exists(),'collection_source_changed':False}
receipt.write_text(json.dumps(record,indent=2)+'\n')
(root/'administrative-stop.json').write_text(json.dumps(record,indent=2)+'\n')
os.close(fd)
print(json.dumps({k:v for k,v in record.items() if k not in ('outputs','administrative_failure')}))
CHECKPOINT
