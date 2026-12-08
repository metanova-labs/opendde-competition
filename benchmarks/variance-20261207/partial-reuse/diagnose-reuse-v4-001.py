"""Postprocessing sensitivity checks on two declared calibration cases, not inference."""

import copy
import gzip
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'scripts'))
from analyze_equivalence import analysis_provenance, samples, scale_bounds
from analyze_study import load_prediction, read_json
from opendde_competition.challenge import Case
from opendde_competition.equivalence import EquivalencePolicy, compare_calls, features
from opendde_competition.fidelity import Thresholds

ROOT = Path(__file__).with_name('reuse-diagnostics')
CASES = ('9hbg__1__1.A__1.B', '5nzo__1__1.B__1.D')
N = 12
MARGIN = 0.6952966443329759


def loaded(root, case):
    rows = []
    for path in sorted((root / 'runs').glob(f'*/attempt-*/*-{case.id}.result.json')):
        row = read_json(path)
        rows.append((path.parent.parent.name, row['round'], row, path))
    rows.sort(key=lambda row: row[:2])
    return [samples(load_prediction(row, path, root / 'serialized'), case) for _, _, row, path in rows], [
        {'session': session, 'round': repeat, 'seed': row['seed'], 'artifact_sha256': row['artifact_sha256']}
        for session, repeat, row, _ in rows
    ]


def changed(calls, kind, seed):
    if kind == 'stock':
        return calls
    rng = np.random.default_rng(seed)
    result = []
    for call in calls:
        if kind == 'copied_metrics':
            result.append([(sample[0], call[0][1]) for sample in call])
            continue
        if kind == 'shuffled_metrics':
            result.append([(sample[0], call[(i + 1) % len(call)][1]) for i, sample in enumerate(call)])
            continue
        unique = 4 if kind.startswith('four_') else 3
        selected = list(range(unique)) + list(range(len(call) - unique))
        current = []
        for i, source in enumerate(selected):
            coordinates, metrics = call[source]
            if i >= unique and kind.endswith('_jitter'):
                coordinates = coordinates + rng.normal(0, 1e-5, coordinates.shape)
            current.append((coordinates, metrics))
        result.append(current)
    return result


def main():
    cases = {row['id']: Case.from_dict(row) for row in read_json(ROOT / 'data/primary/prepared/cases.json')}
    exploratory = json.load(gzip.open(REPO / 'benchmarks/variance-20261207/paired-repeat-counts/paired-12-v3.json.gz'))
    report = {
        'approved': False,
        'scope': 'Two deliberately selected calibration examples; not panel rates, untouched validation, new inference, or measured speedups',
        'cases': {},
        'calls_per_group': N,
        'calibration_calls': 8,
        'margin': MARGIN,
        'seed_design': 'Same seed pairs in separate loaded research processes',
        'coordinate_scope': 'stock serialization',
        'jitter_standard_deviation_angstrom': 1e-5,
        'analysis': analysis_provenance(),
        'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    for case_id in CASES:
        case = cases[case_id]
        primary, primary_evidence = loaded(ROOT / 'data/primary', case)
        candidate, candidate_evidence = loaded(ROOT / 'data/paired', case)
        primary, primary_evidence = primary[:8 + N], primary_evidence[:8 + N]
        candidate, candidate_evidence = candidate[:N], candidate_evidence[:N]
        if [r['seed'] for r in primary_evidence[8:]] != [r['seed'] for r in candidate_evidence]:
            raise ValueError('Seed pairs differ')
        calibration, reference = primary[:8], primary[8:]
        alignment = Thresholds(metric_absolute={key: 1 for key in case.metric_shapes})
        endpoints = [*features(calibration[0], calibration[0][0], case, alignment, 3), 'joint']
        policy = EquivalencePolicy(dict.fromkeys(endpoints, MARGIN), {key: scale_bounds(key) for key in endpoints}, minimum_calls=N, feature_version=4, paired=True, minimum_spread_ratio=0.1, minimum_sample_separation_ratio=0.001)
        seed = int.from_bytes(hashlib.sha256(case.id.encode()).digest()[:8], 'big')
        results = {}
        for kind in ('stock', 'four_unique', 'four_unique_jitter', 'three_unique', 'three_unique_jitter', 'copied_metrics', 'shuffled_metrics'):
            tested = changed(candidate, kind, seed)
            result = compare_calls(calibration, reference, tested, case, policy, alignment, seed)
            if kind == 'stock':
                prior = exploratory[case.id]['comparisons']['stock']
                if any(not np.isclose(row['upper'], prior[key]['upper'], rtol=1e-9, atol=1e-9) for key, row in result['endpoints'].items()):
                    raise ValueError('Restored data does not reproduce the previously saved stock comparison')
            results[kind] = result
            print(json.dumps({'case': case.id, 'control': kind, 'status': result['status'], 'largest_upper': max(r['upper'] for r in result['endpoints'].values())}), flush=True)
        report['cases'][case.id] = {'inputs': primary_evidence + candidate_evidence, 'comparisons': results}
        (ROOT / 'report-v4-001.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
