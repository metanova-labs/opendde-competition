from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil,subprocess,sys
code=Path('/workspace/release-code-v21/opendde-competition')
def run(count):
 root=Path('/workspace/staging/evidence')/f'fresh-{count}-v4'
 (root/'sources').mkdir(parents=True,exist_ok=False)
 for p in (code/'scripts/analyze_equivalence.py',code/'scripts/analyze_study.py',code/'scripts/validation_runs.py',code/'src/opendde_competition/equivalence.py',code/'src/opendde_competition/fidelity.py'):
  shutil.copyfile(p,root/'sources'/p.name)
 with root.with_suffix('.log').open('w') as log:
  subprocess.run(['nice','-n','10',sys.executable,str(code/'scripts/analyze_equivalence.py'),'/workspace/fresh-calibration','--calls',str(count),'--paired','--individual-metrics','--feature-version','4','--output',str(root)],stdout=log,stderr=subprocess.STDOUT,check=True)
 print('fresh analysis complete',count,flush=True)
with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(run,(8,12,16,20)))
