"""Bounded private research archives, uploaded with short-lived object-specific tickets."""

import argparse
import base64
import hashlib
import json
import re
import uuid
from pathlib import Path

import boto3
from botocore.config import Config

ROOT = Path(__file__).resolve().parents[1] / "artifacts/research-archive"
MAXIMUM = 48 * 1024**3


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_text(json.dumps(value, indent=2) + "\n")
    path.chmod(0o600)


def checked_manifest(path):
    rows = json.loads(path.read_text())
    if not isinstance(rows, list) or not 1 <= len(rows) <= 2048:
        raise ValueError("Expected a bounded archive chunk manifest")
    names, sizes = set(), {}
    for row in rows:
        if (
            set(row) != {"name", "sha256", "bytes"}
            or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,119}", row["name"])
            or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"])
            or type(row["bytes"]) is not int
            or not 0 < row["bytes"] <= 1024**3
            or row["name"] in names
            or sizes.get(row["sha256"], row["bytes"]) != row["bytes"]
        ):
            raise ValueError("Unsafe or oversized archive chunk")
        names.add(row["name"])
        sizes[row["sha256"]] = row["bytes"]
    if sum(row["bytes"] for row in rows) > MAXIMUM:
        raise ValueError("Archive exceeds the campaign storage reservation")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("provision", "tickets", "verify"))
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()
    state_path = ROOT / "state.private.json"
    if args.action == "provision" and not state_path.exists():
        ledger_path = Path(__file__).resolve().parents[1] / "benchmarks/e2e-20261207/budget.json"
        ledger = json.loads(ledger_path.read_text())
        if ledger["cumulative_ceiling_usd"] + 7 > min(300, ledger["cap_usd"]):
            raise ValueError("Insufficient cumulative budget for a $7 archive reservation")
        state = {
            "bucket": "opendde-research-20261207-" + uuid.uuid4().hex[:16],
            "region": "us-east-1",
            "owner": boto3.client("sts").get_caller_identity()["Account"],
            "maximum_bytes": MAXIMUM,
            "retention_days": 30,
            "reserved_usd": 7,
            "created": False,
        }
        save(state_path, state)
        ledger["additional_reserved_usd"] = ledger.get("additional_reserved_usd", 0) + 7
        ledger["cumulative_ceiling_usd"] += 7
        ledger["research_archive"] = {
            k: v for k, v in state.items() if k not in {"owner", "created"}
        }
        save(ledger_path, ledger)
        state["budget_reserved"] = True
        save(state_path, state)
    state = json.loads(state_path.read_text())
    client = boto3.client(
        "s3", region_name=state["region"], config=Config(signature_version="s3v4")
    )
    identity = {"Bucket": state["bucket"], "ExpectedBucketOwner": state["owner"]}
    if args.action == "provision":
        if not state.get("budget_reserved"):
            raise ValueError("Reconcile the local archive reservation before provisioning")
        if not state["created"]:
            client.create_bucket(Bucket=state["bucket"])
            state["created"] = True
            save(state_path, state)
        client.put_public_access_block(
            **identity,
            PublicAccessBlockConfiguration={
                "BlockPublicAcls": True,
                "IgnorePublicAcls": True,
                "BlockPublicPolicy": True,
                "RestrictPublicBuckets": True,
            },
        )
        client.put_bucket_ownership_controls(
            **identity, OwnershipControls={"Rules": [{"ObjectOwnership": "BucketOwnerEnforced"}]}
        )
        client.put_bucket_encryption(
            **identity,
            ServerSideEncryptionConfiguration={
                "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]
            },
        )
        client.put_bucket_lifecycle_configuration(
            **identity,
            LifecycleConfiguration={
                "Rules": [
                    {
                        "ID": "bounded-research-retention",
                        "Status": "Enabled",
                        "Filter": {"Prefix": ""},
                        "Expiration": {"Days": 30},
                        "AbortIncompleteMultipartUpload": {"DaysAfterInitiation": 1},
                    }
                ]
            },
        )
        client.put_bucket_policy(
            **identity,
            Policy=json.dumps(
                {
                    "Version": "2012-10-17",
                    "Statement": [
                        {
                            "Effect": "Deny",
                            "Principal": "*",
                            "Action": "s3:*",
                            "Resource": [
                                f"arn:aws:s3:::{state['bucket']}",
                                f"arn:aws:s3:::{state['bucket']}/*",
                            ],
                            "Condition": {"Bool": {"aws:SecureTransport": "false"}},
                        }
                    ],
                }
            ),
        )
        client.put_bucket_tagging(
            **identity,
            Tagging={"TagSet": [{"Key": "purpose", "Value": "opendde-fidelity-testing"}]},
        )
        assert all(
            client.get_public_access_block(**identity)["PublicAccessBlockConfiguration"].values()
        )
        assert (
            client.get_bucket_encryption(**identity)["ServerSideEncryptionConfiguration"]["Rules"][
                0
            ]["ApplyServerSideEncryptionByDefault"]["SSEAlgorithm"]
            == "AES256"
        )
        assert (
            client.get_bucket_lifecycle_configuration(**identity)["Rules"][0]["Expiration"]["Days"]
            == 30
        )
        state["configured"] = True
        save(state_path, state)
        print(json.dumps({k: v for k, v in state.items() if k != "owner"}))
        return
    if not state.get("configured") or args.manifest is None:
        raise ValueError("A configured archive and explicit chunk manifest are required")
    rows = checked_manifest(args.manifest)
    if args.action == "tickets":
        present = {}
        for page in client.get_paginator("list_objects_v2").paginate(**identity):
            present.update({o["Key"]: o["Size"] for o in page.get("Contents", [])})
        new = {"sha256/" + r["sha256"]: r["bytes"] for r in rows}
        reserved = state.get("reserved_objects", {}) | present | new
        if sum(reserved.values()) > MAXIMUM:
            raise ValueError("Stored and pending archives exceed the 48 GiB reservation")
        state["reserved_objects"] = reserved
        save(state_path, state)
        tickets = []
        for row in rows:
            checksum = base64.b64encode(bytes.fromhex(row["sha256"])).decode()
            params = identity | {
                "Key": "sha256/" + row["sha256"],
                "ContentLength": row["bytes"],
                "ChecksumSHA256": checksum,
                "ServerSideEncryption": "AES256",
            }
            tickets.append(
                row
                | {
                    "url": client.generate_presigned_url(
                        "put_object", Params=params, ExpiresIn=3600
                    ),
                    "headers": {
                        "x-amz-checksum-sha256": checksum,
                        "x-amz-server-side-encryption": "AES256",
                        "x-amz-expected-bucket-owner": state["owner"],
                    },
                }
            )
        save(ROOT / "tickets.private.json", tickets)
        print(
            json.dumps(
                {
                    "tickets": len(tickets),
                    "bytes": sum(r["bytes"] for r in rows),
                    "expires_seconds": 3600,
                }
            )
        )
        return
    for row in rows:
        remote = client.head_object(
            **identity, Key="sha256/" + row["sha256"], ChecksumMode="ENABLED"
        )
        assert remote["ContentLength"] == row["bytes"]
        assert remote["ChecksumSHA256"] == base64.b64encode(bytes.fromhex(row["sha256"])).decode()
        assert remote["ServerSideEncryption"] == "AES256"
    raw = args.manifest.read_bytes()
    manifest_sha = hashlib.sha256(raw).hexdigest()
    client.put_object(
        **identity,
        Key="manifests/" + manifest_sha + ".json",
        Body=raw,
        ChecksumSHA256=base64.b64encode(bytes.fromhex(manifest_sha)).decode(),
        ServerSideEncryption="AES256",
    )
    receipt = {
        "bucket": state["bucket"],
        "manifest_sha256": manifest_sha,
        "chunks": rows,
        "server_checksums_verified": True,
        "retention_days": 30,
    }
    save(ROOT / (manifest_sha + ".receipt.json"), receipt)
    print(json.dumps({"verified_chunks": len(rows), "manifest_sha256": manifest_sha}))


if __name__ == "__main__":
    main()
