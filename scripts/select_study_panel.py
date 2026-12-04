import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

DOMAIN = "opendde-calibration-20261204-v1:"


def select(rows):
    chosen, proteins, ligands, counts = [], set(), set(), Counter()
    for row in sorted(
        rows, key=lambda row: hashlib.sha256((DOMAIN + row["system_id"]).encode()).hexdigest()
    ):
        stratum = row["stratum"]
        if (
            row["entry_pdb_id"] in {"1azm", "1fkj"}
            or counts[stratum] >= 20
            or row["protein_cluster"] in proteins
            or row["ligand_cluster"] in ligands
        ):
            continue
        chosen.append(row | {"partition": "calibration" if counts[stratum] < 10 else "validation"})
        counts[stratum] += 1
        proteins.add(row["protein_cluster"])
        ligands.add(row["ligand_cluster"])
    if counts != {"small": 20, "medium": 20, "large": 20}:
        raise ValueError("Insufficient independent cluster representatives for the study")
    return chosen


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pool", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(
        json.dumps(select(json.loads(args.pool.read_text())), indent=2, sort_keys=True) + "\n"
    )


if __name__ == "__main__":
    main()
