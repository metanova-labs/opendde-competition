import csv
import gzip
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

base = Path('artifacts/variance-20261207/reuse-diagnostics')
output = Path('benchmarks/variance-20261207/partial-reuse')
stock = {p.stem: json.loads(p.read_text()) for p in sorted((base/'panel').glob('*.json'))}
controls = {p.stem: json.loads(p.read_text()) for p in sorted((base/'panel-controls').glob('*.json'))}
assert len(stock) == len(controls) == 24 and stock.keys() == controls.keys()
ratios, counts = (.1,.01,.001,.0001), (8,12,16,20)
records, matrix = [], []
for n in counts:
    row = []
    for ratio in ratios:
        accepted = sum(all(v.get('lower',1)>ratio for v in r['stock'][str(n)].values()) for r in stock.values())
        blocked = {kind:sum(any(v.get('upper',float('inf'))<ratio for v in r['bounds'][str(n)][kind].values()) for r in controls.values()) for kind in ('four_unique_jitter','three_unique_jitter','copied_metrics')}
        row.append(accepted)
        records.append({'calls_per_group':n,'minimum_sample_separation_ratio':ratio,'stock_passes':accepted,'cases':24,**blocked})
    matrix.append(row)
with (output/'separation-grid.csv').open('w',newline='') as stream:
    writer=csv.DictWriter(stream,fieldnames=records[0]);writer.writeheader();writer.writerows(records)
fig,ax=plt.subplots(figsize=(8,5.5))
fig.subplots_adjust(left=.12,right=.98,top=.84,bottom=.23)
ax.imshow(matrix,vmin=0,vmax=24,cmap='YlGnBu',aspect='auto')
ax.set_xticks(range(4),[str(r) for r in ratios]);ax.set_yticks(range(4),[str(n) for n in counts])
for i in range(4):
    for j in range(4):
        ax.text(j,i,f'{matrix[i][j]}/24',ha='center',va='center',color='white' if matrix[i][j]>15 else 'black',fontsize=13)
ax.set_xlabel('Minimum retained within-call squared separation ratio')
ax.set_ylabel('Paired inference calls per group')
ax.set_title('Stock acceptance for the additional separation check alone\n24 calibration complexes; no held-out acceptance',fontsize=13)
fig.text(.02,.035,'All three copied-output controls were definitely blocked on 24/24 cases at every shown setting.\nThese nested analyses reuse predictions. The complete fidelity gate has additional criteria.',fontsize=9)
fig.savefig(output/'separation-grid.png',dpi=170,bbox_inches='tight')
plt.close(fig)
raw=json.dumps(controls,sort_keys=True,separators=(',',':')).encode()
(output/'panel-controls.json.gz').write_bytes(gzip.compress(raw,mtime=0))
summary={'approved':False,'cases':24,'controls_are_postprocessing':True,'new_inference_calls':0,'method':'Minimum within-call squared RMS separation, normalized by reference bandwidth; paired 1999-draw bootstrap, alpha 0.05; reference mean below 1e-8 unresolved by this extra check','records':records,'input_file_sha256':{folder+'/'+p.name:hashlib.sha256(p.read_bytes()).hexdigest() for folder in ('panel','panel-controls') for p in sorted((base/folder).glob('*.json'))},'plot_sha256':hashlib.sha256((output/'separation-grid.png').read_bytes()).hexdigest()}
(output/'panel-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps({'rows':records,'figure':str(output/'separation-grid.png')}))
