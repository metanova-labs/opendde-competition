python3 - <<'PY'
import json
from pathlib import Path
for path in Path('/workspace/contest-panel').glob('entry-*.json'):
 d=json.loads(path.read_text())
 print(path.name,d.get('struct'),d.get('rcsb_entry_container_identifiers'),d.get('rcsb_entry_info',{}).get('nonpolymer_bound_components'))
PY
