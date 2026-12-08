import hashlib
import io
import json
import tarfile
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parents[1]
ARCHIVES = ROOT / 'research-archive'
OUTPUT = ROOT / 'variance-20261207/reuse-diagnostics/data'
CASES = {'9hbg__1__1.A__1.B', '5nzo__1__1.B__1.D'}


class Parts(io.RawIOBase):
    def __init__(self, parts, client, identity, local=None):
        self.parts, self.client, self.identity, self.local = parts, client, identity, local
        self.position, self.cache_start, self.cache = 0, -1, b''
        self.size = sum(row['bytes'] for row in parts)

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        self.position = offset + (0 if whence == 0 else self.position if whence == 1 else self.size)
        if not 0 <= self.position <= self.size:
            raise ValueError('Invalid archive offset')
        return self.position

    def read(self, size=-1):
        remaining = min(self.size - self.position, size if size >= 0 else self.size)
        result = []
        while remaining:
            if not self.cache_start <= self.position < self.cache_start + len(self.cache):
                start = 0
                for row in self.parts:
                    if self.position < start + row['bytes']:
                        offset = self.position - start
                        count = min(row['bytes'] - offset, max(256 * 1024, min(remaining, 8 * 1024**2)))
                        if self.local:
                            with (self.local / row['name']).open('rb') as stream:
                                stream.seek(offset)
                                self.cache = stream.read(count)
                        else:
                            response = self.client.get_object(**self.identity, Key='sha256/' + row['sha256'], Range=f'bytes={offset}-{offset+count-1}')
                            self.cache = response['Body'].read()
                        if len(self.cache) != count:
                            raise ValueError('Truncated archive range')
                        self.cache_start = self.position
                        break
                    start += row['bytes']
            offset = self.position - self.cache_start
            piece = self.cache[offset:offset + remaining]
            result.append(piece)
            self.position += len(piece)
            remaining -= len(piece)
        return b''.join(result)


def restore(session, manifest, local=None):
    state = json.loads((ARCHIVES / 'state.private.json').read_text())
    client = boto3.client('s3', region_name=state['region'])
    identity = {'Bucket': state['bucket'], 'ExpectedBucketOwner': state['owner']}
    receipt = json.loads((ARCHIVES / (manifest + '.receipt.json')).read_text())
    parts = receipt['chunks']
    directory = OUTPUT / ('paired' if session == 'stock-paired' else 'primary')
    selected, hashes, rows = [], set(), []
    with tarfile.open(fileobj=Parts(parts, client, identity, local), mode='r:') as archive:
        for member in archive:
            path = Path(member.name)
            if not member.isfile() or path.is_absolute() or '..' in path.parts:
                raise ValueError('Unexpected archive member')
            keep = path.parts[0] == 'prepared'
            if path.parts[0] == 'runs':
                keep = any(f'-{case}.' in path.name for case in CASES)
            if path.parts[0] == 'serialized':
                keep = path.stem in hashes
            if not keep:
                continue
            raw = archive.extractfile(member).read()
            target = directory / path
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() and target.read_bytes() != raw:
                raise ValueError('Conflicting restored data')
            target.write_bytes(raw)
            selected.append({'path': member.name, 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()})
            if path.name.endswith('.result.json'):
                row = json.loads(raw)
                if row['case'] not in CASES:
                    raise ValueError('Unexpected selected case')
                hashes.add(row['artifact_sha256'])
                rows.append((row, target))
    for row, path in rows:
        if hashlib.sha256(path.with_name(row['artifact']).read_bytes()).hexdigest() != row['artifact_sha256']:
            raise ValueError('Raw prediction checksum mismatch')
        derived = directory / 'serialized' / (row['artifact_sha256'] + '.npz')
        metadata = json.loads(derived.with_suffix('.json').read_text())
        if metadata['raw_sha256'] != row['artifact_sha256'] or hashlib.sha256(derived.read_bytes()).hexdigest() != metadata['sha256']:
            raise ValueError('Serialized prediction checksum mismatch')
    result = {'session': session, 'source_manifest_sha256': manifest, 'cases': sorted(CASES), 'calls': len(rows), 'files': selected, 'verification': 'Selected raw and serialized predictions verified against completion and derivation receipts; range read does not rehash whole archive chunks'}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / (session + '-restoration.json')).write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'session': session, 'calls': len(rows), 'files': len(selected), 'bytes': sum(r['bytes'] for r in selected)}), flush=True)


if __name__ == '__main__':
    restore('stock-1', '2c101555c20d5b765f39d75c017749b6bf56114eeb689c9ab0aab2637ac2074e', ARCHIVES / 'stock-1-local')
    restore('stock-0', 'a553e6c2eab1ee09d88346b8c42cf57c1e67df23ed75b875ec02cb28d334ea48')
    restore('stock-paired', 'ec32f2927ab7b1cf06161e662fba68386fb191665edd99805c03c44aff482f5a')
