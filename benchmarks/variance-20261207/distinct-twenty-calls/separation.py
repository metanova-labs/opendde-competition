"""Describe calibration separation without proposing or approving a fidelity margin."""
import argparse,gzip,hashlib,json
from pathlib import Path
import numpy as np
p=argparse.ArgumentParser();p.add_argument('reports',type=Path);p.add_argument('output',type=Path);args=p.parse_args()
raw=args.reports.read_bytes();reports=json.loads(gzip.decompress(raw) if args.reports.suffix=='.gz' else raw)
cases=[v for v in reports.values() if isinstance(v,dict) and 'comparisons' in v]
assert len(cases)==24 and len({r['case'] for r in cases})==24
assert all(len(c['comparisons'])==29 for c in cases)
counts={c['calls'] for c in cases};assert len(counts)==1
comparisons=[('model:'+k.removeprefix('metric:'),k) for k in cases[0]['comparisons'] if k.startswith('metric:')]
comparisons += [('protein_local','protein_noise_1'),('ligand_local','ligand_noise_1'),('ligand','ligand_20'),('diversity','collapse')]
rows=[]
for endpoint,control in comparisons:
 stock=[c['comparisons']['stock'][endpoint]['upper'] for c in cases]
 changed=[c['comparisons'][control][endpoint]['upper'] for c in cases]
 high=max(stock)
 rows.append({'endpoint':endpoint,'control':control,'maximum_stock_upper':high,'altered_upper_p05_median_p95':np.quantile(changed,[.05,.5,.95]).tolist(),'unseparated_cases':[c['case'] for c,v in zip(cases,changed) if v<=high],'unsupported_stock_cases':[c['case'] for c in cases if not c['comparisons']['stock'][endpoint]['reference_supported']]})
report={'scope':'Calibration diagnostics only; no margin selected. If a single endpoint margin accepts every observed stock upper bound, changed bounds no larger than that maximum cannot be blocked by this endpoint. Other endpoints and support/spread checks are separate.','report_sha256':hashlib.sha256(raw).hexdigest(),'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'calls_per_group':counts.pop(),'cases':len(cases),'rows':rows}
args.output.write_text(json.dumps(report,indent=2)+'\n')
for r in rows:
 print(r['endpoint'],round(r['maximum_stock_upper'],4),len(r['unseparated_cases']))
