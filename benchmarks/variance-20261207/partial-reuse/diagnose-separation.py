import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np
from scipy.spatial.distance import pdist

spec = importlib.util.spec_from_file_location('reuse', Path(__file__).with_name('diagnose-reuse.py'))
reuse = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reuse)


def main():
    cases = {row['id']: reuse.Case.from_dict(row) for row in reuse.read_json(reuse.ROOT / 'data/primary/prepared/cases.json')}
    report = {'approved': False, 'minimum_ratio': 0.1, 'cases': {}, 'method': 'Paired bootstrap of mean minimum within-call squared sample distances; exploratory extension, not approved'}
    for case_id in reuse.CASES:
        case = cases[case_id]
        primary, _ = reuse.loaded(reuse.ROOT / 'data/primary', case)
        candidate, _ = reuse.loaded(reuse.ROOT / 'data/paired', case)
        calibration, reference, candidate = primary[:8], primary[8:8 + reuse.N], candidate[:reuse.N]
        alignment = reuse.Thresholds(metric_absolute={key: 1 for key in case.metric_shapes})
        seed = int.from_bytes(hashlib.sha256(case.id.encode()).digest()[:8], 'big')
        anchor = calibration[0][0]

        def descriptors(calls):
            result = {}
            for call in calls:
                features = reuse.features(call, anchor, case, alignment, 3)
                for endpoint, values in features.items():
                    if len(values) > 1:
                        result.setdefault(endpoint, []).append(float(pdist(values, 'sqeuclidean').min() / values.shape[1]))
            return result

        reference_values = descriptors(reference)
        controls = {}
        for kind in ('stock', 'four_unique_jitter', 'three_unique_jitter', 'copied_metrics', 'shuffled_metrics'):
            candidate_values = descriptors(reuse.changed(candidate, kind, seed))
            endpoints = {}
            for endpoint, raw in reference_values.items():
                r, c = np.array(raw), np.array(candidate_values[endpoint])
                if r.mean() <= 1e-10:
                    endpoints[endpoint] = {'reference': raw, 'candidate': c.tolist(), 'status': 'unresolved'}
                    continue
                weights = np.random.default_rng(seed).multinomial(reuse.N, np.full(reuse.N, 1 / reuse.N), size=1999) / reuse.N
                ratios = (weights @ c) / np.maximum(weights @ r, 1e-12)
                lower, upper = np.quantile(ratios, [0.05, 0.95], method='higher')
                status = 'pass' if lower > .1 else 'fail' if upper < .1 else 'inconclusive'
                endpoints[endpoint] = {'reference': raw, 'candidate': c.tolist(), 'ratio': c.mean() / r.mean(), 'lower': float(lower), 'upper': float(upper), 'status': status}
            controls[kind] = endpoints
            print(json.dumps({'case': case.id, 'control': kind, 'blocking': {k: r['status'] for k, r in endpoints.items() if r['status'] not in ('pass', 'unresolved')}}), flush=True)
        report['cases'][case.id] = controls
    (reuse.ROOT / 'separation-report.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
