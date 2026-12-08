import numpy as np
from scipy.spatial.distance import cdist


def ligand_errors(coordinates, bonds, chirality, pocket, ligand, minimum_separation):
    x = np.asarray(coordinates, dtype=np.float64)
    errors = []
    for a, b, low, high in bonds:
        if not low <= np.linalg.norm(x[a] - x[b]) <= high:
            errors.append("bond_geometry")
            break
    for a, b, c, d, sign in chirality:
        volume = np.linalg.det(np.stack([x[b] - x[a], x[c] - x[a], x[d] - x[a]]))
        if volume * sign <= 1e-6:
            errors.append("chirality")
            break
    if cdist(x[list(pocket)], x[list(ligand)]).min() < minimum_separation:
        errors.append("interface_clash")
    return errors


def structure_errors(coordinates, job, minimum_separation=0.6):
    x = np.asarray(coordinates, dtype=np.float64)
    errors = ligand_errors(
        x,
        job["bonds"],
        job["chirality"],
        job.get("pocket", job["receptor"]),
        job["ligand"],
        minimum_separation,
    )
    positions = {job["atoms"][i]: i for i in job["receptor"]}
    bonds = []
    for name, index in positions.items():
        chain, residue, atom = name.split(":")
        neighbors = {
            "N": [(residue, "CA")],
            "CA": [(residue, "C")],
            "C": [(residue, "O"), (residue, "OXT"), (str(int(residue) + 1), "N")],
        }.get(atom, ())
        for other_residue, other_atom in neighbors:
            other = positions.get(f"{chain}:{other_residue}:{other_atom}")
            if other is not None:
                bonds.append((index, other))
    if bonds:
        lengths = np.linalg.norm(x[[a for a, _ in bonds]] - x[[b for _, b in bonds]], axis=1)
        if np.any((lengths < 1) | (lengths > 1.9)):
            errors.append("protein_backbone_bond_lengths")
    if (
        cdist(x[list(job["receptor"])], x[list(job["ligand"])]).min() < minimum_separation
        and "interface_clash" not in errors
    ):
        errors.append("interface_clash")
    return errors


def ranked_index(scores, errors):
    if not scores or len(scores) != len(errors) or not np.isfinite(scores).all():
        raise ValueError("Each candidate needs finite stock ranking and chemistry results")
    valid = [index for index, value in enumerate(errors) if not value]
    return max(valid or range(len(scores)), key=scores.__getitem__)
