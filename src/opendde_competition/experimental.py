import re
from dataclasses import dataclass

import numpy as np

from .codec import digest
from .fidelity import aligned, rmsd


def reference_document(case, definition_digest, truth):
    if truth["id"] != case.id:
        raise ValueError("Experimental case identity differs")
    value = {key: truth[key] for key in ("id", "source_sha256", "indices", "coordinates")}
    value |= {"schema": 1, "definition_digest": definition_digest}
    ExperimentalReference.from_dict(value, case, definition_digest)
    return value


@dataclass(frozen=True)
class ExperimentalReference:
    target: np.ndarray
    observed: frozenset[int]
    sha256: str

    @classmethod
    def from_dict(cls, value, case, definition_digest):
        if (
            set(value)
            != {"schema", "id", "definition_digest", "source_sha256", "indices", "coordinates"}
            or type(value["schema"]) is not int
            or value["schema"] != 1
            or value["id"] != case.id
            or value["definition_digest"] != definition_digest
            or not isinstance(value["source_sha256"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", value["source_sha256"])
        ):
            raise ValueError("Experimental reference must bind the exact input and source")
        indices = value["indices"]
        if (
            not isinstance(indices, list)
            or any(type(i) is not int or not 0 <= i < len(case.atoms) for i in indices)
            or indices != sorted(set(indices))
            or not set(case.ligand) <= set(indices)
        ):
            raise ValueError("Experimental atom mapping is incomplete or invalid")
        coordinates = np.asarray(value["coordinates"], dtype=np.float64)
        if coordinates.shape != (len(indices), 3) or not np.isfinite(coordinates).all():
            raise ValueError("Experimental coordinates must be complete and finite")
        target = np.zeros((len(case.atoms), 3), dtype=np.float64)
        target[indices] = coordinates
        pocket = sorted(set(case.pocket) & set(indices))
        if len(pocket) < 3 or np.linalg.matrix_rank(target[pocket] - target[pocket].mean(0)) < 2:
            raise ValueError("Experimental pocket needs three noncollinear observed anchors")
        if any({p[i] for i in indices} != set(indices) for p in case.permutations):
            raise ValueError("Chemical symmetry must preserve the observed experimental atoms")
        return cls(target, frozenset(indices), digest(value))

    def alternatives(self, sample, case, policy, *, all_symmetries=False):
        protein = sorted(set(case.receptor) & self.observed)
        pocket = sorted(set(case.pocket) & self.observed)
        alternatives, witnesses = {}, []
        for symmetry, permutation in enumerate(case.permutations):
            moving = sample[0][list(permutation)]
            whole = aligned(moving, self.target, protein)
            local = aligned(moving, self.target, pocket)
            errors = {
                "protein_rmsd": rmsd(whole[protein], self.target[protein]),
                "ligand_rmsd": rmsd(local[list(case.ligand)], self.target[list(case.ligand)]),
            }
            accepted = frozenset(
                key
                for key, value in errors.items()
                if value <= policy.bounds[key][0]
                and (key != "protein_rmsd" or len(protein) == len(case.receptor))
            )
            row = {"symmetry": symmetry, "distances": errors}
            alternatives.setdefault(accepted, row)
            if "ligand_rmsd" in accepted:
                witnesses.append((accepted, row))
        if all_symmetries:
            return witnesses
        return [
            (accepted, row)
            for accepted, row in alternatives.items()
            if not any(accepted < other for other in alternatives)
        ]

    def interface_alternative(self, candidate, reference, case, symmetry):
        if "contact_probs" not in case.metric_shapes or not case.atom_to_token:
            return None
        if any(p[i] != i for p in case.permutations for i in case.receptor):
            return None
        values = candidate[1]["contact_probs"]
        if values.min() < -1e-6 or values.max() > 1 + 1e-6:
            return None
        representatives = []
        for token in range(max(case.atom_to_token) + 1):
            atoms = [i for i, value in enumerate(case.atom_to_token) if value == token]
            if len(atoms) == 1:
                representatives.append(atoms[0])
            else:
                names = {case.atoms[i].rsplit(":", 1)[-1]: i for i in atoms}
                if "CA" not in names:
                    return None
                representatives.append(names.get("CB", names["CA"]))
        receptor = np.array([i in case.receptor for i in representatives])
        observed = np.array([i in self.observed for i in representatives])
        cross = receptor[:, None] != receptor[None, :]
        known = cross & observed[:, None] & observed[None, :]
        coordinates = self.target[representatives]
        contacts = np.linalg.norm(coordinates[:, None] - coordinates[None, :], axis=-1) < 8
        classes = {"positive": known & contacts, "negative": known & ~contacts}
        if not all(mask.any() for mask in classes.values()):
            return None
        pocket = sorted(set(case.pocket) & self.observed)
        errors = [
            rmsd(
                aligned(reference[0][list(p)], self.target, pocket)[list(case.ligand)],
                self.target[list(case.ligand)],
            )
            for p in case.permutations
        ]
        reference_symmetry = int(np.argmin(errors))

        def measured(sample, chosen):
            mapping = case.token_permutation(case.permutations[chosen])
            value = sample[1]["contact_probs"][np.ix_(mapping, mapping)]
            return {
                key: float(np.abs(value[mask] - contacts[mask]).mean())
                for key, mask in classes.items()
            }

        errors, bounds = measured(candidate, symmetry), measured(reference, reference_symmetry)
        if any(errors[key] > bounds[key] for key in errors):
            return None
        return (
            known,
            cross & ~known,
            {
                "native_candidate_symmetry": symmetry,
                "native_reference_symmetry": reference_symmetry,
                "native_errors": errors,
                "native_bounds": bounds,
                "observed_interface_pairs": int(known.sum()),
                "unobserved_interface_pairs": int((cross & ~known).sum()),
            },
        )
