"""Stream the three partial-reuse controls across all saved calibration candidates."""

import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np
from scipy.spatial.distance import pdist

spec = importlib.util.spec_from_file_location('reuse', Path(__file__).with_name('diagnose-reuse.py'))
reuse = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reuse)
from analyze_equivalence import REUSE_CONTROLS, altered


def main():
    root = reuse.ROOT / 'data'
    cases = [reuse.Case.from_dict(row) for row in reuse.read_json(root / 'primary/prepared/cases.json')]
    prior = reuse.read_json(reuse.REPO / 'benchmarks/variance-20261207/paired-repeat-counts/paired-20-v3.json.gz')
    output = reuse.ROOT / 'panel-controls'
    output.mkdir(exist_ok=True)
    for case in cases:
        original = reuse.read_json(reuse.ROOT / 'panel' / (case.id + '.json'))
        first = sorted((root / 'primary/runs/stock-0').glob(f'attempt-*/0-{case.id}.result.json'))
        if len(first) != 1:
            raise ValueError('Ambiguous calibration anchor')
        row = reuse.read_json(first[0])
        anchor = reuse.samples(reuse.load_prediction(row, first[0], root / 'primary/serialized'), case)[0]
        rows = sorted(((reuse.read_json(path), path) for path in (root / 'paired/runs').glob(f'*/attempt-*/*-{case.id}.result.json')), key=lambda pair: pair[0]['round'])
        if len(rows) != 20 or [r['artifact_sha256'] for r,p in rows] != [r['artifact_sha256'] for r in original['calls'][28:]]:
            raise ValueError('Candidate calls differ from the saved reference diagnostic')
        seed = int.from_bytes(hashlib.sha256(case.id.encode()).digest()[:8], 'big')
        rngs = {kind: np.random.default_rng(seed) for kind in REUSE_CONTROLS}
        alignment = reuse.Thresholds(metric_absolute={key: 1 for key in case.metric_shapes})
        descriptors = {kind: [] for kind in REUSE_CONTROLS}
        for row,path in rows:
            samples = reuse.samples(reuse.load_prediction(row, path, root / 'paired/serialized'), case)
            for kind in REUSE_CONTROLS:
                values = reuse.features(altered(samples, case, kind, rngs[kind]), anchor, case, alignment, 4)
                descriptors[kind].append({key: float(pdist(value, 'sqeuclidean').min() / value.shape[1]) for key,value in values.items() if len(value) > 1})
        scales = {key: value['bandwidth'] for key,value in prior[case.id]['comparisons']['stock'].items()}
        data = {'case': case.id, 'approved': False, 'analysis': reuse.analysis_provenance(), 'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), 'inputs': original['calls'], 'controls': descriptors, 'bounds': {}}
        for count in (8,12,16,20):
            weights = np.random.default_rng(seed).multinomial(count, np.full(count,1/count), size=1999)/count
            controls = {}
            for kind, calls in descriptors.items():
                endpoints = {}
                for endpoint in calls[0]:
                    r = np.array([v['minimum_squared_rms_separation'][endpoint] for v in original['calls'][8:8+count]]) / scales[endpoint]**2
                    c = np.array([v[endpoint] for v in calls[:count]]) / scales[endpoint]**2
                    if r.mean()<1e-8:
                        endpoints[endpoint] = {'status':'below_resolution','reference':float(r.mean()),'candidate':float(c.mean())}
                        continue
                    lower,upper=np.quantile((weights@c)/np.maximum(weights@r,1e-12),[.05,.95],method='higher')
                    endpoints[endpoint] = {'lower':float(lower),'upper':float(upper),'ratio':float(c.mean()/r.mean()),'reference':float(r.mean()),'candidate':float(c.mean())}
                controls[kind] = endpoints
            data['bounds'][str(count)] = controls
        (output/(case.id+'.json')).write_text(json.dumps(data,indent=2)+'\n')
        print(json.dumps({'case':case.id,'definite_failures_at_0001':{count:{kind:any(v.get('upper',float('inf'))<.0001 for v in endpoints.values()) for kind,endpoints in controls.items()} for count,controls in data['bounds'].items()}}),flush=True)


if __name__ == '__main__':
    main()
