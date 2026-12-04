import tarfile

import pytest

from opendde_competition.artifacts import ArchiveLimits, ArtifactStore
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


@pytest.mark.parametrize(
    "name", ["../escape", "/absolute", "a/../../escape", "a\\b", "a//b", "./a"]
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


def test_storage_quota_is_enforced_before_expansion(tmp_path, archive_factory):
    path, digest = archive_factory()
    limits = ArchiveLimits(expanded_bytes=1024, storage_bytes=100)
    with pytest.raises(ValueError, match="storage quota"):
        ArtifactStore(tmp_path / "bounded", limits).ingest(path, digest)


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
