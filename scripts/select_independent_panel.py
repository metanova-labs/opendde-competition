import argparse
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

import Bio
import rdkit
from panel_similarity import DataStructs, aligner, molecule, read, sequence_metrics


def rejection(pair, plan):
    if pair["global"]["identity"] >= plan["reject_global_identity_at_least"]:
        return "global_sequence"
    local = pair["local"]
    if (
        local["identity"] >= plan["reject_local_identity_at_least"]
        and local["paired_residues"] >= plan["local_minimum_paired_residues"]
        and max(local["coverage_first"], local["coverage_second"])
        >= plan["local_minimum_coverage_either_sequence"]
    ):
        return "shared_protein_region"
    if max(pair["ligand_tanimoto"]) >= plan["reject_tanimoto_either_at_least"]:
        return "ligand_similarity"
    if pair["same_nonempty_scaffold"] and plan["reject_same_nonempty_murcko_scaffold"]:
        return "shared_ligand_scaffold"
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--experimental", type=Path, required=True)
    parser.add_argument("--existing", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    inputs = {
        name: hashlib.sha256(getattr(args, name).read_bytes()).hexdigest()
        for name in ("plan", "cases", "experimental", "existing")
    }
    for name, key in (
        ("cases", "pool_cases_compressed_sha256"),
        ("experimental", "pool_experimental_compressed_sha256"),
    ):
        if inputs[name] != plan[key]:
            raise ValueError("Input differs from the frozen selection plan")
    cases = {row["id"]: row for row in read(args.cases)}
    truth = {row["id"]: row for row in read(args.experimental)}
    existing = sorted(row["id"] for row in read(args.existing))
    molecules = {}
    global_alignment, local_alignment = aligner("global"), aligner("local")

    def pair(first, second):
        for name in (first, second):
            if name not in molecules:
                molecules[name] = molecule(truth[name]["ccd_smiles"])
        a, b = [
            cases[name]["model_input"]["sequences"][0]["proteinChain"]["sequence"]
            for name in (first, second)
        ]
        fa, sa = molecules[first]
        fb, sb = molecules[second]
        return {
            "first": first,
            "second": second,
            "global": sequence_metrics(a, b, global_alignment),
            "local": sequence_metrics(a, b, local_alignment),
            "ligand_tanimoto": [
                DataStructs.TanimotoSimilarity(x, y) for x, y in zip(fa, fb, strict=True)
            ],
            "same_nonempty_scaffold": sa is not None and sa == sb,
        }

    selected, rejected, accepted_pairs, counts = [], [], [], Counter()
    for name in sorted(
        cases,
        key=lambda name: hashlib.sha256((plan["selection_domain"] + name).encode()).hexdigest(),
    ):
        stratum = cases[name]["stratum"]
        if name in existing or counts[stratum] == plan["per_stratum"]:
            continue
        comparisons = []
        for other in [*existing, *selected]:
            result = pair(name, other)
            reason = rejection(result, plan)
            if reason:
                rejected.append({"case": name, "reason": reason, "comparison": result})
                break
            comparisons.append(result)
        else:
            selected.append(name)
            counts[stratum] += 1
            accepted_pairs.extend(comparisons)
            print(json.dumps({"selected": name, "counts": dict(counts)}), flush=True)
        if all(counts[stratum] == plan["per_stratum"] for stratum in plan["strata"]):
            break
    if not all(counts[stratum] == plan["per_stratum"] for stratum in plan["strata"]):
        raise ValueError("Insufficient eligible cases under the frozen screening rules")
    args.output.mkdir(parents=True, exist_ok=False)
    raw_cases = json.dumps(
        [cases[name] for name in selected], sort_keys=True, separators=(",", ":")
    ).encode()
    (args.output / "cases.json").write_bytes(raw_cases)
    (args.output / "cases.json.gz").write_bytes(gzip.compress(raw_cases, mtime=0))
    raw_truth = json.dumps(
        [truth[name] | {"partition": "validation"} for name in selected],
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    (args.output / "experimental.json").write_bytes(raw_truth)
    (args.output / "experimental.json.gz").write_bytes(gzip.compress(raw_truth, mtime=0))
    report = {
        "schema": 1,
        "prediction_outputs_examined": False,
        "versions": {"biopython": Bio.__version__, "rdkit": rdkit.__version__},
        "input_sha256": inputs,
        "selected": selected,
        "strata": dict(counts),
        "rejected": rejected,
        "accepted_comparisons": accepted_pairs,
    }
    (args.output / "selection.json").write_text(
        json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n"
    )
    protocol = plan["inference"] | {
        "schema": 1,
        "cases_sha256": hashlib.sha256(raw_cases).hexdigest(),
        "status": "frozen additional validation; prediction results remain sealed until a policy is frozen",
        "selection_plan_sha256": inputs["plan"],
        "reference_policy": "stock deterministic=false",
        "timing_policy": "instrumented persistent-model research only; not competition timings",
        "failure_policy": plan["failure_policy"],
    }
    (args.output / "protocol.json").write_text(json.dumps(protocol, indent=2) + "\n")
    (args.output / "preparation.json").write_text(
        json.dumps(
            {"inputs": inputs, "cases": len(selected), "rejected_inputs": len(rejected)}, indent=2
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
