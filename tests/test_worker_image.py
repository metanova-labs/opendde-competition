import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "seal_worker_image", Path(__file__).parents[1] / "scripts/seal_worker_image.py"
)
image = importlib.util.module_from_spec(spec)
spec.loader.exec_module(image)


@pytest.fixture
def assets(tmp_path):
    root = tmp_path / "assets"
    root.mkdir()
    (root / "checkpoint").mkdir()
    path = root / "checkpoint/model.pt"
    path.write_bytes(b"public model fixture")
    files = {"checkpoint/model.pt": {"bytes": path.stat().st_size, "sha256": image.digest(path)}}
    return root, files, tmp_path / "manifest.json"


def test_image_manifest_is_canonical_and_binds_only_verified_assets(assets):
    root, files, destination = assets
    receipt = image.seal(root, files, "sha256:" + "a" * 64, destination)
    raw = destination.read_bytes()
    assert receipt["manifest_sha256"] == hashlib.sha256(raw).hexdigest()
    assert json.loads(raw)["assets"] == files
    assert destination.stat().st_mode & 0o777 == 0o444
    assert root.stat().st_mode & 0o777 == 0o555
    root.chmod(0o755)
    (root / "checkpoint").chmod(0o755)


@pytest.mark.parametrize("fault", ["secret", "symlink", "corruption", "missing"])
def test_unexpected_image_contents_fail_before_publishing_manifest(assets, fault):
    root, files, destination = assets
    if fault == "secret":
        (root / "api-key.env").write_text("must not be included")
    elif fault == "symlink":
        (root / "extra").symlink_to(root / "checkpoint")
    elif fault == "corruption":
        (root / "checkpoint/model.pt").write_bytes(b"changed model fixture")
    else:
        (root / "checkpoint/model.pt").unlink()
    with pytest.raises(ValueError):
        image.seal(root, files, "sha256:" + "a" * 64, destination)
    assert not destination.exists()
