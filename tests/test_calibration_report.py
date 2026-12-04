import copy
from dataclasses import replace

from opendde_competition.calibration import (
    degradation_controls,
    propose_thresholds,
    validation_summary,
)
from opendde_competition.fidelity import Thresholds, compare


def test_calibration_proposal_uses_training_only(output, challenge):
    baseline = Thresholds()
    shifted = copy.deepcopy(output)
    for sample in shifted["predictions"]["case-a"]:
        for atom in sample["coordinates"][4:]:
            atom[0] += 2
    measured = compare(shifted, output, challenge, replace(baseline, ligand_rmsd=10))
    proposal = propose_thresholds([measured], baseline)
    assert proposal.ligand_rmsd >= 2.49
    assert baseline.ligand_rmsd == 1


def test_controls_and_uncertainty(output, challenge):
    controls = degradation_controls(output, challenge, Thresholds())
    assert controls["ligand_shift"]["rejected"]
    assert controls["metric_corruption"]["rejected"]
    summary = validation_summary([{"passed": True}] * 2)
    assert summary["observed_rate"] == 0
    assert summary["wilson_95_interval"][1] > 0.5
