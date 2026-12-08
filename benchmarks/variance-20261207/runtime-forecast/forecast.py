import gzip
import hashlib
import json
import statistics
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from scipy.optimize import nnls

root = Path('artifacts/variance-20261207')
research = json.loads((root / 'research-timing-summary.json').read_text())
timing = json.loads((root / 'fresh-timing-snapshot.json').read_text())
selection = json.loads(Path('benchmarks/variance-20261207/selection.json').read_text())
ids = {r['system_id'] for r in selection}
pool_path = Path('artifacts/study-20261204/full-metrics-pool/cases.json.gz')
with gzip.open(pool_path, 'rt') as stream:
    full = json.load(stream)
metadata = {r['id']: {'tokens': r['metric_shapes']['token_pair_pae'][0], 'stratum': r['stratum']} for r in full}
del full
measured = {r['case']: r['external_median'] for r in research['cases']}
calibration = list(measured)
validation = [r['system_id'] for r in selection if r['partition'] == 'validation']
assert len(calibration) == 24 and len(validation) == 72 and ids <= metadata.keys()

def design(tokens):
    t = np.asarray(tokens, dtype=float) / 100
    return np.column_stack((np.ones(len(t)), t, t * t))

x = design([metadata[c]['tokens'] for c in calibration])
y = np.asarray([measured[c] for c in calibration])
coefficients, _ = nnls(x, y)
loo = []
for i, case in enumerate(calibration):
    keep = np.arange(len(x)) != i
    beta, _ = nnls(x[keep], y[keep])
    prediction = float(x[i] @ beta)
    loo.append({'case': case, 'measured': float(y[i]), 'predicted': prediction, 'absolute_relative_error': abs(prediction-y[i])/y[i]})
groups = defaultdict(list)
for row in timing['rows']:
    groups[tuple(row['cases'])].append(row)
overheads = [statistics.median(r['prediction_seconds'] for r in rows)-sum(measured[c] for c in cases) for cases, rows in groups.items()]
overhead = max(0, max(overheads))
setup = statistics.median(r['setup_seconds'] for r in timing['rows'])
predicted_validation = float((design([metadata[c]['tokens'] for c in validation]) @ coefficients).sum())
full_calibration = (sum(measured.values()) + 6*overhead) * 50 + 300*setup
remaining_calibration = max(0, full_calibration - sum(r['prediction_seconds'] + r['setup_seconds'] for r in timing['rows']))
mean_cases = [statistics.mean(metadata[c]['tokens'] for c in metadata if metadata[c]['stratum'] == stratum) for stratum in ('small','medium','large')]
mean_case_seconds = float((design(mean_cases) @ coefficients).mean())
rows=[]
for count in (8,12,16,20):
    calls=2*count+10
    holdout=(predicted_validation + 18*overhead)*calls + 18*calls*setup
    execution_count=3*(3*count+10)
    final_flow=execution_count*(4*mean_case_seconds+overhead+setup)+2*count*30
    rows.append({'paired_calls':count,'holdout_executions':18*calls,'holdout_hours_estimate':holdout/3600,'three_upload_executions':execution_count,'three_upload_hours_estimate':final_flow/3600,'remaining_hours_with_three_hour_analysis_preservation_allowance':remaining_calibration/3600+holdout/3600+final_flow/3600+3})
report={'created_at':datetime.now(timezone.utc).isoformat(),'scope':'Planning estimate only, not a performance benchmark, upper cost bound, or fidelity assessment. No validation inference or predictions inspected.','method':'Nonnegative quadratic token-count fit on 24 same-A100 research medians, checked by leave-one-case-out prediction; additive prediction overhead from two observed fresh batches; fresh setup median. Holdout uses all 72 frozen input sizes. Final flow assumes four stratified cases per random draw; actual three-to-five case draws may differ.','limitations':['Only two fresh batch profiles observed; one is incomplete.','Timing estimates exclude unknown cooling, infrastructure delays and failure recovery.','Three-hour allowance is a planning reserve for analysis, backup and final accounting, not a measured duration.','Auto-termination and the cumulative spending guard, not this fit, enforce the budget.'],'coefficient_seconds_per_scaled_token_polynomial':coefficients.tolist(),'leave_one_out':loo,'loo_median_absolute_relative_error':float(np.median([r['absolute_relative_error'] for r in loo])),'loo_max_absolute_relative_error':max(r['absolute_relative_error'] for r in loo),'fresh_batch_prediction_overheads_seconds':overheads,'setup_median_seconds':setup,'fresh_executions_observed':len(timing['rows']),'calibration_total_hours_estimate':full_calibration/3600,'calibration_remaining_hours_estimate':remaining_calibration/3600,'holdout_token_range':[min(metadata[c]['tokens'] for c in validation),max(metadata[c]['tokens'] for c in validation)],'scenarios':rows,'inputs_sha256':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in (root/'research-timing-summary.json',root/'fresh-timing-snapshot.json',Path('benchmarks/variance-20261207/selection.json'),pool_path)},'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
(root/'runtime-forecast.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({k:report[k] for k in ('fresh_executions_observed','loo_median_absolute_relative_error','loo_max_absolute_relative_error','calibration_total_hours_estimate','calibration_remaining_hours_estimate','scenarios')},indent=2))
