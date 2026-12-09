"""Back up and restore a closed, isolated staging campaign and all its artifacts."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

import boto3
import psycopg
from botocore.config import Config
from psycopg import sql
from psycopg.rows import dict_row


def fingerprint(connection):
    tables = connection.execute(
        "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename"
    ).fetchall()
    result = {}
    for table in tables:
        name = table["tablename"]
        records = connection.execute(sql.SQL("SELECT * FROM {}").format(sql.Identifier(name)))
        rows = sorted(json.dumps(row, sort_keys=True, default=str) for row in records)
        result[name] = {
            "rows": len(rows),
            "sha256": hashlib.sha256("\n".join(rows).encode()).hexdigest(),
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign")
    parser.add_argument("--failed-rehearsal", action="store_true")
    args = parser.parse_args()
    root = Path("/workspace/staging")
    source = root / "evidence" / args.campaign
    assert source.parent == root / "evidence" and source.is_dir()
    if args.failed_rehearsal:
        assert re.fullmatch(r"(?:fixture|model)-[0-9a-f]{12}", args.campaign)
        name = "e2e_" + args.campaign.replace("-", "_")
        result = {"database": name, "upload_database": name + "_uploads"}
    else:
        result = json.loads((source / "result.json").read_text())
    credentials = json.loads((root / "private/credentials.json").read_text())
    dsn = f"postgresql://contest:{credentials['POSTGRES_PASSWORD']}@127.0.0.1:55437/"
    client = boto3.client(
        "s3",
        endpoint_url="https://127.0.0.1:59000",
        region_name="us-east-1",
        aws_access_key_id=credentials["MINIO_ROOT_USER"],
        aws_secret_access_key=credentials["MINIO_ROOT_PASSWORD"],
        verify=str(root / "private/public.crt"),
        config=Config(s3={"addressing_style": "path"}),
    )
    output = source / "backup"
    output.mkdir(exist_ok=False)
    manifest = {
        "campaign": args.campaign,
        "failed_rehearsal": args.failed_rehearsal,
        "databases": {},
        "objects": [],
    }
    restored_bucket = "restore-" + args.campaign
    client.create_bucket(Bucket=restored_bucket)
    objects = []
    for key in ("database", "upload_database"):
        name = result[key]
        assert name.startswith("e2e_") and len(name) < 55
        restored = "restore_" + name
        archive = output / (name + ".dump")
        with psycopg.connect(dsn + name, row_factory=dict_row) as connection:
            before = fingerprint(connection)
            if key == "database":
                assert not connection.execute(
                    "SELECT id FROM evaluations WHERE state IN ('queued','running') LIMIT 1"
                ).fetchone(), "Stop active work before the staging restore drill"
                assert not connection.execute(
                    "SELECT id FROM executions WHERE cleaned_at IS NULL LIMIT 1"
                ).fetchone(), "Confirm execution cleanup before the staging restore drill"
                objects.extend(
                    ("opendde-staging-results", row["storage_key"], row["sha256"])
                    for row in connection.execute(
                        "SELECT * FROM artifacts WHERE deleted_at IS NULL"
                    )
                )
            else:
                objects.extend(
                    (row["bucket"], row["object_key"], row["code_hash"].removeprefix("sha256:"))
                    for row in connection.execute("SELECT * FROM competition_submissions")
                )
        with archive.open("wb") as stream:
            subprocess.run(
                [
                    "docker",
                    "exec",
                    "opendde-test-postgres",
                    "pg_dump",
                    "-U",
                    "contest",
                    "-Fc",
                    "--no-owner",
                    "--no-acl",
                    name,
                ],
                stdout=stream,
                check=True,
            )
        with psycopg.connect(dsn + "postgres", autocommit=True) as connection:
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(restored)))
        with archive.open("rb") as stream:
            subprocess.run(
                [
                    "docker",
                    "exec",
                    "-i",
                    "opendde-test-postgres",
                    "pg_restore",
                    "-U",
                    "contest",
                    "--exit-on-error",
                    "--no-owner",
                    "--no-acl",
                    "-d",
                    restored,
                ],
                stdin=stream,
                check=True,
            )
        with psycopg.connect(dsn + restored, row_factory=dict_row) as connection:
            assert fingerprint(connection) == before, "Restored database contents differ"
        manifest["databases"][name] = {
            "restored": restored,
            "tables": before,
            "backup_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
            "restored_contents_equal": True,
        }
    restored_keys = {}
    for bucket, key, checksum in sorted(set(objects)):
        assert restored_keys.get(key, checksum) == checksum, "Conflicting restored object key"
        restored_keys[key] = checksum
        destination = output / "objects" / bucket / key
        destination.parent.mkdir(parents=True, exist_ok=True)
        client.download_file(bucket, key, str(destination))
        assert hashlib.sha256(destination.read_bytes()).hexdigest() == checksum
        restored_key = key
        client.upload_file(str(destination), restored_bucket, restored_key)
        with client.get_object(Bucket=restored_bucket, Key=restored_key)["Body"] as stream:
            assert hashlib.file_digest(stream, "sha256").hexdigest() == checksum
        manifest["objects"].append(
            {
                "bucket": bucket,
                "key": key,
                "sha256": checksum,
                "restored_key": restored_key,
                "bytes": destination.stat().st_size,
                "restored_checksum_equal": True,
            }
        )
    manifest["restored_bucket"] = restored_bucket
    (source / "backup-restore.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(
        json.dumps(
            {
                "campaign": args.campaign,
                "restored_databases": 2,
                "verified_objects": len(manifest["objects"]),
            }
        )
    )


if __name__ == "__main__":
    main()
