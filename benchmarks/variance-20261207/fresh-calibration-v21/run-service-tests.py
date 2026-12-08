import json
import os
from pathlib import Path
import subprocess

root=Path('/workspace/staging')
code=Path('/workspace/release-code-v21')
private=root/'private'
c=json.loads((private/'credentials.json').read_text())
s=json.loads((private/'scoped-storage.json').read_text())
env=os.environ|{
 'TEST_DATABASE_URL':f"postgresql://contest:{c['POSTGRES_PASSWORD']}@127.0.0.1:55437/opendde_api_test",
 'TEST_EVALUATOR_SRC':str(code/'opendde-competition/src'),
 'TEST_POSTGRES_CONTAINER':'opendde-test-postgres',
 'TEST_S3_ENDPOINT':'https://127.0.0.1:59000','TEST_S3_BUCKET':'opendde-api-test',
 'AWS_ACCESS_KEY_ID':c['MINIO_ROOT_USER'],'AWS_SECRET_ACCESS_KEY':c['MINIO_ROOT_PASSWORD'],
 'AWS_DEFAULT_REGION':'us-east-1','AWS_CA_BUNDLE':str(private/'public.crt'),
 'TEST_SCOPED_S3_ENDPOINT':'https://127.0.0.1:59000',
 'TEST_SCOPED_S3_ACCESS_KEY':s['access_key'],'TEST_SCOPED_S3_SECRET_KEY':s['secret_key'],
}
env.pop('AWS_SESSION_TOKEN',None)
env['PYTHONPATH']=str(code/'opendde-competition-api/src')+':'+str(code/'opendde-competition/src')
env['OPENBLAS_NUM_THREADS']='2'
env['OMP_NUM_THREADS']='2'
with (root/'evidence/service-v21/service-tests.log').open('w') as log:
 result=subprocess.run([str(root/'venv/bin/python'),'-m','pytest','-q','--tb=short'],cwd=code/'opendde-competition-api',env=env,stdout=log,stderr=subprocess.STDOUT)
(root/'evidence/service-v21/service-tests.json').write_text(json.dumps({'exit_code':result.returncode},indent=2)+'\n')
print(json.dumps({'service_tests_exit':result.returncode}))
if result.returncode:raise SystemExit(result.returncode)
image=json.loads((root/'evidence/service-v11/container-tests.json').read_text())['image']
assert subprocess.check_output(['docker','image','inspect',image,'--format','{{.Id}}'],text=True).strip()==image
env['CONTEST_DOCKER_IMAGE']=image
with (root/'evidence/service-v21/evaluator-tests.log').open('w') as log:
 result=subprocess.run([str(root/'venv/bin/python'),'-m','pytest','-q','--tb=short'],cwd=code/'opendde-competition',env=env,stdout=log,stderr=subprocess.STDOUT)
(root/'evidence/service-v21/evaluator-tests.json').write_text(json.dumps({'image':image,'exit_code':result.returncode},indent=2))
print(json.dumps({'evaluator_tests_exit':result.returncode,'image':image}))
raise SystemExit(result.returncode)
