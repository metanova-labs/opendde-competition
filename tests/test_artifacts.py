import hashlib
import io
import os
import tarfile

import pytest

from opendde_competition.artifacts import ArchiveLimits, ArtifactStore, StorageUnavailable
from opendde_competition.cli import pack


def test_ingest_and_materialize(tmp_path, archive_factory):
    path, digest = archive_factory()
    store = ArtifactStore(tmp_path / "artifacts")
    artifact = store.ingest(path, digest)
    assert store.ingest(path, digest) == artifact
    artifact.directory.joinpath("main.py").chmod(0o644)
    artifact.directory.joinpath("main.py").write_text("tampered")
    materialized = store.materialize(digest, tmp_path / "fresh")
    assert materialized.directory.joinpath("main.py").read_text() == "print('fixture')\n"


def test_materialized_tree_is_readable_under_private_umask(tmp_path, archive_factory):
    path, digest = archive_factory(
        {
            "submission.json": '{"schema":1,"entrypoint":["/bin/sh"]}',
            "nested/module.py": "value = 1",
        }
    )
    previous = os.umask(0o077)
    try:
        store = ArtifactStore(tmp_path / "artifacts")
        store.ingest(path, digest)
        artifact = store.materialize(digest, tmp_path / "execution")
    finally:
        os.umask(previous)
    for directory in (artifact.directory, artifact.directory / "nested"):
        assert directory.stat().st_mode & 0o777 == 0o755
    assert (artifact.directory / "nested/module.py").stat().st_mode & 0o777 == 0o444
    assert store.root.stat().st_mode & 0o077 == 0


@pytest.mark.parametrize(
    "name", ["../escape", "/absolute", "a/../../escape", "a\\b", "a//b", "a/./b"]
)
def test_reject_unsafe_paths(tmp_path, archive_factory, name):
    path, digest = archive_factory({name: "bad"})
    with pytest.raises(ValueError, match="Unsafe"):
        ArtifactStore(tmp_path / "artifacts").ingest(path, digest)
    assert not (tmp_path / "escape").exists()


@pytest.mark.parametrize(
    "kind", [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE, tarfile.CHRTYPE]
)
def test_reject_special_files(tmp_path, archive_factory, kind):
    member = tarfile.TarInfo("unsafe")
    member.type = kind
    member.linkname = "/etc/passwd"
    path, digest = archive_factory(members=[member])
    with pytest.raises(ValueError, match="regular"):
        ArtifactStore(tmp_path / "artifacts").ingest(path, digest)


def test_reject_duplicate_and_expansion(tmp_path, archive_factory):
    duplicate = tarfile.TarInfo("main.py")
    path, digest = archive_factory(members=[duplicate])
    with pytest.raises(ValueError, match="Duplicate"):
        ArtifactStore(tmp_path / "a").ingest(path, digest)
    path, digest = archive_factory({"large": "0" * 10000})
    with pytest.raises(ValueError, match="Expanded"):
        ArtifactStore(tmp_path / "b", ArchiveLimits(expanded_bytes=100)).ingest(path, digest)


def test_reject_hash_and_manifest(tmp_path, archive_factory):
    path, _ = archive_factory()
    with pytest.raises(ValueError, match="digest mismatch"):
        ArtifactStore(tmp_path / "a").ingest(path, "0" * 64)
    path, digest = archive_factory(
        {"submission.json": '{"schema":1,"schema":1,"entrypoint":["/bin/sh"]}'}
    )
    with pytest.raises(ValueError, match="Duplicate JSON"):
        ArtifactStore(tmp_path / "b").ingest(path, digest)


def test_missing_manifest_is_an_invalid_package(tmp_path, archive_factory):
    path, digest = archive_factory({"main.py": "print('missing manifest')"})
    with pytest.raises(ValueError, match="manifest"):
        ArtifactStore(tmp_path / "artifacts").ingest(path, digest)


def test_storage_quota_is_enforced_before_expansion(tmp_path, archive_factory):
    path, digest = archive_factory()
    limits = ArchiveLimits(expanded_bytes=1024, storage_bytes=100)
    with pytest.raises(StorageUnavailable, match="storage quota"):
        ArtifactStore(tmp_path / "bounded", limits).ingest(path, digest)


def test_previous_packages_can_be_removed_and_downloaded_again(tmp_path, archive_factory):
    path, digest = archive_factory()
    store = ArtifactStore(tmp_path / "cache")
    store.ingest(path, digest)
    stale = store.root / "stage-interrupted"
    stale.mkdir()
    (stale / "partial").write_bytes(b"interrupted extraction")
    store.clear()
    assert {p.name for p in store.root.iterdir()} == {"ingest.lock"}
    store.ingest(path, digest)
    materialized = store.materialize(digest, tmp_path / "execution")
    assert (materialized.directory / "main.py").read_text() == "print('fixture')\n"


def test_cache_cleanup_does_not_follow_a_link(tmp_path):
    protected = tmp_path / "protected"
    protected.mkdir()
    (protected / "keep").write_bytes(b"preserve")
    store = ArtifactStore(tmp_path / "cache")
    (store.root / ("a" * 64)).symlink_to(protected, target_is_directory=True)
    with pytest.raises(StorageUnavailable):
        store.clear()
    assert (protected / "keep").read_bytes() == b"preserve"


def test_pack_preserves_executable_and_is_reproducible(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "submission.json").write_text('{"schema":1,"entrypoint":["/submission/run"]}')
    (source / "run").write_text("#!/bin/sh\nexit 0\n")
    (source / "run").chmod(0o755)
    first, second = tmp_path / "first.tar.gz", tmp_path / "second.tar.gz"
    assert pack(source, first) == pack(source, second)
    with tarfile.open(first) as archive:
        assert archive.getmember("run").mode == 0o555


def test_accepts_dot_prefixed_tar_c_dir_dot_archives(tmp_path):
    """Archives created with `tar -czf out.tar.gz -C dir .` include `.` and `./...` entries."""
    archive_path = tmp_path / "dot.tar.gz"
    with tarfile.open(archive_path, "w:gz") as tf:
        root_dir = tarfile.TarInfo(".")
        root_dir.type = tarfile.DIRTYPE
        root_dir.mode = 0o755
        tf.addfile(root_dir)
        for name, data in (
            ("./submission.json", b'{"schema":1,"entrypoint":["/opt/python/current/bin/python","/submission/main.py"]}'),
            ("./main.py", b"print('ok')\n"),
        ):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o644
            tf.addfile(info, io.BytesIO(data))
    sha = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    art = ArtifactStore(tmp_path / "store").ingest(archive_path, sha)
    assert (art.directory / "main.py").read_text() == "print('ok')\n"
