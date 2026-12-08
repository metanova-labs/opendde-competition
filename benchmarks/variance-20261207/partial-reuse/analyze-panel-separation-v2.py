"""Calibrate within-call separation on saved research predictions, one call at a time."""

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
    root = reuse.ROOT / 'data'
    for session in ('stock-0', 'stock-1', 'stock-paired'):
        if len(reuse.read_json(root / (session + '-restoration.json'))['cases']) != 24:
            raise ValueError('Wait for the complete calibration restoration')
    cases = [reuse.Case.from_dict(row) for row in reuse.read_json(root / 'primary/prepared/cases.json')]
    prior = reuse.read_json(reuse.REPO / 'benchmarks/variance-20261207/paired-repeat-counts/paired-20-v3.json.gz')
    output = reuse.ROOT / 'panel-v2'
    output.mkdir(exist_ok=True)
    for case in cases:
        rows = []
        for folder in ('primary', 'paired'):
            selected = []
            for path in (root / folder / 'runs').glob(f'*/attempt-*/*-{case.id}.result.json'):
                row = reuse.read_json(path)
                selected.append((path.parent.parent.name, row['round'], row, path))
            rows.extend(sorted(selected, key=lambda row: row[:2])[:28 if folder == 'primary' else 20])
        if len(rows) != 48 or [row[2]['seed'] for row in rows[8:28]] != [row[2]['seed'] for row in rows[28:]]:
            raise ValueError('Expected complete calibration and matched reference/candidate calls')
        data = {'case': case.id, 'calls': [], 'approved': False, 'aggregation': 'minimum for full coordinate and interface features; mean for other endpoints', 'analysis': reuse.analysis_provenance(), 'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
        alignment = reuse.Thresholds(metric_absolute={key: 1 for key in case.metric_shapes})
        anchor = None
        for session, repeat, row, path in rows:
            folder = 'paired' if session == 'stock-paired' else 'primary'
            values = reuse.load_prediction(row, path, root / folder / 'serialized')
            samples = reuse.samples(values, case)
            if anchor is None:
                anchor = (samples[0][0].copy(), {k: v.copy() for k, v in samples[0][1].items()})
            descriptors = reuse.features(samples, anchor, case, alignment, 3)
            minima = {key: float((pdist(value, 'sqeuclidean').min() if key in {'complex', 'protein', 'ligand', 'pocket', 'interface'} else pdist(value, 'sqeuclidean').mean()) / value.shape[1]) for key, value in descriptors.items() if len(value) > 1}
            data['calls'].append({'session': session, 'round': repeat, 'seed': row['seed'], 'artifact_sha256': row['artifact_sha256'], 'squared_rms_separation': minima})
        scales = {key: row['bandwidth'] for key, row in prior[case.id]['comparisons']['stock'].items()}
        seed = int.from_bytes(hashlib.sha256(case.id.encode()).digest()[:8], 'big')
        data['stock'] = {}
        for count in (8, 12, 16, 20):
            endpoints = {}
            weights = np.random.default_rng(seed).multinomial(count, np.full(count, 1 / count), size=1999) / count
            for endpoint in data['calls'][0]['squared_rms_separation']:
                r, c = [np.array([v['squared_rms_separation'][endpoint] for v in data['calls'][start:start+count]]) / scales[endpoint]**2 for start in (8, 28)]
                if r.mean() < 1e-8:
                    endpoints[endpoint] = {'status': 'below_resolution', 'reference': float(r.mean()), 'candidate': float(c.mean())}
                    continue
                ratios = (weights @ c) / np.maximum(weights @ r, 1e-12)
                lower, upper = np.quantile(ratios, [.05, .95], method='higher')
                endpoints[endpoint] = {'status': 'pass' if lower > .1 else 'fail' if upper < .1 else 'inconclusive', 'lower': float(lower), 'upper': float(upper), 'reference': float(r.mean()), 'candidate': float(c.mean()), 'ratio': float(c.mean() / r.mean())}
            data['stock'][str(count)] = endpoints
        (output / (case.id + '.json')).write_text(json.dumps(data, indent=2) + '\n')
        print(json.dumps({'case': case.id, 'blocking': {count: {k: r['status'] for k,r in endpoints.items() if r['status'] not in ('pass', 'below_resolution')} for count, endpoints in data['stock'].items()}}), flush=True)


if __name__ == '__main__':
    main()
