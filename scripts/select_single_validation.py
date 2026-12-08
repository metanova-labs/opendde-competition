"""Reserve an independent validation panel from the prepared release pool, before inference."""

import argparse
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

from opendde_competition.codec import atomic_json, digest

DOMAIN = "opendde-single-launch-validation-20261208-v1:"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def select(metadata, available, known):
    unknown = set(known) - metadata.keys()
    if unknown:
        raise ValueError("Known-target exclusion lacks metadata: " + ", ".join(sorted(unknown)))
    proteins = {metadata[k]["protein_cluster"] for k in known}
    ligands = {metadata[k]["ligand_cluster"] for k in known}
    selected, counts = [], Counter()
    for key in sorted(
        available, key=lambda key: hashlib.sha256((DOMAIN + key).encode()).hexdigest()
    ):
        row = metadata[key]
        if (
            counts[row["stratum"]] >= 24
            or row["protein_cluster"] in proteins
            or row["ligand_cluster"] in ligands
        ):
            continue
        selected.append(key)
        counts[row["stratum"]] += 1
        proteins.add(row["protein_cluster"])
        ligands.add(row["ligand_cluster"])
        if len(selected) == 72:
            break
    if dict(counts) != dict.fromkeys(("small", "medium", "large"), 24):
        raise ValueError("Prepared pool cannot supply the frozen independent panel")
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pool", type=Path)
    parser.add_argument("preparation", type=Path)
    parser.add_argument("known", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--metadata", type=Path, nargs="+", required=True)
    args = parser.parse_args()
    preparation = json.loads(args.preparation.read_text())
    pool_sha = sha(args.pool)
    if pool_sha != preparation["definitions_sha256"]:
        raise ValueError("Prepared release pool changed")
    metadata = {}
    for path in args.metadata:
        for row in json.loads(path.read_text()):
            if row["system_id"] in metadata and row != metadata[row["system_id"]]:
                raise ValueError("Candidate metadata disagree across source audits")
            metadata[row["system_id"]] = row
    known = json.loads(args.known.read_text())
    available = {row["case"] for row in preparation["definition_sizes"]}
    identities = select(metadata, available, known)
    selected = {}
    with gzip.open(args.pool, "rt") as stream:
        for line in stream:
            row = json.loads(line)
            if row["id"] in identities:
                selected[row["id"]] = row
    if set(selected) != set(identities):
        raise ValueError("Release pool lacks selected definitions")
    args.output.mkdir(parents=True, exist_ok=False)
    atomic_json(args.output / "cases.json", [selected[key] for key in identities])
    atomic_json(
        args.output / "selection.json",
        {
            "domain": DOMAIN,
            "pool_sha256": pool_sha,
            "sources": {
                str(path): sha(path) for path in [args.preparation, args.known, *args.metadata]
            },
            "source_sha256": sha(Path(__file__)),
            "known_cases": known,
            "scope": "Frozen before any validation predictions. Twenty-four cases per workload stratum, excluding known cases and their PLINDER protein and ligand clusters; selected cases also have distinct clusters. No model outcome or experimental accuracy used in selection. Earlier reserved ColabFold panel remains untested and is not relabeled as this release-pool panel.",
            "cases": [
                {
                    "system_id": key,
                    "definition_sha256": digest(selected[key]),
                    "partition": "validation",
                    **{
                        k: metadata[key][k]
                        for k in ("stratum", "protein_cluster", "ligand_cluster")
                    },
                }
                for key in identities
            ],
        },
    )
    print(json.dumps({"selected": len(selected), "pool_sha256": pool_sha}))


if __name__ == "__main__":
    main()
