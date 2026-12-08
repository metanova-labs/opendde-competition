"""Join verified public alignments to prepared molecular inputs without predictions."""

import argparse
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

from opendde_competition.challenge import Case
from opendde_competition.codec import atomic_json, dumps


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("alignments", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = json.loads((args.alignments / "report.json").read_text())
    available = {r["sequence_sha256"]: r for r in report["results"] if r["status"] == "verified"}
    args.output.mkdir(parents=True, exist_ok=False)
    counts, failures, sizes = Counter(), [], []
    output = args.output / "cases.jsonl.gz"
    with (
        args.cases.open() as source,
        output.open("wb") as file,
        gzip.GzipFile(fileobj=file, mode="wb", mtime=0, compresslevel=3) as target,
    ):
        for line in source:
            row = json.loads(line)
            protein = row["model_input"]["sequences"][0]["proteinChain"]
            sequence = protein["sequence"]
            sequence_sha = hashlib.sha256(sequence.encode()).hexdigest()
            alignment = available.get(sequence_sha)
            if alignment is None:
                failures.append({"case": row["id"], "reason": "No verified public alignment"})
                continue
            path = args.alignments / f"{sequence_sha}.a3m.gz"
            if sha(path) != alignment["compressed_sha256"]:
                raise ValueError("Frozen alignment archive changed")
            with gzip.open(path, "rb") as stream:
                raw = stream.read(16 * 1024**2 + 1)
            if len(raw) > 16 * 1024**2 or hashlib.sha256(raw).hexdigest() != alignment["sha256"]:
                raise ValueError("Alignment content differs from its receipt")
            unpaired = raw.decode("ascii")
            if unpaired.splitlines()[1] != sequence:
                raise ValueError("Alignment query differs from the prepared model input")
            protein.update(unpairedMsa=unpaired, pairedMsa=f">query\n{sequence}\n")
            Case.from_dict(row)
            encoded = dumps(row) + b"\n"
            target.write(encoded)
            counts[row["stratum"]] += 1
            sizes.append(
                {
                    "case": row["id"],
                    "definition_bytes": len(encoded),
                    "alignment_sha256": alignment["sha256"],
                }
            )
    atomic_json(
        args.output / "preparation.json",
        {
            "prepared": sum(counts.values()),
            "strata": dict(counts),
            "failures": failures,
            "inputs": {
                "cases_sha256": sha(args.cases),
                "alignment_report_sha256": sha(args.alignments / "report.json"),
            },
            "definitions_sha256": sha(output),
            "compressed_bytes": output.stat().st_size,
            "definition_sizes": sizes,
            "source_sha256": sha(Path(__file__)),
            "scope": "Prepared topology, chemistry, native pocket and exact-query public alignments. No predictions, reference eligibility or competitor outcomes used to select cases. Publication must also retain upstream source and topology preparation failures.",
        },
    )
    print(
        json.dumps(
            {"prepared": sum(counts.values()), "strata": dict(counts), "excluded": len(failures)}
        )
    )


if __name__ == "__main__":
    main()
