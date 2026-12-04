python3 - <<'PY'
import json
from pathlib import Path
r=json.loads(Path('/workspace/contest-evidence/calibration/report.json').read_text())
print('Thresholds',r['proposed_thresholds'])
for n,report in enumerate(r['validation_details']):
 for case,row in report['cases'].items():
  print(n,case,'passed',row['passed'],'geometry',row['geometry_errors'],'diversity',row['diversity_error'])
  for match in row['matches']:
   if match['normalized_error']>1:
    print({k:v for k,v in match.items() if k!='permutation'})
PY
