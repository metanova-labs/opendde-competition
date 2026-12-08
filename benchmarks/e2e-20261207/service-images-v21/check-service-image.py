from pathlib import Path
import json,os,subprocess,time,urllib.request,urllib.error
root=Path('/workspace/staging');code=Path('/workspace/release-code-v21')
evidence=root/'evidence/service-images-v21';evidence.mkdir(exist_ok=False)
private=root/'private';credentials=json.loads((private/'credentials.json').read_text())
password=credentials['POSTGRES_PASSWORD']
settings={
 'competition': {'DATABASE_URL':f'postgresql://contest:{password}@127.0.0.1:55437/restore_e2e_fixture_9cd21a6dec88','S3_BUCKET':'opendde-staging-results','S3_ENDPOINT_URL':'https://127.0.0.1:59000'},
 'submission': {'SUBMISSION_DB_DSN':f'postgresql://contest:{password}@127.0.0.1:55437/restore_e2e_fixture_9cd21a6dec88_uploads','OPENDDE_ENABLED':'true','OPENDDE_SUBMISSION_PRICE':'1','OPENDDE_MINIO_BUCKET':'opendde-staging-uploads'},
}
results=[]
for role,folder,dockerfile,port,path,command in (
 ('competition','opendde-competition-api','deploy/Dockerfile',58089,'/healthz',['python','-m','opendde_competition_api.cli','serve','--host','127.0.0.1','--port','58089']),
):
 tag=f'opendde-test-{role}:v21';name=f'opendde-test-image-{role}-v21'
 with (evidence/(role+'-build.log')).open('w') as log:
  result=subprocess.run(['docker','build','--memory','4g','--cpu-quota','200000','-t',tag,'-f',str(code/folder/dockerfile),str(code/folder)],env=os.environ|{'DOCKER_BUILDKIT':'0'},stdout=log,stderr=subprocess.STDOUT,timeout=1800)
 if result.returncode:raise RuntimeError(role+' image build failed')
 image=subprocess.check_output(['docker','image','inspect',tag,'--format','{{.Id}}'],text=True).strip()
 packages=subprocess.check_output(['docker','run','--rm','--network','none','--user','10001:10001',image,'python','-c','import importlib.metadata,json; print(json.dumps({d.metadata["Name"]:d.version for d in importlib.metadata.distributions()},sort_keys=True))'],text=True)
 (evidence/(role+'-packages.json')).write_text(packages)
 probe="""import hashlib,json
from pathlib import Path
from pydantic import ValidationError
import opendde_competition_api.models as models
values=dict(feature_version=4,paired=True,minimum_spread_ratio=.1,minimum_sample_separation_ratio=.001,margins={'joint':.5},scale_bounds={'joint':(1,1)})
assert models.EquivalenceSettings(**values).minimum_sample_separation_ratio==.001
try:models.EquivalenceSettings(**(values|{'minimum_sample_separation_ratio':0}))
except ValidationError:pass
else:raise AssertionError('Missing version four separation accepted')
print(json.dumps({'feature_version':4,'positive_ratio_required':True,'models_sha256':hashlib.sha256(Path(models.__file__).read_bytes()).hexdigest()}))
"""
 observed=json.loads(subprocess.check_output(['docker','run','--rm','--network','none','--read-only','--user','10001:10001','--cpus','1','--memory','512m',image,'python','-c',probe],text=True))
 manifest=json.loads((root/'code-v21-source.json').read_text())
 assert observed['models_sha256']==manifest['files']['opendde-competition-api/src/opendde_competition_api/models.py']
 (evidence/'version-four-model-check.json').write_text(json.dumps(observed,indent=2)+'\n')
 env=private/(role+'-image-check-v21.env');env.write_text(''.join(k+'='+v+'\n' for k,v in settings[role].items()));env.chmod(0o600)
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
  results.append({'role':role,'image':image,'probes':probes,'nonroot_readonly':True,'source_snapshot':'code-v21'})
 finally:
  with (evidence/(role+'-runtime.log')).open('w') as log:subprocess.run(['docker','logs',name],stdout=log,stderr=subprocess.STDOUT)
  subprocess.run(['docker','rm','-f','-v',name],stdout=subprocess.DEVNULL,check=True);env.unlink()
(evidence/'results.json').write_text(json.dumps(results,indent=2)+'\n')
print(json.dumps({'images_checked':len(results),'health_passed':True,'private_test_databases_only':True}))
