import hashlib,json,sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path('scripts').resolve()))
from analyze_study import read_json,load_prediction
from opendde_competition.challenge import Case,Challenge
from opendde_competition.fidelity import Thresholds,compare
from opendde_competition.worker import measurements
panel=Path('benchmarks/study-20261204')
selected={r['id'] for r in read_json(panel/'experimental.json.gz') if r['partition']=='calibration'}
original={r['id']:r for r in read_json(panel/'cases.json.gz') if r['id'] in selected}
pool_path=Path('artifacts/study-20261204/full-metrics-pool/cases.json.gz')
cases={r['id']:Case.from_dict(r) for r in read_json(pool_path) if r['id'] in selected}
for case in cases.values():
 assert case.model_input==original[case.id]['model_input']
 assert list(case.atoms)==original[case.id]['atoms']
rows=[]
for path in sorted(Path('artifacts/study-20261204/checkpoint-calibration-121409/runs').glob('*/attempt-*/*.result.json')):
 session=path.parent.parent.name
 if session not in {'stock-0','deterministic-0'}:continue
 receipt=read_json(path)
 if receipt['case'] not in selected or receipt['round']!=0:continue
 case=cases[receipt['case']];data=load_prediction(receipt,path)
 challenge=Challenge((case,),5,(receipt['seed'],),nonce='captured-diagnostic-self-check')
 samples=[]
 for i,coordinates in enumerate(data['coordinates']):
  metrics={}
  for key in case.metric_shapes:
   name=next(k for k in (f'summary/{i}/{key}',f'full/{i}/{key}') if k in data)
   metrics[key]=np.asarray(data[name],dtype=float)
  samples.append({'atoms':list(case.atoms),'coordinates':coordinates,'metrics':metrics})
 output={'schema':1,'nonce':challenge.nonce,'predictions':{case.id:samples}}
 limits=Thresholds(metric_absolute={k:1.0 for k in case.metric_shapes})
 report=compare(output,output,challenge,limits)
 observed=measurements(report,limits)
 for m in observed:
  if m['endpoint']!='chemical_errors':assert abs(m['value'])<1e-10,(case.id,m)
 assert len(observed)==326
 rows.append({'case':case.id,'session':session,'artifact_sha256':receipt['artifact_sha256'],'measurements':len(observed),'diagnostic_only':sum('passed' not in r for r in observed),'chemical_flagged_samples':sum(m['value']>0 for m in observed if m['endpoint']=='chemical_errors'),'report':report})
 print(json.dumps({'completed':len(rows),'case':case.id,'session':session}),flush=True)
assert len(rows)==58
result={'calibration_targets':29,'captured_jobs':58,'inference_runs_added':0,'validation_predictions_opened':False,'full_pool_sha256':hashlib.sha256(pool_path.read_bytes()).hexdigest(),'comparison':'self-comparison through production comparator using complete 19-endpoint pool definitions with unchanged model inputs and atom identities; chemistry remains separately diagnostic for this check','source':{name:hashlib.sha256(Path(name).read_bytes()).hexdigest() for name in ['src/opendde_competition/fidelity.py','src/opendde_competition/worker.py','artifacts/check-captured-diagnostics.py']},'runs':rows}
Path('artifacts/study-20261204/captured-diagnostics.json').write_text(json.dumps(result,sort_keys=True,separators=(',',':'))+'\n')
