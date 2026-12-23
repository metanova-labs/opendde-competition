"""Unit tests for single-structure-v4 evaluator, 3-tier batch gate, 2-stage confirmation, and v3 pool registration."""

import hashlib
import json
import math
from dataclasses import asdict

import numpy as np
import pytest

from opendde_competition.challenge import Case
from opendde_competition.codec import digest
from opendde_competition.pool import register_pool
from opendde_competition.single_v4 import (
    PolicyV4,
    assess_batch_v4,
    assess_v4,
    calibrate_v4,
    core_receptor_indices,
    dynamic_pocket_indices,
    round_decision,
    speed_decision,
)


def _make_case(case_id="case-000", stratum="small:analogue", seq_cluster="cl-001"):
    atoms = (
        "A:1:N", "A:1:CA", "A:1:C", "A:1:O",
        "A:2:N", "A:2:CA", "A:2:C", "A:2:O",
        "A:3:N", "A:3:CA", "A:3:C", "A:3:O",
        "L:1:C1", "L:1:O1", "L:1:O2",
    )
    elements = ("N", "C", "C", "O") * 3 + ("C", "O", "O")
    receptor = tuple(range(12))
    ligand = (12, 13, 14)
    perm_id = tuple(range(15))
    perm_sw = tuple(range(12)) + (12, 14, 13)
    atom_to_token = (0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 4, 5)
    n_tok = 6
    metric_shapes = {
        "atom_plddt": (15,),
        "ptm": (),
        "iptm": (),
        "token_pair_pae": (n_tok, n_tok),
        "token_pair_pde": (n_tok, n_tok),
        "contact_probs": (n_tok, n_tok),
    }
    return Case(
        id=case_id,
        stratum=stratum,
        model_input={"sequence": "AAA", "ligand": "O=CO"},
        atoms=atoms,
        elements=elements,
        receptor=receptor,
        ligand=ligand,
        pocket=(1, 5, 9),
        permutations=(perm_id, perm_sw),
        metric_shapes=metric_shapes,
        bonds=((12, 13, 1.0, 1.8), (12, 14, 1.0, 1.8)),
        chain_order=("A", "L"),
        atom_to_token=atom_to_token,
        metric_atom_axes={"atom_plddt": (0,)},
        metric_token_axes={
            "token_pair_pae": (0, 1),
            "token_pair_pde": (0, 1),
            "contact_probs": (0, 1),
        },
        seq_cluster=seq_cluster,
    )


def _make_sample(shift_lig=(0.0, 0.0, 0.0), plddt_tail=0.92, iptm=0.90, ptm=0.93, contact_pl=0.80, pae_pl=2.0, pde_pl=0.5, noise=0.0):
    coords = np.array(
        [
            [0.00, 0.00, 0.00], [1.46, 0.00, 0.00], [2.20, 1.32, 0.00], [2.20, 2.56, 0.00],
            [3.35, 0.65, 0.00], [4.10, 1.90, 0.30], [5.40, 1.90, 1.08], [5.40, 1.90, 2.32],
            [6.45, 2.40, 0.45], [7.80, 2.40, 1.00], [8.50, 3.70, 0.60], [8.50, 4.94, 0.60],
            [4.10, 5.40, 0.30], [3.10, 6.20, 0.30], [5.10, 6.20, 0.30],
        ],
        dtype=np.float64,
    )
    coords[12:] += np.asarray(shift_lig, dtype=np.float64)
    if noise:
        rng = np.random.default_rng(7)
        coords += rng.normal(0.0, noise, size=coords.shape)

    plddt = np.full(15, 0.94, dtype=np.float64)
    plddt[8:12] = plddt_tail
    pae = np.full((6, 6), 1.0, dtype=np.float64)
    pae[:3, 3:] = pae_pl
    pae[3:, :3] = pae_pl
    pde = np.full((6, 6), 0.3, dtype=np.float64)
    pde[:3, 3:] = pde_pl
    pde[3:, :3] = pde_pl
    cp = np.full((6, 6), 0.9, dtype=np.float64)
    cp[:3, 3:] = contact_pl
    cp[3:, :3] = contact_pl
    metrics = {
        "atom_plddt": plddt,
        "ptm": np.array(ptm, dtype=np.float64),
        "iptm": np.array(iptm, dtype=np.float64),
        "token_pair_pae": pae,
        "token_pair_pde": pde,
        "contact_probs": cp,
    }
    return coords, metrics


