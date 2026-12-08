"""Audit exact-sequence coverage in public, precomputed OpenProteinSet alignments."""

import argparse
import hashlib
import json
from pathlib import Path

import boto3
from botocore import UNSIGNED
from botocore.config import Config


def fetch(client, root, key, maximum):
    path = root / Path(key).name
    receipt = path.with_suffix(path.suffix + ".receipt.json")
    if path.exists() and receipt.exists():
        saved = json.loads(receipt.read_text())
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != saved["sha256"]:
                raise ValueError("Saved public index changed")
        return path, saved
    response = client.get_object(Bucket="openfold", Key=key)
    if not 0 < response["ContentLength"] <= maximum:
        raise ValueError("Public index exceeds its bounded download")
    temporary = path.with_suffix(".part")
    total = 0
    with temporary.open("wb") as stream, response["Body"] as body:
        while chunk := body.read(1024**2):
            total += len(chunk)
            if total > maximum:
                raise ValueError("Public index download exceeded its bound")
            stream.write(chunk)
    if total != response["ContentLength"]:
        raise ValueError("Public index download is incomplete")
    temporary.replace(path)
    with path.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    saved = {
        "bucket": "openfold",
        "key": key,
        "bytes": total,
        "sha256": checksum,
        "etag": response["ETag"],
        "last_modified": response["LastModified"].isoformat(),
        "version_id": response.get("VersionId"),
    }
    receipt.write_text(json.dumps(saved, indent=2) + "\n")
    return path, saved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidates", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    client = boto3.client(
        "s3", region_name="us-east-1", config=Config(signature_version=UNSIGNED, read_timeout=120)
    )
    source, receipt = fetch(client, args.output, "data_caches/chain_data_cache.json", 300 * 1024**2)
    duplicates, duplicate_receipt = fetch(
        client, args.output, "duplicate_pdb_chains.txt", 8 * 1024**2
    )
    data = json.loads(source.read_text())
    sequences = {}
    for name, row in data.items():
        sequences.setdefault(row["seq"], []).append(name)
    candidates = json.loads(args.candidates.read_text())
    matches = []
    for case in candidates:
        chains = sorted(sequences.get(case["chain_sequence"], []))
        if chains:
            matches.append(
                {
                    "case": case["system_id"],
                    "stratum": case["stratum"],
                    "sequence_sha256": hashlib.sha256(case["chain_sequence"].encode()).hexdigest(),
                    "chains": chains,
                }
            )
    result = {
        "sources": [receipt, duplicate_receipt],
        "candidate_sha256": hashlib.sha256(args.candidates.read_bytes()).hexdigest(),
        "candidates": len(candidates),
        "exact_sequence_matches": len(matches),
        "matches": matches,
        "scope": "Metadata coverage only; individual alignment availability and exact query sequences still require verification. No model predictions examined or generated.",
        "license": "CC BY 4.0",
        "attribution": "OpenProteinSet, OpenFold Consortium; https://registry.opendata.aws/openfold/",
    }
    (args.output / "report.json").write_text(json.dumps(result, indent=2) + "\n")
    print(
        json.dumps(
            {
                "candidates": len(candidates),
                "exact_sequence_matches": len(matches),
                "source_sha256": receipt["sha256"],
                "duplicate_preview": duplicates.read_text().splitlines()[:2],
            }
        )
    )


if __name__ == "__main__":
    main()
