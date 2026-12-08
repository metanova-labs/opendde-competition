import json,hashlib
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
root=Path('benchmarks/launch-20261208/validation-next/results')
p=root/'batch-replay-diagnostic.json'
r=json.loads(p.read_text())
fig,ax=plt.subplots(figsize=(9,6),layout='constrained')
for key,label,color in [('qualification_fraction','Enough eligible references','#768390'),('both_fidelity_pass_given_qualified_fraction','Both replays pass, given qualification','#187e72'),('both_fidelity_pass_and_qualified_fraction','Qualification and both replay passes','#426fb3')]:
 ax.plot([d['drawn'] for d in r['draws']],[100*d[key] for d in r['draws']],marker='o',label=label,color=color)
ax.set(xticks=range(12,17),ylim=(0,100),xlabel='Complexes drawn (6–8 selected for competitors)',ylabel='Resampled draws (%)')
ax.grid(axis='y',alpha=.2);ax.legend(loc='lower left')
fig.suptitle('Observed-case batch diagnostic — unchanged v2 policy\n72 observed complexes, 42 eligible; 20,000 resamples per size\nFixed observed outcomes, not a measured production success rate',fontsize=11)
fig.savefig(root/'batch-replay-diagnostic.png',dpi=160,bbox_inches='tight');plt.close(fig)
(root/'batch-plot-provenance.json').write_text(json.dumps({'input_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'experimental_cases':72,'resamples_are_not_new_experiments':True},indent=2)+'\n')
