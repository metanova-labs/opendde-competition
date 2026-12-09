"""Compare the preserved 6AJR failure with its experimental structure; no inference."""

import hashlib
import json
from pathlib import Path

from analyze_msa_probe import native_agreement
from analyze_single_calibration import native_subset
from opendde_competition.challenge import Case, Challenge
from opendde_competition.codec import digest
from opendde_competition.fidelity import validate_output

root = Path('/workspace/staging')
assert json.loads((root/'supported-confirmation-supervisor.json').read_text()).get('execution_finished_at')
folder = root / 'evidence/model-f7dc8b856414'
history = json.loads((folder / 'history.json').read_text())
attempt = next(row['attempts'][-1] for row in history if row['attempts'][-1]['decision']['outcome'] == 'incumbent_ineligible')
case_id = '6ajr__1__1.A__1.C'
raw = next(row for row in json.loads(Path('/workspace/supported-confirmation-v1/cases.json').read_text()) if row['id'] == case_id)
checksum = digest(raw)
case = Case.from_dict(raw)
truth = native_subset(Path('/workspace/expanded-topology/prepared/experimental.jsonl'), {case_id})[case_id]
rows = []
for run in attempt['runs']:
    path = folder / 'results' / (run['output'] + '.json')
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == run['output']
    value = json.loads(raw)
    if case_id not in value['predictions']: continue
    sample = value['predictions'][case_id]
    subset = value | {'predictions': {case_id: sample}}
    challenge = Challenge((case,), 1, (0,), value['nonce'], schema=value['schema'])
    decoded = validate_output(subset, challenge)[case_id][0]
    rows.append({'role': run['role'], 'repeat': run['repeat'], 'output_sha256': run['output'], 'native_agreement': native_agreement(decoded, case, truth), 'failed_fidelity_endpoints': [{'endpoint': m['endpoint'], 'value': m['value'], 'limit': m['threshold']} for m in run['measurements'] if m['case_id'] == case_id and m['passed'] is False]})
receipt = {'case': case_id, 'scope': 'Post-hoc diagnostic of the 6AJR stock failures in the frozen supported-reference confirmation. Existing predictions only; no case removal, policy change or inference rerun.', 'mapping': 'One allowed atom permutation selected by minimum whole-protein-aligned ligand RMSD, then pocket-aligned ligand RMSD under the same permutation. This diagnostic is distinct from the joint mapping used by fidelity.', 'input_sha256': checksum, 'native_row_sha256': digest(truth), 'native_observed_atoms': len(truth['indices']), 'protein_atoms': len(case.receptor), 'ligand_atoms': len(case.ligand), 'observations': rows, 'analysis_source_sha256': hashlib.sha256(Path('/workspace/release-code-v49/opendde-competition/scripts/analyze_msa_probe.py').read_bytes()).hexdigest()}
out = Path('/workspace/staging/supported-native-diagnostic.json')
assert not out.exists()
out.write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps(receipt))
