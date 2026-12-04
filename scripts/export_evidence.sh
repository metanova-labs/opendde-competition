set -euo pipefail
tar -xzf /workspace/competition-source.tar.gz -C /workspace/competition
cd /workspace/competition
export CONTEST_DOCKER_IMAGE
CONTEST_DOCKER_IMAGE=$(docker image inspect python:3.12-slim --format '{{.Id}}')
.venv/bin/pytest -q --junitxml=/workspace/contest-evidence/tests.xml > /workspace/contest-evidence/tests.log 2>&1
.venv/bin/python scripts/analyze_calibration.py /workspace/contest-evidence/calibration > /workspace/contest-evidence/calibration-analysis.log 2>&1
docker image inspect aurekaresearch/opendde:v2 --format '{{json .RepoDigests}}' > /workspace/contest-evidence/image-digests.json
docker run --rm --network=none --entrypoint /opt/python/current/bin/python aurekaresearch/opendde:v2 -m pip freeze > /workspace/contest-evidence/reference-packages.txt
docker run --rm --network=none --mount type=bind,src=/workspace/OpenDDE,dst=/source,readonly --entrypoint /opt/python/current/bin/python aurekaresearch/opendde:v2 -c '
import hashlib,json
from pathlib import Path
import runner.inference
installed=Path(runner.inference.__file__).resolve().parents[1]
compared,missing,mismatched=0,[],[]
for folder in ("runner","opendde"):
    for source in (Path("/source")/folder).rglob("*.py"):
        relative=source.relative_to("/source"); target=installed/relative
        if not target.exists(): missing.append(str(relative)); continue
        compared+=1
        if hashlib.sha256(source.read_bytes()).digest()!=hashlib.sha256(target.read_bytes()).digest(): mismatched.append(str(relative))
print(json.dumps({"source_commit":"19bd569566c62e19879f1fd7cf77b55490336b69","installed_root":str(installed),"compared":compared,"missing":missing,"mismatched":mismatched}))
' > /workspace/contest-evidence/source-verification.json
python3 - <<'PY'
import hashlib,json,subprocess,tarfile
from pathlib import Path
root=Path('/workspace/contest-evidence')
result=json.loads((root/'real-e2e.json').read_text())
evaluation=Path(result['root'])/'state'/'evaluations'/result['result']['job']
files={}
for path in (root/'calibration').glob('*.json'):
    files['calibration/'+path.name]=path
files['calibration/default.tar.gz']=root/'calibration'/'default.tar.gz'
for path in evaluation.glob('*.json'):
    files['real-e2e/'+path.name]=path
for path in Path('/workspace/contest-panel').glob('*.json'):
    files['panel/'+path.name]=path
files['gpu-profile.json']=Path(result['root'])/'worker'/'gpu-profile.json'
for name in ['real-e2e.json','mock-e2e.json','gpu-isolation.json','tests.xml','tests.log','image-digests.json','reference-packages.txt','source-verification.json']:
    files[name]=root/name
with tarfile.open('/workspace/contest-evidence-export.tar.gz','w:gz') as archive:
    for name,path in sorted(files.items()):
        archive.add(path,arcname=name,recursive=False)
hashes={name:hashlib.sha256(path.read_bytes()).hexdigest() for name,path in files.items()}
(root/'export-hashes.json').write_text(json.dumps(hashes,indent=2))
print(json.dumps({'files':len(files),'bytes':Path('/workspace/contest-evidence-export.tar.gz').stat().st_size,'sha256':hashlib.sha256(Path('/workspace/contest-evidence-export.tar.gz').read_bytes()).hexdigest()}))
PY
tail -n 4 /workspace/contest-evidence/tests.log
