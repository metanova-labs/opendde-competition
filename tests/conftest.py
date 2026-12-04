import hashlib
import io
import json
import tarfile

import pytest

from opendde_competition.challenge import Case, Challenge


@pytest.fixture
def case():
    return Case(
        "case-a",
        "small",
        {"sequence": "TEST", "ligand": "fixture"},
        ("A:1:C", "A:2:C", "A:3:C", "A:4:C", "L:1:C", "L:2:O", "L:3:O"),
        ("C", "C", "C", "C", "C", "O", "O"),
        (0, 1, 2, 3),
        (4, 5, 6),
        (0, 1, 2, 3),
        (tuple(range(7)), (0, 1, 2, 3, 4, 6, 5)),
        {"confidence": ()},
        ((4, 5, 0.8, 1.8), (4, 6, 0.8, 1.8)),
    )


@pytest.fixture
def challenge(case):
    return Challenge((case,), 3, (101,), nonce="test-nonce")


@pytest.fixture
def output(challenge):
    samples = []
    for index in range(challenge.samples):
        delta = index * 0.1
        samples.append(
            {
                "atoms": list(challenge.cases[0].atoms),
                "coordinates": [
                    [0, 0, 0],
                    [2, 0, 0],
                    [0, 2, 0],
                    [0, 0, 2],
                    [3 + delta, 3, 3],
                    [4 + delta, 3, 3],
                    [3 + delta, 4, 3],
                ],
                "metrics": {"confidence": 0.8},
            }
        )
    return {"schema": 1, "nonce": challenge.nonce, "predictions": {"case-a": samples}}


@pytest.fixture
def archive_factory(tmp_path):
    count = 0

    def create(files=None, members=None):
        nonlocal count
        count += 1
        path = tmp_path / f"package-{count}.tar.gz"
        if files is None:
            files = {
                "submission.json": json.dumps(
                    {"schema": 1, "entrypoint": ["/usr/local/bin/python", "/submission/main.py"]}
                ),
                "main.py": "print('fixture')\n",
            }
        with tarfile.open(path, "w:gz") as tar:
            for name, text in files.items():
                raw = text.encode()
                member = tarfile.TarInfo(name)
                member.size = len(raw)
                tar.addfile(member, io.BytesIO(raw))
            for member in members or []:
                tar.addfile(member)
        return path, hashlib.sha256(path.read_bytes()).hexdigest()

    return create
