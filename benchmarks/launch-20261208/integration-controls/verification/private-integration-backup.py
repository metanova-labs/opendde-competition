"""Keep the complete small test campaign locally, including private database dumps."""
from pathlib import Path
import hashlib,json,re,sys,tarfile

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

campaign=sys.argv[1]
assert re.fullmatch(r'model-[0-9a-f]{12}',campaign)
root=Path('/workspace/staging/evidence')/campaign
receipt=json.loads((root/'backup-restore.json').read_text())
assert json.loads((root/'restored-api-readback.json').read_text())['experimental_artifacts_verified']>=1
files={p for p in root.iterdir() if p.is_file() and p.suffix in {'.json','.log'}}
for name,item in receipt['databases'].items():
    p=root/'backup'/(name+'.dump')
    assert item['restored_contents_equal'] and sha(p)==item['backup_sha256']
    files.add(p)
for item in receipt['objects']:
    p=root/'backup/objects'/item['bucket']/item['key']
    assert item['restored_checksum_equal'] and sha(p)==item['sha256']
    files.add(p)
assert all(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root) for p in files)
assert sum(p.stat().st_size for p in files)<2*1024**3
index=root/'private-files.json'
assert not index.exists()
index.write_text(json.dumps({'scope':'PRIVATE complete database, test package and artifact backup. Local only; never the research bucket.','files':[{'path':str(p.relative_to(root)),'sha256':sha(p),'bytes':p.stat().st_size} for p in sorted(files)]},indent=2)+'\n')
archive=root/'private-backup.tar.gz';assert not archive.exists()
with tarfile.open(archive,'w:gz',compresslevel=3) as sink:
    for p in sorted(files|{index}):sink.add(p,arcname=p.relative_to(root),recursive=False)
archive.chmod(0o600)
result={'campaign':campaign,'archive_sha256':sha(archive),'archive_bytes':archive.stat().st_size,'files':len(files)+1,'private_local_backup_only':True,'all_pool_and_native_objects_included':True}
(root/'private-backup-receipt.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result))
