"""Freeze exact-query public MSAs once per unique protein, with bounded storage."""

import argparse
import gzip
import hashlib
import json
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import boto3
from botocore import UNSIGNED
from botocore.config import Config

from opendde_competition.codec import atomic_json

FILES = ("uniref90_hits.a3m", "bfd_uniclust_hits.a3m", "mgnify_hits.a3m")
MAXIMUM = 64 * 1024**2
MERGED_MAXIMUM = 16 * 1024**2


def records(raw):
    name, fragments = None, []
    for line in raw.decode("ascii").splitlines():
        if line.startswith(">"):
            if name is not None:
                yield name, "".join(fragments)
            name, fragments = line, []
        elif line.strip():
            if name is None:
                raise ValueError("Alignment starts without a header")
            fragments.append(line.strip())
    if name is not None:
        yield name, "".join(fragments)


def merge(raws, sequence):
    seen, combined = set(), []
    for raw in raws:
        rows = iter(records(raw))
        query = next(rows, None)
        if query is None or query[1] != sequence:
            raise ValueError("Public alignment query differs from the pinned protein")
        for header, aligned in (query, *rows):
            columns = "".join(c for c in aligned if not c.islower() and c != ".")
            if len(columns) != len(sequence) or any(
                not c.isalpha() and c not in "-." for c in aligned
            ):
                raise ValueError("Malformed A3M alignment columns")
            if aligned not in seen:
                combined.extend((">query" if not combined else header, aligned))
                seen.add(aligned)
    result = ("\n".join(combined) + "\n").encode("ascii")
    if len(seen) < 2 or len(result) > MERGED_MAXIMUM:
        raise ValueError("Alignment lacks homologues or exceeds the 16 MiB input bound")
    return result, len(seen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidates", type=Path)
    parser.add_argument("matches", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--deadline", required=True)
    args = parser.parse_args()
    deadline = datetime.fromisoformat(args.deadline)
    if deadline.tzinfo is None or deadline.timestamp() <= time.time():
        raise ValueError("A future aware deadline is required")
    args.output.mkdir(parents=True, exist_ok=True)
    metadata = json.loads(args.matches.read_text())
    matches = {row["case"]: row for row in metadata["matches"]}
    proteins = {}
    for row in json.loads(args.candidates.read_text()):
        sequence = row["chain_sequence"]
        sha = hashlib.sha256(sequence.encode()).hexdigest()
        match = matches[row["system_id"]]
        if match["sequence_sha256"] != sha:
            raise ValueError("Candidate sequence differs from the public metadata audit")
        entry = proteins.setdefault(sha, {"sequence": sequence, "chains": set(), "cases": []})
        entry["chains"].update(match["chains"])
        entry["cases"].append(row["system_id"])
    client = boto3.client(
        "s3",
        region_name="us-east-1",
        config=Config(signature_version=UNSIGNED, read_timeout=60, retries={"max_attempts": 2}),
    )

    def fetch(item):
        sha, protein = item
        path, receipt = args.output / f"{sha}.a3m.gz", args.output / f"{sha}.json"
        if receipt.exists():
            row = json.loads(receipt.read_text())
            if (
                row["status"] == "verified"
                and hashlib.sha256(path.read_bytes()).hexdigest() != row["compressed_sha256"]
            ):
                raise ValueError("Saved alignment changed")
            return row
        failures = []
        for chain in sorted(protein["chains"])[:10]:
            if (
                time.time() >= deadline.timestamp()
                or shutil.disk_usage(args.output).free < 5 * 1024**3
            ):
                raise ValueError("Alignment preparation deadline or free-disk reserve reached")
            try:
                raws, sources = [], []
                for name in FILES:
                    key = f"pdb/{chain}/a3m/{name}"
                    response = client.get_object(Bucket="openfold", Key=key)
                    if not 0 < response["ContentLength"] <= MAXIMUM:
                        response["Body"].close()
                        raise ValueError("Public alignment exceeds its download bound")
                    with response["Body"] as body:
                        raw = body.read(MAXIMUM + 1)
                    if len(raw) != response["ContentLength"]:
                        raise ValueError("Incomplete alignment download")
                    raws.append(raw)
                    sources.append(
                        {
                            "bucket": "openfold",
                            "key": key,
                            "bytes": len(raw),
                            "sha256": hashlib.sha256(raw).hexdigest(),
                            "etag": response["ETag"],
                            "version_id": response.get("VersionId"),
                        }
                    )
                merged, count = merge(raws, protein["sequence"])
                compressed = gzip.compress(merged, compresslevel=1, mtime=0)
                path.write_bytes(compressed)
                row = {
                    "status": "verified",
                    "sequence_sha256": sha,
                    "chain": chain,
                    "cases": protein["cases"],
                    "sources": sources,
                    "alignment_rows": count,
                    "bytes": len(merged),
                    "sha256": hashlib.sha256(merged).hexdigest(),
                    "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
                    "prior_failures": failures,
                }
                atomic_json(receipt, row)
                return row
            except (ValueError, client.exceptions.ClientError) as error:
                failures.append({"chain": chain, "reason": str(error)})
        row = {
            "status": "failed",
            "sequence_sha256": sha,
            "cases": protein["cases"],
            "failures": failures,
        }
        atomic_json(receipt, row)
        return row

    results = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        for result in pool.map(fetch, sorted(proteins.items())):
            results.append(result)
            if len(results) % 100 == 0:
                print(
                    json.dumps({"completed": len(results), "proteins": len(proteins)}), flush=True
                )
    atomic_json(
        args.output / "report.json",
        {
            "candidate_sha256": hashlib.sha256(args.candidates.read_bytes()).hexdigest(),
            "metadata_sha256": hashlib.sha256(args.matches.read_bytes()).hexdigest(),
            "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "attribution": "OpenProteinSet, OpenFold Consortium, CC BY 4.0; https://registry.opendata.aws/openfold/",
            "method": "First available exact-query chain in lexical order, at most ten candidates. Preserve unique aligned sequences from all three databases; no sequence cropping. One frozen alignment per protein. No inference or outcome filtering.",
            "proteins": len(results),
            "verified": sum(r["status"] == "verified" for r in results),
            "cases": sum(len(r["cases"]) for r in results if r["status"] == "verified"),
            "results": results,
        },
    )


if __name__ == "__main__":
    main()