def test_dynamic_pocket_and_ordered_core_masks():
    case = _make_case()
    plddt_4res = np.array([0.95] * 12 + [0.45] * 4 + [0.95] * 3)

    class _MiniCase:
        receptor = tuple(range(16))
        ligand = (16, 17, 18)
        atoms = tuple(f"A:{r}:{a}" for r in range(1, 5) for a in ("N", "CA", "C", "O")) + (
            "L:1:C1", "L:1:O1", "L:1:O2",
        )

    assert core_receptor_indices({"atom_plddt": plddt_4res}, _MiniCase(), threshold=0.70) == list(range(12))
    assert core_receptor_indices({"atom_plddt": np.full(19, 0.40)}, _MiniCase(), threshold=0.70) == list(range(16))

    coords, _ = _make_sample()
    pkt = dynamic_pocket_indices(coords, case, cutoff=6.0)
    assert len(pkt) >= 3 and set(pkt) <= set(case.receptor)


def test_unimodal_switches_and_diffuse_nonbinder_retained():
    case = _make_case()
    policy = PolicyV4()

    refs_uni = [_make_sample(shift_lig=(0.0, 0.0, 0.0)), _make_sample(shift_lig=(0.2, 0.0, 0.0)), _make_sample(shift_lig=(0.0, 0.2, 0.0))]
    cal_uni = calibrate_v4(refs_uni, case, policy)
    assert cal_uni["status"] == "eligible"
    assert cal_uni["unimodal_prot"] is True
    assert cal_uni["unimodal_lig"] is True

    refs_diff = [_make_sample(shift_lig=(0.0, 0.0, 0.0)), _make_sample(shift_lig=(5.0, 0.0, 0.0)), _make_sample(shift_lig=(0.0, 6.0, 0.0))]
    cal_diff = calibrate_v4(refs_diff, case, policy)
    assert cal_diff["status"] == "eligible"
    assert cal_diff["unimodal_prot"] is True
    assert cal_diff["unimodal_lig"] is False

    cand_diff = _make_sample(shift_lig=(3.0, 2.0, 0.0))
    assert assess_v4(cand_diff, refs_diff, cal_diff, case, policy)["passed"] is True

    cand_erased = _make_sample(shift_lig=(3.0, 2.0, 0.0), contact_pl=0.0)
    res_erased = assess_v4(cand_erased, refs_diff, cal_diff, case, policy)
    assert res_erased["passed"] is False and "contact_probs" in res_erased["failures"]


def test_rigid_transform_and_ligand_symmetry_invariance():
    case = _make_case()
    policy = PolicyV4()
    refs = [_make_sample(), _make_sample(shift_lig=(0.1, 0.0, 0.0)), _make_sample(shift_lig=(0.0, 0.1, 0.0))]
    cal = calibrate_v4(refs, case, policy)

    coords, metrics = _make_sample()
    theta = 1.1
    rot = np.array([[math.cos(theta), -math.sin(theta), 0], [math.sin(theta), math.cos(theta), 0], [0, 0, 1]])
    perm = list(range(12)) + [12, 14, 13]
    tperm = [0, 1, 2, 3, 5, 4]
    rot_coords = coords[perm] @ rot + np.array([20.0, -14.0, 8.5])
    rot_metrics = {
        "atom_plddt": metrics["atom_plddt"][perm],
        "ptm": metrics["ptm"].copy(),
        "iptm": metrics["iptm"].copy(),
        "token_pair_pae": metrics["token_pair_pae"][np.ix_(tperm, tperm)],
        "token_pair_pde": metrics["token_pair_pde"][np.ix_(tperm, tperm)],
        "contact_probs": metrics["contact_probs"][np.ix_(tperm, tperm)],
    }
    res = assess_v4((rot_coords, rot_metrics), refs, cal, case, policy)
    assert res["passed"] is True
    assert res["match"]["symmetry"] == 1
    assert res["match"]["distances"]["ligand_pocket_rmsd"] < 1e-6


def test_ptm_tightened_cap_and_3A_shift_rejected():
    case = _make_case()
    policy = PolicyV4()
    refs = [_make_sample(), _make_sample(shift_lig=(0.1, 0.0, 0.0)), _make_sample(shift_lig=(0.0, 0.1, 0.0))]
    cal = calibrate_v4(refs, case, policy)

    res_shift = assess_v4(_make_sample(shift_lig=(3.2, 0.0, 0.0)), refs, cal, case, policy)
    assert res_shift["passed"] is False and "ligand_pocket_rmsd" in res_shift["failures"]

    res_ptm = assess_v4(_make_sample(ptm=0.86), refs, cal, case, policy)
    assert res_ptm["passed"] is False and "ptm" in res_ptm["failures"]


