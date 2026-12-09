from pathlib import Path
import json,os,subprocess,time,urllib.request,urllib.error
root=Path('/workspace/staging');code=Path('/workspace/release-code-v49')
assert json.loads((root/'supported-confirmation-supervisor.json').read_text()).get('finished_at')
assert not subprocess.check_output(['nvidia-smi','--query-compute-apps=pid','--format=csv,noheader'],text=True).strip()
evidence=root/'evidence/service-images-v49';evidence.mkdir(exist_ok=False)
private=root/'private';credentials=json.loads((private/'credentials.json').read_text())
password=credentials['POSTGRES_PASSWORD']
settings={
 'competition': {'DATABASE_URL':f'postgresql://contest:{password}@127.0.0.1:55437/opendde_api_test','S3_BUCKET':'opendde-staging-results','S3_ENDPOINT_URL':'https://127.0.0.1:59000'},
 'submission': {'SUBMISSION_DB_DSN':f'postgresql://contest:{password}@127.0.0.1:55437/opendde_api_test','OPENDDE_ENABLED':'true','OPENDDE_SUBMISSION_PRICE':'1','OPENDDE_MINIO_BUCKET':'opendde-staging-uploads'},
}
results=[]
for role,folder,dockerfile,port,path,command in (
 ('competition','opendde-competition-api','deploy/Dockerfile',58089,'/healthz',['python','-m','opendde_competition_api.cli','serve','--host','127.0.0.1','--port','58089']),
):
 tag=f'opendde-test-{role}:v49';name=f'opendde-test-image-{role}-v49'
 with (evidence/(role+'-build.log')).open('w') as log:
  result=subprocess.run(['docker','build','--memory','4g','--cpu-quota','200000','-t',tag,'-f',str(code/folder/dockerfile),str(code/folder)],env=os.environ|{'DOCKER_BUILDKIT':'0'},stdout=log,stderr=subprocess.STDOUT,timeout=300)
 if result.returncode:raise RuntimeError(role+' image build failed')
 image=subprocess.check_output(['docker','image','inspect',tag,'--format','{{.Id}}'],text=True).strip()
 packages=subprocess.check_output(['docker','run','--rm','--network','none','--user','10001:10001',image,'python','-c','import importlib.metadata,json; print(json.dumps({d.metadata["Name"]:d.version for d in importlib.metadata.distributions()},sort_keys=True))'],text=True)
 (evidence/(role+'-packages.json')).write_text(packages)
 probe="""import hashlib,json
from pathlib import Path
import opendde_competition_api.models as models
from opendde_competition_api.selection import ExperimentalPoolCase
from opendde_competition_api.single import enabled
assert "experimental" in ExperimentalPoolCase.model_fields
assert enabled({"evaluator":{"name":"single-structure-v3"}})
settings=models.SingleSettings(protein_rmsd=(1.,3.),ligand_rmsd=(2.,2.),metric_mae={'confidence':(.05,.1)})
assert settings.minimum_separation==.6 and settings.reference_mode=='adaptive'
assert models.SingleSettings(protein_rmsd=(1.,3.),ligand_rmsd=(2.,2.),metric_mae={'confidence':(.05,.1)},reference_mode='consensus').reference_mode=='consensus'
assert models.SingleSettings(protein_rmsd=(1.,3.),ligand_rmsd=(2.,2.),metric_mae={'confidence':(.05,.1)},reference_mode='supported').reference_mode=='supported'
assert 'pending_review' in str(models.SubmissionReview.model_fields['expected_status'].annotation)
folder=Path(models.__file__).parent/'migrations'
assert any('review_status' in p.read_text() for p in folder.glob('*.sql'))
print(json.dumps({'single_settings':True,'consensus_mode':True,'supported_mode':True,'experimental_pool_and_evaluator':True,'review_schema':True,'review_migration_packaged':True,'models_sha256':hashlib.sha256(Path(models.__file__).read_bytes()).hexdigest()}))
"""
 observed=json.loads(subprocess.check_output(['docker','run','--rm','--network','none','--read-only','--user','10001:10001','--cpus','1','--memory','512m',image,'python','-c',probe],text=True))
 import hashlib
 assert observed['models_sha256']==hashlib.sha256((code/folder/'src/opendde_competition_api/models.py').read_bytes()).hexdigest()
 (evidence/'launch-model-check.json').write_text(json.dumps(observed,indent=2)+'\n')
 env=private/(role+'-image-check-v49.env');env.write_text(''.join(k+'='+v+'\n' for k,v in settings[role].items()));env.chmod(0o600)
 try:
  subprocess.run(['docker','run','-d','--name',name,'--network','host','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges','--user','10001:10001','--cpus','1','--memory','1g','--pids-limit','128','--tmpfs','/tmp:rw,nosuid,nodev,size=64m','--env-file',str(env),image,*command],check=True,stdout=subprocess.DEVNULL)
  response=None
  for attempt in range(60):
   try:
    with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}',timeout=2) as stream:response={'status':stream.status,'body':json.load(stream)}
    break
   except (OSError,urllib.error.URLError):time.sleep(1)
  if response is None or response['status']!=200:raise RuntimeError(role+' health failed')
  probes={path:response}
  if role=='competition':
   try:urllib.request.urlopen(f'http://127.0.0.1:{port}/v1/state',timeout=2);raise RuntimeError('Unauthenticated state access')
   except urllib.error.HTTPError as error:assert error.code==401;probes['/v1/state']={'status':error.code}
  else:
   with urllib.request.urlopen(f'http://127.0.0.1:{port}/quote?competition=opendde',timeout=5) as stream:probes['/quote?competition=opendde']={'status':stream.status,'body':json.load(stream)}
  results.append({'role':role,'image':image,'probes':probes,'nonroot_readonly':True,'source_snapshot':'code-v49'})
 finally:
  with (evidence/(role+'-runtime.log')).open('w') as log:subprocess.run(['docker','logs',name],stdout=log,stderr=subprocess.STDOUT)
  subprocess.run(['docker','rm','-f','-v',name],stdout=subprocess.DEVNULL,check=True);env.unlink()
(evidence/'results.json').write_text(json.dumps(results,indent=2)+'\n')
print(json.dumps({'images_checked':len(results),'health_passed':True,'private_test_databases_only':True}))
