"""Compare fixed maximum error bounds and three compatible references using saved predictions."""
import argparse
import gzip
import itertools
import json
from collections import Counter
from pathlib import Path

from analyze_single_calibration import checksum, controls, native_subset
from opendde_competition.challenge import Case, Challenge
from opendde_competition.codec import atomic_json, digest
from opendde_competition.experimental import ExperimentalReference, reference_document
from opendde_competition.fidelity import validate_output
from opendde_competition.single import SinglePolicy, assess, calibrate


def proposal(calibration, policy):
    if calibration['status'] == 'eligible':
        return calibration
    valid = [i for i, errors in enumerate(calibration['geometry_errors']) if not errors]
    edges = {(p['a'], p['b']): p for p in calibration['pairs']}
    groups = []
    for indices in itertools.combinations(valid, 3):
        pairs = [edges[a, b] for a, b in itertools.combinations(indices, 2)]
        maximum = max(p['normalized'] for p in pairs)
        if maximum <= .5:
            groups.append((maximum, indices, pairs))
    if not groups:
        return calibration
    _, indices, pairs = min(groups)
    limits = {key: max(floor, 2 * max(p['distances'][key] for p in pairs)) for key, (floor, _) in policy.bounds.items()}
    assert all(limits[key] <= cap for key, (_, cap) in policy.bounds.items())
    return {k: v for k, v in calibration.items() if k != 'reason'} | {'status': 'eligible', 'reference_indices': indices, 'limits': limits}


def run(root, native, output):
    if output.exists() or output.with_suffix('.partial.jsonl').exists():
        raise ValueError('Do not overwrite saved analysis')
    plan = json.loads((root/'plan.json').read_text())
    gate = json.loads((root/'gate.json').read_text())
    assert json.loads((root/'complete.json').read_text()) == {'runs': len(plan['runs']), 'plan_sha256': digest(plan)}
    assert checksum(root/'cases.json') == plan['cases_sha256']
    definitions = {r['id']: r for r in json.loads((root/'cases.json').read_text())}
    cases = {key: Case.from_dict(row) for key, row in definitions.items()}
    samples = {key: {} for key in cases}
    receipts = []
    for task in plan['runs']:
        folder = root/'calls'/task['id']
        receipt = json.loads((folder/'receipt.json').read_text())
        assert all(receipt[k] == v for k, v in task.items())
        assert checksum(folder/'output.json.gz') == receipt['output_sha256']
        challenge = Challenge(tuple(cases[key] for key in task['cases']), 1, (task['seed'],)*len(task['cases']), digest(task), schema=2)
        parsed = validate_output(json.loads(gzip.decompress((folder/'output.json.gz').read_bytes())), challenge)
        for key, values in parsed.items():
            assert task['repeat'] not in samples[key]
            samples[key][task['repeat']] = values[0]
        receipts.append({'id': task['id'], 'output_sha256': receipt['output_sha256']})
    truths = native_subset(native, set(cases))
    policy = SinglePolicy(**gate['policy'])
    rows = []
    with output.with_suffix('.partial.jsonl').open('x') as partial:
        for key, case in cases.items():
            reference = [samples[key][i] for i in range(5)]
            baseline = calibrate(reference[:3], case, policy, weighted_contacts=True)
            if baseline['status'] != 'eligible':
                baseline = calibrate(reference, case, policy, weighted_contacts=True)
            changed = proposal(baseline, policy)
            if changed['status'] == 'eligible':
                changed = changed | {'limits': {key: cap for key, (_, cap) in policy.bounds.items()}}
            row = {'case': key, 'stratum': case.stratum, 'baseline': baseline['status'], 'proposal': changed['status']}
            if changed['status'] == 'eligible':
                document = reference_document(case, digest(definitions[key]), truths[key])
                experimental = ExperimentalReference.from_dict(document, case, digest(definitions[key]))
                row['calibration'] = changed
                candidates = [(f'replay:{i}', sample) for i, sample in sorted(samples[key].items()) if i >= 5]
                base = reference[changed['reference_indices'][0]]
                candidates += list(controls(base, case, policy, interface=True))
                row['checks'] = {name: assess(sample, reference, changed, case, policy, experimental, interface=True) for name, sample in candidates}
            rows.append(row)
            partial.write(json.dumps(row, sort_keys=True)+'\n');partial.flush()
    added = [r for r in rows if r['baseline'] != 'eligible' and r['proposal'] == 'eligible']
    checks = Counter()
    for row in rows:
        if row['proposal'] != 'eligible':
            continue
        for name, result in row['checks'].items():
            kind = 'replay' if name.startswith('replay:') else name
            checks[kind+':total'] += 1
            checks[kind+':passed'] += result['passed']
            checks[kind+':chemically_valid'] += not result['geometry_errors']
    result = {'scope': 'Exploratory saved-data comparison, not a new validation or active policy. Three compatible chemically valid references may qualify after five default calls. Default comparison uses the existing hard caps instead of estimating tighter tolerances from three/four samples. Eligibility pairwise caps, chemistry, native structural thresholds and required outputs are unchanged. Every eligible case receives all replay and damage checks; original reports remain unchanged.', 'source_sha256': checksum(Path(__file__)), 'study': root.name, 'plan_sha256': digest(plan), 'reference_package': plan['packages']['reference'], 'native_sha256': checksum(native), 'policy': gate['policy'], 'baseline_eligible': sum(r['baseline']=='eligible' for r in rows), 'proposed_eligible': sum(r['proposal']=='eligible' for r in rows), 'cases': len(rows), 'added_cases': len(added), 'checks': dict(checks), 'rows': rows, 'verified_outputs': receipts}
    atomic_json(output,result)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','verified_outputs','policy','scope')}),flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('root','native','output'):
        parser.add_argument(name,type=Path)
    args = parser.parse_args()
    run(args.root,args.native,args.output)