def test_three_tier_batch_gate_speed_and_two_stage_round_decisions():
    policy = PolicyV4()
    good = {
        "passed": True,
        "chem_valid": True,
        "unimodal_prot": True,
        "unimodal_lig": True,
        "match": {
            "distances": {
                "protein_core_rmsd": 0.50,
                "ligand_pocket_rmsd": 0.62,
                "atom_plddt": 0.014,
                "ptm": 0.002,
                "iptm": 0.008,
                "token_pair_pae": 0.51,
                "token_pair_pde": 0.19,
                "contact_probs": 0.016,
            }
        },
    }
    miss = {**good, "passed": False}
    assert assess_batch_v4([good] * 37 + [miss] * 3, policy)["passed"] is True
    assert assess_batch_v4([good] * 35 + [miss] * 5, policy)["passed"] is False

    drifted = {
        **good,
        "match": {"distances": {**good["match"]["distances"], "contact_probs": 0.040}},
    }
    res_drift = assess_batch_v4([drifted] * 40, policy)
    assert res_drift["passed"] is False and "contact_probs" in res_drift["median_failures"]

    bad_chem = {**good, "chem_valid": False, "passed": False}
    res_chem = assess_batch_v4([good] * 37 + [bad_chem] * 3, policy)
    assert res_chem["passed"] is False and res_chem["chem_floor_passed"] is False

    timing = {"repeats": 1, "relative_margin": 0.10, "absolute_margin": 1.0, "maximum_cv": 0.10}
    speed = speed_decision(8.0, 10.0, [10.0, 10.2, 9.8], timing)
    assert speed["stable"] is True and speed["faster"] is True and speed["speedup"] == pytest.approx(1.25)

    assert round_decision(True, True, True, stage=1, confirmation_stages=2) == {
        "outcome": "awaiting_stage2_confirmation",
        "promoted": False,
        "stage": 1,
    }
    assert round_decision(True, True, True, stage=1, confirmation_stages=2, batched=True) == {
        "outcome": "batch_qualified",
        "promoted": False,
        "stage": 1,
    }
    assert round_decision(False, True, True, stage=2, confirmation_stages=2) == {
        "outcome": "stage2_fidelity_failed",
        "promoted": False,
        "stage": 2,
    }
    assert round_decision(True, False, True, stage=2, confirmation_stages=2) == {
        "outcome": "stage2_not_faster",
        "promoted": False,
        "stage": 2,
    }
    assert round_decision(True, True, True, stage=2, confirmation_stages=2) == {
        "outcome": "promoted",
        "promoted": True,
        "stage": 2,
    }
    assert round_decision(True, True, True, stage=1, confirmation_stages=1) == {
        "outcome": "promoted",
        "promoted": True,
        "stage": 1,
    }


def test_register_pool_schema_v3_requires_seq_cluster(tmp_path):
    rows = [
        asdict(_make_case("ana-000", "small:analogue", "cl-a-000")),
        asdict(_make_case("rnd-000", "small:random", "cl-r-000")),
    ]
    defs = tmp_path / "pool.jsonl"
    defs.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    sha = hashlib.sha256(defs.read_bytes()).hexdigest()

    uploaded = {}
    posted = []

    class FakeApi:
        def upload(self, path, kind):
            assert kind == "manifest"
            raw = path.read_bytes()
            h = hashlib.sha256(raw).hexdigest()
            uploaded[h] = raw
            return h

        def request(self, method, path, body, timeout=None):
            assert method == "POST" and path == "/v1/pools"
            posted.append(body)
            return {"digest": digest(body), "cases": len(body["cases"])}

    receipt = register_pool(FakeApi(), defs, sha, {"origin": "test"}, "v4-test", tmp_path / "receipt.json")
    assert receipt["cases"] == 2
    assert posted[0]["schema_version"] == 3
    assert [c["seq_cluster"] for c in posted[0]["cases"]] == ["cl-a-000", "cl-r-000"]

    bad_defs = tmp_path / "bad.jsonl"
    bad_row = dict(rows[0]) | {"seq_cluster": ""}
    bad_defs.write_text(json.dumps(bad_row) + "\n")
    with pytest.raises(ValueError, match="seq_cluster"):
        register_pool(FakeApi(), bad_defs, hashlib.sha256(bad_defs.read_bytes()).hexdigest(), {}, "v4-bad", tmp_path / "r2.json")
