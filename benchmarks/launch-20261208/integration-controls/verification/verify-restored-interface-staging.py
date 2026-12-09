"""Read restored history and artifacts through the normal authenticated API."""

import argparse
import hashlib
import json
import os
import secrets
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from opendde_competition_api.app import create_app
from opendde_competition_api.database import Database
from opendde_competition_api.storage import ObjectStore

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('campaign')
args = parser.parse_args()
root = Path('/workspace/staging')
source = root / 'evidence' / args.campaign
assert source.parent == root / 'evidence'
manifest = json.loads((source / 'backup-restore.json').read_text())
history = json.loads((source / 'history.json').read_text())
pool = json.loads((source / 'pool.json').read_text())['manifest']
native_samples = sorted({row['experimental'] for row in pool['cases'] if row.get('experimental')})[:1]
assert native_samples, 'Final native-reference rehearsal must retain experimental artifacts'
original = 'e2e_' + args.campaign.replace('-', '_')
restored = manifest['databases'][original]['restored']
assert restored == 'restore_' + original and original.startswith('e2e_model_')
assert all(row['restored_key'] == row['key'] for row in manifest['objects'])
out = source / 'restored-api-readback.json'
assert not out.exists()
credentials = json.loads((root / 'private/credentials.json').read_text())
os.environ.update(AWS_ACCESS_KEY_ID=credentials['MINIO_ROOT_USER'], AWS_SECRET_ACCESS_KEY=credentials['MINIO_ROOT_PASSWORD'], AWS_CA_BUNDLE=str(root / 'private/public.crt'))
os.environ.pop('AWS_SESSION_TOKEN', None)
db = Database(f"postgresql://contest:{credentials['POSTGRES_PASSWORD']}@127.0.0.1:55437/{restored}")
with db.connect() as connection:
    revoked = connection.execute('UPDATE api_keys SET revoked_at=now() WHERE revoked_at IS NULL RETURNING id').fetchall()
    artifacts = connection.execute("SELECT sha256 FROM artifacts WHERE deleted_at IS NULL AND kind <> 'manifest' ORDER BY sha256").fetchall()
    sample_input = connection.execute("SELECT sha256 FROM artifacts WHERE sha256=%s AND deleted_at IS NULL AND kind='manifest'", (pool['cases'][0]['artifact'],)).fetchone()
    assert sample_input, 'Pinned prepared input missing after restore'
    artifacts.append(sample_input)
    for checksum in native_samples:
        row = connection.execute("SELECT sha256 FROM artifacts WHERE sha256=%s AND deleted_at IS NULL AND kind='manifest'", (checksum,)).fetchone()
        assert row, 'Pinned experimental artifact missing after restore'
        if row not in artifacts:
            artifacts.append(row)
key = db.create_key('isolated restored readback', ['read'])
try:
    with TestClient(create_app(db, ObjectStore(manifest['restored_bucket'], 'https://127.0.0.1:59000'))) as client:
        headers = {'Authorization': 'Bearer ' + key['token']}
        response = client.get('/v1/evaluations', headers=headers)
        response.raise_for_status()
        assert {row['id'] for row in response.json()['evaluations']} == {row['id'] for row in history}
        for row in history:
            response = client.get('/v1/evaluations/' + row['id'], headers=headers)
            response.raise_for_status()
            assert response.json() == row
        assert client.post('/v1/claims', headers=headers, json={'request_id': str(uuid.uuid4()), 'token': secrets.token_urlsafe(32)}).status_code == 403
        for artifact in artifacts:
            response = client.get('/v1/artifacts/' + artifact['sha256'], headers=headers)
            response.raise_for_status()
            assert hashlib.sha256(response.content).hexdigest() == artifact['sha256']
finally:
    db.revoke_key(key['id'])
receipt = {'verified_at': datetime.now(timezone.utc).isoformat(), 'campaign': args.campaign, 'scope': 'Normal HTTP API handlers in-process against the separate restored PostgreSQL database and real TLS object bucket. Full history equality and readback of every non-manifest artifact plus one prepared input and one pinned experimental reference. Every object also passed direct restore/hash verification. No mock storage or key-prefix adapter.', 'restored_database': restored, 'restored_bucket': manifest['restored_bucket'], 'histories_verified': len(history), 'artifacts_verified': len(artifacts), 'experimental_artifacts_verified': len(native_samples), 'historical_keys_revoked': len(revoked), 'temporary_read_key_revoked': True, 'read_key_cannot_claim': True, 'source_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
out.write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps(receipt))
