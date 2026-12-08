import ast
import copy
import importlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from opendde_competition.chemistry import ranked_index, structure_errors

CODE = Path(__file__).resolve().parents[1]


class Tensor:
    def __init__(self, value):
        self.value = value

    def detach(self):
        return self

    float = cpu = detach

    def numpy(self):
        return self.value


@pytest.mark.parametrize(
    "filtered,all_invalid,selected", [(False, False, 0), (True, False, 1), (True, True, 0)]
)
def test_adapter_keeps_coordinates_and_metrics_from_same_selected_sample(
    challenge, output, filtered, all_invalid, selected
):
    program = ast.parse((CODE / "examples/default_opendde/main.py").read_text())
    capture = next(
        n for n in ast.walk(program) if isinstance(n, ast.FunctionDef) and n.name == "capture"
    )
    job = challenge.payload()["jobs"][0]
    values = [np.array(s["coordinates"], dtype=np.float32) for s in output["predictions"]["case-a"]]
    values[0][5] = values[0][4]
    if all_invalid:
        for value in values:
            value[5] = value[4]
    atoms = SimpleNamespace(coord=values[0])
    atoms.copy = lambda: copy.deepcopy(atoms)
    dumped, collected = [], {}
    namespace = {
        "np": np,
        "json": json,
        "sys": sys,
        "stock_dump": lambda **kwargs: dumped.append(kwargs),
        "requested": {"case-a": job},
        "identities": lambda atoms: job["atoms"],
        "output_samples": 1,
        "chemical_ranking": filtered,
        "challenge": {"schema": 1},
        "collected": collected,
        "_repair_terminal_oxt_coordinates": lambda atoms: None,
        "plain": lambda value, compact: np.asarray(value).tolist(),
        "ranked_index": ranked_index,
        "structure_errors": structure_errors,
    }
    exec(
        compile(ast.Module(body=[capture], type_ignores=[]), "reference-capture", "exec"), namespace
    )
    namespace["capture"](
        pdb_id="case-a",
        atom_array=atoms,
        pred_dict={
            "coordinate": [Tensor(v) for v in values],
            "summary_confidence": [{"ranking_score": score} for score in (0.9, 0.8, 0.7)],
            "full_data": [{"confidence": score} for score in (0.91, 0.83, 0.72)],
        },
    )
    assert len(dumped) == 1
    assert len(collected["case-a"]) == 1
    answer = collected["case-a"][0]
    np.testing.assert_array_equal(answer["coordinates"], values[selected])
    assert answer["metrics"] == {"confidence": (0.91, 0.83, 0.72)[selected]}


def test_reference_package_carries_exact_shared_chemistry(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(CODE / "scripts"))
    package = importlib.import_module("package_reference")
    package.write_reference(tmp_path, CODE, chemical_ranking=True)
    assert (tmp_path / "chemistry.py").read_bytes() == (
        CODE / "src/opendde_competition/chemistry.py"
    ).read_bytes()
    assert json.loads((tmp_path / "settings.json").read_text())["chemical_ranking"] is True
    with pytest.raises(ValueError, match="must be empty"):
        package.write_reference(tmp_path, CODE)
    with pytest.raises(ValueError, match="single reference answer"):
        package.write_reference(tmp_path / "bad", CODE, chemical_ranking=True, output_samples=5)
