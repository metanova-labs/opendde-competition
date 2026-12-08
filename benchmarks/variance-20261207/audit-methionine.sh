set -eu
export PYTHONPATH=/workspace/release-code-v12/opendde-competition/src:/workspace/release-code-v12/opendde-competition/scripts
export OPENBLAS_NUM_THREADS=1
export OMP_NUM_THREADS=1
/workspace/staging/venv/bin/python - <<'PY'
from pathlib import Path
import json,hashlib
import numpy as np
from analyze_equivalence import stock_receipts
from analyze_study import load_prediction,read_json
from opendde_competition.codec import atomic_json
root=Path('/workspace/variance-study');case_id='4ib2__1__1.A__1.G'
plan=read_json(root/'prepared/protocol.json')
assert case_id in {r['system_id'] for r in plan['partitions'] if r['partition']=='calibration'}
case=next(c for c in read_json(root/'prepared/cases.json') if c['id']==case_id)
indexed,_=stock_receipts(root,plan,{c['id'] for c in read_json(root/'prepared/cases.json')})
truth=next(c for c in read_json(Path('/workspace/staging/experimental.json.gz')) if c['id']==case_id)
positions={atom:i for i,atom in enumerate(truth['indices'])};native=np.asarray(truth['coordinates'])
observations=[];inputs=[];polymer=[]
for receipt,path in sorted(indexed[case_id],key=lambda p:(p[0]['session'],p[0]['round'])):
 value=load_prediction(receipt,path,root/'serialized');inputs.append(receipt['artifact_sha256'])
 observations.extend([[float(np.linalg.norm(x[a]-x[b])) for a,b,*_ in case['bonds']] for x in value['coordinates']])
 polymer.append(value['full/0/atom_is_polymer'][case['ligand']].tolist())
observations=np.asarray(observations);assert observations.shape==(240,len(case['bonds']))
bonds=[]
for i,(a,b,low,high) in enumerate(case['bonds']):
 values=observations[:,i]
 bonds.append({'atoms':[case['atoms'][a],case['atoms'][b]],'declared_bounds':[low,high],'experimental_distance':float(np.linalg.norm(native[positions[a]]-native[positions[b]])),'stock_p05_median_p95':np.quantile(values,[.05,.5,.95]).tolist(),'outside_bounds_samples':int(((values<low)|(values>high)).sum())})
report={'case':case_id,'scope':'48 calls, five correlated samples per call; descriptive bond distances in stock-serialized coordinates, no case replacement or gate approval','ligand_input':case['model_input']['sequences'][1],'input_prediction_hashes':inputs,'experimental_source_sha256':hashlib.sha256(Path('/workspace/staging/experimental.json.gz').read_bytes()).hexdigest(),'polymer_annotations_constant':all(p==polymer[0] for p in polymer),'ligand_polymer_annotation':polymer[0],'samples':len(observations),'bonds':bonds}
atomic_json(Path('/workspace/staging/evidence/methionine-bonds.json'),report)
print(json.dumps({'case':case_id,'samples':len(observations),'bonds':bonds,'polymer':polymer[0]}))
PY
