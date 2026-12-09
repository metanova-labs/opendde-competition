import collections,hashlib,itertools,json
from pathlib import Path
root=Path('benchmarks/launch-20261208/confirmation-interface')
report=json.loads((root/'report.json').read_text())
gate=json.loads((root/'gate.json').read_text())
policy=gate['policy'];bounds={k:policy[k] for k in ('protein_rmsd','ligand_rmsd')}|{'model:'+k:v for k,v in policy['metric_mae'].items()}
rows=[]
for case in report['cases']:
 c=case['calibration']
 if c['status']=='eligible':continue
 good=[i for i,e in enumerate(c['geometry_errors']) if not e]
 row={'case':case['case'],'stratum':case['stratum'],'valid_default_calls':len(good),'calls':c['calls'],'chemistry_errors':dict(collections.Counter(e for errors in c['geometry_errors'] for e in errors))}
 if len(good)<4:
  row['primary_reason']='fewer_than_four_chemically_valid_defaults'
 else:
  pairs={(p['a'],p['b']):p for p in c['pairs']}
  subsets=[]
  for chosen in itertools.combinations(good,4):
   maxima={key:max(pairs[a,b]['distances'][key] for a,b in itertools.combinations(chosen,2)) for key in bounds}
   violations={key:{'observed':value,'calibration_bound':bounds[key][1]/2,'ratio':value/(bounds[key][1]/2)} for key,value in maxima.items() if value>bounds[key][1]/2}
   subsets.append({'indices':chosen,'maximum_ratio':max(v/(bounds[k][1]/2) for k,v in maxima.items()),'violations':violations})
  best=min(subsets,key=lambda s:(s['maximum_ratio'],s['indices']))
  assert best['maximum_ratio']>1
  row.update(primary_reason='no_compatible_four_default_cluster',closest_subset=best)
 rows.append(row)
controls=report['summary']['control_passes']
required={k:v for k,v in controls.items() if k not in ('identical','rigid_transform','ligand_shift_2A')}
reuse={r['id'] for r in json.loads((root/'plan.json').read_text())['reused']}
new=[r for r in report['receipts'] if r['id'] not in reuse]
result={'scope':'Read-only diagnosis of the failed fixed 24-case confirmation. No policy, selection, numerical bound or original result changed. Closest four-call subsets are explanatory only; they are not new eligibility witnesses.','report_sha256':hashlib.sha256((root/'report.json').read_bytes()).hexdigest(),'analysis_source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'coverage':report['summary']['coverage'],'coverage_required':report['criteria']['minimum_reference_coverage'],'reason_counts':dict(collections.Counter(r['primary_reason'] for r in rows)),'excluded':rows,'required_control_trials':sum(v['total'] for v in required.values()),'required_control_rejections':sum(v['total']-v['count'] for v in required.values()),'new_executions':len(new),'new_setup_seconds':sum(r['setup_seconds'] for r in new),'new_prediction_seconds':sum(r['prediction_seconds'] for r in new),'gpu_replayed_for_analysis':False}
(root/'coverage-diagnostic.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k not in ('excluded','scope')},indent=2))
for row in rows:print(row['case'],row['primary_reason'],list(row.get('closest_subset',{}).get('violations',{})))
